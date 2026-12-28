"""Measure cold and warm single-language media jobs through the real worker."""
import time
START=time.perf_counter()
from pathlib import Path
import json
import sys
import os

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
import service,video,voice,verify


def case(folder,mode):
    started=time.perf_counter()
    dest=folder/mode
    data=verify.read(dest/'request.json')
    assert data['source']['fictional'] is True and data['source']['simulated_review'] is True
    assert data['languages']==['en']
    stage=verify.read(dest/'medical.json')
    stage['media_import']=started-START if mode=='cold' else 0
    start=time.perf_counter()
    request=service.JobRequest(**data)
    service.validate(request)
    stage['canonical_replay']=time.perf_counter()-start
    service.JOBS=folder
    service.states[mode]=dict(job_id=mode,started=time.perf_counter(),state='queued',phase='queued')
    assert service.pending.acquire(blocking=False)
    service.worker(mode,request.model_dump())
    if service.states[mode]['state']!='ready':
        raise RuntimeError(service.states[mode]['error'])
    out=dest/'media'
    timing=verify.read(out/'timing-en.json')
    rendered=verify.read(out/'render-en.json')
    profile=rendered['profile']
    stage.update(narration=timing['generation_seconds'],provider=timing['provider'],
                 playback_seconds=timing['seconds'],encoder=rendered['encoder'],
                 visual_planning=profile['planning_seconds'],asset_retrieval=profile['asset_preparation_seconds'],
                 layout=profile['layout_seconds'],composition=profile['frame_composition_seconds'],
                 encoding_pipe_and_finalize=profile['encoder_backpressure_seconds']+profile['ffmpeg_finalize_seconds'],
                 rendering_wall=profile['total_wall_seconds'],
                 media_wall=time.perf_counter()-started+stage['media_import'])
    stage['verification_and_job_overhead']=stage['media_wall']-stage['media_import']-stage['canonical_replay']-stage['narration']-stage['rendering_wall']
    stage['total_seconds']=stage['medical_wall']+stage['media_wall']
    stage['frames']=timing['frames']
    stage['azure_requests']=len(calls)
    stage['azure_characters']=sum(calls)
    service.save(dest/'benchmark.json',stage)
    print(folder.name,mode,round(stage['total_seconds'],2),stage['provider'],flush=True)


calls=[]
def main():
    folder=Path(sys.argv[1]).resolve()
    assert folder.parent.name=='benchmark-results'
    os.environ['MEDSTORY_TTS_PROVIDER']='azure'
    if not voice.azure_configured():
        raise RuntimeError('Azure credentials inaccessible')
    original=voice.azure_synthesize
    def record(text,lang):
        calls.append(len(text))
        return original(text,lang)
    voice.azure_synthesize=record
    case(folder,'cold')
    calls.clear()
    # The same synthetic report is replayed in the same worker, with its own narration cache.
    original_make=voice.make
    def warm(*args,**kwargs):
        return original_make(*args,**kwargs,cache_dir=folder/'cold/media/narration-cache')
    voice.make=warm
    case(folder,'warm')


if __name__=='__main__':
    main()
