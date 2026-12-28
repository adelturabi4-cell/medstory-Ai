import sys,json,copy,hashlib
from pathlib import Path
import pytest
from PIL import ImageChops, ImageStat
from fastapi.testclient import TestClient
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from service import validate,JobRequest,app
from video import route
from voice import spoken,parts
from scene_planner import plan_scene
from video import laboratory_scene

def case(folder):
    return {k:json.loads((folder/(k+'.json')).read_text('utf8')) for k in ('source','video_plan','verified_facts')}

@pytest.mark.parametrize('name',['primary','myocardial_infarction','ischemic_stroke'])
def test_frozen_publications(name):
    data=case(ROOT/'input/fixtures'/name)
    validate(JobRequest(**data))
    wanted={'primary':{'pancreas','kidneys'},'myocardial_infarction':{'heart','coronary'},'ischemic_stroke':{'brain'}}[name]
    used={x for s in data['video_plan']['scenes'] for x in route(s,data['verified_facts'])}
    assert wanted<=used
    for scene in data['video_plan']['scenes']:
        for lang in ('en','ar'):
            text=scene['narration_'+lang]
            assert ' '.join(parts(text))==text

@pytest.mark.parametrize('key',['text','anchors','review','revision','lab'])
def test_tampering(key):
    body=case(ROOT/'cases/demo-042')
    if key=='text':body['video_plan']['scenes'][0]['narration_ar']+=' ٤٤'
    if key=='anchors':body['video_plan']['scenes'][0]['source_references']=[]
    if key=='review':body['source']['source_review']['complete']=False
    if key=='revision':body['verified_facts']['revision']+=1
    if key=='lab':body['verified_facts']['facts'][-2]['measurement']['value']='44'
    with pytest.raises(ValueError):validate(JobRequest(**body))

def test_verified_pain_only_and_animated_patient_sides():
    from video import pain_frame, pain_layout
    facts = {"facts": [
        dict(fact_id="f1", label="symptom_type", text="Pain", assertion="documented", state="verified"),
        dict(fact_id="f2", label="location", text="left knee", symptom_id="f1", assertion="documented", state="verified"),
        dict(fact_id="f3", label="location", text="right shoulder", symptom_id="f1", assertion="documented", state="verified"),
        dict(fact_id="f4", label="location", text="right knee", symptom_id="f1", assertion="documented", state="rejected"),
    ]}
    scene = {"scene_id":"symptom", "scene_type":"symptom", "patient_fact_ids":["f1","f2","f3","f4"]}
    visual = plan_scene(scene, facts)
    assert visual.shots == ["pain_map"]
    assert visual.pain_regions == ["left_knee", "right_shoulder"]
    for lang in ("en","ar"):
        _, points = pain_layout(tuple(visual.pain_regions),lang)
        assert points[0][0] < 640 < points[1][0]
        assert ImageChops.difference(pain_frame(visual.pain_regions,lang,0),
                                     pain_frame(visual.pain_regions,lang,9)).getbbox()
    scene["patient_fact_ids"] = ["f1"]
    assert plan_scene(scene, facts).shots == ["card"]


def test_numeric_speech_without_fixture_constants():
    assert spoken('7.09 mg/dL','en')=='7 point zero nine mg/dL'
    assert spoken('٤٫٣','ar')=='أربعة فاصلة ثلاثة'
    assert spoken('7.90','ar')=='سبعة فاصلة تسعة صفر'
    assert spoken('Troponin I was 27 ng/L','en')=='troponin eye was 27 ng/L'
    assert spoken('التروبونين I 27 نانوغرام لكل لتر','ar')=='التروبونين آي 27 نانوغرام لكل لتر'

@pytest.mark.parametrize(('condition','focus','shot','animations'),[
    ('myocardial_infarction','heart','heart',{'medstory.heartbeat','medstory.cardiac-circulation'}),
    ('ischemic_stroke','brain','brain',{'medstory.cerebral-circulation','medstory.blood-circulation'}),
    ('t2d','pancreas','pancreas',{'medstory.insulin-activity','medstory.glucose-transport','medstory.cellular-processes'}),
    ('ckd','kidneys','kidneys',{'medstory.kidney-filtration','medstory.blood-circulation'}),
])
def test_documented_condition_visuals_require_a_verified_fact(condition,focus,shot,animations):
    scene={'scene_id':'condition','scene_type':'documented_condition',
           'patient_fact_ids':['f1'],'anatomical_targets':[],'medical_evidence_ids':[]}
    facts={'facts':[{'fact_id':'f1','state':'verified','assertion':'documented',
                     'condition_id':condition}]}
    visual=plan_scene(scene,facts)
    assert visual.focus==focus
    assert visual.shots==[shot]
    assert visual.animation_ids==[]
    assert not visual.illustrations_by_shot
    assert visual.animations==['highlight']
    function={**scene,'scene_type':'organ_function','anatomical_targets':[shot],
              'medical_evidence_ids':[condition+'.function']}
    functional=plan_scene(function,facts)
    assert functional.shots[0]==shot
    assert set(functional.animation_ids) & animations
    assert set(functional.animation_ids)<=animations
    assert visual.patient_specific_damage is False

