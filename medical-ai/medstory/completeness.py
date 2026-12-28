"""Document integrity signals, never a substitute for visual source review."""
import re
import unicodedata

from .laboratory import canonical

ARABIC = re.compile(r"[\u0600-\u06ff\ufb50-\ufdff\ufe70-\ufeff]")
ARABIC_WORD = re.compile(r"[\u0621-\u064a\ufb50-\ufdff\ufe70-\ufeff]{2,}")
PRESENTATION = re.compile(r"[\ufb50-\ufdff\ufe70-\ufeff]")
BROKEN = re.compile(r"[\ufffd\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f-\u009f\ue000-\uf8ff]|"
                    r"\(cid:\d+\)|[\ud800-\udfff]|[\u0300-\u036f]{3,}")
NUMERIC = re.compile(r"\d+(?:[.٫,]\d+)?")

def text_warnings(text, words=(), bands=()):
    issues=[]
    if BROKEN.search(text) or any(unicodedata.category(c) in {"Cn","Co"} for c in text):
        issues.append("invalid_unicode")
    if PRESENTATION.search(text) or (ARABIC.search(text) and re.search(r"[\u0180-\u024f]", text)):
        issues.append("broken_arabic_mapping")
    if re.search(r"(?:^|\s)[\u064b-\u065f]|(?:[\u0621-\u064a]\s+){3,}[\u0621-\u064a]",text):
        issues.append("fragmented_arabic")
    # Check spatial direction only for contiguous Arabic words in one PDF line.
    last=None
    for w in words:
        if len(w)<8 or not ARABIC_WORD.fullmatch(w[4]):
            last=None
            continue
        if last and last[5:7]==w[5:7] and w[0]>last[0]+2:
            issues.append("suspect_rtl_order")
            break
        last=w
    lines=[s for s in text.splitlines() if s.strip()]
    if not lines or (bands and len(bands)>len(lines)):
        issues.append("possible_missing_lines")
    return issues

def quality(text, warnings=(), native=None, recovered=None):
    return dict(warnings=list(dict.fromkeys(warnings)),native_text=native,recovered_text=recovered,
                requires_source_review=bool(warnings),classification="review_required" if warnings else "undetermined")

def choose_recovery(native, recovered, native_issues, bands):
    # Never splice text, order words, or repair digits. Select one complete reading as a draft.
    issues=text_warnings(recovered,bands=bands)
    bad={"invalid_unicode","fragmented_arabic","broken_arabic_mapping"}
    native_bad=bool(bad.intersection(native_issues))
    def useful(text):
        return len(re.findall(r"[A-Za-z\u0621-\u064a]{2,}",text))
    better = (bool(recovered.strip()) and not bad.intersection(issues) and
              (native_bad or useful(recovered)>=useful(native) or
               ("suspect_rtl_order" in native_issues and ARABIC_WORD.search(recovered))))
    warnings=[*native_issues,*issues,"native_ocr_disagreement"]
    if not better:
        warnings.append("recovery_inconclusive")
    if NUMERIC.findall(native)!=NUMERIC.findall(recovered):
        warnings.append("numeric_disagreement")
    return better, quality(native,warnings,native,recovered)

def measurement_warnings(row,readings):
    value=row["value"]
    if not value or not value.isdecimal():
        return []
    # Compare digit sequences, including Arabic-Indic digits. No inferred decimal placement.
    digits=lambda s: "".join(str(unicodedata.decimal(c)) for c in s if c.isdecimal())
    for reading in readings:
        for token in NUMERIC.findall(reading["text"]):
            if not token.isdecimal() and digits(token)==digits(value):
                return ["possible_missing_decimal"]
    bounds=row.get("reference_interval") or []
    if len(value)>=2 and any(re.search(r"[.٫,]",x) for x in bounds):
        return ["possible_missing_decimal"]
    # Missing reference intervals give no precision clues. Flag vulnerable formats for review.
    if len(value)>=2 and canonical(row.get("unit") or "") in {"mmol/l","مليمول/لتر","%"}:
        return ["possible_missing_decimal"]
    return []

def assess(page):
    """Classify only observed content. A missing narrative cannot be proved absent."""
    q=page["quality"]
    warnings=q["warnings"]
    evidence=page.get("ocr_evidence",{})
    for row in page["laboratory"]:
        if page["method"]=="ocr":
            for issue in measurement_warnings(row,evidence.get("readings",[])):
                if issue not in row["issues"]:
                    row["issues"].append(issue)
                row["review_required"]=True
                row["comparison"]="unavailable"
                if issue not in warnings:
                    warnings.append(issue)
    if page["method"]=="ocr":
        for issue in evidence.get("warnings",[]):
            if issue in ("empty_ocr","unread_ink_bands","unparsed_measurement","numeric_disagreement") and issue not in warnings:
                warnings.append(issue)
    narrative=any(m["label"] in ("condition","symptom_type") for m in page.get("mentions") or [])
    if not narrative and page["laboratory"]:
        # A surviving table alone is not proof of a laboratory-only source.
        outside=list(page["text"])
        for row in page["laboratory"]:
            outside[row["start"]:row["end"]]=[" "]*(row["end"]-row["start"])
        remainder="".join(outside)
        if re.search(r"(?:diagnos|symptom|history|clinical|complaint|reported|التشخيص|الأعراض|الشكاية|تاريخ مرضي)",remainder,re.I):
            warnings.append("possible_missing_narrative")
    q["requires_source_review"]=bool(warnings)
    q["classification"]="review_required" if warnings else "narrative" if narrative else (
        "lab_only_candidate" if page["laboratory"] else "unclassified")
    page["needs_review"] |= bool(warnings)
