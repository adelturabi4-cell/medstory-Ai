"""Inspect decoded media after the timed engine checks."""
from pathlib import Path
import hashlib, re, wave, sys
import av
import numpy as np
from PIL import Image, ImageDraw
from analysis_util import read,save
ROOT=Path(__file__).resolve().parent
cases=read(ROOT/'reports/cases.json')
organs=dict(t2d='pancreas',ckd='kidneys',myocardial_infarction='heart',ischemic_stroke='brain')
def check(case,mode):
    folder=ROOT/case['id']/mode
    r=read(folder/'result.json')
    payload=read(folder/'payload.json')
    facts=payload['verified_facts']['facts']
    lang=case['lang']
    scenes=r['media']['scenes']
    cues=read(folder/f'media/timing-{lang}.json')['cues']
    text=(ROOT/r['transcript']).read_text('utf8')
    assert all(s.casefold() in text.casefold() for s in [*case['symptoms'],case['site'],case['lines'][-1]])
    assert case['diagnosis'].lower().replace(' mellitus','') in text.lower()
    assert {f['condition_id'] for f in facts if f['label']=='condition'}=={case['condition']}
    assert {f['fact_id'] for f in facts}=={i for s in scenes for i in s['patient_fact_ids']}
    for f in facts:
        ref=f['source']
        assert ref['document_sha256']==case['sha256']
        assert ref['source_id']==payload['source']['source_id']
        quote=payload['source']['pages'][0]['text'][ref['start']:ref['end']]
        assert quote in case['source']
        assert not f['text'] or f['text']==quote
    for other in cases:
        if other==case:
            continue
        assert other['diagnosis'].lower().replace(' mellitus','') not in text.lower()
        assert not any(re.search(r'(?<![\d.])'+re.escape(lab[1])+r'(?!\d)',text) for lab in other['labs'])
    measurements=[m for s in scenes for m in s['visual_plan']['laboratory_measurements']]
    labs=[[m[k] for k in ('name','value','unit','reference_interval')] for m in measurements]
    assert labs==case['labs']
    for name,value,unit,interval in labs:
        assert all(t in text for t in [value,*interval])
    shots=[s['shots'] for s in scenes]
    organ=organs[case['condition']]
    assert any(organ in group for group in shots)
    animations=sorted({a for s in scenes for a in s['visual_plan']['animation_ids']})
    assert animations
    assert not any(s['visual_plan']['patient_specific_damage'] for s in scenes)
    with wave.open(str(ROOT/r['audio'])) as wav:
        raw=np.frombuffer(wav.readframes(wav.getnframes()),dtype='<i2').astype('float32')/32768
    with av.open(str(ROOT/r['video'])) as clip:
        pcm=np.concatenate([f.to_ndarray()[0] for f in clip.decode(audio=0)])
    assert len(pcm)>=len(raw)
    corr=[]
    previous=0
    for cue in cues:
        a,b=cue['start'],cue['end']
        assert previous<=a<b<=len(raw)
        previous=b
        assert np.max(abs(pcm[a:b]))>.02
        corr.append(float(np.corrcoef(raw[a:b],pcm[a:b])[0,1]))
    assert min(corr)>.9
    samples={}
    for scene in scenes:
        a,b=scene['start_frame'],scene['end_frame']
        for fraction in (.25,.63,.84):
            samples[a+int((b-a)*fraction)]=scene['scene_id']
    image_hashes=[]
    frames=[]
    with av.open(str(ROOT/r['video'])) as clip:
        clip.streams.video[0].codec_context.thread_type='AUTO'
        for i,frame in enumerate(clip.decode(video=0)):
            if i in samples:
                im=frame.to_image()
                image_hashes.append(hashlib.sha256(im.tobytes()).hexdigest())
                frames.append(im.resize((400,225),Image.Resampling.LANCZOS))
    assert len(frames)==len(samples)
    sheet=Image.new('RGB',(1200,225*len(scenes)))
    for i,im in enumerate(frames):
        sheet.paste(im,((i%3)*400,(i//3)*225))
    sheet.save(folder/'contact.png')
    result=dict(source_verified=True,diagnosis=case['diagnosis'],symptoms=case['symptoms'],pain_site=case['site'],
        follow_up=case['lines'][-1],lab_graphic_inputs=labs,all_fact_ids_linked=True,other_case_markers_absent=True,
        organ=organ,shots=shots,animations=animations,decoded_frames=r['frames'],subtitle_cues=len(cues),
        minimum_cue_audio_correlation=min(corr),decoded_audio_samples=len(pcm),frame_hashes=image_hashes,
        contact_sheet=f"{case['id']}/{mode}/contact.png",transcript_checked=True,clinical_validation=False)
    save(folder/'quality.json',result)
    print(case['id'],mode,organ,animations,round(min(corr),5),flush=True)

if __name__=='__main__':
    for case in cases:
        for mode in ('original','optimized'):
            folder=ROOT/case['id']/mode
            if (folder/'result.json').exists() and not (folder/'quality.json').exists():
                check(case,mode)
