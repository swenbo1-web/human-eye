"""Differential checks against the installed Python implementations, outside timing."""
import argparse
import gc
import hashlib
import json
from pathlib import Path
import random
import runpy
import sys
import tempfile
import tracemalloc
import unittest
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE.parent),str(HERE.parent/'bvh_ordered')]
from run_bvh_live_051 import check, installed, save, sha


def bind(root,arm):
    plan=json.loads((root/'PLAN.json').read_bytes())
    entry,binding=installed(Path(plan['arms'][arm]))
    boot=runpy.run_path(str(entry))
    proof=boot['validate_binding'](expected_python=sys.executable)
    sys.path.insert(0,proof['module_root'])
    identity,_=boot['verify_imported_runtime'](proof)
    check(identity['source_sha256']==binding['identity']['source_sha256'],'installation binding')
    return identity


def geometry():
    from human_eye_plugin import _native_kernels as nk, _surface_proximity_032 as old, surface_proximity as s
    rng=random.Random(6283)
    stages=nk._STAGES
    normal=lambda v: ((-v,-v,-v),(v,v,v))
    features=s._bounded_032_features((normal(1<<59),normal(1<<59)))
    check(isinstance(features,nk.Native032Features),'native default dispatch')
    plain=tuple(features)
    kinds=set()
    fallback=0
    total=0
    for scale in (4,1<<26,1<<53,1<<59,(1<<60)-1):
        for row in range(90):
            points=[tuple(rng.randint(-scale,scale) for _ in range(3)) for _ in range(6)]
            if row%9==0: points[1]=points[2]
            if row%9==1: points[3:]=points[:3]
            if row%9==2: points=[(x,y,0) for x,y,z in points]
            tris=s._build_fast_triangles([(0,1,2),(3,4,5)],points)
            prior=(0,1,('old',)) if row%4==0 else None
            if row%4==1: prior=(scale*scale+1,3,('old',))
            logs=[]
            for fs in (plain,features):
                events=[]
                work=old._Work(events.append,{})
                answer=old._nearest_pair(*tris,prior,work,feature_tests=fs)
                logs.append((answer,work.counts,events))
            check(logs[0]==logs[1],'exact features, descriptor, charges and checkpoint order')
            if prior is not None and logs[0][0] is prior:
                check(logs[1][0] is prior,'incumbent retained on tie')
            kinds.add(logs[1][0][2][0])
            fallback+=any(not tri[2] for tri in tris)
            total+=1
    fixed=s._build_fast_triangles([(0,1,2),(3,4,5)],[(0,0,0),(2,0,0),(0,2,0),(1,1,2),(3,1,2),(1,3,2)])
    def trace(fs,stop,remaining):
        events=[]
        def checkpoint(stage):
            events.append(stage)
            if len(events)==stop: raise InterruptedError()
        budget=old._Work(checkpoint,{})
        budget.counts['work_units']=old.MAX_WORK_UNITS-remaining
        try:
            answer=old._nearest_pair(*fixed,None,budget,feature_tests=fs)
        except (InterruptedError,old._DomainError) as exc:
            answer=type(exc).__name__,str(exc)
        return answer,events,budget.counts
    steps=len(trace(plain,0,100)[1])
    for stop in range(1,steps+1):
        check(trace(plain,stop,100)==trace(features,stop,100),'cancellation prefix')
    for remaining in range(steps+1):
        check(trace(plain,0,remaining)==trace(features,0,remaining),'work budget boundary')
    for pts,best in [(((1<<60,0,0),(0,1,0),(0,0,1)),None),(fixed[0][0],(1<<513,3)),
                     (fixed[0][0],(1,1<<513)),(((0,0,0),)*3,None)]:
        events=[]
        check(nk.backend().exact_sweep(pts,fixed[1][0],best,events.append,stages) is NotImplemented and not events,
              'bounded fallback before native charge')
    native=nk.backend()
    pa,pb=fixed[0][0],fixed[1][0]
    reference=native.exact_sweep(pa,pb,None,lambda stage:None,stages)
    nested=[]
    def reenter(stage):
        if not nested:
            nested.append(native.exact_sweep(pa,pb,None,lambda step:None,stages))
    check(native.exact_sweep(pa,pb,None,reenter,stages)==reference and nested==[reference],'reentrant scratch is independent')
    def stop_for_memory(stage):
        raise MemoryError('injected checkpoint exception')
    try: native.exact_sweep(pa,pb,None,stop_for_memory,stages)
    except MemoryError: pass
    else: raise AssertionError('allocation failure did not unwind')
    check(native.exact_sweep(pa,pb,None,lambda stage:None,stages)==reference,'recovery after exception')
    # Keep the actual prepared arrays and tick objects alive to detect retained references.
    left,right=fixed[0][0],fixed[1][0]
    def tick(stage): pass
    ext=nk.backend()
    def exercise():
        for _ in range(4000): ext.exact_sweep(left,right,None,tick,stages)
    exercise()
    refs=tuple(sys.getrefcount(x) for x in (left,right,stages,tick))
    tracemalloc.start()
    gc.collect()
    initial=tracemalloc.get_traced_memory()[0]
    exercise();gc.collect()
    first=tracemalloc.get_traced_memory()[0]
    exercise();gc.collect()
    last,peak=tracemalloc.get_traced_memory()
    tracemalloc.stop()
    check(tuple(sys.getrefcount(x) for x in (left,right,stages,tick))==refs,'no retained arguments')
    check(last-first<8192,'retained Python allocation growth')
    return dict(cases=total,degenerate_cases=fallback,winning_kinds=sorted(kinds),cancellations=steps,
                work_caps=steps+1,reentrant_and_failure_recovery=True,retention_calls=8000,retained_python_bytes=[first-initial,last-initial],
                traced_peak_bytes=peak-initial)


