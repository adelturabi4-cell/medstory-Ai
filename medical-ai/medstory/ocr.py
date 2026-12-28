"""Local OCR. Recognizer strings are retained verbatim, including conflicting readings."""
from dataclasses import dataclass, field
import math
from pathlib import Path
import re

import numpy as np
from PIL import Image, ImageFilter, ImageOps

from .laboratory import UNIT, layout_rows, laboratory

TESSDATA = Path(__file__).resolve().parents[1]/"assets"/"tessdata"
ARABIC = re.compile(r"[\u0621-\u064a\u066e-\u06d3]")
LATIN = re.compile(r"[A-Za-z]")


@dataclass
class Reading:
    engine: str
    raw: str
    text: str
    score: int | None
    words: list
    layout: list = field(init=False)
    warnings: list = field(default_factory=list)

    def __post_init__(self):
        self.layout = layout_rows(self.text,[(*w["box"],w["text"]) for w in self.words])

    def evidence(self):
        return dict(engine=self.engine,raw_text=self.raw,text=self.text,confidence=self.score,words=self.words)


def word_data(text, words):
    data = []
    cursor = 0
    for x,y,right,bottom,word,confidence in words:
        start = text.find(word,cursor)
        end = start+len(word) if start>=0 else None
        if end is not None:
            cursor = end
        data.append(dict(text=word,start=start if start>=0 else None,end=end,
                         box=[x,y,right,bottom],confidence=confidence))
    return data


def tesseract(image,language,mode):
    from tesserocr import PyTessBaseAPI
    with PyTessBaseAPI(path=str(TESSDATA),lang=language,psm=mode) as api:
        api.SetImage(image)
        text = api.GetUTF8Text()
        confidence = api.MeanTextConf() if text.strip() else None
        words = []
        for row in api.GetTSVText(0).splitlines():
            f = row.split("\t")
            if len(f)==12 and f[0]=="5" and f[11].strip():
                x,y,w,h = map(int,f[6:10])
                words.append((x,y,x+w,y+h,f[11],float(f[10])))
        return Reading(f"tesseract:{language}:psm{int(mode)}",text,text,confidence,word_data(text,words))


def logical_line(row):
    """Windows OCR returns visual word positions. Keep Latin and numeric runs in LTR order."""
    if not any(ARABIC.search(w[4]) for w in row):
        return row
    ordered = []
    run = []
    for word in sorted(row,key=lambda w:w[0],reverse=True):
        if LATIN.search(word[4]) and not ARABIC.search(word[4]):
            run.append(word)
        else:
            ordered.extend(reversed(run))
            run.clear()
            ordered.append(word)
    ordered.extend(reversed(run))
    return ordered


def windows_reading(image):
    from .windows_ocr import windows
    raw, lines = windows(image,"ar-SA")
    logical = [logical_line(row) for row in lines]
    text = "\n".join(" ".join(w[4] for w in row) for row in logical)
    words = [(*w,None) for row in logical for w in row]
    return Reading("windows:ar-SA",raw,text,None,word_data(text,words))


def ink_bands(image):
    """Isolate separated lines using horizontal ink projection. Reject noisy or dense pages."""
    pixels = np.asarray(image)
    mask = pixels<135
    ys = np.flatnonzero(mask.sum(axis=1)>max(3,image.width*.002))
    if not len(ys):
        return []
    bands = []
    for group in np.split(ys,np.flatnonzero(np.diff(ys)>max(4,image.height*.01))+1):
        if len(group)<5:
            continue
        xs = np.flatnonzero(mask[group].any(axis=0))
        if not len(xs):
            continue
        x,y,r,b = int(xs[0]),int(group[0]),int(xs[-1]+1),int(group[-1]+1)
        if b-y>image.height*.4 or r-x<(b-y)*1.25:
            return []
        bands.append((x,y,r,b))
    return bands if len(bands)<=32 else []


