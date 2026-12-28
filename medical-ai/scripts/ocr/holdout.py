"""Fresh fictional scans, independent of the earlier integration fixtures."""
import hashlib
from io import BytesIO
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter
import pymupdf

from scripts.ocr.bench import OUT,run
from medstory.laboratory import laboratory

# Each report supplies a source transcript and hand-selected evaluation spans.
# The scan effects are deterministic and only involve invented data.
CASES = [
    ("en","clean",["Confirmed chronic kidney disease.","Dizziness for four hours.","Potassium 4.2 mmol/L 3.6 - 5.0"],
     [("condition","chronic kidney disease"),("symptom_type","Dizziness"),("duration","for four hours")]),
    ("en","skew",["Possible ischemic stroke.","Numbness in the right hand for six hours.","Glucose 87 mg/dL 65 - 100"],
     [("condition","ischemic stroke"),("symptom_type","Numbness"),("body_region","hand"),
      ("location","right hand"),("duration","for six hours")]),
    ("en","noise",["No type 2 diabetes.","Reports frequent urination.","Serum creatinine 1.2 mg/dL 0.6 - 1.4"],
     [("condition","type 2 diabetes"),("symptom_type","frequent urination")]),
    ("en","faint",["Myocardial infarction documented.","Severe pain in the jaw.","HbA1c 6.4 % 4.1 - 5.7"],
     [("condition","Myocardial infarction"),("pain_severity","Severe"),("symptom_type","pain"),
      ("location","jaw"),("body_region","jaw")]),
    ("ar","clean",["تم توثيق مرض الكلى المزمن","تورم في الساقين منذ أسبوعين","سكر الدم ٩٦ mg/dL"],
     [("condition","مرض الكلى المزمن"),("symptom_type","تورم"),("location","الساقين"),
      ("body_region","الساقين"),("duration","منذ أسبوعين")]),
    ("ar","skew",["اشتباه في نوبة قلبية","ألم شديد في الكتف الأيسر","كرياتينين البول ٢٥ mg/dL"],
     [("condition","نوبة قلبية"),("symptom_type","ألم"),("pain_severity","شديد"),
      ("location","الكتف الأيسر"),("body_region","الكتف")]),
    ("ar","noise",["لا يوجد احتشاء دماغي","الصداع منذ يومين","الهيموغلوبين ١٤ g/dL"],
     [("condition","احتشاء دماغي"),("symptom_type","الصداع"),("duration","منذ يومين")]),
    ("ar","faint",["تشخيص السكري من النوع الثاني","تعب منذ ثلاثة أيام","سكر الدم ١٠٨ mg/dL"],
     [("condition","السكري من النوع الثاني"),("symptom_type","تعب"),("duration","منذ ثلاثة أيام")]),
    ("mixed","clean",["تم توثيق CKD","ضعف في اليد اليمنى","Glucose 114 mg/dL"],
     [("condition","CKD"),("symptom_type","ضعف"),("location","اليد اليمنى"),("body_region","اليد")]),
    ("mixed","skew",["No myocardial infarction.","ألم في الذراع الأيمن","Potassium 3.9 mmol/L"],
     [("condition","myocardial infarction"),("symptom_type","ألم"),("location","الذراع الأيمن"),
      ("body_region","الذراع")]),
    ("mixed","noise",["Type 2 diabetes documented.","تنميل في القدمين منذ شهرين","HbA1c 7.1 %"],
     [("condition","Type 2 diabetes"),("symptom_type","تنميل"),("location","القدمين"),
      ("body_region","القدمين"),("duration","منذ شهرين")]),
    ("mixed","faint",["اشتباه في ischemic stroke","No slurred speech.","Creatinine 0.8 mg/dL"],
     [("condition","ischemic stroke"),("symptom_type","slurred speech")]),
]


def scan(lines,effect,index):
    with pymupdf.open() as doc:
        page = doc.new_page(width=710,height=290)
        for i,line in enumerate(lines):
            y = 18+60*i
            if any('\u0600'<=c<='\u06ff' for c in line):
                room,_ = page.insert_htmlbox(pymupdf.Rect(25,y,685,y+55),
                    f'<div dir="rtl" lang="ar" style="font-size:26pt">{line}</div>')
                assert room>=0
            else:
                page.insert_text((30,y+32),line,fontsize=23,fontname="helv" if index%2 else "tiro")
        pix = page.get_pixmap(matrix=pymupdf.Matrix(2,2),colorspace=pymupdf.csGRAY)
        image = Image.frombytes("L",(pix.width,pix.height),pix.samples)
    if effect=='skew':
        image = image.rotate(2.2 if index%2 else -2.2,Image.Resampling.BICUBIC,fillcolor=255)
    if effect=='noise':
        noise = np.random.default_rng(7210+index).normal(0,12,(image.height,image.width))
        image = Image.fromarray(np.clip(np.asarray(image)+noise,0,255).astype('uint8'))
        image = image.filter(ImageFilter.GaussianBlur(.45))
    if effect=='faint':
        image = image.point(lambda v:100+v*.48)
    return image


def fixtures():
    for i,(lang,effect,body,entities) in enumerate(CASES,1):
        lines = ['FICTIONAL SCAN' if lang!='ar' else 'تقرير خيالي للاختبار فقط',*body]
        image = scan(lines,effect,i)
        labs = laboratory(lines[-1])
        assert len(labs)==1 and labs[0]['value']
        yield dict(id=f'fresh-{i:02d}-{effect}',lang=lang,lines=lines,entities=entities,
                   labs=labs,image=image,pdf=False)


if __name__=='__main__':
    import sys
    items = list(fixtures())
    manifest = []
    for item in items:
        entry = {k:v for k,v in item.items() if k!='image'}
        entry['pixel_sha256'] = hashlib.sha256(item['image'].tobytes()).hexdigest()
        manifest.append(entry)
    (OUT/'fresh-manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf8')
    run(items,sys.argv[1:] or ['original','production','no_deskew'],'fresh')
