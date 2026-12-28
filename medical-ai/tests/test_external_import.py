from collections import Counter
import json
from pathlib import Path
import pytest

from medstory.schema import Dataset, Config, partition
from scripts.datasets.import_real import bioc, convert


def test_bioc_original_offsets(tmp_path):
    path = tmp_path / "case.json"
    passage = dict(offset=70, text="A pain. CKD.", annotations=[
        dict(infons={"entityType":"finding"}, text="pain", locations=[dict(offset=72, length=4)]),
        dict(infons={"entityType":"condition"}, text="CKD", locations=[dict(offset=78, length=3)]),
        dict(infons={"entityType":"finding"}, text="wrong", locations=[dict(offset=70, length=1)])])
    path.write_text(json.dumps(dict(documents=[dict(id="a", passages=[passage])])))
    stats = dict(scanned=0, source_types=Counter(), skipped=Counter(), literal_records=Counter())
    cfg = Config(dataset="unused", output="unused", synthetic=False)
    record, = convert(bioc(path, stats), cfg, stats, "bioc")
    assert [(s.label,s.start) for s in record.spans] == [("symptom_type",2),("condition",8)]
    assert stats["skipped"]["offset_mismatch"] == 1


def test_external_pilot():
    path = Path("data/external/config.json")
    if not path.exists():
        pytest.skip("External data is stored locally")
    cfg = Config.model_validate_json(path.read_bytes())
    splits, _ = partition(cfg)
    groups = [{r.group_id for r in part} for part in splits.values()]
    assert sum(map(len,groups)) == len(set.union(*groups)) == 40
    pool = Dataset.model_validate_json(Path("data/external/candidate_real.json").read_bytes())
    assert not pool.synthetic
    assert set.union(*groups) <= {r.group_id for r in pool.records}
