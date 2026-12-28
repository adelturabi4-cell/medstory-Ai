"""Explicit pain sites only. Region names follow the platform's patient-side convention."""
import re
import json
from pathlib import Path
from .evidence import PAIN

CENTRAL = {
    'head':'head|رأس|الراس|الرأس', 'forehead':'forehead|الجبهة', 'nose':'nose|الأنف',
    'jaw':'jaw|الفك', 'neck':'neck|الرقبة', 'throat':'throat|الحلق',
    'chest':'chest|الصدر|بالصدر', 'upper_back':'upper back|أعلى الظهر|الظهر العلوي',
    'mid_back':'mid back|middle back|منتصف الظهر', 'lower_back':'lower back|أسفل الظهر|الظهر السفلي',
    'abdomen':'abdomen|البطن', 'upper_abdomen':'upper abdomen|أعلى البطن',
    'lower_abdomen':'lower abdomen|أسفل البطن', 'pelvis':'pelvis|الحوض',
}
SIDES = {
    'eye':'العين','ear':'الأذن','shoulder':'الكتف','upper_arm':'أعلى الذراع',
    'elbow':'المرفق','forearm':'الساعد','wrist':'المعصم','hand':'اليد','chest':'الصدر',
    'flank':'الخاصرة','hip':'الورك','thigh':'الفخذ','knee':'الركبة','calf':'ربلة الساق',
    'ankle':'الكاحل','foot':'القدم','heel':'الكعب',
}
REGIONS = {k:v.split('|') for k,v in CENTRAL.items()}
for part,ar in SIDES.items():
    for side,translations in [('left',('اليسرى','الأيسر','اليسار','الشمال')),('right',('اليمنى','الأيمن','اليمين'))]:
        if part not in ('eye','ear','hand','knee','foot','flank','thigh','calf'):
            translations=(translations[1],translations[0],*translations[2:])
        REGIONS[side+'_'+part]=[side+' '+part.replace('_',' '), *[ar+' '+t for t in translations]]
ALIASES={term:[key] for key,terms in REGIONS.items() for term in terms}
for part,plural,ar in [('foot','feet','القدمين'),('hand','hands','اليدين'),('ankle','ankles','الكاحلين'),
                       ('knee','knees','الركبتين'),('shoulder','shoulders','الكتفين')]:
    pair=['left_'+part,'right_'+part]
    for phrase in ('both '+plural,'bilateral '+plural,ar,'ب'+ar):
        ALIASES[phrase]=pair
ALIASES['باطن القدمين']=ALIASES['أسفل القدمين']=ALIASES['القدمين']
ALIASES['إيدي الشمال']=['left_hand']
ALIASES['بالكتف اليسار']=['left_shoulder']
PAINFUL=re.compile(r'(?:'+PAIN+r'|burning pain|chest pain|ألم الصدر|وجع الصدر|ألم حارق)',re.I)

def lookup(text):
    key=' '.join(text.casefold().split())
    key=re.sub(r'^(?:radiates?|spreads?|travels?)\s+(?:to|into|down)\s+|^(?:يمتد|ينتشر|امتد|انتشر)\s+(?:إلى|الى|نحو)\s+','',key)
    key=re.sub(r'^(?:the |my |في |soles? of (?:the )?)','',key)
    return ALIASES.get(key,[])

MAPPING = json.loads((Path(__file__).resolve().parents[2] / "docs/FINAL_AI_HANDOFF/BODY_MAP_MAPPING.json").read_text("utf8"))
if REGIONS.keys() != MAPPING["anchors"].keys() or len(REGIONS) != 48:
    raise RuntimeError("Invalid body-map regions")


def region_label(region, lang):
    words = MAPPING["regions"][region]
    if lang == "ar":
        return "الرأس" if region == "head" else words[1]
    return words[0].capitalize()


def pain_regions(symptom, role, text):
    if not PAINFUL.fullmatch(symptom):
        return []
    if role == "symptom_type":
        if symptom.casefold() in ("headache", "صداع"):
            return ["head"]
        if symptom.casefold() in ("chest pain", "ألم الصدر", "وجع الصدر"):
            return ["chest"]
        return []
    return lookup(text) if role in ("location", "spread") else []


def scene_pain(facts):
    """Only verified pain symptoms and their explicitly linked site facts."""
    verified = {f["fact_id"]:f for f in facts if f["state"]=="verified" and f["assertion"]=="documented"}
    regions = []
    for fact in verified.values():
        role = fact["label"]
        parent = fact if role=="symptom_type" else verified.get(fact.get("symptom_id"))
        if parent and parent["label"]=="symptom_type":
            regions.extend(pain_regions(parent["text"], role, fact["text"]))
    return list(dict.fromkeys(regions))


def locations(observations,source_id,candidates=None,source_reviewed=False):
    output=[]
    by_span={(f.source.page,f.source.start,f.source.end,f.label):f for f in candidates or []}
    for obs in observations:
        symptom=obs['symptom']
        if obs['assertion']!='documented' or obs['review_required'] or not PAINFUL.fullmatch(symptom['text']):
            continue
        page=obs['page']
        sites=[(role,obs[role]) for role in ('location','spread') if obs[role]]
        sites.extend(("location",site) for site in obs.get("additional_locations",[]))
        if symptom['text'].casefold() in ('chest pain','ألم الصدر','وجع الصدر','headache','صداع'):
            sites.append(('symptom_type',symptom))
        for role,site in sites:
            if site.get('assertion')!='documented':
                continue
            region_ids=pain_regions(symptom["text"],role,site["text"])
            parent=by_span.get((page,symptom['start'],symptom['end'],'symptom_type'))
            fact=by_span.get((page,site['start'],site['end'],role))
            if candidates is not None and (not parent or not fact or parent.state=='rejected' or fact.state=='rejected'):
                continue
            verified=bool(source_reviewed and parent and fact and parent.state=='verified' and fact.state=='verified' and
                          (role=='symptom_type' or fact.symptom_id==parent.fact_id))
            for region in region_ids:
                output.append(dict(region=region,review_status='verified' if verified else 'pending',
                    source_id=source_id,page=page if candidates is not None else None,
                    start=site['start'],end=site['end'],text=site['text'],symptom_start=symptom['start'],
                    symptom_end=symptom['end'],fact_id=fact.fact_id if fact else None,
                    symptom_id=parent.fact_id if parent else None,source=fact.source.model_dump() if fact else None))
    return dict(painLocations=list(dict.fromkeys(item['region'] for item in output)),evidence=output)

def from_review(review):
    observations=[o.model_dump() if hasattr(o,'model_dump') else o for p in review.report['pages'] for o in p['clinical_observations']]
    result=locations(observations,review.report['source_id'],review.candidates,review.source_reviewed)
    result.update(revision=review.revision,source_reviewed=review.source_reviewed,
                  verifiedPainLocations=list(dict.fromkeys(x['region'] for x in result['evidence'] if x['review_status']=='verified')))
    return result
