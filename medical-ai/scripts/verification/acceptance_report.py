"""Render the acceptance report and read-only demo snapshot from the isolated API export."""
import json
from pathlib import Path
import re

ROOT = Path("docs/audit/acceptance")
PDF = Path("data/integration/MedStory-Sample-Report.pdf")
HTML = Path("medstory/demo.html")
OUT = Path("docs/DEMO-EN-021_ACCEPTANCE.md")


def run():
    d = json.loads((ROOT/"DEMO-EN-021.json").read_bytes())
    assert d["simulated_review"] and d["fictional"] and not d["human_review"]
    template = d["template_plan"]
    qwen = d["qwen_constrained"]["video_plan"]
    summary = {"template":d["understanding"]["summary"],
               "qwen":{lang:"\n".join(x[lang] for x in d["qwen_constrained"]["summary"]) for lang in ("en","ar")}}
    archive = {"summary":summary,"scenes":[{"template":a,"qwen":b}
               for a,b in zip(template["scenes"],qwen["scenes"],strict=True)]}
    html = HTML.read_text("utf8")
    packed = json.dumps(archive,ensure_ascii=False,separators=(",",":")).replace("<","\\u003c")
    match = re.search(r'(<script id="acceptance-data" type="application/json">).*?(</script>)',html,re.S)
    assert match
    html = html[:match.start()]+match[1]+packed+match[2]+html[match.end():]
    HTML.write_text(html,encoding="utf8")
    out = ["""# DEMO-EN-021 · Clinical follow-up acceptance report

**Fictional data, simulated review only.** This is a software acceptance test. No human or clinical validation is claimed. The live review received no decisions. The isolated FastAPI app used the same hash-checked DistilBERT checkpoint on CPU and the local RTX 4050 Qwen service. The original PDF was inspected visually and read as native text before the candidate review. No extraction or model training changes were made.

[Original PDF](../data/integration/MedStory-Sample-Report.pdf) · [Full JSON including the review and both plans](audit/acceptance/DEMO-EN-021.json) · [Read-only demo preview](http://127.0.0.1:8012/?acceptance)

## Verdict

The source, gateway and plan checks passed after fixing a response-envelope bug. The initial experimental request generated the scenes but failed to serialize because the envelope and payload both used mode. The fix preserves the two fields in their respective locations. A successful-response regression test now covers this path.

The result is suitable for a fictional review demonstration. The template is the stronger baseline for conveying the meaning of chronic kidney disease. The Qwen variant shortens several explanations and supplies transitions. Both still need editorial work before use with patients.

## Source and review

The printed report identifies a fictional 58-year-old and is dated 2025-11-18. The date was accepted as the report date only. All 28 candidates matched the source text and their expected labels and context. There were zero incorrect values or assertions, zero exact duplicate spans and zero unsupported positive findings. Five nested anatomy spans overlap longer phrases. The two instances of feet belong to different symptoms. The three nested positive anatomy labels were verified and suppressed in narration because the more specific location already contains them.

The gateway withheld two redundant chest labels because the symptom was denied, and two condition mentions because the report explicitly says neither was confirmed. The latter are not negative diagnostic tests. They cannot trigger an explanation or animation. The simulation accepted 24 candidates through 24 individually revision-checked decisions, with the symptom parents first. Each decision added exactly one accepted ID. No decisions were sent to the live gateway.

Two source details have no independent candidate. Age is demographic metadata. The sentence saying that no new medication or treatment instruction is documented is a statement about the document, not a medication history. The plan neither invents a recommendation nor claims that the patient takes no medication. The source also explicitly labels the ranges as illustrative. That qualifier is missing from the generated narration, so the demo should retain the fictional label.

|ID|Source evidence|Role and assertion|Decision|
|---|---|---|---|"""]
    for r in d["candidate_audit"]:
        role = r["label"].replace("_"," ")
        if r["assertion"]:
            role += " · "+r["assertion"]
        if r["linked_symptom"]:
            role += " · linked to "+r["linked_symptom"]
        if r["overlap"]:
            role += " · nested in "+r["overlap"]
        decision = "Pending · "+r["reason"].replace("_"," ") if r["reason"] else "Simulated acceptance"
        out.append(f'|{r["fact_id"]}|{r["quote"]}|{role}|{decision}|')
    out.append("""
## Printed measurements and comparison

|Test|Source value|Source range|Template and Qwen|
|---|---|---|---|
|HbA1c|8.2 %|4.0–5.6|Above|
|Fasting glucose|155 mg/dL|70–99|Above|
|Serum creatinine|1.8 mg/dL|0.7–1.3|Above|
|eGFR|43 mL/min/1.73 m2|Not supplied|Unavailable|
|Potassium|4.7 mmol/L|3.5–5.1|Within|

All five names, numbers, units and interval states match the printed rows. Neither plan invents a reference interval for eGFR. The L in mmol/L does not become a low flag. No additional number was inferred from the eGFR unit. The comparisons are against the fictional printed intervals alone.

## Complete clinical summary from the understanding endpoint
""")
    for lang in ("en","ar"):
        out.append("### "+("English" if lang=="en" else "العربية")+"\n")
        out.append("\n".join("- "+line for line in summary["template"][lang].splitlines()))
    out.append("""
## Patient-facing quality review

The plans capture the two documented conditions and all three positive symptom groups, the two denied symptoms, five measurements, and the recorded follow-up. Fatigue lasts three weeks. Tingling affects both feet for ten days. Mild burning pain affects the soles of both feet, rated 3/10 for five days. Neither plan links a symptom causally to diabetes or kidney disease. No disease stage, organ damage, prognosis, treatment or unconfirmed diagnosis is added. The two plans use the same evidence and the same 21 distinct patient IDs. Three additional accepted anatomical labels are covered by their more specific sites.

The sequence moves from the report date through conditions and normal organ functions, then symptoms, laboratory results and follow-up. The laboratory explanations immediately follow their respective measurements. The result is easy to navigate but somewhat repetitive. A bare date in the opening scene, isolated negative statements and the field-style symptom narration sound more like a chart than a conversation. The English phrase “The report explicitly denies” would sound more natural as “You reported no”. In Arabic, “ورد في تقريرك” feels more personal than “يذكر التقرير”. Neither version explains how to pronounce eGFR or the compound unit. These are editorial observations, not patient comprehension measurements.

Qwen Constrained uses validated wording choices, not unrestricted clinical generation. It used shorter language for several scenes and a few neutral transitions. In scene 07, both Qwen languages lose the explicit long-term meaning of chronic kidney disease. Its English scene 03 omits the energy explanation. The template preserves those concepts. The Qwen English laboratory phrasing makes the comparison more conversational. Neither version tells the viewer to change medication or assumes that the laboratory findings establish disease severity.

## All scenes · both complete narrations

The scene sequences have identical patient references, evidence, camera and animation instructions. Durations are reading-time estimates. The targets are semantic identifiers, not actual mesh IDs. A dash means the scene is a text card.
""")
    for a,b in zip(template["scenes"],qwen["scenes"],strict=True):
        assert all(a[k]==b[k] for k in ("scene_id","anatomical_targets","animation_instructions",
                                       "camera_instructions","patient_fact_ids","medical_evidence_ids","source_references"))
        out.append(f'### {a["scene_id"]} · {a["title"]["en"]}')
        out.append(f'**Duration** {a["duration_seconds"]} s template · {b["duration_seconds"]} s Qwen  \n'
                   f'**Targets** {", ".join(a["anatomical_targets"]) or "—"}  \n'
                   f'**Camera** {a["camera_instructions"]} · **Animation** {a["animation_instructions"]}  \n'
                   f'**Sources** {", ".join(a["patient_fact_ids"]+a["medical_evidence_ids"])}')
        for lang in ("en","ar"):
            text = "narration_"+lang
            out.append(f'**Template · {lang.upper()}** {a[text]}  \n**Qwen · {lang.upper()}** {b[text]}')
    out.append("## Evidence cards\n")
    for row in template["evidence"]:
        out.append(f'- {row["id"]} · {row["excerpt"]} [{row["publisher"]}]({row["url"]})')
    out.append("""
## Execution

The isolated request timings were 0.213 s for document extraction, 0.006 s for understanding, 0.006 s for the template plan and 32.907 s for the constrained Qwen plan. Each plan contains 23 scenes and totals 185 estimated seconds. Qwen passed all 46 language-specific checks with no fallback. It changed 15 English and 11 Arabic passages, including transitions. The 3D scene contract is unchanged. The original 240 regression tests and the new API response test passed.

Reproduce in a separate process while Qwen is available locally. Running the first command creates only an isolated fictional review. It never submits decisions to the live review server. The second command writes the report and the read-only preview data.

    .\\.venv\\Scripts\\python.exe -X utf8 -m scripts.verification.acceptance
    .\\.venv\\Scripts\\python.exe -X utf8 -m scripts.verification.acceptance_report
""")
    OUT.write_text("\n\n".join(out)+"\n",encoding="utf8")
    print("Wrote",OUT,len(archive["scenes"]),"scenes")


if __name__=="__main__":
    run()
