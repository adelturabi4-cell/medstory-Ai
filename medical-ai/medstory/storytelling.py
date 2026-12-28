"""Deterministic narration over a validated plan. Only the gateway supplies patient data."""
from datetime import date
from math import ceil
import re

from .laboratory import canonical
from .planning import (NAMES, PlanningError, PlanningRequest, Scene, VideoPlan, label, patient_context, plan,
                       terms, understand, validate)

UNITS = {
    "%": ("percent", "بالمئة"),
    "ملغ/دل": ("milligrams per deciliter", "مليغرام لكل ديسيلتر"),
    "مليمول/لتر": ("millimoles per liter", "مليمول لكل لتر"),
    "mg/dl": ("milligrams per deciliter", "مليغرام لكل ديسيلتر"),
    "mmol/l": ("millimoles per liter", "مليمول لكل لتر"),
    "ml/min/1.73m2": ("milliliters per minute per one point seven three square meters",
                        "مليلترًا في الدقيقة لكل 1.73 متر مربع"),
    "ng/l": ("nanograms per liter", "نانوغرام لكل لتر"),
    "ng/ml": ("nanograms per milliliter", "نانوغرام لكل مليلتر"),
    "µmol/l": ("micromoles per liter", "ميكرومول لكل لتر"),
    "meq/l": ("milliequivalents per liter", "ملي مكافئ لكل لتر"),
}
MONTHS = "يناير فبراير مارس أبريل مايو يونيو يوليو أغسطس سبتمبر أكتوبر نوفمبر ديسمبر".split()
INTRO = label("Let’s walk through what your report says.", "لنراجع معًا ما ورد في تقريرك.")


def joined(items, ar=False):
    if ar:
        return " و".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1] if len(items)>1 else items[0]


def symptom(row, facts):
    fields = {}
    for key in row.patient_fact_ids:
        fact = facts[key]
        pair = terms(fact.text, set())
        fields.setdefault(fact.label, []).append(pair)
    name = fields["symptom_type"][0]
    en, ar = name.en, name.ar
    if name.en.casefold() in ("fatigue","tingling","burning pain","weakness","pain"):
        en = name.en.lower()
    scores = []
    for severity in fields.get("pain_severity", []):
        score = re.fullmatch(r"(\d+)\s*/\s*(\d+)", severity.en)
        if score:
            scores.append((score[1],score[2]))
        elif severity.en.lower() in ("mild", "moderate", "severe"):
            en = severity.en.lower() + " " + en
            ar += " " + severity.ar
        else:
            en += ", described as " + severity.en
            ar += " بشدة " + severity.ar
    for field in ("location", "body_region", "spread", "duration"):
        for index,pair in enumerate(fields.get(field, [])):
            if field in ("location", "body_region"):
                site = {"القدمان":"القدمين", "الكاحلان":"الكاحلين"}.get(pair.ar, pair.ar)
                article = "the " if pair.en.startswith(("soles","left ","right ","chest","face","jaw","feet")) else ""
                en += (" and in " if index else " in ") + article + pair.en
                ar += (" وفي " if index else " في ") + site
            elif field == "duration":
                en += " " + ("" if pair.en.startswith(("for ", "since ")) else "lasting ") + pair.en
                ar += " " + ("" if pair.ar.startswith(("منذ ", "لمدة ")) else "لمدة ") + pair.ar
            else:
                en += " " + pair.en
                ar += " " + pair.ar
    for score, maximum in scores:
        en += f", rated {score} out of {maximum}"
        ar += f" بدرجة {score} من {maximum}"
    return label(en, ar)


