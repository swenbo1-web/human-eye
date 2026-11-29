"""Diagnose search on four disclosed components. Replace a labelled patch only in a derived replay,
prove its planar coverage is identical, and check every candidate pose on the original full triangles.
The comparator has fixture labels; these are unavailable to production camera selection.
"""
from collections import Counter, defaultdict
from copy import deepcopy
from fractions import Fraction as F
from hashlib import sha256
from pathlib import Path
import sys
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from contour_review import ROOT, read, prior, raster, signed_area, changes_at_endpoints
from aperture_review import actual_captures
WORK = HERE/'outline_diagnostic'
INDICES = dict(w01=(3,117,2165), hole_open=(7,0,512), hole_filled=(7,0,576), closed_self=(3,117,693))

def cross(a, b):
    return tuple(a[(i+1)%3]*b[(i+2)%3]-a[(i+2)%3]*b[(i+1)%3] for i in range(3))

def oriented(tri):
    return tri if signed_area(tri)>0 else [tri[0], tri[2], tri[1]]

def corners(loop):
    return [p for i,p in enumerate(loop) if signed_area([loop[i-1], p, loop[(i+1)%len(loop)]])]

def rectangle_patch(mesh, start, stop):
    faces = mesh['faces'][start:stop]
    verts = {i:tuple(map(F,mesh['vertices'][i])) for triangle in faces for i in triangle}
    a,b,c = [verts[i] for i in faces[0]]
    normal = cross([y-x for x,y in zip(a,b)], [y-x for x,y in zip(a,c)])
    axis = max(range(3), key=lambda i:abs(normal[i]))
    assert normal[axis]
    assert all(sum(n*(p-c) for n,p,c in zip(normal,v,a))==0 for v in verts.values())
    points = {i:tuple(v for j,v in enumerate(pt) if j!=axis) for i,pt in verts.items()}
    vertex = {p:i for i,p in points.items()}
    edges = Counter()
    chain = defaultdict(Counter)
    area = F(0)
    for values in faces:
        tri = oriented([points[i] for i in values])
        assert signed_area(tri)>0
        area += signed_area(tri)
        changes_at_endpoints(chain,tri,1)
        for edge in zip(tri,tri[1:]+tri[:1]):
            edges[edge]+=1
    counts = {edge:n-edges[edge[::-1]] for edge,n in edges.items()}
    segments = [(a,b) for (a,b),n in counts.items() if n>0]
    assert all(abs(n)<=1 for n in counts.values())
    following = dict(segments)
    assert len(segments)==len(following)==len(set(following.values()))
    loops = []
    while following:
        point = min(following)
        ring = []
        while point in following:
            ring.append(point)
            point = following.pop(point)
        assert point == ring[0]
        loops.append(corners(ring))
    outer, = [ring for ring in loops if signed_area(ring)>0]
    holes = [ring for ring in loops if signed_area(ring)<0]
    assert len(outer)==4 and len(holes)<=1 and all(len(h)==4 for h in holes)
    if not holes:
        triangles = [[outer[0],outer[1],outer[2]], [outer[0],outer[2],outer[3]]]
    else:
        inner = list(reversed(holes[0]))
        for shift in range(4):
            triangles = []
            for i in range(4):
                j=(i+1)%4
                oi,oj=outer[i],outer[j]
                ii,ij=inner[(i+shift)%4],inner[(j+shift)%4]
                triangles.extend(([oi,oj,ij],[oi,ij,ii]))
            if all(signed_area(t)>0 for t in triangles):
                break
    assert all(signed_area(t)>0 for t in triangles)
    assert sum(signed_area(t) for t in triangles) == area
    for t in triangles:
        changes_at_endpoints(chain,t,-1)
    assert all(not any(v.values()) for v in chain.values())
    return [[vertex[v] for v in t] for t in triangles], dict(source_faces=len(faces), new_faces=len(triangles), outer_corners=4, holes=len(holes),
           projected_area=str(area), plane_exact=True, boundary_winding_exact=True)

