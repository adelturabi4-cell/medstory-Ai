"""Generate the fictional reports and seal the independent reference before inference."""
from collections import Counter
from datetime import date
import hashlib
import json
from pathlib import Path
import re

import pymupdf

from .cases import CASES

ROOT = Path("data/extraction_verification")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_pdf(path,lines,lang):
    with pymupdf.open() as doc:
        page = doc.new_page(width=760,height=105+len(lines)*58)
        for i,line in enumerate(lines):
            y = 24+i*58
            if isinstance(line,tuple):
                for j,(x,cell) in enumerate(zip([30,255,370,580],line)):
                    page.insert_text((x,y+21),cell,fontsize=17,fontname="hebo" if i==0 else "helv")
                page.draw_line((26,y+32),(728,y+32),color=(.7,.8,.8),width=.7)
            elif lang=="ar":
                room,_ = page.insert_htmlbox(pymupdf.Rect(22,y,738,y+54),
                    f'<div dir="rtl" lang="ar" style="font-size:24pt">{line}</div>')
                if room<0:
                    raise ValueError(f"Overflow in {path.name}")
            else:
                page.insert_text((30,y+22),line,fontsize=17,fontname="hebo" if not i else "helv")
        if lang=="en":
            doc.save(path,deflate=True)
        else:
            image = page.get_pixmap(matrix=pymupdf.Matrix(2,2),colorspace=pymupdf.csGRAY)
            with pymupdf.open() as scan:
                scan.new_page(width=page.rect.width,height=page.rect.height).insert_image(page.rect,pixmap=image)
                scan.save(path,deflate=True)


def build():
    assert Counter(c[0] for c in CASES)==dict.fromkeys(["ischemic_stroke","myocardial_infarction","ckd","t2d"],5)
    assert Counter(c[1] for c in CASES)=={"en":10,"ar":10}
    ROOT.mkdir(exist_ok=False)
    records = []
    for i,(condition,lang,body,mentions,labs) in enumerate(CASES,1):
        uid = f"verify-{i:02d}"
        title = "FICTIONAL REPORT - TEST ONLY" if lang=="en" else "تقرير خيالي للاختبار فقط"
        lines = [title,*body]
        source = "\n".join(" ".join(row) if isinstance(row,tuple) else row for row in lines)
        path = ROOT/(uid+".pdf")
        write_pdf(path,lines,lang)
        entities = []
        for label,quote,status in mentions:
            assert source.count(quote)==1,(uid,quote)
            start = source.index(quote)
            entities.append(dict(label=label,text=quote,assertion=status,start=start,end=start+len(quote),
                                 condition_id=condition if label=="condition" else None))
        rows = []
        for name,value,unit,low,high in labs:
            assert all(v is None or v in source for v in (name,value,unit,low,high))
            rows.append(dict(name=name,value=value,unit=unit,reference_interval=[low,high] if low else None))
        events = []
        for line in source.splitlines():
            dates = re.findall(r"\d{4}-\d\d-\d\d",line)
            if dates:
                assert len(dates)==1
                events.append(dict(date=date.fromisoformat(dates[0]).isoformat(),text=line))
        records.append(dict(id=uid,language=lang,condition=condition,source=source,entities=entities,
                            labs=rows,events=sorted(events,key=lambda x:x["date"]),sha256=digest(path)))
    reference = ROOT/"expected.json"
    reference.write_text(json.dumps(dict(synthetic=True,clinical_review=False,training=False,
                                         records=records),indent=2,ensure_ascii=False),encoding="utf8")
    (ROOT/"expected.sha256").write_text(digest(reference),encoding="ascii")
    print(digest(reference),len(records),sum(len(r["entities"]) for r in records),
          sum(len(r["labs"]) for r in records),sum(len(r["events"]) for r in records))


if __name__=="__main__":
    build()
