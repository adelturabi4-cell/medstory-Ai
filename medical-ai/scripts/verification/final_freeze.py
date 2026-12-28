"""One-time independent fictional reference construction. No inference imports."""
import hashlib
import html
import json
from pathlib import Path
import pymupdf

ROOT = Path("docs/audit/final_evaluation")
# Each gold entity: exact source phrase, optional parent phrase, and assertion.
# Each lab: name, value, unit, optional low/high, educational card.
CASES = [
("en","native","Endocrine correspondence",[
 "2026-06-04",
 "Established type 2 diabetes mellitus.",
 "She describes thirst for six weeks and blurred vision since yesterday.",
 "No nausea. A myocardial infarction was ruled out.",
 "HbA1c 7.4 % (4.1 - 5.9)",
 "Follow up with your clinician."],
 [("t2d","type 2 diabetes mellitus"),("s","thirst"),("d","for six weeks","thirst"),
  ("s","blurred vision"),("d","since yesterday","blurred vision"),("s","nausea",None,"negated"),
  ("myocardial_infarction","myocardial infarction",None,"negated")],
 [("HbA1c","7.4","%","4.1","5.9","hba1c")]),
("en","scan","Renal clinic handover",[
 "Known chronic kidney disease",
 "Swelling of both ankles for a month.",
 "The patient denies vomiting.",
 "Serum creatinine 2.1 mg/dL (0.6 - 1.2)",
 "eGFR 39 mL/min/1.73 m2"],
 [("ckd","chronic kidney disease"),("s","Swelling"),("l","both ankles","Swelling"),
  ("b","ankles","Swelling"),("d","for a month","Swelling"),("s","vomiting",None,"negated")],
 [("Serum creatinine","2.1","mg/dL","0.6","1.2","creatinine"),("eGFR","39","mL/min/1.73 m2",None,None,"egfr")]),
("en","native","Cardiology discharge note",[
 "Final diagnosis: myocardial infarction.",
 "Severe chest pain radiating to the left arm for 30 minutes.",
 "Prior ischemic stroke is noted in the history.",
 "Troponin I 38 ng/L (0 - 16)"],
 [("myocardial_infarction","myocardial infarction"),("s","chest pain"),("p","Severe","chest pain"),
  ("l","chest","chest pain"),("b","chest","chest pain"),("r","radiating to the left arm","chest pain"),
  ("d","for 30 minutes","chest pain"),("ischemic_stroke","ischemic stroke",None,"historical")],
 [("Troponin I","38","ng/L","0","16","troponin")]),
("en","scan","Neurology observation sheet",[
 "Confirmed cerebral infarction.",
 "Numbness in the right hand for two hours.",
 "No headache. Possible chronic kidney disease.",
 "Glucose 116 mg/dL"],
 [("ischemic_stroke","cerebral infarction"),("s","Numbness"),("l","right hand","Numbness"),
  ("b","hand","Numbness"),("d","for two hours","Numbness"),("s","headache",None,"negated"),
  ("ckd","chronic kidney disease",None,"uncertain")],
 [("Glucose","116","mg/dL",None,None,"glucose")]),
("en","native","Joint service review",[
 "Active problems",
 "Chronic kidney disease and type 2 diabetes mellitus.",
 "Frequent urination for five weeks.",
 "Mild pain in the left knee for a day.",
 "Potassium 3.3 mmol/L (3.6 - 5.2)",
 "Review the recorded laboratory results with the treating clinician."],
 [("ckd","Chronic kidney disease"),("t2d","type 2 diabetes mellitus"),("s","Frequent urination"),
  ("d","for five weeks","Frequent urination"),("s","pain"),("p","Mild","pain"),
  ("l","left knee","pain"),("b","knee","pain"),("d","for a day","pain")],
 [("Potassium","3.3","mmol/L","3.6","5.2","potassium")]),
("en","scan","Biochemistry bench copy",[
 "Analyte      Result      Unit      Reference",
 "Fasting glucose 87 mg/dL (72 - 101)",
 "Potassium 4.2 mmol/L (3.6 - 5.0)",
 "Creatinine 0.95 mg/dL"],
 [],[("Fasting glucose","87","mg/dL","72","101","glucose"),("Potassium","4.2","mmol/L","3.6","5.0","potassium"),
     ("Creatinine","0.95","mg/dL",None,None,"creatinine")]),
("ar","native","رسالة من عيادة السكري",[
 "التشخيص الموثق هو داء السكري من النوع الثاني",
 "عطش منذ أسبوعين مع كثرة التبول",
 "لا يوجد غثيان",
 "HbA1c 6.9 % (4.2 - 5.7)"],
 [("t2d","داء السكري من النوع الثاني"),("s","عطش"),("d","منذ أسبوعين","عطش"),
  ("s","كثرة التبول"),("s","غثيان",None,"negated")],
 [("HbA1c","6.9","%","4.2","5.7","hba1c")]),
("ar","scan","مذكرة متابعة الكلى",[
 "تم توثيق مرض الكلى المزمن",
 "تورم في الساقين منذ شهر",
 "لا يوجد صداع",
 "Potassium 5.3 mmol/L (3.5 - 5.0)",
 "eGFR 51 mL/min/1.73 m2"],
 [("ckd","مرض الكلى المزمن"),("s","تورم"),("l","الساقين","تورم"),("b","الساقين","تورم"),
  ("d","منذ شهر","تورم"),("s","صداع",None,"negated")],
 [("Potassium","5.3","mmol/L","3.5","5.0","potassium"),("eGFR","51","mL/min/1.73 m2",None,None,"egfr")]),
("ar","native","تقرير وحدة القلب",[
 "التشخيص النهائي احتشاء عضلة القلب",
 "ألم شديد في الصدر منذ ساعتين",
 "لا يوجد ضيق التنفس",
 "Troponin I 29 ng/L (0 - 15)"],
 [("myocardial_infarction","احتشاء عضلة القلب"),("s","ألم"),("p","شديد","ألم"),
  ("l","الصدر","ألم"),("b","الصدر","ألم"),("d","منذ ساعتين","ألم"),("s","ضيق التنفس",None,"negated")],
 [("Troponin I","29","ng/L","0","15","troponin")]),
("ar","scan","ملخص مناوبة الأعصاب",[
 "سكتة دماغية إقفارية مؤكدة",
 "ضعف في الذراع الأيسر منذ يومين",
 "اشتباه باحتشاء عضلة القلب",
 "Glucose 94 mg/dL (75 - 110)"],
 [("ischemic_stroke","سكتة دماغية إقفارية"),("s","ضعف"),("l","الذراع الأيسر","ضعف"),
  ("b","الذراع","ضعف"),("d","منذ يومين","ضعف"),("myocardial_infarction","احتشاء عضلة القلب",None,"uncertain")],
 [("Glucose","94","mg/dL","75","110","glucose")]),
("ar","native","ملخص الأمراض المزمنة",[
 "مرض الكلى المزمن وداء السكري من النوع الثاني",
 "تاريخ مرضي سابق لاحتشاء دماغي",
 "تنميل في القدمين منذ خمسة أيام",
 "Serum creatinine 1.6 mg/dL (0.8 - 1.4)",
 "راجع نتائج المختبر المسجلة مع الطبيب المعالج"],
 [("ckd","مرض الكلى المزمن"),("t2d","داء السكري من النوع الثاني"),("ischemic_stroke","احتشاء دماغي",None,"historical"),
  ("s","تنميل"),("l","القدمين","تنميل"),("b","القدمين","تنميل"),("d","منذ خمسة أيام","تنميل")],
 [("Serum creatinine","1.6","mg/dL","0.8","1.4","creatinine")]),
("ar","scan","كشف نتائج المختبر",[
 "اسم الفحص والنتيجة والوحدة",
 "البوتاسيوم ٤٫٦ mmol/L",
 "Glucose 102 mg/dL (73 - 106)",
 "HbA1c 5.2 % (4.0 - 5.8)"],
 [],[("البوتاسيوم","٤٫٦","mmol/L",None,None,"potassium"),("Glucose","102","mg/dL","73","106","glucose"),
     ("HbA1c","5.2","%","4.0","5.8","hba1c")])
]
LABELS = dict(s="symptom_type",d="duration",b="body_region",l="location",p="pain_severity",r="spread")
TARGETS = dict(t2d=["pancreas","bloodstream","cells"],ckd=["kidneys","nephrons"],
               myocardial_infarction=["heart","coronary_arteries","myocardium"],
               ischemic_stroke=["brain","cerebral_arteries"],creatinine=["kidneys"],egfr=["kidneys"],
               troponin=["myocardium"],hba1c=["bloodstream"],glucose=["bloodstream"],potassium=["bloodstream"])