def laboratory(row, lab, card):
    """Speech and display are built independently from the same verified strings."""
    unit = UNITS.get(canonical(lab.unit), (lab.unit, lab.unit))
    qualifier = lab.qualifier or ""
    relation = {"<":("less than","أقل من"), ">":("more than","أكثر من"),
                "<=":("at most","على الأكثر"), ">=":("at least","على الأقل"),
                "≤":("at most","على الأكثر"), "≥":("at least","على الأقل")}
    prefix = relation.get(qualifier, (qualifier, qualifier))
    value = [f"{prefix[i]} {lab.value} {unit[i]}".strip() for i in range(2)]
    display = f"{qualifier}{lab.value} {lab.unit}"
    name = row.title.en
    spoken = {"hba1c":"H B A one C", "egfr":"E G F R"}.get(name.lower(), name)
    en = f"Your {spoken if spoken!=name else name.lower()} was {value[0]}."
    ar = f"بلغت نتيجة فحص {row.title.ar} {value[1]}."
    if lab.reference_interval:
        lo, hi = lab.reference_interval
        display += f" · {lo}–{hi}" + (" "+lab.reference_unit if lab.reference_unit else "")
        if qualifier:
            en += f" The report lists {lo} to {hi}. No comparison was made."
            ar += f" يذكر التقرير مجالًا من {lo} إلى {hi} دون مقارنة."
        else:
            direction = {"above":("above","أعلى من"),"below":("below","أقل من"),
                         "within":("within","ضمن")}[row.comparison]
            en += f" That’s {direction[0]} the stated range of {lo} to {hi}."
            ar += f" وهي {direction[1]} المجال المرجعي من {lo} إلى {hi}."
    else:
        en += " The report gives no reference range."
        ar += " لم يذكر التقرير مجالًا مرجعيًا."
    if lab.flag:
        display += " · " + lab.flag
        flags = {"h":("high","مرتفعة"),"l":("low","منخفضة"),"↑":("high","مرتفعة"),
                 "↓":("low","منخفضة"),"high":("high","مرتفعة"),"low":("low","منخفضة"),
                 "مرتفع":("high","مرتفعة"),"منخفض":("low","منخفضة")}
        flag = flags.get(lab.flag.lower(), ("abnormal","غير طبيعية"))
        en += f" The report marks it as {flag[0]}."
        ar += f" وصف التقرير النتيجة بأنها {flag[1]}."
    if card:
        explanation = card.narration_en.replace("HbA1c", "H B A one C").replace("eGFR", "E G F R")
        if card.medical_evidence_ids==["lab.glucose"]:
            explanation = "This test measures blood sugar at the time of sampling."
        elif card.medical_evidence_ids==["lab.potassium"]:
            explanation = "This test measures potassium in your blood."
        elif card.medical_evidence_ids==["lab.creatinine"]:
            explanation = "Creatinine is waste from normal muscle activity. Measuring it helps check kidney function."
        en = explanation + " " + en
        ar = card.narration_ar.replace("HbA1c", "السكر التراكمي") + " " + ar
        if card.medical_evidence_ids==["lab.hba1c"]:
            ar = ar.replace("خلال الشهرين إلى الثلاثة أشهر الماضية تقريبًا","خلال الشهرين أو الأشهر الثلاثة الماضية تقريبًا")
    return label(en, ar), label(lab.name+" · "+display, row.title.ar+" · "+display)


