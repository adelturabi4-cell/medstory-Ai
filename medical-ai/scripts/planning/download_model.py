"""Fetch only the pinned Qwen GGUF. Resume partial downloads and check the full hash."""
import hashlib
from pathlib import Path
import time

import requests

ROOT = Path("assets/qwen")
NAME = "qwen2.5-3b-instruct-q4_k_m.gguf"
REVISION = "7dabda4d13d513e3e842b20f0d435c732f172cbe"
URL = f"https://huggingface.co/Qwen/Qwen2.5-3B-Instruct-GGUF/resolve/{REVISION}/{NAME}"
SHA256 = "626b4a6678b86442240e33df819e00132d3ba7dddfe1cdc4fbb18e0a9615c62d"
SIZE = 2104932768


def run():
    ROOT.mkdir(parents=True,exist_ok=True)
    dest = ROOT/NAME
    partial = ROOT/(NAME+".part")
    if dest.exists():
        if hashlib.file_digest(dest.open("rb"),"sha256").hexdigest()!=SHA256:
            raise ValueError("Existing GGUF hash mismatch")
        return
    session = requests.Session()
    started = time.monotonic()
    failures = 0
    while not partial.exists() or partial.stat().st_size<SIZE:
        start = partial.stat().st_size if partial.exists() else 0
        end = min(SIZE-1,start+32*1024**2-1)
        try:
            with session.get(URL,headers={"Range":f"bytes={start}-{end}"},stream=True,timeout=(20,90)) as r:
                r.raise_for_status()
                if r.status_code!=206 or r.headers.get("Content-Range")!=f"bytes {start}-{end}/{SIZE}":
                    raise ValueError("Unexpected range response")
                with partial.open("ab") as out:
                    for chunk in r.iter_content(1024**2):
                        out.write(chunk)
            failures = 0
            print(partial.stat().st_size,round(time.monotonic()-started,1),flush=True)
        except requests.RequestException as e:
            failures += 1
            if failures>=4:
                raise
            print(type(e).__name__,flush=True)
            time.sleep(2)
    with partial.open("rb") as f:
        if hashlib.file_digest(f,"sha256").hexdigest()!=SHA256:
            raise ValueError("Model digest mismatch")
    partial.rename(dest)
    print("Verified GGUF",SHA256)


if __name__=="__main__":
    run()
