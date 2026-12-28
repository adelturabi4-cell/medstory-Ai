"""Controlled weak-supervision experiment. Uses no production training or serving paths."""
import argparse
from collections import Counter
import gc
import json
from pathlib import Path
import shutil
import time

import numpy as np
import torch
from filelock import FileLock

from medstory.data import tokenizer_for
from medstory.evidence import metrics, raw_spans, postprocess
from medstory.model import Tagger
from medstory.schema import Config, LABELS, save_json
from scripts.weak_data import audit, Windows, weights, loss_parts, source


def optimizer(model,cfg):
    return torch.optim.AdamW([
        dict(params=[p for p in model.encoder.parameters() if p.requires_grad],lr=cfg.learning_rate),
        dict(params=model.classifier.parameters(),lr=cfg.head_learning_rate)
    ],weight_decay=.01,foreach=False)


def update(model, opt, data, indices, weight, batch):
    opt.zero_grad(set_to_none=True)
    numerator, denominator = 0., 0.
    for start in range(0,len(indices),batch):
        (ids,mask,targets,sources),_ = data.batch(indices[start:start+batch],"cuda")
        with torch.autocast("cuda",dtype=torch.bfloat16):
            logits = model(ids,mask)
        loss, mass = loss_parts(logits,targets,sources,weight)
        loss.backward()
        numerator += loss.item()
        denominator += mass.item()
    if denominator <= 0:
        raise ValueError("No supervised tokens")
    for p in model.parameters():
        if p.grad is not None:
            p.grad.div_(denominator)
    torch.nn.utils.clip_grad_norm_(model.parameters(),1.,error_if_nonfinite=True)
    opt.step()
    return numerator, denominator


