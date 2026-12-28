"""Mention-level extraction only. Do not infer clinical assertions from a mention."""
import re
from .schema import LABELS
from .conditions import CATALOG, find_conditions, condition_id

BODY = (r"brain|heart|kidneys?|face|jaw|feet|arms|legs|ankles|pancreas|"
        r"(?:ال)?(?:دماغ|قلب|كلى|كلية|وجه|فك|قدمين|ساقين|ذراعين|بنكرياس)|"
        r"back|neck|head|chest|abdomen|stomach|arm|hand|leg|knee|foot|shoulder|hip|wrist|ankle|"
        r"(?:ال)?(?:ظهر|رقبة|رأس|صدر|بطن|ذراع|يد|ساق|ركبة|قدم|كتف|ورك|معصم|كاحل)")
SITE = (rf"(?:(?:left|right|lower|upper|أسفل|أعلى|يمين|يسار)\s+){{0,2}}(?:{BODY})"
        r"(?:\s+(?:اليسرى|اليمنى|الأيسر|الأيمن|السفلي|العلوي))?")
PAIN = r"pain(?:ful)?|aches?|headache|backache|hurts?|(?:ال)?(?:ألم|الم|أوجاع|وجع|صداع|آلام)"
SYMPTOM = (rf"{PAIN}|numbness|tingling|swelling|dizziness|cough|fever|weakness|chest pressure|"
           r"slurred speech|shortness of breath|fatigue|thirst|frequent urination|blurred vision|"
           r"(?:ال)?(?:تنميل|خدر|تورم|دوخة|سعال|حمى|ضعف|ضيق التنفس|تعب|عطش|كثرة التبول|تشوش الرؤية|ثقل الكلام)")
GRADE = (r"(?:(?:10|[0-9]|١٠|[٠-٩])\s*(?:/|out of|من)\s*(?:10|١٠)|"
         r"mild|moderate|severe|خفيف[ة]?|متوسط[ة]?|شديد[ة]?)")
RADIATION = (r"(?:(?:radiat(?:es?|ing|ed)|spread(?:s|ing)?|travels?)\s+(?:down|into|to)|"
             r"(?:يمتد|ينتشر|تمتد|تنتشر|امتد|انتشر)\s+(?:إلى|الى|نحو))")
# Require an explicit movement cue and a destination, even for unfamiliar anatomy.
NEURAL_SPREAD = re.compile(
    rf"(?:{RADIATION}|(?:و?ب?متد|و?ب?يمتد|و?بينتشر|و?ينتشر|و?امتد)\s+(?:إلى|الى|نحو|ل))"
    r"\s*(?:(?:the|my)\s+)?[^\W\d_][\w\u064b-\u065f]*(?:[ \t-]+[\w\u064b-\u065f]+)*",
    re.I)
DURATION = (r"(?:(?:for|over)\s+)?(?:\d+|a|an|one|two|three|four|five|six|several)\s+"
            r"(?:minutes?|hours?|days?|weeks?|months?|years?)|since yesterday|"
            r"(?:منذ|لمدة)\s+(?:(?:\d+|ثلاث|أربعة|خمسة|عدة)\s+)?"
            r"(?:أمس|يومين|يوم|أيام|ساعة|ساعتين|ساعات|أسبوعين|أسبوع|أسابيع|شهرين|شهر|أشهر|سنة|سنوات)")
RULES = dict(body_region=BODY, symptom_type=SYMPTOM, location=SITE, pain_severity=GRADE,
             duration=DURATION, spread=rf"{RADIATION}\s+(?:(?:the|my)\s+)?{SITE}")
NEG = r"no|not|deny|denies|denied|without|negative for|ruled out|لا|ليس|دون|ينفي|لم|تنفي|عدم|نفي|استُبعد"
UNCERTAIN = (r"possible|possibly|may|might|suspected|uncertain|rule out|cannot exclude|"
             r"ربما|محتمل[ة]?|قد|اشتباه|يشتبه|استبعاد|احتمال")


def pattern(value):
    return re.compile(r"(?<!\w)(?:" + value + r")(?!\w)", re.IGNORECASE)


