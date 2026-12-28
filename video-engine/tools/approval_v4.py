"""Approval-only render, using the previously approved recordings."""
from pathlib import Path
import shutil,sys,json,time
import av
from PIL import Image,ImageDraw,ImageFont
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
import video,verify
from medical_asset_registry import asset_by_id
REFERENCE=ROOT/'preview/visual-quality-approval-v3'
OUT=ROOT/'preview/visual-quality-approval-v4'

def sheets(out,lang):
    report=verify.read(out/f'render-{lang}.json')
    track=verify.read(out/f'timing-{lang}.json')
    folder=out/'screenshots'/lang
    folder.mkdir(exist_ok=True,parents=True)
    samples={}
    for number,scene in enumerate(report['scenes'],1):
        start,end=scene['start_frame'],scene['end_frame']
        times=[start+1,start+4,start+10]
        shots=scene['shots']
        if shots==['laboratory']:
            times=[(c['start']+c['end'])//4000 for c in track['cues'] if c['scene_id']==scene['scene_id']]
        elif len(shots)==1:
            times.extend(round(start+(end-start)*f) for f in (.14,.39,.66,.84))
        else:
            cut=scene['cut_frame']
            if len(shots)==3:
                cut=start+round((cut-start)*.72) if shots[1]=='illustration' else start+(end-start)//3
                times.extend([start+(cut-start)//2,cut+(end-start)//13,end-(end-start)//6])
            else:
                times.extend([start+(cut-start)//2,cut+3,cut+(end-cut)//3,cut+(end-cut)*2//3])
        for frame in times:
            if start<=frame<end:
                samples[frame]=f'{number:02d}-{frame:04d}'
    font=ImageFont.truetype('C:/Windows/Fonts/arial.ttf',18)
    sheet=Image.new('RGB',(1440,300*((len(samples)+2)//3)),(4,24,33))
    draw=ImageDraw.Draw(sheet)
    n=0
    with av.open(str(out/report['video'])) as clip:
        clip.streams.video[0].codec_context.thread_type='AUTO'
        for index,frame in enumerate(clip.decode(video=0)):
            if index not in samples:continue
            image=frame.to_image()
            image.save(folder/f'{samples[index]}.png')
            x,y=n%3*480,n//3*300
            sheet.paste(image.resize((480,270)),(x,y))
            draw.text((x+12,y+278),f'{samples[index]}   {index/24:.2f} s',font=font,fill='white')
            n+=1
    assert n==len(samples)
    sheet.save(out/f'contact-sheet-{lang}.png')

def render(out,plan,facts,language):
    start=time.perf_counter()
    video.make(language,plan=plan,out=out,verified_facts=facts)
    media=verify.checks(language,plan=plan,out=out,verified_facts=facts)
    elapsed=time.perf_counter()-start
    sheets(out,language)
    report=verify.read(out/f'render-{language}.json')
    assets=[asset_by_id(key).model_dump() for key in report['selected_asset_ids']]
    (out/f'assets-{language}.json').write_text(json.dumps(assets,ensure_ascii=False,indent=2),'utf8')
    print(language,round(elapsed,2),'s including checks',media['duration_seconds'],'s playback',flush=True)

def main():
    plan=verify.read(REFERENCE/'visual_scene_plan.json')
    plan.pop('visual_plans',None)
    facts=verify.read(video.SOURCE/'verified_facts.json')
    OUT.mkdir(exist_ok=True)
    report=verify.read(REFERENCE/'visual_quality_report.json')
    for lang in ('en','ar'):
        track=verify.read(REFERENCE/f'timing-{lang}.json')
        assert track['provider']=='azure'
        assert verify.digest(REFERENCE/f'narration-{lang}.wav')==report['media'][lang]['audio']['sha256']
        files=[f'{stem}-{lang}.{ext}' for stem,ext in [('timing','json'),('narration','wav'),
            ('transcript','txt'),('subtitles','srt'),('subtitles','vtt')]]
        files.extend(s['audio'] for s in track['scenes'])
        for path in files:
            (OUT/path).parent.mkdir(exist_ok=True,parents=True)
            shutil.copyfile(REFERENCE/path,OUT/path)
        render(OUT,plan,facts,lang)
    rendered=verify.read(OUT/'render-en.json')
    plan['visual_plans']={s['scene_id']:s['visual_plan'] for s in rendered['scenes']}
    (OUT/'visual_scene_plan.json').write_text(json.dumps(plan,ensure_ascii=False,indent=2),'utf8')

if __name__=='__main__':
    main()
