"""Render frozen fictional test results without running inference."""
import base64
import json
from pathlib import Path
import pymupdf
from .final_run import ROOT,load,scores

NOTES=[
 "The diabetes mention was found but marked unknown. Both plans leave it out. The story groups nausea and a ruled-out infarction in one negative sentence. Qwen starts with a date and separates those findings.",
 "Both retain swollen ankles, duration, absent vomiting and both labs. The story spells out the filtration unit. Qwen omits the long-term nature of kidney disease in both languages.",
 "Both preserve spread to the left arm and distinguish prior stroke from current infarction. The story repeats chest in both languages and lowercases the I in troponin. Qwen gives separate severity, location and spread labels.",
 "Both preserve the stroke, hand numbness and absent headache. The possible kidney condition stays out. Qwen’s English mechanism drops the explicit clot example. Arabic retains it.",
 "Both active conditions were marked unknown. The plans describe symptoms, potassium and follow-up but miss the clinical context. The story reads more smoothly than Qwen’s separate fields.",
 "Both present three lab results without inferring disease. Both correctly omit a creatinine comparison. The story reads units aloud and Qwen uses abbreviations.",
 "The readable Arabic text was corrupted in the native PDF text layer. Both plans cover HbA1c alone. Neither conveys diabetes, thirst, frequent urination or negated nausea.",
 "The heading yielded two unlinked kidney annotations. Both plans retain kidney disease, leg swelling, absent headache and both labs. Qwen omits the long-term aspect in both languages.",
 "The native text layer lost the infarction, pain details and absent shortness of breath. Both plans cover troponin alone. The story reads the unit aloud but leaves the subtype letter unexpanded.",
 "Both retain the stroke and left arm weakness. The suspected infarction was missed even on clean text. Neither presents it as confirmed. The English Qwen mechanism omits the clot example.",
 "Native extraction lost both active conditions, historical infarction, foot tingling and follow-up. Both plans cover creatinine alone. The original Arabic report is substantially more informative.",
 "OCR removed the decimal separator from potassium. Simulated review withheld the mismatched value. Both plans retain glucose and HbA1c without inventing a diagnosis."
]

def percent(n,d):
    return f"{100*n/d:.2f}%" if d else "—"

def summary(rows,kind="all",stage="extraction"):
    data=[x[stage]["counts"][kind] for x in rows]
    values=scores([sum(x[k] for x in data) for k in ("tp","expected","predicted")])
    values.update(assertions_correct=sum(x["assertions_correct"] for x in data),
                  exact_sets=sum(x["exact_set"] for x in data),reports=len(rows))
    return values

def table_row(name,m):
    t,g,p=m["tp"],m["expected"],m["predicted"]
    return f"| {name} | {t}/{g} | {p} | {percent(t,p)} | {percent(t,g)} | {percent(2*t,g+p)} |"

def stats(rows):
    labs=[x for r in rows for x in r["extraction"]["labs"]]
    checks=[c for r in rows for c in r["qwen_checks"]]
    return dict(entities=summary(rows),conditions=summary(rows,"condition"),symptoms=summary(rows,"symptom_type"),
        clean=summary(rows,stage="control"),labs=dict(total=len(labs),**{k:sum(x["checks"][k] for x in labs) for k in labs[0]["checks"]}),
        text={k:sum(r["text_errors"][k] for r in rows) for k in ("char_edits","chars","word_edits","words")},
        accepted=sum(len(x["verified"]["facts"]) for x in rows),
        qwen_calls=len(checks),fallback=sum(c["result"]=="template_fallback" for c in checks),
        qwen_seconds=round(sum(c["latency_ms"] for c in checks)/1000,3),
        times={k:round(sum(x["times"][k] for x in rows),3) for k in rows[0]["times"]},
        modes={mode:dict(scenes=sum(x["checks"][mode]["scenes"] for x in rows),
            seconds=sum(x["checks"][mode]["seconds"] for x in rows),
            covered=sum(len(x["checks"][mode]["covered"]) for x in rows),
            issues=sum(len(x["checks"][mode]["issues"]) for x in rows),
            target_scenes=sum(bool(s["anatomical_targets"]) for x in rows for s in x["plans"][mode]["scenes"]))
            for mode in ("template","qwen")})

