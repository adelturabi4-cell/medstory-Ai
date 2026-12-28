from pathlib import Path
import json,hashlib,pymupdf
root=Path(__file__).parent
old=root.parent/'final_benchmark'
cases=json.loads((old/'reports/cases.json').read_text('utf8'))[:2]
for c in cases:
    ar=c['lang']=='ar'
    c['scan']=False
    c['symptoms']=['دوخة','ألم'] if ar else ['fatigue','pain']
    c['site']='اليد اليسرى' if ar else 'right foot'
    c['region']='اليد' if ar else 'foot'
    c['lines'][1:3]=['يشكو المريض من دوخة.','يشكو المريض من ألم في اليد اليسرى.'] if ar else ['Patient reports fatigue.','Patient reports pain in the right foot.']
    for lab,value in zip(c['labs'],['1.62','4.3'] if ar else ['7.6','156']):
        lab[1]=value
    for i,lab in enumerate(c['labs']):
        c['lines'][4+i]=f'{lab[0]} {lab[1]} {lab[2]} ({" - ".join(lab[3])})'
    lines=c['source'].splitlines()[:2]+c['lines']+['Page 1']
    c['source']='\n'.join(lines)+'\n'
    d=pymupdf.open()
    p=d.new_page(width=680,height=540)
    for i,line in enumerate(lines):
        y=40+i*43
        if ar and i not in (6,7,10):
            p.insert_htmlbox((30,y-20,650,y+18),f'<div dir="rtl">{line}</div>',css='@font-face {font-family:Arial;src:url(arial.ttf)} body {font-family:Arial;font-size:16pt;}',archive=pymupdf.Archive('C:/Windows/Fonts'))
            x=p.get_contents()[-1]
            d.update_stream(x,b'/Span << /ActualText <FEFF'+line.rstrip('.').encode('utf-16-be').hex().encode()+b'> >> BDC\n'+d.xref_stream(x)+b'\nEMC')
        else:
            p.insert_text((30,y),line,fontsize=16)
    path=root/c['path']
    d.save(path,deflate=True)
    c['sha256']=hashlib.sha256(path.read_bytes()).hexdigest()
(root/'reports/cases.json').write_text(json.dumps(cases,ensure_ascii=False),'utf8')
for file in ['analysis_run.py','analysis_util.py','benchmark.py','quality.py']:
    s=(old/file).read_text('utf8').replace('MS-FB-8427','MS-SPEECH-973').replace("('cold','warm')","('original','optimized')").replace("mode=='cold'","mode=='original'").replace("folder.parent/'narration-cache'","folder/'narration-cache'").replace("assert cache.exists()","assert not cache.exists()").replace("assert bool(events)==(mode=='original')","assert events")
    if file=='benchmark.py':
        s=s.replace('    voice.make(lang,','    if mode=="optimized":\n        import candidate\n        candidate.install(voice,measure_azure)\n    voice.make(lang,').replace('    if mode==\'original\':','    if True:').replace('    else:\n        assert not cache.exists()','').replace('    events.clear()','    events.clear()\n    video.encoder_options.cache_clear()')
        s=s.replace('    try:\n        result=azure_synthesis(*args,**kwargs)','    try:\n        result=azure_synthesis(*args,**kwargs)').replace('        entry[\'samples\']=len(result)','        entry[\'samples\']=len(result)')
    (root/file).write_text(s,'utf8')
