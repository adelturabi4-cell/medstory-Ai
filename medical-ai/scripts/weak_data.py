"""Compact, source-aware training windows using the existing tokenizer and BIO alignment."""
from collections import Counter
import json
from pathlib import Path
import re

import numpy as np
import torch

from medstory.data import Corpus
from medstory.schema import LABELS, partition, save_json

ROOT = Path("data/external")
PMC, CADEC = 0, 1


def source(record):
    if record.id.startswith("pmc-") and record.group_id.startswith("pmid-"):
        return PMC
    if record.id.startswith("cadec-") and record.group_id.startswith("cadec-"):
        return CADEC
    raise ValueError("Unknown annotation provenance")


def audit(cfg, run):
    parts, digest = partition(cfg)
    reference = json.loads((ROOT/"pmc_report.json").read_bytes())
    assert digest == reference["combined"]["sha256"]
    assert {k:[r.id for r in v] for k,v in parts.items()} == reference["combined"]["ids"]
    assert not set(reference["cadec_reserved_ids"]) & {r.id for v in parts.values() for r in v}
    owners = {}
    for name, records in parts.items():
        for r in records:
            assert owners.setdefault(r.group_id, name) == name
            source(r)
    counts, exclusions, removed = Counter(), [], []
    approved = []
    for r in parts["train"]:
        # Exclude unsupported headers and invalid ratings, retaining all other evidence.
        valid = []
        for s in r.spans:
            if s.label == "pain_severity" and (
                    re.search(r"\d[/\-]$", r.text[max(0,s.start-2):s.start]) or
                    re.match(r"[/\-]\d", r.text[s.end:s.end+2])):
                removed.append(dict(id=r.id, label=s.label, start=s.start, end=s.end, reason="partial_numeric_expression"))
                continue
            valid.append(s)
        if not valid or not re.search(r"[A-Za-z]",r.text):
            exclusions.append(r.id)
            continue
        approved.append(r.model_copy(update={"spans":valid}))
        counts["pmc_automatic" if source(r)==PMC else "cadec_source"] += 1
    parts["train"] = approved
    save_json(run/"audit.json",dict(sha256=digest,source_counts=counts,excluded_records=exclusions,
                                   removed_spans=removed,split_sizes={k:len(v) for k,v in parts.items()},
                                   groups=len(owners),reviewed=False))
    return parts,digest


class Windows:
    """Use compact arrays to avoid millions of nested Python label lists on a laptop."""
    def __init__(self, records, tok, cfg):
        self.records = records
        self.offsets = []
        self.windows = []
        self.pad = tok.pad_token_id
        self.counts = np.zeros((len(LABELS),3),dtype=np.int64)
        for i, record in enumerate(records):
            corpus = Corpus([record],tok,cfg)
            self.offsets.append(np.asarray(corpus.offsets[0],dtype=np.int32))
            for w in corpus.windows:
                w.record = i
                w.ids = np.asarray(w.ids,dtype=np.int32)
                w.labels = np.asarray(w.labels,dtype=np.int8)
                self.windows.append(w)
            self.counts += np.array([[c[j] for j in range(3)] for c in corpus.counts])
        self.sources = np.asarray([source(r) for r in records],dtype=np.int64)

    def batch(self, indices, device):
        windows = [self.windows[i] for i in indices]
        size = (max(len(w.ids) for w in windows)+7)//8*8
        ids = np.full((len(windows),size),self.pad,dtype=np.int64)
        mask = np.zeros_like(ids)
        labels = np.full((len(windows),size,len(LABELS)),-100,dtype=np.int64)
        for i,w in enumerate(windows):
            n = len(w.ids)
            ids[i,:n], mask[i,:n], labels[i,:n] = w.ids, 1, w.labels
        sources = self.sources[[w.record for w in windows]]
        return [torch.from_numpy(x).to(device) for x in (ids,mask,labels,sources)], windows


def weights(counts, device):
    # O is a weak background signal. The CADEC subset never labels five of the heads.
    w = np.ones((2,len(LABELS),3),dtype=np.float32)
    w[PMC,:,0] = .12
    w[PMC,:,1:] = .70
    w[CADEC,:,0] = .05
    for i,label in enumerate(LABELS):
        if label not in ("condition","symptom_type"):
            w[CADEC,i,:] = 0
        # Moderate rebalancing for rare B/I tags, capped to avoid amplifying noise.
        w[:,i,1:] *= np.clip((counts[i,0]/np.maximum(1,counts[i,1:]))**.25,1,4)
    return torch.tensor(w,device=device)


def loss_parts(logits, targets, sources, weight):
    valid = targets != -100
    safe = targets.clamp_min(0)
    factors = weight[sources[:,None,None],torch.arange(len(LABELS),device=targets.device),safe]*valid
    ce = -logits.float().log_softmax(-1).gather(-1,safe.unsqueeze(-1)).squeeze(-1)
    return (ce*factors).sum(), factors.sum()
