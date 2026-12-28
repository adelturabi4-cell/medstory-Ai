"""Parse laboratory evidence without changing the source transcription."""
from bisect import bisect_left
from decimal import Decimal
import re
import unicodedata

from .conditions import TESTS

NUMBER = r"[+-]?\d+(?:[.٫]\d+)?"
INTERVAL = re.compile(rf"(?P<low>{NUMBER})\s*(?:[-–—−]|to|إلى)\s*(?P<high>{NUMBER})", re.I)
UNIT = re.compile(r"mL\s*/\s*min\s*/\s*1[.٫]73\s*m[²2]|(?:mg|g|mmol|[µμu]mol|ng|[µμu]g|IU|U)\s*/\s*(?:dL|mL|L|g)|"
                  r"(?:1000|million) cells?/[µμu]L|%|٪|ملغ\s*/\s*دل|مليمول\s*/\s*لتر", re.I)
FLAG = re.compile(r"(?<!\w)(?:high|low|abnormal|H|L|مرتفع|منخفض|غير طبيعي|↑|↓)(?!\w)", re.I)
VALUE = re.compile(rf"(?P<op>[<>≤≥]?)\s*(?P<number>{NUMBER})(?![\d.٫,])")
HEADER = re.compile(r"\b(?:test|analyte|result|value|unit|range|reference|flag)\b|الفحص|النتيجة|الوحدة|المرجع", re.I)
NAMES = [(kind,re.compile(r"(?<!\w)(?:"+expr+r")(?!\w)",re.I))
         for kind,expr in TESTS.items() if kind not in ("ecg","brain_imaging")]


def decimal(text):
    return Decimal("".join(str(unicodedata.decimal(ch)) if ch.isdecimal() else ch
                           for ch in text.replace("٫",".")))


def canonical(unit):
    return re.sub(r"\s+","",unit.casefold()).replace("²","2").replace("٪","%").replace("μ","µ").replace("٫",".")


def layout_rows(text, words):
    """Align geometry to exact text slices. Words are in source order, with a bounding box."""
    mapped, cursor = [], 0
    for x,y,right,bottom,word in words:
        start = text.find(word,cursor)
        if start < 0:
            continue
        cursor = start + len(word)
        mapped.append((x,y,right,bottom,start,cursor))
    lines = []
    for word in sorted(mapped,key=lambda w:(w[1]+w[3])/2):
        center = (word[1]+word[3])/2
        if not lines or abs(center-lines[-1][0]) > max(word[3]-word[1],lines[-1][1][0][3]-lines[-1][1][0][1])*.65:
            lines.append((center,[]))
        lines[-1][1].append(word)
    result = []
    for _,line in lines:
        cells = []
        for x,y,right,bottom,a,b in sorted(line):
            if cells and x-cells[-1]["box"][2] < max(3,(bottom-y)*.85) and a>=cells[-1]["end"]:
                last = cells[-1]
                last["end"] = b
                last["text"] = text[last["start"]:b]
                last["box"][2] = right
            else:
                cells.append(dict(start=a,end=b,text=text[a:b],box=[x,y,right,bottom]))
        result.append(cells)
    return result


def plain_rows(text):
    return [[dict(text=m.group(),start=m.start(),end=m.end())]
            for m in re.finditer(r"[^\r\n]+",text) if m.group().strip()]


def names(line):
    hits = [(m.start(),m.end(),kind) for kind,rx in NAMES for m in rx.finditer(line)]
    selected = []
    for hit in sorted(hits,key=lambda x:(x[0],-x[1])):
        if not selected or hit[0]>=selected[-1][1]:
            selected.append(hit)
    return selected


