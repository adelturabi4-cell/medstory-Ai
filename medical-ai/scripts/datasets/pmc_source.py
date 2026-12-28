"""Stream the verified JSON array. Never extract archive paths to disk."""
import io
import json
import tarfile
from .download_pmc import RAW, verify


def array_items(stream):
    decoder = json.JSONDecoder()
    buffer = ""
    def more():
        nonlocal buffer
        piece = stream.read(1024 * 1024)
        if not piece:
            raise ValueError("Truncated JSON array")
        buffer += piece

    def trim():
        nonlocal buffer
        buffer = buffer.lstrip()
        while not buffer:
            more()
            buffer = buffer.lstrip()

    trim()
    if not buffer.startswith("["):
        raise ValueError("Expected JSON array")
    buffer = buffer[1:]
    trim()
    while not buffer.startswith("]"):
        while True:
            try:
                item, end = decoder.raw_decode(buffer)
                break
            except json.JSONDecodeError:
                if len(buffer) > 16 * 1024 * 1024:
                    raise
                more()
        if not isinstance(item, dict):
            raise ValueError("Expected patient object")
        yield item
        buffer = buffer[end:]
        trim()
        if buffer.startswith("]"):
            break
        if not buffer.startswith(","):
            raise ValueError("Invalid array separator")
        buffer = buffer[1:]
        trim()
        if buffer.startswith("]"):
            raise ValueError("Trailing comma")
    if buffer[1:].strip() or stream.read().strip():
        raise ValueError("Unexpected trailing data")


def patients():
    verify(RAW)
    with tarfile.open(RAW, "r:gz") as archive:
        member = archive.next()
        if not member.isfile() or member.name != "PMC-Patients.json" or member.size != 641142236:
            raise ValueError("Unexpected archive member")
        with io.TextIOWrapper(archive.extractfile(member), encoding="utf-8", newline="") as stream:
            yield from array_items(stream)
