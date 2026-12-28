"""Download pinned official llama.cpp binaries into the local workspace."""
from pathlib import Path
import hashlib
import zipfile

import requests

ROOT = Path("tools/llama-b13729")
URL = "https://github.com/ggml-org/llama.cpp/releases/download/b13729/"
PACKAGES = {
    "llama-b13729-bin-win-cuda-12.4-x64.zip": "26377c007dbbbff7406965080f86945ebed141435567a11467a517468c1f29f3",
    "cudart-llama-bin-win-cuda-12.4-x64.zip": "8c79a9b226de4b3cacfd1f83d24f962d0773be79f1e7b75c6af4ded7e32ae1d6",
    "llama-b13729-bin-win-cpu-x64.zip": "3b6294cce190079e62d8d331557991d0ce88108451f1d34b4b187679eb6e1f4a"
}


def run(only=None):
    ROOT.mkdir(parents=True,exist_ok=True)
    for name,digest in PACKAGES.items():
        if only and only not in name:
            continue
        archive = ROOT/name
        if not archive.exists():
            with requests.get(URL+name,timeout=(30,120),stream=True) as response:
                response.raise_for_status()
                with archive.with_suffix(".part").open("wb") as file:
                    for chunk in response.iter_content(1024**2):
                        file.write(chunk)
            archive.with_suffix(".part").rename(archive)
        with archive.open("rb") as file:
            if hashlib.file_digest(file,"sha256").hexdigest()!=digest:
                raise ValueError("Unexpected package hash")
        target = ROOT/("cpu" if "cpu" in name else "cuda")
        target.mkdir(exist_ok=True)
        with zipfile.ZipFile(archive) as package:
            for entry in package.infolist():
                base = Path(entry.filename).name
                if base.lower().endswith(".dll") or base in ("llama-server.exe","llama-cli.exe","LICENSE"):
                    (target/base).write_bytes(package.read(entry))
        print(name,archive.stat().st_size,flush=True)


if __name__=="__main__":
    import sys
    run(sys.argv[1] if len(sys.argv)>1 else None)
