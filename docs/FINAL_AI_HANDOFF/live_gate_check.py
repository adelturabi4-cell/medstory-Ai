"""Check the live validation branch using only a synthetic report and no speech requests."""
from pathlib import Path
import sys,json,copy,hashlib
import httpx
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root.parents[1]/'MedStory-VideoEngine/src'))
import service
payload=json.loads((root/'fictional_job.json').read_text('utf8'))
pdf=(root/'fictional.pdf').read_bytes()
with httpx.Client(base_url='http://127.0.0.1:8012',trust_env=False,timeout=30) as client:
    def call(route,body=None):
        r=client.get(route) if body is None else client.post(route,json=body)
        assert r.status_code==200,r.status_code
        return r.json()['data']
    response=client.post('/v1/documents',files={'file':('fictional.pdf',pdf,'application/pdf')},
                         data=dict(source_id=payload['source']['source_id'],mode='experimental',language='en',fact_review='true'))
    response.raise_for_status()
    token=response.json()['data']['review_id']
    path='/v1/fact-reviews/'+token
    review=call(path+'/source-review',payload['source']['source_review'])
    for decision in payload['source']['decisions']:
        review=call(path+'/decisions',decision)
    facts=call('/v1/verified-facts/'+token)
    plan=call(path+'/publication',dict(revision=facts['revision']))
    source=dict(fictional=False,sha256=hashlib.sha256(pdf).hexdigest(),source_id=review['report']['source_id'],
                pages=payload['source']['pages'],source_review=payload['source']['source_review'],
                decisions=[entry['decision'] for entry in review['history']])
    data=dict(verified_facts=facts,video_plan=plan,source=source,languages=['en'])
    service.validate(service.JobRequest(**data))
    bad=copy.deepcopy(data)
    bad['source']['pages'][0]['text']+='Altered'
    try:
        service.validate(service.JobRequest(**bad))
    except ValueError:
        pass
    else:
        raise AssertionError('Altered source accepted')
    changed=copy.deepcopy(source['source_review'])
    changed['revision']=facts['revision']
    call(path+'/source-review',changed)
    try:
        service.validate(service.JobRequest(**data))
    except ValueError:
        pass
    else:
        raise AssertionError('Stale revision accepted')
    print('Live gate accepted the current synthetic review and rejected source tampering and stale revisions. No speech requests.')
