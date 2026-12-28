"""Pinned bilingual evidence cards and exact-key local retrieval."""
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from .schema import Strict

PATH = Path(__file__).with_name("knowledge")/"medical_v1.json"
DIGEST = "651549376ce41e60d4e9cd51223afa9f332438d743ac0e4a6f49c94a052d7e17"
HOSTS = {"www.niddk.nih.gov","www.nhlbi.nih.gov","www.cdc.gov","medlineplus.gov"}


class Evidence(Strict):
    id: str
    url: str
    publisher: str
    locator: str
    excerpt: str
    en: str
    ar: str


class Knowledge(Strict):
    version: Literal["1.0"]
    retrieved_on: str
    status: Literal["editorial_draft_requires_clinical_review"]
    entries: list[Evidence]


@lru_cache(maxsize=1)
def index():
    raw = PATH.read_bytes()
    if sha256(raw).hexdigest()!=DIGEST:
        raise ValueError("Knowledge base integrity check failed")
    db = Knowledge.model_validate(json.loads(raw))
    cards = {}
    for item in db.entries:
        target = urlsplit(item.url)
        if (item.id in cards or target.scheme!="https" or target.netloc not in HOSTS or
                not all(v.strip() for v in (item.ar,item.en,item.excerpt,item.locator))):
            raise ValueError("Invalid knowledge card")
        cards[item.id] = item
    return cards


def retrieve(key):
    """Use the approved condition or test key, never fuzzy-match a different diagnosis."""
    return index().get(key)
