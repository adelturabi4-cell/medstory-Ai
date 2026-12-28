"""Optional Windows OCR reader. Uses installed offline language packs."""
import asyncio
from io import BytesIO


async def recognize(image, language):
    from winrt.windows.globalization import Language
    from winrt.windows.graphics.imaging import BitmapDecoder
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.storage.streams import DataWriter, InMemoryRandomAccessStream

    engine = OcrEngine.try_create_from_language(Language(language))
    if engine is None:
        raise RuntimeError(f"Windows OCR language unavailable: {language}")
    png = BytesIO()
    image.save(png, "PNG")
    with InMemoryRandomAccessStream() as stream:
        with DataWriter(stream) as writer:
            writer.write_bytes(png.getvalue())
            await writer.store_async()
            writer.detach_stream()
        stream.seek(0)
        decoder = await BitmapDecoder.create_async(stream)
        with await decoder.get_software_bitmap_async() as bitmap:
            result = await engine.recognize_async(bitmap)
    return result.text, [[
        (w.bounding_rect.x,w.bounding_rect.y,w.bounding_rect.x+w.bounding_rect.width,
         w.bounding_rect.y+w.bounding_rect.height,w.text)
        for w in row.words] for row in result.lines]


def windows(image, language):
    return asyncio.run(recognize(image,language))
