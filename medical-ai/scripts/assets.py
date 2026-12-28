"""Optional, explicit asset setup. Never called by the API or training."""
import argparse
import hashlib
from pathlib import Path
import shutil
import urllib.request

ROOT = Path(__file__).resolve().parents[1] / "assets"
REVISION = "45c032ab32cc946ad88a166f7cb282f58c753c2e"
ENCODER = f"https://huggingface.co/distilbert/distilbert-base-multilingual-cased/resolve/{REVISION}/"
OCR = "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/main/"
ASSETS = {
    "encoder": (ENCODER, {
        "config.json": "39282414b0b9ae4c993643b6ba744ce9696f5450",
        "tokenizer.json": "420b0fc31334c64ddf53cc3e9222a6d4c59d0cae",
        "tokenizer_config.json": "2ba5de7675473164e07f3b3531748c9a6f113a2c",
        "vocab.txt": "e837bab60a5d204e29622d127c2dafe508aa0731",
        "model.safetensors": "fcf002be901b9ad708e0df430b8d18deaa4b3fe3519e24e9017a5ee17ca2c228",
    }),
    "tessdata": (OCR, {
        "ara.traineddata": "e3206d3dc87fd50c24a0fb9f01838615911d25168f4e64415244b67d2bb3e729",
        "eng.traineddata": "7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2",
    }),
}


def verify(path, checksum):
    if not path.is_file():
        return False
    if len(checksum) == 40:  # Git blob ID for small, non-LFS repository files
        header = f"blob {path.stat().st_size}\0".encode()
        return hashlib.sha1(header + path.read_bytes()).hexdigest() == checksum
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() == checksum


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("group", choices=ASSETS)
    parser.add_argument("--check", action="store_true", help="Offline verification only")
    args = parser.parse_args()
    url, files = ASSETS[args.group]
    folder = ROOT / args.group
    folder.mkdir(exist_ok=True, parents=True)
    for name, expected in files.items():
        path = folder / name
        if not verify(path, expected):
            if args.check:
                raise SystemExit(f"Missing or invalid: {path}")
            temp = path.with_suffix(".part")
            print(f"Downloading {name}", flush=True)
            with urllib.request.urlopen(url + name, timeout=150) as response, temp.open("wb") as out:
                shutil.copyfileobj(response, out, 1024 * 1024)
            if not verify(temp, expected):
                raise SystemExit(f"Checksum failed: {name}")
            temp.replace(path)
        print(f"Verified {name}", flush=True)
