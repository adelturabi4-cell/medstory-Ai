"""Public annotation format and data partitioning."""
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import random
import unicodedata
from typing import Annotated, Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .conditions import CATALOG, find_conditions

Label = Literal["body_region", "symptom_type", "location", "pain_severity", "duration", "spread", "condition"]
LABELS = get_args(Label)
SourceKind = Literal["patient", "document"]
Identifier = Annotated[str, Field(pattern=r"^[a-zA-Z0-9_.-]{1,96}$")]
Text = Annotated[str, Field(min_length=1, max_length=30000, pattern=r"\S")]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)


class Span(Strict):
    model_config = ConfigDict(json_schema_extra={
        "if": {"properties": {"label": {"const": "condition"}}},
        "then": {"required": ["condition_id"], "properties": {"condition_id": {"type": "string"}}},
        "else": {"properties": {"condition_id": {"type": "null"}}}
    })
    label: Label
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    text: str = Field(min_length=1)
    condition_id: str | None = Field(default=None, json_schema_extra={"enum": [*CATALOG, None]})


class Record(Strict):
    id: Identifier
    group_id: Identifier
    template_id: Identifier | None = None
    source_id: Identifier
    source_kind: SourceKind
    language: Literal["ar", "en", "mixed"]
    text: Text
    spans: list[Span]

    @model_validator(mode="after")
    def validate_spans(self):
        ends = defaultdict(int)
        conditions = set(find_conditions(self.text))
        for s in sorted(self.spans, key=lambda s: s.start):
            if (s.start >= s.end or s.end > len(self.text)
                    or self.text[s.start:s.end] != s.text or s.text.strip() != s.text):
                raise ValueError(f"{self.id}: invalid offsets or evidence at {s.start}")
            if s.start < ends[s.label]:
                raise ValueError(f"{self.id}: overlapping {s.label} annotations")
            ends[s.label] = s.end
            if s.label == "condition":
                if (s.start, s.end, s.condition_id) not in conditions:
                    raise ValueError(f"{self.id}: condition requires a full, explicit matching alias")
            elif s.condition_id is not None:
                raise ValueError("Never assign a condition_id to a symptom or anatomical site")
        return self


class Dataset(Strict):
    version: Literal["2"]
    synthetic: bool
    records: list[Record] = Field(min_length=3)

    @model_validator(mode="after")
    def no_leaks(self):
        ids, owners, texts = set(), {}, set()
        for record in self.records:
            if record.id in ids:
                raise ValueError("Duplicate record id")
            ids.add(record.id)
            comparison = unicodedata.normalize("NFKC", record.text).casefold()
            comparison = "".join(" " if unicodedata.category(c) in {"Cf", "Cc"} else c for c in comparison)
            normalized = " ".join(comparison.split())
            if not normalized or normalized in texts:
                raise ValueError(f"{record.id}: empty or duplicate normalized example")
            texts.add(normalized)
            if owners.setdefault(record.source_id, record.group_id) != record.group_id:
                raise ValueError(f"{record.id}: same source in different groups")
        if len({r.group_id for r in self.records}) < 3:
            raise ValueError("Need at least three independent groups")
        return self


class Config(Strict):
    dataset: str
    output: str
    synthetic: bool
    model_name: str = "assets/encoder"
    train_layers: int = Field(default=2, ge=0)
    epochs: int = Field(default=5, gt=0)
    patience: int = Field(default=0, ge=0, description="Validation epochs without F1 improvement; 0 disables stopping")
    batch_size: int = Field(default=4, gt=0)
    learning_rate: float = Field(default=3e-5, gt=0)
    head_learning_rate: float = Field(default=5e-4, gt=0)
    max_length: int = Field(default=192, ge=16, le=512)
    context: int = Field(default=24, ge=0)
    accumulation: int = Field(default=4, gt=0)
    seed: int = Field(default=42, ge=0, le=2**31-1)
    validation_fraction: float = Field(default=0.15, gt=0, lt=1)
    test_fraction: float = Field(default=0.15, gt=0, lt=1)
    balance: bool = True
    balance_conditions: bool = True
    split_manifest: str | None = None
    amp: bool = True
    device: Literal["cpu", "cuda", "auto"] = "auto"

    @model_validator(mode="after")
    def valid_setup(self):
        if self.context * 2 >= self.max_length - 2:
            raise ValueError("Context leaves no target tokens")
        if self.test_fraction + self.validation_fraction >= 1:
            raise ValueError("Fractions leave no training set")
        if self.model_name == "tiny-random" and not self.synthetic:
            raise ValueError("The randomly initialized model is for tests only")
        return self


