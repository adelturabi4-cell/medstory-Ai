"""Conservative English mention proposals. Offsets always refer to the original summary."""
import re
from medstory.conditions import find_conditions
from medstory.evidence import BODY, DURATION, GRADE, PAIN, RADIATION, SYMPTOM, pattern
from medstory.data import preprocess

SYM = pattern(SYMPTOM + r"|dyspn(?:oe|e)a|breathlessness|aphasia|dysarthria|hemiparesis|"
              r"hemiplegia|facial droop|dysphagia|paresthesias?|paraesthesias?|nausea|vomiting|"
              r"diaphoresis|syncope|palpitations|chest discomfort|edema|oedema|polyuria|"
              r"polydipsia|diplopia|vertigo|confusion|seizures?|loss of consciousness|"
              r"visual loss|vision loss|abdominal distension|shortness of breath|melena|"
              r"weight loss|anorexia|malaise|orthopn(?:oe|e)a|oliguria|pruritus|dysuria")
REGION = BODY + r"|forearm|elbow|calf|thigh|groin|flank|epigastrium|tongue|eye|eyes|limbs?|extremit(?:y|ies)|fingers?|toes?|buttocks?|pelvis|scalp|breast|throat"
SITE_RX = pattern(rf"(?:(?:left|right|bilateral|both|upper|lower|anterior|posterior|"
                  rf"lateral|central|mid|medial|distal|proximal)\s+){{0,3}}(?:{REGION})")
BODY_RX = pattern(REGION)
TIME = pattern(DURATION + r"|(?:for|over|lasting|within the last)\s+(?:the\s+)?(?:past\s+|last\s+)?"
               r"(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|several|few|a few)\s+"
               r"(?:minutes?|hours?|days?|weeks?|months?|years?)|since (?:last night|this morning)")
SPREAD = pattern(rf"{RADIATION}\s+(?:(?:the|his|her|their)\s+)?(?:(?:left|right|both|upper|lower)\s+){{0,2}}(?:{REGION})")
GRADE_RX = pattern(GRADE)
PAIN_RX = pattern(PAIN)
CUE = re.compile(r"\b(?:history|family|mother|father|risk|screening|suspected|possible|"
                 r"rule out|ruled out|differential|denied|denies|no|without|negative|"
                 r"uncertain|may|might|could|cannot exclude|unlikely|probable|presumed)\b", re.I)


def explicit_conditions(text):
    for start, end, cid in find_conditions(text):
        # Bare MI is ambiguous in general case reports.
        if text[start:end] != "MI":
            yield start, end, cid


def annotate(text, offsets):
    starts, ends = {a for a,b in offsets}, {b for a,b in offsets}
    source = preprocess(text)
    proposals = []
    missed = []
    def emit(label, start, end, cid=None):
        if start not in starts or end not in ends:
            missed.append(dict(label=label, start=start, end=end, reason="token_boundary"))
            return
        span = dict(label=label, start=start, end=end, text=text[start:end])
        if cid:
            span["condition_id"] = cid
        proposals.append(span)

    for a,b,cid in explicit_conditions(text):
        emit("condition", a,b,cid)
    for m in SYM.finditer(source):
        emit("symptom_type", *m.span())
    # Restrict modifiers to a short clause containing an explicit symptom.
    for clause in re.finditer(r"[^;\n!?]+?(?:\.(?!\d)|(?=[;\n!?])|$)", source):
        part = clause.group()
        base = clause.start()
        symptoms = list(SYM.finditer(part))
        if not symptoms:
            continue
        def nearby(m):
            return any(max(0, s.start()-m.end(), m.start()-s.end()) <= 55 for s in symptoms)
        for label, pattern_rx in (("location", SITE_RX), ("body_region", BODY_RX),
                                  ("duration", TIME), ("spread", SPREAD)):
            for m in pattern_rx.finditer(part):
                if nearby(m):
                    emit(label, base+m.start(), base+m.end())
        for m in GRADE_RX.finditer(part):
            if not nearby(m):
                continue
            window = part[max(0,m.start()-36):m.end()+36]
            if PAIN_RX.search(window) and not re.search(r"\d[/-]$|[/-]\d", part[max(0,m.start()-2):m.start()] + part[m.end():m.end()+2]):
                competing = [s for s in symptoms if not PAIN_RX.fullmatch(s.group())
                             and max(0,s.start()-m.end(),m.start()-s.end()) < 14]
                if not competing:
                    emit("pain_severity", base+m.start(), base+m.end())
    return sorted(proposals, key=lambda s:(s["start"],s["label"])), missed


def review_span(text, span):
    a,b = span["start"], span["end"]
    context = text[max(0,a-100):min(len(text),b+100)]
    cues = sorted({m.group().lower() for m in CUE.finditer(context)})
    return dict(**span, context_cues=cues, review_required=True,
                status="unverified_mention", origin="automatic_rules")