def parse_row(text, start, end, name_end, kind, page, method, cells):
    tail = text[name_end:end]
    # Strip directional controls only in the parsing view, retaining original offsets.
    view = re.sub(r"[\u200e\u200f\u061c\u202a-\u202e\u2066-\u2069]"," ",tail)
    interval = INTERVAL.search(view)
    left = view[:interval.start()] if interval else view
    number = VALUE.search(left)
    unit = UNIT.search(left,number.end()) if number else None
    other = UNIT.search(view,interval.end()) if interval else None
    # Unit symbols such as the L in mmol/L are not standalone flags.
    units = list(UNIT.finditer(view))
    flag = next((m for m in FLAG.finditer(view)
                 if not any(u.start() <= m.start() < u.end() for u in units)),None)
    problems = []
    if number and re.search(r"\b(?:on|dated|since|in|after|before|at)\s*$",left[:number.start()],re.I):
        problems.append("ambiguous_number_context")
    if number and re.search(r"\d",left[max(unit.end(),number.end()):] if unit else ""):
        problems.append("ambiguous_numbers")
    if number and unit and re.search(r"\w",left[number.end():unit.start()]):
        problems.append("ambiguous_number_context")
    if not number:
        problems.append("missing_value")
    if method=="ocr" and number and not unit:
        preceding = UNIT.search(left,0,number.start())
        if preceding and not left[preceding.end():number.start()].strip():
            unit = preceding
            problems.append("unit_before_value")
    if number and not unit:
        problems.append("missing_unit")
    if number and number["op"]:
        problems.append("qualified_value")
    if number and (re.search(r"\d",left[number.end():unit.start() if unit else None]) or
                   re.search(r"[/,٫.]\d",UNIT.sub(" ",left[number.end():]))):
        problems.append("ambiguous_numbers")
    if interval and not number:
        problems.append("interval_without_result")
    if interval and other and unit and canonical(other.group())!=canonical(unit.group()):
        problems.append("incompatible_units")
    if interval and decimal(interval["low"])>decimal(interval["high"]):
        problems.append("invalid_interval")
    if interval and len(list(INTERVAL.finditer(view)))>1:
        problems.append("multiple_intervals")
    if method=="ocr":
        problems.append("ocr_check")
    # A slash inside a recognized compound unit is part of its denominator.
    outside_units = UNIT.sub(" ",left)
    if number and re.search(r"[\d.]\s*[/]\s*\d",outside_units):
        problems.append("ambiguous_numbers")
    def quote(m, group=0):
        return tail[m.start(group):m.end(group)] if m else None
    value = quote(number,"number")
    bounds = [quote(interval,"low"),quote(interval,"high")] if interval else None
    comparison = "unavailable"
    if value and unit and bounds and not problems:
        lo, hi = map(decimal,bounds)
        val = decimal(value)
        comparison = "below" if val<lo else "above" if val>hi else "within"
    if flag and comparison!="unavailable":
        f = flag.group().casefold()
        if (f in ("h","high","مرتفع","↑") and comparison!="above") or (
                f in ("l","low","منخفض","↓") and comparison!="below"):
            problems.append("flag_conflict")
    return dict(kind=kind,name=text[start:name_end],value=value,qualifier=number["op"] or None if number else None,
                unit=quote(unit),reference_interval=bounds,reference_unit=quote(other),
                flag=quote(flag),comparison=comparison,page=page,start=start,end=end,text=text[start:end],
                cells=cells,review_required=bool(problems),issues=sorted(set(problems)))


def laboratory(text,page=1,method="pdf_text",rows=None):
    """Use physical rows when available. Only consume continuation lines with clear field syntax."""
    rows = rows or plain_rows(text)
    results = []
    all_cells = sorted((c for row in rows for c in row),key=lambda c:c["start"])
    positions = [c["start"] for c in all_cells]
    for i,cells in enumerate(rows):
        a,b = min(c["start"] for c in cells),max(c["end"] for c in cells)
        hits = names(text[a:b])
        for j,(start,end,kind) in enumerate(hits):
            stop = a+hits[j+1][0] if j+1<len(hits) else b
            evidence = [c for c in cells if c["start"]<stop and c["end"]>a+start]
            if j==len(hits)-1:
                for following in rows[i+1:i+5]:
                    lo,hi = min(c["start"] for c in following),max(c["end"] for c in following)
                    line = text[lo:hi].strip()
                    if lo<stop or names(line) or not re.match(
                            r"^(?:[<>≤≥+\-\d]|%|٪|not supplied|not available|n/?a\b|reference\b|range\b|"
                            r"result\b|unit\b|النتيجة|الوحدة|المرجع|غير متوفر)",line,re.I) and not UNIT.match(line) and not FLAG.fullmatch(line):
                        break
                    if len(cells)>1 or (VALUE.search(text[a+end:stop]) and VALUE.match(line) and not INTERVAL.match(line)):
                        break
                    stop = hi
                    evidence += following
            result = parse_row(text,a+start,stop,a+end,kind,page,method,evidence)
            if len(hits)>1:
                result["review_required"] = True
                result["issues"].append("multiple_tests_on_row")
                result["comparison"] = "unavailable"
            window = all_cells[bisect_left(positions,a+start):bisect_left(positions,stop)]
            if any(c not in evidence for c in window):
                result["issues"].append("interleaved_rows")
                result["comparison"] = "unavailable"
                result["review_required"] = True
            if result["value"] or len(cells)>1 or len(evidence)>1 or text[a:b].strip()==result["name"]:
                results.append(result)
    return results
