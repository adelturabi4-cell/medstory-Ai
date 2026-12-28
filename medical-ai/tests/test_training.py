from pathlib import Path
import json
from types import SimpleNamespace

import jsonschema
import pytest
import torch

from medstory.data import Corpus, tokenizer_for, preprocess
from medstory.engine import Extractor, prepare, train
from medstory.evidence import decode, metrics
from medstory.model import token_loss
from medstory.schema import Dataset, Config, LABELS, Record, Span, partition


def config():
    return Config.model_validate_json(Path("configs/tiny.json").read_bytes())


def test_schema_and_non_leaking_split():
    raw = json.loads(Path("data/synthetic.json").read_text(encoding="utf8"))
    schema = json.loads(Path("data.schema.json").read_text(encoding="utf8"))
    assert Dataset.model_json_schema() == schema
    jsonschema.validate(raw, schema)
    splits, _ = partition(config())
    assert all(splits.values())
    assert splits == partition(config())[0]
    owners = [{r.group_id for r in group} for group in splits.values()]
    assert len(set.union(*owners)) == sum(map(len, owners))
    for group in splits.values():
        assert {s.condition_id for r in group for s in r.spans if s.condition_id} == {
            "myocardial_infarction", "ischemic_stroke", "ckd", "t2d"}


@pytest.mark.parametrize("issue", ["range", "overlap", "alias", "duplicate", "leak", "unknown", "text"])
def test_bad_annotations(issue):
    raw = json.loads(Path("data/synthetic.json").read_text(encoding="utf8"))
    rows = raw["records"]
    first = rows[0]["spans"][0]
    if issue == "range":
        first["start"] = -1
    elif issue == "overlap":
        rows[0]["spans"].append(first)
    elif issue == "alias":
        rows[-1]["spans"][0]["condition_id"] = "ckd"
    elif issue == "duplicate":
        rows[0]["id"] = rows[1]["id"]
    elif issue == "leak":
        rows[0]["source_id"] = rows[1]["source_id"]
    elif issue == "unknown":
        first["label"] = "diagnosis"
    else:
        first["text"] = "fabrication"
    with pytest.raises(ValueError):
        Dataset.model_validate(raw)


def test_never_label_symptoms_with_disease():
    with pytest.raises(ValueError):
        Record(id="x", group_id="p", source_id="s", source_kind="patient", language="en",
               text="pain", spans=[Span(label="symptom_type", text="pain", start=0, end=4, condition_id="t2d")])


def test_smoke_cannot_become_production():
    with pytest.raises(ValueError, match="synthetic"):
        partition(Config(dataset="data/synthetic.json", output="unused", synthetic=False))
    with pytest.raises(ValueError):
        Config(dataset="abc", output="unused", synthetic=False, model_name="tiny-random")


def test_window_alignment_and_loss():
    cfg = config().model_copy(update={"max_length": 20, "context": 3})
    text = "ألم\tفي الظهر " * 6 + "chronic kidney disease"
    start = text.index("chronic")
    rec = SimpleNamespace(id="x", text=text, language="mixed", spans=[Span(label="condition", text=text[start:],
                                                           start=start, end=len(text), condition_id="ckd")])
    assert len(preprocess(text)) == len(text)
    corpus = Corpus([rec], tokenizer_for(cfg.model_name), cfg)
    assert len(corpus.windows) > 3
    gold = [row for w in corpus.windows for row in w.labels[w.left:w.left+w.count]]
    assert len(gold) == len(corpus.offsets[0])
    decoded = decode(text, corpus.offsets[0], gold, [[1.] * len(LABELS)] * len(gold))
    assert decoded[0]["text"] == text[start:]
    assert metrics([rec], [decoded])["micro"]["f1"] == 1.
    ids, _, labels, _ = next(iter(corpus.loader(7)))
    logits = torch.zeros((*ids.shape, len(LABELS), 3), requires_grad=True)
    loss = token_loss(logits, labels, corpus.weights())
    loss.backward()
    assert torch.isfinite(loss) and not logits.grad[labels == -100].any()


def test_installed_wordpiece_alignment():
    if not Path("assets/encoder/tokenizer.json").exists():
        pytest.skip("Encoder assets absent")
    cfg = Config.model_validate_json(Path("configs/smoke.json").read_bytes())
    splits, tok, _ = prepare(cfg)
    assert len(tok) > 100000
    assert all(len(c.windows) >= len(c.records) for c in splits.values())
    input_text = "pain"
    invalid = SimpleNamespace(text=input_text, id="test", spans=[
        Span(label="symptom_type", start=1, end=4, text="ain")])
    with pytest.raises(ValueError, match="cuts a token"):
        Corpus([invalid], tok, cfg)


def test_train_save_resume_evaluate(tmp_path):
    torch.set_num_threads(2)
    cfg = config().model_copy(update={"output": str(tmp_path)})
    assert train(cfg)["synthetic"]
    first = Extractor(tmp_path, "cpu")
    text = "Possible CKD. ألم في اليد."
    values = first.extract(text)
    assert all(item["text"] == text[item["start"]:item["end"]] for item in values)
    assert Extractor(tmp_path, "cpu").extract(text) == values
    assert first.evaluate("validation")["synthetic"]
    assert "conditions" in first.evaluate("test")["model"]
    with pytest.raises(ValueError, match="Existing run"):
        train(cfg)
    train(cfg.model_copy(update={"epochs": 2}), resume=True)
    second = Extractor(tmp_path, "cpu", "last")
    assert second.meta["epoch"] == 2
    assert not torch.equal(first.model.classifier.weight, second.model.classifier.weight)
    changed = tmp_path / "other.json"
    changed.write_bytes(Path(cfg.dataset).read_bytes() + b"\n")
    with pytest.raises(ValueError, match="Dataset changed"):
        second.evaluate("test", str(changed))
