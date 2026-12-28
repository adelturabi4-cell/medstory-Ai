"""Training, evaluation, checkpoint recovery and offline inference."""
from contextlib import nullcontext
import json
from pathlib import Path
from types import SimpleNamespace

import torch
from filelock import FileLock

from .data import Corpus, tokenizer_for
from .evidence import baseline, raw_spans, postprocess, metrics
from .model import Tagger, weighted_loss_parts
from .schema import Config, LABELS, partition, save_json
from .conditions import CATALOG


def choose_device(request):
    if request == "auto":
        request = "cuda" if torch.cuda.is_available() else "cpu"
    if request == "cuda" and not torch.cuda.is_available():
        raise RuntimeError("CUDA requested but unavailable")
    return torch.device(request)


def prepare(cfg, tokenizer=None):
    records, fingerprint = partition(cfg)
    tok = tokenizer if tokenizer is not None else tokenizer_for(cfg.model_name)
    splits = {k: Corpus(v, tok, cfg) for k, v in records.items()}
    if any(not c.windows for c in splits.values()):
        raise ValueError("A dataset partition is empty after tokenization")
    return splits, tok, fingerprint


def summary(splits):
    return {key: dict(records=len(c.records), windows=len(c.windows),
                      languages={lang: sum(r.language == lang for r in c.records) for lang in ("ar","en","mixed")},
                      bio={label: [c.counts[h][i] for i in range(3)] for h,label in enumerate(LABELS)},
                      groups=len({r.group_id for r in c.records}),
                      condition_mentions={cid: sum(s.condition_id == cid for r in c.records
                                                   for s in r.spans) for cid in CATALOG},
                      spans={label: c.counts[h][1] for h, label in enumerate(LABELS)})
            for key, c in splits.items()}


@torch.inference_mode()
def predict_corpus(model, corpus, batch_size, device, diagnostics=None):
    model.eval()
    tags, scores = ([[None] * len(offsets) for offsets in corpus.offsets] for _ in range(2))
    for ids, mask, _, windows in corpus.loader(batch_size):
        logits = model(ids.to(device), mask.to(device))
        probs, classes = logits.float().softmax(-1).max(-1)
        if not torch.isfinite(probs).all():
            raise ValueError("Nonfinite model predictions")
        for i, w in enumerate(windows):
            central = slice(w.left, w.left + w.count)
            target = slice(w.first, w.first + w.count)
            tags[w.record][target] = classes[i, central].tolist()
            scores[w.record][target] = probs[i, central].tolist()
    predictions = []
    for r, offsets, tag, score in zip(corpus.records, corpus.offsets, tags, scores, strict=True):
        candidates = raw_spans(r.text, offsets, tag, score)
        accepted, rejected = postprocess(r.text, candidates)
        if diagnostics is not None:
            diagnostics.append(dict(raw=candidates, rejected=rejected))
        predictions.append(accepted)
    return predictions


def checkpoint(run, which="best"):
    pointer = json.loads((Path(run) / "state.json").read_text(encoding="utf-8"))
    folder = Path(run) / f"epoch-{int(pointer[which]):04d}"
    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
    if meta["labels"] != list(LABELS) or meta["version"] != 2:
        raise ValueError("Incompatible checkpoint")
    return folder, meta, Config.model_validate(meta["config"])


class Extractor:
    def __init__(self, run, device="auto", which="best"):
        self.folder, self.meta, self.cfg = checkpoint(run, which)
        self.device = choose_device(device)
        self.tokenizer = tokenizer_for(str(self.folder))
        self.model = Tagger.restore(self.folder, self.cfg, self.device)

    def extract(self, text):
        data = Corpus([SimpleNamespace(text=text, spans=[])], self.tokenizer, self.cfg)
        return predict_corpus(self.model, data, self.cfg.batch_size, self.device)[0]

    def evaluate(self, split, dataset=None):
        cfg = self.cfg.model_copy(update={"dataset": dataset}) if dataset else self.cfg
        if dataset is None and cfg.synthetic and (self.folder.parent / "fixture-at-training.json").exists():
            cfg = cfg.model_copy(update={"dataset": str(self.folder.parent / "fixture-at-training.json")})
        records, fingerprint = partition(cfg)
        if fingerprint != self.meta["dataset_sha256"]:
            raise ValueError("Dataset changed. Cannot reproduce the original held-out partition.")
        if "split_ids" in self.meta and self.meta["split_ids"][split] != [r.id for r in records[split]]:
            raise ValueError("Partition differs from checkpoint manifest")
        corpus = Corpus(records[split], self.tokenizer, cfg)
        predictions = predict_corpus(self.model, corpus, cfg.batch_size, self.device)
        result = dict(split=split, synthetic=cfg.synthetic, epoch=self.meta["epoch"],
                      model=metrics(corpus.records, predictions),
                      baseline_rules=metrics(corpus.records, [baseline(r.text) for r in corpus.records]))
        save_json(self.folder / f"{split}.metrics.json", result)
        return result


