"""Fetch only the pinned CSIRO distribution after verifying the published terms."""
import hashlib
import requests
from .import_real import HASH, ROOT


def main():
    url = "https://data.csiro.au/dap/ws/v2/collections/62387/data"
    response = requests.get(url, timeout=30)
    response.raise_for_status()
    meta = response.json()
    if meta["licence"] != "Creative Commons Attribution 4.0 International Licence":
        raise ValueError("Check source license before downloading")
    entry = next(f for f in meta["file"] if f["id"] == 74748162 and f["filename"] == "data.zip")
    source = entry["presignedLink"]["href"]
    if not source.startswith("https://s3.data.csiro.au/") or entry["fileSize"] != 3103851:
        raise ValueError("Unexpected source or archive size")
    result = requests.get(source, timeout=60)
    result.raise_for_status()
    if hashlib.sha256(result.content).hexdigest() != HASH:
        raise ValueError("Archive revision changed")
    path = ROOT / "raw" / "cadec.zip"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(result.content)


if __name__ == "__main__":
    main()
