import hashlib
import os
import re
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Depends, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete
from sqlalchemy.orm import Session

from .database import engine, Base, get_db, BASE
from .models import Report, ReportContext, ReviewFact, ReportPain, ReviewLink, Job, User
from .auth import account, router as auth_router
from .pain import REGIONS, PainResult, pain_response, require_ai_writer
from .adapters.services import call, stream, get_adapter_status

UPLOAD_DIR = Path(os.getenv('MEDSTORY_UPLOAD_DIR') or BASE / 'uploads')
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
Base.metadata.create_all(bind=engine)
app = FastAPI(title='MedStory AI Platform API', version='1.0.0')
app.include_router(auth_router)
ORIGINS = [o.strip().rstrip('/') for o in os.getenv('MEDSTORY_ORIGINS',
    'http://127.0.0.1:5173,http://localhost:5173').split(',') if o.strip()]
if '*' in ORIGINS:
    raise RuntimeError('Use explicit frontend origins')
app.add_middleware(CORSMiddleware, allow_origins=ORIGINS, allow_credentials=True,
    allow_methods=['GET','POST','PATCH','PUT','DELETE','OPTIONS'],
    allow_headers=['Content-Type','Range','Authorization'],
    expose_headers=['Accept-Ranges','Content-Length','Content-Range','Content-Disposition'])

@app.middleware('http')
async def private(request: Request, next_handler):
    origin = request.headers.get('origin')
    if request.method in ('POST','DELETE','PATCH','PUT') and origin and origin not in ORIGINS:
        return JSONResponse({'detail':'Origin denied.'},403)
    response = await next_handler(request)
    response.headers['Cache-Control'] = 'private, no-store'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['Referrer-Policy'] = 'no-referrer'
    return response

ALLOWED = {'application/pdf': '.pdf', 'image/png': '.png', 'image/jpeg': '.jpg'}
MAX_SIZE = 10 * 1024 * 1024
SIGNATURES = {'application/pdf': b'%PDF-', 'image/png': b'\x89PNG\r\n\x1a\n', 'image/jpeg': b'\xff\xd8\xff'}
LANG = {'English':['en'], 'Arabic':['ar'], 'Both':['en','ar']}
LAB_FIELDS = ['name','value','unit','qualifier','reference_interval','reference_unit','flag']
MEDIA_FIELDS = {'video':'mp4','captions':'vtt','subtitles':'srt','audio':'wav','transcript':'txt','described':'wav'}

def owned(db, report_id, user, lock=False):
    query = db.query(Report,ReviewLink).join(ReviewLink,ReviewLink.report_id==Report.id).filter(
        Report.id==report_id, ReviewLink.owner==user.id)
    if lock:
        query = query.with_for_update()
    entry = query.first()
    if not entry:
        raise HTTPException(404,'Report not found.')
    return entry

def job_for(db, link, job_id):
    job = db.get(Job, job_id)
    if not job or (job.report_id,job.owner,job.review_id,job.revision) != (
            link.report_id,link.owner,link.review_id,link.revision):
        raise HTTPException(404,'Story not found.')
    return job

def latest_job(db, link):
    return db.query(Job).filter_by(report_id=link.report_id,owner=link.owner,revision=link.revision,
        review_id=link.review_id).order_by(Job.created.desc()).first()

def media_links(job):
    if job.state!='ready' or not job.manifest:
        return {}
    return {lang:{kind:f'/api/reports/{job.report_id}/jobs/{job.id}/media/{lang}/{kind}'
                  for kind in MEDIA_FIELDS} for lang in job.languages}

def info(db, row, link):
    context=db.get(ReportContext,row.id)
    job=latest_job(db,link)
    result={'id':row.id,'name':row.name,'uploadedAt':row.uploaded_at.isoformat()+'Z',
            'type':row.mime_type,'size':row.size,'reviewStatus':row.review_status,
            'storyStatus':row.story_status,'language':context.language,'sourceLanguage':link.source_language,
            'revision':link.revision,'written':link.note,'url':None if link.note else '/media/'+row.stored_name,
            'jobId':job.id if job else None,'jobState':job.state if job else None}
    if job and job.state=='ready':
        tracks=media_links(job)
        result.update(tracks=tracks,videoUrl=tracks[job.languages[0]]['video'],
                      captionsUrl=tracks[job.languages[0]]['captions'])
    return result

def review_path(link):
    return '/v1/fact-reviews/'+link.review_id

