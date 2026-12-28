"""Generate one spoken phrase per subtitle. Timing comes from measured PCM samples."""
from pathlib import Path
import os,re,json,time,wave,sys,hashlib,tempfile
from concurrent.futures import ThreadPoolExecutor
from collections import deque
from threading import Lock
import numpy as np
from piper_tts import PiperVoice,SynthesisConfig
from scipy.signal import resample_poly
from azure_voice import voice_name, configured as azure_configured, synthesize_pcm as azure_synthesize

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'output'
PLAN=json.loads((ROOT/'input/fixtures/primary/video_plan.json').read_text('utf8'))
RATE=48000
FPS=24
SAMPLES=RATE//FPS
def spoken(text,lang):
    if lang=='en':
        text=text.replace('H B A one C','aitch bee eh one see')
        text=re.sub(r'\btroponin\s+i\b','troponin eye',text,flags=re.I)
    else:
        text=re.sub(r'(التروبونين)\s+I\b',r'\1 آي',text,flags=re.I)
    digits=('صفر واحد اثنان ثلاثة أربعة خمسة ستة سبعة ثمانية تسعة' if lang=='ar' else
            'zero one two three four five six seven eight nine').split()
    def numeric(match):
        raw=match.group().replace('٫','.')
        integer,sep,fraction=raw.partition('.')
        whole=str(int(integer))
        if lang=='ar' and len(whole)==1:whole=digits[int(whole)]
        if not sep:return whole
        return whole+(' فاصلة ' if lang=='ar' else ' point ')+' '.join(digits[int(c)] for c in fraction)
    return re.sub(r'\d+(?:[.٫]\d+)?',numeric,text)
def parts(text):
    # Preserve sentence boundaries, decimals and short units.
    chunks=[]
    for sentence in re.split(r'(?<=[.!?؟,،;؛:])\s+',text):
        words=sentence.split()
        while len(' '.join(words))>76:
            candidates=[i for i in range(4,len(words)-2) if len(' '.join(words[:i]))<=70]
            if not candidates:break
            split=max(candidates)
            for i in reversed(candidates):
                if words[i] in ('and','or','when','for','with','in','from','over','that','to','into','من','في','خلال','عندما','مع','لكل','إلى','منذ','عن','وقد','كما') and i>=5:
                    split=i;break
            if words[split-1].isdigit() or re.fullmatch(r'\d+\.\d+',words[split-1]):split-=1
            chunks.append(' '.join(words[:split]))
            words=words[split:]
        if words:chunks.append(' '.join(words))
    assert ' '.join(chunks)==text
    return chunks
def wav(path,buffer):
    with wave.open(str(path),'wb') as w:
        w.setparams((1,2,RATE,0,'NONE','not compressed'))
        w.writeframes(np.asarray(buffer,dtype='<i2').tobytes())
def stamp(n,sep):
    ms=round(n*1000/RATE)
    return f'{ms//3600000:02d}:{ms//60000%60:02d}:{ms//1000%60:02d}{sep}{ms%1000:03d}'
class NarrationError(RuntimeError):
    pass

def read_audio(path):
    with wave.open(str(path),'rb') as source:
        count=source.getnframes()
        if source.getparams()[:3]!=(1,2,RATE) or count<=0:
            raise ValueError("Invalid narration format")
        pcm=np.frombuffer(source.readframes(count),dtype='<i2')
    if len(pcm)!=count or not pcm.any():
        raise ValueError("Truncated or silent narration")
    return pcm

def normalize(samples):
    samples=np.asarray(samples,dtype=np.float64)
    if samples.ndim!=1 or len(samples)<480 or not np.isfinite(samples).all():
        raise ValueError("Invalid narration duration or samples")
    peak=np.max(np.abs(samples))
    if peak<.01:
        raise ValueError("Silent narration")
    return np.asarray(samples/peak*24000,dtype=np.int16)

def piper_audio(model,script,settings):
    chunks=[c.audio_float_array for c in model.synthesize(script,syn_config=settings)]
    if not chunks:
        raise ValueError("Empty Piper output")
    samples=np.concatenate(chunks)
    if samples.ndim!=1 or not np.isfinite(samples).all():
        raise ValueError("Invalid Piper output")
    valid=np.flatnonzero(abs(samples)>.01)
    if not valid.size:
        raise ValueError("Silent Piper output")
    samples=samples[max(0,valid[0]-850):valid[-1]+1100]
    return normalize(resample_poly(samples,320,147))

_request_times=deque()
_request_lock=Lock()

