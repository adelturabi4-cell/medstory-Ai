"""Evidence-level assertions and symptom relations. All offsets are page-relative."""
import re
from .evidence import (BODY, SITE, SYMPTOM, GRADE, DURATION, RULES, pattern, mention,
                       condition_mentions, NEG, UNCERTAIN, PAIN, negation_only)
from .laboratory import laboratory
from .conditions import observations
from .body_map import ALIASES, lookup, PAINFUL

ASSERTIONS = ("documented","negated","uncertain","historical","family_history","unknown")
HEADINGS = {
    "history":r"clinical history|history|clinical notes|symptoms?|complaints?|التاريخ المرضي|الأعراض",
    "laboratory":r"lab(?:oratory)? results?(?:\s*[-:–].*)?|تحاليل مخبرية|نتائج المختبر",
    "follow_up":r"recorded follow-up|follow-up|plan|خطة المتابعة",
    "footer":r"testing purpose|disclaimer|للاختبار فقط",
}
HEADER = re.compile(r"^(?:medstory ai\b|fictional (?:data|report)\b|sample id\b|clinical follow-up report$|"
                    r"page \d+|\d+\s*/\s*\d+$|تقرير خيالي|test fixture|synthetic report)",re.I)
BREAKS = re.compile(r"[;\n؛!?؟]|(?<!\d)\.(?!\d)|\.(?=\s|$)|\b(?:but|however|whereas)\b|لكن|بينما|،\s*بس\s+",re.I)
FAMILY = pattern(r"family history|mother|father|sister|brother|تاريخ عائلي|الأم|الأب|والدي|والدتي")
HISTORY = pattern(r"history of|prior|previous|past history|previously|سابق[ة]?|تاريخ مرضي")
DOUBT = pattern(UNCERTAIN+r"|no confirmed|not confirmed|unconfirmed|not established|cannot rule out|"
                r"not ruled out|no diagnosis of|غير مؤكد[ة]?|لم يتأكد|لا يوجد تشخيص|يمكن")
DENIAL = pattern(NEG+r"|denies any|absent|لا توجد|لا يوجد|ما في|ما عندي|بدون")
PRESENT = pattern(r"documented|confirmed|diagnosed|diagnosis|reports?|has|known|present|established|التشخيص|"
                  r"موثق[ة]?|توثيق|تشخيص|يعاني|يشكو|عندي|لديه|مؤكد[ة]?|ذكر")
SYM = pattern(r"burning pain|chest pain|chest discomfort|trouble speaking|facial weakness|"
              r"vision changes|nausea|vomiting|dyspnea|aphasia|dysarthria|palpitations|"
              r"ألم حارق|ألم الصدر|وجع الصدر|عرق|غثيان|عدم توازن|رشح|كحة|"
              +SYMPTOM)
# Prefer the longest explicit platform phrase over a shorter anatomical substring.
PLATFORM_SITES = "|".join(re.escape(s) for s in sorted(ALIASES,key=len,reverse=True))
LOCATION = pattern(PLATFORM_SITES+"|"+r"(?:soles? of (?:the )?(?:both |left |right )?feet|"
                   r"(?:both|bilateral)\s+(?:feet|arms|legs|hands|ankles)|"
                   r"باطن القدمين|أسفل القدمين|(?:ب|في )?الذراع (?:اليمين|الشمال)|"
                   r"إيدي الشمال|بالقدمين|بالصدر|بالركبة|بالوجه|بالكتف(?: اليسار)?|"+SITE+r")")
REGION = pattern(BODY+r"|(?:ب(?:ال)?(?:قدمين|صدر|ركبة|وجه|كتف))|إيدي")
TIME = pattern(r"(?:for|over|lasting)\s+(?:the\s+)?(?:past\s+)?(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|"
               r"eleven|twelve|a|an|several)\s+(?:minutes?|hours?|days?|weeks?|months?|years?)|"
               r"(?:من|منذ|لمدة)\s+(?:مبارح|الصبح|أسبوعين|أسبوع|يومين|ساعتين|شهر|"
               r"(?:\d+|ثلاث|أربع|خمسة|ستة|عشرة)\s+(?:أيام|ساعات|أسابيع|أشهر))|"+DURATION)
RATING = pattern(GRADE)
SPREAD = pattern(RULES["spread"]+r"|و?بمتد لل(?:فك|كتف|ذراع)")
SCOPED = re.compile(r"\b(?:and|or)\s+(?=(?:reports?|denies|has|no|possible|suspected|"
                    r"documented|confirmed|prior|history)\b)|[,،]\s*(?=(?:no|denies|possible|"
                    r"reports?|لا|ينفي|اشتباه)\b)",re.I)


