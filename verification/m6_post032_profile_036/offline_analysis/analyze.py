"""036 read-only historical feasibility extraction; no product imports or solves."""
from __future__ import annotations
import hashlib,json,subprocess
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
PIN='6c93f2375d1073b33e721a168f1fcf610ac6dbdc'
SOURCE_SHA='0f9e6336ec54adf9e7b9a5379b02d2c2cab9f6d1f734138c3fde29e08ccee241'
def ref(p):
    p=Path(p).resolve(strict=True);b=p.read_bytes();return dict(path=str(p),bytes=len(b),sha256=hashlib.sha256(b).hexdigest())
def read(p):return json.loads(Path(p).read_text(encoding='utf8'))
def save(p,v):
    with Path(p).open('x',encoding='utf8',newline='\n') as f:json.dump(v,f,ensure_ascii=False,indent=2,allow_nan=False);f.write('\n')
def merge(intervals):
    result=[]
    for lo,hi in sorted(intervals):
        if result and lo<=result[-1][1]:result[-1]=(result[-1][0],max(hi,result[-1][1]))
        else:result.append((lo,hi))
    return sum(hi-lo for lo,hi in result)
def spans(t):
    result=[]
    for s in t['spans']:
        lo=s['start_offset_ns'];hi=lo+s['duration_ns'];children=[]
        for c in t['spans']:
            if c['parent_span_id']==s['span_id']:
                a=c['start_offset_ns'];b=a+c['duration_ns']
                if not lo<=a<=b<=hi:raise ValueError('child not contained')
                children.append((a,b))
        result.append(dict(name=s['name'],parent_span_id=s['parent_span_id'],span_id=s['span_id'],
            start_offset_ns=lo,inclusive_ns=s['duration_ns'],exclusive_ns=s['duration_ns']-merge(children)))
    return result
def historical(cell):
    folder=Path('D:/he_b32g_release_acceptance/matrix')/cell
    rows=[json.loads(l)for l in (folder/'audit.jsonl').read_text(encoding='utf8').splitlines()]
    records=[r for r in rows if r.get('event')=='observe' and 'task_work'in r]
    traces={r['trace']['request_id']:r['trace']for r in rows if r.get('event')=='request_trace'}
    outer=read(folder/'RESULT.json');assert outer['runtime_source_sha256']==SOURCE_SHA and outer['fixed_commit']==PIN
    observations=[]
    for i,r in enumerate(records):
        work=r['task_work'];pairs=work.get('pairs',{});values=list(pairs.values())if isinstance(pairs,dict)else pairs
        counter_keys=('validated_faces','referenced_vertices','prepared_triangles','tree_builds','tree_build_units',
            'node_pair_visits','leaf_pair_visits','narrow_phase_pairs','work_units','witness_projection_tests',
            'witness_projection_pruned_pairs','witness_projection_credit_spent_units')
        totals={k:sum(p.get('surface_work',{}).get(k,0)for p in values)for k in counter_keys}
        observations.append(dict(index=i,request_id=r['request_id'],trace_id=r['trace_id'],engine_invoked=r['engine_invoked'],
            client_rtt_ns=outer['observations'][i]['rtt_ns'],trace_ns=traces[r['request_id']]['duration_ns'],
            counts={k:v for k,v in work.items()if not isinstance(v,(list,dict))},surface_counter_totals=totals,
            closed_counter_totals={k:sum(p.get('closed_solid_work',{}).get(k,0)for p in values)for k in
                ('validated_faces','referenced_vertices','prepared_triangles','world_tree_builds','candidate_tree_builds','work_units')},
            shared_surface_preparation_count=sum(p.get('surface_work',{}).get('shared_preparation')is True for p in values),
            shared_surface_trees_count=sum(p.get('surface_work',{}).get('shared_trees')is True for p in values),
            spans=spans(traces[r['request_id']]),scope='historical native b32g; not a fresh036 experiment'))
    return dict(inputs=[ref(folder/'audit.jsonl'),ref(folder/'RESULT.json')],observations=observations)
def yanyite():
    folder=ROOT/'verification/m6_scoped_batch_entry_035/private/runs/repeat_01/wave_01/A'
    qa=read(folder/'QUALITY.json');slot=read(folder/'SLOT.json')
    captures=[]
    for i,w in enumerate(qa['work']):
        packet=w['packet'];binding=packet['binding'];region=packet['region'];whole=packet['reference']
        captures.append(dict(index=i,source=ref(w['rx']['path']),request=ref(w['MCP_tx']['path']),public_response=ref(w['MCP_rx']['path']),
            binding=binding,payload_sha256=packet['payload_sha256'],work=w['work'],host_stages=w['stages'],
            selected_faces=len(region['faces']),selected_vertices=len(region['vertices']),reference_faces=len(whole['faces']),
            ordered_source_triangle_sha256=hashlib.sha256(json.dumps(region['source_triangle_indices'],separators=(',',':')).encode()).hexdigest()))
    raw=[json.loads(l)for l in (folder/'client/AUDIT.jsonl').read_text(encoding='utf8').splitlines()]
    ts=[v['trace']for v in raw if v.get('event')=='request_trace' and v['trace']['operation']=='mcp.observe']
    return dict(inputs=[ref(folder/'QUALITY.json'),ref(folder/'SLOT.json'),ref(folder/'client/AUDIT.jsonl')],
        host_captures=captures,product_traces=[dict(request_id=t['request_id'],trace_ns=t['duration_ns'],spans=spans(t))for t in ts],
        public_scope=[dict(index=i,schema=x['result']['schema'],keys=sorted(x['result']),canonical_source_rows=[x['result']['source_triangle_a'],x['result']['source_triangle_b']],
            client_window_ns=x['timing']['client_full_ns'])for i,x in enumerate(slot['tool_receipts'])],
        source_route_finding='measure_selective_region directly computes fresh pair; host lease reuse does not cache preparation/solver/membership',
        limitation='035 A is prior product base, not b32g; sequential high/low/high/low, not the036 high/high/low sequence; private product phase intervals not published')
def main():
    sources={}
    for name in ('surface_proximity.py','source_region.py','task_query.py','read_context.py','scene_cache.py','live_service.py','telemetry.py'):
        data=subprocess.check_output(['git','show',PIN+':human_eye_plugin/'+name],cwd=ROOT)
        p=HERE/'source'/name;p.parent.mkdir(parents=True,exist_ok=True)
        with p.open('xb')as f:f.write(data)
        sources[name]=dict(git=PIN+':human_eye_plugin/'+name,**ref(p))
    for name in ('verification/build_candidate_release.py','examples/agents/target_runtime_entry.py'):
        data=subprocess.check_output(['git','show',PIN+':'+name],cwd=ROOT);p=HERE/'source'/Path(name).name
        with p.open('xb')as f:f.write(data)
        sources[name]=dict(git=PIN+':'+name,**ref(p))
    out=dict(schema='m6-036-offline-feasibility-v1',status='historical_evidence_only',baseline_commit=PIN,baseline_source_sha256=SOURCE_SHA,
        sources=sources,D48=historical('B_D48'),G60=historical('B_G60_D12'),Yanyite_035_A=yanyite(),
        product_imports=0,product_calls=0,Blender_started=0,new_benchmarks=0,production_optimization=False,
        decision='insufficient_evidence_until_fresh036_sequence_and_conditional_phase_probe',script=ref(__file__))
    save(HERE/'EVIDENCE.json',out)
    print(json.dumps(dict(status='PASS',receipt=ref(HERE/'EVIDENCE.json')),ensure_ascii=False))
if __name__=='__main__':main()
