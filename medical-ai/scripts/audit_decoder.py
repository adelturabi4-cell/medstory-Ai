"""Offline synthetic decoder audit. Run with python -m scripts.audit_decoder."""
from collections import Counter
from pathlib import Path
import json

from medstory.engine import Extractor, prepare, predict_corpus
from medstory.evidence import decode, metrics, postprocess, raw_spans
from medstory.schema import Config, LABELS, save_json


def reconstruct(corpus):
    raw, output, rejected = [], [], []
    for i, record in enumerate(corpus.records):
        tags = [tag for w in corpus.windows if w.record == i
                for tag in w.labels[w.left:w.left+w.count]]
        scores = [[1.] * len(LABELS) for _ in tags]
        candidates = raw_spans(record.text, corpus.offsets[i], tags, scores)
        accepted, removed = postprocess(record.text, candidates)
        assert accepted == decode(record.text, corpus.offsets[i], tags, scores)
        assert all(item["text"] == record.text[item["start"]:item["end"]]
                   and item["status"] == "unverified_mention" and "review_required" in item["flags"]
                   for item in accepted)
        raw.append(candidates)
        output.append(accepted)
        rejected.extend(dict(item, record_id=record.id) for item in removed)
    return raw, output, rejected


def summarize(records, raw, output, rejected):
    return dict(raw=metrics(records, raw), processed=metrics(records, output),
                rejected_by_reason=Counter(r["reason"] for r in rejected),
                rejected_by_label=Counter(r["label"] for r in rejected),
                review_outside_vocabulary=sum("outside_baseline_vocabulary" in s["flags"]
                                              for row in output for s in row),
                rejected=rejected)


def main():
    config = Config.model_validate_json(Path("configs/pilot.json").read_bytes())
    assert config.synthetic
    splits, tokenizer, digest = prepare(config)
    extractor = Extractor("runs/smoke")
    assert extractor.cfg.synthetic
    assert tokenizer.get_vocab() == extractor.tokenizer.get_vocab()
    records, gold_raw, gold_out, gold_rejected = [], [], [], []
    neural_raw, neural_out, neural_rejected = [], [], []
    for corpus in splits.values():
        records.extend(corpus.records)
        raw, output, removed = reconstruct(corpus)
        gold_raw.extend(raw)
        gold_out.extend(output)
        gold_rejected.extend(removed)
        diagnostics = []
        neural_out.extend(predict_corpus(extractor.model, corpus, config.batch_size,
                                         extractor.device, diagnostics))
        for record, entry in zip(corpus.records, diagnostics, strict=True):
            neural_raw.append(entry["raw"])
            neural_rejected.extend(dict(item, record_id=record.id) for item in entry["rejected"])
    report = dict(synthetic=True, dataset_sha256=digest, records=len(records),
                  checkpoint=str(extractor.folder), device=str(extractor.device),
                  gold=summarize(records, gold_raw, gold_out, gold_rejected),
                  neural=summarize(records, neural_raw, neural_out, neural_rejected))
    save_json("docs/audit/decoder-comparison.json", report)
    for mode in ("gold", "neural"):
        data = report[mode]
        print(mode, data["raw"]["micro"], data["processed"]["micro"],
              data["rejected_by_reason"], data["review_outside_vocabulary"])
    assert report["gold"]["processed"]["micro"]["f1"] == 1.


if __name__ == "__main__":
    main()
