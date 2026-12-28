"""Read-only runtime access to precomputed, language-neutral medical footage."""
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
LIBRARY=ROOT/'assets/asset_render_cache/library-v4'
ORGANS={'heart','brain','kidneys','pancreas'}
PROCESSES={'cellular','filtration','coronary','cerebral'}


@lru_cache(maxsize=10)
def still(path):
    with Image.open(path) as source:
        image=source.convert('RGB')
    if max(image.getextrema()[0])<35 or image.getbbox() is None:
        raise ValueError(f'Empty anatomy asset {path.name}')
    return image


@lru_cache(maxsize=8)
def footage(process,variant):
    path=LIBRARY/f'{process}-{variant}.zip'
    with ZipFile(path) as clip:
        frames=tuple(clip.read(f'{index:04d}.jpg') for index in range(len(clip.namelist())))
    if len(frames)<24:
        raise ValueError(f'Incomplete animation {path.name}')
    return frames


@lru_cache(maxsize=32)
def decode(process,variant,index):
    with Image.open(BytesIO(footage(process,variant)[index])) as source:
        return source.convert('RGB')


def process_frame(process,variant,progress):
    frames=footage(process,variant)
    index=round((len(frames)-1)*min(1,max(0,progress)))
    return decode(process,variant,index)


def organ_image(shot,variant=0):
    angle='alternate' if variant else 'front'
    return still(LIBRARY/f'{shot}-{angle}.png')


def body_image(keys):
    if len(keys)==1:
        return still(LIBRARY/f'body-{keys[0]}.png')
    if set(keys)=={'pancreas','kidneys'}:
        return still(ROOT/'assets/asset_render_cache/education/body.png')
    return still(ROOT/'preview/body.png')


def flow_for(visual):
    ids=visual.get('animation_ids',[])
    if 'medstory.cerebral-circulation' in ids:
        return 'cerebral'
    if 'medstory.cardiac-circulation' in ids:
        return 'coronary'
    return None


def variant_for(scene):
    return int(scene['scene_type']=='disease_mechanism')
