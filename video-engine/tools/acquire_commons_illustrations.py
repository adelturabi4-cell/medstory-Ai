"""Acquire a bounded, license-checked illustration set through Wikimedia's public API."""
from __future__ import annotations

from html import unescape
import hashlib
import json
from pathlib import Path
import re
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from PIL import Image, ImageOps, UnidentifiedImageError


ROOT = Path(__file__).resolve().parents[1]
API = "https://commons.wikimedia.org/w/api.php"
OUT_DIR = ROOT / "assets" / "medical_illustrations" / "commons"
MANIFEST_PATH = ROOT / "assets" / "medical_illustrations.json"
USER_AGENT = "MedStoryAI/1.0 (local fictional-medical-media research; no patient data)"
LICENSE_URLS = {
    "CC BY 2.0": "https://creativecommons.org/licenses/by/2.0/",
    "CC BY 2.5": "https://creativecommons.org/licenses/by/2.5/",
    "CC BY 3.0": "https://creativecommons.org/licenses/by/3.0/",
    "CC BY 4.0": "https://creativecommons.org/licenses/by/4.0/",
    "CC BY-SA 2.0": "https://creativecommons.org/licenses/by-sa/2.0/",
    "CC BY-SA 2.5": "https://creativecommons.org/licenses/by-sa/2.5/",
    "CC BY-SA 3.0": "https://creativecommons.org/licenses/by-sa/3.0/",
    "CC BY-SA 4.0": "https://creativecommons.org/licenses/by-sa/4.0/",
    "CC0": "https://creativecommons.org/publicdomain/zero/1.0/",
}
TARGETS = {
    "cardiovascular": 25,
    "neurological": 20,
    "diabetes": 25,
    "renal": 20,
    "respiratory": 10,
}
CATEGORIES = {
    "cardiovascular": ("Human heart", "Medical diagrams"),
    "neurological": ("Human brain", "Stroke", "Cerebral arteries", "Medical diagrams"),
    "diabetes": ("Pancreas", "Endocrine system", "Insulin", "Glucose", "Medical diagrams"),
    "renal": ("Nephron", "Medical diagrams"),
    "respiratory": ("Respiratory system", "Lungs", "Medical diagrams"),
}
TOPIC_PATTERNS = {
    "cardiovascular": re.compile(
        r"heart|cardiac|coron|myocard|arter|vascular|blood|circulat|"
        r"throm|embol|stenos|vein|capillar|ather|cardiomyocyte",
        re.I,
    ),
    "neurological": re.compile(
        r"brain|cerebr|neuron|stroke|ischemi|cortex|arter|vascular|blood|"
        r"capillar|throm|embol|cerebrovascular",
        re.I,
    ),
    "diabetes": re.compile(
        r"pancre|insulin|glucose|diabet|islet|cell|membrane|receptor|"
        r"transport|capillar|metabol|glucagon",
        re.I,
    ),
    "renal": re.compile(
        r"kidney|renal|nephro|glomer|filtrat|urinary|ureter|capillar|blood vessel",
        re.I,
    ),
    "respiratory": re.compile(
        r"lung|respirat|breath|alveol|airway|pulmon",
        re.I,
    ),
}
EXCLUDED_TITLE = re.compile(
    r"hemorrhag|haemorrhag|syringe|injection|insulin pen|drug tablet|"
    r"pharmacokinetic|animal experiment",
    re.I,
)
TAG_RULES = {
    "heart": r"heart|cardiac|myocard",
    "coronary": r"coron",
    "artery": r"arter",
    "vascular": r"vascular|vessel",
    "blood": r"blood|erythrocyte|red cell",
    "circulation": r"circulat|blood flow",
    "thrombus": r"throm|embol",
    "brain": r"brain|cerebr|cortex",
    "stroke": r"stroke|ischemi",
    "neuron": r"neuron|nerv",
    "pancreas": r"pancre",
    "diabetes": r"diabet|insulin|glucose|islet|glucagon",
    "insulin": r"insulin|islet",
    "glucose": r"glucose|glucagon",
    "cell": r"cell|membrane|receptor|transport",
    "kidney": r"kidney|renal|nephro|glomer",
    "nephron": r"nephro|glomer|filtrat",
    "respiratory": r"lung|respirat|breath|alveol|airway|pulmon",
}


