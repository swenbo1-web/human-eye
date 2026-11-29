"""Cross native and archived world vertices within their original public binding context on the baseline installation."""
from pathlib import Path
from copy import deepcopy
from hashlib import sha256
import json,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
sys.path.insert(0,str(HERE));from verify_holdout import prior
sys.path.insert(0,str(ROOT.parent/'M4-ACTIVE-OBSERVATION-USABILITY-001'/'review/admin'))
from public_live_review import native_capture
from scope_review import examine
OUT=HERE/'precision_bridge'
def build():
    root=ROOT/'slots/A';closed=prior.read(root/'HOST_CLOSED.json');cache={};caps={}
    for i,e in enumerate(closed['events'],1):
        packet=prior.read(root/'host_wire'/f'{i:03}'/'RX.bin')['result']['result']
        captured=native_capture(json.loads(packet.removeprefix('HUMAN_EYE_BLENDER_MCP:'))['result'],cache)
        if e['scenario'].startswith('q'):caps[e['scenario']]=captured
    maps=prior.read(ROOT/'preflight/fixture/TRUTH.json')['cases'];truth={};idx={}
    dst=OUT/'holdout_inputs';dst.mkdir(parents=True,exist_ok=False)
    for k in ['q02w','q03w','q05s','q05w']:
        old=prior.source(k,HERE/'qualified');live=caps[k]
        a={m['name']:m for m in old['capture']['meshes']};b={m['name']:m for m in live['meshes']}
        aliases=maps[k]['role_mapping']
        for mode,context,current in [('archive_native_vertices','archive',True),('native_archive_vertices','native',False),('native_native_vertices','native',True)]:
            label=k+'_'+mode;v=deepcopy(old);v['id']=label
            if context=='native':
                v['capture']=deepcopy(live)
                q=v['arguments']['query'];q['objects']=[{'name':maps[k]['target']}];q['focus']['task_region']['reference']={'name':maps[k]['reference']}
            table={m['name']:m for m in v['capture']['meshes']}
            for alias in aliases:
                before,after=a[alias['archived_name']],b[alias['current_name']]
                assert before['faces']==after['faces']
                target=table[alias['archived_name'] if context=='archive' else alias['current_name']]
                target['vertices']=deepcopy((after if current else before)['vertices'])
            prior.rebind(v)
            raw=prior.g.canonical(v);(dst/(label+'.json')).write_bytes(raw);idx[label]=dict(case=label,sha256=sha256(raw).hexdigest());truth[label]={}
    prior.write(dst/'INDEX.json',idx);prior.write(OUT/'TRUTH.json',truth)
def audit():
    out={};baseline=prior.read(HERE/'qualified/A_REVIEW.json');real=prior.read(HERE/'NATIVE_REVIEW.json')['A']['cases']
    for label in prior.read(OUT/'TRUTH.json'):
        case=prior.source(label,OUT);root=OUT/'holdout_runs/A'/label;k,which=label.split('_',1)
        tx,rx,p=[prior.read(root/j) for j in ('REQUEST.json','RESPONSE.json','PRODUCER.json')]
        assert tx['params']['arguments']==case['arguments'] and rx['id']==tx['id'] and not rx['result'].get('isError')
        raw=rx['result']['content'];body=json.loads(raw[0]['text']);v=examine(case,p,body,raw,use_rays=False)
        assert v['optic']['all_objects_owner_or_source_mismatches']==0 and v['rendered']<=2
        row=out.setdefault(k,dict(actual_native=real[k]['pixels'],actual_archive=baseline[k]['optic']['selected']))
        row[which]=v['optic']['selected']
    prior.write(OUT/'RESULT.json',out);print(out,flush=True)
if __name__=='__main__':
    if sys.argv[1]=='prepare':build()
    elif sys.argv[1]=='audit':audit()
    else:prior.run(OUT,'A',ROOT.parent/'M4-ACTIVE-OBSERVATION-USABILITY-001/install/candidate-site')
