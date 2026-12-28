"""Read-only projections of the gateway for the platform's four fact categories."""
from .body_map import from_review

def project(review, summary=None):
    facts=[]
    for f in review.candidates:
        lab=f.measurement
        category={'event_date':'timeline','follow_up':'timeline','condition':'condition',
                  'laboratory':'laboratory'}.get(f.label,'symptom')
        state={'verified':'approved','corrected':'corrected','rejected':'rejected'}.get(f.state,'pending')
        value=(lab.qualifier or '')+(lab.value or '') if lab else f.text
        interval='–'.join(lab.reference_interval) if lab and lab.reference_interval else None
        facts.append(dict(id=f.fact_id,category=category,title=lab.name if lab else f.label.replace('_',' ').capitalize(),
            value=value,detail=f.assertion,unit=lab.unit if lab else None,referenceRange=interval,
            source=f'Page {f.source.page} · {f.original_quote}',status=state))
    automatic = review.automatic
    return dict(revision=review.revision,source_reviewed=review.source_reviewed,facts=facts,
                source_method=review.source_history[-1].validation_method if review.source_history else None,
                automatic_review=dict(accepted=sum(reason is None for reason in automatic.values()),
                    rejected=sum(reason is not None for reason in automatic.values()),
                    left_for_review=sum(f["status"]=="pending" for f in facts)),
                exclusions={key: reason for key,reason in automatic.items() if reason},
                pain=from_review(review),summary=summary,
                evidence={f.fact_id:f.model_dump() for f in review.candidates})