def describe(entity):
    if entity.get("measurement") or entity.get("value"):
        lab=entity.get("measurement") or entity
        interval="–".join(lab["reference_interval"] or []) or "no interval"
        return f'{lab["name"]} {lab["value"]} {lab["unit"]} ({interval})'
    return " · ".join(x for x in (entity["label"],entity["text"],entity.get("assertion"),entity.get("parent")) if x)

def detail(r):
    ref=r["expected"]
    uid=r["id"]
    ex=r["extraction"]
    text=r["text_errors"]
    accepted={x["fact_id"] for x in r["verified"]["facts"]}
    withheld={x["fact_id"]:x["reason"] for x in r["skipped"]}
    lines=[f"# {uid} · {ref['lang'].upper()} · {ref['mode']}","",
        "Fictional report. Simulated review only. No clinical validation.","",
        f"[Original PDF]({uid}.pdf) · [Template JSON](../video_plans/{uid}-template.json) · [Qwen JSON](../video_plans/{uid}-qwen.json)","",
        "## Source","",ref["source"].replace("\n","  \n"),"",
        "## Ingested text","",r["page"]["text"].replace("\n","  \n"),"",
        f"Text path {text['method']} · {text['char_edits']} character edits · {text['word_edits']} word edits.","",
        "## Expected facts",""]
    lines.extend("- "+describe(x) for x in ref["entities"]+ref["labs"]+ref["extra"])
    lines.extend(["","## Extracted candidates and review",""])
    for c in r["candidates"]:
        fid=c["fact_id"]
        src=c["source"]
        decision="accepted" if fid in accepted else withheld[fid]
        parent=" · linked to "+c["symptom_id"] if c["symptom_id"] else ""
        lines.append(f"- {fid} · {describe(c)}{parent} · p. {src['page']} [{src['start']}, {src['end']}) · {decision}")
    lines.extend(["","## Differences",""])
    for x in ex["missing"]:lines.append("- Missing "+describe(x))
    for x in ex["unexpected"]:lines.append("- Extra "+describe(x))
    for x in ex["assertion_errors"]:lines.append("- Assertion "+describe(x["expected"])+" → "+x["actual"]["assertion"])
    for x in ex["labs"]:
        if not x["checks"]["exact"]:lines.append("- Lab "+describe(x["expected"])+" → "+(describe(x["actual"]) if x["actual"] else "missing"))
    r["missing_extra"]=[x for x in ref["extra"] if not any(c["label"]==x["label"] and c["text"]==x["text"] for c in r["candidates"])]
    for x in r["missing_extra"]:lines.append("- Missing "+describe(x))
    lines.extend(["",r["editorial"],"","## Medical understanding","",r["understanding"]["summary"]["en"],"",r["understanding"]["summary"]["ar"],""])
    for mode,name in (("template","Deterministic storytelling"),("qwen","Qwen Constrained")):
        plan=r["plans"][mode]
        check=r["checks"][mode]
        lines.extend([f"## {name} · {check['scenes']} scenes · {check['seconds']} s estimated","",
                      "Missing accepted IDs in scene metadata — "+(", ".join(check["missing_ids"]) or "none"),""])
        for scene in plan["scenes"]:
            refs=[f"{v['source_id']} p. {v['page']} [{v['start']}, {v['end']})" for v in scene["source_references"]]
            lines.extend([f"### {scene['scene_id']} · {scene['title']['en']} · {scene['duration_seconds']} s","",
                          scene["narration_en"],"",scene["narration_ar"],"",
                          "Display — "+scene["on_screen_text"]["en"]+" / "+scene["on_screen_text"]["ar"],"",
                          "Targets — "+(", ".join(scene["anatomical_targets"]) or "none")+" · "+scene["camera_instructions"]+" · "+scene["animation_instructions"],"",
                          "Facts — "+(", ".join(scene["patient_fact_ids"]) or "none")+" · Evidence — "+(", ".join(scene["medical_evidence_ids"]) or "none"),"",
                          "Sources — "+(" · ".join(refs) or "general education only"),""])
        for card in plan["evidence"]:
            lines.append(f"- [{card['id']} · {card['publisher']}]({card['url']})")
        lines.append("")
    (ROOT/"reports"/(uid+".md")).write_text("\n".join(lines),"utf8")

