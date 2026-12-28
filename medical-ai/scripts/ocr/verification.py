"""Second, untouched verification set for the mixed-line reader."""
import hashlib
import json

from scripts.ocr.bench import run,OUT
from scripts.ocr.holdout import scan
from medstory.laboratory import laboratory

CASES = [
    ("en","skew",["Mild pain in the left wrist.","Symptoms for two months.","HbA1c 5.8 % 4.2 - 6.1"],
     [("symptom_type","pain"),("pain_severity","Mild"),("location","left wrist"),
      ("body_region","wrist"),("duration","for two months")]),
    ("en","noise",["History of chronic renal disease.","No weakness.","Potassium 3.8 mmol/L 3.1 - 5.4"],
     [("condition","chronic renal disease"),("symptom_type","weakness")]),
    ("en","faint",["Family history of type II diabetes.","Thirst for several weeks.","Fasting glucose 102 mg/dL"],
     [("condition","type II diabetes"),("symptom_type","Thirst"),("duration","for several weeks")]),
    ("ar","noise",["احتمال مرض كلوي مزمن","تعب منذ شهرين","سكر الدم ١١٦ mg/dL"],
     [("condition","مرض كلوي مزمن"),("symptom_type","تعب"),("duration","منذ شهرين")]),
    ("ar","skew",["نفي احتشاء عضلة القلب","وجع في الصدر منذ ساعتين","الهيموغلوبين ١٥ g/dL"],
     [("condition","احتشاء عضلة القلب"),("symptom_type","وجع"),("location","الصدر"),
      ("body_region","الصدر"),("duration","منذ ساعتين")]),
    ("ar","clean",["سكتة دماغية إقفارية","خدر في الوجه منذ يوم","كرياتينين البول ٤٠ mg/dL"],
     [("condition","سكتة دماغية إقفارية"),("symptom_type","خدر"),("location","الوجه"),
      ("body_region","الوجه"),("duration","منذ يوم")]),
    ("mixed","clean",["Possible heart attack.","دوخة منذ يومين","Serum creatinine 1.1 mg/dL"],
     [("condition","heart attack"),("symptom_type","دوخة"),("duration","منذ يومين")]),
    ("mixed","noise",["تاريخ مرضي سابق","Weakness in the left leg.","Glucose 93 mg/dL 70 - 95"],
     [("symptom_type","Weakness"),("body_region","leg"),("location","left leg")]),
    ("mixed","skew",["Type II diabetes mellitus.","تنميل في اليد اليسرى","HbA1c 6.8 %"],
     [("condition","Type II diabetes mellitus"),("symptom_type","تنميل"),
      ("location","اليد اليسرى"),("body_region","اليد")]),
    ("mixed","faint",["تم توثيق T2DM","No dizziness or fever.","Potassium 4.6 mmol/L"],
     [("condition","T2DM"),("symptom_type","dizziness"),("symptom_type","fever")]),
]


def fixtures():
    for i,(lang,effect,body,entities) in enumerate(CASES,21):
        lines = ["FICTIONAL SAMPLE" if lang!="ar" else "تقرير خيالي للاختبار فقط",*body]
        image = scan(lines,effect,i)
        labs = laboratory(lines[-1])
        assert len(labs)==1 and labs[0]["value"]
        yield dict(id=f"verify-{i}-{effect}",lang=lang,lines=lines,entities=entities,
                   labs=labs,image=image,pdf=False)


if __name__=="__main__":
    items = list(fixtures())
    manifest = [dict(**{k:v for k,v in item.items() if k!="image"},
                     pixel_sha256=hashlib.sha256(item["image"].tobytes()).hexdigest()) for item in items]
    (OUT/"verification-manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding="utf8")
    run(items,["original","production","no_deskew"],"verification")
