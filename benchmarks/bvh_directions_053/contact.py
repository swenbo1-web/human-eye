"""Screen an exact interval rejection before the 032 solver builds two 3-D rational slices."""
from collections import Counter
from fractions import Fraction
import hashlib
import random
import time
from types import SimpleNamespace
from unittest.mock import patch

from common import digest, paired, require, with_globals
from kernel import frozen_fixtures


def less(a, b):
    return a[0]*b[1] < b[0]*a[1]


def interval(triangle, distances, dim):
    ends = [(point[dim],1) for point,d in zip(triangle,distances) if d == 0]
    for i,j in ((0,1),(1,2),(2,0)):
        di,dj = distances[i],distances[j]
        if (di < 0 < dj) or (dj < 0 < di):
            num = di*triangle[j][dim] - dj*triangle[i][dim]
            den = di-dj
            ends.append((num,den) if den>0 else (-num,-den))
    if not ends:
        return None
    lo = hi = ends[0]
    for value in ends[1:]:
        if less(value,lo):
            lo=value
        if less(hi,value):
            hi=value
    return lo,hi


def make_tree(checked,surface,tally=None):
    original_intersection = checked._intersection
    original_tree = checked._nearest_tree
    def intersection(a,b,na,nb,budget,*,plane_distances=None):
        # Both projected planes incur their existing charge, in the existing order.
        da,db = (None,None) if plane_distances is None else plane_distances
        if da is None:
            da = checked._plane_distances(b,a[0],na,budget)
        if db is None:
            db = checked._plane_distances(a,b[0],nb,budget)
        if (all(v>0 for v in da) or all(v<0 for v in da) or
                all(v>0 for v in db) or all(v<0 for v in db)):
            return []
        direction = checked._cross(na,nb)
        if any(direction):
            k = max(range(3),key=lambda i:abs(direction[i]))
            a_interval,b_interval = interval(a,db,k),interval(b,da,k)
            if a_interval and b_interval and (less(a_interval[1],b_interval[0]) or less(b_interval[1],a_interval[0])):
                if tally is not None:
                    tally['strict_1d_rejections'] += 1
                return []
        # Preserve the original witness for touching, overlapping and coplanar triangles.
        return original_intersection(a,b,na,nb,budget,plane_distances=(da,db))
    leaf = with_globals(checked._nearest_pair,_intersection=intersection)
    tree = with_globals(original_tree,_nearest_pair=leaf)
    def choose(prepared,roots,budget,witness_pair=None,*,feature_tests=None):
        bounded = feature_tests is not None and surface._roots_fit_fast(roots)
        if tally is not None:
            tally['bounded_trees' if bounded else 'checked_trees'] += 1
        solver = tree if bounded else original_tree
        return solver(prepared,roots,budget,witness_pair=witness_pair,feature_tests=feature_tests)
    return choose,intersection


def exact_controls(checked,intersection):
    rng = random.Random(5302)
    tested=0
    for bits in (3,53,250,499):
        lim=1<<bits
        for i in range(40):
            tri = [tuple(rng.randrange(-lim,lim) for _ in range(3)) for _ in range(3)]
            ds = [rng.randrange(-lim**3,lim**3) for _ in range(3)]
            if i%3==0:
                ds[i%2]=0
            if i%5==0:
                ds[2]=0
            for k in range(3):
                actual=interval(tri,ds,k)
                vals=[Fraction(point[k]) for point,d in zip(tri,ds) if d==0]
                for u,v in ((0,1),(1,2),(2,0)):
                    if ds[u]*ds[v]<0:
                        t=Fraction(ds[u],ds[u]-ds[v])
                        vals.append(tri[u][k]+t*(tri[v][k]-tri[u][k]))
                expected=(min(vals),max(vals)) if vals else None
                require((tuple(Fraction(*x) for x in actual) if actual else None)==expected,'exact scalar interval')
                tested+=1
    a=((0,0,0),(4,0,0),(0,4,0))
    triangles = {
        'crossing':((1,1,-1),(1,1,1),(1,4,1)),
        'touch_vertex':((4,0,0),(4,0,1),(5,0,1)),
        'shared_edge':((0,0,0),(4,0,0),(2,0,1)),
        'coplanar_overlap':((0,0,0),(2,0,0),(0,2,0)),
        'coplanar_separate':((5,5,0),(6,5,0),(5,6,0)),
        'nonparallel_separate':((5,0,-1),(5,0,1),(5,4,1))}
    for name,b in triangles.items():
        answers=[]
        for fn in (checked._intersection,intersection):
            events=[]
            budget=checked._Work(events.append,{})
            points=fn(a,b,checked._normal(a),checked._normal(b),budget)
            answers.append((points,budget.counts,events))
        require(answers[0]==answers[1], name)
        require(bool(answers[0][0])==('separate' not in name), name+' expected contact')
    return dict(oracle_intervals=tested,explicit_geometry=list(triangles))


