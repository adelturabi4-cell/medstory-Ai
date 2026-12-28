"""Run the isolated end-to-end benchmark with the installed AI and media environments."""
from pathlib import Path
import json, os, sys, time, subprocess, threading, traceback, hashlib
from functools import wraps
from statistics import mean
import psutil

ROOT=Path(__file__).resolve().parent
ENGINE=ROOT.parents[2]/'hakathons'
sys.path.insert(0,str(ENGINE/'MedStory-VideoEngine/src'))
from analysis_util import save, read
clock=time.perf_counter_ns
boot=clock()
import service, video, voice, verify, azure_voice
from medical_asset_registry import asset_by_id
import numpy as np
import av
media_init=clock()-boot
assert azure_voice.configured(), 'Azure Speech configuration missing'
os.environ['MEDSTORY_TTS_PROVIDER']='azure'
os.environ['PYTHONDONTWRITEBYTECODE']='1'
os.environ['HF_HUB_OFFLINE']='1'
os.environ['TRANSFORMERS_OFFLINE']='1'
cases=read(ROOT/'reports/cases.json')
stats={}
events=[]
blender=[]
active={}
lock=threading.Lock()
def audit(event,args):
    if event=='subprocess.Popen' and 'blender' in str(args[0]).lower():
        blender.append(str(args[0]))
        raise RuntimeError('Blender launch attempted')
sys.addaudithook(audit)

def metric(fn,name):
    @wraps(fn)
    def instrument(*args,**kwargs):
        start=clock()
        try:
            return fn(*args,**kwargs)
        finally:
            with lock:
                stats[name]=stats.get(name,0)+clock()-start
    return instrument

for fn in ('lab_presentation','laboratory_scene','captions','prepare_scene_assets','plan_scene'):
    setattr(video,fn,metric(getattr(video,fn),fn))
# Reject any synthesis fallback. The verifier retains its own phonemizer.
class AzureOnly:
    @staticmethod
    def load(*args,**kwargs):
        raise RuntimeError('Piper synthesis prohibited')
voice.PiperVoice=AzureOnly
def measure_azure(*args,**kwargs):
    start=clock()
    entry=dict(start_ns=start,language=args[1])
    with lock:
        events.append(entry)
    try:
        result=azure_synthesis(*args,**kwargs)
        entry['samples']=len(result)
        return result
    except Exception as exc:
        entry['error']=type(exc).__name__
        print('Azure failure',str(exc)[:130],flush=True)
        raise
    finally:
        entry['end_ns']=clock()

azure_synthesis=voice.azure_synthesize
voice.azure_synthesize=measure_azure
original_write=Path.write_text
def mark_write(path,*args,**kwargs):
    if path.name.startswith('transcript-'):
        active['audio_ready']=clock()
    return original_write(path,*args,**kwargs)
Path.write_text=mark_write

def monitor(stop,samples):
    psutil.cpu_percent()
    while not stop.is_set():
        ts=clock()
        data=dict(timestamp_ns=ts,cpu_pct=psutil.cpu_percent(),ram_mib=psutil.virtual_memory().used/1048576)
        try:
            gpu=subprocess.check_output(['nvidia-smi','--query-gpu=utilization.gpu,memory.used,utilization.encoder',
                                    '--format=csv,noheader,nounits'],timeout=5).decode().strip().split(',')
            data.update(zip(('gpu_pct','gpu_mib','encoder_pct'),map(float,gpu)))
        except (ValueError,subprocess.SubprocessError,OSError):
            pass
        data['blender_seen']=any(p.info['name'].lower()=='blender.exe' for p in psutil.process_iter(['name']) if p.info['name'])
        samples.append(data)
        stop.wait(max(0,1-(clock()-ts)/1e9))

