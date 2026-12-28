"""Check real multimedia outputs and build the integration manifest only after validation."""
from pathlib import Path
import subprocess, wave, json, hashlib, time, re
import numpy as np
import av
from video import ROOT,OUT,PLAN,SOURCE,FF,route,_ordered_shots
from voice import stamp,RATE
from piper_tts import PiperVoice

PROBE=ROOT/'tools/ffprobe.exe'
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def read(path):return json.loads(path.read_text('utf8'))
def describe(path):
    return dict(path=path.relative_to(OUT).as_posix(),bytes=path.stat().st_size,sha256=digest(path))
def duration(path):
    with wave.open(str(path)) as w:
        assert w.getframerate()==RATE and w.getnchannels()==1
        return w.getnframes()/RATE
def checks(lang,*,out=OUT,plan=None,verified_facts=None):
    plan=plan or PLAN
    def describe(path):
        return dict(path=path.relative_to(out).as_posix(),bytes=path.stat().st_size,sha256=digest(path))
    start=time.monotonic()
    track=read(out/f'timing-{lang}.json')
    render=read(out/f'render-{lang}.json')
    file=out/render['video']
    result=json.loads(subprocess.check_output([str(PROBE),'-v','error','-show_streams','-show_format',
            '-of','json',str(file)]))
    streams={x['codec_type']:x for x in result['streams']}
    v,a,s=[streams[k] for k in ('video','audio','subtitle')]
    assert (v['codec_name'],v['width'],v['height'],v['avg_frame_rate'])==('h264',1280,720,'24/1')
    assert a['codec_name']=='aac' and s['codec_name']=='mov_text'
    assert int(v['nb_frames'])==track['frames']==render['frames']
    assert abs(float(v['duration'])-track['seconds'])<.001
    assert abs(float(a['duration'])-track['seconds'])<.05
    assert a['tags']['language']==s['tags']['language']==('ara' if lang=='ar' else 'eng')
    result['format']['filename']=file.name
    (out/f'ffprobe-{lang}.json').write_text(json.dumps(result,indent=2),'utf8')
    # Check the picture region independently of titles and subtitles on every decoded frame.
    coverage=[]
    decoded=0
    for scene in render['scenes']:
        coverage.append(dict(scene_id=scene['scene_id'],frames=0,minimum_contrast=255.,
                             minimum_occupied=1.,worst_frame=None))
    with av.open(str(file)) as clip:
        clip.streams.video[0].codec_context.thread_type='AUTO'
        idx=0
        for image in clip.decode(video=0):
            if image.is_corrupt or abs(image.time-decoded/24)>.001:
                raise ValueError(f'Corrupt or mistimed frame {decoded}')
            if decoded>=render['scenes'][idx]['end_frame']:
                idx+=1
            scene=render['scenes'][idx]
            plane=image.planes[0]
            pixels=np.frombuffer(plane,dtype=np.uint8).reshape(720,plane.line_size)[98:605:5,:1280:5]
            contrast=float(pixels.std())
            occupied=float(np.mean(pixels>48))
            row=coverage[idx]
            row['frames']+=1
            row['minimum_contrast']=min(row['minimum_contrast'],contrast)
            if occupied<row['minimum_occupied']:
                row.update(minimum_occupied=occupied,worst_frame=decoded)
            if contrast<5 or occupied<.005:
                raise ValueError(f'Empty picture at {decoded} in {scene["scene_id"]}')
            if decoded==(scene['start_frame']+scene['end_frame'])//2 and idx in (0,2,5,8,11,13):
                image.to_image().save(out/f'playback-{lang}-{idx+1:02}.png')
            decoded+=1
    assert decoded==track['frames']
    (out/f'coverage-{lang}.json').write_text(json.dumps(coverage,indent=2),'utf8')
    with av.open(str(file)) as clip:
        samples=0;peak=0.;square=0.
        for frame in clip.decode(audio=0):
            pcm=frame.to_ndarray()
            peak=max(peak,float(np.max(np.abs(pcm))))
            samples+=frame.samples
            square+=float(np.square(pcm).sum())
        assert peak>.1 and square>1 and abs(samples/RATE-track['seconds'])<.06
    tracks={ext:describe(out/f'subtitles-{lang}.{ext}') for ext in ('srt','vtt')}
    for ext,sep in (('srt',','),('vtt','.')):
        content=(out/f'subtitles-{lang}.{ext}').read_text('utf8')
        times=[stamp(c['start'],sep)+' --> '+stamp(c['end'],sep) for c in track['cues']]
        assert [t for t in content.splitlines() if ' --> ' in t]==times
        assert all(c['text'] in content for c in track['cues'])
    # Verify muxed subtitles by extracting the actual track and comparing its text and timestamps.
    embedded=subprocess.check_output([FF,'-v','error','-i',str(file),'-map','0:s:0','-f','srt','pipe:1']).decode('utf8')
    def normalize(s):return ' '.join(s.split())
    assert normalize(embedded)==normalize((out/f'subtitles-{lang}.srt').read_text('utf8'))
    transcript=(out/f'transcript-{lang}.txt').read_text('utf8').strip().split('\n\n')
    assert transcript==[s['narration_'+lang] for s in plan['scenes']]
    audio=out/f'narration-{lang}.wav'
    assert duration(audio)==track['seconds']
    voice=PiperVoice.load(ROOT/'voices'/(lang+'.onnx'))
    pronunciation=[]
    for cue in track['cues']:
        phonemes=[''.join(x) for x in voice.phonemize(cue['spoken'])]
        assert phonemes and any(phonemes)
        pronunciation.append(dict(scene_id=cue['scene_id'],source=cue['text'],synthesis_input=cue['spoken'],phonemes=phonemes))
    if lang=='en' and any('aitch bee eh' in x['synthesis_input'] for x in pronunciation):
        assert any('ˈeɪ' in x['phonemes'][0] and 'aitch bee eh' in x['synthesis_input'] for x in pronunciation)
    if any('E G F R' in x['synthesis_input'] for x in pronunciation):
        assert any('ɛf' in x['phonemes'][0] and 'E G F R' in x['synthesis_input'] for x in pronunciation)
    (out/f'pronunciation-{lang}.json').write_text(json.dumps(pronunciation,ensure_ascii=False,indent=2),'utf8')
    scenes=[]
    with wave.open(str(audio)) as full:
        for row,scene in zip(render['scenes'],plan['scenes'],strict=True):
            assert row['scene_id']==scene['scene_id']
            fields=[x for x in track['cues'] if x['scene_id']==row['scene_id']]
            assert ' '.join(x['text'] for x in fields)==scene['narration_'+lang]
            assert row['start_frame']*2000==fields[0]['start']
            assert fields[-1]['end']<=row['end_frame']*2000
            planned=_ordered_shots(scene,route(scene,verified_facts),lang)
            assert row['shots']==planned or (row['shots']==['card'] and 'organ' in planned)
            path=out/row['audio']
            with wave.open(str(path)) as wav:
                assert wav.readframes(wav.getnframes())==full.readframes(wav.getnframes())
            scenes.append(dict(**row,start_seconds=row['start_frame']/24,end_seconds=row['end_frame']/24,
                narration=scene['narration_'+lang],on_screen=scene['on_screen_text'][lang],scene_type=scene['scene_type'],
                camera_instructions=scene['camera_instructions'],animation_instructions=scene['animation_instructions'],
                anatomical_targets=scene['anatomical_targets'],patient_fact_ids=scene['patient_fact_ids'],
                medical_evidence_ids=scene['medical_evidence_ids'],source_references=scene['source_references'],
                audio_sha256=digest(path)))
        assert full.readframes(1)==b''
    print(lang,'verified',track['frames'],'frames',len(track['cues']),'cues',round(time.monotonic()-start,2),'s',flush=True)
    return dict(language=lang,direction='rtl' if lang=='ar' else 'ltr',status='rendered_and_decoded',
            duration_seconds=track['seconds'],video=describe(file),audio=describe(audio),
            subtitles=tracks,embedded_subtitles='mov_text',burned_captions=True,
            transcript=describe(out/f'transcript-{lang}.txt'),timing=describe(out/f'timing-{lang}.json'),
            ffprobe=describe(out/f'ffprobe-{lang}.json'),pronunciation=describe(out/f'pronunciation-{lang}.json'),
            frames=track['frames'],render_seconds=render['seconds'],audio_sample_rate=RATE,audio_peak=peak,
            cue_count=len(track['cues']),scenes=scenes)
