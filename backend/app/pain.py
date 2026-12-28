import os
from secrets import compare_digest
from typing import Annotated

from fastapi import Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator


# Coordinates in metres in the local anatomy model, measured from the feet.
# These are display anchors, never a source of findings.
REGIONS = {
    'head': (0, 1.67, .09),
    'forehead': (0, 1.68, .095),
    'nose': (0, 1.63, .092),
    'jaw': (0, 1.57, .065),
    'neck': (0, 1.51, -.06),
    'throat': (0, 1.51, .055),
    'chest': (0, 1.31, .1),
    'upper_back': (0, 1.34, -.09),
    'mid_back': (0, 1.19, -.095),
    'lower_back': (0, 1.02, -.1),
    'abdomen': (0, 1.08, .09),
    'upper_abdomen': (0, 1.17, .1),
    'lower_abdomen': (0, .96, .08),
    'pelvis': (0, .89, .07),
}
for side, sign in (('left', 1), ('right', -1)):
    for part, (x, y, z) in {
        'eye': (.032, 1.64, .083), 'ear': (.075, 1.62, 0),
        'shoulder': (.16, 1.41, .04), 'upper_arm': (.2, 1.27, .025),
        'elbow': (.235, 1.11, .02), 'forearm': (.26, .99, .02),
        'wrist': (.282, .86, .02), 'hand': (.29, .77, .025),
        'chest': (.08, 1.31, .09), 'flank': (.12, 1.09, 0),
        'hip': (.105, .86, .04), 'thigh': (.085, .68, .055),
        'knee': (.082, .46, .038), 'calf': (.085, .31, -.04),
        'ankle': (.085, .07, .02), 'foot': (.085, .035, .09),
        'heel': (.085, .045, -.045),
    }.items():
        REGIONS[f'{side}_{part}'] = (sign * x, y, z)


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


def pain_response(name: str, regions: list[str] | None):
    return {
        'reportName': name,
        'received': regions is not None,
        'painLocations': [
            {'region': region, 'label': region.replace('_', ' ').capitalize(), 'point': REGIONS[region]}
            for region in regions or []
        ],
    }