def train_epoch(model, corpus, cfg, optimizer, weights, device, epoch):
    model.train()
    batches = corpus.loader(cfg.batch_size, shuffle=True, seed=cfg.seed + epoch)
    optimizer.zero_grad(set_to_none=True)
    total_loss = total_weight = group_weight = 0.
    use_amp = cfg.amp and device.type == "cuda" and torch.cuda.is_bf16_supported()
    for i, (ids, mask, targets, _) in enumerate(batches):
        with torch.autocast("cuda", dtype=torch.bfloat16) if use_amp else nullcontext():
            logits = model(ids.to(device), mask.to(device))
            numerator, denominator = weighted_loss_parts(logits, targets.to(device), weights)
        if not torch.isfinite(numerator):
            raise ValueError("Training stopped due to nonfinite loss")
        numerator.backward()
        weight = denominator.item()
        group_weight += weight
        total_weight += weight
        total_loss += numerator.item()
        if (i+1) % cfg.accumulation == 0 or i+1 == len(batches):
            for param in model.parameters():
                if param.grad is not None:
                    param.grad.div_(group_weight)
            group_weight = 0.
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1., error_if_nonfinite=True)
            optimizer.step()
            optimizer.zero_grad(set_to_none=True)
    return total_loss / total_weight


def train(cfg, resume=False):
    run = Path(cfg.output)
    run.mkdir(parents=True, exist_ok=True)
    with FileLock(str(run / ".train.lock"), timeout=0):
        return _train(cfg, resume)


def _train(cfg, resume):
    run = Path(cfg.output)
    if not resume and (run / "state.json").exists():
        raise ValueError("Existing run. Use --resume or a fresh --output directory.")
    device = choose_device(cfg.device)
    torch.manual_seed(cfg.seed)
    saved = checkpoint(run, "last") if resume else None
    splits, tok, fingerprint = prepare(cfg, tokenizer_for(str(saved[0])) if resume else None)
    membership = {name: [r.id for r in corpus.records] for name, corpus in splits.items()}
    report = summary(splits)
    missing = [k for k, n in report["train"]["spans"].items() if not n]
    if not cfg.synthetic:
        missing.extend(cid for cid,n in report["train"]["condition_mentions"].items() if not n)
        missing.extend(lang for lang in ("ar","en") if not report["train"]["languages"][lang])
    if missing and not cfg.synthetic:
        raise ValueError(f"Missing training labels {missing}. Check annotations and group split.")
    print(json.dumps(report), flush=True)
    start, best_score, best_epoch = 1, -1., 0
    if resume:
        folder, meta, previous = saved
        ignore = {"epochs", "device", "dataset", "output"}
        if (cfg.model_dump(exclude=ignore) != previous.model_dump(exclude=ignore)
                or fingerprint != meta["dataset_sha256"]
                or membership != meta.get("split_ids", membership)):
            raise ValueError("Resume requires matching data, seed and model hyperparameters")
        start = meta["epoch"] + 1
        best_score, best_epoch = meta["best_score"], meta["best_epoch"]
        if start > cfg.epochs:
            raise ValueError("All configured epochs completed. Increase --epochs to continue.")
        model = Tagger.restore(folder, cfg, device)
    else:
        model = Tagger.initialize(cfg, tok).to(device)
    optim = torch.optim.AdamW([
        dict(params=[p for p in model.encoder.parameters() if p.requires_grad], lr=cfg.learning_rate),
        dict(params=model.classifier.parameters(), lr=cfg.head_learning_rate),
    ], weight_decay=.01, foreach=False)
    if resume:
        optim.load_state_dict(torch.load(folder / "optimizer.pt", map_location="cpu", weights_only=True))
    weights = splits["train"].weights() if cfg.balance else torch.ones(len(LABELS), 3)
    weights = weights.to(device)
    run.mkdir(parents=True, exist_ok=True)
    save_json(run / "split_summary.json", report)
    properties = dict(device=str(device), trainable=sum(p.numel() for p in model.parameters() if p.requires_grad),
                      total=sum(p.numel() for p in model.parameters()), synthetic=cfg.synthetic,
                      bf16=bool(device.type == "cuda" and cfg.amp and torch.cuda.is_bf16_supported()))
    print(json.dumps(properties), flush=True)
    for epoch in range(start, cfg.epochs + 1):
        torch.manual_seed(cfg.seed + epoch)
        loss = train_epoch(model, splits["train"], cfg, optim, weights, device, epoch)
        val = splits["validation"]
        scores = metrics(val.records, predict_corpus(model, val, cfg.batch_size, device))
        if scores["micro"]["f1"] > best_score:
            best_score, best_epoch = scores["micro"]["f1"], epoch
        folder = run / f"epoch-{epoch:04d}"
        folder.mkdir(exist_ok=True)
        model.save(folder, tok)
        torch.save(optim.state_dict(), folder / "optimizer.pt")
        peak = torch.cuda.max_memory_allocated() if device.type == "cuda" else None
        save_json(folder / "meta.json", dict(version=2, epoch=epoch, labels=LABELS, train_loss=loss,
                  validation=scores, best_epoch=best_epoch, best_score=best_score,
                  dataset_sha256=fingerprint, split_ids=membership, config=cfg.model_dump(), runtime=properties,
                  peak_allocated_bytes=peak))
        # Expose completed checkpoints only, including after an interrupted write.
        temp = run / "state.json.tmp"
        save_json(temp, dict(last=epoch, best=best_epoch))
        temp.replace(run / "state.json")
        print(json.dumps(dict(epoch=epoch, train_loss=loss, validation=scores["micro"],
                              peak_allocated_bytes=peak)), flush=True)
        if cfg.patience and epoch - best_epoch >= cfg.patience:
            break
    return {"run": str(run), "best_epoch": best_epoch, "synthetic": cfg.synthetic}
