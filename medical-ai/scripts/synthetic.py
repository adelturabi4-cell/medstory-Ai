"""Regenerate the fictional annotation fixtures. No patient data."""
import json
from pathlib import Path

EXAMPLES = [
    ("en", "Lower back pain 7/10 for two days radiating to my left leg.",
     "back", "pain", "Lower back", "7/10", "for two days", "radiating to my left leg"),
    ("ar", "ألم شديد في أسفل الظهر منذ يومين يمتد إلى الساق اليسرى.",
     "الظهر", "ألم", "أسفل الظهر", "شديد", "منذ يومين", "يمتد إلى الساق اليسرى"),
    ("en", "Mild pain in my right knee for a week.", "knee", "pain", "right knee", "Mild", "for a week"),
    ("ar", "ألم في الركبة اليمنى بدرجة ٤/١٠ منذ أسبوع.", "الركبة", "ألم", "الركبة اليمنى", "٤/١٠", "منذ أسبوع"),
    ("en", "Tingling in the left hand for 3 hours.", "hand", "Tingling", "left hand", "", "for 3 hours"),
    ("ar", "تنميل في اليد اليسرى منذ ثلاث ساعات.", "اليد", "تنميل", "اليد اليسرى", "", "منذ ثلاث ساعات"),
    ("en", "Neck pain spreading to the shoulder.", "Neck", "pain", "Neck", "", "", "spreading to the shoulder"),
    ("ar", "ألم في الرقبة ينتشر إلى الكتف.", "الرقبة", "ألم", "الرقبة", "", "", "ينتشر إلى الكتف"),
    ("en", "Visit recorded."),
    ("ar", "موعد مراجعة."),
    ("en", "Possible numbness in my right arm.", "arm", "numbness", "right arm"),
    ("ar", "ربما يوجد خدر في الذراع الأيمن.", "الذراع", "خدر", "الذراع الأيمن"),
    ("en", "No chest pain.", "chest", "pain", "chest"),
    ("ar", "لا يوجد ألم في الصدر.", "الصدر", "ألم", "الصدر"),
    ("mixed", "ألم في الظهر 5/10 for two days.", "الظهر", "ألم", "الظهر", "5/10", "for two days"),
    ("en", "Severe pain in the left shoulder since yesterday radiates to the arm.",
     "shoulder", "pain", "left shoulder", "Severe", "since yesterday", "radiates to the arm"),
    ("ar", "ألم خفيف في الكتف الأيسر منذ أمس يمتد إلى الذراع.",
     "الكتف", "ألم", "الكتف الأيسر", "خفيف", "منذ أمس", "يمتد إلى الذراع"),
    ("en", "Headache for two hours.", "", "Headache", "", "", "for two hours"),
]
labels = ["body_region", "symptom_type", "location", "pain_severity", "duration", "spread"]
records = []
for i, (language, text, *values) in enumerate(EXAMPLES):
    spans = []
    for label, value in zip(labels, values):
        if value:
            start = text.index(value)
            spans.append(dict(label=label, start=start, end=start+len(value), text=value))
    records.append(dict(id=f"demo-{i}", group_id=f"fiction-{i}", source_id=f"source-{i}",
                        source_kind="patient" if i % 3 else "document", language=language,
                        text=text, spans=spans))
cases = [
    ("en", "2025-03-04 Brain MRI: possible cerebral infarction. Left arm weakness.",
     "ischemic_stroke", "cerebral infarction", "arm", "weakness", "Left arm"),
    ("ar", "اشتباه في سكتة دماغية إقفارية. ضعف في الذراع الأيسر.",
     "ischemic_stroke", "سكتة دماغية إقفارية", "الذراع", "ضعف", "الذراع الأيسر"),
    ("en", "No ischemic stroke on this report.", "ischemic_stroke", "ischemic stroke"),
    ("ar", "التقرير يذكر احتشاء دماغي.", "ischemic_stroke", "احتشاء دماغي"),
    ("en", "History of myocardial infarction. Chest pain 6/10 radiating to left arm.",
     "myocardial_infarction", "myocardial infarction", "Chest", "pain", "Chest", "6/10", "", "radiating to left arm"),
    ("ar", "لا يوجد احتشاء عضلة القلب. ألم في الصدر منذ ساعتين.",
     "myocardial_infarction", "احتشاء عضلة القلب", "الصدر", "ألم", "الصدر", "", "منذ ساعتين"),
    ("en", "2025-04-01 ECG reviewed. Heart attack ruled out.", "myocardial_infarction", "Heart attack"),
    ("ar", "نوبة قلبية سابقة.", "myocardial_infarction", "نوبة قلبية"),
    ("en", "Chronic kidney disease. Swelling in the ankles.", "ckd", "Chronic kidney disease",
     "ankles", "Swelling", "ankles"),
    ("ar", "مرض الكلى المزمن. تورم في القدمين.", "ckd", "مرض الكلى المزمن", "القدمين", "تورم", "القدمين"),
    ("en", "CKD review. eGFR 48 mL/min/1.73m².", "ckd", "CKD"),
    ("ar", "تاريخ عائلي من المرض الكلوي المزمن.", "ckd", "المرض الكلوي المزمن"),
    ("en", "Type 2 diabetes mellitus. Frequent urination for two weeks.", "t2d", "Type 2 diabetes mellitus",
     "", "Frequent urination", "", "", "for two weeks"),
    ("ar", "السكري من النوع الثاني. عطش منذ أسبوعين.", "t2d", "السكري من النوع الثاني",
     "", "عطش", "", "", "منذ أسبوعين"),
    ("en", "Family history of T2D. HbA1c 5.4%.", "t2d", "T2D"),
    ("ar", "مراجعة داء السكري من النوع الثاني.", "t2d", "داء السكري من النوع الثاني"),
]
for language, text, cid, term, *values in cases:
    start = text.index(term)
    spans = [dict(label="condition", text=term, condition_id=cid, start=start, end=start+len(term))]
    for label, value in zip(labels, values):
        if value:
            start = text.index(value)
            spans.append(dict(label=label, text=value, start=start, end=start+len(value)))
    i = len(records)
    records.append(dict(id=f"demo-{i}", group_id=f"fiction-{i}", source_id=f"source-{i}",
                        source_kind="document", language=language, text=text, spans=spans))
Path("data").mkdir(exist_ok=True)
for family, indices in enumerate([(0, 1, 14), (2, 3), (4, 5), (6, 7), (8, 9),
                                  (10, 11), (12, 13), (15, 16), (18, 19), (26, 27), (30, 31)]):
    for index in indices:
        records[index]["template_id"] = f"scenario-{family}"
Path("data/synthetic.json").write_text(
    json.dumps(dict(version="2", synthetic=True, records=records), indent=2, ensure_ascii=False) + "\n",
    encoding="utf-8")
