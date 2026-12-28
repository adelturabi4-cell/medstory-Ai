"""An optional audio-only edition with visual orientation before each narrated scene."""
from voice import ROOT,OUT,PLAN,make,wav,RATE, resample_poly
from piper_tts import PiperVoice,SynthesisConfig
import numpy as np
import wave, json, time
from pathlib import Path
DESCRIPTIONS=[
 ('A transparent body shows the organs in the abdomen.','يظهر جسم شفاف تتضح داخله أعضاء البطن.'),
 ('The pancreas lies across the front of the two kidneys in this view.','يظهر البنكرياس أمام الكليتين في هذا المنظر.'),
 ('The pancreas is shown beside the curved duodenum. In the blood vessel, gold dots represent glucose and turquoise shapes represent insulin.','يظهر البنكرياس بجوار الاثني عشر المنحني. في الوعاء الدموي، ترمز النقاط الذهبية إلى الجلوكوز والأشكال الفيروزية إلى الإنسولين.'),
 ('The paired kidneys give way to a simplified view of a filter and tubule.','تظهر الكليتان ثم رسم مبسط للمرشح والأنبوب الكلوي.'),
 ('A general illustration shows the pancreas and symbols moving through blood.','يعرض الرسم العام البنكرياس ورموزا تتحرك مع الدم.'),
 ('The filtration diagram shows particles moving into a tubule.','يصور رسم الترشيح حركة جزيئات داخل الأنبوب الكلوي.'),
 ('The body remains unmarked.','يظهر الجسم دون علامات.'),
 ('A neutral body illustration stays on screen.','تظل صورة الجسم التوضيحية على الشاشة.'),
 ('The laboratory section uses moving red blood cells as a general illustration.','يستخدم قسم المختبر خلايا الدم الحمراء المتحركة للتوضيح العام.'),
 ('Red cells move through a vessel.','تتحرك خلايا الدم الحمراء داخل وعاء دموي.'),
 ('The kidneys and nearby blood vessels are visible.','تظهر الكليتان والأوعية الدموية المجاورة.'),
 ('The image shows both kidneys.','تظهر الكليتان في الصورة.'),
 ('Red blood cells move across the screen.','تتحرك خلايا الدم الحمراء عبر الشاشة.'),
 ('The view returns to the abdomen.','يعود المشهد إلى البطن.')]
def describe(lang):
    voice=PiperVoice.load(ROOT/'voices'/(lang+'.onnx'))
    config=SynthesisConfig(length_scale=1.06 if lang=='en' else .84,noise_scale=.48,noise_w_scale=.4)
    combined=[];text=[];start=time.monotonic()
    for row,pair in zip(PLAN['scenes'],DESCRIPTIONS,strict=True):
        words=pair[lang=='ar']
        segments=[a.audio_float_array for a in voice.synthesize(words,syn_config=config)]
        x=resample_poly(np.concatenate(segments),320,147)
        x=np.asarray(x/abs(x).max()*23000,dtype=np.int16)
        combined.extend([x,np.zeros(RATE//3,dtype=np.int16)])
        with wave.open(str(OUT/'scenes'/lang/(row['scene_id']+'.wav'))) as w:
            combined.append(np.frombuffer(w.readframes(w.getnframes()),dtype='<i2'))
        text.append(words+'\n'+row['narration_'+lang])
    out=np.concatenate(combined)
    wav(OUT/f'described-{lang}.wav',out)
    (OUT/f'described-{lang}.txt').write_text('\n\n'.join(text)+'\n','utf8')
    print(lang,'audio edition',round(len(out)/RATE,3),'s',round(time.monotonic()-start,2),'s to produce',flush=True)
if __name__=='__main__':
    import sys
    for lang in sys.argv[1:] or ('en','ar'):describe(lang)