def source_data():
    actual = actual_captures('B')
    inputs = dict(w01=prior.source('w01',HERE/'qualified'))
    wire = read(ROOT/'slots/B/WIRE_INDEX.json')
    for name,cap in actual.items():
        entry, = [e for e in wire if e['label']==name]
        tx = read(ROOT/'slots/B/wire'/f"{entry['id']:03}"/'TX.bin')
        inputs[name] = dict(id=name, capture=cap, arguments=tx['params']['arguments'], clear_direction_world=None)
    return inputs

def prepare(native_only=False):
    folder = WORK/'holdout_inputs'
    folder.mkdir(parents=True,exist_ok=False)
    idx, geom = {}, {}
    for key,original in source_data().items():
        if native_only and key=='w01':continue
        data=deepcopy(original)
        data['id']=key
        data['clear_direction_world']=None
        location,start,stop=INDICES[key]
        mesh=data['capture']['meshes'][location]
        assert stop==len(mesh['faces'])
        triangles,geom[key]=rectangle_patch(mesh,start,stop)
        mesh['faces'][start:stop]=triangles
        if native_only:
            # The original Blender edge hints describe the old triangle tessellation.
            # Regenerate only hints on the derived mesh, using all its surviving triangles.
            mesh['edges']=sorted({tuple(sorted(edge)) for face in mesh['faces'] for edge in zip(face,face[1:]+face[:1])})
        # Retain vertices and their bounds. Every transformed request gets an independent revision.
        prior.rebind(data)
        assert data['arguments']==original['arguments']
        raw=prior.g.canonical(data)
        (folder/(key+'.json')).write_bytes(raw)
        idx[key]=dict(case=key,sha256=sha256(raw).hexdigest())
    prior.write(folder/'INDEX.json',idx)
    prior.write(WORK/'TRUTH.json',{key:{} for key in idx})
    prior.write(WORK/'COVERAGE.json',geom)

def review():
    original=source_data()
    results={}
    for key,data in original.items():
        work=WORK if key=='w01' else HERE/'outline_derived_edges'
        run=work/'holdout_runs/B'/key
        tx,rx,prod=(read(run/name) for name in ('REQUEST.json','RESPONSE.json','PRODUCER.json'))
        assert tx['params']['arguments']==data['arguments'] and not rx['result'].get('isError')
        frame,=prod['frames']
        focus=prod['facts']['focus']
        oi=focus['object']['object_index']
        row=focus['primary_source_triangle_index']
        assert row==0
        pose=frame['pose']
        full_owner,full_source,full_depth,_=raster(data['capture'],pose)
        reduced=prior.source(key,work)
        small_owner,small_source,small_depth,_=raster(reduced['capture'],pose)
        full=(full_owner==oi)&(full_source==row)
        small=(small_owner==oi)&(small_source==row)
        assert np.array_equal(full,small) and np.array_equal(full_depth[full],small_depth[small])
        assert int(full.sum())==focus['sample']['primary_surface_pixels']
        if key in ('hole_filled','closed_self'):
            assert not np.any(full) and prod['status']=='unknown'
        shape=read(work/'COVERAGE.json')[key]
        results[key]=dict(**shape, original_auto_pixels=0, derived_auto_state=prod['status'], derived_view_original_pixels=int(full.sum()),
                          target_mask_equal=True, target_depth_bit_identical=True, render_count=len(prod['constructed_frames']),
                          public_request_unchanged=True, original_target_mask_sha256=sha256(full.tobytes()).hexdigest())
    prior.write(HERE/'OUTLINE_DIAGNOSTIC.json',dict(labelled_components=True, production_change=False, tool_capture='derived replay',
           independent_observation='selected pose re-rasterized against original, unsimplified measured geometry', results=results))
    print(results)

if __name__=='__main__':
    if sys.argv[1].startswith('native-'):
        WORK=HERE/'outline_derived_edges'
        if sys.argv[1]=='native-prepare':prepare(native_only=True)
        elif sys.argv[1]=='native-run':prior.run(WORK,'B',ROOT/'install/candidate-site')
    elif sys.argv[1]=='prepare':prepare()
    elif sys.argv[1]=='run':prior.run(WORK,'B',ROOT/'install/candidate-site')
    elif sys.argv[1]=='review':review()
