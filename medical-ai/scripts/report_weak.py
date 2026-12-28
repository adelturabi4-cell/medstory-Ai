"""Summarize measured weak-label agreement and draw loss curves."""
from collections import Counter, defaultdict
import argparse
import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont


def read(path):
    return json.loads(path.read_bytes())


def plot(history, path):
    image = Image.new("RGB",(1200,560),"white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype("arial.ttf",18)
    title = ImageFont.truetype("arialbd.ttf",23)
    draw.text((35,22),"MedStory AI  |  English weak-supervision experiment",fill="#18324b",font=title)
    for x,name,fields in [(95,"Weighted loss",["train_loss","validation_loss"]),
                          (675,"Validation agreement",["f1","raw_f1","macro_f1"])]:
        draw.text((x,78),name,font=title,fill="#18324b")
        ymax = 1. if name=="Validation agreement" else max(r[f] for r in history for f in fields)*1.08
        for i in range(6):
            y = 385-i*50
            draw.line((x,y,x+435,y),fill="#d8e2ea")
            draw.text((x-10,y),f"{ymax*i/5:.3f}",font=font,fill="#42576b",anchor="rm")
        for i,row in enumerate(history):
            draw.text((x+435*i/max(1,len(history)-1),410),str(row["epoch"]),font=font,fill="#42576b",anchor="mm")
        for idx,field in enumerate(fields):
            color = ["#00776b","#b34816","#3852a3"][idx]
            pts = [(x+435*i/max(1,len(history)-1),385-250*row[field]/ymax)
                   for i,row in enumerate(history)]
            draw.line(pts,fill=color,width=4)
            for xx,yy in pts:
                draw.ellipse((xx-5,yy-5,xx+5,yy+5),fill=color)
            draw.text((x,448+idx*27),field.replace("_"," ").title(),font=font,fill=color)
        draw.text((x+220,430),"Epoch",font=font,fill="#42576b",anchor="mm")
    image.save(path)


def report(run):
    history = read(run/"history.json")
    plot(history,run/"curves.png")
    best = read(run/"best.json")
    test = read(run/"test.json")
    audit = read(run/"audit.json")
    smoke = read(run/"smoke.json")
    groups = defaultdict(list)
    for line in (run/"errors.jsonl").read_text(encoding="utf8").splitlines():
        e = json.loads(line)
        groups[e["record_id"],e["label"]].append(e)
    overlaps = Counter()
    for entries in groups.values():
        for e in entries:
            if any(e["kind"]!=a["kind"] and e["start"]<a["end"] and a["start"]<e["end"] for a in entries):
                overlaps[e["kind"]]+=1
    lines = ["# MedStory AI · weak-supervision experiment",
             "", "English-only agreement with incomplete candidate annotations. There is no independently reviewed clinical test set. "
             "The held-out test was evaluated after validation-based checkpoint selection.",
             "",f"Run {run} · best epoch {best['epoch']} · {len(history)} completed epochs.",
             f"Training records {audit['source_counts']} · excluded records {len(audit['excluded_records'])} · "
             f"removed partial numeric spans {len(audit['removed_spans'])}.",
             f"Smoke test {smoke['records']} records, five updates, checkpoint reload passed, peak {smoke['peak_bytes']:,} bytes.",
             "", "## Training history", "",
             "|Epoch|Train loss|Validation loss|Precision|Recall|Micro F1|Macro F1|Raw micro F1|Seconds|",
             "|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for row in history:
        fields = ["train_loss","validation_loss","precision","recall","f1","macro_f1","raw_f1","seconds"]
        lines.append("|"+str(row["epoch"])+"|"+"|".join(f"{row[k]:.5f}" for k in fields)+"|")
    lines.extend(["","[Loss and validation curves](curves.png)","","## Held-out agreement","",
                  "|View|Gold|Predicted|Correct|Precision|Recall|Micro F1|Macro F1|",
                  "|---|---:|---:|---:|---:|---:|---:|---:|"])
    for name,view in [("All",test),("PMC automatic",test["pmc_automatic"]),("CADEC source",test["cadec_source"])]:
        for mode in ("raw","constrained"):
            m = view[mode]["micro"]
            lines.append(f"|{name} {mode}|{m['support']}|{m['predicted']}|{m['correct']}|"
                         f"{m['precision']:.4f}|{m['recall']:.4f}|{m['f1']:.4f}|{view[mode]['macro']['f1']:.4f}|")
    lines.extend(["", "Macro F1 averages labels with support or predictions. CADEC has source labels for two heads only.",
                  "", "|Category|Gold|Raw F1|Constrained precision|Recall|F1|FP|FN|",
                  "|---|---:|---:|---:|---:|---:|---:|---:|"])
    for section in ("labels","conditions"):
        for name,m in test["constrained"][section].items():
            raw = test["raw"][section][name]
            lines.append(f"|{name}|{m['support']}|{raw['f1']:.4f}|{m['precision']:.4f}|"
                         f"{m['recall']:.4f}|{m['f1']:.4f}|{m['predicted']-m['correct']}|{m['support']-m['correct']}|")
    lines.extend(["","## Errors and next iteration","",
                  f"Constrained FP with a same-label overlapping reference span {overlaps['FP']}. "
                  f"Constrained FN with an overlapping prediction {overlaps['FN']}. "
                  "These counts indicate possible boundary errors. Other disagreements include missing annotations and wrong classifications.",
                  f"Decoder exclusions {test['rejected']}.",
                  "Raw condition metrics by ID count only identifiable aliases. The raw condition head also emits unmatched candidates, counted in the label totals.",
                  "Review the largest disagreement categories and manually adjudicate a fresh, independent bilingual set before claiming generalization. "
                  "Collect more explicit spread and severity examples. Check whether context windows and weak background weights suppress rare labels. "
                  "Keep the current test IDs locked and use validation for future decisions.",
                  "", "## Reproduction","",
                  "From the workspace root with the pinned dataset and encoder, use a fresh output directory.",
                  "", "    .\\.venv\\Scripts\\python.exe -m scripts.train_weak --output runs/weak-repeat",
                  "    .\\.venv\\Scripts\\python.exe -m scripts.report_weak --run runs/weak-repeat",
                  "", "The experiment uses BF16, AdamW, two trainable encoder blocks, gradient clipping at 1.0, "
                  "a 16-window microbatch with accumulation to 32 windows, and a five-epoch cap with patience two. "
                  "The training-only B/I weights use a capped fourth-root frequency correction. "
                  "PMC and CADEC use separate background weights. Five unannotated CADEC heads are masked. "
                  "The best checkpoint is under best/ and epoch checkpoints include optimizer state. "
                  "Experimental files use separate metadata and have no production readiness pointer.",
                  "", "[Full metrics](test.json) · [Disagreements](errors.jsonl) · [Audit](audit.json) · [Weights](weights.json)"])
    (run/"REPORT.md").write_text("\n".join(lines)+"\n",encoding="utf8")
    print("\n".join(lines[:48]))


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run",type=Path,default=Path("runs/weak-02"))
    report(parser.parse_args().run)