def pixels():
    import numpy as np
    from human_eye_plugin import attention_raster as raster, _native_kernels as nk
    native=nk.backend()
    rng=np.random.default_rng(6284)
    size=64
    rgb=np.array([12,59,173],dtype='uint8')
    def arrays():
        return [np.zeros((size,size,3),dtype='uint8'),np.full((size,size),np.inf),
                np.full((size,size),-1,dtype='int32'),np.full((size,size),-1,dtype='int32')]
    def draw(fn,t,buf,used=0,limit=None):
        color,depth,owner,patches=buf
        if fn=='cpp':
            return native.raster_triangle(t,rgb,color,depth,used,owner,3,patches,5,size,
                                          raster.MAX_PIXEL_SAMPLES if limit is None else limit)
        with patch.object(raster,'MAX_PIXEL_SAMPLES',raster.MAX_PIXEL_SAMPLES if limit is None else limit):
            return raster._raster_triangle(t,rgb,color,depth,used,owner,3,patches,5)
    a,b=arrays(),arrays()
    samples=0
    for i in range(180):
        t=rng.uniform(-1,1,(3,4))
        t[:,3]=rng.uniform(.02,4.,3)
        if i%10==0: t[1]=t[2]
        if i%10==1: t[:,3]=1.
        if i%10==2: t[:,0]=[-1.,0.,1.]
        av=draw('python',t,a);bv=draw('cpp',t,b)
        check(av==bv and all(x.tobytes()==y.tobytes() for x,y in zip(a,b)),'four raster planes bitwise')
        samples+=av
    t=np.array([[-1.,-1.,0.,1.],[1.,-1.,0.,1.],[0.,1.,0.,1.]])
    limit=draw('python',t,arrays())
    for tag in ('python','cpp'):
        data=arrays()
        before=[x.tobytes() for x in data]
        try: draw(tag,t,data,limit=limit-1)
        except ValueError as exc: check('budget' in str(exc),'budget reason')
        else: raise AssertionError('over budget accepted')
        check([x.tobytes() for x in data]==before,'budget before writes')
        check(draw(tag,t,data,limit=limit)==limit,'exact cap')
        check(draw(tag,t,data)==limit,'equal depth repeat')
    # All views are released after fallback, success and budget error.
    data=arrays()
    bad=t.copy();bad[:,3]=1e220
    check(draw('cpp',bad,data) is NotImplemented,'extreme numeric fallback')
    before=tuple(sys.getrefcount(x) for x in (*data,t,rgb))
    for _ in range(256): draw('cpp',t,data)
    check(before==tuple(sys.getrefcount(x) for x in (*data,t,rgb)),'raster buffer ownership')
    for obj in data: obj.resize(obj.size+1,refcheck=False)
    # Red zones at both ends of every output plane, including outermost pixels.
    backing=[np.full(x.size+2,73,dtype=x.dtype) for x in arrays()]
    bounded=[b[1:-1].reshape(v.shape) for b,v in zip(backing,arrays())]
    bounded[1].fill(np.inf)
    draw('cpp',t,bounded)
    check(all(buf[0]==73 and buf[-1]==73 for buf in backing),'frame buffer red zones')
    return dict(bitwise_cases=180,charged_samples=samples,exact_pixel_cap=limit,buffer_reuse_calls=256,
                intact_plane_red_zones=len(backing))