def run(case,mode,folder):
    lang=case['lang']
    stats.clear()
    active.clear()
    events.clear()
    video.encoder_options.cache_clear()
    analysis=read(folder/'analysis.json')
    payload=read(folder/'payload.json')
    assert not analysis['missing'] and analysis['sites']==[case['site']]
    facts=payload['verified_facts']
    plan=payload['video_plan']
    out=folder/'media'
    out.mkdir(exist_ok=False)
    cache=folder/'narration-cache'
    if True:
        assert not cache.exists()
        video.lab_frame.cache_clear()
        video.result_frame.cache_clear()

    start=clock()
    service.validate(service.JobRequest(**payload))
    validated=clock()
    print('Azure',case['id'],mode,flush=True)
    if mode=="optimized":
        import candidate
        candidate.install(voice,measure_azure)
    voice.make(lang,plan=plan,out=out,fictional=True,cache_dir=cache)
    voiced=clock()
    timing=read(out/f'timing-{lang}.json')
    assert timing['provider']=='azure' and all('samples' in entry for entry in events)
    assert events
    print('Audio complete',len(events),'requests',flush=True)
    video.make(lang,plan=plan,out=out,fictional=True,verified_facts=facts)
    encoded=clock()
    render=read(out/f'render-{lang}.json')
    media=verify.checks(lang,out=out,plan=plan,verified_facts=facts)
    end=clock()
    print('Validated',case['id'],mode,round((end-analysis['start_ns'])/1e9,3),flush=True)
    stages=analysis['stages_ns']
    stages['validation']+=validated-start
    stages['azure']=active['audio_ready']-validated
    stages['subtitles']=voiced-active['audio_ready']+stats['captions']
    stages['visual']=stats['plan_scene']
    stages['assets']=stats['prepare_scene_assets']
    stages['graphics']=stats['lab_presentation']+stats.get('laboratory_scene',0)
    stages['compose']=encoded-voiced-sum(stages[k] for k in ('visual','assets','graphics'))-stats['captions']
    stages['media_check']=end-encoded
    seconds=lambda ns:ns/1e9
    elapsed=lambda ts:seconds(ts-analysis['start_ns'])
    def relative(file):
        return (out/file).relative_to(ROOT).as_posix()
    results=dict(id=case['id'],mode=mode,language=lang,condition=case['condition'],input=case['path'],
        stages_s={k:seconds(v) for k,v in stages.items()},analysis_s=elapsed(analysis['analysis_ns']),
        summarization_s=seconds(analysis['summary_ns']-analysis['body_ns']),audio_s=seconds(voiced-validated),
        video_s=seconds(encoded-voiced),end_to_end_s=elapsed(end),duration_s=media['duration_seconds'],
        rtf=elapsed(end)/media['duration_seconds'],video_rtf=seconds(encoded-voiced)/media['duration_seconds'],
        review_ready_s=elapsed(analysis['ready_ns']),summary_ready_s=elapsed(analysis['summary_ns']),
        body_ready_s=elapsed(analysis['body_ns']),audio_ready_s=elapsed(active['audio_ready']),
        playable_s=elapsed(end),encoded_s=elapsed(encoded),provider=timing['provider'],voice=timing['voice'],
        requests=len(events),azure_events=events,encoder=render['encoder'],video=relative(media['video']['path']),
        audio=relative(media['audio']['path']),transcript=relative(media['transcript']['path']),
        subtitles=relative(media['subtitles']['srt']['path']),frames=media['frames'],cues=media['cue_count'],
        start_ns=analysis['start_ns'],end_ns=end,media_start_ns=start,encoded_ns=encoded,
        cache_stats=dict(result_frame=video.result_frame.cache_info()._asdict(),lab_frame=video.lab_frame.cache_info()._asdict()),
        render_profile=render['profile'],analysis=analysis,media=media)
    save(folder/'result.json',results)

def main():
    samples=[]
    stop=threading.Event()
    sampler=threading.Thread(target=monitor,args=(stop,samples),daemon=True)
    sampler.start()
    proc=None
    try:
        proc=subprocess.Popen([str(ENGINE/'.venv/Scripts/python.exe'),'-B','-X','utf8','-u',str(ROOT/'analysis_run.py'),'--interactive'],
                          stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,encoding='utf8',cwd=ROOT)
        for line in proc.stdout:
            print(line.rstrip(),flush=True)
            if line.startswith('READY '):
                _,case_id,mode=line.split()
                case=next(c for c in cases if c['id']==case_id)
                run(case,mode,ROOT/case_id/mode)
                proc.stdin.write('continue\n')
                proc.stdin.flush()
        assert proc.wait()==0
    finally:
        if proc and proc.poll() is None:
            proc.stdin.close()
            proc.wait(timeout=30)
        stop.set()
        sampler.join()
        save(ROOT/'samples.json',dict(samples=samples,blender_launches=blender,media_init_ns=media_init))
        assert not blender

if __name__=='__main__':
    main()