def run(archive):
    from human_eye_plugin import _surface_proximity_032 as checked, surface_proximity as surface, task_query
    from human_eye_plugin.auto_router import _validated_scene
    from human_eye_plugin.runtime_identity import runtime_identity
    from human_eye_plugin.scene_cache import SpatialSceneCache
    identity=runtime_identity()
    base_tree=checked._nearest_tree
    candidate,intersection=make_tree(checked,surface)
    controls=exact_controls(checked,intersection)
    historic=archive.json('031_052.json')['rows']
    def pair_result(a,b):
        trace=hashlib.sha256()
        def checkpoint(s):
            trace.update(s.encode()+b'\0')
        answer=surface.measure_surface_proximity(a,b,checkpoint,retain_exact_rank=True,retain_witness_triangles=True)
        return digest(answer),trace.hexdigest()
    with patch.object(checked,'_nearest_tree',candidate):
        for n,(a,b) in frozen_fixtures().items():
            require(pair_result(a,b)==(digest(historic[n]['result']),historic[n]['checkpoint_order_sha256']), n)
    controls['historical_031']=sorted(historic)
    # A 129 x 129 tree with a wide integer frame must take the original checked route.
    big=float(2**510)
    def wide(name,z):
        return SimpleNamespace(object_id=name,name=name,
            vertices=[(-0.125,0.,z),(big,0.,z),(0.,big,z)], faces=[(0,1,2)]*129)
    broad=(wide('a',0.),wide('b',0.25))
    wide_counts=Counter()
    with patch.object(checked,'_nearest_tree',make_tree(checked,surface,wide_counts)[0]):
        actual=pair_result(*broad)
    require(wide_counts['checked_trees']>0 and not wide_counts['bounded_trees'] and actual==pair_result(*broad),
            'wide integer frame fallback')
    controls['wide_fallback']=dict(wide_counts)
    results={}
    for phase,folder,reps in (('original','offline_final',8),('edited','edited_final',4)):
        packet=archive.json(f'captures/{phase}/candidate/G508/capture.json')
        ref=archive.json(f'{folder}/G508-audit.json')['candidate']
        _,meshes,_=_validated_scene(packet['capture'],_surface_nearest_capture=True,_annotate_scene=False)
        by_id={m.object_id:m for m in meshes}
        focal=by_id.pop(packet['focal_id'])
        signatures={}
        tally=Counter()
        observed=make_tree(checked,surface,tally)[0]
        for oid,peer in sorted(by_id.items()):
            reference=pair_result(focal,peer)
            with patch.object(checked,'_nearest_tree',observed):
                probe=pair_result(focal,peer)
            require(probe==reference and probe[0]==ref['pairs'][oid]['full_sha256'], 'pair return/work/checkpoint order')
            signatures[oid]=dict(result=probe[0],checkpoints_in_order=probe[1])
        rows=[]
        for i in range(reps):
            order=['base','one_dimension'] if i%2==0 else ['one_dimension','base']
            row=dict(order=order)
            for arm in order:
                with patch.object(checked,'_nearest_tree',base_tree if arm=='base' else candidate):
                    work={}
                    start=time.perf_counter_ns()
                    ans=task_query.surface_nearest_result(packet,SpatialSceneCache(),lambda stage:None,
                                                          diagnostics=work,_identity=identity)
                    row[arm]=time.perf_counter_ns()-start
                require(digest(ans)==digest(ref['result']) and work['kernel_calls']==ref['kernels'], 'complete result')
            rows.append(row)
        results[phase]=dict(raw_ns=rows,timing=paired(rows,'one_dimension'),tally=dict(tally),pairs=signatures)
        print(phase,results[phase]['timing'],dict(tally),flush=True)
    return dict(g508=results,controls=controls)
