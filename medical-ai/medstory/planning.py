"""Grounded bilingual summaries and scene plans from a single verified snapshot."""
from collections import defaultdict
from datetime import date
import re
from typing import Literal

from pydantic import Field

from .conditions import CATALOG, condition_id
from .body_map import ALIASES, REGIONS
from .followup import FOLLOW_UP, instruction
from .gateway import VerifiedFact, VerifiedFacts, SourceRef, validate_measurement
from .knowledge import Evidence, retrieve
from .laboratory import NAMES, decimal
from .schema import Strict

TARGETS = {
    "t2d": ["pancreas","bloodstream","cells"],
    "ckd": ["kidneys","nephrons"],
    "ischemic_stroke": ["brain","cerebral_arteries"],
    "myocardial_infarction": ["heart","coronary_arteries","myocardium"],
    "coronary_artery_disease": ["heart","coronary_arteries","bloodstream"],
}
SYMBOLS = {
    "lab.hba1c":["bloodstream"],"lab.glucose":["bloodstream"],"lab.creatinine":["kidneys"],
    "lab.egfr":["kidneys"],"lab.urine_creatinine":["kidneys"],"lab.potassium":["bloodstream"],
    "lab.troponin":["myocardium"],"lab.sodium":["bloodstream"],"lab.hemoglobin":["red_blood_cells"],
}
TERMS = {
    "fatigue":"تعب","tingling":"تنميل","burning pain":"ألم حارق","chest pain":"ألم الصدر",
    "shortness of breath":"ضيق التنفس","weakness":"ضعف","numbness":"خدر","dizziness":"دوخة",
    "swelling":"تورم","thirst":"عطش","frequent urination":"كثرة التبول","pain":"ألم",
    "nausea":"غثيان","slurred speech":"ثقل الكلام","blurred vision":"تشوش الرؤية",
    "both feet":"القدمان","soles of both feet":"باطن القدمين","feet":"القدمين",
    "left arm":"الذراع الأيسر","right arm":"الذراع الأيمن","chest":"الصدر","face":"الوجه",
    "left leg":"الساق اليسرى","both ankles":"الكاحلان","right foot":"القدم اليمنى",
    "mild":"خفيف","moderate":"متوسط","severe":"شديد",
    "for three weeks":"لمدة ثلاثة أسابيع","for ten days":"لمدة عشرة أيام",
    "for five days":"لمدة خمسة أيام","for two days":"لمدة يومين","for six weeks":"لمدة ستة أسابيع",
    "for five weeks":"لمدة خمسة أسابيع","for 30 minutes":"لمدة 30 دقيقة",
    "radiating to the left arm":"يمتد إلى الذراع الأيسر","since yesterday":"منذ أمس",
    "for two weeks":"منذ أسبوعين","for a month":"منذ شهر","for a week":"منذ أسبوع",
    "for two hours":"منذ ساعتين","for three hours":"منذ ثلاث ساعات",
    "right hand":"اليد اليمنى","left shoulder":"الكتف الأيسر","left hand":"اليد اليسرى",
    "both legs":"الساقين",
    "right shoulder":"الكتف الأيمن","left foot":"القدم اليسرى","left knee":"الركبة اليسرى",
    "dysarthria":"عسر التلفظ","vomiting":"قيء","headache":"صداع","jaw":"الفك",
    "for a day":"منذ يوم",
}
LAB_NAMES = {
    "hba1c":("HbA1c","السكر التراكمي"),"egfr":("eGFR","معدل الترشيح الكبيبي المقدر"),
    "glucose":("Blood glucose","سكر الدم"),"creatinine":("Creatinine","الكرياتينين"),
    "potassium":("Potassium","البوتاسيوم"),"troponin":("Troponin","التروبونين"),
    "urine_creatinine":("Urine creatinine","كرياتينين البول"),"sodium":("Sodium","الصوديوم"),
    "hemoglobin":("Hemoglobin","الهيموغلوبين"),
}
SceneType = Literal["documented_condition","organ_function","disease_mechanism","symptom",
                    "laboratory","lab_education","history","negation","date","follow_up"]


