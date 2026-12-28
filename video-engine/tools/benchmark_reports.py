"""Run in the medical environment. Only synthetic PDFs are accepted by this benchmark."""
from pathlib import Path
import hashlib
import json
import subprocess
import sys
import time

import pymupdf
from fastapi.testclient import TestClient

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT.parent/'medical-ai'))
from medstory.api import create_app
from medstory.experimental import ExperimentalExtractor, SETTINGS
from medstory.gateway import LAB_FIELDS

REPORTS={
    'renal':(['Type 2 diabetes mellitus','Chronic kidney disease'],
             [('Fasting glucose','148','mg/dL',['72','100']),('Serum creatinine','1.9','mg/dL',['0.7','1.2'])]),
    'cardiac':(['Myocardial infarction'],[('Troponin I','37','ng/L',['0','15'])]),
    'cerebral':(['Ischemic stroke'],[('Fasting glucose','96','mg/dL',None)]),
}


def post(client,route,**kwargs):
    response=client.post(route,**kwargs)
    if not response.is_success:
        raise ValueError(f'{route} {response.status_code} {response.text[:300]}')
    return response.json()['data']


def pdf(name,folder):
    conditions,labs=REPORTS[name]
    lines=['FICTIONAL REPORT - SIMULATED TEST ONLY',f'Case MS-V4-{name}']
    lines.extend('Documented condition: '+condition+'.' for condition in conditions)
    for test,value,unit,interval in labs:
        line=f'{test} {value} {unit}'
        if interval:
            line+=' ('+' - '.join(interval)+')'
        lines.append(line)
    with pymupdf.open() as doc:
        page=doc.new_page(width=720,height=510)
        for i,line in enumerate(lines):
            page.insert_text((40,48+i*42),line,fontsize=16)
        data=doc.tobytes()
    (folder/'fictional.pdf').write_bytes(data)
    return data


def extract(client,name,data,stage):
    conditions,labs=REPORTS[name]
    source_id='MS-V4-'+name
    start=time.perf_counter()
    doc=post(client,'/v1/documents',files={'file':('fictional.pdf',data,'application/pdf')},
             data={'source_id':source_id,'language':'en','mode':'experimental','fact_review':'true'})
    stage['extraction']=time.perf_counter()-start
    start=time.perf_counter()
    token=doc['review_id']
    route='/v1/fact-reviews/'+token
    pages=[{k:row[k] for k in ('page','text')} for row in doc['pages']]
    source_review=dict(revision=0,complete=True,source_checked=True,pages=pages)
    review=post(client,route+'/source-review',json=source_review)
    decisions=[]
    for item in review['candidates']:
        lab=item.get('measurement')
        if lab:
            accept=any((lab['name'],lab['value'],lab['unit'],lab['reference_interval'])==test for test in labs)
        else:
            accept=(item.get('text') or '').casefold() in {c.casefold() for c in conditions}
            accept=accept and item.get('assertion')=='documented'
        decision=dict(revision=review['revision'],fact_id=item['fact_id'],
                      action='verified' if accept and not item['blocked'] else 'rejected',source_checked=True)
        if lab and decision['action']=='verified':
            decision['checked_fields']=sorted(LAB_FIELDS)
            if 'possible_missing_decimal' in item['issues']:
                decision['decimal_checked']=True
        review=post(client,route+'/decisions',json=decision)
        decisions.append(decision)
    facts=client.get('/v1/verified-facts/'+token).json()['data']
    stage['verification_gateway']=time.perf_counter()-start
    accepted=[f['text'] or f['measurement']['name'] for f in facts['facts']]
    print(name,accepted,flush=True)
    if len(accepted)!=len(conditions)+len(labs):
        raise ValueError(f'Incomplete fictional extraction {name} {accepted}')
    start=time.perf_counter()
    plan=post(client,route+'/publication',json={'revision':facts['revision']})
    stage['story_planning']=time.perf_counter()-start
    source=dict(fictional=True,simulated_review=True,clinical_validation=False,source_id=source_id,
                sha256=hashlib.sha256(data).hexdigest(),pages=pages,source_review=source_review,decisions=decisions)
    return dict(languages=['en'],source=source,verified_facts=facts,video_plan=plan)


def save(path,data):
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf8')


def main():
    output=ROOT/'preview/visual-quality-approval-v4/benchmark-results'
    output.mkdir(parents=True,exist_ok=True)
    for name in REPORTS:
        folder=output/name
        folder.mkdir(exist_ok=False)
        data=pdf(name,folder)
        start=time.perf_counter()
        app=create_app(experimental=lambda: ExperimentalExtractor(dict(SETTINGS,device='cpu')))
        with TestClient(app) as client:
            startup=time.perf_counter()-start
            for mode in ('cold','warm'):
                stage={'extractor_startup':startup if mode=='cold' else 0}
                started=time.perf_counter()
                request=extract(client,name,data,stage)
                dest=folder/mode
                dest.mkdir(exist_ok=True)
                save(dest/'request.json',request)
                stage['medical_wall']=time.perf_counter()-started+stage['extractor_startup']
                save(dest/'medical.json',stage)
            if '--extract-only' not in sys.argv:
                subprocess.run([str(ROOT/'.venv/Scripts/python.exe'),str(ROOT/'tools/benchmark_video.py'),
                                str(folder)],check=True,cwd=ROOT)


if __name__=='__main__':
    main()
