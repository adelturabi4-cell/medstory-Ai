import html
import numpy as np
from azure_voice import credentials, voice_name

def synthesize_batch(scripts, lang):
    import azure.cognitiveservices.speech as speech
    region,key=credentials()
    config=speech.SpeechConfig(subscription=key,region=region)
    config.set_speech_synthesis_output_format(speech.SpeechSynthesisOutputFormat.Raw48Khz16BitMonoPcm)
    locale,rate=('en-US','-5%') if lang=='en' else ('ar-SA','-8%')
    body=''.join(f'<bookmark mark="p{i}"/><prosody rate="{rate}" pitch="-2%">{html.escape(text)}</prosody><break time="200ms"/>' for i,text in enumerate(scripts))
    ssml=f'<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" xml:lang="{locale}"><voice name="{html.escape(voice_name(lang))}">{body}</voice></speak>'
    if len(ssml.encode())>48000:
        raise ValueError('SSML size')
    synth=speech.SpeechSynthesizer(speech_config=config,audio_config=None)
    marks=[]
    words=[]
    synth.bookmark_reached.connect(lambda event:marks.append((event.text,round(event.audio_offset*48000/10000000))))
    synth.synthesis_word_boundary.connect(lambda event:words.append(round(event.audio_offset*48000/10000000)))
    result=synth.speak_ssml_async(ssml).get()
    if result.reason!=speech.ResultReason.SynthesizingAudioCompleted:
        raise RuntimeError('Azure batch incomplete')
    pcm=np.frombuffer(result.audio_data,dtype='<i2')
    if [m[0] for m in marks]!=[f'p{i}' for i in range(len(scripts))]:
        raise ValueError('Missing bookmarks')
    offsets=[m[1] for m in marks]+[len(pcm)]
    if offsets[0]!=0 or len(pcm)>=48000*590:
        raise ValueError('Invalid audio span')
    clips={}
    for script,a,b in zip(scripts,offsets,offsets[1:]):
        if b-a<4800 or not any(a<=w<b for w in words):
            raise ValueError('Invalid cue timing')
        clip=pcm[a:b]
        if np.max(np.abs(clip.astype(float)))<100:
            raise ValueError('Silent cue')
        clips[script]=clip
    print('Bookmarks',offsets,'words',len(words),flush=True)
    return clips

def install(voice,measure):
    # The running harness owns the timing hooks.
    benchmark=__import__('__main__')
    original=voice.make
    def make(lang,**kwargs):
        scripts=list(dict.fromkeys(voice.spoken(p,lang) for scene in kwargs['plan']['scenes'] for p in voice.parts(scene['narration_'+lang])))
        voice.reserve_request()
        before=benchmark.azure_synthesis
        benchmark.azure_synthesis=synthesize_batch
        try:
            recordings=measure(scripts,lang)
        finally:
            benchmark.azure_synthesis=before
        old=voice.azure_synthesize
        voice.azure_synthesize=lambda script,lang:recordings[script]
        reserve=voice.reserve_request
        voice.reserve_request=lambda:None
        try:
            return original(lang,**kwargs)
        finally:
            voice.reserve_request=reserve
            voice.azure_synthesize=old
            voice.make=original
    voice.make=make
