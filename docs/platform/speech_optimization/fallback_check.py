from pathlib import Path
import os,sys,json,tempfile
root=Path(__file__).parent.resolve()
src=root.parents[2]/'hakathons/MedStory-VideoEngine/src'
sys.path.insert(0,str(src))
import voice,azure_batch
assert (src/'voice.py').read_bytes()==(root/'voice.original').read_bytes()
exec(compile((root/'voice.py').read_bytes(),str(root/'voice.py'),'exec'),vars(voice))
os.environ['MEDSTORY_TTS_PROVIDER']='azure'
os.environ['MEDSTORY_AZURE_BATCH']='1'
calls=[]
def failed(*args):
    calls.append('legacy')
    raise RuntimeError('Test failure')
def missing(*args):
    calls.append('batch')
    return {}
voice.azure_synthesize=failed
azure_batch.synthesize_batch=missing
for lang,phrases in [('en','Your report notes fatigue. Your report notes pain.'),('ar','ورد في التقرير تعب. ورد في التقرير ألم.')]:
    with tempfile.TemporaryDirectory(dir=root) as folder:
        path=Path(folder)
        plan={'scenes':[{'scene_id':'scene-01','narration_'+lang:phrases}]}
        voice.make(lang,plan=plan,out=path)
        timing=json.loads((path/f'timing-{lang}.json').read_text('utf8'))
        assert timing['provider']=='azure-piper-fallback'
        assert len(timing['cues'])==2 and voice.read_audio(path/f'narration-{lang}.wav').any()
        assert calls.count('batch')==1 and calls.count('legacy')==2
        assert not (path/'narration-cache').exists()
        calls.clear()
        print(lang,'Incomplete batch rejected. Individual Azure failures triggered real Piper fallback.')
for case,lang in [('R1','en'),('R2','ar')]:
    folder=root/case/'optimized'
    plan=json.loads((folder/'payload.json').read_text('utf8'))['video_plan']
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        voice.make(lang,plan=plan,out=Path(tmp),cache_dir=folder/'narration-cache')
        assert not calls
        assert (Path(tmp)/f'narration-{lang}.wav').read_bytes()==(folder/'media'/f'narration-{lang}.wav').read_bytes()
        print(lang,'Cache hit, zero provider calls.')
