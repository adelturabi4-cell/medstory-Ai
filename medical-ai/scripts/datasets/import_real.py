"""Import reviewed-source formats without executing source code. Run as a module."""
from collections import Counter
import argparse
import hashlib
import json
from pathlib import Path
import re
import zipfile

from medstory.conditions import CATALOG, find_conditions
from medstory.data import Corpus, tokenizer_for
from medstory.engine import prepare, summary
from medstory.schema import Config, Dataset, Record, save_json

ROOT = Path("data/external")
HASH = "68a09a83df524da9acb82bd2eb4c2da82301f2997736e9c2fd885e5c28cb89b1"
# Explicit symptom expressions only. Broader labels such as ADR and Finding are heterogeneous.
SYMPTOMS = re.compile(r"(?:(?:chronic|back|nerve|muscle|stomach|knee|joint|chest|leg|abdominal|"
                      r"severe|mild|lower back|neck|shoulder|arm|foot|hip|head|sharp|burning) )?"
                      r"(?:pains?|aches?|headaches?|migraines?|nausea|fatigue|vomiting|dizziness|"
                      r"swelling|tingling|numbness|heartburn|insomnia|cough|weakness|itching|"
                      r"shortness of breath|panic attacks?)", re.I)


def cadec(path, stats):
    if hashlib.sha256(path.read_bytes()).hexdigest() != HASH:
        raise ValueError("Unexpected CSIRO archive revision")
    with zipfile.ZipFile(path) as archive:
        for name in sorted(archive.namelist()):
            if not name.startswith("data/txt/") or not name.endswith(".txt"):
                continue
            stem = Path(name).stem
            text = archive.read(name).decode("utf-8")
            annotations = []
            for line in archive.read(f"data/ann/{stem}.ann").decode("utf-8").splitlines():
                if not line.startswith("T"):
                    continue
                ident, spec, quote = line.split("\t", 2)
                kind, bounds = spec.split(" ", 1)
                stats["source_types"][kind] += 1
                if ";" in bounds:
                    stats["skipped"]["discontinuous"] += 1
                    continue
                start, end = map(int, bounds.split())
                annotations.append((kind, start, end, quote))
            yield stem, stem, "patient", text, annotations


def bioc(path, stats):
    """Use only a separately licensed, original-text BioC JSON export."""
    for document in json.loads(path.read_text(encoding="utf-8-sig"))["documents"]:
        for index, passage in enumerate(document["passages"]):
            annotations = []
            for item in passage["annotations"]:
                info = item["infons"]
                kind = info.get("entityType", info.get("type", "unknown"))
                stats["source_types"][kind] += 1
                if len(item["locations"]) != 1:
                    stats["skipped"]["discontinuous"] += 1
                    continue
                loc = item["locations"][0]
                start = loc["offset"] - passage["offset"]
                annotations.append((kind, start, start+loc["length"], item["text"]))
            yield str(document["id"]), f"{document['id']}-{index}", "document", passage["text"], annotations


def convert(rows, cfg, stats, prefix):
    tokenizer = tokenizer_for(cfg.model_name)
    candidates, seen = [], set()
    for group, source, kind, text, annotations in rows:
        stats["scanned"] += 1
        aliases = {(a,b): cid for a,b,cid in find_conditions(text)}
        stats["literal_records"].update(set(aliases.values()))
        spans = []
        for category, start, end, quote in annotations:
            if not 0 <= start < end <= len(text) or text[start:end] != quote:
                stats["skipped"]["offset_mismatch"] += 1
                continue
            span = dict(start=start, end=end, text=quote)
            if category.lower() in ("disease","condition") and (start,end) in aliases:
                span.update(label="condition", condition_id=aliases[start,end])
            elif category.lower() in ("symptom","finding") and SYMPTOMS.fullmatch(quote):
                span.update(label="symptom_type")
            else:
                stats["skipped"]["unmapped"] += 1
                continue
            spans.append(span)
        if not spans:
            continue
        normalized = " ".join(text.casefold().split())
        if normalized in seen:
            stats["skipped"]["duplicate"] += 1
            continue
        try:
            record = Record(id=f"{prefix}-{source}", source_id=source, group_id=f"{prefix}-{group}",
                            language="en", source_kind=kind, text=text, spans=spans)
            Corpus([record], tokenizer, cfg)
        except ValueError:
            stats["skipped"]["invalid_record_or_token_boundary"] += 1
            continue
        seen.add(normalized)
        candidates.append(record)
    return candidates


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bioc", type=Path, help="Licensed English BioC JSON with original passages")
    parser.add_argument("--license-reference", help="Verified source license for the BioC export")
    args = parser.parse_args()
    if args.bioc and not args.license_reference:
        parser.error("Provide the verified BioC license reference")
    stats = dict(scanned=0, source_types=Counter(), literal_records=Counter(), skipped=Counter(),
                 license=args.license_reference or "CC BY 4.0, CSIRO CADECv2 DOI 10.25919/3v5b-k950")
    prefix = "bioc" if args.bioc else "cadec"
    folder = ROOT/"bioc" if args.bioc else ROOT
    folder.mkdir(parents=True, exist_ok=True)
    cfg = Config(dataset=str(folder/"real_pilot.json"), output="runs/external", synthetic=False)
    rows = bioc(args.bioc, stats) if args.bioc else cadec(ROOT/"raw/cadec.zip", stats)
    records = convert(rows, cfg, stats, prefix)
    records.sort(key=lambda r: (not any(s.condition_id for s in r.spans),
                                hashlib.sha256(r.id.encode()).hexdigest()))
    for key, subset in [("candidate_real",records),("real_pilot",records[:40])]:
        dataset = Dataset(version="2", synthetic=False, records=subset)
        path = folder/f"{key}.json"
        save_json(path, dataset.model_dump(exclude_none=True))
        splits, _, digest = prepare(cfg.model_copy(update={"dataset":str(path)}))
        stats[key] = dict(records=len(subset), sha256=digest, splits=summary(splits),
                          ids={k:[r.id for r in v.records] for k,v in splits.items()},
                          conditions={cid:sum(any(s.condition_id==cid for s in r.spans) for r in subset)
                                      for cid in CATALOG})
    save_json(folder/"import_report.json",stats)
    save_json(folder/"config.json",cfg.model_dump())
    print(json.dumps({k:v if not isinstance(v,dict) or "records" not in v else
                      {a:v[a] for a in ("records","conditions")} for k,v in stats.items()}))


if __name__ == "__main__":
    main()
