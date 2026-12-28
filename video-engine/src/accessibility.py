"""Generate an audio-only description from the verified render, never a sample plan."""
import io
import wave
import numpy as np
from piper_tts import PiperVoice, SynthesisConfig
from medstory.body_map import region_label
from voice import ROOT, RATE, piper_audio, read_audio

SHOTS = {
    'body':('A body illustration appears.','يظهر رسم للجسم.'),
    'heart':('The view shows the heart.','يظهر القلب.'),
    'coronary':('A diagram shows the coronary arteries.','يظهر رسم للشرايين التاجية.'),
    'brain':('The view shows the brain.','يظهر الدماغ.'),
    'pancreas':('The view shows the pancreas.','يظهر البنكرياس.'),
    'kidneys':('The view shows the kidneys.','تظهر الكليتان.'),
    'blood':('An animation shows blood flow.','تظهر حركة الدم في رسم متحرك.'),
    'glucose':('An animation shows glucose movement.','تظهر حركة السكر في رسم متحرك.'),
    'cellular':('An animation shows transport across a cell membrane.','يظهر رسم متحرك للنقل عبر غشاء الخلية.'),
    'filtration':('An animation shows filtration in a kidney tubule.','يظهر رسم متحرك للترشيح في أنبوب كلوي.'),
    'laboratory':('A chart displays the laboratory result and any reported interval.','يعرض مخطط نتيجة الفحص والمجال المرجعي إن ورد.'),
    'illustration':('A medical illustration appears.','يظهر رسم طبي.'),
    'organ':('An anatomical model appears.','يظهر نموذج تشريحي.'),
    'card':('A text card appears.','تظهر بطاقة نصية.'),
    'lungs':('The lungs are shown.','تظهر الرئتان.'),
    'liver':('The liver is shown.','يظهر الكبد.'),
    'digestive':('The digestive system is shown.','يظهر الجهاز الهضمي.'),
    'urinary':('The urinary system is shown.','يظهر الجهاز البولي.'),
    'skeletal':('The skeleton is shown.','يظهر الهيكل العظمي.'),
    'obstruction':('A diagram illustrates an obstruction.','يوضح رسم انسدادا.'),
}

def describe(item, directory, lang):
    model=PiperVoice.load(ROOT/'voices'/(lang+'.onnx'))
    settings=SynthesisConfig(length_scale=1.06 if lang=='en' else .84,noise_scale=.48,noise_w_scale=.4)
    pieces=[]
    for scene in item['scenes']:
        if 'pain_map' in scene['shots']:
            names = [region_label(key,lang) for key in scene['visual_plan']['pain_regions']]
            description = ('تشير العلامات إلى مواضع الألم المذكورة. ' + '، '.join(names)
                           if lang=='ar' else 'Markers show reported pain. ' + ', '.join(names))
        else:
            description=' '.join(SHOTS[shot][lang=='ar'] for shot in scene['shots'])
        audio=read_audio(directory/scene['audio'])
        if len(audio)!=(scene['end_frame']-scene['start_frame'])*2000:
            raise ValueError('Invalid audio')
        pieces.extend([piper_audio(model,description,settings),np.zeros(RATE//3,dtype=np.int16),audio])
    stream=io.BytesIO()
    with wave.open(stream,'wb') as writer:
        writer.setparams((1,2,RATE,0,'NONE','not compressed'))
        writer.writeframes(np.concatenate(pieces).astype('<i2').tobytes())
    return stream.getvalue()
