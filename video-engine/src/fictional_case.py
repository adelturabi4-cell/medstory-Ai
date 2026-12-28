"""Build a new fictional case using the original isolated, read-only AI implementation."""
from pathlib import Path
import sys,json,hashlib
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from fastapi.testclient import TestClient
from medstory.api import create_app
from medstory.experimental import ExperimentalExtractor,SETTINGS
from medstory.gateway import LAB_FIELDS
import pymupdf

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'cases'/'demo-042'
lines=['FICTIONAL REPORT - TEST ONLY','Emergency department findings',
       'Confirmed myocardial infarction and ischemic stroke.',
       'Nausea for two hours. No headache.',
       'Potassium 4.3 mmol/L (3.6 - 5.2)','Troponin I 27 ng/L (0 - 15)',
       'Follow up with your clinician.']
expected={'myocardial infarction':'documented','ischemic stroke':'documented','Nausea':'documented',
          'for two hours':'documented','headache':'negated','Follow up with your clinician.':None}
labs={'Potassium':('4.3','mmol/L',['3.6','5.2']),'Troponin I':('27','ng/L',['0','15'])}
def build():
    OUT.mkdir(parents=True,exist_ok=True)
    with pymupdf.open() as doc:
        page=doc.new_page(width=750,height=510)
        for i,line in enumerate(lines):page.insert_text((38,56+i*49),line,fontsize=17)
        raw=doc.tobytes()
    (OUT/'report.pdf').write_bytes(raw)
    app=create_app(experimental=lambda:ExperimentalExtractor(dict(SETTINGS,device='cpu')))
    with TestClient(app) as client:
        def post(path,**kwargs):
            resp=client.post(path,**kwargs)
            resp.raise_for_status()
            return resp.json()['data']
        doc=post('/v1/documents',files={'file':('report.pdf',raw,'application/pdf')},
                     data={'source_id':'DEMO-042','language':'en','fact_review':'true','mode':'experimental'})
        token=doc['review_id']
        route='/v1/fact-reviews/'+token
        review=client.get(route).json()['data']
        pages=[dict(page=x['page'],text=x['text']) for x in doc['pages']]
        assert pages[0]['text'].splitlines()==lines
        source_review=dict(revision=0,complete=True,source_checked=True,pages=pages)
        review=post(route+'/source-review',json=source_review)
        decisions=[]
        for candidate in sorted(review['candidates'],key=lambda x:bool(x['symptom_id'])):
            lab=candidate['measurement']
            if lab:
                approved=labs.get(lab['name'])==(lab['value'],lab['unit'],lab['reference_interval'])
            else:
                approved=candidate['text'] in expected and candidate['assertion']==expected[candidate['text']]
            if candidate['symptom_id']:
                parent=next(x for x in review['candidates'] if x['fact_id']==candidate['symptom_id'])
                approved=approved and parent['text']=='Nausea'
            decision=dict(revision=review['revision'],fact_id=candidate['fact_id'],
                          action='verified' if approved and not candidate['blocked'] else 'rejected',source_checked=True)
            if lab and decision['action']=='verified':decision['checked_fields']=sorted(LAB_FIELDS)
            review=post(route+'/decisions',json=decision)
            decisions.append(decision)
        facts=client.get('/v1/verified-facts/'+token).json()['data']
        print([(x['text'] or x['measurement']['name'],x['assertion']) for x in facts['facts']])
        assert len(facts['facts'])==len(expected)+len(labs)
        plan=post(route+'/publication',json={'revision':facts['revision']})
        facts['review_id']='fictional-demo-042'
        source=dict(fictional=True,simulated_review=True,clinical_validation=False,source_id='DEMO-042',
                    sha256=hashlib.sha256(raw).hexdigest(),pages=pages,source_review=source_review,decisions=decisions)
        for name,item in [('source',source),('verified_facts',facts),('video_plan',plan)]:
            (OUT/(name+'.json')).write_text(json.dumps(item,ensure_ascii=False,indent=2),'utf8')
        print('Approved fictional case',len(plan['scenes']),'scenes')
if __name__=='__main__':build()
