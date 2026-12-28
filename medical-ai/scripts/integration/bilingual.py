"""Fictional, author-annotated examples for review. No training or evaluation inputs."""
from collections import Counter
from pathlib import Path
import json

from medstory.schema import Config, Dataset, Record, Span, save_json
from medstory.data import Corpus, tokenizer_for
from medstory.conditions import condition_id
from medstory.clinical import assertion

# Explicit evidence, including separately annotated nested anatomy and spread.
EXAMPLES = [
    ("stroke", "en", "Ischemic stroke was documented. Weakness in the right hand for four hours.",
     "Ischemic stroke|Weakness|hand|right hand|||for four hours"),
    ("stroke", "ar", "تم توثيق السكتة الدماغية الإقفارية. ضعف في اليد اليمنى منذ أربع ساعات.",
     "السكتة الدماغية الإقفارية|ضعف|اليد|اليد اليمنى|||منذ أربع ساعات"),
    ("cardiac", "en", "Possible myocardial infarction. Severe pain in the chest radiating to the jaw.",
     "myocardial infarction|pain|chest|chest|severe|radiating to the jaw|"),
    ("cardiac", "ar", "اشتباه في احتشاء عضلة القلب. ألم شديد في الصدر يمتد إلى الفك.",
     "احتشاء عضلة القلب|ألم|الصدر|الصدر|شديد|يمتد إلى الفك|"),
    ("kidney", "en", "Her mother has chronic kidney disease. The patient denies ankle swelling.",
     "chronic kidney disease|swelling|ankle|ankle|||"),
    ("kidney", "ar", "الأم لديها مرض الكلى المزمن. المريضة تنفي تورم الكاحل.",
     "مرض الكلى المزمن|تورم|الكاحل|الكاحل|||"),
    ("diabetes", "en", "Known type 2 diabetes. Mild pain in the left foot for six months.",
     "type 2 diabetes|pain|foot|left foot|Mild||for six months"),
    ("diabetes", "ar", "تشخيص داء السكري من النوع الثاني. ألم خفيف في القدم اليسرى منذ ستة أشهر.",
     "داء السكري من النوع الثاني|ألم|القدم|القدم اليسرى|خفيف||منذ ستة أشهر"),
    ("pal1", "ar", "ما عندي وجع بالصدر، بس عندي دوخة من مبارح.",
     "|وجع,دوخة|بالصدر|بالصدر|||من مبارح"),
    ("pal2", "ar", "وجع بالكتف اليسار من يومين، شدته ٤/١٠.",
     "|وجع|بالكتف|بالكتف اليسار|٤/١٠||من يومين"),
    ("pal3", "ar", "عندي تنميل في إيدي الشمال من الصبح.",
     "|تنميل|إيدي|إيدي الشمال|||من الصبح"),
    ("pal4", "ar", "يمكن نوبة قلبية. وجع بالصدر وبمتد للفك.",
     "نوبة قلبية|وجع|بالصدر|بالصدر||وبمتد للفك|"),
    ("mix1", "mixed", "تشخيص CKD موثق. تورم في القدمين for six days.",
     "CKD|تورم|القدمين|القدمين|||for six days"),
    ("mix2", "mixed", "No T2DM. ألم في الذراع الأيسر rated 2/10.",
     "T2DM|ألم|الذراع|الذراع الأيسر|2/10||"),
    ("mix3", "mixed", "تاريخ مرضي سابق: cerebral infarction. No weakness.",
     "cerebral infarction|weakness|||||"),
    ("mix4", "mixed", "لا يوجد heart attack. Patient reports fatigue لمدة أسبوعين.",
     "heart attack|fatigue|||||لمدة أسبوعين"),
    ("control1", "ar", "تم استلام الملف وإرساله إلى الأرشيف.", "||||||"),
    ("control2", "en", "Appointment moved to Tuesday. Please bring the original copy.", "||||||"),
    ("control3", "mixed", "رقم الملف 231. Copy for records only.", "||||||"),
    ("control4", "ar", "بدي أغير موعد الزيارة لبكرا.", "||||||"),
]
ORDER = ("condition","symptom_type","body_region","location","pain_severity","spread","duration")


def build():
    records, notes = [], {}
    for index,(group,lang,text,annotations) in enumerate(EXAMPLES):
        uid = f"review-{index+1:02d}"
        spans = []
        for label,field in zip(ORDER,annotations.split("|"),strict=True):
            for quote in filter(None,field.split(",")):
                start = text.casefold().index(quote.casefold())
                value = text[start:start+len(quote)]
                assert text.casefold().count(quote.casefold())==1
                spans.append(Span(label=label,text=value,start=start,end=start+len(value),
                                  condition_id=condition_id(value) if label=="condition" else None))
        records.append(Record(id=uid,group_id=group,source_id=uid,source_kind="document",
                              text=text,language=lang,spans=spans))
        notes[uid] = dict(origin="synthetic",review="pending_human_review",dialect="Palestinian"
                          if group.startswith("pal") or group=="control4" else None,
                          paired_rendering=group in ("stroke","cardiac","kidney","diabetes"),
                          suggestions=[dict(text=s.text,assertion=assertion(text,s.start,s.end,s.label))
                                       for s in spans if s.label in ("condition","symptom_type")])
    data = Dataset(version="2",synthetic=True,records=records)
    folder = Path("runs/weak-02/best")
    config = Config.model_validate(json.loads((folder/"experiment.json").read_bytes())["config"])
    Corpus(records,tokenizer_for(str(folder)),config)
    print(Counter(s.label for r in records for s in r.spans))
    Path("data/review").mkdir(exist_ok=True)
    save_json("data/review/bilingual.json",data.model_dump())
    save_json("data/review/bilingual-provenance.json",notes)


if __name__=="__main__":
    build()
