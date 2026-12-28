"""Read only the selected BodyParts3D Wavefront meshes. Never import Blender scripts from an asset."""
from pathlib import Path
import csv, zipfile, json, hashlib, re
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
A=ROOT/'assets'
ids={'skin':'FMA7163','pancreas':'FMA7198','right_kidney':'FMA7204','left_kidney':'FMA7205',
     'aorta':'FMA3789','vena_cava':'FMA10951','renal_r':'FMA14752','renal_l':'FMA14753',
     'ureter_r':'FMA15571','ureter_l':'FMA15572','spine':'FMA16203','thorax':'FMA7481',
     'duodenum':'FMA7206','stomach':'FMA7148','duct':'FMA10419'}
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def build():
    data={k:[] for k in ids}
    with (A/'elements.txt').open(encoding='utf8') as f:
        for key,name,id in list(csv.reader(f,delimiter='\t'))[1:]:
            for group,target in ids.items():
                if key==target:
                    assert re.fullmatch('FJ[0-9]+',id)
                    data[group].append(id)
    folder=A/'mesh'
    folder.mkdir(exist_ok=True)
    out={}
    with zipfile.ZipFile(A/'bodyparts.zip') as z:
        assert z.testzip() is None
        members={Path(n).stem:n for n in z.namelist() if n.endswith('.obj')}
        for group,items in data.items():
            out[group]=[]
            if group=='pancreas':items=[x for x in items if x not in data['duct']]
            for id in items:
                path=folder/(id+'.obj')
                if not path.exists():path.write_bytes(z.read(members[id]))
                coords=np.asarray([[float(x) for x in s.split()[1:4]] for s in path.read_text('utf8').splitlines() if s.startswith('v ')])
                assert len(coords)>0 and np.isfinite(coords).all()
                out[group].append(dict(id=id,vertices=len(coords),sha256=sha(path),lo=coords.min(0).tolist(),hi=coords.max(0).tolist()))
            if items:
                print(group,len(items),np.min([x['lo'] for x in out[group]],0).round(1),np.max([x['hi'] for x in out[group]],0).round(1),sum(x['vertices'] for x in out[group]))
            else:print(group,'missing')
    (A/'meshes.json').write_text(json.dumps(out,indent=2),'utf8')
    print('archive',sha(A/'bodyparts.zip'))

if __name__=='__main__':build()
