"""Opaque, revocable sessions. Only the browser cookie carries the random credential."""
import hashlib
import os
import secrets
from datetime import timedelta
from uuid import uuid4
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from .database import get_db
from .models import Login, User, now

router = APIRouter(prefix='/api/auth')
COOKIE = 'medstory_ai_session'
SECURE = os.getenv('MEDSTORY_SECURE_COOKIE') == '1'
LIFETIME = 12 * 3600

class Credentials(BaseModel):
    username: str = Field(pattern=r'^[a-zA-Z0-9_.-]{3,64}$')
    password: str = Field(min_length=10, max_length=128)

def hash_password(password, salt):
    return hashlib.scrypt(password.encode(),salt=bytes.fromhex(salt),n=16384,r=8,p=1).hex()

def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()

def account(request: Request, db: Session = Depends(get_db)):
    session = db.get(Login, digest(request.cookies.get(COOKIE, '')))
    if not session or session.expires <= now():
        raise HTTPException(401, 'Sign in to access your reports.')
    user = db.get(User, session.owner)
    if not user:
        raise HTTPException(401, 'Sign in again.')
    return user

def issue(db, user, response):
    token = secrets.token_urlsafe(40)
    db.execute(delete(Login).where(Login.expires <= now()))
    db.add(Login(owner=user.id,digest=digest(token),expires=now()+timedelta(seconds=LIFETIME)))
    db.commit()
    response.set_cookie(COOKIE,token,httponly=True,secure=SECURE,samesite='lax',max_age=LIFETIME,path='/')
    return {'username': user.username}

@router.post('/guest')
def guest(request: Request, response: Response, db: Session = Depends(get_db)):
    """Private anonymous browser sessions for the fictional competition demo."""
    if os.getenv('MEDSTORY_GUEST_MODE','1')!='1':
        raise HTTPException(403,'Guest mode is disabled.')
    current=db.get(Login,digest(request.cookies.get(COOKIE,'')))
    if current and current.expires>now():
        user=db.get(User,current.owner)
        if user:
            return {'username':user.username}
    user=User(id=uuid4().hex,username='guest-'+uuid4().hex,password='disabled:')
    db.add(user)
    db.flush()
    return issue(db,user,response)

@router.post('/register')
def register(data: Credentials, response: Response, db: Session = Depends(get_db)):
    if os.getenv('MEDSTORY_ALLOW_REGISTRATION','1') != '1':
        raise HTTPException(403, 'Registration disabled.')
    salt=secrets.token_hex(16)
    user=User(id=uuid4().hex,username=data.username.lower(),password=salt+':'+hash_password(data.password,salt))
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409,'Username unavailable.') from None
    return issue(db,user,response)

@router.post('/login')
def login(data: Credentials, response: Response, db: Session = Depends(get_db)):
    user=db.query(User).filter_by(username=data.username.lower()).first()
    salt,expected=user.password.split(':') if user else ('0'*32,'')
    if salt=='disabled' or not secrets.compare_digest(hash_password(data.password,salt),expected):
        raise HTTPException(401,'Incorrect username or password.')
    return issue(db,user,response)

@router.get('/me')
def me(user: User = Depends(account)):
    return {'username': user.username}

@router.post('/logout')
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    db.execute(delete(Login).where(Login.digest==digest(request.cookies.get(COOKIE,''))))
    db.commit()
    response.delete_cookie(COOKIE,path='/')
    return {'signedOut':True}

