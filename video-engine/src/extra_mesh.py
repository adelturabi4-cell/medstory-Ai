"""Select additional organs from the verified local BodyParts3D archive."""
from pathlib import Path
import re,zipfile,json,hashlib
import numpy as np
from prepare import ROOT,A,sha
organs={'heart':['FMA7088'],'coronary':['FMA50039','FMA50040'],'brain':['FMA50801'],
        'cerebral':['FMA50029','FMA50030','FMA50082','FMA50584','FMA50585'],
        'lungs':['FMA7309','FMA7310'],'liver':['FMA7197'],'stomach':['FMA7148'],
        'small_intestine':['FMA7200'],'large_intestine':['FMA7201'],
        'bladder':['FMA15900']}
def prepare():
    assert sha(A/'bodyparts.zip')=='1fba9424c85fafa28ccebf939fd4a6b36cce216f51ae5936f790b0419cccee11'
    rows=[line.split('\t') for line in (A/'elements.txt').read_text('utf8').splitlines()[1:]]
    data={}
    with zipfile.ZipFile(A/'bodyparts.zip') as z:
        names={Path(n).stem:n for n in z.namelist() if n.endswith('.obj')}
        for organ,ids in organs.items():
            data[organ]=[]
            for code,name,key in rows:
                if code not in ids:continue
                assert re.fullmatch('FJ[0-9]+M?',key)
                p=A/'mesh'/(key+'.obj')
                if not p.exists():p.write_bytes(z.read(names[key]))
                coords=np.array([[float(x) for x in s.split()[1:4]] for s in p.read_text('utf8').splitlines() if s.startswith('v ')])
                assert np.isfinite(coords).all()
                data[organ].append(dict(id=key,code=code,sha256=sha(p),lo=coords.min(0).tolist(),hi=coords.max(0).tolist()))
            print(organ,len(data[organ]),np.min([x['lo'] for x in data[organ]],0),np.max([x['hi'] for x in data[organ]],0))
    (A/'extra.json').write_text(json.dumps(data,indent=2),'utf8')
if __name__=='__main__':prepare()