def retry(fn, batch, opt=None):
    while True:
        try:
            return fn(batch),batch
        except torch.cuda.OutOfMemoryError:
            if batch == 1:
                raise
            if opt:
                opt.zero_grad(set_to_none=True)
            batch = max(1,batch//2)
            print("Reducing GPU microbatch to",batch,flush=True)
        gc.collect()
        torch.cuda.empty_cache()


def smoke(cfg,tok,records,run):
    subset = [r for r in records if source(r)==1][:4]+[r for r in records if source(r)==0][:32]
    data = Windows(subset,tok,cfg)
    initial = Tagger.initialize(cfg,tok).cuda()
    opt = optimizer(initial,cfg)
    initial.train()
    head = initial.classifier.weight.detach().clone()
    wt = weights(data.counts,"cuda")
    torch.cuda.reset_peak_memory_stats()
    indices = sorted(range(len(data.windows)), key=lambda i:len(data.windows[i].ids), reverse=True)
    batch = cfg.batch_size
    losses = []
    started = time.perf_counter()
    for step in range(5):
        selected = indices[step*32:step*32+32] or indices[:32]
        (a,b),batch = retry(lambda n:update(initial,opt,data,selected,wt,n),batch,opt)
        losses.append(a/b)
    assert not torch.equal(head,initial.classifier.weight)
    dest = run/"smoke"
    dest.mkdir(exist_ok=False)
    initial.save(dest,tok)
    restored = Tagger.restore(dest,cfg,torch.device("cuda"))
    assert torch.equal(restored.classifier.weight,initial.classifier.weight)
    stats = dict(records=len(subset),losses=losses,batch_size=batch,seconds=time.perf_counter()-started,
                 peak_bytes=torch.cuda.max_memory_allocated(),device=torch.cuda.get_device_name(),
                 checkpoint_reload=True)
    save_json(run/"smoke.json",stats)
    print("SMOKE PASSED",stats,flush=True)
    return batch


@torch.inference_mode()
def evaluate(model,data,weight,batch,details=False):
    model.eval()
    tags = [np.empty((len(o),len(LABELS)),dtype=np.int8) for o in data.offsets]
    confidence = [np.empty(t.shape,dtype=np.float32) for t in tags]
    numerator, denominator = 0.,0.
    for i in range(0,len(data.windows),batch):
        (ids,mask,targets,sources), windows = data.batch(range(i,min(i+batch,len(data.windows))),"cuda")
        with torch.autocast("cuda",dtype=torch.bfloat16):
            logits = model(ids,mask)
        loss,mass = loss_parts(logits,targets,sources,weight)
        numerator += loss.item()
        denominator += mass.item()
        probs,classes = logits.float().softmax(-1).max(-1)
        classes,probs = classes.cpu().numpy(),probs.cpu().numpy()
        for j,w in enumerate(windows):
            sl = slice(w.first,w.first+w.count)
            center = slice(w.left,w.left+w.count)
            tags[w.record][sl] = classes[j,center]
            confidence[w.record][sl] = probs[j,center]
    raw, constrained, rejected = [],[],Counter()
    errors = []
    for i,r in enumerate(data.records):
        candidates = raw_spans(r.text,data.offsets[i].tolist(),tags[i].tolist(),confidence[i].tolist())
        accepted, dropped = postprocess(r.text,candidates)
        raw.append(candidates)
        constrained.append(accepted)
        rejected.update(x["reason"] for x in dropped)
        if details:
            gold = {(s.label,s.start,s.end) for s in r.spans}
            found = {(s["label"],s["start"],s["end"]) for s in accepted}
            for label,a,b in sorted(gold ^ found):
                errors.append(dict(record_id=r.id,source="PMC" if source(r)==0 else "CADEC",
                                   label=label,start=a,end=b,kind="FN" if (label,a,b) in gold else "FP",
                                   text=r.text[a:b]))
    result = dict(loss=numerator/denominator,raw=metrics(data.records,raw),
                  constrained=metrics(data.records,constrained),rejected=rejected)
    for src,name in [(0,"pmc_automatic"),(1,"cadec_source")]:
        idx = [i for i,r in enumerate(data.records) if source(r)==src]
        rows = [data.records[i] for i in idx]
        result[name] = dict(raw=metrics(rows,[raw[i] for i in idx]),
                            constrained=metrics(rows,[constrained[i] for i in idx]))
    return result,errors


def train(cfg,run):
    torch.set_num_threads(2)
    if not torch.cuda.is_available() or not torch.cuda.is_bf16_supported():
        raise RuntimeError("CUDA BF16 required")
    torch.manual_seed(cfg.seed)
    parts,digest = audit(cfg,run)
    tok = tokenizer_for(cfg.model_name)
    batch = smoke(cfg,tok,parts["train"],run)
    gc.collect()
    torch.cuda.empty_cache()
    torch.manual_seed(cfg.seed)
    model = Tagger.initialize(cfg,tok).cuda()
    opt = optimizer(model,cfg)
    print("Preparing compact training and validation windows",flush=True)
    train_data = Windows(parts["train"],tok,cfg)
    val_data = Windows(parts["validation"],tok,cfg)
    weight = weights(train_data.counts,"cuda")
    save_json(run/"weights.json",dict(labels=LABELS,source_order=["pmc","cadec"],
                                      weights=weight.tolist(),counts=train_data.counts.tolist()))
    effective = cfg.batch_size*cfg.accumulation
    best, best_epoch = -1.,0
    history = []
    torch.cuda.reset_peak_memory_stats()
    for epoch in range(1,cfg.epochs+1):
        model.train()
        torch.manual_seed(cfg.seed+epoch)
        order = torch.randperm(len(train_data.windows),generator=torch.Generator().manual_seed(cfg.seed+epoch)).tolist()
        total, mass = 0.,0.
        start = time.monotonic()
        for i in range(0,len(order),effective):
            indices = order[i:i+effective]
            (loss,amount),batch = retry(lambda n:update(model,opt,train_data,indices,weight,n),batch,opt)
            total += loss
            mass += amount
            if i%(effective*25)==0 or i+effective>=len(order):
                progress = dict(epoch=epoch,windows=min(i+effective,len(order)),total=len(order),
                                loss=total/mass,seconds=time.monotonic()-start,batch=batch,
                                peak_bytes=torch.cuda.max_memory_allocated())
                save_json(run/"progress.json",progress)
                print("STEP",json.dumps(progress),flush=True)
        print("VALIDATION",epoch,flush=True)
        (validation,_),batch = retry(lambda n:evaluate(model,val_data,weight,n),batch)
        score = validation["constrained"]["micro"]["f1"]
        folder = run/f"epoch-{epoch:04d}"
        folder.mkdir(exist_ok=False)
        model.save(folder,tok)
        torch.save(opt.state_dict(),folder/"optimizer.pt")
        save_json(folder/"validation.json",validation)
        if score>best:
            best,best_epoch = score,epoch
            temp = run/"best.tmp"
            save_json(temp,dict(epoch=epoch,checkpoint=folder.name,f1=best))
            temp.replace(run/"best.json")
        row = dict(epoch=epoch,train_loss=total/mass,validation_loss=validation["loss"],
                   precision=validation["constrained"]["micro"]["precision"],
                   recall=validation["constrained"]["micro"]["recall"],f1=score,
                   macro_f1=validation["constrained"]["macro"]["f1"],
                   raw_f1=validation["raw"]["micro"]["f1"],batch=batch,
                   seconds=time.monotonic()-start,peak_bytes=torch.cuda.max_memory_allocated())
        history.append(row)
        save_json(run/"history.json",history)
        save_json(folder/"experiment.json",dict(config=cfg.model_dump(),dataset_sha256=digest,
                   epoch=epoch,best_epoch=best_epoch,reviewed=False,experimental=True))
        print("EPOCH",json.dumps(row),flush=True)
        if epoch-best_epoch>=cfg.patience:
            break
    del model,opt,train_data,val_data
    gc.collect()
    torch.cuda.empty_cache()
    shutil.copytree(run/f"epoch-{best_epoch:04d}",run/"best",ignore=shutil.ignore_patterns("optimizer.pt"))
    model = Tagger.restore(run/"best",cfg,torch.device("cuda"))
    test = Windows(parts["test"],tok,cfg)
    (result,errors),batch = retry(lambda n:evaluate(model,test,weight,n,True),batch)
    save_json(run/"test.json",result)
    with (run/"errors.jsonl").open("w",encoding="utf8") as out:
        for entry in errors:
            out.write(json.dumps(entry,ensure_ascii=False)+"\n")
    print("COMPLETE",best_epoch,result["constrained"]["micro"],flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config",default="configs/weak_supervision.json")
    parser.add_argument("--output")
    args = parser.parse_args()
    cfg = Config.model_validate_json(Path(args.config).read_bytes())
    if args.output:
        cfg = cfg.model_copy(update={"output":args.output})
    run = Path(cfg.output)
    run.mkdir(parents=True,exist_ok=False)
    with FileLock(str(run/".lock"),timeout=0):
        train(cfg,run)


if __name__=="__main__":
    main()
