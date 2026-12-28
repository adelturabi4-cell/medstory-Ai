"""Generate short reviews with published facts and matching narration."""
import json,shutil,sys
from approval_v4 import OUT,ROOT,render,verify
import voice

def approved_heart(out,plan,lang):
    source=ROOT/'preview/azure-bilingual'
    track=verify.read(source/f'timing-{lang}.json')
    assert track['provider']=='azure'
    phrases=(source/f'transcript-{lang}.txt').read_text('utf8').strip().split('\n\n')
    ids=[s['scene_id'] for s in plan['scenes']]
    track['scenes']=[s for s in track['scenes'] if s['scene_id'] in ids]
    track['cues']=[c for c in track['cues'] if c['scene_id'] in ids]
    track['frames']=track['scenes'][-1]['end_frame']
    track['seconds']=track['frames']/24
    for scene,phrase in zip(plan['scenes'],phrases):
        scene['narration_'+lang]=phrase
    (out/f'transcript-{lang}.txt').write_text('\n\n'.join(phrases[:len(ids)])+'\n','utf8')
    for scene in track['scenes']:
        target=out/scene['audio']
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(source/scene['audio'],target)
    voice.wav(out/f'narration-{lang}.wav',voice.read_audio(source/f'narration-{lang}.wav')[:track['frames']*2000])
    for ext,sep in [('srt',','),('vtt','.')]:
        lines=['WEBVTT',''] if ext=='vtt' else []
        for i,c in enumerate(track['cues'],1):
            if ext=='srt':lines.append(str(i))
            lines.extend([voice.stamp(c['start'],sep)+' --> '+voice.stamp(c['end'],sep),c['text'],''])
        (out/f'subtitles-{lang}.{ext}').write_text('\n'.join(lines)+'\n','utf8')
    (out/f'timing-{lang}.json').write_text(json.dumps(track,ensure_ascii=False,indent=2),'utf8')

def main(condition):
    folder=ROOT/'input/fixtures'/condition
    plan=verify.read(folder/'video_plan.json')
    facts=verify.read(folder/'verified_facts.json')
    plan['scenes']=[s for s in plan['scenes'] if s['scene_type'] in
                    ('documented_condition','organ_function','disease_mechanism')]
    out=OUT/condition
    out.mkdir(exist_ok=True)
    for lang in ('en','ar'):
        if condition=='myocardial_infarction':
            approved_heart(out,plan,lang)
        elif not (out/f'timing-{lang}.json').exists():
            cache=OUT/'benchmark-results/cerebral/cold/media/narration-cache' if lang=='en' else None
            voice.make(lang,plan=plan,out=out,fictional=True,cache_dir=cache)
        render(out,plan,facts,lang)
    (out/'visual_scene_plan.json').write_text(json.dumps(plan,ensure_ascii=False,indent=2),'utf8')

if __name__=='__main__':
    main(sys.argv[1])
