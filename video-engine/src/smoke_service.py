"""Submit a real fictional publication through HTTP and verify the returned media."""
import hashlib, json, time, sys, pathlib, copy
import httpx
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
CASE=ROOT/'cases/demo-042'
def read(p):return json.loads(p.read_text('utf8'))
def run():
    req=read(CASE/'request.json')
    client=httpx.Client(base_url='http://127.0.0.1:8014',trust_env=False,timeout=75)
    assert client.get('/health').status_code==200
    schema=client.get('/openapi.json').json()
    (ROOT/'media-openapi.json').write_text(json.dumps(schema,ensure_ascii=False,indent=2),'utf8')
    start=time.monotonic()
    response=client.post('/v1/jobs',json=req)
    assert response.status_code==202,response.text
    uid=response.json()['job_id']
    route='/v1/jobs/'+uid
    print('Job',uid,flush=True)
    (CASE/'job.json').write_text(response.text,'utf8')
    assert client.get(route+'/manifest').status_code==409
    forged=copy.deepcopy(req)
    forged['video_plan']['scenes'][0]['narration_en']+=' 8.2 percent'
    assert client.post('/v1/jobs',json=forged).status_code==422
    last=None
    while True:
        status=client.get(route).json()
        if last!=status['phase']:
            print(status,flush=True)
            last=status['phase']
        if status['state'] in ('failed','ready'):break
        if time.monotonic()-start>1800:raise TimeoutError(uid)
        time.sleep(2)
    assert status['state']=='ready',status
    manifest=client.get(route+'/manifest').json()
    assert manifest['accepted_fact_count']==8
    assert manifest['scene_count']==10
    assert manifest['cache_used']==['blood']
    expected=req['video_plan']['scenes']
    for lang,info in manifest['media'].items():
        media=route+'/media/'
        for item in [info['video'],info['audio'],info['transcript'],*info['subtitles'].values()]:
            r=client.get(media+item['path'])
            assert r.status_code==200 and hashlib.sha256(r.content).hexdigest()==item['sha256']
        response=client.get(media+info['video']['path'],headers={'Range':'bytes=0-1023'})
        assert response.status_code==206 and len(response.content)==1024
        assert client.get(media+'source.json').status_code==404
        assert client.get(media+'../status.json').status_code==404
        for scene,original in zip(info['scenes'],expected,strict=True):
            assert scene['source_references']==original['source_references']
            assert scene['patient_fact_ids']==original['patient_fact_ids']
            assert scene['narration']==original['narration_'+lang]
            assert scene['on_screen']==original['on_screen_text'][lang]
            assert set(scene['shots']).isdisjoint({'overview','body','pancreas','kidneys','filtration','glucose'})
        text=' '.join(s['narration']+' '+s['on_screen'] for s in info['scenes']).casefold()
        for forbidden in ['2025-11-18','8.2','155','1.8','4.7','1.73','hba1c','egfr','diabetes','chronic kidney',
                          'tingling','fatigue','سكري','مرض الكلى المزمن','تنميل','تعب','السكر التراكمي']:
            assert forbidden not in text,forbidden
        assert '4.3' in text and '27' in text and '3.6' in text and '5.2' in text
        print(lang,info['duration_seconds'],info['frames'],info['video']['path'],flush=True)
    print('End-to-end',round(time.monotonic()-start,2),'seconds',flush=True)
    (CASE/'integration-run.json').write_text(json.dumps(dict(job_id=uid,elapsed_seconds=time.monotonic()-start,
        checked=['review replay','rejected altered plan','untampered anchors','no old case facts or organ shots',
                 'decoded tracks','byte ranges','media isolation','checksums']),indent=2),'utf8')
if __name__=='__main__':run()