def sections(text):
    result = []
    kind = "clinical"
    for line in re.finditer(r"[^\r\n]+",text):
        phrase = line.group().strip()
        if not phrase:
            continue
        section = kind
        if HEADER.search(phrase):
            section = "header"
        else:
            for key,expr in HEADINGS.items():
                if re.fullmatch(expr,phrase,re.I):
                    kind = key
                    section = "heading"
                    break
        result.append(dict(start=line.start(),end=line.end(),kind=section))
    return result


def assertion(text,start,end,label):
    left = max((m.end() for m in BREAKS.finditer(text,0,start)),default=0)
    right = next((m.start() for m in BREAKS.finditer(text,end)),len(text))
    clause = text[left:right]
    pos = start-left
    shift = max((m.end() for m in SCOPED.finditer(clause) if m.end()<=pos),default=0)
    left += shift
    pos -= shift
    clause = text[left:right]
    before = clause[:pos]
    after = clause[end-left:]
    if label!="condition":
        earlier = condition_mentions(before)
        if earlier:
            before = before[earlier[-1]["end"]:]
    if FAMILY.search(before) or re.match(r"\s*(?:in (?:his|her|the) family|لدى والد)",after,re.I):
        return "family_history"
    if DOUBT.search(before) or re.search(r"اشتباه\s+ب?$",before) or re.match(r"\s*(?:is |was )?(?:not confirmed|unconfirmed|possible|suspected|غير مؤكد)",after,re.I) or "?" in clause or "؟" in clause:
        return "uncertain"
    if DENIAL.search(before) or re.match(r"\s*(?:is |was )?(?:absent|ruled out|denied|negative|منفي)",after,re.I):
        return "negated"
    if HISTORY.search(before):
        return "historical"
    if label=="condition":
        # A postnominal Arabic qualifier belongs to this mention only.
        if re.match(r"\s+(?:سابق(?:ة|ً?ا[ً]?)?|قديمة?|في السابق|من قبل)(?!\w)",after):
            return "historical"
        if not before.strip() and re.search(r"(?:^|\n)\s*تاريخ مرضي سابق\s*[:：]?\s*\n\s*$",text[:left]):
            return "historical"
    if label=="condition" and not PRESENT.search(before+after):
        # A problem-list heading applies only to the immediately following line.
        if not re.search(r"(?:^|\n)\s*active problems\s*[:：]?\s*\n[ \t]*$",text[:left],re.I):
            return "unknown"
    return "documented"


def structured(text, neural=None, page=1, method="pdf_text", layout=None):
    """Merge deterministic evidence and neural proposals. Never use condition names as symptoms."""
    ranges = sections(text)
    labs = laboratory(text,page,method,layout)
    blocked = [(s["start"],s["end"]) for s in ranges if s["kind"] in ("header","heading","footer","laboratory")]
    blocked.extend((r["start"],r["end"]) for r in labs)
    def overlaps(a,b,intervals):
        return any(a<y and b>x for x,y in intervals)
    conditions = [s for s in condition_mentions(text) if not overlaps(s["start"],s["end"],blocked)]
    forbidden = blocked + [(s["start"],s["end"]) for s in conditions]
    imaging = [(x["start"],x["end"]) for x in observations(text) if x["kind"]=="brain_imaging"]
    forbidden.extend(imaging)
    candidates = list(conditions)
    for label,regex in (("symptom_type",SYM),("location",LOCATION),("body_region",REGION),
                        ("duration",TIME),("pain_severity",RATING),("spread",SPREAD)):
        for m in regex.finditer(text):
            a,b = m.span()
            if overlaps(a,b,forbidden):
                continue
            item = mention(text,label,a,b)
            if not item:
                continue
            # Sites in a test name are not independent anatomical observations.
            if label in ("body_region","location") and re.match(r"\s+(?:MRI|CT|scan)\b",text[b:],re.I):
                continue
            candidates.append(item)
    # Explicit compound symptoms carry their anatomical component as separate evidence.
    symptoms = [(s["start"],s["end"]) for s in candidates if s["label"]=="symptom_type"]
    for item in neural or []:
        a,b,label = item["start"],item["end"],item["label"]
        if label=="condition" or overlaps(a,b,forbidden):
            continue
        if label=="symptom_type" and negation_only(item["text"]):
            continue
        if (a and text[a-1].isalnum() and text[a].isalnum()) or (b<len(text) and text[b-1].isalnum() and text[b].isalnum()):
            continue
        if label in ("body_region","location") and (overlaps(a,b,symptoms) or
                item["text"].casefold() in ("burning","mild","severe","moderate")):
            continue
        if any(x["label"]==label and x["start"]<b and x["end"]>a for x in candidates):
            continue
        if label=="symptom_type" and any(x["label"] in ("body_region","location","pain_severity","duration")
                                       and x["start"]<=a and x["end"]>=b for x in candidates):
            continue
        candidates.append(item)
    for item in candidates:
        item["assertion"] = assertion(text,item["start"],item["end"],item["label"])
        if item["label"]=="condition" and item["text"]=="MI":
            item["assertion"] = "unknown"
        item["flags"] = list(dict.fromkeys(item["flags"]+["review_required"]))
    candidates.sort(key=lambda x:(x["start"],x["label"]))
    return dict(mentions=candidates,condition_mentions=conditions,sections=ranges,laboratory=labs,
                clinical_observations=relations(text,candidates,page))


