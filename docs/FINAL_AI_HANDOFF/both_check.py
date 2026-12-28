from pathlib import Path
import json,sys,time,hashlib
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root.parents[1]/'MedStory-VideoEngine/src'))
from fastapi.testclient import TestClient
import service
payload=json.loads((root/'fictional_job.json').read_text('utf8'))
payload['languages']=['en','ar']
with TestClient(service.app) as client:
    resp=client.post('/v1/jobs',json=payload)
    assert resp.status_code==202,resp.text
    path='/v1/jobs/'+resp.json()['job_id']
    history=[]
    for i in range(200):
        state=client.get(path+'/progress').json()
        if not history or state['phase']!=history[-1]['phase']:
            print(state['phase'],state['elapsed_seconds'],flush=True)
        history.append(state)
        if state['state'] in ('failed','ready'):
            break
        time.sleep(1)
    assert state['state']=='ready',state
    manifest=client.get(path+'/manifest').json()
    assert set(manifest['media'])=={'en','ar'}
    for lang,item in manifest['media'].items():
        assert state['frames'][lang]['submitted']==item['frames']
        files=[item['video'],item['audio'],item['transcript'],*item['subtitles'].values()]
        for file in files:
            response=client.get(path+'/media/'+file['path'])
            assert response.status_code==200 and hashlib.sha256(response.content).hexdigest()==file['sha256']
        transcript=client.get(path+'/media/'+item['transcript']['path']).content.decode('utf8').replace('\r\n','\n').strip().split('\n\n')
        assert transcript==[s['narration_'+lang] for s in payload['video_plan']['scenes']]
        print(lang,item['frames'],item['cue_count'],flush=True)
    (root/'both_manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),'utf8')
    (root/'both_progress.json').write_text(json.dumps(history,ensure_ascii=False,indent=2),'utf8')