class PlanningRequest(Strict):
    revision: int = Field(ge=0)
    strategy: Literal["template","local"] = "template"


class Bilingual(Strict):
    en: str
    ar: str


class Statement(Strict):
    scene_type: SceneType
    title: Bilingual
    narration_en: str
    narration_ar: str
    patient_fact_ids: list[str]
    medical_evidence_ids: list[str]
    source_references: list[SourceRef]
    anatomical_targets: list[str]
    comparison: Literal["below","above","within","unavailable"] | None = None


class Understanding(Strict):
    schema_version: Literal["1.0"] = "1.0"
    revision: int
    summary: Bilingual
    statements: list[Statement]
    evidence: list[Evidence]
    limitations: list[str]
    review_status: Literal["requires_review"] = "requires_review"


class Scene(Statement):
    scene_id: str
    duration_seconds: int = Field(ge=4,le=90)
    camera_instructions: Literal["static_card","focus_semantic_targets"]
    animation_instructions: Literal["show_text","highlight_targets","illustrate_normal_function","illustrate_general_mechanism"]
    on_screen_text: Bilingual
    review_status: Literal["requires_review"] = "requires_review"


class VideoPlan(Strict):
    schema_version: Literal["1.0"] = "1.0"
    revision: int
    strategy: Literal["template","local","template_fallback"]
    fallback_reason: str | None
    scenes: list[Scene]
    evidence: list[Evidence]
    review_status: Literal["requires_review"] = "requires_review"


class PlanningError(ValueError):
    pass


def label(en,ar):
    return Bilingual(en=en,ar=ar)


def terms(phrase,limitations):
    arabic_aliases = {"منذ يومين":"for two days","القدمين":"both feet","منذ خمسة أيام":"for five days"}
    if phrase in arabic_aliases:
        return label(arabic_aliases[phrase],phrase)
    if phrase.casefold() in TERMS:
        return label(phrase,TERMS[phrase.casefold()])
    for en,ar in TERMS.items():
        if phrase==ar:
            return label(en,phrase)
    # Translate exact site names only, preserving the wording of the source language.
    regions=ALIASES.get(phrase.casefold(),[])
    if len(regions)==1:
        words=REGIONS[regions[0]]
        if phrase.isascii():
            return label(phrase,next(word for word in words if not word.isascii()))
        return label(words[0],phrase)
    if not re.fullmatch(r"\d+(?:\s*/\s*\d+)?",phrase):
        limitations.add("untranslated_source_phrase")
    return label(phrase,phrase)


def lab_title(name,kind):
    if kind=="glucose" and name.casefold()=="fasting glucose":
        return label(name,"سكر الدم الصائم")
    if kind=="creatinine" and name.casefold()=="serum creatinine":
        return label(name,"كرياتينين المصل")
    if kind=="troponin" and name.endswith((" I"," T")):
        return label(name,"التروبونين "+name[-1])
    if kind in LAB_NAMES:
        en,ar = LAB_NAMES[kind]
        return label(name if name.isascii() else en,ar if name.isascii() else name)
    return label(name,name)


def lab_summary(lab):
    validate_measurement(lab)
    value = (lab.qualifier or "")+lab.value+" "+lab.unit
    if lab.reference_interval is None:
        return "unavailable",label(value+". No reference interval was provided.",
                                   value+". لم يُذكر مجال مرجعي.")
    low,high = lab.reference_interval
    interval = low+"–"+high
    if lab.reference_unit:
        interval += " "+lab.reference_unit
    if lab.qualifier:
        return "unavailable",label(value+". Printed interval "+interval+". No comparison for a qualified value.",
                                  value+". المجال المذكور "+interval+". لا تُجرى مقارنة لقيمة مقيّدة.")
    n = decimal(lab.value)
    comparison = "below" if n<decimal(low) else "above" if n>decimal(high) else "within"
    en,ar = {"below":("below","أقل من"),"above":("above","أعلى من"),"within":("within","ضمن")}[comparison]
    return comparison,label(f"{value}. This is {en} the stated reference interval of {interval}.",
                            f"{value}. هذه القيمة {ar} المجال المرجعي المذكور {interval}.")


