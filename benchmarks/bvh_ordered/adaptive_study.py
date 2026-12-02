"""Calibrate then evaluate multilateral BVH dispatch on indexed, immutable pair batches."""
import argparse
import ctypes
import hashlib
import json
from pathlib import Path
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
from adaptive_pool import Pool, bind, check, digest, merge, solve
from adaptive_router import bucket, calibrate, decide, split


def write(path,value):
    with path.open('xb') as f:
        f.write((json.dumps(value,indent=2,allow_nan=False)+'\n').encode())


def resources(physical):
    class Memory(ctypes.Structure):
        _fields_=[('length',ctypes.c_ulong),('load',ctypes.c_ulong)]+[
            (k,ctypes.c_ulonglong) for k in ('total','available','page','freepage','virtual','freevirtual','extended')]
    mem=Memory()
    mem.length=ctypes.sizeof(mem)
    mask,system=ctypes.c_size_t(),ctypes.c_size_t()
    kernel=ctypes.windll.kernel32
    check(kernel.GlobalMemoryStatusEx(ctypes.byref(mem)) and
          kernel.GetProcessAffinityMask(ctypes.c_void_p(-1),ctypes.byref(mask),ctypes.byref(system)),
          'host resources')
    return min(physical,mask.value.bit_count()),mem.available


class Archive:
    def __init__(self,plan):
        self.root=Path(plan['archive'])
        raw=(self.root/plan['index']).read_bytes()
        check(hashlib.sha256(raw).hexdigest()==plan['index_sha256'],'frozen archive index')
        self.hashes=json.loads(raw)
        self.source=plan['installed']['source']
        self.host=plan['installed']['host']

    def read(self,name):
        value=(self.root/name).read_bytes()
        check(hashlib.sha256(value).hexdigest()==self.hashes[name],name)
        return value

    def case(self,case,window):
        from human_eye_plugin.auto_router import _validated_scene
        from human_eye_plugin.scene_residency import SceneDeltaDecoder
        folder=f'field/{case}/{window}'
        slot=folder+'/'+json.loads(self.read(folder+'/accepted.json'))['attempt']
        row=json.loads(self.read(slot+'/result.json'))
        if row['mode']=='fresh':
            first=1+4*row['order'].index('candidate')
            indices=range(first,first+3)
            target='scan_first'
        else:
            sequences=row['sequences']
            # The coordinator edit consumes a native sequence number without a capture.
            prefix=slot+'/native/call_'
            captures=sorted(int(name[len(prefix):].split('/')[0]) for name in self.hashes
                            if name.startswith(prefix) and name.endswith('/stdout.txt'))
            check(len(captures)==sum(map(len,sequences)),'edited capture count')
            indices=[captures[sequences[0].index('candidate')],captures[len(sequences[0])+sequences[1].index('candidate')]]
            target='after_first'
        decoder=SceneDeltaDecoder()
        for i in indices:
            line=self.read(f'{slot}/native/call_{i}/stdout.txt')
            check(line.startswith(b'HUMAN_EYE_BLENDER_MCP:'),'native envelope')
            packet=decoder.apply(json.loads(line.split(b':',1)[1])['result'])
        answers=json.loads(self.read(slot+'/candidate/answers.json'))
        answer=answers[target]
        check(answer['status']=='complete' and packet['capture']['revision']==answer['binding']['scene_revision'] and
              answer['binding']['runtime_source_sha256']==self.source and
              packet['binding']['host_source_sha256']==self.host and packet['protocol']=='single-read-surface-scan-v1','binding')
        observations=[v['task_work'] for line in self.read(slot+'/candidate/audit.jsonl').splitlines()
                      if (v:=json.loads(line))['event']=='observe']
        audit=observations[list(answers).index(target)]
        _,objects,_=_validated_scene(packet['capture'],_surface_scan_capture=True,_annotate_scene=False)
        meshes={o.object_id:o for o in objects}
        matches={tuple(obj['id'] for obj in m['objects']):m for m in answer['matches']}
        selected=[]
        for item in audit['dispositions']:
            ids=item['object_ids']
            work=audit['pairs'].get(json.dumps(ids,separators=(',',':')))
            if work is not None and work['surface_pair_count']==1:
                selected.append((ids,item,work['surface_work']))
        tickets=[(i,*ids) for i,(ids,_,_) in enumerate(selected)]
        check(len(tickets)==audit['kernel_calls'] and len({(a,b) for _,a,b in tickets})==len(tickets),'real admissions')
        # Build the scientific oracle outside the timed window.
        rows,_=solve(meshes,tickets,time.perf_counter_ns()+90_000_000_000)
        expected={}
        for (i,a,b,result,_),(_,disposition,work) in zip(rows,selected,strict=True):
            check(result['work']==work and result['distance_m']==disposition['distance_m'],'archived charges and distance')
            if (a,b) in matches:
                for field in ('distance_m','point_a_world','point_b_world','method','witness_status'):
                    check(result[field]==matches[(a,b)][field],'canonical witness')
            expected[i]=digest(result)
        return dict(meshes=meshes,tickets=tickets,expected=expected,asset=row['asset'],
                    hits=audit['cache_hits'],coverage=answer['coverage'],oracle=digest(expected))


