"""Fictional source documents. No patient records, training examples or model output."""
from pathlib import Path
import json
import pymupdf

ROOT = Path("data/integration")
REPORTS = [
    ("en", ["2025-03-07 Ischemic stroke documented.", "Weakness in the left arm for two days.", "Brain MRI reviewed."]),
    ("en", ["2025-03-08 Possible cerebral infarction.", "No slurred speech.", "Brain CT requested."]),
    ("en", ["2025-05-12 Myocardial infarction documented.", "Chest pain 8/10 radiating to the left arm.", "Troponin I 23 ng/L"]),
    ("en", ["2025-06-16 No heart attack.", "Mild pain in the right shoulder.", "ECG reviewed."]),
    ("en", ["2025-07-19 Chronic kidney disease.", "Swelling in both feet for three weeks.", "Creatinine 1.8 mg/dL"]),
    ("en", ["2025-07-20 Possible CKD.", "No fatigue.", "eGFR 49 mL/min/1.73m²"]),
    ("en", ["2025-08-21 Type 2 diabetes mellitus.", "Frequent urination for a month.", "HbA1c 7.2%"]),
    ("en", ["2025-08-22 Family history of T2D.", "No thirst.", "Fasting glucose 111 mg/dL"]),
    ("en", ["2025-09-10 Serum creatinine 0.9 mg/dL", "HbA1c 5.6%", "Fasting glucose 94 mg/dL"]),
    ("en", ["2025-09-11 Troponin T 12 ng/L", "HDL cholesterol 48 mg/dL", "Hemoglobin 13.5 g/dL"]),
    ("ar", ["اشتباه في احتشاء دماغي", "ضعف في الذراع الأيسر", "منذ يومين"]),
    ("ar", ["لا توجد سكتة دماغية إقفارية", "لا يوجد خدر في الوجه"]),
    ("ar", ["احتشاء عضلة القلب", "ألم شديد في الصدر", "يمتد إلى الذراع"]),
    ("ar", ["لا توجد نوبة قلبية", "ألم خفيف في الكتف"]),
    ("ar", ["مرض الكلى المزمن", "تورم في القدمين منذ أسبوع"]),
    ("ar", ["احتمال مرض كلوي مزمن", "لا يوجد تعب"]),
    ("ar", ["السكري من النوع الثاني", "عطش منذ شهر"]),
    ("ar", ["تاريخ عائلي من داء السكري من النوع الثاني", "لا يوجد تنميل"]),
    ("ar", ["سكر الدم ١١٢ mg/dL", "السكر التراكمي ٦٪"]),
    ("ar", ["كرياتينين البول ٣٠ mg/dL", "الهيموغلوبين ١٣ g/dL"]),
]


def generate():
    folder = ROOT/"reports"
    folder.mkdir(parents=True,exist_ok=True)
    manifest = []
    for number,(language,lines) in enumerate(REPORTS,1):
        filename = f"fictional-{number:02d}.pdf"
        scanned = number in (3,6,9,10) or language=="ar"
        pages = [lines[:1],lines[1:]] if number in (1,5,7,10) else [lines]
        with pymupdf.open() as doc:
            for page_lines in pages:
                page = doc.new_page(width=820,height=390)
                if language=="ar":
                    page.insert_htmlbox(pymupdf.Rect(30,10,790,75),
                        '<div dir="rtl" lang="ar" style="font-size:25pt">تقرير خيالي للاختبار فقط</div>')
                else:
                    page.insert_text((36,48),"FICTIONAL REPORT - TEST ONLY",fontsize=21,fontname="hebo")
                for i,line in enumerate(page_lines):
                    if language=="en":
                        page.insert_text((36,115+i*80),line,fontsize=23)
                    else:
                        box = pymupdf.Rect(30,75+i*75,790,150+i*75)
                        page.insert_htmlbox(box,f'<div dir="rtl" lang="ar" style="font-size:32pt">{line}</div>')
            if scanned:
                with pymupdf.open() as image_doc:
                    for p in doc:
                        img = p.get_pixmap(matrix=pymupdf.Matrix(2,2),colorspace=pymupdf.csGRAY)
                        image_doc.new_page(width=820,height=390).insert_image(p.rect,pixmap=img)
                    image_doc.save(folder/filename,deflate=True)
            else:
                doc.save(folder/filename,deflate=True)
        manifest.append(dict(id=f"fictional-{number:02d}",file=filename,language=language,
                             method="ocr" if scanned else "pdf_text",pages=pages,fictional=True))
    (ROOT/"manifest.json").write_text(json.dumps(manifest,indent=2,ensure_ascii=False),encoding="utf8")


if __name__=="__main__":
    generate()