def project(link, revision):
    view=call(review_path(link)+'/platform?revision='+str(revision))
    if view['revision']!=revision:
        raise HTTPException(409,'Review revision changed.')
    for fact in view['evidence'].values():
        ref=fact['source']
        if ref['source_id']!=link.source_id or ref['document_sha256']!=link.sha256:
            raise HTTPException(409,'Source mismatch.')
    pain=view['pain']
    if pain['revision']!=revision or not set(pain['verifiedPainLocations'])<=set(REGIONS):
        raise HTTPException(409,'Invalid pain projection.')
    return view

def apply_review(db,row,link,review):
    if review['review_id']!=link.review_id or review['report']['source_id']!=link.source_id:
        raise HTTPException(409,'Review mismatch.')
    view=project(link,review['revision'])
    link.revision=review['revision']
    link.projection=view
    link.summary=None
    row.story_status='not_started'
    row.review_status='ready' if view.get('summary') else 'reviewing'
    db.merge(ReportPain(report_id=row.id,regions=view['pain']['verifiedPainLocations']))
    db.commit()
    return view

def extract(source_id, name, mime, raw, lang, note=False):
    if note:
        review=call('/v1/symptom-reviews',{'source_id':source_id,'mode':'experimental','text':raw.decode('utf8')})
        return review['report'],review
    doc=call('/v1/documents',files={'file':(name,raw,mime)},fields={
        'source_id':source_id,'language':lang,'mode':'experimental','fact_review':'true'})
    review=call('/v1/fact-reviews/'+doc['review_id'])
    return doc,review

def create(db,user,raw,name,mime,language,source_language,note=False):
    if language not in LANG or source_language not in ('en','ar','mixed'):
        raise HTTPException(422,'Choose a supported language.')
    key=uuid4().hex
    doc,review=extract(key,name,mime,raw,source_language,note)
    stored=key+('.txt' if note else ALLOWED[mime])
    row=Report(id=key,name=name,stored_name=stored,mime_type=mime,size=len(raw))
    link=ReviewLink(report_id=key,owner=user.id,source_id=key,sha256=hashlib.sha256(raw).hexdigest(),
        review_id=review['review_id'],revision=review['revision'],source_language=source_language,
        original=doc,projection={},note=note)
    context=ReportContext(report_id=key,language=language)
    db.add(row)
    db.flush()
    db.add_all([link,context])
    path=UPLOAD_DIR/stored
    try:
        with path.open('xb') as handle:
            handle.write(raw)
        db.flush()
        apply_review(db,row,link,review)
    except Exception:
        db.rollback()
        path.unlink(missing_ok=True)
        raise
    return info(db,row,link)

@app.get('/api/health')
def health():
    return {'status':'ok',**get_adapter_status()}

@app.get('/api/adapters')
def adapters(user: User=Depends(account)):
    return get_adapter_status()

@app.get('/api/reports')
def list_reports(db: Session=Depends(get_db),user: User=Depends(account)):
    entries=db.query(Report,ReviewLink).join(ReviewLink,ReviewLink.report_id==Report.id).filter(
        ReviewLink.owner==user.id).order_by(Report.uploaded_at.desc()).all()
    return [info(db,row,link) for row,link in entries]

@app.post('/api/reports/upload')
def upload_report(file: UploadFile=File(...), symptoms: str=Form(''), language: str=Form('English'),
                  source_language: str=Form('mixed'),db: Session=Depends(get_db),user: User=Depends(account)):
    if file.content_type not in ALLOWED:
        raise HTTPException(400,'Choose a PDF, PNG, or JPEG file.')
    if len(symptoms)>5000:
        raise HTTPException(400,'Symptoms exceed 5,000 characters.')
    raw=file.file.read(MAX_SIZE+1)
    if len(raw)>MAX_SIZE:
        raise HTTPException(413,'File exceeds 10 MiB.')
    if not raw.startswith(SIGNATURES[file.content_type]):
        raise HTTPException(400,'The file content does not match its format.')
    name=Path((file.filename or '').replace('\\','/')).name.strip() or 'Medical report'
    result=create(db,user,raw,name,file.content_type,language,source_language)
    if symptoms.strip():
        try:
            result['noteId']=create(db,user,symptoms.encode('utf8'),'Written symptoms','text/plain',language,source_language,True)['id']
        except HTTPException:
            result['noteError']='Report saved. Submit your written symptoms separately.'
    return result

class Note(BaseModel):
    text: str = Field(min_length=1,max_length=5000)
    language: str = 'English'

@app.post('/api/symptoms')
def symptoms(body: Note,db: Session=Depends(get_db),user: User=Depends(account)):
    if not body.text.strip():
        raise HTTPException(422,'Enter your symptoms.')
    return create(db,user,body.text.encode('utf8'),'Written symptoms','text/plain',body.language,'mixed',True)