def _api(params: dict) -> dict:
    for attempt in range(5):
        try:
            request = Request(
                API + "?" + urlencode(params),
                headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
            )
            with urlopen(request, timeout=40) as response:
                result = json.loads(response.read())
            time.sleep(2.0)
            if "error" in result:
                raise RuntimeError(f"Wikimedia API error: {result['error']}")
            return result
        except HTTPError as exc:
            if exc.code != 429 or attempt == 4:
                raise
            retry_after = exc.headers.get("Retry-After")
            time.sleep(float(retry_after) if retry_after and retry_after.isdecimal()
                       else 15 * (attempt + 1))
        except URLError:
            if attempt == 4:
                raise
            time.sleep(2 * (attempt + 1))
    raise RuntimeError("Wikimedia API retry limit reached")


def discover() -> dict[int, dict]:
    found: dict[int, dict] = {}
    for topic, category_names in CATEGORIES.items():
        for category in category_names:
            params = {
                "action": "query",
                "generator": "categorymembers",
                "gcmtitle": "Category:" + category.replace(" ", "_"),
                "gcmtype": "file",
                "gcmlimit": "200",
                "prop": "info",
                "format": "json",
            }
            while True:
                result = _api(params)
                for page in result.get("query", {}).get("pages", {}).values():
                    found.setdefault(
                        page["pageid"],
                        {"pageid": page["pageid"], "title": page["title"], "topics": set()},
                    )["topics"].add(topic)
                continuation = result.get("continue")
                if not continuation:
                    break
                params.update(continuation)
    return found


def _plain(value: str) -> str:
    value = re.sub(r"<[^>]+>", " ", value or "")
    return re.sub(r"\s+", " ", unescape(value)).strip()


def _eligible_license(metadata: dict) -> tuple[str, str] | None:
    label = _plain(metadata.get("LicenseShortName", {}).get("value", ""))
    if re.search(r"\b(?:NC|ND)\b|non.?commercial|no derivatives", label, re.I):
        return None
    normalized = re.sub(r"\s+", " ", label.strip())
    if normalized in LICENSE_URLS:
        return normalized, LICENSE_URLS[normalized]
    if re.fullmatch(r"Public domain(?: mark)?", normalized, re.I):
        return normalized, metadata.get("LicenseUrl", {}).get("value", "")
    return None


def _get_metadata(pageids: list[int]) -> dict[int, dict]:
    result = {}
    for start in range(0, len(pageids), 30):
        params = {
            "action": "query",
            "pageids": "|".join(str(value) for value in pageids[start : start + 30]),
            "prop": "imageinfo",
            "iiprop": "url|extmetadata",
            "iiurlwidth": "1400",
            "format": "json",
        }
        response = _api(params)
        for page in response.get("query", {}).get("pages", {}).values():
            imageinfo = page.get("imageinfo", [])
            if imageinfo:
                result[page["pageid"]] = {
                    **page,
                    "imageinfo": imageinfo[0],
                    "extmetadata": imageinfo[0].get("extmetadata", {}),
                }
    return result


def _topic_for(page: dict, title: str) -> str | None:
    if EXCLUDED_TITLE.search(title):
        return None
    for topic, pattern in (
        ("diabetes", re.compile(r"pancre|insulin|glucose|diabet|islet|glucagon", re.I)),
        ("renal", re.compile(r"kidney|renal|nephro|glomer|filtrat|urinary|ureter", re.I)),
        ("neurological", re.compile(r"brain|cerebr|neuron|stroke|ischemi|cortex", re.I)),
        ("respiratory", re.compile(r"lung|respirat|breath|alveol|airway|pulmon", re.I)),
        ("cardiovascular", TOPIC_PATTERNS["cardiovascular"]),
    ):
        if topic in page["topics"] and pattern.search(title):
            return topic
    return None


def _tags(topic: str, title: str) -> list[str]:
    tags = {topic}
    for tag, pattern in TAG_RULES.items():
        if re.search(pattern, title, re.I):
            tags.add(tag)
    return sorted(tags)


