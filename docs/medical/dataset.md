# Annotation guide · version 2

Deliver one UTF-8 JSON object in `data/validated.json`. Use [JSON Schema](../data.schema.json) for structure and the Python validator for source, grouping, tokenization and cross-field checks. [34 fictional records](../data/synthetic.json) demonstrate the format. Never mix demonstrations with real data or relabel fictional data as real.

| Field | Rule |
|---|---|
| `version` | String `"2"` |
| `synthetic` | Boolean. Use `false` only for reviewed, de-identified training records |
| `records` | Array with at least three independent groups, enough for nonempty training, validation and test partitions |
| `records[].id` | Unique record identifier |
| `group_id` | Pseudonymous patient or case ID. Reuse across every note, visit, translation and augmentation of that case |
| `source_id` | Stable opaque note/report reference. All chunks of one source belong to the same group |
| `source_kind` | `patient` for self-reports or `document` for written reports |
| `language` | `ar`, `en` or `mixed` |
| `text` | Exact reviewed text, 1–30,000 Unicode code points. Retain dates only if permitted by the de-identification process |
| `spans` | Exhaustive annotations for supported mentions. Use `[]` for a reviewed negative example |

IDs use 1–96 ASCII letters, digits, periods, underscores or hyphens. Keep patient identifiers, contact details, private file paths and any re-identification key outside the dataset. Assign source IDs that resolve to a page or excerpt in your own protected source index.

## One fictional record

```json
{
  "id": "demo-77",
  "group_id": "case-77",
  "source_id": "report-77-p2",
  "source_kind": "document",
  "language": "en",
  "text": "Possible CKD. Left arm pain 5/10.",
  "spans": [
    {"label": "condition", "condition_id": "ckd", "start": 9, "end": 12, "text": "CKD"},
    {"label": "location", "start": 14, "end": 22, "text": "Left arm"},
    {"label": "body_region", "start": 19, "end": 22, "text": "arm"},
    {"label": "symptom_type", "start": 23, "end": 27, "text": "pain"},
    {"label": "pain_severity", "start": 28, "end": 32, "text": "5/10"}
  ]
}
```

The example records independent mentions in one document. It establishes no relationship between them. For `"لا يوجد ألم في الصدر."`, annotate `ألم` at `[8,11)` and `الصدر` at `[15,20)` for both body region and location. Keep `لا يوجد` in the text. Negated, hypothetical, historical or family statements are mentions whose original context must be available to the reviewer.

## Labels

| Label | What to select |
|---|---|
| `body_region` | Broad explicit anatomical word such as `back` or `الظهر` |
| `symptom_type` | Literal symptom expression, including multiword phrases such as `shortness of breath` |
| `location` | Complete stated location, including laterality or subregion, such as `lower back` or `الذراع الأيسر` |
| `pain_severity` | Only an explicit pain grade such as `7/10`, `٤/١٠`, `mild` or `شديد`. No conversion of adjectives to numbers |
| `duration` | Full time phrase for the symptom, including `for` or `منذ` if present |
| `spread` | Explicit radiation phrase including destination, such as `يمتد إلى الذراع`. Two sites alone do not establish spread |
| `condition` | Longest registered literal condition name with matching `condition_id`. Keep negation and uncertainty outside the span and inside the source text |

`condition_id` is required only on condition spans. Use `ischemic_stroke`, `myocardial_infarction`, `ckd` or `t2d`. Check [exact names and aliases](../configs/conditions.json). For example, `"No cerebral infarction."` contains a mention of `cerebral infarction`. It does not assert that the patient has the condition. Do not assign a disease ID from a symptom, lab value, medication, anatomy, bare `stroke` or unspecified `diabetes`. A report may contain multiple separate condition spans. Do not use the patient as a positive disease label. Send genuinely ambiguous shorthand to review.

## Alignment and QA

- Use zero-based Unicode code-point indices. Start is inclusive, end exclusive. Verify `text[start:end] == span.text`. In JavaScript use `Array.from(text).slice(start,end).join("")`. Keep Arabic in logical Unicode order. No leading or trailing whitespace inside a span.
- Overlapping labels are allowed across categories. Two spans in the same category cannot overlap. Annotate complete words or valid WordPiece boundaries. Do not alter the text after labeling. Correct OCR first, then annotate the corrected source and retain its original reference separately.
- Preprocessing replaces individual control or whitespace characters with one space, keeping offsets stable. For each category, O means outside, B begins a span, I continues it. Special tokens, context-only tokens and padding use -100. Each central token contributes once. An annotation that cuts a token fails validation with its record ID and offsets.
- Check both languages, spelling variants, negations, uncertain reports, family history, multiple conditions, controls without any target label, symptom-only descriptions and lab-only reports. Review jointly with a qualified bilingual reviewer. The validator cannot verify medical truth or completeness.
- The loader rejects conflicting group assignments for identical normalized text or a shared source. Check near duplicates manually. The seeded split reserves whole groups for rarer named conditions where capacity allows, then fills partitions. The defaults target 70%, 15%, 15% of groups. Check the printed per-condition counts before training. Ensure all seven labels occur in training. A class missing from a partition cannot be assessed there.
- Training counts determine capped square-root inverse frequency weights. Validation and test examples never influence these weights. Evaluation uses exact label, start and end matches, with separate condition ID and language breakdowns.

```powershell
.\.venv\Scripts\python.exe -m medstory validate --config configs/train.json
.\.venv\Scripts\python.exe -m medstory validate --config configs/smoke.json
```

## Adding a condition

Add a stable ID, reviewed English and Arabic names and aliases, reference URL, definitions and educational anatomy to `configs/conditions.json`. Avoid ambiguous aliases. Use a null anatomical region for a systemic topic without a single site. Regenerate the schemas, add evidence and counterexamples, and run the tests. The catalog, API, timeline and general definitions use the new entry directly. The model has one general condition output so the output size stays fixed. Learning new phrasing requires labeled examples and a subsequent fine-tuning run. Extend literal lab/test patterns separately in `medstory/conditions.py` if needed. Keep the catalog version alongside each evaluation for reproducibility.

```powershell
.\.venv\Scripts\python.exe -c "from medstory.schema import Dataset,save_json; from medstory.api import app; save_json('data.schema.json',Dataset.model_json_schema()); save_json('docs/openapi.json',app.openapi())"
```
