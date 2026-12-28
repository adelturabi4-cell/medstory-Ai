"""Render bilingual cuts from the verified contract; only the multimedia workspace is writable."""
from pathlib import Path
import sys,math,time,subprocess,json,hashlib
from functools import lru_cache
from PIL import Image,ImageChops,ImageDraw,ImageFilter,ImageFont,ImageOps,ImageStat
import arabic_reshaper
from bidi.algorithm import get_display
import imageio_ffmpeg
from scene_planner import animation_registry_audit,plan_scene
from medstory.body_map import MAPPING, region_label
from medical_asset_registry import asset_by_id, extract_group_meshes, load_groups
import physiology
import visual_library as library
import re

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'output'
SOURCE=ROOT/'input/fixtures/primary'
PLAN=json.loads((SOURCE/'video_plan.json').read_text('utf8'))
W,H=1280,720
FPS=24
BG=(4,24,33)
WHITE='#F4FAFC'
MUTED='#B5D6DF'
AQUA='#77E3D4'
GOLD='#FFD482'
FF=imageio_ffmpeg.get_ffmpeg_exe()
BLENDER=ROOT/'tools/blender-4.5.7-windows-x64/blender.exe'
def route(s,verified_facts=None):
    return plan_scene(s,verified_facts).shots

@lru_cache(None)
def font(size,bold=False):
    filename='arialbd.ttf' if bold else 'arial.ttf'
    return ImageFont.truetype('C:/Windows/Fonts/'+filename,size)
def rtl(t,lang):
    return get_display(arabic_reshaper.reshape(t),base_dir='R') if lang=='ar' else t

def put(d,pos,text,lang,size=28,bold=False,color=WHITE,anchor=None,maxw=1200):
    rendered=rtl(text,lang)
    ft=font(size,bold)
    while ft.getlength(rendered)>maxw and size>14:
        size-=1
        ft=font(size,bold)
    d.text(pos,rendered,font=ft,anchor=anchor or ('rm' if lang=='ar' else 'lm'),fill=color)

def wrap(text,lang,sz,width):
    result=[];current=''
    for word in text.split():
        proposed=(current+' '+word).strip()
        if current and font(sz).getlength(rtl(proposed,lang))>width:
            result.append(current);current=word
        else:current=proposed
    if current:result.append(current)
    return result

def labels(shot,lang):
    data={'coronary':('Coronary vessels','الأوعية التاجية'),
          'heart':('Heart and coronary arteries','القلب والشرايين التاجية'),
          'brain':('Brain and cerebral arteries','الدماغ والشرايين الدماغية'),
          'card':('Report','التقرير'),'body':('Human anatomy','تشريح جسم الإنسان'),'overview':('Pancreas and kidneys','البنكرياس والكليتان'),
          'pancreas':('Pancreas','البنكرياس'),'kidneys':('Kidneys','الكليتان'),
          'lungs':('Lungs','الرئتان'),'liver':('Liver','الكبد'),
          'digestive':('Digestive system','الجهاز الهضمي'),
          'urinary':('Urinary system','الجهاز البولي'),
          'skeletal':('Skeleton','الهيكل العظمي'),
          'filtration':('Filtration · schematic','الترشيح · رسم توضيحي'),
          'glucose':('Blood flow · schematic','تدفق الدم · رسم توضيحي'),
          'blood':('Bloodstream','مجرى الدم'),
          'cellular':('Cellular transport · schematic','نقل خلوي · رسم توضيحي'),
          'obstruction':('Illustrative vessel mechanism','آلية توضيحية للأوعية'),
          'organ':('Anatomical detail','تفصيل تشريحي'),
          'illustration':('Medical illustration','رسم طبي'),
          'laboratory':('Laboratory results','نتائج المختبر')}
    return data[shot][lang=='ar']

def banner(s,shot,lang,count,fictional,number=1):
    ar=lang=='ar'
    img=Image.new('RGB',(W,94),BG)
    d=ImageDraw.Draw(img)
    d.rectangle((0,91,W,93),fill='#164551')
    d.text((42,29),'MedStory',font=font(26,True),fill=WHITE,anchor='lm')
    case_label=('حالة خيالية' if fictional else 'تقرير طبي') if ar else ('FICTIONAL CASE' if fictional else 'MEDICAL REPORT')
    d.text((42,65),rtl(case_label,lang),font=font(17,True),fill=AQUA,anchor='lm')
    d.line((209,19,209,73),fill='#29606B',width=2)
    title=s['title'][lang]
    if shot=='pain_map':
        title='مواضع الألم المذكورة' if ar else 'Reported pain locations'
    elif s['scene_type'] in ('organ_function','disease_mechanism','lab_education','documented_condition') and shot!='card':
        title+= '  ·  رسم توضيحي عام' if ar else '  ·  General illustration'
    put(d,(1228 if ar else 248,46),title,lang,32,True,maxw=690)
    d.text((250 if ar else 1226,46),f'{number:02d}  /  {count:02d}',font=font(23,True),fill=MUTED,anchor='lm' if ar else 'rm')
    return img

def captions(text,lang):
    img=Image.new('RGB',(W,110),BG)
    d=ImageDraw.Draw(img)
    d.line((0,0,W,0),fill='#24606A',width=2)
    size=43 if lang=='ar' else 40
    lines=wrap(text,lang,size,1180)
    while len(lines)>2:
        size-=1;lines=wrap(text,lang,size,1180)
    for i,line in enumerate(lines):
        y=54+(i-(len(lines)-1)/2)*47
        put(d,(640,y),line,lang,size,False,anchor='mm',maxw=1150)
    return img

def card(s,shot,lang):
    ar=lang=='ar'
    main=s['on_screen_text'][lang]
    kind=s['scene_type']
    im=Image.new('RGB',(450,510),BG)
    d=ImageDraw.Draw(im)
    x=413 if ar else 36
    d.line((x,135,x-58 if ar else x+58,135),fill=AQUA,width=4)
    if kind=='laboratory' and ' · ' in main:
        lab=main.split(' · ')
        put(d,(x,178),lab[0],lang,32,True,WHITE,maxw=376)
        put(d,(x,239),lab[1],"en",37,True,GOLD,anchor="rm" if ar else "lm",maxw=376)
        label='المجال المرجعي' if ar else 'Report reference interval'
        put(d,(x,305),label,lang,24,False,MUTED,maxw=376)
        rng=lab[2] if len(lab)>2 else ('غير مذكور' if ar else 'Not provided')
        put(d,(x,350),rng,"en" if len(lab)>2 else lang,30,True,WHITE,anchor="rm" if ar else "lm",maxw=376)
    else:
        if kind in ('organ_function','disease_mechanism','lab_education'):
            main=labels(shot,lang)
            put(d,(x,175),'شرح عام' if ar else 'General education',lang,23,False,AQUA,maxw=376)
        elif kind in ('date','documented_condition','follow_up'):
            put(d,(x,177),'تقرير المتابعة' if ar else 'Clinical follow-up',lang,24,False,AQUA,maxw=376)
        else:
            put(d,(x,175),'ما ورد في التقرير' if ar else 'From the report',lang,23,False,AQUA,maxw=376)
        lines=wrap(main,lang,34,375)
        for i,line in enumerate(lines):
            put(d,(x,233+44*i),line,lang,34,True,WHITE,maxw=376)
        if shot=='coronary':
            put(d,(x,326),'منظر أمامي وخلفي' if ar else 'Anterior and posterior views',lang,22,False,MUTED,maxw=376)
        if shot=='glucose':
            for i,(label,color) in enumerate([(('الجلوكوز' if ar else 'Glucose'),GOLD),(('الإنسولين' if ar else 'Insulin'),AQUA)]):
                y=340+i*44
                d.ellipse((x-14 if ar else x,y-7,x if ar else x+14,y+7),fill=color)
                put(d,(x-26 if ar else x+26,y),label,lang,24,False,WHITE)
        if shot=='filtration':
            put(d,(x,330),'الكبيبة والأنبوب الكلوي' if ar else 'Glomerulus and tubule',lang,23,False,MUTED,maxw=376)
        if kind=='documented_condition' and shot!='card':
            put(d,(x,397),labels(shot,lang),lang,23,False,MUTED,maxw=376)
    return im