def trial(plan_path, case, tickets, requested, pool=None, *, model=None, hardware=None, remaining_s=30.):
    deadline=time.perf_counter_ns()+int(remaining_s*1e9)
    decision=None
    # Start before reading selector inputs, materialising meshes or opening new processes.
    started=time.perf_counter_ns()
    width=requested
    if requested=='auto':
        capacity,memory=resources(hardware['physical_cores'])
        weights=[model['bucket_ms'].get(bucket(case['meshes'],t)) for t in tickets]
        width,reason,est=decide(weights,model,ready=pool is not None,capacity=capacity,free_bytes=memory,
                               remaining_ms=(deadline-time.perf_counter_ns())/1e6,independent=True)
        decision=dict(width=width,reason=reason,est_ms=est,capacity=capacity,free_bytes=memory)
    acquired=None
    if width==1:
        rows,metrics=solve(case['meshes'],tickets,deadline)
        messages=[dict(rows=rows,metrics=metrics)]
    else:
        try:
            if pool is None:
                acquired=Pool(plan_path,width,deadline)
            messages=(acquired or pool).query(split(tickets,width),case['meshes'],deadline)
        finally:
            if acquired is not None:
                acquired.close()
    ordered=merge(tickets,messages)
    elapsed=time.perf_counter_ns()-started
    check(time.perf_counter_ns()<deadline,'original absolute deadline')
    for (i,_,_),(result,_) in zip(tickets,ordered,strict=True):
        check(digest(result)==case['expected'][i],'whole result, exact rank, witness and charged work')
    return dict(requested=requested,width=width,ns=elapsed,decision=decision,
                lanes=[msg['metrics'] for msg in messages],pair_ns=[ns for _,ns in ordered],
                startup_ns=acquired.start_ns if acquired else 0,close_ns=acquired.close_ns if acquired else 0,
                returncodes=acquired.returncodes if acquired else [])


def rotating(items,i):
    offset=i%len(items)
    result=items[offset:]+items[:offset]
    return result if (i//len(items))%2==0 else list(reversed(result))


def training(plan_path,plan,archive):
    root=plan_path.parent
    check(not (root/'MODEL.json').exists(),'new calibration output')
    full=[archive.case(n,1) for n in ('G60_first','Assembly_first')]
    shapes=[]
    cells=[]
    starts={2:[],4:[]}
    lives=[]
    for wave in range(plan['calibration_rounds']):
        for width in rotating([2,4],wave):
            pool=Pool(plan_path,width,time.perf_counter_ns()+30_000_000_000)
            try:
                for case in full:
                    for tickets in (case['tickets'][:8],case['tickets']):
                        modes=[1,width] if width==2 else [width]
                        for n in rotating(modes,wave):
                            row=trial(plan_path,case,tickets,n,pool)
                            row['buckets']=[bucket(case['meshes'],t) for t in tickets]
                            row['wave']=wave+1
                            if n==1:
                                shapes.extend(zip(row['buckets'],row['pair_ns']))
                            cells.append(row)
            finally:
                pool.close()
            starts[width].append(pool.start_ns+pool.close_ns)
            lives.append(dict(width=width,ready=pool.ready,start_ns=pool.start_ns,close_ns=pool.close_ns,
                              returncodes=pool.returncodes))
    model=calibrate(shapes,cells,starts)
    write(root/'TRAINING.json',dict(cells=cells,pools=lives))
    write(root/'MODEL.json',model)
    print('frozen model',digest(model),flush=True)


def evaluate(plan_path,plan,archive):
    root=plan_path.parent
    model=json.loads((root/'MODEL.json').read_bytes())
    model_digest=digest(model)
    data={k:archive.case(k,2 if k in ('Assembly_first','G60_first') else 1)
          for k in ('G60_first','Assembly_first','G60_scan_edit','Assembly_scan_edit','Contact_control')}
    cases=[('G60_full','G60_first',None),('G60_17','G60_first',17),('Assembly_full','Assembly_first',None),
           ('Assembly_1','Assembly_first',1),('G60_edit','G60_scan_edit',None),
           ('Assembly_edit','Assembly_scan_edit',None),('Contact_full','Contact_control',None)]
    inventory={k:{a:o[a] for a in ('asset','oracle','coverage','hits')} for k,o in data.items()}
    for thermal,rounds in [('ready',plan['offline_warm_rounds']),('cold',plan['offline_cold_rounds'])]:
        for wave in range(rounds):
            output=root/f'{thermal}_{wave+1:02d}.json'
            if output.exists():
                check(json.loads(output.read_bytes())['model_sha256']==model_digest,'frozen model on resume')
                continue
            pool=Pool(plan_path,4,time.perf_counter_ns()+30_000_000_000) if thermal=='ready' else None
            values={}
            try:
                for j,(name,k,limit) in enumerate(rotating(cases,wave)):
                    case=data[k]
                    tickets=case['tickets'][:limit]
                    result=[]
                    for mode in rotating([1,2,4,'auto'],wave+j):
                        result.append(trial(plan_path,case,tickets,mode,pool,model=model,hardware=plan['hardware']))
                    values[name]=dict(tickets=len(tickets),modes=result)
            finally:
                if pool is not None:
                    pool.close()
            closed=dict(start_ns=pool.start_ns,close_ns=pool.close_ns,ready=pool.ready,returncodes=pool.returncodes) if pool else None
            write(output,dict(model_sha256=model_digest,wave=wave+1,thermal=thermal,cases=values,inventory=inventory,pool=closed))
            print(thermal,wave+1,flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('plan',type=Path)
    p.add_argument('task',choices=['train','evaluate'])
    args=p.parse_args()
    plan_path=args.plan.resolve()
    plan=json.loads(plan_path.read_bytes())
    bind(plan['release'],plan['installed'])
    (training if args.task=='train' else evaluate)(plan_path,plan,Archive(plan))


if __name__=='__main__':
    main()