@app.post('/api/reports/sample')
def sample(db: Session=Depends(get_db),user: User=Depends(account)):
    path=Path(os.getenv('MEDSTORY_SAMPLE_PDF') or BASE.parent/'demo/fictional.pdf')
    if not path.is_file():
        raise HTTPException(404,'The fictional sample is unavailable.')
    return create(db,user,path.read_bytes(),'Fictional report.pdf','application/pdf','English','en')

@app.get('/api/reports/{report_id}')
def get_report(report_id: str,db: Session=Depends(get_db),user: User=Depends(account)):
    return info(db,*owned(db,report_id,user))

@app.get('/media/{filename}')
def report_media(filename: str,db: Session=Depends(get_db),user: User=Depends(account)):
    row=db.query(Report).join(ReviewLink,ReviewLink.report_id==Report.id).filter(
        Report.stored_name==filename,ReviewLink.owner==user.id).first()
    if not row or not (UPLOAD_DIR/filename).is_file():
        raise HTTPException(404,'Report file not found.')
    return FileResponse(UPLOAD_DIR/filename,media_type=row.mime_type)

@app.get('/api/reports/{report_id}/review')
def review_report(report_id: str,db: Session=Depends(get_db),user: User=Depends(account)):
    row,link=owned(db,report_id,user)
    current=call(review_path(link))
    if current['revision']!=link.revision:
        apply_review(db,row,link,current)
    result=info(db,row,link)
    result.update(link.projection)
    result['pages']=link.original['pages']
    result['events']=link.original.get('events',[])
    return result

@app.post('/api/reports/{report_id}/auto-review')
def auto_review_report(report_id: str,db: Session=Depends(get_db),user: User=Depends(account)):
    row,link=owned(db,report_id,user,True)
    review=call(review_path(link))
    if review['revision']!=link.revision:
        apply_review(db,row,link,review)
    if not review.get('source_reviewed'):
        raise HTTPException(409,'Review the source transcription before automatic fact review.')

    auto_accepted=0
    auto_rejected=0
    for _ in range(len(review['candidates'])+1):
        changed=False
        candidates={item['fact_id']:item for item in review['candidates']}
        for fact in review['candidates']:
            if fact['state'] in {'verified','corrected','rejected'}:
                continue
            blocked=set(fact.get('blocked',[]))
            if fact.get('assertion')=='negated' or 'unsupported_association' in blocked:
                action='rejected'
            elif (
                fact['state']=='extracted'
                and fact.get('assertion')=='documented'
                and not fact.get('issues')
                and not blocked
                and fact.get('source',{}).get('method') in {'pdf_text','transcription'}
                and fact.get('label') in {
                    'condition','symptom_type','body_region','location',
                    'pain_severity','duration','spread','laboratory',
                }
                and (
                    not fact.get('symptom_id')
                    or candidates.get(fact['symptom_id'],{}).get('state') in {'verified','corrected'}
                )
                and (
                    fact.get('label')!='laboratory'
                    or isinstance(fact.get('measurement'),dict)
                )
            ):
                action='verified'
            else:
                continue

            decision={
                'revision':review['revision'],
                'fact_id':fact['fact_id'],
                'action':action,
                'source_checked':True,
                'decimal_checked':action=='verified' and fact.get('label')=='laboratory',
                'checked_fields':LAB_FIELDS if action=='verified' and fact.get('label')=='laboratory' else [],
            }
            review=call(review_path(link)+'/decisions',decision)
            apply_review(db,row,link,review)
            auto_accepted += action=='verified'
            auto_rejected += action=='rejected'
            changed=True
        if not changed:
            break

    result=info(db,row,link)
    result.update(link.projection)
    result['pages']=link.original['pages']
    result['events']=link.original.get('events',[])
    result['automatic_review']={
        'accepted':auto_accepted,
        'rejected':auto_rejected,
        'left_for_review':sum(fact['status']=='pending' for fact in link.projection['facts']),
    }
    return result

@app.get('/api/reports/{report_id}/facts')
def get_facts(report_id: str,db: Session=Depends(get_db),user: User=Depends(account)):
    return owned(db,report_id,user)[1].projection['facts']

class SourceCheck(BaseModel):
    model_config=ConfigDict(extra='forbid')
    revision: int
    pages: list[dict]
    source_checked: bool
    complete: bool

def check_revision(link,revision):
    if revision!=link.revision:
        raise HTTPException(409,'Review changed. Reload before continuing.')

