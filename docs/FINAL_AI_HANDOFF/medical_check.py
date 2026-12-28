from pathlib import Path
import sys,json,hashlib
root=Path(__file__).resolve().parent
engine=root.parents[1]
sys.path.insert(0,str(engine))
from medstory.experimental import app
from fastapi.testclient import TestClient
from medstory.gateway import LAB_FIELDS
from medstory.body_map import REGIONS, ALIASES
import pymupdf
from PIL import Image
from io import BytesIO
platform=engine.parent/'MedStory-Platform'
reports=platform/'docs/final_benchmark/reports'
def save(name,data):
    (root/name).write_text(json.dumps(data,ensure_ascii=False,indent=2),'utf8')
def call(url,body=None,status=200):
    r=client.get(url) if body is None else client.post(url,json=body)
    assert r.status_code==status,(url.split('/')[-1],r.status_code,r.text[:160])
    return r.json()['data']
def upload(name,data,language='en',kind='pdf'):
    r=client.post('/v1/documents',files={'file':(name+'.'+kind,data,'application/pdf' if kind=='pdf' else 'image/'+kind)},
         data=dict(source_id=name,language=language,mode='experimental',fact_review='true'))
    assert r.status_code==200,r.text[:200]
    return r.json()['data']
def pdf(lines):
    d=pymupdf.open()
    p=d.new_page(width=660,height=480)
    for i,t in enumerate(lines):
        p.insert_text((35,40+35*i),t,fontsize=15)
    return d.tobytes()
def review(doc):
    path='/v1/fact-reviews/'+doc['review_id']
    data=call(path)
    source=dict(revision=0,complete=True,source_checked=True,pages=[dict(page=p['page'],text=p['text']) for p in doc['pages']])
    updated=call(path+'/source-review',source)
    return path,source,updated
def decide(path,review,action,extra=None):
    decisions=[]
    for f in review['candidates']:
        step=dict(revision=review['revision'],fact_id=f['fact_id'],action=action(f),source_checked=True)
        if f['measurement'] and step['action']!='rejected':
            step.update(checked_fields=sorted(LAB_FIELDS),decimal_checked=True)
            if step['action']=='corrected':
                step['correction']=extra
        review=call(path+'/decisions',step)
        decisions.append(step)
    return review,decisions
def example(name,req,res):
    examples[name]=dict(request=req,response=res)