def test_laboratory_fact_never_establishes_a_condition_or_patient_damage():
    lab={'fact_id':'f7','state':'verified','label':'laboratory',
         'measurement':{'name':'Troponin I','value':'27','unit':'ng/L'}}
    condition_scene={'scene_id':'condition','scene_type':'documented_condition',
                     'patient_fact_ids':['f7'],'anatomical_targets':[]}
    condition_visual=plan_scene(condition_scene,{'facts':[lab]})
    assert condition_visual.focus is None
    assert condition_visual.shots==['card']
    lab_scene={'scene_id':'lab','scene_type':'laboratory',
               'animation_instructions':'highlight_targets','patient_fact_ids':['f7'],
               'anatomical_targets':['myocardium'],'medical_evidence_ids':['lab.troponin']}
    lab_visual=plan_scene(lab_scene,{'facts':[lab]})
    assert lab_visual.focus is None
    assert lab_visual.shots==['laboratory']
    assert lab_visual.patient_specific_damage is False

def test_laboratory_visual_uses_reported_interval_and_animated_measurement():
    measurement=[{
        'name':'HbA1c','value':'8.2','unit':'%',
        'reference_interval':['4.0','5.6'],'reference_unit':None,
    }]
    start=laboratory_scene(measurement,'en',0)
    end=laboratory_scene(measurement,'en',1)
    assert start.size==(1280,515)
    assert ImageChops.difference(start,end).getbbox() is not None

def test_scoped_function_shots_do_not_inherit_a_condition_playbook():
    for targets,expected in (
        (['pancreas'],['pancreas','illustration','glucose']),
        (['cells','bloodstream'],['cellular']),
        (['kidneys','nephrons'],['kidneys','filtration']),
    ):
        scene={'scene_id':'function','scene_type':'organ_function','anatomical_targets':targets,
               'medical_evidence_ids':['t2d.function','ckd.function']}
        assert plan_scene(scene).shots==expected

def test_educational_motion_and_laboratory_markers():
    from physiology import sequence
    for shot in ('cellular','filtration'):
        assert ImageChops.difference(sequence(shot,12),sequence(shot,86)).getbbox()
    for value,position in [('0','below'),('5','within'),('12','above')]:
        measurement={'name':'Result','value':value,'unit':'mg/dL','reference_interval':['2','8']}
        image=laboratory_scene([measurement],'en',.6)
        pixels=[image.getpixel((x,229)) for x in range(214,1066)]
        marker=pixels.index((255,212,130))
        band=[i for i,p in enumerate(pixels) if p==(88,184,157)]
        assert ('below' if marker<min(band) else 'above' if marker>max(band) else 'within')==position

def test_fullscreen_illustration_renderer_loads_verified_registry_media():
    from scene_planner import _select_illustration
    from video import illustration_scene

    asset_id=_select_illustration('filtration','kidney-filtration')
    assert asset_id is not None
    image=illustration_scene(asset_id,'en')
    assert image.size==(1280,515)
    assert ImageStat.Stat(image).stddev[0]>8

def test_no_client_paths_or_duplicate_languages():
    data=case(ROOT/'cases/demo-042')
    with TestClient(app) as client:
        assert client.post('/v1/jobs',json={**data,'output':'../output'}).status_code==422
        assert client.post('/v1/jobs',json={**data,'languages':['en','en']}).status_code==422
        assert client.get('/v1/jobs/'+'a'*32).status_code==404
        assert client.get('/v1/jobs/invalid/media/anything').status_code==404

def test_cache_is_unchanged():
    for name,info in json.loads((ROOT/'frames/cache.json').read_text()).items():
        assert hashlib.sha256((ROOT/info['path']).read_bytes()).hexdigest()==info['clip_sha256']
    for line in (ROOT/'output/SHA256SUMS').read_text('utf8').splitlines():
        digest,name=line.split('  ',1)
        assert hashlib.sha256((ROOT/'output'/name).read_bytes()).hexdigest()==digest

def test_offline_library_and_circulation_variants(monkeypatch):
    import video,visual_library as library
    monkeypatch.setattr(video,'run_blender',lambda *args:pytest.fail('Unexpected Blender execution'))
    for name,process in [('myocardial_infarction','coronary'),('ischemic_stroke','cerebral')]:
        data=case(ROOT/'input/fixtures'/name)
        for s in data['video_plan']['scenes']:
            if s['scene_type'] not in ('organ_function','disease_mechanism'):continue
            visual=plan_scene(s,data['verified_facts']).model_dump()
            visual['variant']=library.variant_for(s)
            assert library.flow_for(visual)==process
            video.prepare_scene_assets({s['scene_id']:visual})
            if s['scene_type']=='disease_mechanism':
                assert visual['patient_specific_damage'] is False
                assert 'medstory.vessel-obstruction' in visual['animation_ids']
            assert ImageChops.difference(library.process_frame(process,visual['variant'],.2),
                                        library.process_frame(process,visual['variant'],.7)).getbbox()

