from pathlib import Path
import sys,os,subprocess,threading,shutil
from analysis_util import read,save
import benchmark as b
import azure_batch
import quality

root=Path(__file__).resolve().parent
assert Path(b.voice.__file__).read_bytes()==(root/'voice.original').read_bytes()
exec(compile((root/'voice.py').read_bytes(),str(root/'voice.py'),'exec'),vars(b.voice))
assert Path(azure_batch.__file__).resolve()==root/'azure_batch.py'
original=azure_batch.synthesize_batch
def measured(scripts,lang):
    event=dict(start_ns=b.clock(),language=lang)
    b.events.append(event)
    clips=original(scripts,lang)
    event.update(samples=sum(map(len,clips.values())),end_ns=b.clock(),offsets=[0])
    for clip in clips.values():
        event['offsets'].append(event['offsets'][-1]+len(clip))
    return clips
azure_batch.synthesize_batch=measured
def no_legacy(*args):
    raise RuntimeError('Unexpected legacy call')
b.voice.azure_synthesize=no_legacy
b.voice.PiperVoice=b.AzureOnly
os.environ['MEDSTORY_AZURE_BATCH']='1'
sample=[]
stop=threading.Event()
sampler=threading.Thread(target=b.monitor,args=(stop,sample),daemon=True)
sampler.start()
proc=subprocess.Popen([str(b.ENGINE/'.venv/Scripts/python.exe'),'-B','-X','utf8','-u',str(root/'analysis_run.py'),'--interactive','--production'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,encoding='utf8')
try:
    for line in proc.stdout:
        print(line.strip(),flush=True)
        if line.startswith('READY '):
            _,id,mode=line.split()
            case=next(c for c in b.cases if c['id']==id)
            folder=root/id/mode
            b.run(case,mode,folder)
            proc.stdin.write('continue\n')
            proc.stdin.flush()
    assert proc.wait()==0
finally:
    proc.stdin.close()
    proc.wait()
    stop.set()
    sampler.join()
    save(root/'production_samples.json',sample)
for case in b.cases:
    quality.check(case,'production')
    orig=root/case['id']/'original'
    prod=root/case['id']/'production'
    a=read(orig/'result.json')
    z=read(prod/'result.json')
    assert z['requests']==1
    assert (root/a['transcript']).read_bytes()==(root/z['transcript']).read_bytes()
    lang=case['lang']
    def cues(folder):
        return read(folder/f'media/timing-{lang}.json')['cues']
    assert [(c['scene_id'],c['text'],c['spoken']) for c in cues(orig)]==[(c['scene_id'],c['text'],c['spoken']) for c in cues(prod)]
    assert len(cues(prod))==len(z['azure_events'][0]['offsets'])-1
    assert a['voice']==z['voice']
    print(case['id'],'original',a['audio_s'],a['end_to_end_s'],'batch',z['audio_s'],z['end_to_end_s'])
