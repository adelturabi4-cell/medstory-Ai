"""Read-only canonical replay of the frozen storytelling layer. No NLP or training."""
import json,sys,os
from pathlib import Path
sys.path.insert(0,os.getenv('MEDSTORY_MEDICAL_ROOT') or str(Path(__file__).resolve().parents[2]/'medical-ai'))
from medstory.planning import PlanningRequest,VideoPlan
from medstory.gateway import VerifiedFacts,SourceReview,Decision,LAB_FIELDS
from medstory.storytelling import story

def require(ok):
    if not ok:raise ValueError("Invalid review provenance or story")

def check(data):
    facts=VerifiedFacts.model_validate(data['verified_facts'])
    plan=VideoPlan.model_validate(data['video_plan'])
    source=data['source']
    review=SourceReview.model_validate(source['source_review'])
    require(review.complete and review.source_checked and review.revision<facts.revision)
    pages={x.page:x.text for x in review.pages}
    require(len(pages)==len(review.pages) and source['pages']==review.model_dump()['pages'])
    require(facts.revision==plan.revision and len(facts.facts)>0)
    approved={}
    for entry in source['decisions']:
        action=Decision.model_validate(entry)
        require(action.revision<facts.revision)
        approved[action.fact_id]=action
    for f in facts.facts:
        ref=f.source
        require(ref.source_id==source['source_id'] and ref.document_sha256==source['sha256'])
        page=pages[ref.page]
        require(0<=ref.start<ref.end<=len(page))
        quote=page[ref.start:ref.end]
        decision=approved[f.fact_id]
        require(decision.action==f.state and decision.source_checked)
        if f.measurement:
            require(set(decision.checked_fields)==LAB_FIELDS and f.measurement.name in quote)
            if decision.correction:
                require(decision.correction.model_dump()==f.measurement.model_dump(exclude={'name'}))
            else:
                require(f.measurement.value in quote and f.measurement.unit in quote)
                require(all(v in quote for v in f.measurement.reference_interval or []))
        else:require(quote==f.text)
    require(set(x.fact_id for x in facts.facts)=={k for k,v in approved.items() if v.action!='rejected'})
    require(story(facts,PlanningRequest(revision=facts.revision))==plan)
    require(len(plan.scenes)<=64 and all(s.scene_id==f'scene-{i:02}' for i,s in enumerate(plan.scenes,1)))
    for s in plan.scenes:
        for lang in ('en','ar'):
            text=getattr(s,'narration_'+lang)
            require(0<len(text)<=2500 and text==' '.join(text.split()))
if __name__=='__main__':
    check(json.load(sys.stdin.buffer))
