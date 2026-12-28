"""Offline only. Build reusable anatomy and procedural animation assets."""
from pathlib import Path
import json
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
import video

LIBRARY = ROOT/'assets/asset_render_cache/library-v4'


def anatomy():
    LIBRARY.mkdir(parents=True,exist_ok=True)
    for name in ('pancreas','kidneys','brain','heart'):
        for angle in ('front','alternate'):
            path = LIBRARY/f'{name}-{angle}.png'
            if video.rendered_image_is_visible(path):
                continue
            args = [name,'--library','--still',str(path)]
            if angle=='alternate':
                args.append('--alternate')
            start = time.perf_counter()
            video.run_blender(args,600)
            if not video.rendered_image_is_visible(path):
                raise RuntimeError(f'Invalid image {path}')
            print(path.name,round(time.perf_counter()-start,2),flush=True)
    for name in ('heart','brain','pancreas','kidneys'):
        path = LIBRARY/f'body-{name}.png'
        if not video.rendered_image_is_visible(path):
            start = time.perf_counter()
            video.run_blender(['body','--library','--context',name,'--still',str(path)],600)
            print(path.name,round(time.perf_counter()-start,2),flush=True)


if __name__=='__main__':
    anatomy()
