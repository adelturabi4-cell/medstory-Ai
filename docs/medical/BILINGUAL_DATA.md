# Arabic sources and review status

The local review pack contains 20 original fictional examples, 76 manually specified spans and four negative controls. The author wrote paired English and Arabic renderings for four conditions. Their group IDs are shared. There are five Palestinian-style entries including a control, four mixed clinical examples and a mixed control. Dialect and assertion suggestions require human verification. The pack is separate from training, with synthetic=true and per-record provenance in data/review/bilingual-provenance.json.

The Dataset validator and checkpoint Corpus succeeded. Label counts are symptom_type 17, body_region 14, location 14, condition 13, duration 9, pain_severity 6 and spread 3. No case is an authentic patient record or an independently adjudicated reference. The pack contains no sample PDF or old evaluation text. Regenerate with .\.venv\Scripts\python.exe -m scripts.integration.bilingual. This command writes the two draft files, so keep subsequent human decisions in a separate version.

## Source checks

- [Arabic Healthcare Dataset v4](https://data.mendeley.com/datasets/mgj29ndgrk/4) lists CC BY 4.0. This is a question-answer dataset. The official file request returned HTTP 403. No rows were imported. Even with access, the questions would require independent offset annotation and source grouping.
- [ArSyra](https://huggingface.co/datasets/ArSyra/arsyra-medical) and [M2LAMQA](https://huggingface.co/datasets/bahbib/M2LAMQA_Dataset) require gated access. Licensing for the latter needs clarification. No protected files or credentials were used.
- [Wikidata structured data](https://www.wikidata.org/wiki/Wikidata:Licensing) is CC0. A small terminology lookup returned Arabic labels for cerebral infarction, myocardial infarction, type 2 diabetes and dyspnea. A separate retrieval failed with HTTP 403. These lookups do not provide clinical examples or span supervision.

## Training decision

Hold bilingual training until independently reviewed examples and a separate bilingual evaluation set are available. The 20 examples were used for engineering checks. Keep these and the 20 prior fictional reports held out. Collect separate original Arabic cases with documented rights, case IDs, dialect, source references and label completeness. Keep derived translations and augmentations in the original group. Review clinical boundaries and negation with bilingual reviewers, adjudicate disagreements, then freeze train, development and test groups. Retain separate source tags for English PMC automatic candidates and CADEC annotations. Do not count unannotated categories as verified negatives.

Use the existing 6 GB GPU configuration as a starting point after review. Run a smoke pass in a new directory, keep two trainable encoder blocks, mixed precision where supported, gradient clipping at 1 and effective batch size 32. Start with eight windows per microbatch and accumulation over four steps. Check memory and compare English and Arabic per-label scores with the frozen baseline. No new model or post-training regression result exists.