def sentence(text, start):
    lower, upper = max(0, start-250), min(len(text), start+300)
    left = max(lower, max(text.rfind(c, lower, start) for c in ".!?\n؟؛") + 1)
    end = re.search(r"[.!?\n؟؛]", text[start:upper])
    right = start + end.end() if end else upper
    return text[left:right]


def explicit_pain_grade(text, start, end):
    if not pattern(GRADE).fullmatch(text[start:end]):
        return False
    if re.search(r"\d[/-]$", text[max(0, start-2):start]) or re.match(r"[/-]\d", text[end:end+2]):
        return False
    # A separate rating clause can refer back to pain through an explicit intensity marker.
    if re.search(r"(?:شدته|شدتها|شدة الألم|pain score|pain intensity|rated(?: at)?)\s*[:=]?\s*$",
                 text[max(0, start-40):start], re.I):
        prior = re.split(r"[.!?\n؟؛;]", text[max(0, start-100):start])[-1]
        symptoms = [m.group() for m in pattern(SYMPTOM).finditer(prior)]
        return bool(symptoms) and all(pattern(PAIN).fullmatch(s) for s in symptoms)
    # Separate clauses and abstain when a nearby competing symptom could own the grade.
    # A leading waw can be part of the word itself, as in وجع.
    separator = r"[.!?\n؟؛;,،]|\b(?:and|but|with|while|لكن|مع|بينما|و)\b|\sو(?=(?:ال)?(?:سعال|دوخة|تعب|حمى|غثيان|ضعف|تورم|ألم)\b)"
    left = re.split(separator, text[max(0, start-70):start], flags=re.I)[-1]
    right = re.split(separator, text[end:end+70], maxsplit=1, flags=re.I)[0]
    symptoms = [m.group() for m in pattern(SYMPTOM).finditer(left + " " + right)]
    return bool(symptoms) and all(pattern(PAIN).fullmatch(s) for s in symptoms)


def negation_only(value):
    return re.fullmatch(r"den(?:y|ies|ied)",value.strip(),re.I) is not None


def mention(text, label, start, end, confidence=None, matched_id=None):
    value = text[start:end]
    context = sentence(text, start)
    if label=="symptom_type" and negation_only(value):
        return None
    # Both model and rules must cite a literal rating/grade and pain or a spread cue.
    if label == "pain_severity" and not explicit_pain_grade(text, start, end):
        return None
    if label == "spread":
        if not NEURAL_SPREAD.fullmatch(value) or re.search(
                r"(?:\b(?:to|into|down|the|my|إلى|الى|نحو|ل))\s*$", value, re.I):
            return None
    flags = []
    if confidence is not None:
        flags.append("review_required")
        if label in ("body_region", "location", "symptom_type", "duration", "spread"):
            if not pattern(RULES[label]).fullmatch(value):
                flags.append("outside_baseline_vocabulary")
    if pattern(NEG).search(context):
        flags.append("negation_in_context")
    if pattern(UNCERTAIN).search(context) or "?" in context or "؟" in context:
        flags.append("uncertainty_in_context")
    if pattern(r"family history|mother|father|تاريخ عائلي|الأم|الأب").search(context):
        flags.append("family_in_context")
    if pattern(r"history of|prior|previous|تاريخ مرضي|سابق[ة]?").search(context):
        flags.append("history_in_context")
    item = dict(label=label, start=start, end=end, text=value, context=context,
                confidence=confidence, flags=flags, status="unverified_mention")
    if label == "condition":
        if not matched_id:
            return None
        if value == "MI":
            flags.append("ambiguous_abbreviation")
        item.update(condition_id=matched_id, educational_anatomy=CATALOG[matched_id]["anatomy"])
    return item


def condition_mentions(text, offset=0):
    results = []
    for start, end, cid in find_conditions(text):
        item = mention(text, "condition", start, end, matched_id=cid)
        item.update(start=start+offset, end=end+offset, method="literal_dictionary")
        results.append(item)
    return results


def baseline(text):
    candidates = [mention(text, label, match.start(), match.end())
                  for label, rule in RULES.items() for match in pattern(rule).finditer(text)]
    return sorted([*filter(None, candidates), *condition_mentions(text)],
                  key=lambda s: (s["start"], s["label"]))


