"""Exercise private localhost services with synthetic data and a one-shot worker fault."""
import json,os,sys,threading,time,subprocess,hashlib,secrets,io,wave
from pathlib import Path
import httpx,uvicorn
root=Path(__file__).resolve().parent
engine=root.parents[1]
sys.path.insert(0,str(engine/'MedStory-VideoEngine/src'))
import service,voice
token=secrets.token_hex(32)
os.environ['MEDSTORY_MEDIA_TOKEN']=token
os.environ['MEDSTORY_TTS_PROVIDER']='azure'
os.environ['MEDSTORY_AZURE_BATCH']='1'
os.environ['HF_HUB_OFFLINE']='1'
os.environ['TRANSFORMERS_OFFLINE']='1'
urls=['http://127.0.0.1:18112','http://127.0.0.1:18114']
def save(name,data):
    (root/name).write_text(json.dumps(data,ensure_ascii=False,indent=2),'utf8')
def get(client,path,status=200):
    r=client.get(path)
    assert r.status_code==status,(path.split('/')[-1],r.status_code)
    return r
def start_media():
    server=uvicorn.Server(uvicorn.Config(service.app,host='127.0.0.1',port=18114,log_level='warning',access_log=False))
    worker=threading.Thread(target=server.run,daemon=True)
    worker.start()
    return server,worker
def main():
    proc=subprocess.Popen([str(engine/'.venv/Scripts/python.exe'),'-B','-c',
        'import sys,threading,uvicorn;from medstory.experimental import app;server=uvicorn.Server(uvicorn.Config(app,host="127.0.0.1",port=18112,access_log=False));threading.Thread(target=lambda: (sys.stdin.read(),setattr(server,"should_exit",True)),daemon=True).start();server.run()'],cwd=engine,stdin=subprocess.PIPE)
    server,worker=start_media()
    try:
        for url in urls:
            for i in range(90):
                try:
                    with httpx.Client(base_url=url,trust_env=False,timeout=5) as client:
                        health=get(client,'/health').json()
                    break
                except httpx.ConnectError:
                    time.sleep(1)
            else:
                raise RuntimeError('Service unavailable')
            print(url,health,flush=True)
        with httpx.Client(base_url=urls[0],trust_env=False,timeout=45) as ai:
            save('medical-openapi.json',get(ai,'/openapi.json').json())
            r=ai.post('/v1/symptoms/pain-locations',json=dict(mode='experimental',source_id='local-test',text='Pain in the left knee. Pain in the right heel.'))
            assert r.json()['data']['painLocations']==['left_knee','right_heel']
        with httpx.Client(base_url=urls[1],trust_env=False,timeout=90) as media:
            save('media-openapi.json',get(media,'/openapi.json').json())
            get(media,'/v1/jobs/unknown',401)
            media.headers['Authorization']='Bearer '+token
            get(media,'/v1/jobs/unknown',404)
            previous=json.loads((root/'fresh_manifest.json').read_text('utf8'))
            path='/v1/jobs/'+previous['job_id']
            assert get(media,path+'/progress').json()['frames']['en']['submitted']==previous['media']['en']['frames']
            assert get(media,path+'/media/MedStory-EN.mp4').status_code==200
            print('Bearer guard and persisted progress passed',flush=True)
            def submit(payload):
                response=media.post('/v1/jobs',json=payload)
                assert response.status_code==202,response.text[:150]
                return '/v1/jobs/'+response.json()['job_id']
            def poll(path):
                history=[]
                for _ in range(300):
                    row=get(media,path+'/progress').json()
                    history.append(row)
                    if row['state'] in ('ready','failed'):
                        return row,history
                    time.sleep(.7)
                raise TimeoutError()
            data=json.loads((root/'fictional_job.json').read_text('utf8'))
            orig=voice.make
            def unavailable(*args,**kwargs):
                raise voice.NarrationError('Injected test failure')
            voice.make=unavailable
            try:
                failed=submit(data)
                state,_=poll(failed)
                assert state['state']=='failed' and state['error']=='Injected test failure'
                get(media,failed+'/manifest',409)
                get(media,failed+'/media/MedStory-EN.mp4',409)
            finally:
                voice.make=orig
            print('Failed generation rejected media. Retrying via a new job.',flush=True)
            data=json.loads((engine.parent/'MedStory-Platform/docs/final_benchmark/R2/cold/payload.json').read_text('utf8'))
            data['verified_facts']['review_id']='0'*48
            path=submit(data)
            state,history=poll(path)
            assert state['state']=='ready',state
            assert any(0<r['frames'].get('ar',{}).get('submitted',0)<state['frames']['ar']['total'] for r in history)
            manifest=get(media,path+'/manifest').json()
            assert set(manifest['media'])=={'ar'}
            item=manifest['media']['ar']
            for file in [item['audio'],item['video'],item['transcript'],*item['subtitles'].values()]:
                content=get(media,path+'/media/'+file['path']).content
                assert hashlib.sha256(content).hexdigest()==file['sha256']
            desc=get(media,path+'/described-audio/ar').content
            with wave.open(io.BytesIO(desc)) as reader:
                pcm=reader.readframes(reader.getnframes())
            start=0
            for scene in item['scenes']:
                chunk=voice.read_audio(service.JOBS/path.split('/')[-1]/'media'/scene['audio']).tobytes()
                pos=pcm.index(chunk,start)
                assert pos>start and any(pcm[start:pos])
                start=pos+len(chunk)
            assert start==len(pcm)
            assert '2.14' in get(media,path+'/media/'+item['transcript']['path']).text
            get(media,path+'/described-audio/en',404)
            timing=get(media,path+'/media/'+item['timing']['path']).json()
            print('Arabic success',state['elapsed_seconds'],item['frames'],item['cue_count'],timing['provider'],flush=True)
            save('arabic_manifest.json',manifest)
            save('arabic_progress.json',history)
            save('loopback-results.json',dict(urls=urls,auth=True,recovered=True,provider=timing['provider'],described_bytes=len(desc)))
    finally:
        server.should_exit=True
        worker.join(10)
        proc.stdin.close()
        proc.wait(30)
if __name__=='__main__':
    main()