def receipt_replay(root,arm,previous,identity):
    from human_eye_plugin import task_query
    from human_eye_plugin.scene_cache import SpatialSceneCache
    from human_eye_plugin.scene_residency import SceneDeltaDecoder
    from scan_profile import continuation, digest, load_fixture, replay
    plan=json.loads((previous/'PLAN.json').read_bytes())
    archive=Path(plan['archive'])
    check(sha(archive/'PLAN_FIELD_INDEX.json')==plan['fields_identity'] and
          sha(archive/'FIELD_RESULTS.json')==plan['fields_results'],'sealed scan archive')
    index,summary=[json.loads((archive/key).read_bytes()) for key in ('PLAN_FIELD_INDEX.json','FIELD_RESULTS.json')]
    out={}
    for case in ('G60_first','Assembly_first','Panels_first','Contact_control'):
        fx=load_fixture(archive,index,summary,case,1)
        pairs=replay(fx,identity,'parity')['pair_signatures']
        seq=continuation(fx,identity,(0,1,2 if case=='Contact_control' else 17,512))
        out[case]=dict(pairs=len(pairs),per_pair_sha256=digest(pairs),continuation_sha256=digest(seq))
    window=previous/'heavy/field/G508/1'
    accepted=json.loads((window/'accepted.json').read_bytes())
    slot=window/accepted['attempt']
    check(sha(slot/'result.json')==accepted['sha256'],'sealed heavy input')
    raw=(slot/'native/call_1/stdout.txt').read_bytes()
    packet=SceneDeltaDecoder().apply(json.loads(raw.split(b':',1)[1])['result'])
    events=hashlib.sha256()
    count=0
    def stamp(stage):
        nonlocal count
        count+=1
        events.update(stage.encode()+b'\0')
    original=task_query.measure_surface_proximity
    pairs=[]
    def record(*args,**kwargs):
        value=original(*args,**kwargs)
        pairs.append(digest(value))
        return value
    with patch.object(task_query,'measure_surface_proximity',record):
        answer=task_query.surface_nearest_result(packet,SpatialSceneCache(max_bytes=2*1024*1024),stamp,_identity=identity)
    answer['binding'].pop('runtime_source_sha256')
    out['G508']=dict(capture_sha256=hashlib.sha256(raw).hexdigest(),pairs=len(pairs),per_pair_sha256=digest(pairs),
                     checkpoints=count,checkpoint_sha256=events.hexdigest(),answer_sha256=digest(answer))
    save(root/(arm+'_parity.json'),out)


def regression_suite(root,arm,yaw):
    repo=HERE.parents[1]
    sys.path.extend([str(repo),str(repo/'verification')])
    names=['test_scan_slice','test_scan_tree','test_document_queue','test_contact','test_bvh_nearest_051','test_bvh_052']
    names+=['verification.test_'+k for k in ('surface_scan_host','surface_proximity_001','surface_proximity_pruning_001',
             'surface_tasks','surface_scope_regression','surface_reference','surface_owned_task','surface_owned',
             'surface_geometry','selected_task_query','attention_raster','attention_rendering','raster_row_bounds',
             'active_observation_images','active_observation_patch_numerics','active_observation_host')]
    from verification import test_attention_raster
    check(sha(yaw)=='dd44e54e91f2a92d7d3cf72965463a91884407694757585bfda6f4ff813e1df9','historical yaw snapshot')
    # This branch retains the test source; its original input is supplied separately.
    with patch.object(test_attention_raster,'__file__',str(yaw.parents[3]/'test_attention_raster.py')):
        suite=unittest.defaultTestLoader.loadTestsFromNames(names)
        with (root/(arm+'_suite.log')).open('w',encoding='utf8') as stream:
            result=unittest.TextTestRunner(stream=stream,verbosity=2).run(suite)
    save(root/(arm+'_suite.json'),dict(tests=result.testsRun,skips=len(result.skipped),
        errors=[str(t) for t,_ in result.errors],failures=[str(t) for t,_ in result.failures],fixture=sha(yaw)))
    check(result.wasSuccessful(),'regression suite (see log)')


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('root',type=Path)
    ap.add_argument('arm',choices=['base','cpp'])
    ap.add_argument('--previous',type=Path,required=True)
    ap.add_argument('--suite-fixture',type=Path)
    args=ap.parse_args()
    identity=bind(args.root,args.arm)
    if args.suite_fixture:
        regression_suite(args.root,args.arm,args.suite_fixture)
        sys.exit(0)
    if args.arm=='cpp':
        from human_eye_plugin import _native_kernels as nk
        check(sha(Path(nk.backend().__file__))==nk.NATIVE_SHA256,'loaded binary')
        result=dict(geometry=geometry(),pixels=pixels())
        with tempfile.TemporaryDirectory() as tmp:
            site=Path(tmp)/'site-packages'/'human_eye_plugin'
            site.mkdir(parents=True)
            with patch.object(nk,'__file__',str(site/'_native_kernels.py')):
                check(nk.backend.__wrapped__() is None,'missing sidecar falls back')
                binary=site.parents[1]/'native'/'_human_eye_kernels.pyd'
                binary.parent.mkdir()
                binary.write_bytes(b'invalid native payload')
                try: nk.backend.__wrapped__()
                except ImportError as exc: check('identity' in str(exc),'changed sidecar rejected')
                else: raise AssertionError('changed binary admitted')
        save(args.root/'CONTROLS.json',result)
    receipt_replay(args.root,args.arm,args.previous,identity)
