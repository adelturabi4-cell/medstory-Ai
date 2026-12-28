"""Explicit, read-only experimental server. Run python -m medstory.experimental."""
import hashlib
import os
import base64
import json
from pathlib import Path

from fastapi import HTTPException, UploadFile
import pymupdf
from .documents import LOCK, MAX_BYTES, MAX_PAGES
from fastapi.responses import FileResponse
import uvicorn

from .api import create_app
from .engine import Extractor, choose_device
from .data import tokenizer_for
from .model import Tagger
from .schema import Config

ROOT = Path(__file__).resolve().parents[1]
SETTINGS = json.loads((ROOT/"configs/experimental.json").read_bytes())


class ExperimentalExtractor(Extractor):
    def __init__(self, settings):
        self.folder = Path(os.getenv("MEDSTORY_CHECKPOINT") or ROOT/settings["checkpoint"]).resolve()
        self.meta = json.loads((self.folder/"experiment.json").read_bytes())
        if not self.meta.get("experimental") or self.meta.get("reviewed") is not False:
            raise ValueError("Expected an unreviewed experimental checkpoint")
        if self.meta["epoch"] != self.meta["best_epoch"] or settings["mode"] != "experimental":
            raise ValueError("Expected the best experimental epoch")
        with (self.folder/"tagger.safetensors").open("rb") as stream:
            if hashlib.file_digest(stream,"sha256").hexdigest() != settings["sha256"]:
                raise ValueError("Checkpoint checksum mismatch")
        self.cfg = Config.model_validate(self.meta["config"])
        self.device = choose_device(settings["device"])
        self.tokenizer = tokenizer_for(str(self.folder))
        self.model = Tagger.restore(self.folder,self.cfg,self.device)
        if len(self.tokenizer) != self.model.encoder.config.vocab_size:
            raise ValueError("Tokenizer and encoder mismatch")


app = create_app(experimental=lambda: ExperimentalExtractor(SETTINGS))


@app.get("/", include_in_schema=False)
def interface():
    return FileResponse(ROOT/"medstory/demo.html", media_type="text/html")


@app.get("/demo/sample", include_in_schema=False)
def sample_report():
    return FileResponse(ROOT/"data/integration/MedStory-Sample-Report.pdf", media_type="application/pdf")


@app.get("/demo/reports/{number}", include_in_schema=False)
def example(number: int):
    if not 1 <= number <= 20:
        raise HTTPException(404)
    path = ROOT/"data/integration/reports"/f"fictional-{number:02d}.pdf"
    if not path.is_file():
        raise HTTPException(404)
    return FileResponse(path, media_type="application/pdf")


@app.post("/demo/preview", include_in_schema=False)
def preview(file: UploadFile):
    """Render untrusted PDF pages as bounded images, without a browser PDF plugin."""
    content = file.file.read(MAX_BYTES+1)
    if len(content)>MAX_BYTES or not content.startswith(b"%PDF-"):
        raise HTTPException(422, "Expected a PDF up to 10 MiB")
    images = []
    with LOCK:
        try:
            with pymupdf.open(stream=content,filetype="pdf") as doc:
                if doc.needs_pass or not 1 <= len(doc) <= MAX_PAGES:
                    raise HTTPException(422, "Unsupported PDF")
                for page in doc:
                    scale = min(2.,1200/max(page.rect.width,page.rect.height))
                    pix = page.get_pixmap(matrix=pymupdf.Matrix(scale,scale),alpha=False)
                    images.append(base64.b64encode(pix.tobytes("png")).decode("ascii"))
        except (RuntimeError,ValueError,ZeroDivisionError) as exc:
            raise HTTPException(422, "Unreadable PDF") from exc
    return {"pages":images}


if __name__ == "__main__":
    uvicorn.run(app,host="127.0.0.1",port=int(os.getenv("MEDSTORY_MEDICAL_PORT",SETTINGS["port"])),access_log=False)