def test_narration_segment_timestamps_drive_multi_shot_cuts():
    from video import _audio_cut_points
    cues=[
        {'start':0,'end':48000,'text':'The pancreas makes insulin.'},
        {'start':48000,'end':96000,'text':'Glucose moves through the bloodstream.'},
        {'start':96000,'end':144000,'text':'Cells take up the glucose.'},
    ]
    cuts=_audio_cut_points(cues,['pancreas','glucose','cellular'],
                           {'start_frame':0,'end_frame':144})

    assert len(cuts)==2
    assert cuts[0]<cuts[1]
    assert cuts==pytest.approx([1/6,1/3])

def test_single_result_without_reference_does_not_draw_scale():
    from video import lab_presentation
    m={'name':'eGFR','value':'43','unit':'mL/min','reference_interval':None}
    for lang in ('en','ar'):
        image=lab_presentation([m],lang,.8,0)
        assert image.crop((100,342,1180,371)).getcolors()==[(1080*29,(4,24,33))]

def test_real_patient_narration_stays_local(monkeypatch,tmp_path):
    import voice,numpy as np
    from types import SimpleNamespace
    monkeypatch.setenv('MEDSTORY_TTS_PROVIDER','azure')
    monkeypatch.setattr(voice,'azure_synthesize',lambda *args:pytest.fail('Unexpected cloud request'))
    model=SimpleNamespace(synthesize=lambda *a,**kw:[SimpleNamespace(audio_float_array=np.ones(2205))])
    monkeypatch.setattr(voice.PiperVoice,'load',lambda path:model)
    voice.make('en',plan={'scenes':[{'scene_id':'x','narration_en':'An example.'}]},out=tmp_path,fictional=False)
    assert json.loads((tmp_path/'timing-en.json').read_text('utf8'))['provider']=='piper'

def test_arabic_utf8_and_invalid_azure_response(monkeypatch):
    import azure_voice as az
    from types import SimpleNamespace
    monkeypatch.setattr(az,'credentials',lambda:('test','dummy'))
    def post(url,**kwargs):
        assert 'البنكرياس' in kwargs['data'].decode('utf8')
        return SimpleNamespace(status_code=200,content=b'bad')
    monkeypatch.setattr(az.requests,'post',post)
    with pytest.raises(EOFError):
        az.synthesize_pcm('البنكرياس','ar')
    with pytest.raises(ValueError):
        az.synthesize_pcm('????','ar')

def test_successful_phrase_cache_and_corruption(tmp_path,monkeypatch):
    import voice,numpy as np
    calls=[]
    def synth(text,lang):
        calls.append(text)
        return np.ones(4800,dtype=np.int16)
    monkeypatch.setattr(voice,'azure_synthesize',synth)
    for _ in range(2):
        voice.azure_audio('الإنسولين','ar',tmp_path)
    assert len(calls)==1
    next(tmp_path.glob('*.wav')).write_bytes(b'bad')
    voice.azure_audio('الإنسولين','ar',tmp_path)
    assert len(calls)==2

@pytest.mark.parametrize('mode',['empty','silent','nan','short','valid'])
def test_provider_failure_job(tmp_path,monkeypatch,mode):
    import voice,service,numpy as np
    from types import SimpleNamespace
    monkeypatch.setenv('MEDSTORY_TTS_PROVIDER','azure')
    monkeypatch.setattr(voice,'azure_configured',lambda:True)
    def failed(*args):
        raise ValueError('private provider details')
    monkeypatch.setattr(voice,'azure_synthesize',failed)
    samples=np.ones(2400)
    if mode=='silent':samples[:]=0
    if mode=='nan':samples[0]=np.nan
    if mode=='short':samples=samples[:1]
    model=SimpleNamespace(synthesize=lambda *a,**kw:[] if mode=='empty' else [SimpleNamespace(audio_float_array=samples)])
    monkeypatch.setattr(voice.PiperVoice,'load',lambda path:model)
    plan={'scenes':[{'scene_id':'sample','narration_ar':'البنكرياس.'}]}
    if mode=='valid':
        voice.make('ar',plan=plan,out=tmp_path)
        assert voice.read_audio(tmp_path/'narration-ar.wav').size>0
        return
    monkeypatch.setattr(service,'JOBS',tmp_path)
    monkeypatch.setattr(service,'states',{'test':{'started':0}})
    (tmp_path/'test').mkdir()
    monkeypatch.setattr(service.video,'make',lambda *a,**kw:pytest.fail('Unexpected rendering'))
    assert service.pending.acquire(blocking=False)
    service.worker('test',{'source':{'fictional':True},'video_plan':plan,'languages':['ar']})
    assert service.states['test']['state']=='failed'
    assert 'Azure and Piper failed' in service.states['test']['error']
    assert not list(tmp_path.rglob('*.mp4'))