def publish(data):
    html=Path("medstory/demo.html")
    text=html.read_text("utf8")
    images={}
    for row in data["reports"]:
        uid=row["id"]
        with pymupdf.open(ROOT/"reports"/(uid+".pdf")) as doc:
            images[uid]=base64.b64encode(doc[0].get_pixmap().tobytes("png")).decode("ascii")
    archive=json.dumps(dict(reports=data["reports"],images=images),ensure_ascii=False,separators=(",",":")).replace("<","\\u003c")
    marker='<script id="final-evaluation" type="application/json">'
    if marker in text:
        a=text.index(marker)
        b=text.index('</script>',a)+len('</script>')
        text=text[:a]+text[b:]
    if 'href="?evaluation"' not in text:
        text=text.replace('<p><a href="?acceptance"', '<p><a href="?evaluation">Inspect 12 unseen fictional reports</a></p>\n<p><a href="?acceptance"',1)
    js=Path("scripts/verification/final_preview.js").read_text("utf8")
    if "function showEvaluation()" not in text:
        text=text.replace("</script>\n</body>",js+"\n</script>\n</body>")
    assert "function showEvaluation()" in text
    text=text.replace("<script>",marker+archive+"</script>\n<script>",1)
    html.write_text(text,"utf8")

def main():
    ref=load()
    data=json.loads((ROOT/"results.json").read_text("utf8"))
    neural=json.loads((ROOT/"neural.json").read_text("utf8"))
    rows=data["reports"]
    assert len(rows)==len(NOTES)==12
    for r,record,note in zip(rows,ref["records"],NOTES,strict=True):
        assert r["expected"]==record and not r["failures"]
        r["editorial"]=note
        r["checkpoint_only"]=neural["records"][r["id"]]
        detail(r)
    groups={"All":rows,"English":rows[:6],"Arabic":rows[6:],"Native":[r for r in rows if r["expected"]["mode"]=="native"],
            "Scanned":[r for r in rows if r["expected"]["mode"]=="scan"]}
    data["aggregate"]={k:stats(v) for k,v in groups.items()}
    data["diagnostics"]={k:v for k,v in neural.items() if k!="records"}
    agg=data["aggregate"]["All"]
    lines=["# Final unseen report evaluation","",
        "**Decision — require source review before publishing a patient-specific video.** Both modes generated bilingual plans for all 12 reports. Three Arabic native PDFs lost their clinical narrative. A scan lost a decimal separator. The simulated reviewer withheld the incorrect value.","",
        "Fictional engineering evaluation. The same author wrote the reports and reference annotations. No independent clinical validation, training or production review decisions.","",
        "## Read the complete results","",
        "Choose a report for original text, expected and extracted facts, every error, full bilingual narration, scene instructions and source anchors. Open the [read-only preview](http://127.0.0.1:8012/?evaluation) or the [complete JSON](audit/final_evaluation/results.json).","",
        "| Report | Source | Entity hits | Accepted | Story scenes / s | Qwen scenes / s | Qwen wall s | Total s |",
        "|---|---|---:|---:|---:|---:|---:|---:|"]
    for r in rows:
        uid=r["id"]
        m=r["extraction"]["counts"]["all"]
        c=r["checks"]
        lines.append(f"| [{uid}](audit/final_evaluation/reports/{uid}.md) | {r['expected']['lang']} {r['expected']['mode']} · [PDF](audit/final_evaluation/reports/{uid}.pdf) | {m['tp']}/{m['expected']} | {len(r['verified']['facts'])} | {c['template']['scenes']} / {c['template']['seconds']} | {c['qwen']['scenes']} / {c['qwen']['seconds']} | {r['times']['experimental-explanations']:.3f} | {r['times']['total']:.3f} |")
    lines.extend(["","## Extraction","",
        "The experimental API combines neural proposals with literal rules. Entity scoring counts exact labeled phrases with expected condition ID. Assertions are scored separately. A dash means an undefined denominator. Empty reports count toward exact-set accuracy.","",
        "| Scope | Hits / gold | Predicted | Precision | Recall | F1 |","|---|---:|---:|---:|---:|---:|"])
    for name,v in data["aggregate"].items():lines.append(table_row(name,v["entities"]))
    for kind in ("condition","symptom_type","duration","location","body_region","pain_severity","spread"):
        lines.append(table_row(kind,summary(rows,kind)))
    for name,v in groups.items():lines.append(table_row(name+" · clean transcription",summary(v,stage="control")))
    for name,v in groups.items():
        for stage in ("ingested","clean"):
            metrics=[r["checkpoint_only"][stage]["decoded_score"] for r in v]
            metric=scores([sum(m[k] for m in metrics) for k in ("tp","expected","predicted")])
            lines.append(table_row(name+" · checkpoint only · "+stage,metric))
    lines.extend(["","The checkpoint-only decoder returned no Arabic entities even on clean transcription. Arabic hits in the integrated system came from rules. Raw and decoded hit counts were identical on this set. See [neural traces](audit/final_evaluation/neural.json).","",
        "| Scope | Exact conditions | Exact symptoms | Correct assertions / matched | Lab values / rows | Units / rows | Ranges / rows | Exact rows |",
        "|---|---:|---:|---:|---:|---:|---:|---:|"])
    for name,v in data["aggregate"].items():
        lab=v["labs"];e=v["entities"];n=lab["total"]
        lines.append(f"| {name} | {v['conditions']['exact_sets']}/{e['reports']} | {v['symptoms']['exact_sets']}/{e['reports']} | {e['assertions_correct']}/{e['tp']} | {lab['value']}/{n} | {lab['unit']}/{n} | {lab['reference_interval']}/{n} | {lab['exact']}/{n} |")
    lines.extend(["","Exact condition and symptom sets include assertion status, including correctly empty sets. The lab denominator includes missing intervals. All 18 names matched and there were no extra lab rows.","",
        "## Ingestion versus extraction","",
        "| Path | Character edits | CER | Word edits | WER |","|---|---:|---:|---:|---:|"])
    for name,v in data["aggregate"].items():
        t=v["text"]
        lines.append(f"| {name} | {t['char_edits']}/{t['chars']} | {percent(t['char_edits'],t['chars'])} | {t['word_edits']}/{t['words']} | {percent(t['word_edits'],t['words'])} |")
    lines.extend(["","Whitespace-folded Levenshtein distance against authored text. Native PDFs bypassed OCR. The native Arabic PDFs displayed correctly, but extracted Unicode contained presentation forms and corrupt glyphs. This result is specific to these generated PDFs and the native reader combination.","",
        "- The three native Arabic PDFs lost 19 expected entity spans. Clean input recovered 17. The two remaining misses in FINAL-11 were a shorter diabetes alias and an unrecognized prefixed historical infarction. The Arabic follow-up also disappeared from native text.",
        "- FINAL-10 missed the suspected infarction even on clean input. The attached Arabic prefix is a possible boundary issue. Two heart-site candidates were unsupported as separate findings.",
        "- FINAL-01 and FINAL-05 had three documented conditions returned as unknown. Their extraction matched the names but their assertions prevented acceptance.",
        "- FINAL-03 produced two additional anatomical spans inside the spread phrase. These were scored as extras against the authored labels. FINAL-08 produced two extra kidney-site spans in the heading.",
        "- FINAL-12 read ٤٫٦ as ٤٦. OCR evidence flagged numeric disagreement. The simulated reviewer withheld the value and clean transcription recovered it. No correction was made.","",
        "## Storytelling and Qwen","",
        "| Mode | Accepted IDs referenced | Scenes | Estimated seconds | Targeted scenes | Metadata issues |","|---|---:|---:|---:|---:|---:|"])
    for name,m in agg["modes"].items():
        lines.append(f"| {name} | {m['covered']}/{agg['accepted']} | {m['scenes']} | {m['seconds']} | {m['target_scenes']} | {m['issues']} |")
    lines.extend(["","The story preserves every accepted ID. Qwen’s constrained route uses the original planner and loses six nested anatomy IDs, although their locations remain in narration. Both retain all expected evidence IDs for accepted facts. Semantic targets matched the frozen lists. This checks identifiers, not rendered meshes or animation quality.","",
        "No unsupported diagnosis, treatment, cause, invented value or other hallucination was identified in the final bilingual scenes during this engineering review. This finding applies to the delivered outputs. The review used source and evidence checks plus a reading of the text. There was no independent clinical review or audio playback.","",
        "The deterministic story is easier to follow. It introduces the report, groups related symptoms and spells out common units. Its closing can be generic and some phrases repeat. Qwen retains chart labels and abbreviations, and its shorter kidney and stroke explanations omit details. In both modes personalization is limited to accepted facts. Missing clinical context can leave a lab-only story even when the PDF contains a diagnosis.","",
        f"Qwen completed {agg['qwen_calls']} scene-language calls with {agg['fallback']} fallbacks. Total call time was {agg['qwen_seconds']:.3f} s. Endpoint wall time was {agg['times']['experimental-explanations']:.3f} s. The measured run took {data['elapsed']:.3f} s including initialization, with {agg['times']['total']:.3f} s summed per report. Times include the clean-input control. The separate checkpoint diagnostic took {neural['seconds']} s. Video durations are estimates.","",
        "## Per-report editorial notes",""])
    lines.extend(f"- **{r['id']}** {r['editorial']}" for r in rows)
    lines.extend(["","## Reproduction and limits","",
        f"Reference SHA-256 {data['seal']}. The [frozen reference](audit/final_evaluation/expected.json) contains PDF hashes, source annotations, criteria and target lists. The evaluator verifies the seal before and after inference. No exact full-text duplicates were found in the configured training source. This is not a near-duplicate or pretraining audit.","",
        f"CPU checkpoint {data['checkpoint']} with SHA-256 {data['sha256']}. Qwen used the existing local service. The test app owned its own in-memory review gateway. All decisions were simulated in that app.","",
        "Run from the project root on a separate copy of the frozen evaluation directory to preserve the first run.","",
        "    ./.venv/Scripts/python.exe -m scripts.verification.final_run",
        "    ./.venv/Scripts/python.exe -m scripts.verification.final_diagnostics",
        "    ./.venv/Scripts/python.exe -m scripts.verification.final_report","",
        "The sample is small and authored. Scanned PDFs are clean rasterizations. Review used exact reference knowledge and does not measure human reviewer accuracy. No changes to the model, parser, planner or frozen reports were made."])
    (ROOT/"results.json").write_text(json.dumps(data,ensure_ascii=False,indent=2),"utf8")
    Path("docs/FINAL_AI_EVALUATION.md").write_text("\n".join(lines)+"\n","utf8")
    publish(data)
    print(agg)

if __name__=="__main__":
    main()
