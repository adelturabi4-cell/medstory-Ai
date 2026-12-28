"""Build review-only candidates from the official PMC index and local CADEC pool."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import unicodedata

from medstory.conditions import CATALOG
from medstory.data import preprocess, tokenizer_for
from medstory.engine import prepare, summary
from medstory.schema import Config, Dataset, Record, save_json, split_units
from .pmc_annotations import annotate, explicit_conditions, review_span, SYM
from .scan_pmc import INDEX

ROOT = Path("data/external")
TARGET = 1000


def normalized(text):
    return " ".join(unicodedata.normalize("NFKC", preprocess(text)).casefold().split())


class DuplicateIndex:
    """Detect identical text and long reused passages across article groups."""
    def __init__(self):
        self.exact = set()
        self.passages = set()

    def add(self, text):
        value = normalized(text)
        if value in self.exact:
            return "exact_duplicate"
        words = re.findall(r"\w+", value)
        chunks = {hash(tuple(words[i:i+12])) for i in range(len(words)-11)}
        if chunks and len(chunks & self.passages) >= max(3, len(chunks)*.65):
            return "near_duplicate"
        self.exact.add(value)
        self.passages.update(chunks)
        return None


def load_cadec():
    pool = Dataset.model_validate_json((ROOT/"candidate_real.json").read_bytes())
    pilot = json.loads((ROOT/"import_report.json").read_bytes())["real_pilot"]["ids"]
    held = set(pilot["validation"] + pilot["test"])
    groups = {r.group_id for r in pool.records if r.id in held}
    return [r for r in pool.records if r.group_id not in groups], held


def candidates(cfg, index, stats):
    tokenizer = tokenizer_for(cfg.model_name)
    selected, refs = [], []
    counts = Counter()
    unique_ids = set()
    rows = []
    with INDEX.open(encoding="utf-8") as source:
        for line in source:
            row = json.loads(line)
            text = row["patient"]
            hits = list(explicit_conditions(text))
            if not hits:
                stats["excluded"]["ambiguous_MI_only"] += 1
                continue
            ids = {cid for _,_,cid in hits}
            stats["eligible_mentions"].update(ids)
            if len(text) > 30000:
                stats["excluded"]["oversize"] += 1
                continue
            # Prefer summaries with explicit symptoms and unqualified condition mentions.
            qualified = all(re.search(r"\b(?:family|risk|possible|suspected|no|without|ruled out|"
                                      r"mother|father|differential|unlikely)\b",text[max(0,a-65):b+25],re.I)
                            for a,b,_ in hits)
            rank = (qualified, not bool(SYM.search(text)), hashlib.sha256(row["patient_uid"].encode()).digest())
            rows.append((rank, row, ids))
    for _, row, ids in sorted(rows,key=lambda entry:entry[0]):
        if all(counts[cid] >= TARGET for cid in ids):
            continue
        text = row["patient"]
        uid = row["patient_uid"]
        if uid in unique_ids:
            stats["excluded"]["repeated_uid"] += 1
            continue
        offsets = tokenizer(preprocess(text), add_special_tokens=False,
                            return_offsets_mapping=True, verbose=False).offset_mapping
        spans, omitted = annotate(text, offsets)
        supported = {s["condition_id"] for s in spans if s["label"]=="condition"}
        if not supported or all(counts[cid] >= TARGET for cid in supported):
            stats["excluded"]["no_eligible_aligned_condition"] += 1
            continue
        pmid = str(row["PMID"])
        if not pmid.isdecimal():
            stats["excluded"]["missing_pmid"] += 1
            continue
        record = Record(id="pmc-"+uid, source_id=uid, group_id="pmid-"+pmid,
                        source_kind="document", language="en", text=text, spans=spans)
        reason = index.add(text)
        if reason:
            stats["excluded"][reason] += 1
            continue
        unique_ids.add(uid)
        counts.update(supported)
        stats["boundary_omissions"].update(s["label"] for s in omitted)
        selected.append(record)
        refs.append(dict(record_id=record.id, patient_uid=uid, PMID=pmid, title=row["title"],
                         source_path=row["file_path"], pubmed="https://pubmed.ncbi.nlm.nih.gov/"+pmid+"/",
                         annotations=[review_span(text,s) for s in spans], omitted=omitted))
    stats["selected_by_condition"] = counts
    return selected, refs


def validate(name, records, cfg, stats):
    path = ROOT/(name+"_candidates.json")
    dataset = Dataset(version="2", synthetic=False, records=records)
    save_json(path, dataset.model_dump(exclude_none=True))
    config = cfg.model_copy(update={"dataset":str(path)})
    splits, _, digest = prepare(config)
    units = split_units(records)
    ownership = {}
    for split, corpus in splits.items():
        for r in corpus.records:
            assert ownership.setdefault(units[r.group_id],split) == split
    stats[name] = dict(records=len(records), groups=len(ownership), sha256=digest,
                       labels=Counter(s.label for r in records for s in r.spans),
                       splits=summary(splits), ids={k:[r.id for r in c.records] for k,c in splits.items()})
    save_json(ROOT/(name+"_config.json"), config.model_dump())
    return ownership


def validate_views(pmc, cadec, cfg, stats):
    ownership = validate("combined", pmc+cadec, cfg, stats)
    for name, records in (("combined", pmc+cadec), ("pmc", pmc)):
        manifest = ROOT/(name+"_groups.json")
        units = split_units(records)
        save_json(manifest, {group:ownership[unit] for group,unit in units.items()})
        if name == "pmc":
            validate(name, records, cfg.model_copy(update={"split_manifest":str(manifest)}), stats)
        else:
            config = cfg.model_copy(update={"dataset":str(ROOT/"combined_candidates.json"),
                                            "split_manifest":str(manifest)})
            save_json(ROOT/"combined_config.json", config.model_dump())


def main():
    cfg = Config(dataset="unused",output="runs/external-review", synthetic=False)
    stats = dict(scan=json.loads(INDEX.with_suffix(".json").read_bytes()), excluded=Counter(),
                 boundary_omissions=Counter(), eligible_mentions=Counter(),
                 source="https://doi.org/10.6084/m9.figshare.24504115.v1",
                 license="CC BY-NC-SA 4.0", review_required=True)
    index = DuplicateIndex()
    cadec, held = load_cadec()
    for record in cadec:
        if index.add(record.text):
            raise ValueError("Inspect CADEC duplicates before combining")
    pmc, refs = candidates(cfg,index,stats)
    stats["cadec_reserved_ids"] = sorted(held)
    stats["cadec_included"] = len(cadec)
    validate_views(pmc, cadec, cfg, stats)
    with (ROOT/"pmc_review.jsonl").open("w",encoding="utf-8") as out:
        for row in refs:
            out.write(json.dumps(row,ensure_ascii=False)+"\n")
    save_json(ROOT/"pmc_report.json",stats)
    print({k:v for k,v in stats.items() if k not in ("pmc","combined","cadec_reserved_ids")})
    for name in ("pmc","combined"):
        print(name,stats[name]["records"],stats[name]["labels"])


if __name__ == "__main__":
    main()
