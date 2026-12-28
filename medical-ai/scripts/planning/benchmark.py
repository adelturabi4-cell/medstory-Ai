"""Measure actual Qwen inference with no patient inputs. A server is left running only with --keep."""
import argparse
import ctypes
import hashlib
import json
from pathlib import Path
import subprocess
import threading
import time

import httpx

from medstory.local_model import URL, MODEL, completion, select_order
from scripts.planning.download_model import SHA256

OUT = Path("docs/audit/planning")
MODEL_PATH = Path("assets/qwen")/MODEL


def gpu():
    process = subprocess.run(["nvidia-smi","--query-gpu=memory.used,memory.free",
                              "--format=csv,noheader,nounits"],capture_output=True,text=True,timeout=8)
    if process.returncode:
        return None
    used,free = [int(x.strip()) for x in process.stdout.splitlines()[0].split(",")]
    return dict(used_mib=used,free_mib=free)


def ram_available():
    info = (ctypes.c_ulonglong*8)()
    info[0] = ctypes.sizeof(info)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(info):
        raise OSError("Could not read RAM")
    return info[2]//1024**2


def benchmark(device,keep):
    OUT.mkdir(parents=True,exist_ok=True)
    binary = Path("tools/llama-b13729")/device/"llama-server.exe"
    with MODEL_PATH.open("rb") as file:
        if hashlib.file_digest(file,"sha256").hexdigest()!=SHA256:
            raise ValueError("GGUF hash mismatch")
    before = gpu()
    info = dict(device=device,model=MODEL,sha256=SHA256,baseline=before,
                available_ram_mib=ram_available(),probes=[],samples=[])
    if device=="cuda" and before and before["free_mib"]<2450:
        raise RuntimeError("Insufficient GPU headroom for the demo and local model")
    cmd = [str(binary.resolve()),"-m",str(MODEL_PATH.resolve()),"--alias",MODEL,"--host","127.0.0.1",
           "--port","8013","-ngl","99" if device=="cuda" else "0","-c","1024","-np","1",
           "-b","128","-ub","128","-t","4","--no-warmup","--no-webui"]
    log = (OUT/("llama-"+device+".log")).open("w",encoding="utf8")
    start = time.perf_counter()
    proc = subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT)
    stop = threading.Event()
    def monitor():
        while not stop.is_set():
            try:
                info["samples"].append(dict(seconds=round(time.perf_counter()-start,3),gpu=gpu(),
                                            available_ram_mib=ram_available()))
            except (subprocess.SubprocessError,OSError,ValueError):
                pass
            stop.wait(.5)
    worker = threading.Thread(target=monitor,daemon=True)
    worker.start()
    try:
        with httpx.Client(base_url=URL,timeout=3,trust_env=False) as c:
            while time.perf_counter()-start<120:
                if proc.poll() is not None:
                    raise RuntimeError("llama-server exited before readiness")
                try:
                    if c.get("/health").status_code==200:
                        break
                except httpx.HTTPError:
                    pass
                time.sleep(.25)
            else:
                raise TimeoutError("Model load timeout")
        info["load_seconds"] = round(time.perf_counter()-start,3)
        for language,prompt in [("en","Write a short greeting in English."),("ar","اكتب تحية قصيرة باللغة العربية.")]:
            start_probe = time.perf_counter()
            result = completion("<|im_start|>user\n"+prompt+"<|im_end|>\n<|im_start|>assistant\n",
                                'root ::= [a-zA-Z\u0600-\u06ff !.,،]+',32)
            info["probes"].append(dict(language=language,text=result["content"],
                                      seconds=round(time.perf_counter()-start_probe,3),timings=result["timings"]))
        categories = ["documented_condition","organ_function","disease_mechanism","symptom","symptom",
                      "laboratory","lab_education","follow_up"]
        begin = time.perf_counter()
        order = select_order(categories)
        info["order"] = order
        info["order_seconds"] = round(time.perf_counter()-begin,3)
        info["valid_order"] = sorted(order)==list(range(len(categories))) and all(
            categories[i]==categories[n] for i,n in enumerate(order))
        info["success"] = True
        print(json.dumps({k:v for k,v in info.items() if k!="samples"},ensure_ascii=False),flush=True)
    except Exception as exc:
        info["success"] = False
        info["error"] = str(exc)
        raise
    finally:
        stop.set()
        worker.join(timeout=10)
        if not keep or not info.get("success"):
            proc.terminate()
            proc.wait(timeout=15)
        log.close()
        (OUT/("benchmark-"+device+".json")).write_text(json.dumps(info,ensure_ascii=False,indent=2),encoding="utf8")
    if keep:
        print("Local Qwen server is running on port 8013",flush=True)
        try:
            proc.wait()
        finally:
            proc.terminate()


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("device",choices=["cuda","cpu"])
    parser.add_argument("--keep",action="store_true")
    args = parser.parse_args()
    benchmark(args.device,args.keep)
