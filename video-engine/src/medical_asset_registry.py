"""Validated, local-only registry for licensed anatomy and reusable animations."""
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
import re
import zipfile

from pydantic import BaseModel, ConfigDict, Field


ROOT = Path(__file__).resolve().parents[1]
REGISTRY_PATH = ROOT / "assets" / "medical_asset_registry.json"
GROUPS_PATH = ROOT / "assets" / "medical_asset_groups.json"
MESH_ARCHIVE = ROOT / "assets" / "bodyparts.zip"


class AssetRecord(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    asset_id: str = Field(min_length=1)
    asset_name: str = Field(min_length=1)
    synonyms: list[str]
    organ_systems: list[str]
    medical_relevance: str
    supported_animations: list[str]
    file_format: str
    local_path: str
    camera_presets: list[str]
    source_url: str
    license: str
    license_url: str
    attribution: str
    license_status: str
    medical_review_status: str
    commercial_use_compatible: bool
    sha256: str | None = None
    mesh_id: str | None = None
    archive_member: str | None = None
    concept_ids: list[str] = Field(default_factory=list)
    media_type: str = "anatomical_model"
    tags: list[str] = Field(default_factory=list)
    source_id: str | None = None
    animation_kind: str = "static_geometry"
    lo: list[float] | None = Field(default=None, min_length=3, max_length=3)
    hi: list[float] | None = Field(default=None, min_length=3, max_length=3)


class AssetRegistry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: str
    generated_at_source_version: str
    asset_count: int = Field(ge=0)
    assets: list[AssetRecord]


@lru_cache(maxsize=4)
def _read_registry(modified_ns: int) -> AssetRegistry:
    del modified_ns
    if not REGISTRY_PATH.is_file():
        raise FileNotFoundError(f"Medical asset registry not built: {REGISTRY_PATH}")
    registry = AssetRegistry.model_validate_json(REGISTRY_PATH.read_text("utf-8"))
    if registry.asset_count != len(registry.assets):
        raise ValueError("Medical asset registry count does not match its records")
    ids = [item.asset_id for item in registry.assets]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate asset IDs in medical asset registry")
    return registry


def load_registry() -> AssetRegistry:
    if not REGISTRY_PATH.is_file():
        raise FileNotFoundError(f"Medical asset registry not built: {REGISTRY_PATH}")
    return _read_registry(REGISTRY_PATH.stat().st_mtime_ns)


@lru_cache(maxsize=4)
def _read_groups(modified_ns: int) -> dict:
    del modified_ns
    if not GROUPS_PATH.is_file():
        raise FileNotFoundError(f"Medical asset groups not built: {GROUPS_PATH}")
    data = json.loads(GROUPS_PATH.read_text("utf-8"))
    if data.get("schema_version") != "1.0" or not isinstance(data.get("groups"), dict):
        raise ValueError("Invalid medical asset groups document")
    return data["groups"]


def load_groups() -> dict:
    if not GROUPS_PATH.is_file():
        raise FileNotFoundError(f"Medical asset groups not built: {GROUPS_PATH}")
    return _read_groups(GROUPS_PATH.stat().st_mtime_ns)


@lru_cache(maxsize=4)
def _asset_index(modified_ns: int) -> dict[str, AssetRecord]:
    return {item.asset_id:item for item in _read_registry(modified_ns).assets}


def asset_by_id(asset_id: str) -> AssetRecord | None:
    return _asset_index(REGISTRY_PATH.stat().st_mtime_ns).get(asset_id)


def search_assets(
    query: str = "",
    *,
    organ_system: str | None = None,
    licensed_only: bool = True,
    limit: int = 100,
) -> list[AssetRecord]:
    if limit < 1:
        raise ValueError("limit must be positive")
    terms = {part for part in re.findall(r"[\w-]+", query.casefold()) if len(part) > 1}
    results = []
    for asset in load_registry().assets:
        if licensed_only and (
            not asset.commercial_use_compatible
            or asset.license_status not in {"verified", "project_generated"}
        ):
            continue
        if organ_system and organ_system.casefold() not in {
            system.casefold() for system in asset.organ_systems
        }:
            continue
        haystack = " ".join(
            [asset.asset_name, *asset.synonyms, *asset.organ_systems, asset.medical_relevance]
        ).casefold()
        if terms and not all(term in haystack for term in terms):
            continue
        results.append(asset)
        if len(results) >= limit:
            break
    return results


def extract_group_meshes(group_id: str) -> list[Path]:
    """Extract only a selected BodyParts3D group and verify each cached mesh."""
    group = load_groups().get(group_id)
    if group is None:
        raise KeyError(f"Unknown medical asset group: {group_id}")
    if group.get("source_id") != "bodyparts3d":
        return []
    target_dir = ROOT / "assets" / "mesh"
    target_dir.mkdir(exist_ok=True)
    output = []
    with zipfile.ZipFile(MESH_ARCHIVE) as archive:
        for item in group["meshes"]:
            mesh_id = item["id"]
            if not re.fullmatch(r"FJ[0-9]+M?", mesh_id):
                raise ValueError(f"Unsafe BodyParts3D mesh ID: {mesh_id}")
            destination = target_dir / f"{mesh_id}.obj"
            if not destination.is_file() or sha256(destination.read_bytes()).hexdigest() != item["sha256"]:
                payload = archive.read(item["archive_member"])
                if sha256(payload).hexdigest() != item["sha256"]:
                    raise ValueError(f"BodyParts3D mesh checksum mismatch: {mesh_id}")
                temporary = destination.with_suffix(".obj.tmp")
                temporary.write_bytes(payload)
                temporary.replace(destination)
            output.append(destination)
    return output