def reserve_request():
    """Keep all language workers under the F0 rolling minute limit."""
    while True:
        with _request_lock:
            now=time.monotonic()
            while _request_times and now-_request_times[0]>=60:
                _request_times.popleft()
            if len(_request_times)<18:
                _request_times.append(now)
                return
            delay=60-(now-_request_times[0])
        time.sleep(delay)

def azure_path(script,lang,folder):
    key=hashlib.sha256(json.dumps([lang,voice_name(lang),script],ensure_ascii=False).encode('utf8')).hexdigest()
    return folder/(key+'.wav')

def cache_audio(path,pcm):
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        staged=Path(tmp)/'audio.wav'
        wav(staged,pcm)
        read_audio(staged)
        staged.replace(path)

def azure_audio(script,lang,folder):
    path=azure_path(script,lang,folder)
    if path.exists():
        try:
            return read_audio(path)
        except (ValueError,OSError,EOFError,wave.Error):
            pass
    reserve_request()
    pcm=normalize(azure_synthesize(script,lang))
    cache_audio(path,pcm)
    return pcm

def batch_audio(scripts,lang,folder,recordings):
    """Batch only uncached phrases. Invalid batches fall through to the legacy worker."""
    if os.getenv('MEDSTORY_AZURE_BATCH','1')!='1':
        return
    missing=[]
    for script in scripts:
        if script in recordings:
            continue
        try:
            recordings[script]=read_audio(azure_path(script,lang,folder))
        except (ValueError,OSError,EOFError,wave.Error):
            missing.append(script)
    if len(missing)<2 or len(missing)>60:
        return
    try:
        from azure_batch import synthesize_batch
        reserve_request()
        clips=synthesize_batch(missing,lang)
        if list(clips)!=missing:
            raise ValueError('Incomplete narration')
        prepared={script:normalize(clips[script]) for script in missing}
    except Exception as exc:
        print('Azure batch unavailable, using individual requests:',type(exc).__name__,flush=True)
        return
    for script,pcm in prepared.items():
        cache_audio(azure_path(script,lang,folder),pcm)
    recordings.update(prepared)