def statement(kind,title,content,facts=(),evidence=None,targets=(),comparison=None):
    return Statement(scene_type=kind,title=title,narration_en=content.en,narration_ar=content.ar,
                     patient_fact_ids=[f.fact_id for f in facts],source_references=[f.source for f in facts],
                     medical_evidence_ids=[evidence.id] if evidence else [],
                     anatomical_targets=list(targets),comparison=comparison)


def educational(kind,title,key,targets):
    card = retrieve(key)
    if not card:
        raise PlanningError("Missing general evidence")
    return statement(kind,title,label(card.en,card.ar),evidence=card,targets=targets)


def patient_context(f,limitations):
    if f.label=="condition":
        names = CATALOG[f.condition_id]["name"]
        return label(names["en"],names["ar"])
    return terms(f.text,limitations)


def validate_snapshot(snapshot):
    if not snapshot.facts:
        raise PlanningError("Accept individual facts before planning")
    ids = {}
    docs = set()
    for f in snapshot.facts:
        if f.fact_id in ids or f.source.start<0 or f.source.end<=f.source.start or f.source.page<1:
            raise PlanningError("Invalid fact or source anchor")
        docs.add((f.source.source_id,f.source.document_sha256))
        ids[f.fact_id] = f
        if f.label=="condition" and (not f.text or not f.condition_id or condition_id(f.text)!=f.condition_id):
            raise PlanningError("Unsupported condition")
        if f.label=="laboratory":
            if not f.measurement or f.text or f.assertion is not None:
                raise PlanningError("Invalid laboratory fact")
            validate_measurement(f.measurement)
        elif f.measurement or not f.text:
            raise PlanningError("Invalid textual fact")
        if f.label in ("follow_up","event_date"):
            if f.assertion is not None or (f.label=="follow_up" and not instruction(f.text)):
                raise PlanningError("Unsupported follow-up or date")
            if f.label=="event_date":
                try:
                    date.fromisoformat(f.text)
                except ValueError as exc:
                    raise PlanningError("Invalid source date") from exc
        elif f.label!="laboratory" and f.assertion not in ("documented","historical","negated"):
            raise PlanningError("Unresolved assertion")
        if f.label not in ("condition","symptom_type","laboratory","event_date","follow_up") and not f.symptom_id:
            raise PlanningError("Unlinked attribute")
    if len(docs)!=1:
        raise PlanningError("Mixed sources")
    for f in snapshot.facts:
        if f.symptom_id:
            parent = ids.get(f.symptom_id)
            if (not parent or parent.label!="symptom_type" or parent.source.page!=f.source.page or
                    f.assertion!="documented" or parent.assertion!="documented" or f.label in
                    ("condition","symptom_type","laboratory","event_date","follow_up")):
                raise PlanningError("Unsupported symptom association")