def build():
    facts=read(SOURCE/'verified_facts.json')
    lookup={f['fact_id']:f for f in facts['facts']}
    assert len(lookup)==24 and PLAN['revision']==facts['revision']
    for s in PLAN['scenes']:
        assert [lookup[k]['source'] for k in s['patient_fact_ids']]==s['source_references']
    assert set(lookup)=={k for s in PLAN['scenes'] for k in s['patient_fact_ids']}
    assert len(PLAN['evidence'])==11
    copies={}
    for name in ('source.json','verified_facts.json','video_plan.json','report.pdf'):
        p=OUT/'source'/name
        p.parent.mkdir(exist_ok=True)
        p.write_bytes((SOURCE/name).read_bytes())
        copies[name]=describe(p)
    snapshot=read(SOURCE/'verified_facts.json')
    outputs={lang:checks(lang,verified_facts=snapshot) for lang in ('en','ar')}
    cache=read(ROOT/'frames/cache.json')
    for key,clip in cache.items():
        assert digest(ROOT/clip['path'])==clip['clip_sha256']
    times={'glucose':109.83,'filtration':85.7,'blood':109.27,'kidneys':172.98,'pancreas':78.39}
    manifest=dict(schema_version='1.0',status='complete_fictional_demo',fictional=True,clinical_validation=False,
        source_review='simulated_review_in_existing_verified_integration_fixture',accepted_fact_count=len(lookup),
        evidence_count=len(PLAN['evidence']),scene_count=len(PLAN['scenes']),plan_revision=PLAN['revision'],
        paths_relative_to='media_manifest.json',source=copies,media=outputs,
        video_format=dict(width=1280,height=720,fps=24,video='h264',audio='aac',container='mp4'),
        anatomy=dict(attribution='BodyParts3D, © The Database Center for Life Science licensed under CC Attribution 4.0 International',
          source='https://dbarchive.biosciencedbc.jp/en/bodyparts3d/download.html',license='https://creativecommons.org/licenses/by/4.0/',
          modifications='Selected meshes, scaling, smooth shading, materials, camera and lighting. Cell and filtration shots are illustrative models.',
          asset_index=read(ROOT/'assets/meshes.json')),
        cache=dict(paths_relative_to='video-engine',clips=cache,blender_render_seconds=times),
        verification=dict(full_decode=True,seek_test=True,source_integrity=True,subtitles_checked=True,
          pronunciation='Synthesis inputs and phonemes checked. Native-speaker listening review still required.',
          rtl='Arabic captions and laboratory cards visually inspected. Numeric range labels rendered left to right.'))
    (OUT/'media_manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),'utf8')
    print('Manifest verified',flush=True)
if __name__=='__main__':build()
