"""Isolate wording versus scene identity, then vary only tessellation on a source plate.
All introduced vertices are exact dyadic coordinates of their parent triangle.
"""
from copy import deepcopy
from fractions import Fraction as F
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import task_geometry_truth as geom
from freeze_task_matrix import turn, occupied
from run_task_only import session, read, save

def split_mesh(cap, name, n):
    assert n>0 and n & (n-1)==0
    c=deepcopy(cap);mesh=geom.mesh_by_name(c,name)
    exact=[tuple(map(F,v)) for v in mesh['vertices']];verts=list(exact);by={v:i for i,v in enumerate(verts)}
    old=list(mesh['faces']);faces=[];parents=[]
    for t,source in enumerate(old):
        a,b,d=(exact[i] for i in source)
        parent=turn(a,b,d);assert parent>0 and a[2]==b[2]==d[2]
        def point(i,j):
            assert i>=0 and j>=0 and i+j<=n
            xyz=tuple(aa+(bb-aa)*i/n+(dd-aa)*j/n for aa,bb,dd in zip(a,b,d,strict=True))
            if xyz not in by:
                by[xyz]=len(verts);verts.append(xyz)
            return by[xyz]
        def add(i,j,k):
            assert turn(verts[i],verts[j],verts[k])*n*n==parent
            faces.append([i,j,k]);parents.append(t)
        for i in range(n):
            for j in range(n-i):
                add(point(i,j),point(i+1,j),point(i,j+1))
                if i+j+1<n:add(point(i+1,j),point(i+1,j+1),point(i,j+1))
    assert len(faces)==len(old)*n*n and all(parents.count(i)==n*n for i in range(len(old)))
    mesh['vertices']=[list(map(float,v)) for v in verts]
    assert all(tuple(map(F,v))==w for v,w in zip(mesh['vertices'],verts,strict=True))
    mesh['faces']=faces
    mesh['edges']=[list(edge) for edge in sorted({tuple(sorted((a,b))) for f in faces for a,b in zip(f,f[1:]+f[:1],strict=True)})]
    geom.prior.rebind({'capture':c})
    assert geom.bounds(geom.mesh_by_name(cap,name))==geom.bounds(mesh)
    for left,right in zip(cap['meshes'],c['meshes'],strict=True):
        if left['name']!=name:assert left==right
    return c,dict(mesh=name,source_faces=len(old),result_faces=len(faces),parts_per_face=n*n,
                  projected_material_m2=str(occupied(geom.mesh_by_name(cap,name))),original_faces_preserved_in_coverage=True)

def main():
    matrix=read(HERE.parent/'TASK_MATRIX.json')['cases']
    cap=geom.get_rail(); blind=read(HERE/'reserved_tasks/role01.json')
    dense,proof=split_mesh(cap,'M21',8)
    dense_winner,winner_proof=split_mesh(cap,'M05',8)
    args={name:r['arguments'] for name,r in matrix.items()}
    scenarios={
        'canonical_on_renamed':(blind['capture'],args['rail_panel']),
        'rephrased_on_original':(cap,blind['arguments']),
        'floor_with_tessellated_l_plate':(dense,args['rail_floor']),
        'floor_with_tessellated_ring':(dense_winner,args['rail_floor']),
    }
    out={}
    for key,(scene,request) in scenarios.items():
        folder=HERE/'diagnostic_runs'/key
        out[key]=session(folder,{'current':scene},[dict(label=key,asset='current',arguments=request)])[key]
        print(key,out[key]['status'],out[key]['reason'],out[key]['focal'],out[key]['reference'],flush=True)
    save(HERE/'DIAGNOSTIC_RESULT.json',dict(results=out,nonwinning_mesh=proof,winning_mesh=winner_proof))
if __name__=='__main__':main()
