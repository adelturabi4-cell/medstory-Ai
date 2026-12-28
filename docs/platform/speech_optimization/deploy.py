from pathlib import Path
import os, hashlib
root=Path(__file__).parent.resolve()
src=root.parents[2]/'hakathons/MedStory-VideoEngine/src'
target=src/'voice.py'
batch=src/'azure_batch.py'
assert hashlib.sha256(target.read_bytes()).hexdigest()=='368b91d96ff7c7576e5e5c8849741710ad46d30558f955e8103269ded35c8edd'
assert target.read_bytes()==(root/'voice.original').read_bytes()
assert not batch.exists()
for name in ('voice.py','azure_batch.py'):
    data=(root/name).read_bytes()
    compile(data,name,'exec')
    assert data
with batch.open('xb') as f:
    f.write((root/'azure_batch.py').read_bytes())
tmp=src/'voice.py.speech-stage'
with tmp.open('xb') as f:
    f.write((root/'voice.py').read_bytes())
os.replace(tmp,target)
assert target.read_bytes()==(root/'voice.py').read_bytes()
print('Installed verified speech files')
