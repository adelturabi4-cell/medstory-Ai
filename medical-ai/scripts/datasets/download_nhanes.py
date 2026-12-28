"""Fetch the requested public-use releases only. See docs/NHANES.md for terms."""
import hashlib
import json
from pathlib import Path
from urllib.request import urlopen

ROOT = Path("data/nhanes")
BASE = "https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public"
FILES = {name:2017 for name in ("BIOPRO_J","GHB_J","GLU_J","ALB_CR_J","CBC_J","TCHOL_J","HDL_J","TRIGLY_J")}
FILES["SSTROP_A"] = 1999


def download():
    raw = ROOT/"raw"
    raw.mkdir(parents=True,exist_ok=True)
    manifest = {}
    for name,year in FILES.items():
        for ext in ("htm","xpt"):
            file = raw/f"{name}.{ext}"
            url = f"{BASE}/{year}/DataFiles/{file.name}"
            if not file.exists():
                with urlopen(url,timeout=60) as response:
                    payload = response.read(12_000_000)
                if ext=="xpt" and not payload.startswith(b"HEADER RECORD"):
                    raise ValueError(f"Invalid XPT response {name}")
                if ext=="htm" and name.encode() not in payload:
                    raise ValueError(f"Invalid codebook {name}")
                file.write_bytes(payload)
            data = file.read_bytes()
            manifest[file.name] = dict(url=url,sha256=hashlib.sha256(data).hexdigest(),bytes=len(data))
            print(file.name,len(data),flush=True)
    (ROOT/"sources.json").write_text(json.dumps(manifest,indent=2),encoding="utf8")


if __name__=="__main__":
    download()