CRITERIA = [
 "One-to-one exact label, quoted span and condition ID on the original source, Unicode NFC and whitespace folding only. Count nested labels independently. Assertion scored separately on matches. Condition and symptom accuracy means exact per-report set with assertions, also report entity F1.",
 "Score lab names, values, units and reference intervals against all expected rows, including absent intervals. Require literal equality. Track unexpected rows. Character and word edit distance on whitespace-normalized source. Compare same checkpoint and parser on clean source and ingested text, separating ingestion-associated losses and model/parser misses.",
 "Simulate acceptance only for exact, supported matches including status, parent and lab fields, with no unresolved blocks. Check exact source anchors, accepted IDs, status, narration, measurements and evidence. Audit semantic anatomy against declared target lists. Count unsupported claims, concept omissions, language mixing and narrative issues separately; inspect wording, no clinical scoring.",
 "Report all failures, no retries with altered reports, no training. Include elapsed times, Qwen checks, fallback fraction, scene duration estimates. All data fictional, authored gold, no independent clinical review."
]
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def pdf(path,lines,lang,mode):
    with pymupdf.open() as doc:
        page=doc.new_page(width=740,height=100+len(lines)*55)
        for i,line in enumerate(lines):
            y=25+i*55
            if lang=="ar" and any("\u0600"<=ch<="\u06ff" for ch in line):
                room,_=page.insert_htmlbox(pymupdf.Rect(20,y,720,y+54),
                    '<div dir="rtl" lang="ar" style="font-size:21pt">'+html.escape(line)+'</div>')
                if room<0: raise ValueError(line)
            else:
                page.insert_text((30,y+23),line,fontsize=19,fontname="hebo" if i<2 else "helv")
        if mode=="native":
            doc.save(path,deflate=True)
        else:
            image=page.get_pixmap(matrix=pymupdf.Matrix(3,3),colorspace=pymupdf.csGRAY)
            with pymupdf.open() as scan:
                scan.new_page(width=page.rect.width,height=page.rect.height).insert_image(page.rect,pixmap=image)
                scan.save(path,deflate=True)