def relations(text,items,page):
    result = []
    for clause in re.finditer(r"[^;\n؛!?؟]+",text):
        for segment in re.finditer(r"(?:[^.]|(?<=\d)\.(?=\d))+",clause.group()):
            start = clause.start()+segment.start()
            end = start+len(segment.group())
            entities = [s for s in items if start<=s["start"]<end]
            symptoms = [s for s in entities if s["label"]=="symptom_type"]
            for i,s in enumerate(symptoms):
                left = start if i==0 else symptoms[i-1]["end"]
                right = end
                if i+1<len(symptoms):
                    next_start = symptoms[i+1]["start"]
                    gap = text[s["end"]:next_start]
                    join = list(re.finditer(r"\b(?:and|or|with)\b|[,،]|\sو",gap,re.I))
                    right = s["end"]+join[-1].start() if join else next_start
                if i:
                    gap = text[left:s["start"]]
                    joins = list(re.finditer(r"\b(?:and|or|with)\b|[,،]|\sو",gap,re.I))
                    left += joins[-1].end() if joins else len(gap)
                parts = [m for m in entities if left<=m["start"]<right and m["label"]!="symptom_type"]
                def get(label,numeric=None):
                    found = [m for m in parts if m["label"]==label and
                             (numeric is None or bool(re.search(r"\d",m["text"]))==numeric)]
                    return found[0] if len(found)==1 else None
                spread = get("spread")
                if spread:
                    parts = [m for m in parts if m["label"]!="location" or not
                             (spread["start"]<=m["start"] and m["end"]<=spread["end"])]
                sites = [m for m in parts if m["label"]=="location"]
                multiple = len(sites)>1 and PAINFUL.fullmatch(s["text"]) and all(
                    m["start"]>=s["end"] and m["assertion"]=="documented" and lookup(m["text"])
                    for m in sites) and all(
                    re.fullmatch(r"\s*(?:,|،|and|و)\s*(?:(?:in|on|at|the|my|في)\s+)*",
                        text[a["end"]:b["start"]], re.I) for a,b in zip(sites,sites[1:]))
                ambiguous = (len(sites)>1 and not multiple) or any(
                    sum(m["label"]==k for m in parts)>1 for k in ("duration","spread"))
                if len(symptoms)>1 and any(m["label"]=="duration" for m in parts) and sum(
                        m["label"]=="duration" for m in entities)<len(symptoms):
                    ambiguous = True
                if len(symptoms)>1 and i>0 and not re.search(r"\b(?:and|or|with)\b|[,،]|\sو",text[symptoms[i-1]["end"]:s["start"]],re.I):
                    ambiguous = True
                if any(sum(m["label"]=="pain_severity" and bool(re.search(r"\d",m["text"]))==numeric
                           for m in parts)>1 for numeric in (True,False)):
                    ambiguous = True
                if len(symptoms)>1 and i and any(m["label"] in ("duration","pain_severity","location")
                                            for m in parts) and not any(
                       m["label"] in ("duration","pain_severity","location") for m in entities
                       if symptoms[i-1]["end"]<=m["start"]<left):
                    ambiguous = True
                result.append(dict(page=page,symptom=s,assertion=s["assertion"],
                                   location=sites[0] if multiple else get("location"),
                                   additional_locations=sites[1:] if multiple else [],
                                   duration=get("duration"),severity=get("pain_severity",False),
                                   pain_score=get("pain_severity",True),spread=get("spread"),
                                   review_required=ambiguous or s["assertion"]=="unknown"))
    return result
