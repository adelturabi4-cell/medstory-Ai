import json

def save(path,data):
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2),'utf8')

def read(path):
    return json.loads(path.read_text('utf8'))
