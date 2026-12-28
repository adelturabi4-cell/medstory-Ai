"""Reproduce the legacy smoke result and run controlled synthetic learning checks.
Run from the project root with python -m scripts.audit_model.
"""
import json
import subprocess
import threading
from pathlib import Path
from types import SimpleNamespace

import torch
from safetensors import safe_open

from medstory.data import Corpus, tokenizer_for
from medstory.engine import Extractor, predict_corpus, train_epoch
from medstory.evidence import decode, metrics
from medstory.model import Tagger
from medstory.schema import Config, LABELS, Record, Span, partition, save_json

OUT = Path("docs/audit")
LEGACY = Path("runs/smoke/fixture-at-training.json")


def check_checkpoint():
    extractor = Extractor("runs/smoke", "cuda")
    cfg = extractor.cfg.model_copy(update={"dataset": str(LEGACY)})
    splits, digest = partition(cfg)
    assert digest == extractor.meta["dataset_sha256"]
    result = {}
    for name in ("train", "validation"):
        corpus = Corpus(splits[name], extractor.tokenizer, cfg)
        guesses = predict_corpus(extractor.model, corpus, cfg.batch_size, extractor.device)
        gold = []
        for i, record in enumerate(corpus.records):
            tags = [tag for w in corpus.windows if w.record == i
                    for tag in w.labels[w.left:w.left+w.count]]
            gold.append(decode(record.text, corpus.offsets[i], tags, [[1]*len(LABELS)]*len(tags)))
        result[name] = dict(actual=metrics(corpus.records, guesses), oracle=metrics(corpus.records, gold))
    assert result["validation"]["actual"]["micro"] == extractor.meta["validation"]["micro"]
    return result


def examples():
    # Four independently written engineering fixtures. Explicit condition names and
    # symptoms are separate statements. All annotated entities have exact source spans.
    rows = [
        ("en", "CKD. Mild pain in left knee for two days.",
         ["knee", "pain", "left knee", "Mild", "for two days", "", "CKD"], "ckd"),
        ("ar", "احتشاء عضلة القلب. ألم في الصدر ٤/١٠ يمتد إلى الكتف.",
         ["الصدر", "ألم", "الصدر", "٤/١٠", "", "يمتد إلى الكتف", "احتشاء عضلة القلب"], "myocardial_infarction"),
        ("en", "Possible ischemic stroke. Numbness in right hand.",
         ["hand", "Numbness", "right hand", "", "", "", "ischemic stroke"], "ischemic_stroke"),
        ("ar", "السكري من النوع الثاني. عطش منذ يومين.",
         ["", "عطش", "", "", "منذ يومين", "", "السكري من النوع الثاني"], "t2d"),
    ]
    records = []
    for i,(lang,text,values,cid) in enumerate(rows):
        spans = []
        for label, value in zip(LABELS,values,strict=True):
            if value:
                a = text.index(value)
                spans.append(Span(label=label, start=a, end=a+len(value), text=value,
                                  condition_id=cid if label=="condition" else None))
        records.append(Record(id=f"qa-{i}", group_id=f"qa-{i}", source_id=f"qa-{i}",
                              source_kind="document", language=lang, text=text, spans=spans))
    return records


def sample_gpu(done, samples):
    while not done.is_set():
        row = subprocess.check_output(["nvidia-smi", "--query-gpu=utilization.gpu,memory.used",
                                       "--format=csv,noheader,nounits"], text=True)
        samples.append([int(x) for x in row.strip().split(",")])
        done.wait(.5)


def experiment():
    cfg = Config(dataset="in-memory", output="unused", synthetic=True, accumulation=1)
    tok = tokenizer_for(cfg.model_name)
    torch.manual_seed(cfg.seed)
    model = Tagger.initialize(cfg, tok)
    with safe_open("assets/encoder/model.safetensors", framework="pt") as weights:
        for name, param in model.encoder.named_parameters():
            assert torch.equal(param.detach(), weights.get_tensor("distilbert."+name)), name
    corpus = Corpus(examples(), tok, cfg)
    torch.set_num_threads(2)
    ids, mask, targets, _ = next(iter(corpus.loader(4)))
    model.eval()
    with torch.no_grad():
        cpu = model(ids, mask)
        altered = ids.clone()
        altered[mask == 0] = tok.unk_token_id
        assert torch.allclose(cpu[mask.bool()], model(altered, mask)[mask.bool()], atol=1e-5)
    torch.cuda.reset_peak_memory_stats()
    model = model.cuda().eval()
    with torch.no_grad():
        delta = (cpu - model(ids.cuda(), mask.cuda()).cpu()).abs().max().item()
    assert delta < .002
    params = [p for p in model.encoder.parameters() if p.requires_grad]
    optim = torch.optim.AdamW([dict(params=params, lr=cfg.learning_rate),
                               dict(params=model.classifier.parameters(), lr=cfg.head_learning_rate)],
                              foreach=False, weight_decay=.01)
    frozen = model.encoder.embeddings.word_embeddings.weight[17].detach().clone()
    block = params[0].detach().clone()
    head = model.classifier.weight.detach().clone()
    weights = corpus.weights().cuda()
    samples, curve = [], []
    done = threading.Event()
    monitor = threading.Thread(target=sample_gpu, args=(done,samples),daemon=True)
    monitor.start()
    try:
        for step in range(201):
            if step:
                torch.manual_seed(cfg.seed + step)
                loss = train_epoch(model, corpus, cfg, optim, weights, torch.device("cuda"), step)
            if step in (0,1,3,5,10) or step%10 == 0:
                preds = predict_corpus(model, corpus, 4, torch.device("cuda"))
                score = metrics(corpus.records,preds)["micro"]
                curve.append(dict(step=step, train_loss=loss if step else None, **score))
                if score["f1"] == 1:
                    break
    finally:
        done.set()
        monitor.join()
    assert torch.equal(frozen,model.encoder.embeddings.word_embeddings.weight[17])
    changes = [float((v.detach()-w).abs().max()) for v,w in [(params[0],block),(model.classifier.weight,head)]]
    assert min(changes)>0
    # Stress one configured full-length microbatch, with optimizer state already allocated.
    large = torch.full((4,192),tok.unk_token_id,device="cuda")
    model.train()
    with torch.autocast("cuda",dtype=torch.bfloat16):
        objective = model(large,torch.ones_like(large)).float().square().mean()
    objective.backward()
    return dict(curve=curve, shape=list(cpu.shape), vocab=len(tok), cpu_cuda_max_abs=delta,
                frozen_row_unchanged=True, updated_block_and_head_max_abs=changes,
                gpu_sample_count=len(samples), gpu_peak_util_percent=max(s[0] for s in samples),
                board_peak_mib=max(s[1] for s in samples), stress_allocated_bytes=torch.cuda.max_memory_allocated(),
                stress_reserved_bytes=torch.cuda.max_memory_reserved(), architecture=model.encoder.config.model_type)


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    report = dict(legacy=check_checkpoint(), overfit=experiment())
    save_json(OUT/"model-experiment.json", report)
    print(json.dumps(report["overfit"], indent=2))
