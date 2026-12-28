"""A closed vocabulary for explicit mentions, independent of symptom scores."""
import json
from pathlib import Path
import re

CATALOG = json.loads((Path(__file__).resolve().parents[1] / "configs" / "conditions.json")
                     .read_text(encoding="utf-8"))


def key(text):
    return " ".join(text.casefold().split())


ALIASES = {}
for identifier, item in CATALOG.items():
    for alias in [*item["name"].values(), *item["aliases"]]:
        if ALIASES.setdefault(key(alias), identifier) != identifier:
            raise ValueError(f"Ambiguous condition alias: {alias}")


def literal(alias):
    return r"[ \t]+".join(re.escape(word) for word in alias.split())


MATCH = re.compile(r"(?<!\w)(?:" + "|".join(map(literal, sorted(ALIASES, key=len, reverse=True)))
                   + r")(?!\w)", re.I)


def condition_id(value):
    if value.lower() == "mi" and value != "MI":
        return None
    return ALIASES.get(key(value))


ARABIC_PREFIX = re.compile(r"(?<!\w)[وبل](?P<term>"+ "|".join(
    literal(k) for k in sorted(ALIASES,key=len,reverse=True) if re.match(r"[\u0600-\u06ff]",k)
    )+r")(?!\w)")


def find_conditions(text):
    matches=[(m.start(),m.end(),m.group()) for m in MATCH.finditer(text)]
    matches.extend((m.start("term"),m.end("term"),m["term"]) for m in ARABIC_PREFIX.finditer(text))
    end=0
    for start,stop,term in sorted(matches):
        identifier = condition_id(term)
        if identifier and start>=end:
            yield start,stop,identifier
            end=stop


def definition(identifier, language):
    item = CATALOG[identifier]
    return dict(condition_id=identifier, term=item["name"][language],
                general_meaning=item["definition"][language],
                reference=item["reference"], anatomy=item["anatomy"], scope="general_education")


# Literal test names and values only. No thresholds, diagnosis, staging or inferred associations.
TESTS = {
    "brain_imaging": r"brain MRI|brain CT|CT head|head CT|رنين مغناطيسي للدماغ|أشعة مقطعية للدماغ",
    "ecg": r"ECG|EKG|تخطيط القلب",
    "troponin": r"(?:hs[- ]?)?(?:cardiac )?troponin(?: [IT])?(?:[ \t]*\((?:Abbott|Roche|Ortho|Siemens)\))?|تروبونين|التروبونين",
    "egfr": r"eGFR|معدل الترشيح الكبيبي المقدر",
    "urine_acr": r"(?:urine )?albumin[- /]creatinine ratio|UACR|نسبة الألبومين إلى الكرياتينين",
    "urine_albumin": r"urine albumin|ألبومين البول",
    "urine_creatinine": r"urine creatinine|كرياتينين البول",
    "creatinine": r"(?:serum )?creatinine|كرياتينين|الكرياتينين",
    "hba1c": r"HbA1c|A1c|glycohemoglobin|السكر التراكمي|الهيموغلوبين السكري",
    "glucose": r"(?:blood |fasting |serum |plasma )?glucose|سكر الدم",
    "total_cholesterol": r"total cholesterol|الكوليسترول الكلي",
    "hdl": r"HDL(?:[- ]cholesterol)?",
    "ldl": r"LDL(?:[- ]cholesterol)?",
    "triglycerides": r"triglycerides?|الدهون الثلاثية",
    "hemoglobin": r"hemoglobin|haemoglobin|Hgb|الهيموغلوبين",
    "hematocrit": r"hematocrit|Hct",
    "wbc": r"WBC|white blood cell count",
    "rbc": r"RBC|red blood cell count",
    "platelets": r"platelets?|platelet count|الصفائح الدموية",
    "albumin": r"(?:serum )?albumin|الألبومين",
    "alt": r"ALT|alanine aminotransferase",
    "ast": r"AST|aspartate aminotransferase",
    "bun": r"BUN|blood urea nitrogen",
    "potassium": r"potassium|البوتاسيوم",
    "sodium": r"sodium|الصوديوم",
    "calcium": r"calcium|الكالسيوم",
    "bilirubin": r"total bilirubin",
}
VALUE = (r"(?:[ \t]*[:=]?[ \t]*[<>≤≥]?[ \t]*\d+(?:[.٫]\d+)?"
         r"(?:[ \t]*(?:%|٪|mg/dL|mg/g|g/dL|g/L|mmol/L|ng/L|ng/mL|[µμu]mol/L|[µμu]g/mL|"
         r"(?:IU|U)/L|(?:1000|million) cells?/[µμu]L|mL/min(?:/1\.73[ ]?m[²2])?))?)?")


def observations(text, offset=0):
    entries = []
    for name, expr in TESTS.items():
        suffix = "" if name in ("brain_imaging", "ecg") else VALUE
        for m in re.finditer(r"(?<!\w)(?:" + expr + r")(?!\w)" + suffix, text, re.I):
            if re.match(r"[,٫.]\d|[-/]\d|\w", text[m.end():]):
                continue
            entries.append(dict(kind=name, text=m.group(), start=offset + m.start(), end=offset + m.end(),
                                method="literal_rules", status="unverified_mention"))
    # Prefer the full test name over nested aliases, such as urine creatinine.
    selected = []
    for entry in sorted(entries, key=lambda item: (item["start"],-item["end"])):
        if not selected or entry["start"] >= selected[-1]["end"]:
            selected.append(entry)
    return selected