@app.post('/api/reports/{report_id}/source-review')
def review_source(report_id: str,body: SourceCheck,db: Session=Depends(get_db),user: User=Depends(account)):
    row,link=owned(db,report_id,user,True)
    check_revision(link,body.revision)
    review=call(review_path(link)+'/source-review',body.model_dump())
    link.original=review['report']
    return apply_review(db,row,link,review)

@app.post('/api/reports/{report_id}/reopen')
def reopen(report_id: str,db: Session=Depends(get_db),user: User=Depends(account)):
    row,link=owned(db,report_id,user,True)
    raw=(UPLOAD_DIR/row.stored_name).read_bytes()
    if hashlib.sha256(raw).hexdigest()!=link.sha256:
        raise HTTPException(409,'The original source changed.')
    doc,review=extract(link.source_id,row.name,row.mime_type,raw,link.source_language,link.note)
    link.original=doc
    link.review_id=review['review_id']
    return apply_review(db,row,link,review)

class FactUpdate(BaseModel):
    model_config=ConfigDict(extra='forbid')
    revision: int
    status: str
    source_checked: bool
    checked_fields: list[str]=Field(default_factory=list)
    decimal_checked: bool=False
    correction: dict|None=None

@app.patch('/api/reports/{report_id}/facts/{fact_id}')
def update_fact(report_id: str,fact_id: str,body: FactUpdate,db: Session=Depends(get_db),user: User=Depends(account)):
    row,link=owned(db,report_id,user,True)
    check_revision(link,body.revision)
    action={'approved':'verified','rejected':'rejected','corrected':'corrected'}.get(body.status)
    fact=link.projection['evidence'].get(fact_id)
    if not fact:
        raise HTTPException(404,'Fact not found.')
    if not action or not body.source_checked or not link.projection['source_reviewed']:
        raise HTTPException(422,'Review the source and choose a supported action.')
    if action=='corrected' and not fact.get('measurement'):
        raise HTTPException(422,'Use source transcription review for text corrections.')
    if action!='rejected' and fact.get('measurement') and set(body.checked_fields)!=set(LAB_FIELDS):
        raise HTTPException(422,'Check every laboratory field first.')
    decision=body.model_dump(exclude={'status'},exclude_none=True)
    decision.update(fact_id=fact_id,action=action)
    review=call(review_path(link)+'/decisions',decision)
    return apply_review(db,row,link,review)

@app.get('/api/pain-regions')
def pain_regions():
    return sorted(REGIONS)

@app.get('/api/reports/{report_id}/pain-locations')
def get_pain_locations(report_id: str,db: Session=Depends(get_db),user: User=Depends(account)):
    row,link=owned(db,report_id,user)
    pain=link.projection['pain']
    result=pain_response(row.name,pain['verifiedPainLocations'] if pain['source_reviewed'] else None)
    result['evidence']=[e for e in pain['evidence'] if e['review_status']=='verified']
    return result

@app.put('/api/reports/{report_id}/pain-locations', dependencies=[Depends(require_ai_writer)])
def save_pain_locations(report_id: str,result: PainResult,db: Session=Depends(get_db),user: User=Depends(account)):
    row,link=owned(db,report_id,user,True)
    if result.painLocations!=link.projection['pain']['verifiedPainLocations']:
        raise HTTPException(409,'Locations must match the current verified review.')
    db.merge(ReportPain(report_id=row.id,regions=result.painLocations))
    db.commit()
    return pain_response(row.name,result.painLocations)

def summary_for(link):
    if not link.summary:
        raise HTTPException(404,'Create a summary from the reviewed source first.')
    return {'id':link.report_id,'revision':link.revision,'summary':link.summary,
            'facts':[f for f in link.projection['facts'] if f['status'] in ('approved','corrected')]}

@app.get('/api/reports/{report_id}/summary')
def read_summary(report_id: str,db: Session=Depends(get_db),user: User=Depends(account)):
    return summary_for(owned(db,report_id,user)[1])

@app.post('/api/reports/{report_id}/generate')
def generate_summary(report_id: str,db: Session=Depends(get_db),user: User=Depends(account)):
    row,link=owned(db,report_id,user,True)
    if not link.projection.get('summary'):
        raise HTTPException(409,'Check the source and resolve all candidates first.')
    data=call(review_path(link)+'/understanding',{'revision':link.revision})
    link.summary=data['summary']
    row.story_status='generated'
    db.commit()
    return summary_for(link)

class Generate(BaseModel):
    revision: int
    language: str

