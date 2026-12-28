"""Command line interface. Run from the workspace root with python -m medstory."""
import argparse
import json
from pathlib import Path
import sys

from .schema import Config


def main():
    parser = argparse.ArgumentParser(prog="python -m medstory")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("validate", "train"):
        p = commands.add_parser(name)
        p.add_argument("--config", default="configs/train.json")
        p.add_argument("--dataset")
        p.add_argument("--model-name", help="Local DistilBERT model directory")
        p.add_argument("--output")
        p.add_argument("--device", choices=["auto", "cpu", "cuda"])
        for field in ("epochs", "batch_size", "learning_rate", "head_learning_rate", "train_layers",
                      "max_length", "context", "accumulation", "seed"):
            p.add_argument("--" + field.replace("_", "-"), type=float if "rate" in field else int)
        if name == "train":
            p.add_argument("--resume", action="store_true")
    for name in ("infer", "evaluate"):
        p = commands.add_parser(name)
        p.add_argument("--run", default="runs/production")
        p.add_argument("--which", choices=["best", "last"], default="best")
        p.add_argument("--device", choices=["auto", "cpu", "cuda"], default="auto")
        if name == "infer":
            p.add_argument("--baseline", action="store_true")
            src = p.add_mutually_exclusive_group(required=True)
            src.add_argument("--text")
            src.add_argument("--file", help="Local UTF-8 text")
        else:
            p.add_argument("--dataset")
            p.add_argument("--split", choices=["validation", "test"], default="validation")
    args = parser.parse_args()
    if args.command == "infer":
        text = args.text if args.text is not None else Path(args.file).read_text(encoding="utf-8")
        if args.baseline:
            from .evidence import baseline
            return dict(mode="baseline_rules", synthetic=None, mentions=baseline(text))
    from .engine import Extractor, prepare, summary, train
    if args.command in ("train", "validate"):
        cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))
        cfg.update({k: v for k, v in vars(args).items() if k in Config.model_fields and v is not None})
        config = Config.model_validate(cfg)
        if args.command == "validate":
            return dict(synthetic=config.synthetic, splits=summary(prepare(config)[0]))
        return train(config, args.resume)
    extractor = Extractor(args.run, args.device, args.which)
    if args.command == "evaluate":
        return extractor.evaluate(args.split, args.dataset)
    return dict(mode="synthetic_demo" if extractor.cfg.synthetic else "trained",
                synthetic=extractor.cfg.synthetic, mentions=extractor.extract(text))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        print(json.dumps(main(), ensure_ascii=False, indent=2))
    except (ValueError, OSError) as error:
        raise SystemExit(str(error)) from None