def line_reading(image,bands):
    """Read complete lines at a consistent glyph scale and map boxes back to the original."""
    raws, lines, words = [], [], []
    for x,y,r,b in bands:
        height = b-y
        padding = (height,height//2)
        crop = ImageOps.expand(image.crop((x,y,r,b)),border=padding,fill=255)
        factor = min(65/height,3500/crop.width)
        size = (max(1,int(crop.width*factor)),max(1,int(crop.height*factor)))
        enlarged = crop.resize(size,Image.Resampling.BICUBIC)
        reading = windows_reading(enlarged)
        if not reading.text or "\n" in reading.text:
            return None
        raws.append(reading.raw)
        lines.append(reading.text)
        for w in reading.words:
            l,t,right,bottom = w["box"]
            def px(n):
                return max(x,min(r,x+n*crop.width/size[0]-padding[0]))
            def py(n):
                return max(y,min(b,y+n*crop.height/size[1]-padding[1]))
            words.append((px(l),py(t),px(right),py(bottom),w["text"],None))
    text = "\n".join(lines)
    return Reading("windows:ar-SA:lines","\n".join(raws),text,None,word_data(text,words))


def skew_angle(image):
    """Find small scan rotations by maximizing horizontal projection contrast."""
    small = image.copy()
    small.thumbnail((720,720))
    ink = np.asarray(small)<160
    if ink.sum()<300 or ink.mean()>.35:
        return 0.
    mask = Image.fromarray(ink)
    def quality(angle):
        rotated = np.asarray(mask.rotate(angle,resample=Image.Resampling.NEAREST))
        return float(np.square(rotated.sum(axis=1)).sum())
    initial = quality(0)
    coarse = max(np.arange(-4,4.1,.5),key=quality)
    fine = max(np.arange(coarse-.4,coarse+.41,.1),key=quality)
    if abs(fine)<.35 or quality(fine)<initial*1.12:
        return 0.
    return round(float(fine),1)


def restore_box(box,size,angle):
    if not angle:
        return box
    cx,cy = size[0]/2,size[1]/2
    sine,cosine = math.sin(math.radians(angle)),math.cos(math.radians(angle))
    xs,ys = [],[]
    for x in (box[0],box[2]):
        for y in (box[1],box[3]):
            xs.append(cx+cosine*(x-cx)-sine*(y-cy))
            ys.append(cy+sine*(x-cx)+cosine*(y-cy))
    return [max(0,min(xs)),max(0,min(ys)),min(size[0],max(xs)),min(size[1],max(ys))]


def table_signal(reading):
    rows = laboratory(reading.text,method="ocr",rows=reading.layout)
    return sum(bool(r["value"] and r["unit"]) for r in rows),sum(bool(r["reference_interval"]) for r in rows)


def coverage(reading,bands):
    return sum(any(w["box"][1]<b and w["box"][3]>y for w in reading.words)
               for _,y,_,b in bands)


def table_reading(primary,block):
    """Use the block pass for a contiguous table, preserving the page pass elsewhere."""
    rows = laboratory(block.text,method="ocr",rows=block.layout)
    if len(rows)<2 or any(not r["cells"] for r in rows):
        return block
    top = min(c["box"][1] for r in rows for c in r["cells"])
    bottom = max(c["box"][3] for r in rows for c in r["cells"])
    def lines(source):
        for match in re.finditer(r"[^\r\n]+",source.text):
            words = [w for w in source.words if w["start"] is not None and
                     match.start()<=w["start"]<match.end()]
            if not words:
                return
            center = np.median([(w["box"][1]+w["box"][3])/2 for w in words])
            yield center,match.group(),words
    before = list(lines(primary))
    inside = list(lines(block))
    if len(before)!=len(primary.text.strip().splitlines())-sum(
            not l.strip() for l in primary.text.strip().splitlines()):
        return block
    selected = [x for x in before if x[0]<top]+[x for x in inside if top<=x[0]<=bottom]+[
        x for x in before if x[0]>bottom]
    if not selected or any(a[0]>b[0] for a,b in zip(selected,selected[1:])):
        return block
    text = "\n".join(row[1] for row in selected)
    words = [(*w["box"],w["text"],w["confidence"]) for row in selected for w in row[2]]
    result = Reading("tesseract:page+table",text,text,None,word_data(text,words))
    return result if table_signal(result)>=table_signal(block) else block


def mixed_reading(arabic,english):
    """Choose whole lines, retaining the two original transcripts as evidence."""
    spans = []
    for source in (arabic,english):
        rows = []
        for line in re.finditer(r"[^\r\n]+",source.text):
            words = [w for w in source.words if w["start"] is not None and
                     line.start()<=w["start"]<line.end()]
            if not words:
                continue
            box = [min(w["box"][0] for w in words),min(w["box"][1] for w in words),
                   max(w["box"][2] for w in words),max(w["box"][3] for w in words)]
            rows.append((line.group(),words,box))
        spans.append(rows)
    if len(spans[0])!=len(arabic.text.splitlines()):
        return arabic
    result = []
    used = set()
    for text,words,box in spans[0]:
        matching = []
        for i,(line,items,b) in enumerate(spans[1]):
            overlap = min(b[3],box[3])-max(b[1],box[1])
            width = min(b[2],box[2])-max(b[0],box[0])
            if overlap>.65*min(b[3]-b[1],box[3]-box[1]) and width>.7*max(
                    b[2]-b[0],box[2]-box[0]):
                matching.append((i,line,items))
        if len(matching)==1 and not ARABIC.search(text):
            i,line,items = matching[0]
            confidence = np.mean([w["confidence"] for w in items])
            if i not in used and confidence>=75 and LATIN.search(line) and len(items)>=len(words)-1:
                used.add(i)
                text,words = line,items
        result.append((text,words))
    if not used:
        return arabic
    text = "\n".join(row[0] for row in result)
    words = [(*w["box"],w["text"],w["confidence"]) for row in result for w in row[1]]
    return Reading("windows+english:lines",text,text,None,word_data(text,words))


def choose(image,language,bands):
    from tesserocr import PSM
    candidates = []
    if language!="en":
        try:
            arabic = windows_reading(image)
            candidates.append(arabic)
        except (ImportError,RuntimeError,OSError,ValueError):
            arabic = None
        if arabic and ARABIC.search(arabic.text):
            mixed = LATIN.search(arabic.text) or language=="mixed"
            if not mixed and coverage(arabic,bands)==len(bands):
                return arabic,candidates
            if bands and any(c.isdecimal() for c in arabic.text):
                try:
                    lines = line_reading(image,bands)
                except (OSError,RuntimeError,ValueError):
                    lines = None
                if lines:
                    candidates.append(lines)
                    if (len(lines.words)>=len(arabic.words) and coverage(lines,bands)>=coverage(arabic,bands)
                            and not (re.search(r"[٠-٩]",arabic.text) and re.search(r"[0-9]",lines.text)
                                     and not re.search(r"[0-9]",arabic.text))):
                        arabic = lines
            if not mixed:
                return arabic,candidates
            if any(LATIN.search(line) and not ARABIC.search(line) for line in arabic.text.splitlines()):
                english = tesseract(image,"eng",PSM.AUTO)
                candidates.append(english)
                composite = mixed_reading(arabic,english)
                if composite is not arabic:
                    candidates.append(composite)
                    return composite,candidates
            bilingual = tesseract(image,"ara+eng",PSM.SINGLE_BLOCK)
            candidates.append(bilingual)
            if not LATIN.search(arabic.text) and LATIN.search(bilingual.text) and (
                    bilingual.score or 0)>=85 and len(bilingual.words)>len(arabic.words):
                return bilingual,candidates
            return arabic,candidates
    lang = "eng" if language!="ar" else "ara"
    if language=="mixed" and arabic is None:
        lang = "ara+eng"
    first = tesseract(image,lang,PSM.AUTO if lang=="eng" else PSM.SINGLE_BLOCK)
    candidates.append(first)
    if lang=="ara" or table_signal(first)[0] or coverage(first,bands)<len(bands):
        alt = tesseract(image,lang,PSM.SINGLE_BLOCK if lang=="eng" else PSM.AUTO)
        candidates.append(alt)
        if (alt.score or 0)>=(first.score or 0)-5 and (
                table_signal(alt)>table_signal(first) or
                coverage(alt,bands)>coverage(first,bands) and table_signal(alt)>=table_signal(first)):
            if lang=="eng" and table_signal(alt)>table_signal(first):
                combined = table_reading(first,alt)
                if combined is not alt:
                    candidates.append(combined)
                    return combined,candidates
            return alt,candidates
    return first,candidates


def recognize(image,language,*,deskew=True):
    image = ImageOps.grayscale(image)
    angle = skew_angle(image) if deskew else 0.
    if angle:
        image = image.rotate(angle,Image.Resampling.BICUBIC,fillcolor=255)
    bands = ink_bands(image)
    selected, candidates = choose(image,language,bands)
    if bands and coverage(selected,bands)<len(bands):
        selected.warnings.append("unread_ink_bands")
    if not selected.text.strip():
        selected.warnings.append("empty_ocr")
    if any(w["confidence"] is None for w in selected.words):
        selected.warnings.append("confidence_unavailable")
    if any(w["confidence"] is not None and w["confidence"]<75 for w in selected.words):
        selected.warnings.append("low_word_confidence")
    if any(w["start"] is None for w in selected.words):
        selected.warnings.append("unmapped_words")
    if any(re.findall(r"\d+(?:[.٫]\d+)?",alt.text)!=re.findall(r"\d+(?:[.٫]\d+)?",selected.text)
           for alt in candidates):
        selected.warnings.append("numeric_disagreement")
    if any(re.search(r"[A-Za-z]+[Il|][A-Za-z]*\s+\d",line) and not laboratory(line)
           for line in selected.text.splitlines()):
        selected.warnings.append("ambiguous_alphanumeric_token")
    labs = laboratory(selected.text,method="ocr",rows=selected.layout)
    for line in re.finditer(r"[^\r\n]+",selected.text):
        if (UNIT.search(line.group()) and re.search(r"\d",line.group()) and
                not any(r["start"]<line.end() and r["end"]>line.start() for r in labs)):
            selected.warnings.append("unparsed_measurement")
            break
    if any(r["value"] and not r["unit"] for r in labs):
        selected.warnings.append("missing_unit")
    if any("unit_before_value" in r["issues"] for r in labs):
        selected.warnings.append("unit_before_value")
    if angle:
        for reading in candidates:
            for w in reading.words:
                w["box"] = restore_box(w["box"],image.size,angle)
            for row in reading.layout:
                for cell in row:
                    cell["box"] = restore_box(cell["box"],image.size,angle)
    selected.details = dict(engine=selected.engine,angle=angle,width=image.width,height=image.height,
                            warnings=selected.warnings,readings=[r.evidence() for r in candidates])
    return selected
