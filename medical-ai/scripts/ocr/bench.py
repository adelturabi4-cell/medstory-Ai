"""Local OCR evaluation. No writes to previous evaluation folders or training data."""
from collections import Counter
import hashlib
import json
from pathlib import Path
from time import perf_counter
import unicodedata

from PIL import Image, ImageFilter, ImageOps
import numpy as np
import pymupdf
from tesserocr import PSM

from medstory.clinical import structured
from medstory.laboratory import laboratory,layout_rows
from scripts.ocr.legacy import original,tess
from scripts.ocr.windows import windows

ROOT = Path('data/integration')
OUT = Path('docs/audit/ocr')
OUT.mkdir(exist_ok=True)
SAMPLE = 'MedStory-Sample-Report.pdf'


def normalized(text):
    return ' '.join(''.join(c for c in unicodedata.normalize('NFC',text)
                            if unicodedata.category(c)!='Cf').split())


def distance(a,b):
    # Levenshtein with two rows, for either words or Unicode code points.
    row = list(range(len(b)+1))
    for i,x in enumerate(a,1):
        nxt = [i]
        for j,y in enumerate(b,1):
            nxt.append(min(nxt[-1]+1,row[j]+1,row[j-1]+int(x!=y)))
        row = nxt
    return row[-1]


def measure(item, reading, seconds):
    text,score,rows = reading
    target = normalized('\n'.join(item['lines']))
    actual = normalized(text)
    found = structured(text,method='ocr',layout=rows)
    expected = Counter(tuple(pair) for pair in item['entities'])
    predicted = Counter((m['label'],m['text']) for m in found['mentions'])
    gold = Counter((r['kind'],r['value']) for r in item['labs'])
    values = Counter((r['kind'],r['value']) for r in found['laboratory'])
    fields = ('kind','value','unit','reference_interval')
    def full(r):
        return tuple(str(r[k]) for k in fields)
    correct = Counter(full(r) for r in item['labs']) & Counter(full(r) for r in found['laboratory'])
    # An entirely missing line has no candidate with at least half its words.
    lines = [normalized(s) for s in text.splitlines() if s.strip()]
    missing = [s for s in item['lines'] if not any(
        2*sum((Counter(normalized(s).split()) & Counter(l.split())).values())>=len(normalized(s).split())
        for l in lines)]
    return dict(id=item['id'],language=item['lang'],seconds=round(seconds,4),
        chars=len(target),char_errors=distance(target,actual),words=len(target.split()),
        word_errors=distance(target.split(),actual.split()),lines=len(item['lines']),
        missing=missing,entities=sum(expected.values()),matched=sum((expected&predicted).values()),
        missed=list((expected-predicted).elements()),labs=sum(gold.values()),
        correct_values=sum((gold&values).values()),correct_rows=sum(correct.values()),
        observed_labs=[{k:r[k] for k in fields} for r in found['laboratory']],
        score=score,text=text)


def fixtures():
    refs = json.loads((ROOT/'reference.json').read_bytes())
    for m,ref in zip(json.loads((ROOT/'manifest.json').read_bytes()),refs,strict=True):
        if m['method']!='ocr':
            continue
        path = ROOT/'reports'/m['file']
        assert hashlib.sha256(path.read_bytes()).hexdigest()==ref['pdf_sha256']
        lang = m['language']
        title = 'تقرير خيالي للاختبار فقط' if lang=='ar' else 'FICTIONAL REPORT - TEST ONLY'
        with pymupdf.open(path) as doc:
            for page,lines in zip(doc,m['pages'],strict=True):
                yield dict(id=m['id']+'-'+str(page.number+1),lang=lang,lines=[title,*lines],
                           entities=[(s['label'],s['text']) for s in ref['record']['spans']
                                     if any(s['text'] in line for line in lines)],
                           labs=[laboratory(o['text'])[0] for o in ref['observations']
                                 if any(o['text'] in line for line in lines)],image=render(page))
    with pymupdf.open(ROOT/SAMPLE) as doc:
        p = doc[0]
        yield dict(id='sample',lang='en',lines=p.get_text().splitlines(),entities=[],
                   labs=laboratory(p.get_text()),image=render(p))


def render(page):
    px = page.get_pixmap(matrix=pymupdf.Matrix(3,3),colorspace=pymupdf.csGRAY)
    return Image.frombytes('L',(px.width,px.height),px.samples)


def adaptive(image):
    # Local mean threshold, retaining a dark margin against the background.
    mean = np.asarray(image.filter(ImageFilter.BoxBlur(24)),dtype=np.int16)
    return Image.fromarray(np.where(np.asarray(image)<mean-15,0,255).astype('uint8'))


def config(image,lang,name,pdf=True):
    if name=='original':
        return original(image,lang,pdf)
    if name in ('production','no_deskew'):
        from medstory.ocr import recognize
        result = recognize(image,lang,deskew=name!='no_deskew')
        return result.text,result.score,result.layout
    if name=='windows':
        raw,words = windows(image,'ar-SA' if lang!='en' else 'en-US')
        return raw,None,layout_rows(raw,words)
    if name=='windows_rtl':
        from medstory.ocr import windows_reading
        result = windows_reading(image)
        return result.text,result.score,result.layout
    language = {'ar':'ara','mixed':'ara+eng','en':'eng'}[lang]
    mode = PSM.SINGLE_BLOCK if lang=='ar' else PSM.AUTO
    if name=='block':
        mode = PSM.SINGLE_BLOCK
    elif name=='auto':
        mode = PSM.AUTO
    elif name=='sparse':
        mode = PSM.SPARSE_TEXT
    elif name=='bilingual':
        language = 'ara+eng'
        mode = PSM.SINGLE_BLOCK
    elif name=='contrast':
        image = ImageOps.autocontrast(image,cutoff=0.1)
    elif name=='median':
        image = image.filter(ImageFilter.MedianFilter(3))
    elif name=='adaptive':
        image = adaptive(image)
    elif name in ('144dpi','288dpi'):
        factor = int(name[:3])/216
        image = image.resize((round(image.width*factor),round(image.height*factor)),Image.Resampling.LANCZOS)
    elif name=='best':
        return tess(image,language,mode,Path('tmp/ocr-best'))
    else:
        raise ValueError(name)
    return tess(image,language,mode)


def run(items,names,group):
    items = list(items)
    for name in names:
        out = OUT/(group+'-'+name+'.json')
        rows = []
        for item in items:
            started = perf_counter()
            reading = config(item['image'],item['lang'],name,item.get('pdf',True))
            rows.append(measure(item,reading,perf_counter()-started))
        out.write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf8')
        print(name,[(k,round(sum(r[k] for r in rows),2)) for k in
                    ('seconds','char_errors','word_errors','matched','correct_values','correct_rows')],
              'missing',sum(len(r['missing']) for r in rows),flush=True)


if __name__=='__main__':
    import sys
    run(fixtures(),sys.argv[1:],'development')