def _download_image(url: str, path: Path) -> tuple[str, int, int]:
    if path.is_file():
        cached = Image.open(path)
        cached.verify()
        cached = Image.open(path)
        if cached.width >= 220 and cached.height >= 140:
            return (
                hashlib.sha256(path.read_bytes()).hexdigest(),
                cached.width,
                cached.height,
            )
    for attempt in range(5):
        try:
            request = Request(url, headers={"User-Agent": USER_AGENT})
            with urlopen(request, timeout=60) as response:
                payload = response.read()
            time.sleep(2.0)
            break
        except HTTPError as exc:
            if exc.code != 429 or attempt == 4:
                raise
            retry_after = exc.headers.get("Retry-After")
            time.sleep(float(retry_after) if retry_after and retry_after.isdecimal()
                       else 20 * (attempt + 1))
    image = Image.open(__import__("io").BytesIO(payload))
    image.verify()
    image = ImageOps.exif_transpose(Image.open(__import__("io").BytesIO(payload)))
    if image.width < 220 or image.height < 140:
        raise ValueError("Image is too small for a useful reference panel")
    image.thumbnail((1600, 1200), Image.Resampling.LANCZOS)
    image = image.convert("RGBA" if "A" in image.getbands() else "RGB")
    image.save(path, format="PNG", optimize=True)
    return hashlib.sha256(path.read_bytes()).hexdigest(), image.width, image.height


def acquire() -> dict:
    candidates = discover()
    metadata = _get_metadata(list(candidates))
    selected: dict[str, list[dict]] = {topic: [] for topic in TARGETS}
    for pageid, page in candidates.items():
        details = metadata.get(pageid)
        if not details:
            continue
        topic = _topic_for(page, page["title"])
        if topic is None:
            continue
        license_info = _eligible_license(details["extmetadata"])
        if license_info is None:
            continue
        selected[topic].append({**page, **details, "topic": topic, "license_info": license_info})

    for topic, items in selected.items():
        items.sort(key=lambda item: (item["title"].casefold(), item["pageid"]))
        if len(items) < TARGETS[topic]:
            counts = {key: len(value) for key, value in selected.items()}
            print(
                f"Only {len(items)} license-verified candidates for {topic}; "
                f"target is {TARGETS[topic]}. Eligible by topic: {counts}"
            )

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    records = []
    for topic, items in selected.items():
        for item in items:
            if sum(record["topic"] == topic for record in records) >= TARGETS[topic]:
                break
            info = item["imageinfo"]
            extmetadata = item["extmetadata"]
            license_name, license_url = item["license_info"]
            path = OUT_DIR / f"{item['pageid']}.png"
            digest = None
            for image_url in dict.fromkeys((info.get("thumburl"), info["url"])):
                if not image_url:
                    continue
                try:
                    digest, width, height = _download_image(image_url, path)
                    break
                except (ValueError, UnidentifiedImageError) as exc:
                    print(f"Skipping unsuitable image {item['title']}: {exc}")
            if digest is None:
                continue
            title = item["title"].removeprefix("File:")
            artist = _plain(extmetadata.get("Artist", {}).get("value", ""))
            credit = _plain(extmetadata.get("Credit", {}).get("value", ""))
            attribution = " | ".join(dict.fromkeys(value for value in (artist, credit) if value))
            page_url = "https://commons.wikimedia.org/wiki/" + item["title"].replace(" ", "_")
            records.append(
                {
                    "asset_id": f"commons.illustration.{item['pageid']}",
                    "page_id": item["pageid"],
                    "asset_name": title,
                    "synonyms": [title, Path(title).stem.replace("_", " ")],
                    "topic": topic,
                    "tags": _tags(topic, title),
                    "local_path": str(path.relative_to(ROOT)).replace("\\", "/"),
                    "source_url": page_url,
                    "original_file_url": info["url"],
                    "license": license_name,
                    "license_url": license_url or _plain(extmetadata.get("LicenseUrl", {}).get("value", "")),
                    "attribution": attribution or "Wikimedia Commons contributor",
                    "sha256": digest,
                    "width": width,
                    "height": height,
                    "media_type": "illustration",
                    "commercial_use_compatible": True,
                    "license_status": "verified",
                    "license_evidence": "Wikimedia Commons imageinfo.extmetadata",
                    "changes": "Rasterized or resized to a maximum of 1600 x 1200 pixels for the local reference panel.",
                }
            )
    manifest = {
        "schema_version": "1.0",
        "source": "Wikimedia Commons API (categorymembers + imageinfo.extmetadata)",
        "generated_from_discovery_count": len(candidates),
        "commercial_license_policy": "CC BY, CC BY-SA, CC0, or public domain; NC and ND excluded",
        "target_counts": TARGETS,
        "acquired_counts": {
            topic: sum(item["topic"] == topic for item in records)
            for topic in TARGETS
        },
        "asset_count": len(records),
        "assets": records,
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), "utf-8")
    return manifest


if __name__ == "__main__":
    result = acquire()
    print(
        f"Acquired {result['asset_count']} licensed illustration files "
        f"from Wikimedia Commons; topic counts: "
        f"{json.dumps(result['target_counts'], sort_keys=True)}"
    )