@lru_cache(None)
def still(name):
    if name=='coronary':
        path=ROOT/'assets/coronary.jpg'
        if hashlib.sha1(path.read_bytes()).hexdigest()!='bd3783ed9af6996c925bec923e6b274afa1f6c76':
            raise ValueError('Unverified coronary illustration')
        return Image.open(path).convert('RGB')
    return Image.open(ROOT/'preview'/(name+'.png')).convert('RGB')

@lru_cache(maxsize=64)
def supporting_illustration(asset_id):
    asset=asset_by_id(asset_id)
    if asset is None or asset.media_type!='illustration' or not asset.sha256:
        raise ValueError(f'Invalid supporting illustration asset: {asset_id}')
    path=ROOT/asset.local_path
    if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=asset.sha256:
        raise ValueError(f'Supporting illustration is missing or changed: {asset_id}')
    image=Image.open(path)
    image.load()
    return image.convert('RGBA'),asset

def illustration_inset(image,asset_id,lang):
    reference,asset=supporting_illustration(asset_id)
    width,height=252,176
    panel=Image.new('RGBA',(width,height),(5,24,33,238))
    draw=ImageDraw.Draw(panel)
    draw.rounded_rectangle((0,0,width-1,height-1),radius=12,
                           fill=(5,24,33,238),outline=(70,127,137,255),width=2)
    thumbnail=ImageOps.contain(reference,(width-20,112),Image.Resampling.LANCZOS)
    panel.alpha_composite(thumbnail,((width-thumbnail.width)//2,24))
    label='مرجع طبي' if lang=='ar' else 'Medical reference'
    draw.text((width-12 if lang=='ar' else 12,13),rtl(label,lang),
              font=font(13,True),fill=(119,227,212,255),
              anchor='ra' if lang=='ar' else 'la')
    credit=asset.attribution.strip() or 'Wikimedia Commons contributor'
    credit=credit.split('|',1)[0].strip()
    size=12
    while font(size).getlength(credit)>width-20 and size>8:
        size-=1
    draw.text((width-12 if lang=='ar' else 12,height-43),credit,
              font=font(size),fill=(244,250,252,255),
              anchor='ra' if lang=='ar' else 'la')
    draw.text((width-12 if lang=='ar' else 12,height-25),
              f"Wikimedia Commons · {asset.license}",
              font=font(10),fill=(181,214,223,255),
              anchor='ra' if lang=='ar' else 'la')
    result=image.convert('RGBA')
    result.alpha_composite(panel,(image.width-width-14,image.height-height-14))
    return result.convert('RGB')

@lru_cache(maxsize=16)
def illustration_scene(asset_id,lang):
    reference,asset=supporting_illustration(asset_id)
    canvas=Image.new('RGB',(W,515),BG)
    fitted=ImageOps.contain(reference,(W-48,455),Image.Resampling.LANCZOS)
    if 'pancreas45x' in asset.asset_name.lower():
        fitted=ImageOps.fit(reference,(W,467),Image.Resampling.LANCZOS)
    canvas.paste(fitted,((W-fitted.width)//2,0))
    draw=ImageDraw.Draw(canvas)
    credit=asset.attribution.split('|')[0].strip() or 'Wikimedia Commons contributor'
    draw.rectangle((0,477,W,515),fill=BG)
    put(draw,(W-24 if lang=='ar' else 24,496),f'{credit} · {asset.license}','en',
        19,False,MUTED,anchor='rm' if lang=='ar' else 'lm')
    return canvas

LAB_TRANSLATIONS={
    'HbA1c':'HbA1c',
    'Fasting glucose':'سكر صائم',
    'Serum creatinine':'كرياتينين المصل',
    'eGFR':'معدل الترشيح الكبيبي eGFR',
}

def laboratory_scene(measurements,lang,progress,active=None):
    key=json.dumps(measurements,sort_keys=True,ensure_ascii=False)
    return lab_frame(key,lang,round(progress*48)/48,active)

@lru_cache(maxsize=24)
def lab_frame(key,lang,progress,active):
    measurements=json.loads(key)
    image=Image.new('RGB',(W,515),BG)
    draw=ImageDraw.Draw(image)
    title='المجال المرجعي كما ورد في التقرير' if lang=='ar' else 'Reference intervals from the report'
    put(draw,(W-55 if lang=='ar' else 55,28),title,lang,25,True,maxw=1160)
    if not measurements:
        note='لا توجد نتائج مختبرية موثقة' if lang=='ar' else 'No verified laboratory results are available'
        put(draw,(W//2,260),note,lang,28,True,anchor='mm')
        return image
    columns=2 if len(measurements)>1 else 1
    rows=(len(measurements)+columns-1)//columns
    card_w=570 if columns==2 else 900
    card_h=min(205,(440-16*(rows-1))//rows)
    x_start=(W-card_w*columns-28*(columns-1))//2
    y_start=64
    for index,measurement in enumerate(measurements[:4]):
        col=columns-1-index%columns if lang=='ar' else index%columns
        row=index//columns
        x=x_start+col*(card_w+28)
        y=y_start+row*(card_h+16)
        selected=active==index
        draw.rounded_rectangle((x,y,x+card_w,y+card_h),radius=18,
                               fill='#0d3945' if selected else '#092D39',
                               outline=AQUA if selected else '#24606A',width=3 if selected else 2)
        raw_name=str(measurement.get('name') or 'Laboratory result')
        name=LAB_TRANSLATIONS.get(raw_name,raw_name) if lang=='ar' else raw_name
        anchor_x=x+card_w-22 if lang=='ar' else x+22
        put(draw,(anchor_x,y+30),name,lang,25,True,maxw=card_w-44)
        raw_value=measurement.get('value')
        value=str(raw_value) if raw_value is not None else ('غير مذكور' if lang=='ar' else 'Not provided')
        unit=str(measurement.get('unit') or '')
        display=f'{value} {unit}'.strip().replace(' m2',' m²')
        put(draw,(anchor_x,y+74),display,'en',33,True,GOLD,anchor='rm' if lang=='ar' else 'lm',maxw=card_w-44)
        interval=measurement.get('reference_interval')
        if (
            isinstance(interval,(list,tuple)) and len(interval)==2
            and all(isinstance(item,(str,int,float)) for item in interval)
        ):
            try:
                lower,upper=float(interval[0]),float(interval[1])
                observed=float(value)
            except (TypeError,ValueError):
                lower=upper=observed=None
            if (lower is not None and all(map(math.isfinite,(lower,upper,observed))) and upper>lower
                    and (measurement.get('reference_unit') or unit)==unit):
                interval_text=f'{interval[0]}–{interval[1]} {measurement.get("reference_unit") or unit}'.strip()
                status=0 if observed<lower else 2 if observed>upper else 1
                label=(('Below interval','Within interval','Above interval'),
                       ('أقل من المجال','ضمن المجال','أعلى من المجال'))[lang=='ar'][status]
                put(draw,(anchor_x,y+119),label,lang,22,True,GOLD if status!=1 else AQUA,maxw=card_w//2-28)
                left,right=x+24,x+card_w-24
                bar_y=y+card_h-40
                draw.rounded_rectangle((left,bar_y-5,right,bar_y+5),radius=5,fill='#1D5860')
                span=upper-lower
                padding=max(span*.25,1e-9)
                minimum=min(lower-padding,observed-span*.15)
                maximum=max(upper+padding,observed+span*.15)
                start=left+(lower-minimum)/(maximum-minimum)*(right-left)
                end=left+(upper-minimum)/(maximum-minimum)*(right-left)
                draw.rounded_rectangle((round(start),bar_y-8,round(end),bar_y+8),radius=6,fill='#58B89D')
                value_x=left+max(0,min(1,(observed-minimum)/(maximum-minimum)))*(right-left)
                animated_x=value_x
                lift=8*(1-min(1,progress*3))
                if selected:
                    lift=4*math.sin(progress*math.pi*8)
                draw.polygon([(animated_x,bar_y-15-lift),(animated_x-9,bar_y-29-lift),
                              (animated_x+9,bar_y-29-lift)],fill=GOLD)
                draw.ellipse((animated_x-7,bar_y-7,animated_x+7,bar_y+7),fill=GOLD)
                put(draw,(x+22 if lang=='ar' else x+card_w-22,y+119),interval_text,'en',22,True,WHITE,
                    anchor='lm' if lang=='ar' else 'rm',maxw=card_w//2-28)
            else:
                note='المجال المرجعي غير متاح' if lang=='ar' else 'Reference interval not provided'
                put(draw,(anchor_x,y+119),note,lang,17,False,MUTED,maxw=card_w-44)
        else:
            note='المجال المرجعي غير متاح' if lang=='ar' else 'Reference interval not provided'
            put(draw,(anchor_x,y+119),note,lang,22,False,MUTED,maxw=card_w-44)
    return image

def lab_presentation(measurements,lang,progress,active):
    if not measurements:
        return laboratory_scene([],lang,progress)
    if active is None and len(measurements)>1:
        return laboratory_scene(measurements[:4],lang,1)
    selected=measurements[active or 0]
    key=json.dumps(selected,ensure_ascii=False,sort_keys=True)
    return result_frame(key,lang,round(min(1,progress)*24))

@lru_cache(maxsize=32)
def result_frame(key,lang,step):
    m=json.loads(key)
    image=Image.new('RGB',(W,515),BG)
    draw=ImageDraw.Draw(image)
    ar=lang=='ar'
    name=LAB_TRANSLATIONS.get(m['name'],m['name']) if ar else m['name']
    put(draw,(640,64),name,lang,39,True,anchor='mm')
    value=str(m.get('value',''))
    unit=str(m.get('unit') or '').replace(' m2',' m²')
    progress=physiology.smooth(step/24)
    put(draw,(640,135+int(14*(1-progress))),f'{value} {unit}','en',65,True,GOLD,anchor='mm')
    interval=m.get('reference_interval')
    if not interval or len(interval)!=2:
        note='المجال المرجعي غير مذكور في التقرير' if ar else 'No reference interval supplied in the report'
        put(draw,(640,311),note,lang,31,False,MUTED,anchor='mm')
        return image
    ref_unit=m.get('reference_unit') or m.get('unit')
    put(draw,(640,224),('المجال المرجعي' if ar else 'Reference interval'),lang,26,False,MUTED,anchor='mm')
    put(draw,(640,267),f'{interval[0]}–{interval[1]} {ref_unit or ""}','en',36,True,anchor='mm')
    try:
        low,high=map(float,interval)
        observed=float(value)
    except (ValueError,TypeError):
        return image
    if not all(map(math.isfinite,(low,high,observed))) or high<=low or ref_unit!=m.get('unit'):
        return image
    lower=min(observed,low)-(high-low)*.25
    upper=max(observed,high)+(high-low)*.25
    def position(v):
        return 132+(v-lower)*1016/(upper-lower)
    start,end=position(low),position(high)
    draw.rounded_rectangle((132,343,1148,363),10,fill='#1c5261')
    draw.rounded_rectangle((start,340,start+(end-start)*progress,366),10,fill='#54bda5')
    marker=position(observed)
    offset=30*(1-progress)
    draw.polygon([(marker,334-offset),(marker-12,310-offset),(marker+12,310-offset)],fill=GOLD)
    draw.ellipse((marker-11,342,marker+11,364),fill=GOLD)
    for x,v in [(start,interval[0]),(end,interval[1])]:
        put(draw,(x,392),str(v),'en',23,True,anchor='mm')
    status=0 if observed<low else 2 if observed>high else 1
    message=(('Below interval','Within interval','Above interval'),
             ('أقل من المجال','ضمن المجال','أعلى من المجال'))[ar][status]
    put(draw,(640,459),message,lang,32,True,AQUA if status==1 else GOLD,anchor='mm')
    return image

def rendered_image_is_visible(path):
    try:
        with Image.open(path) as source:
            stats=ImageStat.Stat(source.convert('RGB'))
            return max(stats.extrema[channel][1] for channel in range(3))>32 and sum(stats.stddev)>8
    except (OSError,ValueError):
        return False

def validate_motion_frames(frames,shot):
    if len(frames)<72:
        raise RuntimeError(f'{shot} animation has only {len(frames)} frames; expected at least 72')
    samples=[frames[index] for index in (0,len(frames)//2,-1)]
    if any(ImageChops.difference(samples[0],sample).getbbox() is None for sample in samples[1:]):
        raise RuntimeError(f'{shot} animation has no visible frame-to-frame change')
@lru_cache(None)
def motion(name):
    return [Image.open(p).convert('RGB') for p in sorted((ROOT/'frames'/name).glob('f*.png'))]

FOCUS_POINTS={'heart':(.51,.285),'brain':(.5,.075),'pancreas':(.5,.38),
              'kidneys':(.5,.42),'bloodstream':(.5,.27),'lungs':(.5,.29),
              'liver':(.57,.4),'digestive_system':(.5,.47),'urinary_system':(.5,.54),
              'cells':(.5,.3)}

def highlight(image,focus,box,source_size):
    if focus not in FOCUS_POINTS:return image
    w,h=source_size
    cx,cy=FOCUS_POINTS[focus]
    left,top,right,bottom=box
    x=(cx*w-left)*image.width/(right-left)
    y=(cy*h-top)*image.height/(bottom-top)
    radius=max(13,round(17*image.width/(right-left)))
    glow=Image.new('RGBA',image.size,(0,0,0,0))
    d=ImageDraw.Draw(glow)
    d.ellipse((x-radius,y-radius,x+radius,y+radius),fill=(255,157,52,80))
    glow=glow.filter(ImageFilter.GaussianBlur(max(8,radius*.7)))
    image=Image.alpha_composite(image.convert('RGBA'),glow)
    d=ImageDraw.Draw(image)
    d.ellipse((x-radius*.58,y-radius*.58,x+radius*.58,y+radius*.58),
              outline=(255,205,120,220),width=max(2,radius//9))
    d.arc((x-radius,y-radius,x+radius,y+radius),25,305,fill=(255,231,173,235),width=2)
    return image.convert('RGB')

def asset_render_path(asset_id):
    cache_key=hashlib.sha256(asset_id.encode('utf-8')).hexdigest()[:20]
    return ROOT/'assets'/'asset_render_cache'/(cache_key+'.png')

def run_blender(arguments,timeout):
    result=subprocess.run(
        [str(BLENDER),'-b','--disable-autoexec','--python-exit-code','1','--python',str(ROOT/'src'/'anatomy.py'),
         '--',*arguments],
        check=False,cwd=ROOT,timeout=timeout,capture_output=True,text=True
    )
    if result.returncode:
        raise RuntimeError(
            f"Blender anatomy render failed ({result.returncode}): "
            f"{(result.stderr or result.stdout)[-2400:]}"
        )

def context_targets(visual):
    return sorted(key for key in library.ORGANS if 'bodyparts3d.'+key in visual['asset_ids'])

def prepare_scene_assets(visuals):
    """Only retrieve offline assets. The service never starts Blender."""
    for visual in visuals.values():
        variant=visual.get('variant',0)
        for shot in visual['shots']:
            if shot=='body':
                library.body_image(context_targets(visual))
            elif shot in library.ORGANS:
                library.organ_image(shot,variant)
                if shot=='heart' and 'medstory.heartbeat' in visual['animation_ids']:
                    validate_motion_frames(motion('heart'),shot)
                elif shot=='kidneys' and motion(shot):
                    validate_motion_frames(motion(shot),shot)
            elif shot in ('cellular','filtration'):
                library.footage(shot,variant)
            elif shot=='blood' and library.flow_for(visual):
                library.footage(library.flow_for(visual),variant)
            elif shot in ('glucose','blood','obstruction'):
                if not motion(shot):
                    raise ValueError(f'Unavailable offline animation {shot}')
            elif shot=='illustration':
                supporting_illustration(visual['illustrations_by_shot']['illustration'])
            elif shot=='organ':
                path=asset_render_path(visual['assets_by_shot'][shot])
                if path.exists():
                    library.still(path)
            elif shot not in ('laboratory','card','coronary','pain_map'):
                still(shot)

def label(draw,xy,text,lang,color=WHITE):
    put(draw,xy,text,lang,25,True,color,anchor='mm',maxw=355)

@lru_cache(maxsize=4)
def organ_thumbnail(key):
    image=library.organ_image(key)
    return image.resize((350,197),Image.Resampling.LANCZOS)

@lru_cache(maxsize=2)
def coronary_chart(lang):
    image=Image.new('RGB',(W,515),BG)
    source=still('coronary')
    w,h=source.size
    # Preserve all printed legends and show both views together.
    pieces=[source.crop((0,0,round(.62*w),round(.55*h))),
            source.crop((round(.46*w),round(.46*h),w,h))]
    for i,piece in enumerate(pieces):
        fitted=ImageOps.contain(piece,(610,465),Image.Resampling.LANCZOS)
        image.paste(fitted,(320+i*640-fitted.width//2,5))
    d=ImageDraw.Draw(image)
    put(d,(640,491),'OpenStax College · CC BY 3.0 · Adapted','en',19,anchor='mm')
    return image

def educational_view(shot,t,frame,lang,visual):
    ar=lang=='ar'
    variant=visual.get('variant',0)
    if shot in ('cellular','filtration') or (shot=='blood' and library.flow_for(visual)):
        process=library.flow_for(visual) if shot=='blood' else shot
        image=library.process_frame(process,variant,t).copy()
        draw=ImageDraw.Draw(image)
        if shot=='blood':
            label(draw,(640,49),('الدورة التاجية' if ar else 'Coronary circulation') if process=='coronary' else ('الدورة الدموية الدماغية' if ar else 'Cerebral circulation'),lang)
            label(draw,(251,430),'خلايا الدم الحمراء' if ar else 'Red blood cells',lang,'#ffa59b')
            label(draw,(995,430),'الأكسجين' if ar else 'Oxygen',lang,AQUA)
        elif shot=='cellular':
            label(draw,(143,43),'خارج الخلية' if ar else 'Outside the cell',lang)
            label(draw,(143,465),'داخل الخلية' if ar else 'Inside the cell',lang)
            label(draw,(367,35),'الإنسولين' if ar else 'Insulin',lang,AQUA)
            label(draw,(790,40),'الجلوكوز' if ar else 'Glucose',lang,GOLD)
            label(draw,(370,438),'مستقبل الإنسولين' if ar else 'Insulin receptor',lang)
            label(draw,(798,478),'ناقل الجلوكوز' if ar else 'Glucose transporter',lang,'#dfbcff')
            label(draw,(1110,152),'غشاء الخلية' if ar else 'Cell membrane',lang)
            draw.line((1110,174,1110,203),fill=WHITE,width=2)
        else:
            label(draw,(355,46),'الكبيبة' if ar else 'Glomerulus',lang)
            label(draw,(111,188),'الدم' if ar else 'Blood',lang,'#ffafa4')
            label(draw,(565,180),'الرشاحة' if ar else 'Filtrate',lang,'#8fe9ff')
            label(draw,(1040,476),'الأنبوب الكلوي' if ar else 'Renal tubule',lang,GOLD)
            label(draw,(724,425),'إعادة الامتصاص' if ar else 'Reabsorption',lang,'#8fe9ff')
        return image
    if shot=='glucose':
        frames=motion('glucose')
        index=frame%65
        base=frames[index]
        if index<7 and frame>=65:
            base=Image.blend(frames[index+65],base,index/7)
        image=ImageOps.fit(base,(W,515),Image.Resampling.BILINEAR)
        draw=ImageDraw.Draw(image)
        for x,color,text in ((145,AQUA,'الإنسولين' if ar else 'Insulin'),(390,GOLD,'الجلوكوز' if ar else 'Glucose')):
            draw.rounded_rectangle((x-108,19,x+108,67),radius=14,fill=BG)
            label(draw,(x,43),text,lang,color)
        return image
    procedural_shots={item['shot'] for item in visual.get('procedural_animation_assets',[])}
    if shot=='kidneys' and shot in procedural_shots and motion(shot):
        frames=motion(shot)
        base=frames[frame%len(frames)]
    else:
        base=library.body_image(context_targets(visual)) if shot=='body' else library.organ_image(shot,variant)
    if shot=='body':
        zoom=1+2.35*physiology.smooth((t-.29)/.63)
        width,height=W/zoom,720/zoom
        target_y={'heart':195,'brain':57,'kidneys':265,'pancreas':251}.get(visual['focus'],257)
        center_y=max(height/2,360-(360-target_y)*(zoom-1)/2.35)
        ratio=base.width/1280
        image=Image.new('RGB',(W,515),BG)
        body=base.resize((914,515),Image.Resampling.BILINEAR,
                         box=tuple(c*ratio for c in (640-width/2,center_y-height/2,640+width/2,center_y+height/2)))
        image.paste(body,(183,0))
        draw=ImageDraw.Draw(image)
        for key,side,px,py,color in [('pancreas',-1,636,251,GOLD),('kidneys',1,669,265,'#ffa599'),('heart',1,650,195,'#ffa599'),('brain',-1,640,57,GOLD)]:
            if key not in context_targets(visual):
                continue
            x,y=640+(px-640)*zoom*515/720,257+(py-center_y)*zoom*515/720
            end=640+side*285
            line_y=178 if side<0 else 317
            draw.line((x,y,end-side*42,line_y,end,line_y),fill=color,width=2)
            draw.ellipse((x-4,y-4,x+4,y+4),fill=color)
            label(draw,(end+side*112,line_y),labels(key,lang),lang,color)
        if context_targets(visual):
            key=visual['focus']
            if key in library.ORGANS:
                # Display the corresponding organ alongside the initial full-body view.
                for organ in context_targets(visual):
                    inset=organ_thumbnail(organ)
                    left=25 if organ in ('pancreas','brain') else 905
                    top=245 if left==25 else 55
                    if t<.54:
                        opacity=1-physiology.smooth((t-.36)/.18)
                        image.paste(Image.blend(Image.new('RGB',inset.size,BG),inset,opacity),(left,top))
        return image
    if shot=='heart' and 'medstory.heartbeat' in visual['animation_ids']:
        frames=motion('heart')
        if frames:base=frames[frame%len(frames)]
    scale=1+.065*physiology.smooth(t)
    width,height=base.width/scale,base.height/scale
    cx,cy=base.width/2,base.height/2
    image=base.resize((914,515),Image.Resampling.BILINEAR,
                      box=(cx-width/2,cy-height/2,cx+width/2,cy+height/2))
    canvas=Image.new('RGB',(W,515),BG)
    canvas.paste(image,(183,0))
    draw=ImageDraw.Draw(canvas)
    if shot=='pancreas' and not variant:
        label(draw,(174,87),'رأس البنكرياس' if ar else 'Head',lang,GOLD)
        draw.line((225,112,338,201),fill=GOLD,width=2)
        label(draw,(1119,245),'ذيل البنكرياس' if ar else 'Tail',lang,GOLD)
        draw.line((1075,219,986,109),fill=GOLD,width=2)
    elif shot=='pancreas':
        label(draw,(185,92),labels(shot,lang),lang,GOLD)
    elif shot=='kidneys':
        label(draw,(134,154),'الكلية اليمنى' if ar else 'Right kidney',lang)
        label(draw,(1146,154),'الكلية اليسرى' if ar else 'Left kidney',lang)
    elif shot in ('heart','brain'):
        label(draw,(200,99),('الشرايين التاجية' if ar else 'Coronary arteries') if shot=='heart' else ('الشرايين الدماغية' if ar else 'Cerebral arteries'),lang,GOLD)
        label(draw,(1088,385),labels(shot,lang),lang)
    return canvas

def view(shot,t,frame,focus=None,asset_id=None,lang='en',visual=None):
    if shot=='illustration':
        if not asset_id:raise ValueError('Full-screen illustration is missing its selected registry asset')
        return illustration_scene(asset_id,lang)
    if shot=='laboratory':
        measurements=(visual or {}).get('laboratory_measurements',[])
        return laboratory_scene(measurements,lang,t)
    if shot=='organ':
        if not asset_id:
            raise ValueError('Generic anatomy shot is missing its selected registry asset')
        path=asset_render_path(asset_id)
        if not path.is_file():
            raise ValueError('No prepared anatomical image for this target')
        base=library.still(path)
        scale=1+.11*(.5-.5*math.cos(t*math.pi))
        w,h=base.size
        dx=(w-w/scale)*.5;dy=(h-h/scale)*.5
        return base.resize((830,467),Image.Resampling.BILINEAR,box=(dx,dy,w-dx,h-dy))
    frames=motion(shot)
    if frames and shot in ('glucose','blood','filtration','heart','brain','lungs','cellular','obstruction'):
        # Short 3D loops with a dissolve across the seam. Clinical numbers never drive motion.
        period=len(frames)-7
        j=frame%period
        base=frames[j]
        if j<7 and frame>=period:
            base=Image.blend(frames[period+j],base,j/7)
    elif frames and shot in ('pancreas','kidneys'):
        step=(len(frames)-1)*(.5-.5*math.cos(t*math.pi))
        index=int(step)
        base=Image.blend(frames[index],frames[min(index+1,len(frames)-1)],step-index)
    else:base=still(shot)
    w,h=base.size
    scale=1+.075*(.5-.5*math.cos(t*math.pi))
    if shot=='heart':
        scale*=1+.025*(.5-.5*math.cos(2*math.pi*(frame%24)/24))
    if shot=='body':scale=1.06+.42*t
    if shot=='overview':scale=1+.09*t
    if shot=='kidneys':scale=1+.028*t
    if shot=='body':
        cx,cy=FOCUS_POINTS.get(focus,(.5,.43))
        bw,bh=w/scale,h/scale
        left=max(0,min(w-bw,cx*w-bw*.5))
        top=max(0,min(h-bh,cy*h-bh*.5))
        box=(left,top,left+bw,top+bh)
        result=base.resize((830,467),Image.Resampling.BILINEAR,box=box)
        return highlight(result,focus,box,base.size)
    dx=(w-w/scale)*.5;dy=(h-h/scale)*.5
    if shot=='kidneys':dy*=.55
    return base.resize((830,467),Image.Resampling.BILINEAR,box=(dx,dy,w-dx,h-dy))

@lru_cache(maxsize=16)
def pain_layout(regions,lang):
    """Reuse the cached body outline, with separate anterior and posterior views."""
    picture=Image.new("RGB",(W,515),BG)
    draw=ImageDraw.Draw(picture)
    ar=lang=="ar"
    views={back:[key for key in regions if (MAPPING["anchors"][key][2]<0)==back]
           for back in (False,True)}
    views={k:v for k,v in views.items() if v}
    source=library.body_image([])
    mask=ImageChops.difference(source,Image.new("RGB",source.size,BG)).convert("L")
    mask=mask.point(lambda x: 255 if x>10 else 0).resize((800,450),Image.Resampling.LANCZOS)
    markers=[]
    for i,(back,keys) in enumerate(views.items()):
        width=W//len(views)
        left=i*width
        center=left+width//2
        title=("من الخلف" if back else "من الأمام") if ar else ("Back view" if back else "Front view")
        put(draw,(center,25),title,lang,22,True,AQUA,anchor="mm")
        picture.paste("#357384",(center-400,47,center+400,497),mask)
        if not back:
            picture.paste(source.resize((800,450),Image.Resampling.LANCZOS),(center-400,47),mask)
        for side in (-1,1):
            points=[]
            for key in keys:
                x,y,_=MAPPING["anchors"][key]
                x=x*(-1 if back else 1)
                if (1 if x>0 else -1)!=side:
                    continue
                points.append((round(494-y*256),round(center+x*342),key))
            points.sort()
            step=min(47,428/max(1,len(points)))
            last=32
            for j,(y,x,key) in enumerate(points):
                label_y=round(min(max(y,last+step),488-(len(points)-1-j)*step))
                last=label_y
                end=center+side*round(width*.23)
                draw.line((x,y,end-side*20,label_y,end,label_y),fill=MUTED,width=2)
                put(draw,(end+side*10,label_y),region_label(key,lang),lang,26,True,WHITE,
                    anchor="lm" if side>0 else "rm",maxw=width*.25)
                markers.append((x,y))
    return picture,markers


def pain_frame(regions,lang,frame):
    base,markers=pain_layout(tuple(regions),lang)
    picture=base.copy()
    draw=ImageDraw.Draw(picture)
    radius=round(16+5*math.sin(frame*math.pi/18))
    for x,y in markers:
        draw.ellipse((x-radius,y-radius,x+radius,y+radius),outline=GOLD,width=3)
        draw.ellipse((x-9,y-9,x+9,y+9),fill="#F55036",outline=WHITE,width=2)
    return picture


def compose(s,lang,scene_frame,total,cue,headers,cards,subs,pivot=None,visual=None,active=None):
    visual=visual or plan_scene(s).model_dump()
    shots=visual['shots']
    if not shots:raise ValueError('Unsupported scene: '+s['scene_id'])
    t=scene_frame/max(1,total-1)
    if len(shots)==2:
        cuts = pivot if isinstance(pivot,(list,tuple)) and len(pivot)==1 else None
        cut = cuts[0] if cuts else (.47 if s['scene_type']=='organ_function' else .39)
        ix=int(t>=cut)
        phase=(t-cut)/(1-cut) if ix else t/cut
        previous=shots[0] if ix else None
        following=shots[1] if not ix else None
    elif len(shots)>2:
        cuts = list(pivot) if isinstance(pivot,(list,tuple)) and len(pivot)==len(shots)-1 else [
            index/len(shots) for index in range(1,len(shots))
        ]
        edges=[0.0,*cuts,1.0]
        ix=next((index for index in range(len(shots)) if t<edges[index+1]),len(shots)-1)
        phase=min(1,max(0,(t-edges[ix])/(edges[ix+1]-edges[ix])))
        previous=shots[ix-1] if ix>0 and phase<.12 else None
        following=shots[ix+1] if ix<len(shots)-1 and phase>.88 else None
    else:
        ix=0;phase=t;previous=None;following=None
    shot=shots[ix]
    im=Image.new('RGB',(W,H),BG)
    im.paste(headers[s['scene_id']],(0,0))
    def is_educational(name):
        return name in ('pancreas','kidneys','cellular','filtration','glucose','illustration','brain','heart','coronary') or (name=='blood' and library.flow_for(visual)) or (
            name=='body' and context_targets(visual))
    if shot=='pain_map':
        im.paste(pain_frame(visual['pain_regions'],lang,scene_frame),(0,95))
        if cue:im.paste(subs[cue],(0,610))
        return im
    if is_educational(shot) or shot=='laboratory':
        def picture_for(name,progress):
            if name=='coronary':return coronary_chart(lang)
            if name=='illustration':
                return illustration_scene(visual['illustrations_by_shot']['illustration'],lang)
            if name=='laboratory':
                if isinstance(active,tuple):
                    idx,elapsed=active
                    return lab_presentation(visual['laboratory_measurements'],lang,elapsed,idx)
                return lab_presentation(visual['laboratory_measurements'],lang,progress,active)
            local_frame=round(progress*total) if name=='cellular' else scene_frame
            return educational_view(name,progress,local_frame,lang,visual)
        picture=picture_for(shot,phase)
        if previous and is_educational(previous) and phase<.08:
            picture=Image.blend(picture_for(previous,1),picture,physiology.smooth(phase/.08))
        if shot in ('cellular','filtration','glucose','blood'):
            draw=ImageDraw.Draw(picture)
            put(draw,(1250 if lang=='ar' else 30,493),'شرح عام للوظيفة' if lang=='ar' else 'General physiology',lang,21,True,AQUA)
        im.paste(picture,(0,95))
        if cue:im.paste(subs[cue],(0,610))
        return im
    fullscreen=shot in {'illustration','laboratory'}
    if shot!='card' and not fullscreen:
        im.paste(cards[(s['scene_id'],shot)],(830 if lang=='ar' else 0,95))
    if shot=='card':
        picture=Image.new('RGB',(830,467),BG)
        d=ImageDraw.Draw(picture)
        caption=s['on_screen_text'][lang]
        if s['scene_type']=='symptom':
            caption=s['narration_'+lang]
        size=39
        lines=wrap(caption,lang,size,700)
        while len(lines)>5 and size>20:
            size-=1
            lines=wrap(caption,lang,size,700)
        for i,line in enumerate(lines):
            put(d,(415,210+(i-(len(lines)-1)/2)*(size+9)),line,lang,size,True,WHITE,anchor='mm',maxw=720)
        d.rectangle((65,355,65+int(700*t),358),fill=AQUA)
    else:
        selected=visual.get('assets_by_shot',{}).get(shot)
        if shot=='illustration':
            selected=visual.get('illustrations_by_shot',{}).get('illustration')
        picture=view(shot,phase,scene_frame,visual['focus'],selected,lang,visual)
    if previous and phase<.12 and previous not in {'illustration','laboratory'} and not fullscreen:
        before=view(previous,1,scene_frame,visual['focus'],
                    visual.get('assets_by_shot',{}).get(previous),lang,visual)
        picture=Image.blend(before,picture,min(1,phase/.12))
    elif following and phase>.88 and following not in {'illustration','laboratory'} and not fullscreen:
        after=view(following,0,scene_frame,visual['focus'],
                   visual.get('assets_by_shot',{}).get(following),lang,visual)
        picture=Image.blend(picture,after,min(1,(phase-.88)/.12))
    if fullscreen:
        im.paste(picture,(0,95))
    else:
        im.paste(picture,(225 if shot=='card' else 0 if lang=='ar' else 450,117))
    if shot in ('blood','glucose','filtration','cellular','obstruction'):
        d=ImageDraw.Draw(im)
        d.rounded_rectangle((21 if lang=='ar' else 471,128,230 if lang=='ar' else 680,163),radius=10,fill=BG)
        put(d,(217 if lang=='ar' else 485,146),'تمثيل توضيحي' if lang=='ar' else 'Illustration',lang,19,False,MUTED)
    if cue:im.paste(subs[cue],(0,610))
    return im

@lru_cache(maxsize=1)
def encoder_options():
    choices={'h264_nvenc':['-preset','p5','-cq','18','-b:v','0'],
             'h264_qsv':['-preset','medium','-global_quality','18'],
             'libx264':['-preset','veryfast','-crf','18','-threads','8']}
    for encoder,options in choices.items():
        if encoder=='libx264':
            return encoder,options
        probe=[FF,'-hide_banner','-loglevel','error','-f','lavfi','-i','color=s=1280x720:r=24',
               '-frames:v','4','-c:v',encoder,*options,'-pix_fmt','yuv420p','-f','null','-']
        try:
            if subprocess.run(probe,capture_output=True,timeout=12).returncode==0:
                return encoder,options
        except subprocess.TimeoutExpired:
            continue

SHOT_CUE_TERMS = {
    'heart': ('heart muscle','myocardium','heart','عضلة القلب','القلب'),
    'coronary': ('coronary artery','coronary arteries','coronary','الشريان التاجي','الشرايين التاجية'),
    'blood': ('blood flow','bloodstream','circulation','blood','oxygen','تدفق الدم','الدورة الدموية','الدم','الأكسجين'),
    'obstruction': ('plaque','narrowing','narrowed','blockage','blocked','obstruction','اللويحات','اللويحة','تضيق','انسداد'),
    'brain': ('brain cells','brain','cerebral','خلايا الدماغ','الدماغ','الدماغية'),
    'pancreas': ('pancreatic islets','pancreas','البنكرياس','جزر لانغرهانس'),
    'glucose': ('blood sugar','blood glucose','glucose','sugar','الجلوكوز','الغلوكوز','سكر الدم','السكر'),
    'cellular': ('cellular','cells','cell','uptake','transporter','receptor','الخلايا','الخلية','الناقل','المستقبل'),
    'kidneys': ('kidneys','kidney','nephrons','nephron','الكليتين','الكلى','الكلية','النفرون'),
    'filtration': ('filtration','filtering','filter','glomerulus','waste','ترشيح','تصفية','الكبيبة','الفضلات'),
    'lungs': ('lungs','lung','breathing','alveoli','الرئتين','الرئة','التنفس','الحويصلات الهوائية'),
    'liver': ('liver','hepatic','الكبد'),
}


def _term_matches(text,term):
    if term.isascii():
        return list(re.finditer(r'(?<!\w)'+re.escape(term)+r'(?!\w)',text,re.I))
    return list(re.finditer(re.escape(term),text,re.I))


def _ordered_shots(scene,shots,lang):
    text=scene.get('narration_'+lang,'').casefold()
    if not text or len(shots)<2:
        return shots
    positions={}
    for shot in shots:
        terms=SHOT_CUE_TERMS.get(shot,())
        hits=[match.start() for term in terms for match in _term_matches(text,term.casefold())]
        if hits:
            positions[shot]=min(hits)
    if len(positions)<2 or len(positions)!=len(shots):
        return shots
    original={shot:index for index,shot in enumerate(shots)}
    return sorted(shots,key=lambda shot:(positions.get(shot,len(text)+original[shot]),original[shot]))


def _audio_cut_points(cues,shots,timing):
    if len(shots)<2:
        return []
    anchors=[]
    after=-1.0
    for shot in shots:
        terms=SHOT_CUE_TERMS.get(shot,())
        candidates=[]
        for cue in cues:
            text=cue['text'].casefold()
            if any(_term_matches(text,term.casefold()) for term in terms):
                tick=cue['start']
                if tick>after:
                    candidates.append((tick,0))
        if not candidates:
            return [index/len(shots) for index in range(1,len(shots))]
        tick,_=min(candidates)
        anchors.append(tick/2000)
        after=tick
    start=timing['start_frame']
    duration=max(1,timing['end_frame']-start)
    cuts=[]
    for next_anchor in anchors[1:]:
        relative=next_anchor-start
        cuts.append(max(.08,min(.92,relative/duration)))
    return [max(cuts[index-1]+.04,cut) if index else cut
            for index,cut in enumerate(cuts)]


def _visual_repetition_report(scenes,visuals):
    educational=[scene for scene in scenes
                 if scene['scene_type'] in ('organ_function','disease_mechanism','lab_education')]
    generic=[scene['scene_id'] for scene in educational
             if visuals[scene['scene_id']]['shots'] in (['body'],['card'])
             or visuals[scene['scene_id']]['fallback_used']]
    fingerprints={}
    for scene in educational:
        visual=visuals[scene['scene_id']]
        key=(tuple(visual['shots']),tuple(visual['anatomical_targets']),
             tuple(visual['animation_ids']),tuple(visual['asset_ids']))
        fingerprints.setdefault(key,[]).append(scene['scene_id'])
    duplicates=[ids for ids in fingerprints.values() if len(ids)>2]
    ratio=len(generic)/max(1,len(educational))
    warnings=[]
    if ratio>.5:
        warnings.append("More than half of educational scenes use a card/body fallback.")
    if duplicates:
        warnings.append("The same anatomy and animation combination repeats across multiple educational scenes.")
    return {
        "educational_scene_count":len(educational),
        "generic_fallback_scene_ids":generic,
        "generic_fallback_ratio":round(ratio,3),
        "repeated_educational_visual_groups":duplicates,
        "excessive_repetition":bool(warnings),
        "warnings":warnings,
    }


def make(lang,only_preview=False,*,plan=None,out=OUT,fictional=True,verified_facts=None,progress=None):
    overall_start=time.monotonic()
    phase_start=overall_start
    meta=json.loads((out/f'timing-{lang}.json').read_text('utf8'))
    cues=meta['cues']
    scenes=(plan or PLAN)['scenes']
    visuals={}
    for scene in scenes:
        visual=plan_scene(scene,verified_facts).model_dump()
        visual['shots']=_ordered_shots(scene,visual['shots'],lang)
        visuals[scene['scene_id']]=visual
    visual_quality=_visual_repetition_report(scenes,visuals)
    if visual_quality['warnings']:
        print('VISUAL_QUALITY_WARNING',json.dumps(visual_quality,ensure_ascii=False),flush=True)
    planning_seconds=time.monotonic()-phase_start
    phase_start=time.monotonic()
    for s in scenes:
        visual=visuals[s['scene_id']]
        visual['variant']=library.variant_for(s)
        if 'organ' in visual['shots'] and not asset_render_path(visual['assets_by_shot']['organ']).is_file():
            visual['shots']=['card']
            visual['assets_by_shot']={}
            visual['asset_ids']=[]
            visual['asset_selections']=[]
    prepare_scene_assets(visuals)
    asset_preparation_seconds=time.monotonic()-phase_start
    phase_start=time.monotonic()
    headers={s['scene_id']:banner(s,visuals[s['scene_id']]['shots'][0],lang,len(scenes),fictional,i)
             for i,s in enumerate(scenes,1)}
    cards={(s['scene_id'],sh):card(s,sh,lang) for s in scenes for sh in visuals[s['scene_id']]['shots']}
    subs={c['text']:captions(c['text'],lang) for c in cues}
    layout_seconds=time.monotonic()-phase_start
    def current(frame):
        return next((c['text'] for c in cues if c['start']<=frame*2000<c['end']),None)
    pivots={}
    lab_cues={}
    lab_scenes=[s['scene_id'] for s in scenes if visuals[s['scene_id']]['shots']==['laboratory']]
    summary=[m for sid in lab_scenes for m in visuals[sid]['laboratory_measurements']]
    for s,timing in zip(scenes,meta['scenes'],strict=True):
        scene_cues=[c for c in cues if c['scene_id']==s['scene_id']]
        shots=visuals[s['scene_id']]['shots']
        if shots==['laboratory']:
            sid=s['scene_id']
            measurements=visuals[sid]['laboratory_measurements']
            selected=0
            start=timing['start_frame']
            for c in scene_cues:
                matched=next((i for i,m in enumerate(measurements)
                    if re.search(r'(?<![\d.])'+re.escape(str(m['value']))+r'(?!\d)',c['text'])),None)
                if matched is not None and matched!=selected:
                    selected=matched
                    start=c['start']//2000
                lab_cues[(sid,c['text'])]=(selected,start)
            if sid==lab_scenes[-1] and len(summary)>1:
                visual=visuals[sid]
                visual['summary_measurements']=summary
                # Reserve the final spoken wrap-up for a combined view.
                visual['summary_frame']=max(timing['start_frame'],timing['end_frame']-min(192,max(48,round(timing['duration_seconds']*5))))
        if len(shots)>1:
            pivots[s['scene_id']]=_audio_cut_points(scene_cues,shots,timing)
    if only_preview:
        for s,timing in zip(scenes,meta['scenes'],strict=True):
            n=timing['end_frame']-timing['start_frame']
            for i in range(len(visuals[s['scene_id']]['shots'])):
                at=int(n*(.7 if i else .23))
                img=compose(s,lang,at,n,current(timing['start_frame']+at),headers,cards,subs,
                            pivots.get(s["scene_id"]),visuals[s['scene_id']])
                img.save(ROOT/'preview'/f"{lang}-{s['scene_id']}-{i}.png")
        return
    encoder,options=encoder_options()
    start=time.monotonic()
    composition_seconds=0.0
    pipe_write_seconds=0.0
    scene_profiles=[]
    path=out/f'MedStory-{lang.upper()}.mp4'
    selected_assets=sorted({
        asset_id for visual in visuals.values()
        for asset_id in [
            *visual['asset_ids'],
            *(item['asset_id'] for item in visual['procedural_animation_assets']),
        ]
    })
    attribution_text='; '.join(sorted({
        record.attribution for asset_id in selected_assets
        if (record:=asset_by_id(asset_id)) is not None and record.attribution
    }))
    cmd=[FF,'-y','-hide_banner','-loglevel','error','-f','rawvideo','-pix_fmt','rgb24','-s','1280x720','-r','24','-i','pipe:0',
         '-i',str(out/f'narration-{lang}.wav'),'-i',str(out/f'subtitles-{lang}.srt'),
         '-map','0:v','-map','1:a','-map','2:s','-c:v',encoder,*options,'-pix_fmt','yuv420p',
         '-c:a','aac','-b:a','160k','-c:s','mov_text','-metadata:s:a:0','language='+('ara' if lang=='ar' else 'eng'),
         '-metadata:s:s:0','language='+('ara' if lang=='ar' else 'eng'),'-disposition:s:0','0','-movflags','+faststart',
         '-metadata','title=MedStory AI | Medical education','-metadata','comment='+attribution_text,str(path)]
    if progress:
        progress(0,meta["frames"])
    print('ENCODE',lang,meta['frames'],flush=True)
    proc=subprocess.Popen(cmd,stdin=subprocess.PIPE)
    try:
        previous=None
        for s,timing in zip(scenes,meta['scenes'],strict=True):
            n=timing['end_frame']-timing['start_frame']
            visual=visuals[s['scene_id']]
            scene_compose=0.0
            scene_write=0.0
            timing['shots']=visual['shots']
            timing['visual_plan']=visual
            cuts=pivots.get(s['scene_id'],[])
            timing['cut_frames']=[round(timing['start_frame']+n*cut) for cut in cuts]
            timing['cut_frame']=timing['cut_frames'][0] if timing['cut_frames'] else None
            for at in range(n):
                compose_start=time.monotonic()
                cue=current(timing['start_frame']+at)
                absolute=timing['start_frame']+at
                active=lab_cues.get((s['scene_id'],cue))
                if active:
                    active=(active[0],min(1,(absolute-active[1])/32))
                im=compose(s,lang,at,n,cue,headers,cards,subs,
                           pivots.get(s['scene_id']),visual,active)
                if absolute>=visual.get('summary_frame',meta['frames']):
                    items=visual['summary_measurements']
                    pages=math.ceil(len(items)/4)
                    page=min(pages-1,int(pages*(absolute-visual['summary_frame'])/(timing['end_frame']-visual['summary_frame'])))
                    im.paste(laboratory_scene(items[page*4:page*4+4],lang,1),(0,95))
                if previous is not None and at<8:
                    area=(0,95,W,610)
                    # Keep the subject visible while replacing the outgoing image.
                    im.paste(Image.blend(previous,im.crop(area),physiology.smooth((at+1)/8)),(0,95))
                if at==n-1:previous=im.crop((0,95,W,610))
                composed=time.monotonic()-compose_start
                composition_seconds+=composed
                scene_compose+=composed
                write_start=time.monotonic()
                proc.stdin.write(im.tobytes())
                if progress and ((absolute+1)%24==0 or absolute+1==meta["frames"]):
                    progress(absolute+1,meta["frames"])
                written=time.monotonic()-write_start
                pipe_write_seconds+=written
                scene_write+=written
            scene_profiles.append({
                'scene_id':s['scene_id'],'frames':n,
                'composition_seconds':round(scene_compose,3),
                'encoder_backpressure_seconds':round(scene_write,3),
            })
            print(lang,s['scene_id'],round(time.monotonic()-start,2),flush=True)
    finally:
        proc.stdin.close()
        finalize_start=time.monotonic()
        status=proc.wait()
        ffmpeg_finalize_seconds=time.monotonic()-finalize_start
    if status:raise RuntimeError('FFmpeg failed')
    profile={
        'planning_seconds':round(planning_seconds,3),
        'asset_preparation_seconds':round(asset_preparation_seconds,3),
        'layout_seconds':round(layout_seconds,3),
        'frame_composition_seconds':round(composition_seconds,3),
        'encoder_backpressure_seconds':round(pipe_write_seconds,3),
        'ffmpeg_finalize_seconds':round(ffmpeg_finalize_seconds,3),
        'render_wall_seconds':round(time.monotonic()-start,3),
        'total_wall_seconds':round(time.monotonic()-overall_start,3),
        'frame_count':meta['frames'],
        'frame_size_bytes':W*H*3,
        'scenes':scene_profiles,
    }
    narration_segments=[{
        "scene_id":cue["scene_id"],
        "text":cue["text"],
        "start_sample":cue["start"],
        "end_sample":cue["end"],
        "start_seconds":round(cue["start"]/meta["rate"],3),
        "end_seconds":round(cue["end"]/meta["rate"],3),
        "source_fact_ids":next(
            (scene.get("patient_fact_ids",[]) for scene in scenes
             if scene["scene_id"]==cue["scene_id"]),[]
        ),
    } for cue in cues]
    selected_targets=sorted({
        target for visual in visuals.values() for target in visual["anatomical_targets"]
    })
    selected_organs=sorted({
        visual["focus"] for visual in visuals.values() if visual["focus"]
    })
    selected_concepts=sorted({
        evidence_id for visual in visuals.values() for evidence_id in visual["medical_evidence_ids"]
    })
    selected_animations=sorted({
        animation_id for visual in visuals.values()
        for animation_id in [
            *visual["animation_ids"],
            *(item["asset_id"] for item in visual["procedural_animation_assets"]),
        ]
    })
    (out/f'render-{lang}.json').write_text(json.dumps(dict(
        seconds=profile['render_wall_seconds'],profile=profile,fps=FPS,frames=meta['frames'],
        video=path.name,encoder=encoder,selected_asset_ids=selected_assets,
        selected_organs=selected_organs,selected_anatomical_targets=selected_targets,
        medical_concepts=selected_concepts,
        selected_animation_assets=selected_animations,
        generic_fallback_usage={
            "scene_ids":[scene["scene_id"] for scene in scenes
                         if visuals[scene["scene_id"]]["fallback_used"]],
            "reasons":{scene["scene_id"]:visuals[scene["scene_id"]]["fallback_reason"]
                       for scene in scenes if visuals[scene["scene_id"]]["fallback_used"]},
        },
        visual_quality=visual_quality,
        animation_registry_audit=animation_registry_audit(),
        narration_segments=narration_segments,
        scenes=meta['scenes']
    ),indent=2,ensure_ascii=False),'utf8')

if __name__=='__main__':
    for lang in ('en','ar'):make(lang,'preview' in sys.argv)