def build():
    ROOT.mkdir(exist_ok=False)
    (ROOT/"reports").mkdir()
    records=[]
    for i,(lang,mode,title,body,mentions,labs) in enumerate(CASES,1):
        uid=f"FINAL-{i:02d}"
        lines=["FICTIONAL - TEST ONLY" if lang=="en" else "تقرير خيالي للاختبار فقط",title,*body]
        source="\n".join(lines)
        entities=[]
        for code,quote,*rest in mentions:
            assert source.count(quote)==1,(uid,quote)
            start=source.index(quote)
            parent=rest[0] if rest else None
            entities.append(dict(label=LABELS.get(code,"condition"),text=quote,start=start,end=start+len(quote),
                condition_id=None if code in LABELS else code,parent=parent,assertion=rest[1] if len(rest)>1 else "documented"))
        rows=[]
        for name,value,unit,lo,hi,card in labs:
            assert any(all(x in line for x in (name,value,unit,lo,hi) if x) for line in body)
            rows.append(dict(name=name,value=value,unit=unit,reference_interval=[lo,hi] if lo else None,card=card))
        extra=[dict(label="event_date" if line.startswith("2026-") else "follow_up",text=line)
               for line in body if line.startswith(("2026-","Follow up","Review the","راجع"))]
        records.append(dict(id=uid,lang=lang,mode=mode,source=source,entities=entities,labs=rows,extra=extra))
    for record in records:
        path=ROOT/"reports"/(record["id"]+".pdf")
        pdf(path,record["source"].splitlines(),record["lang"],record["mode"])
        record["sha256"]=sha(path)
    reference=ROOT/"expected.json"
    reference.write_text(json.dumps(dict(criteria=CRITERIA,targets=TARGETS,records=records,fictional=True,
                            training=False,clinical_review=False),ensure_ascii=False,indent=2),"utf8")
    (ROOT/"expected.sha256").write_text(sha(reference),"ascii")
    print(sha(reference),len(records),sum(len(r["entities"]) for r in records),sum(len(r["labs"]) for r in records))

if __name__=="__main__":
    build()
