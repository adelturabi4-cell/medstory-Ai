"""Independent post-change engineering cases, sealed before their first inference."""
from pathlib import Path
import json
from .final_freeze import pdf,sha,TARGETS,CRITERIA

ROOT=Path("docs/audit/reliability/fresh")
CASES=[
 ("ar","native",["ملخص زيارة العيادة","التشخيص المؤكد داء السكري من النوع الثاني",
    "تشوش الرؤية منذ أسبوع","لا يوجد قيء","Glucose 132 mg/dL (74 - 108)"],
    [("condition","داء السكري من النوع الثاني","documented","t2d"),
     ("symptom_type","تشوش الرؤية","documented"),("duration","منذ أسبوع","documented",None,"تشوش الرؤية"),
     ("symptom_type","قيء","negated")],("Glucose","132","mg/dL",["74","108"],"glucose")),
 ("ar","native",["استشارة طبية","مرض الكلى المزمن موثق","تاريخ مرضي سابق لنوبة قلبية",
    "خدر في اليد اليسرى منذ ثلاث ساعات","Potassium 4.1 mmol/L (3.6 - 5.2)"],
    [("condition","مرض الكلى المزمن","documented","ckd"),("condition","نوبة قلبية","historical","myocardial_infarction"),
     ("symptom_type","خدر","documented"),("location","اليد اليسرى","documented",None,"خدر"),
     ("body_region","اليد","documented",None,"خدر"),("duration","منذ ثلاث ساعات","documented",None,"خدر")],
    ("Potassium","4.1","mmol/L",["3.6","5.2"],"potassium")),
 ("en","scan",["Observation log","Diagnosis: ischemic stroke.","Dizziness for a week.",
    "No vomiting.","Serum creatinine 1.17 mg/dL (0.65 - 1.25)"],
    [("condition","ischemic stroke","documented","ischemic_stroke"),("symptom_type","Dizziness","documented"),
     ("duration","for a week","documented",None,"Dizziness"),("symptom_type","vomiting","negated")],
    ("Serum creatinine","1.17","mg/dL",["0.65","1.25"],"creatinine")),
 ("en","native",["Laboratory worksheet","Specimen results","HbA1c 6.3 %"],
    [],("HbA1c","6.3","%",None,"hba1c"))
]

def main():
    ROOT.mkdir(parents=True,exist_ok=False)
    (ROOT/"reports").mkdir()
    records=[]
    for i,(lang,mode,body,mentions,lab) in enumerate(CASES,1):
        uid=f"FRESH-{i:02d}"
        lines=["تقرير خيالي للاختبار فقط" if lang=="ar" else "FICTIONAL - TEST ONLY",*body]
        source="\n".join(lines)
        entities=[]
        for label,word,status,*metadata in mentions:
            assert source.count(word)==1
            start=source.index(word)
            entities.append(dict(label=label,text=word,assertion=status,start=start,end=start+len(word),
                                 condition_id=metadata[0] if metadata else None,parent=metadata[1] if len(metadata)>1 else None))
        row=dict(zip(("name","value","unit","reference_interval","card"),lab,strict=True))
        assert all(x in body[-1] for x in (*lab[:3],*(lab[3] or [])))
        path=ROOT/"reports"/(uid+".pdf")
        pdf(path,lines,lang,mode)
        records.append(dict(id=uid,lang=lang,mode=mode,source=source,entities=entities,labs=[row],extra=[],sha256=sha(path)))
    reference=ROOT/"expected.json"
    reference.write_text(json.dumps(dict(records=records,targets=TARGETS,criteria=CRITERIA,fictional=True,
                                         clinical_review=False,training=False),indent=2,ensure_ascii=False),"utf8")
    (ROOT/"expected.sha256").write_text(sha(reference),"ascii")
    print(sha(reference))

if __name__=="__main__":
    main()
