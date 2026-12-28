"""Download the original PMC-Patients summaries only, with a pinned release checksum."""
from pathlib import Path
import hashlib
import requests

RAW = Path("data/external/raw/PMC-Patients.json.tar.gz")
MD5 = "d8c6f138319e9a5f8ee12acdc42b6062"
SIZE = 195116158


def verify(path):
    with path.open("rb") as file:
        if path.stat().st_size != SIZE or hashlib.file_digest(file, "md5").hexdigest() != MD5:
            raise ValueError("Archive differs from Figshare release 24504115 v1")


def main():
    if RAW.exists():
        verify(RAW)
        return
    RAW.parent.mkdir(parents=True, exist_ok=True)
    temp = RAW.with_suffix(".part")
    url = "https://ndownloader.figshare.com/files/43050394"
    with requests.get(url, stream=True, timeout=(20,120)) as response:
        response.raise_for_status()
        with temp.open("wb") as file:
            for chunk in response.iter_content(1024*1024):
                file.write(chunk)
                if file.tell() > SIZE:
                    raise ValueError("Unexpected download size")
    verify(temp)
    temp.replace(RAW)
    print("Verified original Figshare archive", RAW.stat().st_size)


if __name__ == "__main__":
    main()
