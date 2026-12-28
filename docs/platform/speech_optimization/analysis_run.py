"""Instrument the real in-process MedStory API. Only fictional input is supported."""
import hashlib, json, os, sys, time
from pathlib import Path
from functools import wraps

ROOT = Path(__file__).resolve().parent
ENGINE = ROOT.parents[2]/'hakathons'
sys.path.insert(0,str(ENGINE))
os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',HF_HUB_DISABLE_TELEMETRY='1')
clock = time.perf_counter_ns
started = clock()
from fastapi.testclient import TestClient
from medstory import api, clinical, planning, experimental, gateway, storytelling
import torch
imported = clock()
times = {}
def save(path, data):
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2),'utf8')

def timed(module,name,key):
    original = getattr(module,name)
    @wraps(original)
    def measured(*args,**kwargs):
        start=clock()
        try:
            return original(*args,**kwargs)
        finally:
            times[key]=times.get(key,0)+clock()-start
    setattr(module,name,measured)

timed(api,'read_document','pdf')
timed(experimental.ExperimentalExtractor,'extract','neural')
timed(api,'structured','structured')
timed(clinical,'laboratory','lab')
timed(clinical,'condition_mentions','condition')
timed(clinical,'relations','relations')
timed(planning,'retrieve','knowledge')
timed(api,'understand','understand')
timed(api,'story','story')
timed(gateway,'candidates_for','candidates')

def call(client, url, payload=None, **kwargs):
    response = client.get(url) if payload is None else client.post(url,json=payload,**kwargs)
    if not response.is_success:
        raise RuntimeError(f'{url.split("/")[-1]} {response.status_code} {response.text[:240]}')
    return response.json()['data']

def review_case(client,case,folder):
    times.clear()
    start=clock()
    content = (ROOT/case['path']).read_bytes()
    assert hashlib.sha256(content).hexdigest()==case['sha256']
    sid='MS-SPEECH-973-'+case['id']
    response=client.post('/v1/documents',files={'file':(case['id']+'.pdf',content,'application/pdf')},
                       data=dict(source_id=sid,language=case['lang'],mode='experimental',fact_review='true'))
    response.raise_for_status()
    route='/v1/fact-reviews/'+response.json()['data']['review_id']
    initial=call(client,route)
    ready=clock()
    page=initial['report']['pages'][0]
    assert page['method']==('ocr' if case['scan'] else 'pdf_text')
    print(case['id'],folder.name,'review',round((ready-start)/1e9,4),page['method'],flush=True)
    source_text=case['source']
    # Use the exact original text of the fictional page if OCR differs.
    same=' '.join(page['text'].split())==' '.join(source_text.split())
    pages=[dict(page=1,text=page['text'] if same else source_text)]
    source_review=dict(revision=0,complete=True,source_checked=True,pages=pages)
    review=call(client,route+'/source-review',source_review)
    decisions=[]
    accepted=set()
    candidates=review['candidates']
    for item in sorted(candidates,key=lambda x:bool(x['symptom_id'])):
        label=item['label']
        quote=item['text']
        lab=item['measurement']
        allowed={'condition':[case['diagnosis']],'symptom_type':case['symptoms'],
                 'location':[case['site']],'body_region':[case['region']],'follow_up':[case['lines'][-1]]}
        accept=quote in allowed.get(label,[]) and item['assertion'] in ('documented',None)
        if lab:
            accept=[lab[k] for k in ('name','value','unit','reference_interval')] in case['labs']
        if item['symptom_id']:
            accept=accept and item['symptom_id'] in accepted
        accept=accept and not item['blocked']
        decision=dict(revision=review['revision'],fact_id=item['fact_id'],action='verified' if accept else 'rejected',source_checked=True)
        if accept:
            accepted.add(item['fact_id'])
            if lab:
                decision.update(checked_fields=sorted(gateway.LAB_FIELDS),decimal_checked=True)
        review=call(client,route+'/decisions',decision)
        decisions.append(decision)
    facts=call(client,'/v1/verified-facts/'+review['review_id'])
    analysis=clock()
    pain_ids={f['fact_id'] for f in facts['facts'] if f['label']=='symptom_type' and f['text'] in ('pain','ألم')}
    sites=[f['text'] for f in facts['facts'] if f['label']=='location' and f['symptom_id'] in pain_ids]
    body=clock()
    request=dict(revision=facts['revision'],strategy='template')
    info=call(client,route+'/understanding',request)
    summarized=clock()
    plan=call(client,route+'/publication',request)
    published=clock()
    source=dict(fictional=True,simulated_review=True,clinical_validation=False,source_id=sid,
                sha256=case['sha256'],source_review=source_review,pages=pages,decisions=decisions)
    payload=dict(verified_facts=facts,video_plan=plan,source=source,languages=[case['lang']])
    labels=[(f['label'],f['text'] or f['measurement']['name']) for f in facts['facts']]
    print(case['id'],labels,'sites',sites,flush=True)
    expected=[('condition',case['diagnosis']),('location',case['site']),('follow_up',case['lines'][-1])]
    expected.extend(('symptom_type',s) for s in case['symptoms'])
    expected.extend(('laboratory',lab[0]) for lab in case['labs'])
    missing=[x for x in expected if x not in labels]
    stages=dict(upload=0,pdf=times['pdf'],entities=times['neural']+times['condition'],
                symptoms=times['structured']-times['condition']-times['lab'],labs=times['lab'],
                validation=analysis-start-times['pdf']-times['neural']-times['structured'],
                summary=times['understand']-times['knowledge'],knowledge=times['knowledge'],story=times['story'])
    # Upload ends when the API enters document ingestion. Time the boundary directly.
    stages['upload']=times['ingestion_start']-start
    stages['validation']-=stages['upload']
    save(folder/'review.json',dict(initial=initial,review=review,understanding=info,source_transcribed=not same))
    save(folder/'payload.json',payload)
    save(folder/'analysis.json',dict(start_ns=start,ready_ns=ready,analysis_ns=analysis,body_ns=body,
         summary_ns=summarized,published_ns=published,stages_ns=stages,raw_ns=times,sites=sites,missing=missing,
         method=page['method'],source_transcribed=not same,accepted=len(accepted),rejected=len(decisions)-len(accepted),
         initial_candidates=len(initial['candidates']),summary=info['summary'][case['lang']]))
    if missing:
        print('Missing',missing,flush=True)

original=api.read_document
def read_document(*args,**kwargs):
    times['ingestion_start']=clock()
    return original(*args,**kwargs)
api.read_document=read_document

def main():
    cases=json.loads((ROOT/'reports/cases.json').read_text('utf8'))
    with TestClient(experimental.app) as client:
        health=call(client,'/health')
        assert health['device'].startswith('cuda') and health['model_status']=='experimental' and health['ocr_ready']
        torch.cuda.synchronize()
        init=clock()
        save(ROOT/'model.json',dict(health=health,import_ns=imported-started,initialization_ns=init-imported,
             checkpoint=experimental.SETTINGS,device=torch.cuda.get_device_name(0),clock=time.get_clock_info('perf_counter').implementation))
        print('Model loaded',round((init-imported)/1e9,3),flush=True)
        for case in cases:
            for mode in (('production',) if '--production' in sys.argv else ('original','optimized')):
                folder=ROOT/case['id']/mode
                folder.mkdir(parents=True,exist_ok=True)
                review_case(client,case,folder)
                if '--interactive' in sys.argv:
                    print('READY',case['id'],mode,flush=True)
                    if sys.stdin.readline().strip()!='continue':
                        return

if __name__=='__main__':
    main()
