"""Independent scene transfer and unsuccessful-probe costs for the 053 contact experiment."""
from collections import Counter
import hashlib
import random
import time
from unittest.mock import patch

from common import digest, paired, require
from contact import make_tree


def run(archive):
    from human_eye_plugin import _surface_proximity_032 as checked, surface_proximity as surface, task_query
    from human_eye_plugin.auto_router import _validated_scene
    from human_eye_plugin.runtime_identity import runtime_identity
    from human_eye_plugin.scene_cache import SpatialSceneCache
    identity=runtime_identity()
    base_tree=checked._nearest_tree
    probe,intersection=make_tree(checked,surface)
    scenes={}
    for name,phase,folder in [('Assembly','original','offline_final'),('Assembly','edited','edited_final'),
                              ('G60','original','offline_final')]:
        packet=archive.json(f'captures/{phase}/candidate/{name}/capture.json')
        ref=archive.json(f'{folder}/{name}-audit.json')['candidate']
        def query():
            work={}
            ans=task_query.surface_nearest_result(packet,SpatialSceneCache(),lambda stage:None,
                                                 diagnostics=work,_identity=identity)
            return ans,work
        _,meshes,_=_validated_scene(packet['capture'],_surface_nearest_capture=True,_annotate_scene=False)
        lookup={m.object_id:m for m in meshes}
        direct={}
        for oid,item in ref['pairs'].items():
            if item['solver']=='032':
                signatures=[]
                for arm in (base_tree,probe):
                    trace=hashlib.sha256()
                    with patch.object(checked,'_nearest_tree',arm):
                        res=surface.measure_surface_proximity(lookup[packet['focal_id']],lookup[oid],
                            lambda s:trace.update(s.encode()+b'\0'),retain_exact_rank=True,retain_witness_triangles=True)
                    signatures.append((digest(res),trace.hexdigest()))
                require(signatures[0]==signatures[1] and signatures[0][0]==item['full_sha256'],'full 032 holdout pair')
                direct[oid]=signatures[0]
        tally=Counter()
        with patch.object(checked,'_nearest_tree',make_tree(checked,surface,tally)[0]):
            answer,expected=query()
        require(digest(answer)==digest(ref['result']), 'holdout instrumentation')
        rows=[]
        for wave in range(8):
            order=['base','one_dimension'] if wave%2==0 else ['one_dimension','base']
            row=dict(order=order)
            for arm in order:
                with patch.object(checked,'_nearest_tree',base_tree if arm=='base' else probe):
                    start=time.perf_counter_ns()
                    answer,work=query()
                    row[arm]=time.perf_counter_ns()-start
                require(digest(answer)==digest(ref['result']) and digest(work)==digest(expected),'holdout query parity')
            rows.append(row)
        scenes[phase+'_'+name]=dict(timing=paired(rows,'one_dimension'),raw_ns=rows,tally=dict(tally),direct_032=direct)
    a=((0,0,0),(4,0,0),(0,4,0))
    prototypes={'disjoint':((1,5,-1),(1,5,1),(1,7,1)),
                'crossing':((1,1,-1),(1,1,1),(1,4,1)),
                'equal_endpoint':((1,3,0),(1,4,-1),(1,4,1)),
                'coplanar':((0,0,0),(2,0,0),(0,2,0))}
    cases={}
    for name,other in prototypes.items():
        rng=random.Random(5303)
        prepared=[]
        for j in range(128):
            factor=rng.randrange(1<<30,1<<47)
            shift=[rng.randrange(-1<<52,1<<52) for _ in range(3)]
            def coords(tri):
                return tuple(tuple(factor*point[(k+j)%3]+shift[k] for k in range(3)) for point in tri)
            left,right=coords(a),coords(other)
            na,nb=checked._normal(left),checked._normal(right)
            da=tuple(checked._dot(na,checked._sub(p,left[0])) for p in right)
            db=tuple(checked._dot(nb,checked._sub(p,right[0])) for p in left)
            prepared.append((left,right,na,nb,(da,db)))
        rows=[]
        for i in range(12):
            order=['base','one_dimension'] if i%2==0 else ['one_dimension','base']
            row=dict(order=order)
            results={}
            for arm in order:
                events=[]
                budget=checked._Work(events.append,{})
                fn=checked._intersection if arm=='base' else intersection
                start=time.perf_counter_ns()
                points=[fn(a,b,na,nb,budget,plane_distances=ds) for a,b,na,nb,ds in prepared]
                row[arm]=time.perf_counter_ns()-start
                results[arm]=(points,budget.counts,events)
            require(results['base']==results['one_dimension'] and
                    all(bool(points)==(name!='disjoint') for points in results['base'][0]), 'contact mix '+name)
            rows.append(row)
        cases[name]=dict(timing=paired(rows,'one_dimension'),raw_ns=rows,pairs_per_sweep=len(prepared))
    return dict(queries=scenes,synthetic_contact_mix=cases)