examples={}
with TestClient(app) as client:
    health=call('/health')
    assert health['model_status']=='experimental' and health['ocr_ready']
    save('medical-openapi.json',app.openapi())
    print('Health',health,flush=True)
    namespace={}
    exec((platform/'backend/app/pain.py').read_text('utf8'),namespace)
    assert set(REGIONS)==set(namespace['REGIONS'])
    save('BODY_MAP_MAPPING.json',dict(patient_side=True,regions=REGIONS,aliases=ALIASES,anchors=namespace['REGIONS']))
    print('Platform IDs',len(REGIONS))
    for id,lang,method in [('R1','en','pdf_text'),('R2','ar','ocr'),('R4','mixed','pdf_text')]:
        doc=upload('Handoff-'+id,(reports/(id+'.pdf')).read_bytes(),lang)
        page=doc['pages'][0]
        assert page['method']==method and page['condition_mentions'] and len(page['laboratory'])==2
        assert all(page['text'][f['start']:f['end']]==f['text'] for f in page['mentions'])
        print(id,lang,method,page['quality']['warnings'])
        if id=='R2':
            assert page['ocr_evidence']['readings']
            example('arabic_scan',dict(file='R2.pdf',mode='experimental',language=lang,fact_review=True),
                    dict(method=page['method'],quality=page['quality'],labs=page['laboratory']))
    for kind in ('png','jpeg'):
        im=Image.open(reports/'R3.png').convert('RGB')
        stream=BytesIO()
        im.save(stream,format=kind.upper())
        doc=upload('Image-'+kind,stream.getvalue(),'en',kind)
        assert doc['pages'][0]['method']=='ocr' and doc['pages'][0]['condition_mentions']
        print(kind,'OCR passed')
    for text,expected in [('Pain in the left knee. Pain in the lower back.',['left_knee','lower_back']),
                          ('ألم في اليد اليسرى. ألم في أسفل الظهر.',['left_hand','lower_back']),
                          ('No chest pain. Diagnosis: Myocardial infarction.',[]),
                          ('Pain in both feet.',['left_foot','right_foot']),('Pain in the arm.',[]),
                          ('History of pain in the left knee. No chest pain.',[]),
                          ('Pain in the right foot. Fatigue.',['right_foot'])]:
        req=dict(text=text,mode='experimental',source_id='written-note')
        res=call('/v1/symptoms/pain-locations',req)
        print('Manual',text,res['painLocations'])
        assert res['painLocations']==expected
        if expected:
            assert all(x['review_status']=='pending' and text[x['start']:x['end']]==x['text'] for x in res['evidence'])
            example('written_pain',req,res)
    for region,terms in REGIONS.items():
        raw='Pain in the '+terms[0]+'.'
        result=call('/v1/symptoms/pain-locations',dict(source_id='region-check',text=raw,mode='experimental'))
        assert result['painLocations']==[region],(raw,result['painLocations'])
    print('All 48 English platform sites matched')
    note=dict(source_id='written-statement',text='Pain in the left knee. Pain in the lower back.',mode='experimental')
    patient=call('/v1/symptom-reviews',note)
    path,source,rev=review(patient['report'] | {'review_id':patient['review_id']})
    rev,steps=decide(path,rev,lambda f:'verified' if not f['blocked'] else 'rejected')
    assert call(path+'/pain-locations')['verifiedPainLocations']==['left_knee','lower_back']
    result=call(path+'/publication',dict(revision=rev['revision']))
    assert 'left knee' in str(result)
    example('written_review',note,dict(source_review=source,decisions=steps,plan=result))
    print('Written symptom review and publication passed')
    req=dict(text='Pain in the left knee 6/10 for three days radiating to the left foot. No fever. History of type 2 diabetes.',mode='experimental',source_id='written-2')
    res=call('/v1/symptoms',req)
    print('Clinical',[(m['text'],m['label'],m['assertion']) for m in res['mentions']])
    assert {'duration','pain_severity','spread'}<={m['label'] for m in res['mentions']}
    assert {'historical','negated'}<={m['assertion'] for m in res['mentions']}
    example('symptoms',req,res)
    req=dict(sources=[dict(source_id='timeline',source_kind='document',page=1,text='2026-06-12 review\n2026-03-04 visit\ndate unknown')])
    res=call('/v1/timeline',req)
    assert [e['event_date'] for e in res['events']]==['2026-03-04','2026-06-12',None]
    example('timeline',req,res)
    assert client.post('/v1/documents',files={'file':('x.pdf',b'invalid','application/pdf')},data={'source_id':'bad'}).status_code==422
    call('/v1/symptoms',dict(text='',source_id='bad',mode='experimental'),422)
    data=pdf(['Fictional report for testing only','Laboratory results','Fasting glucose 147 mg/dL (70 - 99)','Potassium 4.2 mmol/L (3.5 - 5.1)'])
    doc=upload('Lab-only',data)
    path,source,rev=review(doc)
    assert call(path+'/pain-locations')['painLocations']==[]
    correction=dict(value='148',unit='mg/dL',reference_interval=['70','99'])
    rev,steps=decide(path,rev,lambda f:'corrected' if f['measurement'] and f['measurement']['name']=='Fasting glucose' else 'rejected',correction)
    call(path+'/decisions',steps[0],409)
    call(path+'/publication',dict(revision=0),409)
    view=call(path+'/platform?revision='+str(rev['revision']))
    assert '148' in view['summary']['en'] and '4.2' not in view['summary']['en']
    assert any(x['before']['measurement'] and x['before']['measurement']['value']=='147' for x in rev['history'])
    example('lab_decisions',steps,view)
    print('Lab-only, correction, rejection, stale requests passed')
    lines=['Fictional report for testing only','Clinical history','Diagnosis: Type 2 diabetes mellitus.',
           'Patient reports pain in the left knee.','Patient reports pain in the lower back.',
           'Laboratory results','Fasting glucose 162 mg/dL (70 - 99)','Recorded follow-up','Follow up with your clinician.']
    data=pdf(lines)
    (root/'fictional.pdf').write_bytes(data)
    doc=upload('Readiness-8426',data)
    path,source,rev=review(doc)
    assert call(path+'/pain-locations')['painLocations']==['left_knee','lower_back']
    assert call(path+'/pain-locations')['verifiedPainLocations']==[]
    call(path+'/publication',dict(revision=rev['revision']),422)
    expected={'Type 2 diabetes mellitus','pain','left knee','lower back','back','knee','Follow up with your clinician.'}
    rev,steps=decide(path,rev,lambda f:'verified' if not f['blocked'] and (f['text'] in expected or f['measurement'] and f['measurement']['value']=='162') else 'rejected')
    revision=rev['revision']
    view=call(path+'/platform?revision='+str(revision))
    assert view['pain']['verifiedPainLocations']==['left_knee','lower_back']
    call(path+'/platform?revision=0',status=409)
    summary=call(path+'/understanding',dict(revision=revision))
    assert summary['summary']==view['summary'] and '162' in summary['summary']['ar']
    facts=call('/v1/verified-facts/'+doc['review_id'])
    plan=call(path+'/publication',dict(revision=revision,strategy='template'))
    assert '162' in str(plan)
    payload=dict(source=dict(fictional=True,simulated_review=True,clinical_validation=False,source_id=doc['source_id'],
              sha256=hashlib.sha256(data).hexdigest(),pages=source['pages'],source_review=source,decisions=steps),
              verified_facts=facts,video_plan=plan,languages=['en'])
    payload['verified_facts']['review_id']='0'*48
    save('fictional_job.json',payload)
    example('reviewed_pain',dict(revision=revision),view['pain'])
    example('summary',dict(revision=revision),summary['summary'])
    for key,value in examples.items():
        if key=='lab_decisions':
            value['response'].pop('evidence',None)
    save('REQUEST_RESPONSE_EXAMPLES.json',examples)
    print('Verified publication ready',len(plan['scenes']),'scenes')
