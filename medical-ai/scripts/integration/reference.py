"""Pre-inference reference annotations, authored from the written fictional scenarios."""
from pathlib import Path
import hashlib
import json
from medstory.schema import Record, save_json

ROOT = Path("data/integration")
# Keys are local shorthand for the seven labels and separate laboratory/imaging evidence.
LABELS = dict(c="condition",s="symptom_type",r="body_region",l="location",
              d="duration",p="pain_severity",x="spread")
CONDITIONS = ["ischemic_stroke","myocardial_infarction","ckd","t2d"]
EXPECTED = [
    dict(c="Ischemic stroke",s="Weakness",r="arm",l="left arm",d="for two days",brain_imaging="Brain MRI"),
    dict(c="cerebral infarction",s="slurred speech",brain_imaging="Brain CT"),
    dict(c="Myocardial infarction",s="pain",r="Chest|arm",l="Chest|left arm",p="8/10",
         x="radiating to the left arm",troponin="Troponin I 23 ng/L"),
    dict(c="heart attack",s="pain",p="Mild",r="shoulder",l="right shoulder",ecg="ECG"),
    dict(c="Chronic kidney disease",s="Swelling",r="feet",l="both feet",d="for three weeks",creatinine="Creatinine 1.8 mg/dL"),
    dict(c="CKD",s="fatigue",egfr="eGFR 49 mL/min/1.73m²"),
    dict(c="Type 2 diabetes mellitus",s="Frequent urination",d="for a month",hba1c="HbA1c 7.2%"),
    dict(c="T2D",s="thirst",glucose="Fasting glucose 111 mg/dL"),
    dict(creatinine="Serum creatinine 0.9 mg/dL",hba1c="HbA1c 5.6%",glucose="Fasting glucose 94 mg/dL"),
    dict(troponin="Troponin T 12 ng/L",hdl="HDL cholesterol 48 mg/dL",hemoglobin="Hemoglobin 13.5 g/dL"),
    dict(c="احتشاء دماغي",s="ضعف",r="الذراع",l="الذراع الأيسر",d="منذ يومين"),
    dict(c="سكتة دماغية إقفارية",s="خدر",r="الوجه",l="الوجه"),
    dict(c="احتشاء عضلة القلب",s="ألم",p="شديد",r="الصدر|الذراع",l="الصدر|الذراع",x="يمتد إلى الذراع"),
    dict(c="نوبة قلبية",s="ألم",p="خفيف",r="الكتف",l="الكتف"),
    dict(c="مرض الكلى المزمن",s="تورم",r="القدمين",l="القدمين",d="منذ أسبوع"),
    dict(c="مرض كلوي مزمن",s="تعب"),
    dict(c="السكري من النوع الثاني",s="عطش",d="منذ شهر"),
    dict(c="داء السكري من النوع الثاني",s="تنميل"),
    dict(glucose="سكر الدم ١١٢ mg/dL",hba1c="السكر التراكمي ٦٪"),
    dict(urine_creatinine="كرياتينين البول ٣٠ mg/dL",hemoglobin="الهيموغلوبين ١٣ g/dL"),
]
FLAGS = {2:{"c":"uncertainty","s":"negation"},4:{"c":"negation"},6:{"c":"uncertainty","s":"negation"},
         8:{"c":"family","s":"negation"},11:{"c":"uncertainty"},12:{"c":"negation","s":"negation"},
         14:{"c":"negation"},16:{"c":"uncertainty","s":"negation"},18:{"c":"family","s":"negation"}}


def build():
    manifest = json.loads((ROOT/"manifest.json").read_bytes())
    result = []
    for i,(case,expected) in enumerate(zip(manifest,EXPECTED,strict=True),1):
        text = "\n".join(line for page in case["pages"] for line in page)
        spans, observations = [],[]
        for key,values in expected.items():
            for phrase in values.split("|"):
                assert text.count(phrase)==1
                start = text.index(phrase)
                item = dict(start=start,end=start+len(phrase),text=phrase)
                if key in LABELS:
                    item["label"] = LABELS[key]
                    if key=="c":
                        item["condition_id"] = CONDITIONS[((i-1)%10)//2]
                    spans.append(item)
                else:
                    observations.append(dict(item,kind=key))
        row = Record(id=case["id"],group_id=case["id"],source_id=case["id"],
                     source_kind="document",language=case["language"],text=text,spans=spans)
        result.append(dict(record=row.model_dump(exclude_none=True),observations=observations,
                           flags={LABELS[k]:v+"_in_context" for k,v in FLAGS.get(i,{}).items()},
                           pdf_sha256=hashlib.sha256((ROOT/"reports"/case["file"]).read_bytes()).hexdigest()))
    save_json(ROOT/"reference.json",result)
    print("Reference",len(result),sum(len(r["record"]["spans"]) for r in result),
          sum(len(r["observations"]) for r in result))


if __name__=="__main__":
    build()