def raw_spans(text, offsets, tags, scores):
    """Convert BIO tags to source slices. Internal candidates only, before safety checks."""
    if len(offsets) != len(tags) or len(tags) != len(scores):
        raise ValueError("Token offsets, predictions and scores must have equal lengths")
    spans = []
    for head, label in enumerate(LABELS):
        begin = None
        for pos in range(len(offsets) + 1):
            tag = tags[pos][head] if pos < len(offsets) else 0
            if begin is not None and tag != 2:
                start, end = offsets[begin][0], offsets[pos-1][1]
                if 0 <= start < end <= len(text) and text[start:end].strip():
                    spans.append(dict(label=label, start=start, end=end, text=text[start:end],
                                      confidence=round(min(scores[j][head] for j in range(begin, pos)), 5)))
                begin = None
            if tag and begin is None:  # Treat a stray I as B.
                begin = pos
    return sorted(spans, key=lambda s: (s["start"], s["label"]))


def postprocess(text, candidates):
    """Keep source-grounded candidates and expose reasons for safety exclusions to audits."""
    allowed = {(a, b): cid for a, b, cid in find_conditions(text)}
    accepted, rejected = [], []
    for candidate in candidates:
        start, end = candidate["start"], candidate["end"]
        label = candidate["label"]
        if not 0 <= start < end <= len(text) or text[start:end] != candidate["text"]:
            raise ValueError("Candidate does not match source")
        item = mention(text, label, start, end, candidate["confidence"], allowed.get((start, end)))
        if item is not None:
            accepted.append(item)
        else:
            reason = {"symptom_type": "negation_cue_only", "condition": "no_exact_alias", "pain_severity": "no_explicit_pain_grade",
                      "spread": "no_explicit_spread_destination"}[label]
            rejected.append(dict(candidate, reason=reason))
    return accepted, rejected


def decode(text, offsets, tags, scores):
    return postprocess(text, raw_spans(text, offsets, tags, scores))[0]


def metrics(records, predictions):
    def counts(gold, found):
        tp = len(gold & found)
        return dict(support=len(gold), predicted=len(found), correct=tp,
                    precision=tp / len(found) if found else 0.,
                    recall=tp / len(gold) if gold else 0.,
                    f1=2 * tp / (len(gold)+len(found)) if gold or found else 0.)

    gold = {(r.id, s.label, s.start, s.end) for r in records for s in r.spans}
    found = {(r.id, s["label"], s["start"], s["end"])
             for r, values in zip(records, predictions, strict=True) for s in values}
    by_label = {label: counts({s for s in gold if s[1] == label}, {s for s in found if s[1] == label})
                for label in LABELS}
    by_language = {}
    for language in ("ar", "en", "mixed"):
        ids = {r.id for r in records if r.language == language}
        by_language[language] = counts({s for s in gold if s[0] in ids}, {s for s in found if s[0] in ids})
    def belongs(span, identifier):
        return span[1] == "condition" and condition_id(texts[span[0]][span[2]:span[3]]) == identifier
    texts = {r.id: r.text for r in records}
    conditions = {cid: counts({s for s in gold if belongs(s, cid)}, {s for s in found if belongs(s, cid)})
                  for cid in CATALOG}
    active = [c for c in by_label.values() if c["support"] or c["predicted"]]
    macro = {metric: sum(c[metric] for c in active) / len(active) if active else None
             for metric in ("precision", "recall", "f1")}
    macro["classes"] = len(active)
    # Error references contain offsets and opaque record IDs, never clinical text.
    def describe(span):
        rid, label, start, end = span
        return dict(record_id=rid, label=label, start=start, end=end)
    errors = dict(missed=len(gold-found), spurious=len(found-gold),
                  missed_examples=list(map(describe, sorted(gold-found)[:25])),
                  spurious_examples=list(map(describe, sorted(found-gold)[:25])))
    return dict(micro=counts(gold, found), macro=macro, labels=by_label,
                languages=by_language, conditions=conditions, errors=errors)
