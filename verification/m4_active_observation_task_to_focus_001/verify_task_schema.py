"""Check task-only and legacy argument examples against actual advertised schema rules."""
import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import re

TYPES={'object':dict,'array':list,'string':str,'boolean':bool,'integer':int,'number':(int,float),'null':type(None)}


def conforms(value,schema):
    if isinstance(schema,bool):
        return schema
    if 'const' in schema and value!=schema['const']:
        return False
    if 'enum' in schema and value not in schema['enum']:
        return False
    if 'type' in schema:
        alternatives=schema['type']
        if isinstance(alternatives,str):
            alternatives=[alternatives]
        if not any(isinstance(value,TYPES[t]) and not (t in ('number','integer') and isinstance(value,bool))
                   for t in alternatives):
            return False
    if 'not' in schema and conforms(value,schema['not']):
        return False
    if 'anyOf' in schema and not any(conforms(value,s) for s in schema['anyOf']):
        return False
    if 'oneOf' in schema and sum(conforms(value,s) for s in schema['oneOf'])!=1:
        return False
    if 'allOf' in schema and not all(conforms(value,s) for s in schema['allOf']):
        return False
    if 'if' in schema:
        branch='then' if conforms(value,schema['if']) else 'else'
        if branch in schema and not conforms(value,schema[branch]):
            return False
    if isinstance(value,dict):
        if set(schema.get('required',[]))-set(value):
            return False
        props=schema.get('properties',{})
        return all(conforms(x,props.get(k,schema.get('additionalProperties',True))) for k,x in value.items())
    if isinstance(value,str):
        return (len(value)>=schema.get('minLength',0)
                and len(value)<=schema.get('maxLength',len(value))
                and ('pattern' not in schema or re.search(schema['pattern'],value) is not None))
    if isinstance(value,list):
        return (schema.get('minItems',0)<=len(value)<=schema.get('maxItems',len(value))
                and all(conforms(x,schema.get('items',True)) for x in value))
    return True


def actual_schema(path):
    raw=path.read_bytes()
    frames=[json.loads(x) for x in raw.splitlines()]
    data=next(x['result'] for x in frames if x['id']==2)
    tool,=(t for t in data['tools'] if t['name']=='human_eye_scene_observe')
    return tool['inputSchema'],sha256(raw).hexdigest()


def verify(root):
    before=root/'preflight'
    matrix=json.loads((before/'TASK_MATRIX.json').read_bytes())['cases']
    out={}
    old_schema,new_schema=(actual_schema(before/'packaged_cli/verified'/arm/'RX.bin') for arm in 'AB')
    old,old_sha=old_schema
    new,new_sha=new_schema
    for key,case in matrix.items():
        args=case['arguments']
        assert not conforms(args,old) and conforms(args,new),(key,'frozen_natural_path_schema')
        out[key]={'A':False,'B':True}
    base=deepcopy(matrix['rail_panel']['arguments'])
    variants={}
    for key,val in {'focal_id':'x','reference_id':'y','goal':{},'scene_delta':{},'task_context':{}}.items():
        variants[key]={**base,key:val}
    for key,val in {'objects':[{'name':'A'}],'focus':'auto','region_task':{},'task_query':{}}.items():
        variants[key]={**base,'query':{**base['query'],key:val}}
    variants['blank']={**base,'task_instruction':'   '}
    for key,args in variants.items():
        assert not conforms(args,new),(key,'conflicting_task_scope_schema')
        out['bad_'+key]={'B':False}
    legacy=[
        {'query':{'mode':'active_observation','objects':[{'name':'Widget'}],'focus':'auto'},'include_image':False},
        {'query':{'mode':'active_observation'},'include_image':True,'task_instruction':''},
        {'query':{'mode':'directory'},'include_image':False},
    ]
    for i,args in enumerate(legacy,1):
        assert conforms(args,old) and conforms(args,new),('legacy_schema',i)
        out[f'legacy_{i}']={'A':True,'B':True}
    targets={'passed':True,'actual_console_tool_list_wire_sha256':{'A':old_sha,'B':new_sha},
             'checked_examples':out,'runtime_calls':0,'blender_launches':0,'model_calls':0}
    with (before/'TASK_SCHEMA_GATE.json').open('x',encoding='utf8',newline='\n') as f:
        json.dump(targets,f,ensure_ascii=False,indent=2)
        f.write('\n')
    print(json.dumps(targets,ensure_ascii=False))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=lambda path:Path(path).resolve(strict=True))
    verify(p.parse_args().root)