def split_units(records):
    """Connect patient groups transitively through shared template families."""
    parent = {r.group_id: r.group_id for r in records}
    def root(group):
        while parent[group] != group:
            parent[group] = parent[parent[group]]
            group = parent[group]
        return group
    owners = {}
    for record in records:
        if record.template_id:
            other = root(owners.setdefault(record.template_id, record.group_id))
            this = root(record.group_id)
            parent[max(this, other)] = min(this, other)
    return {group: root(group) for group in parent}


def partition(cfg):
    raw = Path(cfg.dataset).read_bytes()
    def unique_keys(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError("Duplicate JSON property")
        return result
    dataset = Dataset.model_validate(json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_keys))
    if dataset.synthetic != cfg.synthetic:
        raise ValueError("Dataset synthetic flag differs from configuration")
    units = split_units(dataset.records)
    if cfg.split_manifest:
        manifest = json.loads(Path(cfg.split_manifest).read_bytes(), object_pairs_hook=unique_keys)
        if not isinstance(manifest, dict) or set(manifest) != set(units):
            raise ValueError("Split manifest must cover exactly the dataset groups")
        records = {"train": [], "validation": [], "test": []}
        owners = {}
        for r in dataset.records:
            name = manifest[r.group_id]
            if name not in records or owners.setdefault(units[r.group_id], name) != name:
                raise ValueError("Invalid split or template leakage in manifest")
            records[name].append(r)
        if not all(records.values()) or not any(r.spans for r in records["train"]):
            raise ValueError("Manifest needs three nonempty splits and training annotations")
        return records, hashlib.sha256(raw).hexdigest()
    groups = sorted(set(units.values()))
    random.Random(cfg.seed).shuffle(groups)
    nv = max(1, round(len(groups) * cfg.validation_fraction))
    nt = max(1, round(len(groups) * cfg.test_fraction))
    if nv + nt >= len(groups):
        raise ValueError("Too few groups for configured fractions")
    capacities = {"train": len(groups)-nv-nt, "validation": nv, "test": nt}
    splits = {name: [] for name in capacities}
    remaining = set(groups)
    if cfg.balance_conditions:
        # Reserve groups for rare conditions first, keeping whole patients together.
        memberships = defaultdict(set)
        for record in dataset.records:
            for span in record.spans:
                if span.condition_id:
                    memberships[span.condition_id].add(units[record.group_id])
        for cid in sorted(memberships, key=lambda c: (len(memberships[c]), c)):
            members = memberships[cid]
            for name, selected in splits.items():
                if len(selected) >= capacities[name] or not members.isdisjoint(selected):
                    continue
                candidate = next((g for g in groups if g in remaining and g in members), None)
                if candidate is not None:
                    selected.append(candidate)
                    remaining.remove(candidate)
    unassigned = iter(g for g in groups if g in remaining)
    for name in ("validation", "test", "train"):
        splits[name].extend(next(unassigned) for _ in range(capacities[name] - len(splits[name])))
    lookup = {g: split for split, names in splits.items() for g in names}
    records = {name: [] for name in splits}
    for r in dataset.records:
        records[lookup[units[r.group_id]]].append(r)
    if not any(r.spans for r in records["train"]):
        raise ValueError("Training partition has no annotations")
    return records, hashlib.sha256(raw).hexdigest()


def save_json(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                          encoding="utf-8")