def story(snapshot, request):
    base = plan(snapshot, PlanningRequest(revision=request.revision))
    validate(base, understand(snapshot))
    facts = {f.fact_id:f for f in snapshot.facts}
    sections = {}
    for row in base.scenes:
        sections.setdefault(row.scene_type, []).append(row)
    scenes = []

    def emit(rows, words, title=None, screen=None):
        first = rows[0]
        ids = [key for row in rows for key in row.patient_fact_ids]
        # The planner folds nested anatomy into a longer site. Keep both source anchors.
        ids.extend(f.fact_id for f in snapshot.facts if f.symptom_id in ids and f.fact_id not in ids)
        seconds = max(4, ceil(max(len(words.en.split()), len(words.ar.split())) / 2.45 + 0.4))
        if seconds > 90 and len(rows)>1:
            raise PlanningError("Story section exceeds scene duration")
        scenes.append(Scene(**{**first.model_dump(), "scene_id":f"scene-{len(scenes)+1:02}",
            "title":title or first.title, "on_screen_text":screen or title or first.on_screen_text,
            "narration_en":words.en, "narration_ar":words.ar, "duration_seconds":seconds,
            "patient_fact_ids":ids, "source_references":[facts[key].source for key in ids],
            "medical_evidence_ids":[key for row in rows for key in row.medical_evidence_ids]}))

    for row in sections.get("date", []):
        day = date.fromisoformat(row.narration_en)
        words = label(f"Let’s review your report from {day:%B} {day.day}, {day.year}.",
                      f"لنراجع معًا تقريرك بتاريخ {day.day} {MONTHS[day.month-1]} {day.year}.")
        emit([row], words, label("Your report","تقريرك"), row.on_screen_text)
    conditions = sections.get("documented_condition", [])
    if conditions:
        names = [facts[r.patient_fact_ids[0]] for r in conditions]
        pairs = [patient_context(f,set()) for f in names]
        en = joined([p.en.lower().replace("diabetes mellitus","diabetes") for p in pairs])
        ar = joined([p.ar for p in pairs], True)
        en_conditions, ar_conditions = en, ar
        emit(conditions, label(f"Your report lists {en}.", f"يذكر تقريرك {ar}."),
             label("Documented conditions","الحالات الموثقة"), label(en,ar))
    for row in sections.get("history", []):
        emit([row], label(row.narration_en,row.narration_ar))
    for kind, intro in (("organ_function",label("How do these organs work?","كيف تعمل هذه الأعضاء عادةً؟")),
                        ("disease_mechanism",label("What can change?","ما الذي قد يتغيّر؟"))):
        for i,row in enumerate(sections.get(kind, [])):
            lead = intro if not i else label("","")
            if kind=="organ_function" and len(conditions)==1:
                lead = label("How does this organ work?","كيف يعمل هذا العضو عادةً؟")
            if kind=="disease_mechanism" and not i:
                lead = label("What can change?","ما الذي قد يتغيّر بشكل عام؟")
            emit([row], label(f"{lead.en} {row.narration_en}".strip(),f"{lead.ar} {row.narration_ar}".strip()))
    symptoms = sections.get("symptom", [])
    for offset in range(0,len(symptoms),3):
        group = symptoms[offset:offset+3]
        parts = [symptom(row,facts) for row in group]
        en = "Your report notes " + joined([p.en for p in parts]) + "."
        if len(parts)>1:
            en = "Your report notes " + joined([p.en for p in parts[:-1]]) + ". It also notes " + parts[-1].en + "."
            ar = "ورد في التقرير " + joined([p.ar for p in parts[:-1]],True) + ". كما ورد " + parts[-1].ar + "."
        ar = "ورد في التقرير " + joined([p.ar for p in parts],True) + "."
        emit(group,label(en,ar))
    negatives = sections.get("negation", [])
    if negatives:
        pairs = [patient_context(facts[r.patient_fact_ids[0]],set()) for r in negatives]
        en = " or ".join(p.en.lower() for p in pairs)
        ar = " ولا ".join(p.ar for p in pairs)
        emit(negatives,label(f"The report records no {en}.",f"ويذكر التقرير عدم وجود {ar}."))
    education = {r.medical_evidence_ids[0]:r for r in sections.get("lab_education", [])}
    for i,row in enumerate(sections.get("laboratory", [])):
        lab = facts[row.patient_fact_ids[0]].measurement
        kind = next((key for key,rx in NAMES if rx.fullmatch(lab.name)),None)
        card = education.pop("lab."+str(kind),None)
        words,screen = laboratory(row,lab,card)
        if not i:
            words = label("Now, your lab results. "+words.en,"لننتقل إلى نتائج الفحوص. "+words.ar)
        emit([row,card] if card else [row],words,screen=screen)
        if card and card.anatomical_targets:
            scenes[-1].anatomical_targets = card.anatomical_targets
            scenes[-1].camera_instructions = card.camera_instructions
            scenes[-1].animation_instructions = card.animation_instructions
    for row in sections.get("follow_up", []):
        emit([row],label("Your report asks you to "+row.narration_en[0].lower()+row.narration_en[1:],
                         "وفي قسم المتابعة، وردت هذه التوصية. "+row.narration_ar))
    if not sections.get("date"):
        first = scenes[0]
        first.narration_en = INTRO.en+" "+first.narration_en
        first.narration_ar = INTRO.ar+" "+first.narration_ar
        first.duration_seconds += 4
    last = scenes[-1]
    if conditions and symptoms and sections.get("laboratory") and sections.get("follow_up"):
        last.narration_en = "To recap, your report lists " + en_conditions + ". " + last.narration_en.replace("Your report asks you to ", "For follow-up, it asks you to ")
        last.narration_ar = "باختصار، يذكر تقريرك " + ar_conditions + ". " + last.narration_ar
        for row in conditions:
            last.patient_fact_ids.extend(row.patient_fact_ids)
            last.source_references.extend(row.source_references)
        last.duration_seconds = ceil(max(len(last.narration_en.split()),len(last.narration_ar.split())) / 2.45 + 0.4)
        last.title = label("Follow-up and recap","المتابعة والخلاصة")
    else:
        last.narration_en += " That’s what your report records."
        last.narration_ar += " هذا ما ورد في تقريرك."
        last.duration_seconds += 3
    ids = [key for row in scenes for key in row.patient_fact_ids]
    evidence = [key for row in scenes for key in row.medical_evidence_ids]
    if set(ids)!=set(facts) or sorted(evidence)!=sorted(e.id for e in base.evidence):
        raise PlanningError("Incomplete story coverage")
    return VideoPlan.model_validate({**base.model_dump(),"scenes":[r.model_dump() for r in scenes]})
