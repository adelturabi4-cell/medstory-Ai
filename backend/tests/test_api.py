from pathlib import Path
import hashlib
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app import main
from app.database import Base, get_db

@pytest.fixture
def accounts(tmp_path,monkeypatch):
    engine=create_engine('sqlite:///'+str(tmp_path/'test.db'),connect_args={'check_same_thread':False})
    Base.metadata.create_all(engine)
    monkeypatch.setattr(main,'UPLOAD_DIR',tmp_path)
    def db():
        with Session(engine) as session:
            yield session
    main.app.dependency_overrides[get_db]=db
    clients=[TestClient(main.app) for _ in range(2)]
    for index,client in enumerate(clients):
        assert client.post('/api/auth/register',json={'username':f'user{index}','password':'test-secret-00'}).status_code==200
    yield clients
    main.app.dependency_overrides.clear()
    engine.dispose()

def test_health_and_regions():
    client=TestClient(main.app)
    assert client.get('/api/health').json()['mockFactsEnabled'] is False
    assert len(client.get('/api/pain-regions').json())==48
    assert client.get('/api/reports').status_code==401

def test_invalid_report_and_no_mock(accounts,monkeypatch):
    a,_=accounts
    assert a.post('/api/reports/upload',files={'file':('bad.pdf',b'test','application/pdf')}).status_code==400
    monkeypatch.setattr(main,'MAX_SIZE',10)
    assert a.post('/api/reports/upload',files={'file':('bad.pdf',b'%PDF-'+b'a'*20,'application/pdf')}).status_code==413
    assert a.get('/api/reports').json()==[]

def test_ownership_revision_and_revocation(accounts,monkeypatch):
    a,b=accounts
    original=b'%PDF-1.4 fictional'
    def extract(source_id,name,mime,raw,lang,note):
        doc={'source_id':source_id,'pages':[{'page':1,'text':'Fictional'}]}
        return doc, {'review_id':'test-private-review','revision':0,'report':doc}
    monkeypatch.setattr(main,'extract',extract)
    view={'revision':0,'facts':[],'summary':None,'source_reviewed':False,
          'pain':{'revision':0,'verifiedPainLocations':[],'source_reviewed':False},'evidence':{}}
    monkeypatch.setattr(main,'project',lambda link,rev:view)
    report=a.post('/api/reports/upload',files={'file':('test.pdf',original,'application/pdf')}).json()
    path='/api/reports/'+report['id']
    assert 'review_id' not in report
    assert a.get(report['url']).content==original
    for url in [report['url'],path,path+'/review',path+'/facts',path+'/pain-locations',path+'/summary']:
        assert b.get(url).status_code==404
    assert b.delete(path).status_code==404
    assert b.get('/api/reports').json()==[]
    assert a.post(path+'/source-review',json=dict(revision=9,pages=[],source_checked=True,complete=True)).status_code==409
    assert a.post(path+'/generate').status_code==409
    assert a.delete(path).json()['downstreamDeletion'] is False
    assert a.get(report['url']).status_code==404

def test_session_revocation(accounts):
    a,b=accounts
    assert a.get('/api/auth/me').status_code==200
    a.post('/api/auth/logout')
    assert a.get('/api/reports').status_code==401
    assert b.get('/api/reports').status_code==200


def test_guest_media_isolation_and_stale_revision(accounts,monkeypatch):
    from app.models import Job, ReviewLink, Report, ReportContext, User
    a,b=accounts
    for client in (a,b):
        client.post('/api/auth/logout')
        client.post('/api/auth/guest')
    from contextlib import contextmanager
    with contextmanager(main.app.dependency_overrides[get_db])() as db:
        owner=db.query(User).filter_by(username=a.get('/api/auth/me').json()['username']).one()
        db.add(Report(id='demo',name='Fictional',stored_name='demo.pdf',mime_type='application/pdf',size=1))
        db.add(ReportContext(report_id='demo',language='English'))
        db.add(ReviewLink(report_id='demo',owner=owner.id,source_id='demo',sha256='fictional',
                          review_id='test-review',revision=3,source_language='en',original={},projection={}))
        db.add(Job(id='job',owner=owner.id,report_id='demo',revision=3,review_id='test-review',
                   engine_id='engine',state='ready',languages=['en'],manifest={'media':{'en':{'video':{'path':'video.mp4'}}}}))
        db.commit()
        url='/api/reports/demo/jobs/job/media/en/video'
        monkeypatch.setattr(main,'stream',lambda *args: {'ok':True})
        assert a.get(url).status_code==200
        assert b.get(url).status_code==404
        assert b.get('/api/reports/demo/jobs/job').status_code==404
        db.get(ReviewLink,'demo').revision=4
        db.commit()
        assert a.get(url).status_code==404


def test_guest_isolation(accounts):
    a,b=accounts
    for client in (a,b):
        client.post('/api/auth/logout')
    first=a.post('/api/auth/guest').json()
    second=b.post('/api/auth/guest').json()
    assert first!=second
    assert a.post('/api/auth/guest').json()==first
    assert a.get('/api/auth/me').json()==first
    a.post('/api/auth/logout')
    assert a.get('/api/reports').status_code==401
    assert b.get('/api/auth/me').json()==second

