"""Private, single-worker MedStory media service. Jobs never share patient outputs."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Literal
import hashlib,json,secrets,subprocess,threading,time,os
from contextlib import asynccontextmanager
from fastapi import FastAPI,HTTPException,Request,Response
from fastapi.responses import FileResponse,JSONResponse
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel,ConfigDict,Field
from jsonschema import Draft202012Validator
import httpx
import video,voice,verify
from medical_asset_registry import asset_by_id,load_registry

ROOT=video.ROOT
JOBS=ROOT/'jobs'
JOBS.mkdir(exist_ok=True)
MEDICAL_ROOT=Path(os.getenv('MEDSTORY_MEDICAL_ROOT') or ROOT.parent/'medical-ai')
AI=Path(os.getenv('MEDSTORY_MEDICAL_PYTHON') or MEDICAL_ROOT/'.venv/Scripts/python.exe')
SCHEMAS={k:Draft202012Validator(json.loads((ROOT/'input/schemas'/(name+'.json')).read_text('utf8')))
         for k,name in [('video_plan','VideoPlan'),('verified_facts','VerifiedFacts')]}
lock=threading.Lock()
queue=ThreadPoolExecutor(max_workers=1,thread_name_prefix='media')
pending=threading.BoundedSemaphore(4)
states={}
frame_counts={}
description_slot=threading.BoundedSemaphore(1)
class JobRequest(BaseModel):
    model_config=ConfigDict(extra='forbid')
    video_plan:dict
    verified_facts:dict
    source:dict
    languages:list[Literal['en','ar']]=Field(default_factory=lambda:['en','ar'],min_length=1,max_length=2)

class Status(BaseModel):
    job_id:str
    state:Literal['queued','running','ready','failed']
    phase:str
    elapsed_seconds:float
    manifest_url:str|None=None
    error:str|None=None

@asynccontextmanager
async def lifetime(app):
    yield
    queue.shutdown(wait=True)
app=FastAPI(title='MedStory Multimedia',version='1.0.0',lifespan=lifetime)

@app.exception_handler(RequestValidationError)
async def invalid(request,exc):
    return JSONResponse({'detail':'Invalid media request'},status_code=422)

@app.middleware('http')
async def private(request:Request,call_next):
    token=os.getenv('MEDSTORY_MEDIA_TOKEN')
    if token and request.url.path.startswith('/v1/jobs'):
        expected=('Bearer '+token).encode()
        if not secrets.compare_digest(request.headers.get('authorization','').encode(),expected):
            return JSONResponse({'detail':'Unauthorized'},status_code=401,headers={'Cache-Control':'no-store'})
    if request.method=='POST':
        size=request.headers.get('content-length')
        if not size or not size.isdecimal() or int(size)>2_000_000:
            return JSONResponse({'detail':'Send JSON up to 2 MB with Content-Length'},status_code=413)
    response=await call_next(request)
    response.headers['Cache-Control']='private, no-store'
    response.headers['X-Content-Type-Options']='nosniff'
    return response

def validate(body):
    data=body.model_dump()
    if len(set(body.languages))!=len(body.languages):raise ValueError('Repeated language')
    for k,schema in SCHEMAS.items():
        if not schema.is_valid(data[k]):raise ValueError('Invalid schema')
    src=body.source
    if type(src.get('fictional')) is not bool:
        raise ValueError('Explicit source classification required')
    if src['fictional'] is False:
        # Live requests must come from a current, publication-ready review.
        token=body.verified_facts['review_id']
        if len(token)!=48 or any(c not in '0123456789abcdef' for c in token):raise ValueError('Invalid review')
        with httpx.Client(base_url=os.getenv('MEDICAL_AI_URL','http://127.0.0.1:8012'),trust_env=False,timeout=10) as c:
            review=c.get('/v1/fact-reviews/'+token).json()['data']
            facts=c.get('/v1/verified-facts/'+token).json()['data']
            pub=c.post('/v1/fact-reviews/'+token+'/publication',json={'revision':facts['revision']}).json()['data']
        if facts!=body.verified_facts or pub!=body.video_plan or not review['source_reviewed']:
            raise ValueError('Unpublished revision')
        pages=[{k:p[k] for k in ('page','text')} for p in review['report']['pages']]
        if pages!=src['pages']:raise ValueError('Source mismatch')
    elif src.get('simulated_review') is not True or src.get('clinical_validation') is not False:
        raise ValueError('Invalid fictional status')
    run=subprocess.run([str(AI),'-B',str(ROOT/'src/check_story.py')],input=json.dumps(data,ensure_ascii=False).encode(),
        stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,cwd=ROOT,timeout=40)
    if run.returncode:raise ValueError('Canonical replay failed')

def save(path,value):
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(value,ensure_ascii=False,indent=2),'utf8')
    os.replace(tmp,path)

def qwen_evaluation_summary():
    path=ROOT/'eval'/'qwen_visual_planner_structured.json'
    if not path.is_file():
        return {'cases':None,'passed':None,'passed_all_safety_cases':False}
    report=json.loads(path.read_text('utf8'))
    return {
        'cases':report['cases'],
        'passed':report['passed'],
        'passed_all_safety_cases':report['passed_all_safety_cases'],
    }

def update(uid,**changes):
    with lock:
        states[uid].update(changes)
        info=states[uid]
        info['elapsed_seconds']=round(time.perf_counter()-info['started'],3)
        save(JOBS/uid/'status.json',{k:v for k,v in info.items() if k!='started'})

def record_frames(uid,lang,count,total):
    with lock:
        frame_counts.setdefault(uid,{})[lang]=dict(submitted=count,total=total)

def worker(uid,data):
    out=JOBS/uid/'media'
    plan=data['video_plan']
    result={}
    try:
        out.mkdir()
        update(uid,state='running',phase='voice')
        for lang in data['languages']:
            update(uid,phase='voice-'+lang)
            voice.make(lang,plan=plan,out=out,fictional=data['source']['fictional'])
            update(uid,phase='assembly-'+lang)
            video.make(lang,plan=plan,out=out,fictional=data['source']['fictional'],
                       verified_facts=data['verified_facts'],
                       progress=lambda count,total:record_frames(uid,lang,count,total))
            update(uid,phase='verification-'+lang)
            result[lang]=verify.checks(lang,out=out,plan=plan,
                                       verified_facts=data['verified_facts'])
        elapsed=round(time.perf_counter()-states[uid]['started'],3)
        visual_plans=[
            scene['visual_plan']
            for language_result in result.values()
            for scene in language_result['scenes']
            if scene.get('visual_plan')
        ]
        selected_asset_ids=sorted({
            asset_id for visual in visual_plans for asset_id in visual.get('asset_ids',[])
        })
        selected_assets=[]
        for asset_id in selected_asset_ids:
            asset=asset_by_id(asset_id)
            if asset is None:
                raise ValueError(f"Selected asset is absent from the validated registry: {asset_id}")
            selected_assets.append({
                'asset_id':asset.asset_id,'name':asset.asset_name,'source_url':asset.source_url,
                'license':asset.license,'license_url':asset.license_url,
                'attribution':asset.attribution,'medical_review_status':asset.medical_review_status,
                'local_path':asset.local_path,'media_type':asset.media_type,
                'source_id':asset.source_id,'sha256':asset.sha256,'tags':asset.tags,
            })
        registry=load_registry()
        qwen_eval=qwen_evaluation_summary()
        manifest=dict(job_id=uid,version='1.0',status='ready',fictional=data['source']['fictional'],
            clinical_validation=False,revision=plan['revision'],scene_count=len(plan['scenes']),
            accepted_fact_count=len(data['verified_facts']['facts']),evidence=plan['evidence'],
            visual_planner=dict(version='2.0',strategy='verified-facts-gated local registry',
                anatomy='verified conditions and published scene targets only',
                patient_specific_damage=False,asset_registry_version=registry.generated_at_source_version,
                selected_asset_ids=selected_asset_ids,assets=selected_assets,
                animation_ids=sorted({x for visual in visual_plans for x in visual.get('animation_ids',[])}),
                camera_presets=sorted({x for visual in visual_plans for x in visual.get('camera_presets',[])}),
                qwen_routing=dict(model='Qwen2.5-3B-Instruct Q4_K_M (local)',
                    strict_cases=qwen_eval['cases'],passed=qwen_eval['passed'],
                    passed_all_safety_cases=qwen_eval['passed_all_safety_cases'],
                    used_for_final_routing=False,
                    reason='Benchmark output is advisory only; verified-facts-gated deterministic planning remains authoritative')),
            total_generation_seconds=elapsed,media=result,media_base=f'/v1/jobs/{uid}/media/',
            cache_used=sorted({k for lang in result.values() for s in lang['scenes'] for k in s['shots']
                               if (ROOT/'frames'/k/'loop.mp4').exists()}),
            attribution='Per-asset attribution is listed in visual_planner.assets',
            license='See visual_planner.assets for each selected asset license and share-alike terms',
            illustrations=[
                dict(asset_id=asset.asset_id,name=asset.asset_name,author=asset.attribution,
                     source=asset.source_url,license=asset.license_url,
                     changes='Rasterized, resized or cropped for the educational scene')
                for asset_id in selected_asset_ids
                if (asset:=asset_by_id(asset_id)) is not None and asset.media_type=='illustration'
            ],
            review='Automated decode and timing checks only. Human pronunciation and visual review pending.',
            distribution='Private review only. Arabic dataset redistribution rights unconfirmed.')
        save(JOBS/uid/'manifest.json',manifest)
        update(uid,state='ready',phase='complete',manifest_url=f'/v1/jobs/{uid}/manifest')
    except Exception as exc:
        print('Video job failed',uid,type(exc).__name__,flush=True)
        error=str(exc) if isinstance(exc,voice.NarrationError) else 'Rendering or verification failed'
        update(uid,state='failed',phase='failed',error=error)
    finally:pending.release()

def get_status(uid):
    if len(uid)!=32 or any(c not in '0123456789abcdef' for c in uid):raise HTTPException(404,'Job unavailable')
    with lock:
        if uid in states:
            current=states[uid].copy()
            if current['state'] in ('queued','running'):
                current['elapsed_seconds']=round(time.perf_counter()-current['started'],3)
            current.pop('started')
            return current
    path=JOBS/uid/'status.json'
    if not path.is_file():raise HTTPException(404,'Job unavailable')
    saved=json.loads(path.read_text('utf8'))
    if saved['state'] in ('queued','running'):
        saved.update(state='failed',phase='interrupted',error='Worker stopped before completion')
    return saved

@app.get('/health')
def health():
    return {'status':'up','worker_count':1,'available_languages':['en','ar']}

@app.post('/v1/jobs',status_code=202,response_model=Status)
def submit(body:JobRequest):
    """Accept a source-reviewed, deterministic publication and its matching facts."""
    start=time.perf_counter()
    if not pending.acquire(blocking=False):raise HTTPException(429,'Queue full')
    try:
        validate(body)
        uid=secrets.token_hex(16)
        (JOBS/uid).mkdir()
        with lock:states[uid]=dict(job_id=uid,started=start,state='queued',phase='queued',error=None,manifest_url=None)
        update(uid)
        queue.submit(worker,uid,body.model_dump())
    except Exception:
        pending.release()
        raise HTTPException(422,'Invalid story, source review, or publication revision')
    return get_status(uid)

@app.get('/v1/jobs/{job_id}',response_model=Status)
def status(job_id:str):return get_status(job_id)

@app.get('/v1/jobs/{job_id}/progress')
def progress(job_id:str):
    """Real phase and submitted frames. No estimated percentage for synthesis or verification."""
    current=get_status(job_id)
    with lock:
        frames=frame_counts.get(job_id,{}).copy()
    if current['state']=='ready' and not frames:
        for lang,item in manifest(job_id)['media'].items():
            frames[lang]=dict(submitted=item['frames'],total=item['frames'])
    return dict(**current,frames=frames)

@app.get('/v1/jobs/{job_id}/described-audio/{lang}',response_class=Response,
         responses={200:{'content':{'audio/wav':{}}}})
def described_audio(job_id:str,lang:Literal['en','ar']):
    """Return a local audio-only edition with visual orientation before each scene."""
    item=manifest(job_id)['media'].get(lang)
    if item is None:
        raise HTTPException(404,'Language unavailable')
    if not description_slot.acquire(blocking=False):
        raise HTTPException(429,'Description worker busy')
    try:
        from accessibility import describe
        data=describe(item,JOBS/job_id/'media',lang)
        return Response(data,media_type='audio/wav')
    except (ValueError,OSError,RuntimeError,KeyError) as exc:
        raise HTTPException(503,'Description unavailable') from exc
    finally:
        description_slot.release()

@app.get('/v1/jobs/{job_id}/manifest')
def manifest(job_id:str):
    if get_status(job_id)['state']!='ready':raise HTTPException(409,'Media not ready')
    return json.loads((JOBS/job_id/'manifest.json').read_text('utf8'))

@app.get('/v1/jobs/{job_id}/media/{path:path}',response_class=FileResponse)
def media(job_id:str,path:str):
    """Read a completed file by its exact manifest path. Supports HTTP Range."""
    info=manifest(job_id)
    allowed=set()
    for item in info['media'].values():
        for k in ('video','audio','transcript','timing','ffprobe','pronunciation'):allowed.add(item[k]['path'])
        allowed.update(x['path'] for x in item['subtitles'].values())
        allowed.update(x['audio'] for x in item['scenes'])
    if path not in allowed:raise HTTPException(404,'Media not found')
    file=JOBS/job_id/'media'/path
    if not file.is_file():raise HTTPException(404,'Media missing')
    return FileResponse(file,media_type={'.mp4':'video/mp4','.wav':'audio/wav','.vtt':'text/vtt',
        '.srt':'application/x-subrip','.json':'application/json','.txt':'text/plain'}[file.suffix])
