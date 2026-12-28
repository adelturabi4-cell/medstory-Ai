"""Build a local index of summaries with explicit catalog mentions."""
from collections import Counter
import json
from pathlib import Path
from medstory.conditions import find_conditions
from medstory.schema import save_json
from .pmc_source import patients

INDEX = Path("data/external/raw/pmc_matches.jsonl")


def main():
    counts = Counter()
    temp = INDEX.with_suffix(".part")
    with temp.open("w", encoding="utf-8") as target:
        for row in patients():
            counts["total"] += 1
            hits = {cid for _, _, cid in find_conditions(row["patient"])}
            if hits:
                counts.update(hits)
                fields = ("patient_uid", "PMID", "title", "patient", "file_path")
                target.write(json.dumps({k: row[k] for k in fields}, ensure_ascii=False) + "\n")
    if counts["total"] != 167034:
        raise ValueError("Unexpected source record count")
    temp.replace(INDEX)
    save_json(INDEX.with_suffix(".json"), counts)
    print(counts)


if __name__ == "__main__":
    main()
