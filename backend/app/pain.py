import os
import json
from pathlib import Path
from secrets import compare_digest
from typing import Annotated

from fastapi import Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator


# The approved patient-side coordinates and bilingual names are shared with the renderer.
MAPPING = json.loads((Path(__file__).resolve().parents[2] / 'docs/FINAL_AI_HANDOFF/BODY_MAP_MAPPING.json').read_text('utf8'))
REGIONS = MAPPING['anchors']
if len(REGIONS) != 48 or REGIONS.keys() != MAPPING['regions'].keys():
    raise RuntimeError('Invalid body map')


class PainResult(BaseModel):
    model_config = ConfigDict(extra='forbid')
    painLocations: list[str] = Field(max_length=len(REGIONS))

    @field_validator('painLocations')
    @classmethod
    def validate_regions(cls, regions: list[str]):
        if any(region not in REGIONS for region in regions):
            raise ValueError('Unsupported region. Use the region IDs returned by /api/pain-regions.')
        return list(dict.fromkeys(regions))


def require_ai_writer(authorization: Annotated[str | None, Header()] = None):
    token = os.getenv('MEDSTORY_AI_TOKEN')
    if not token:
        raise HTTPException(503, 'AI result ingestion is not configured.')
    if not compare_digest((authorization or '').encode(), f'Bearer {token}'.encode()):
        raise HTTPException(401, 'Invalid AI credentials.')


def pain_response(name: str, regions: list[str] | None, language='English'):
    def label(region):
        terms = MAPPING['regions'][region]
        en = terms[0].capitalize()
        ar = 'الرأس' if region == 'head' else terms[1]
        return ar if language == 'Arabic' else f'{en} · {ar}' if language == 'Both' else en

    return {
        'reportName': name,
        'language': language,
        'received': regions is not None,
        'painLocations': [
            {'region': region, 'label': label(region), 'point': REGIONS[region]}
            for region in regions or []
        ],
    }
