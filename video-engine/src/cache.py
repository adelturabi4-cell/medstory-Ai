"""Keep the original Blender PNG sequences and corresponding reusable 720p assets."""
from pathlib import Path
import json,hashlib,subprocess,time
from video import ROOT,FF
def cache():
    clips={}
    for folder in sorted((ROOT/'frames').iterdir()):
        files=sorted(folder.glob('f*.png'))
        assert len(files)==36
        keys=[hashlib.sha256(f.read_bytes()).hexdigest() for f in files]
        assert len(set(keys))>1
        path=folder/'loop.mp4'
        start=time.monotonic()
        subprocess.run([FF,'-y','-loglevel','error','-framerate','24','-i',str(folder/'f%04d.png'),
             '-vf','scale=1280:720:flags=lanczos','-an','-c:v','libx264','-pix_fmt','yuv420p',
             '-crf','16','-movflags','+faststart',str(path)],check=True)
        print(folder.name,len(files),round(time.monotonic()-start,2),'s',flush=True)
        clips[folder.name]={'path':path.relative_to(ROOT).as_posix(),'frame_count':len(files),'fps':24,
                'resolution':[1280,720],'render_resolution':[640,360],'duration_seconds':1.5,
                'source_sha256':keys,'clip_sha256':hashlib.sha256(path.read_bytes()).hexdigest()}
    (ROOT/'frames/cache.json').write_text(json.dumps(clips,indent=2),'utf8')
if __name__=='__main__':cache()