def make(lang,*,plan=None,out=OUT,fictional=True,cache_dir=None):
    t=time.perf_counter()
    folder=out/'scenes'/lang
    folder.mkdir(exist_ok=True,parents=True)
    provider=os.environ.get('MEDSTORY_TTS_PROVIDER','azure' if azure_configured() else 'piper').strip().lower()
    if provider not in {'azure','piper'} or not fictional:
        provider='piper'
    voice=None
    settings=SynthesisConfig(length_scale=1.06 if lang=='en' else .84,noise_scale=.48,noise_w_scale=.4)
    timeline=[];tracks=[];cues=[];transcript=[];pos=0
    previous=json.loads((out/f"timing-{lang}.json").read_text("utf8")) if (out/f"timing-{lang}.json").exists() else None
    previous_provider=previous.get('provider') if previous else None
    if provider=='azure' and previous and previous.get('voice')!=voice_name(lang):previous_provider=None
    provider_fallback=False
    cache_dir=cache_dir or out/'narration-cache'
    scripts=list(dict.fromkeys(spoken(p,lang) for scene in (plan or PLAN)['scenes']
                               for p in parts(scene['narration_'+lang])))
    if any(not s.strip() or '\ufffd' in s or (lang=='ar' and '??' in s) for s in scripts):
        raise NarrationError("Malformed narration text")
    recordings={}
    cached_scenes={}
    if previous_provider==provider:
        for scene in (plan or PLAN)['scenes']:
            sid=scene['scene_id']
            old=[x for x in previous['cues'] if x['scene_id']==sid]
            if not old or not (folder/(sid+'.wav')).is_file():
                continue
            try:
                pcm=read_audio(folder/(sid+'.wav'))
            except (ValueError,OSError,EOFError,wave.Error):
                continue
            cached_scenes[sid]=(old,pcm)
            for cue in old:
                start=cue['start']-old[0]['start']
                end=cue['end']-old[0]['start']
                if 0<=start<end<=len(pcm) and pcm[start:end].any():
                    pause=.24 if cue['text'].endswith(('.','?','؟')) else .085
                    clip=pcm[start+int(.06*RATE):end-int(pause*RATE)]
                    if clip.size and clip.any():
                        recordings[cue['spoken']]=clip
    if provider=='azure':
        batch_audio(scripts,lang,cache_dir,recordings)
        # Keep synthesis independent of cue ordering. Only the assembly loop assigns timestamps.
        with ThreadPoolExecutor(max_workers=4) as pool:
            requests={s:pool.submit(azure_audio,s,lang,cache_dir) for s in scripts if s not in recordings}
            for script,future in requests.items():
                try:
                    recordings[script]=future.result()
                except Exception:
                    provider_fallback=True
    for scene in (plan or PLAN)['scenes']:
        start=pos
        sound=[]
        text=scene['narration_'+lang]
        transcript.append(text)
        cached=folder/(scene['scene_id']+'.wav')
        old,oldpcm=cached_scenes.get(scene['scene_id'],([],None))
        for i,phrase in enumerate(parts(text)):
            script=spoken(phrase,lang)
            if (oldpcm is not None and i<len(old) and old[i]['spoken']==script
                    and old[i]['text']==phrase and old[i]['end']-old[0]['start']<=len(oldpcm)
                    and old[i]['end']>old[i]['start']>=old[0]['start']
                    and oldpcm[old[i]['start']-old[0]['start']:old[i]['end']-old[0]['start']].any()):
                arr=oldpcm[old[i]['start']-old[0]['start']:old[i]['end']-old[0]['start']]
                cues.append(dict(start=pos,end=pos+len(arr),text=phrase,spoken=script,scene_id=scene['scene_id']))
                pos+=len(arr)
                sound.append(arr)
                continue
            arr=recordings.get(script)
            if arr is None:
                try:
                    if voice is None:
                        voice=PiperVoice.load(ROOT/'voices'/(lang+'.onnx'))
                    arr=piper_audio(voice,script,settings)
                except Exception:
                    reason='Azure and Piper failed' if provider=='azure' else 'Piper failed'
                    raise NarrationError(f'{reason} to produce valid {lang} narration') from None
            silence=.24 if phrase.endswith(('.','?','؟')) else .085
            pad=int(RATE*silence)
            arr=np.pad(arr,(int(.06*RATE),pad))
            cues.append(dict(start=pos,end=pos+len(arr),text=phrase,spoken=script,scene_id=scene['scene_id']))
            pos+=len(arr)
            sound.append(arr)
        chunk=np.concatenate(sound)
        padding=(-len(chunk))%SAMPLES+SAMPLES*6
        pos+=padding
        chunk=np.pad(chunk,(0,padding))
        wav(cached,chunk)
        if len(read_audio(cached))!=len(chunk):raise NarrationError('Invalid scene audio duration')
        tracks.append(chunk)
        timeline.append(dict(scene_id=scene['scene_id'],start_frame=start//SAMPLES,end_frame=pos//SAMPLES,
                            duration_seconds=len(chunk)/RATE,audio='scenes/'+lang+'/'+scene['scene_id']+'.wav'))
        print(lang,scene['scene_id'],round(len(chunk)/RATE,2),flush=True)
    wav(out/f'narration-{lang}.wav',np.concatenate(tracks))
    if len(read_audio(out/f'narration-{lang}.wav'))!=pos:raise NarrationError('Invalid narration duration')
    (out/f'transcript-{lang}.txt').write_text('\n\n'.join(transcript)+'\n','utf8')
    for ext in ('srt','vtt'):
        sep=',' if ext=='srt' else '.'
        lines=['WEBVTT',''] if ext=='vtt' else []
        for i,cue in enumerate(cues,1):
            if ext=='srt':lines.append(str(i))
            lines.append(stamp(cue['start'],sep)+' --> '+stamp(cue['end'],sep))
            lines.extend([cue['text'],''])
        (out/f'subtitles-{lang}.{ext}').write_text('\n'.join(lines)+'\n','utf8')
    final_provider='azure-piper-fallback' if provider_fallback else provider
    timed_cues=[{
        **cue,
        "start_seconds":round(cue["start"]/RATE,3),
        "end_seconds":round(cue["end"]/RATE,3),
        "duration_seconds":round((cue["end"]-cue["start"])/RATE,3),
    } for cue in cues]
    (out/f'timing-{lang}.json').write_text(json.dumps(dict(rate=RATE,frames=pos//SAMPLES,scenes=timeline,cues=timed_cues,seconds=pos/RATE,
        provider=final_provider,voice=voice_name(lang) if provider=='azure' else None,generation_seconds=round(time.perf_counter()-t,2)),ensure_ascii=False,indent=2),'utf8')
    print('TRACK',lang,pos/RATE,'s',len(cues),'cues',round(time.perf_counter()-t,2),'s',flush=True)
if __name__=='__main__':
    for lang in sys.argv[1:] or ('en','ar'):make(lang)