def understand(snapshot: VerifiedFacts):
    validate_snapshot(snapshot)
    facts = snapshot.facts
    statements = []
    limitations = set()
    children = defaultdict(list)
    for f in facts:
        if f.symptom_id:
            children[f.symptom_id].append(f)
    def selected(kind):
        return [f for f in facts if f.label==kind and not f.symptom_id]
    for f in selected("event_date"):
        statements.append(statement("date",label("Recorded date","التاريخ المذكور"),
                                    label(f.text,f.text),[f]))
    taught = set()
    for f in selected("condition"):
        if f.assertion!="documented":
            continue
        name = patient_context(f,limitations)
        statements.append(statement("documented_condition",label("Documented condition","حالة موثقة"),
            label("Your report documents "+name.en+".","يوثّق تقريرك "+name.ar+"."),[f]))
        cid = f.condition_id
        if cid not in taught:
            taught.add(cid)
            for kind,suffix,title in (
                ("organ_function","function",label("How it normally works","كيف يعمل العضو عادةً")),
                ("disease_mechanism","mechanism",label("What can change","ما الذي قد يتغيّر"))):
                card = retrieve(cid+"."+suffix)
                definition = retrieve(cid+".definition")
                if not card or not definition:
                    raise PlanningError("Incomplete condition evidence")
                text = label(card.en,card.ar)
                ids = [card.id]
                if kind=="disease_mechanism":
                    text = label(definition.en+" "+card.en,definition.ar+" "+card.ar)
                    ids.insert(0,definition.id)
                row = statement(kind,title,text,evidence=card,targets=TARGETS[cid])
                row.medical_evidence_ids = ids
                statements.append(row)
    for f in selected("symptom_type"):
        if f.assertion!="documented":
            continue
        parts = [f,*children[f.fact_id]]
        # A nested body label adds no new wording when a reviewed site already contains it.
        sites = [x for x in parts if x.label=="location"]
        parts = [x for x in parts if x.label!="body_region" or not any(
            site.source.start<=x.source.start and x.source.end<=site.source.end for site in sites)]
        names = [terms(x.text,limitations) for x in parts]
        # Preserve exact numeric source tokens; a translated phrase may not change digits.
        for item,pair in zip(parts,names,strict=True):
            if re.findall(r"\d+",item.text)!=re.findall(r"\d+",pair.en) or re.findall(r"\d+",item.text)!=re.findall(r"\d+",pair.ar):
                raise PlanningError("Numerical translation mismatch")
        labels = {"location":("Location","الموقع"),"body_region":("Area","المنطقة"),
                  "duration":("Duration","المدة"),"pain_severity":("Severity","الشدة"),
                  "spread":("Spread","الامتداد")}
        en = ["Your report notes "+names[0].en+"."]
        ar = ["ورد في تقريرك "+names[0].ar+"."]
        for item,pair in zip(parts[1:],names[1:],strict=True):
            title = labels[item.label]
            if item.label=="pain_severity" and re.search(r"\d",item.text):
                title = ("Pain score","درجة الألم")
            en.append(title[0]+" — "+pair.en+".")
            ar.append(title[1]+" — "+pair.ar+".")
        content = label(" ".join(en)," ".join(ar))
        statements.append(statement("symptom",label("Reported symptoms","الأعراض المذكورة"),content,parts))
    for f in facts:
        if f.assertion not in ("historical","negated"):
            continue
        name = patient_context(f,limitations)
        if f.assertion=="historical":
            title = label("Past history","التاريخ المرضي السابق")
            text = label("The report lists "+name.en+" in the past history.","يتضمن التاريخ المرضي السابق "+name.ar+".")
            kind = "history"
        else:
            title = label("Reported as absent","ما ورد نفيه")
            text = label("The report explicitly denies "+name.en+".","ينفي التقرير وجود "+name.ar+".")
            kind = "negation"
        statements.append(statement(kind,title,text,[f]))
    for f in selected("laboratory"):
        lab = f.measurement
        kind = next((key for key,rx in NAMES if rx.fullmatch(lab.name)),None)
        title = lab_title(lab.name,kind)
        comparison,content = lab_summary(lab)
        content = label(title.en+" — "+content.en,title.ar+" — "+content.ar)
        statements.append(statement("laboratory",title,content,[f],comparison=comparison))
        key = "lab."+str(kind)
        if retrieve(key):
            if key not in taught:
                statements.append(educational("lab_education",label("What this test measures","ماذا يقيس هذا الفحص"),
                                              key,SYMBOLS.get(key,[])))
                taught.add(key)
        else:
            limitations.add("no_educational_card_for_test")
    for f in selected("follow_up"):
        en,ar,_ = FOLLOW_UP[instruction(f.text)]
        statements.append(statement("follow_up",label("Recorded follow-up","المتابعة المذكورة"),
                                    label(en,ar),[f]))
    evidence = list(dict.fromkeys(e for row in statements for e in row.medical_evidence_ids))
    patient = [r for r in statements if r.patient_fact_ids]
    summary = label("\n".join(r.narration_en if r.scene_type=="laboratory" else
                              f"{r.title.en} — {r.narration_en}" for r in patient),
                    "\n".join(r.narration_ar if r.scene_type=="laboratory" else
                              f"{r.title.ar} — {r.narration_ar}" for r in patient))
    return Understanding(revision=snapshot.revision,summary=summary,statements=statements,
                         evidence=[retrieve(e) for e in evidence],limitations=sorted(limitations))


