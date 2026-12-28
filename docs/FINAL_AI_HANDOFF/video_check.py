from pathlib import Path
import sys,json,time,hashlib,copy,io,wave
root=Path(__file__).resolve().parent
engine=root.parents[1]
sys.path.insert(0,str(engine/'MedStory-VideoEngine/src'))
import service,voice,video
from fastapi.testclient import TestClient
import numpy as np

def save(name,data):
    (root/name).write_text(json.dumps(data,ensure_ascii=False,indent=2),'utf8')
def get(url,status=200):
    r=client.get(url)
    assert r.status_code==status,(url,r.status_code)
    assert 'no-store' in r.headers['cache-control']
    return r
def submit(data,status=202):
    r=client.post('/v1/jobs',json=data)
    assert r.status_code==status,(r.status_code,r.text[:200])
    return r.json()
def wait(data):
    state=submit(data)
    path='/v1/jobs/'+state['job_id']
    print('Submitted',state['state'],flush=True)
    get(path+'/manifest',409)
    history=[]
    start=time.monotonic()
    while time.monotonic()-start<300:
        row=get(path+'/progress').json()
        if not history or row['phase']!=history[-1]['phase']:
            print(row['phase'],row['elapsed_seconds'],flush=True)
        history.append(row)
        if row['state'] in ('ready','failed'):
            break
        time.sleep(.5)
    save('progress.json',history)
    assert row['state']=='ready',row
    manifest=get(path+'/manifest').json()
    assert row['frames']['en']['submitted']==row['frames']['en']['total']
    assert any(0<r['frames'].get('en',{}).get('submitted',0)<row['frames'].get('en',{}).get('total',0) for r in history)
    return path,manifest
def verify_media(path,manifest,lang):
    item=manifest['media'][lang]
    for file in [item['video'],item['audio'],item['transcript'],*item['subtitles'].values()]:
        data=get(path+'/media/'+file['path']).content
        assert hashlib.sha256(data).hexdigest()==file['sha256']
    r=client.get(path+'/media/'+item['video']['path'],headers={'Range':'bytes=0-99'})
    assert r.status_code==206 and len(r.content)==100
    get(path+'/media/unknown.wav',404)
    audio=get(path+'/described-audio/'+lang).content
    with wave.open(io.BytesIO(audio)) as reader:
        assert reader.getframerate()==48000
        samples=reader.readframes(reader.getnframes())
    cursor=0
    for scene in item['scenes']:
        chunk=voice.read_audio(service.JOBS/path.split('/')[-1]/'media'/scene['audio']).tobytes()
        offset=samples.index(chunk,cursor)
        assert offset>cursor and np.frombuffer(samples[cursor:offset],dtype='<i2').any()
        cursor=offset+len(chunk)
    assert cursor==len(samples)
    print('Verified',lang,item['frames'],item['cue_count'],'description bytes',len(audio),flush=True)
    return item
data=json.loads((root/'fictional_job.json').read_text('utf8'))
with TestClient(service.app) as client:
    save('media-openapi.json',service.app.openapi())
    get('/health')
    get('/v1/jobs/unknown',404)
    for section,key in [('source','fictional'),('source','simulated_review'),('source','clinical_validation')]:
        bad=copy.deepcopy(data)
        del bad[section][key]
        submit(bad,422)
    bad=copy.deepcopy(data)
    bad['video_plan']['scenes'][0]['narration_en']='Unapproved text.'
    submit(bad,422)
    bad=copy.deepcopy(data)
    bad['languages']=['en','en']
    submit(bad,422)
    print('Invalid submissions rejected',flush=True)
    path,manifest=wait(data)
    assert set(manifest['media'])=={'en'}
    item=verify_media(path,manifest,'en')
    get(path+'/described-audio/ar',404)
    assert '162' in get(path+'/media/'+item['transcript']['path']).text
    print('Fresh job',manifest['total_generation_seconds'],flush=True)
    save('fresh_manifest.json',manifest)
    examples=json.loads((root/'REQUEST_RESPONSE_EXAMPLES.json').read_text('utf8'))
    examples['media_job']=dict(request=data,response=dict(state='ready',job_id='<job_id>',media=item))
    save('REQUEST_RESPONSE_EXAMPLES.json',examples)
    print('Complete',flush=True)
