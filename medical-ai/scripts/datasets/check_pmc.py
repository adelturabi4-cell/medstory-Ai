"""Verify the source text, review sidecar and group isolation independently of conversion."""
from collections import Counter
import json
from medstory.schema import Config, Dataset, partition, save_json
from .scan_pmc import INDEX
from .import_pmc import ROOT, load_cadec, DuplicateIndex


def main():
    report = json.loads((ROOT/"pmc_report.json").read_bytes())
    records = Dataset.model_validate_json((ROOT/"pmc_candidates.json").read_bytes()).records
    by_uid = {r.source_id:r for r in records}
    verified = set()
    with INDEX.open(encoding="utf8") as source:
        for line in source:
            row = json.loads(line)
            uid = row["patient_uid"]
            if uid in by_uid:
                record = by_uid[uid]
                if record.text != row["patient"] or record.group_id != "pmid-"+str(row["PMID"]):
                    raise ValueError("Source mismatch")
                verified.add(uid)
    assert verified == set(by_uid)
    reviews = {}
    cues = Counter()
    with (ROOT/"pmc_review.jsonl").open(encoding="utf8") as file:
        for line in file:
            row = json.loads(line)
            assert row["patient_uid"] not in reviews
            reviews[row["patient_uid"]] = row
            for item in row["annotations"]:
                cues.update(item["context_cues"])
    assert set(reviews) == verified
    for uid, record in by_uid.items():
        for span, annotation in zip(record.spans, reviews[uid]["annotations"], strict=True):
            assert annotation["review_required"] and annotation["origin"] == "automatic_rules"
            assert span.model_dump(exclude_none=True).items() <= annotation.items()
    cadec, held = load_cadec()
    cfg = Config.model_validate_json((ROOT/"combined_config.json").read_bytes())
    parts, digest = partition(cfg)
    assert report["combined"]["sha256"] == digest
    owners, ids = {}, set()
    for split, rows in parts.items():
        for r in rows:
            assert owners.setdefault(r.group_id,split) == split
            ids.add(r.id)
    assert not held.intersection(ids)
    assert ids == {r.id for r in records+cadec}
    pmc_cfg = Config.model_validate_json((ROOT/"pmc_config.json").read_bytes())
    pmc_parts, pmc_digest = partition(pmc_cfg)
    assert pmc_digest == report["pmc"]["sha256"]
    assert all(owners[r.group_id] == split for split, rows in pmc_parts.items() for r in rows)
    index = DuplicateIndex()
    for r in cadec+records:
        assert index.add(r.text) is None
    checks = dict(exact_source_matches=len(verified), reviewed_by_humans=False,
                  review_items=sum(len(r.spans) for r in records), context_cues=cues,
                  combined_groups=len(owners), combined_records=len(ids),
                  reserved_cadec_records=len(held), cross_split_group_overlap=0,
                  cross_view_partition_changes=0)
    save_json(ROOT/"pmc_checks.json",checks)
    print(checks)


if __name__ == "__main__":
    main()