def scene(row,number):
    animation = {"organ_function":"illustrate_normal_function",
                 "disease_mechanism":"illustrate_general_mechanism",
                 "lab_education":"highlight_targets"}.get(row.scene_type,"show_text")
    duration = max(5,round(max(len(row.narration_en.split()),len(row.narration_ar.split()))/2.1)+2)
    if duration>90:
        raise PlanningError("Scene too long for the template")
    on_screen = row.title if row.scene_type not in ("laboratory","date") else label(
        row.narration_en.split(". ")[0],row.narration_ar.split(". ")[0])
    return Scene(**row.model_dump(),scene_id=f"scene-{number:02}",duration_seconds=duration,
                 camera_instructions="focus_semantic_targets" if row.anatomical_targets else "static_card",
                 animation_instructions=animation,on_screen_text=on_screen)


def plan(snapshot,request,selector=None):
    if request.revision!=snapshot.revision:
        raise PlanningError("Stale review")
    info = understand(snapshot)
    rows = info.statements
    strategy,reason = "template",None
    if request.strategy=="local":
        try:
            if selector is None:
                from .local_model import select_order
                selector = select_order
            order = selector([x.scene_type for x in rows])
            if not isinstance(order,list) or any(type(x) is not int for x in order) or sorted(order)!=list(range(len(rows))):
                raise ValueError("Invalid ordering")
            # Only reorder complete, independent scenes within the same contiguous category.
            if any(i!=n and (rows[i].scene_type!="symptom" or
                    any(r.scene_type!="symptom" for r in rows[min(i,n):max(i,n)+1]))
                   for i,n in enumerate(order)):
                raise ValueError("Invalid story sequence")
            rows = [rows[i] for i in order]
            strategy = "local"
        except (ValueError,TypeError,RuntimeError,OSError,TimeoutError):
            strategy,reason = "template_fallback","local_selection_unavailable_or_invalid"
    output = VideoPlan(revision=info.revision,strategy=strategy,fallback_reason=reason,
                       scenes=[scene(row,i) for i,row in enumerate(rows,1)],evidence=info.evidence)
    validate(output,info)
    return output


def anchored_plan(snapshot,request):
    """Retain nested anchors even when a longer location already expresses the site."""
    result=plan(snapshot,request)
    for row in result.scenes:
        for fact in snapshot.facts:
            if fact.symptom_id in row.patient_fact_ids and fact.fact_id not in row.patient_fact_ids:
                row.patient_fact_ids.append(fact.fact_id)
                row.source_references.append(fact.source)
    if {k for row in result.scenes for k in row.patient_fact_ids}!={f.fact_id for f in snapshot.facts}:
        raise PlanningError("Incomplete accepted fact coverage")
    return result


def validate(output,info):
    """Exact replay of trusted templates rejects even schema-valid invented text."""
    if output.revision!=info.revision or output.evidence!=info.evidence or len(output.scenes)!=len(info.statements):
        raise PlanningError("Unexpected plan revision, evidence or scene count")
    remaining = list(info.statements)
    for i,item in enumerate(output.scenes,1):
        if not remaining or item.scene_type!=info.statements[i-1].scene_type:
            raise PlanningError("Invalid scene order")
        match = next((row for row in remaining if scene(row,i)==item),None)
        if match is None:
            raise PlanningError("Unsupported scene content")
        remaining.remove(match)
