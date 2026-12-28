from pathlib import Path
import hashlib
base=Path(__file__).resolve().parent
src=base.parents[2]/'hakathons/MedStory-VideoEngine/src'
old=(src/'voice.py').read_bytes()
(base/'voice.original').write_bytes(old)
s=old.decode().replace('\r\n','\n')
a=s.index('def azure_audio(')
b=s.index('def make(',a)
s=s[:a]+'''def azure_path(script,lang,folder):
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

'''+s[b:]
s=s.replace('        # Keep synthesis independent','        batch_audio(scripts,lang,cache_dir,recordings)\n        # Keep synthesis independent')
s=s.replace('if provider==\'azure\':\n        batch_audio','if provider==\'azure\':\n        batch_audio')
(base/'voice.py').write_text(s,'utf8')
batch=(base/'candidate.py').read_text('utf8').split('def install(')[0]
batch=batch.replace("    print('Bookmarks',offsets,'words',len(words),flush=True)",'')
batch=batch.replace('    return clips','    return clips')
(base/'azure_batch.py').write_text(batch,'utf8')
print(hashlib.sha256(old).hexdigest())