def test_automatic_fact_review_is_source_gated_and_conservative(accounts,monkeypatch):
    client,_=accounts
    states=[
        {'fact_id':'f1','label':'condition','state':'extracted','assertion':'documented',
         'source':{'method':'pdf_text'},'issues':[],'blocked':[],'symptom_id':None,
         'original_quote':'Documented condition','text':'Documented condition','measurement':None},
        {'fact_id':'f2','label':'condition','state':'extracted','assertion':'negated',
         'source':{'method':'pdf_text'},'issues':[],'blocked':[],'symptom_id':None,
         'original_quote':'No condition','text':'No condition','measurement':None},
        {'fact_id':'f3','label':'symptom_type','state':'requires_review','assertion':'documented',
         'source':{'method':'ocr'},'issues':['ocr_check'],'blocked':[],'symptom_id':None,
         'original_quote':'Possible symptom','text':'Possible symptom','measurement':None},
        {'fact_id':'f4','label':'location','state':'requires_review','assertion':'documented',
         'source':{'method':'transcription'},'issues':[],'blocked':['unsupported_association'],
         'symptom_id':None,'original_quote':'Unsupported relation','text':'Unsupported relation',
         'measurement':None},
        {'fact_id':'f5','label':'laboratory','state':'extracted','assertion':'documented',
         'source':{'method':'pdf_text'},'issues':[],'blocked':[],'symptom_id':None,
         'original_quote':'Glucose 5 mmol/L','text':'Glucose 5 mmol/L',
         'measurement':{'name':'Glucose','value':'5','unit':'mmol/L','qualifier':None,
                        'reference_interval':['3','7'],'reference_unit':'mmol/L','flag':None}},
        {'fact_id':'f6','label':'laboratory','state':'requires_review','assertion':'documented',
         'source':{'method':'pdf_text'},'issues':['missing_unit'],'blocked':[],'symptom_id':None,
         'original_quote':'Glucose 5','text':'Glucose 5',
         'measurement':{'name':'Glucose','value':'5','unit':None,'qualifier':None,
                        'reference_interval':None,'reference_unit':None,'flag':None}},
    ]
    state={'review':None,'source_id':None}
    def fake_extract(source_id,name,mime,raw,lang,note):
        state['source_id']=source_id
        report={'source_id':source_id,'pages':[{'page':1,'text':'Fictional source','method':'pdf_text'}]}
        state['review']={'review_id':'automatic-review-test','revision':0,'report':report,
                         'candidates':states,'source_reviewed':False}
        return report,state['review']
    monkeypatch.setattr(main,'extract',fake_extract)
    def fake_project(link,revision):
        review=state['review']
        assert revision==review['revision']
        statuses={'extracted':'pending','requires_review':'pending','verified':'approved',
                  'corrected':'corrected','rejected':'rejected'}
        facts=[]
        evidence={}
        for item in review['candidates']:
            fact_id=item['fact_id']
            facts.append({'id':fact_id,'category':item['label'],'title':item['label'],
                          'value':item['text'],'source':item['original_quote'],
                          'status':statuses[item['state']]})
            evidence[fact_id]={
                'blocked':item['blocked'],'issues':item['issues'],'symptom_id':item['symptom_id'],
                'original_quote':item['original_quote'],'measurement':item['measurement'],
                'source':{'page':1,'start':0,'end':1,'method':item['source']['method']},
            }
        return {'revision':revision,'facts':facts,'evidence':evidence,'summary':None,
                'automatic_review':{'accepted':2,'rejected':2,'left_for_review':2},
                'source_reviewed':review['source_reviewed'],
                'pain':{'revision':revision,'verifiedPainLocations':[]}}
    monkeypatch.setattr(main,'project',fake_project)
    def fake_call(path,data=None,files=None,fields=None):
        if path==main.review_path(type('Link',(),{'review_id':'automatic-review-test'})()):
            return state['review']
        if path.endswith('/automatic-source-validation'):
            raise main.HTTPException(422,'Manual confirmation required')
        if path.endswith('/automatic-review'):
            assert data['revision']==state['review']['revision']
            for item, action in zip(states, ('verified','rejected','requires_review','rejected','verified','requires_review')):
                item['state']=action
            state['review']['revision']+=4
            return state['review']
        if path.endswith('/decisions'):
            candidate=next(item for item in state['review']['candidates'] if item['fact_id']==data['fact_id'])
            candidate['state']=data['action']
            state['review']['revision']+=1
            return state['review']
        raise AssertionError(f'Unexpected adapter call: {path}')
    monkeypatch.setattr(main,'call',fake_call)
    report=client.post('/api/reports/upload',
        files={'file':('fictional.pdf',b'%PDF-fictional','application/pdf')}).json()
    endpoint=f"/api/reports/{report['id']}/auto-review"
    assert client.post(endpoint).status_code==409
    state['review']['source_reviewed']=True
    response=client.post(endpoint)
    assert response.status_code==200
    data=response.json()
    assert data['automatic_review']=={'accepted':2,'rejected':2,'left_for_review':2}
    assert {fact['id']:fact['status'] for fact in data['facts']}=={
        'f1':'approved','f2':'rejected','f3':'pending','f4':'rejected',
        'f5':'approved','f6':'pending',
    }