@app.post('/api/reports/{report_id}/jobs',status_code=202)
def generate_video(report_id: str,body: Generate,db: Session=Depends(get_db),user: User=Depends(account)):
    row,link=owned(db,report_id,user,True)
    check_revision(link,body.revision)
    if body.language not in LANG or not link.summary:
        raise HTTPException(422,'Select a language and create a reviewed summary first.')
    latest=latest_job(db,link)
    if latest and latest.state in ('queued','running'):
        return {'id':latest.id,'state':latest.state}
    path=review_path(link)
    review=call(path)
    facts=call('/v1/verified-facts/'+link.review_id)
    plan=call(path+'/publication',{'revision':link.revision,'strategy':'template'})
    if any(x['revision']!=link.revision for x in (review,facts,plan)):
        raise HTTPException(409,'Review revision changed.')
    audit=review['source_history'][-1]
    pages=[{'page':p['page'],'text':p['text']} for p in review['report']['pages']]
    if pages!=audit['pages'] or review['report']['source_id']!=link.source_id:
        raise HTTPException(409,'Source mismatch.')
    source=dict(source_id=link.source_id,sha256=link.sha256,pages=pages,fictional=False,
                source_review=dict(revision=audit['revision'],pages=pages,complete=True,source_checked=True),
                decisions=[a['decision'] for a in review['history']])
    payload=dict(source=source,verified_facts=facts,video_plan=plan,languages=LANG[body.language])
    result=call('/v1/jobs',payload,media=True)
    job=Job(id=uuid4().hex,owner=user.id,report_id=row.id,revision=link.revision,review_id=link.review_id,
            engine_id=result['job_id'],languages=payload['languages'],state=result['state'])
    db.add(job)
    db.get(ReportContext,row.id).language=body.language
    db.commit()
    return {'id':job.id,'state':job.state}

@app.get('/api/reports/{report_id}/jobs/{job_id}')
def progress(report_id: str,job_id: str,db: Session=Depends(get_db),user: User=Depends(account)):
    row,link=owned(db,report_id,user)
    job=job_for(db,link,job_id)
    path='/v1/jobs/'+job.engine_id
    state=call(path+'/progress',media=True)
    if state['job_id']!=job.engine_id:
        raise HTTPException(409,'Job mismatch.')
    job.state=state['state']
    if job.state=='ready' and not job.manifest:
        manifest=call(path+'/manifest',media=True)
        if manifest['revision']!=link.revision or manifest['job_id']!=job.engine_id or set(manifest['media'])!=set(job.languages):
            raise HTTPException(409,'The story does not match the reviewed report.')
        job.manifest=manifest
    db.commit()
    result={k:state.get(k) for k in ('state','phase','elapsed_seconds','error','frames')}
    result.update(id=job.id,tracks=media_links(job),languages=job.languages)
    if job.manifest:
        result['credits']=[{k:a.get(k) for k in ('name','license','attribution','source_url','license_url')}
                           for a in job.manifest['visual_planner']['assets']]
    return result

@app.get('/api/reports/{report_id}/jobs/{job_id}/media/{lang}/{kind}')
def media(report_id: str,job_id: str,lang: str,kind: str,request: Request,download: bool=False,
          db: Session=Depends(get_db),user: User=Depends(account)):
    row,link=owned(db,report_id,user)
    job=job_for(db,link,job_id)
    if lang not in job.languages or kind not in MEDIA_FIELDS:
        raise HTTPException(404,'Media not found.')
    if job.state!='ready' or not job.manifest:
        raise HTTPException(409,'Story is not ready.')
    item=job.manifest['media'][lang]
    path='/v1/jobs/'+job.engine_id
    if kind=='described':
        path+='/described-audio/'+lang
    else:
        file=item['subtitles'][MEDIA_FIELDS[kind]] if kind in ('captions','subtitles') else item[kind]
        name=file['path']
        if not re.fullmatch(r'[A-Za-z0-9_.-]+', name):
            raise HTTPException(502,'Invalid media path.')
        path+='/media/'+name
    return stream(path,request.headers.get('range'),f'MedStory-{lang}-{kind}.{MEDIA_FIELDS[kind]}',download)

@app.delete('/api/reports/{report_id}')
def delete_report(report_id: str,db: Session=Depends(get_db),user: User=Depends(account)):
    row,link=owned(db,report_id,user,True)
    path=UPLOAD_DIR/row.stored_name
    staged=path.with_suffix('.deleting')
    if path.exists():
        path.rename(staged)
    try:
        for model in (Job,ReviewFact,ReportPain,ReportContext,ReviewLink):
            db.execute(delete(model).where(model.report_id==row.id))
        db.delete(row)
        db.commit()
    except Exception:
        db.rollback()
        if staged.exists():
            staged.rename(path)
        raise
    staged.unlink(missing_ok=True)
    return {'deleted':True,'downstreamDeletion':False}
