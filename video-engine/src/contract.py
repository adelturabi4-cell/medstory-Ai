"""Export the live contract with standalone nested schemas for frontend validation."""
from pathlib import Path
import json
from jsonschema import Draft202012Validator
ROOT=Path(__file__).resolve().parents[1]
def load(path):return json.loads(path.read_text('utf8'))
def save(name,obj):(ROOT/name).write_text(json.dumps(obj,indent=2,ensure_ascii=False),'utf8')

def build():
    schema=load(ROOT/'media-openapi.json')
    req=schema['components']['schemas']['JobRequest']
    doc={'$schema':'https://json-schema.org/draft/2020-12/schema','title':'MedStory generation request',
         'type':'object','required':['video_plan','verified_facts','source'],'additionalProperties':False,
         'properties':{'languages':{'type':'array','items':{'enum':['en','ar']},'uniqueItems':True,
                                      'minItems':1,'maxItems':2,'default':['en','ar']}}}
    defs={}
    for key,filename in [('video_plan','VideoPlan'),('verified_facts','VerifiedFacts')]:
        part=load(ROOT/'input/schemas'/(filename+'.json'))
        part.pop('$schema',None)
        for label,definition in part.pop('$defs').items():
            if label in defs:assert defs[label]==definition
            defs[label]=definition
        doc['properties'][key]=part
    doc['$defs']=defs
    source=load(ROOT/'input/openapi.json')['components']['schemas']
    for key in ('Decision','SourceReview','ReviewedPage','LabCorrection'):
        defs[key]=json.loads(json.dumps(source[key]).replace('#/components/schemas/','#/$defs/'))
    doc['properties']['source']={'type':'object','required':['fictional','source_id','sha256','pages','source_review','decisions'],
        'properties':{'fictional':{'type':'boolean'},'simulated_review':{'type':'boolean'},'clinical_validation':{'type':'boolean'},
            'source_id':{'type':'string'},'sha256':{'type':'string','pattern':'^[0-9a-f]{64}$'},
            'pages':{'type':'array','items':{'$ref':'#/$defs/ReviewedPage'},'minItems':1},
            'source_review':{'$ref':'#/$defs/SourceReview'},'decisions':{'type':'array','items':{'$ref':'#/$defs/Decision'},'minItems':1}}}
    Draft202012Validator.check_schema(doc)
    validator=Draft202012Validator(doc)
    for path in [ROOT/'cases/demo-042',*(ROOT/'input/fixtures').iterdir()]:
        validator.validate({k:load(path/(k+'.json')) for k in ('video_plan','verified_facts','source')})
    save('generation.schema.json',doc)
    print('Validated four full request bodies')
if __name__=='__main__':build()
