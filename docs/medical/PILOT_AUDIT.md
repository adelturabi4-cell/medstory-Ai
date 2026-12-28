# MedStory pilot batch 7

The corrected dataset passed the project validator with 40 fictional records, 141 spans and zero token-boundary violations. The original file remains intact. The corrected copy preserves version, synthetic=true, record order, all original text, source and case IDs, language, labels, condition IDs and span ends. No training ran.

## Boundary review

The original passed structural checks. I used the project's local multilingual DistilBERT fast tokenizer, preprocessing and Corpus alignment check on each record. The original had 15 invalid starts in eight records. Each start fell inside a WordPiece joining an Arabic prefix to its word. Each correction moved the start one Unicode code point earlier, preserving the anatomical referent, timing or explicit spread. No neighboring clinical content was added. The original valid body region الصدر in pilot-013 remains separate from the broader location.

| Record | Label | Original | Corrected | Start old → new | End exclusive |
|---|---|---|---|---|---|
| 002 | body_region | الوجه | بالوجه | 51 → 50 | 56 |
| 002 | duration | من الصبح | ومن الصبح | 34 → 33 | 42 |
| 010 | location, body_region | الصدر | بالصدر | 41 → 40 | 46 |
| 013 | location | وسط الصدر | بوسط الصدر | 23 → 22 | 32 |
| 013 | spread | بمتد للفك | وبمتد للفك | 34 → 33 | 43 |
| 013 | body_region | فك | لفك | 41 → 40 | 43 |
| 015 | location | الكتف اليسار | بالكتف اليسار | 19 → 18 | 31 |
| 015 | body_region | الكتف | بالكتف | 19 → 18 | 24 |
| 018 | location | القدمين | بالقدمين | 37 → 36 | 44 |
| 023 | body_region | الجلد | بالجلد | 40 → 39 | 45 |
| 023 | body_region | العضلات | بالعضلات | 55 → 54 | 62 |
| 029 | location | القدمين | بالقدمين | 50 → 49 | 57 |
| 034 | location, body_region | الركبة | بالركبة | 10 → 9 | 16 |

## Template review

All 40 template assignments changed. Five broad disease/control groups originally produced a 24/8/8 split with entire categories held out. Six families now cover 17 records. The other 23 have no template_id and retain independent case IDs. Grouping uses shared narrative structure or close bilingual variants. Template generation provenance was unavailable.

| Family | Pilot IDs | Reason |
|---|---|---|
| history-negated | 004, 012, 020, 028 | Past history followed by explicit denial of current symptoms |
| self-no-diagnosis | 007, 015, 023, 031 | First-person Arabic contrast between symptoms and absence of diagnosis |
| thirst-urination | 025, 026 | Paired thirst and frequent urination |
| feet-tingling | 029, 032 | Foot tingling with duration |
| foamy-urine | 019, 022 | CKD reference with foamy urine |
| review-no-complaints | 036, 037, 038 | Review notes without positive findings |

The project partitioner produced 29 independent units. Seed 140 was selected using coverage counts only, with the default 15% validation and test fractions by unit. No patient, source or template crosses splits. Each split includes all four conditions and Arabic, English and mixed text. The validation and test partitions each have only one English record.

| Split | Records | Region | Symptom | Location | Severity | Duration | Spread | Condition |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Train | 27 | 10 | 38 | 8 | 2 | 15 | 1 | 23 |
| Validation | 9 | 6 | 8 | 3 | 1 | 1 | 1 | 6 |
| Test | 4 | 2 | 6 | 2 | 1 | 3 | 0 | 4 |

Four pain grades occur in 010, 015, 033 and 034. Mild nausea in 039 and mild dizziness in 040 are unrelated to pain. Only 009 and 013 explicitly describe spread. Two examples cannot cover three partitions. Add independent bilingual examples with explicit destinations and ratings, including negative controls. Current test spread performance is unmeasurable.

## Separate inference limitation

Follow-up — the decoder now reconstructs all 141 spans. See the [decoder audit](DECODER_AUDIT.md) for the updated results. The paragraph below records the original finding.

The validator accepts all 141 spans. A gold-tag round trip through the current neural decoder retained 78 and filtered 63. The decoder applies a restricted vocabulary and contextual checks. Examples include بالصدر, وبمتد للفك, trouble speaking and the separated pain rating in 034. This is a deterministic postprocessing check, not model accuracy. The dataset retains the source meaning. Review the decoder before using this batch for evaluation. Other annotation policy questions include sudden onset in 003 and calendar references in 012 and 020 labeled as duration. Existing valid labels were preserved.

## Reproduction

Run from the workspace root.

```powershell
.\.venv\Scripts\python.exe -m medstory validate --config configs/pilot.json
```

[Corrected JSON](../data/pilot_corrected.json) · [Split membership, checksums and BIO counts](audit/pilot-validation.json) · [Boundary change log](audit/pilot-changes.json)
