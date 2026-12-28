"""In-memory PDF and image ingestion. Serialize access to MuPDF across requests."""
from io import BytesIO
from threading import Lock

from PIL import Image, ImageOps
import pymupdf
from .laboratory import layout_rows

from .ocr import TESSDATA, recognize, ink_bands
from .completeness import quality, text_warnings, choose_recovery, ARABIC
MAX_BYTES = 10 * 1024 * 1024
MAX_PIXELS = 16_000_000
MAX_PAGES = 20
LOCK = Lock()


class OCRUnavailable(Exception):
    pass


def ocr_ready():
    try:
        import tesserocr
    except (ImportError, OSError):
        return False
    return all((TESSDATA / f"{lang}.traineddata").is_file() for lang in ("eng", "ara"))


def _read(image, language):
    if not ocr_ready():
        raise OCRUnavailable("Missing Tesseract runtime or language data")
    try:
        return recognize(image,language)
    except RuntimeError as exc:
        raise OCRUnavailable("OCR failed. Check the language files.") from exc


def read_image(image, language, layout=False):
    result = _read(image,language)
    if layout:
        return result.text,result.score,result.layout
    return result.text,result.score


def scanned_page(image,language,number):
    result = _read(image,language)
    return dict(checked_page(number,result.text,"ocr",result.score),
                quality=quality(result.text,text_warnings(result.text)),
                layout=result.layout,ocr_evidence=result.details)


def checked_page(page, text, method, confidence=None):
    if len(text) > 30000:
        raise ValueError("Page exceeds 30,000 characters. Split the input.")
    return dict(page=page, text=text, method=method, ocr_confidence=confidence,
                needs_review=method == "ocr" or not text.strip())


def pdf_pages(content, language, force_ocr):
    with pymupdf.open(stream=content, filetype="pdf") as doc:
        if doc.needs_pass or not 1 <= len(doc) <= MAX_PAGES:
            raise ValueError("Provide an unencrypted PDF with 1 to 20 pages")
        for page in doc:
            # Spatial sorting can reverse Arabic words. Preserve the PDF reading order.
            text = "" if force_ocr else page.get_text("text", sort=False)
            words = page.get_text("words") if text.strip() else []
            area = page.rect.get_area()
            if area <= 0:
                raise ValueError("Invalid page geometry")
            scale = min(3., (MAX_PIXELS / area) ** .5)
            if max(page.rect.width, page.rect.height) * scale > 12000:
                raise ValueError("Unsupported page dimensions")
            pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), colorspace=pymupdf.csGRAY)
            with Image.frombytes("L", (pix.width, pix.height), pix.samples) as image:
                if not text.strip():
                    yield scanned_page(image,language,page.number+1)
                    continue
                bands=ink_bands(image)
                issues=text_warnings(text,words,bands)
                native=checked_page(page.number+1,text,"pdf_text")
                native["layout"]=layout_rows(text,[w[:5] for w in words])
                native["quality"]=quality(text,issues)
                if not issues:
                    yield native
                    continue
                try:
                    recovered=scanned_page(image,"mixed" if ARABIC.search(text) else language,page.number+1)
                except OCRUnavailable:
                    native["quality"]=quality(text,[*issues,"recovery_unavailable"],text)
                    native["needs_review"]=True
                    yield native
                    continue
                use_ocr,assessment=choose_recovery(text,recovered["text"],issues,bands)
                result=recovered if use_ocr else native
                result["ocr_evidence"]=recovered["ocr_evidence"]
                result["quality"]=assessment
                result["needs_review"]=True
                yield result


def read_document(content, language="mixed", force_ocr=False):
    if not content or len(content) > MAX_BYTES:
        raise ValueError("Provide a nonempty file up to 10 MiB")
    with LOCK:
        try:
            if content.startswith(b"%PDF-"):
                pages = list(pdf_pages(content, language, force_ocr))
            else:
                with Image.open(BytesIO(content), formats=["PNG", "JPEG"]) as im:
                    if im.width * im.height > MAX_PIXELS or max(im.size) > 12000:
                        raise ValueError("Image too large")
                    pages = [scanned_page(ImageOps.exif_transpose(im),language,1)]
        except OCRUnavailable:
            raise
        except (OSError, RuntimeError, Image.DecompressionBombError, pymupdf.FileDataError) as exc:
            raise ValueError("Unreadable file. Expected a PDF, PNG or JPEG.") from exc
    if sum(len(p["text"]) for p in pages) > 100000:
        raise ValueError("Document exceeds 100,000 extracted characters")
    return pages
