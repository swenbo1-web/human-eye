"""Check the ordinary paired-ray checksum against independent rays.
Use the wire's least-squares convention solely for byte-level reconciliation.
The separate barycentric, convex overlap and incidence proofs stand on their own.
"""
import json
import sys
from hashlib import sha256
from pathlib import Path
from fractions import Fraction
import numpy as np
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from full104 import save,ROOT,FIX,REGISTERED,run,decode


def read(path):
    return json.loads(path.read_bytes())


def pin(path):
    return dict(path=str(path),sha256=sha256(path.read_bytes()).hexdigest())


def measure(out,actor,entry,character):
    import bpy
    from mathutils import Vector
    scene=bpy.context.scene
    graph=bpy.context.evaluated_depsgraph_get()
    centres=FIX/'CENTRES_001'/(character+'.json')
    records=read(centres)['observations']
    with np.load(decode(entry['native']),allow_pickle=False) as src:
        matrix=src['world'].astype(float)
        xyz=src['points']@matrix[:3,:3].T+matrix[:3,3]
        faces=src['faces']
        uv=src['uv'].reshape(-1,3,2)
    size=read(FIX/'ORDER_001'/(character+'_Linear.json'))['registration']['dimension']
    maximum=0.
    result=[]
    for point in sorted(records,key=lambda row:(-row['texel_top'][1],row['texel_top'][0],row['face'])):
        i=point['face']
        texel=point['texel_top']
        x,y=texel[0],size-1-texel[1]
        target=np.asarray([float(Fraction(k)) for k in point['barycentric']])@uv[i]
        triangle=xyz[faces[i]]
        checked={}
        for label,cam in entry['views'].items():
            w=cam['full_resolution'][0]
            pose=np.asarray(cam['world_camera'])
            step=cam['scale']/w
            px,py=point['rays'][label]['pixel']
            origin=pose[:3,3]+(px-w/2)*step*pose[:3,0]-(py-w/2)*step*pose[:3,1]
            hit,where,normal,f,ob,_=scene.ray_cast(graph,Vector(origin),Vector(-pose[:3,2]),distance=25.)
            assert hit and ob.original==actor and f==i and np.dot(normal,pose[:3,2])>.1
            coeff=np.linalg.lstsq((triangle[1:]-triangle[0]).T,np.asarray(where)-triangle[0],rcond=None)[0]
            bary=np.array([1-coeff.sum(),*coeff])
            assert bary.min()>1e-5
            tap=bary@uv[i]
            a,b=tap*size-.5
            influence=float((1-abs(a-x))*(1-abs(b-y)))
            assert abs(a-x)<1 and abs(b-y)<1
            measured=point['rays'][label]
            maximum=max(maximum,float(np.max(abs(tap-np.asarray(measured['uv_bottom'])/size))))
            checked[label]={"barycentric":bary.tolist(),"uv":tap.tolist(),"weight":influence,
                            "uv_error":float(np.max(abs(target-tap)))}
        result.append(dict(texel_top_left=texel,face=i,rays=checked))
    assert maximum<2**-20
    save(out,dict(character=character,maximum_independent_uv_discrepancy=maximum,independent=pin(centres),rows=result))


def reconcile(root):
    out=[]
    for path in sorted((ROOT/'engineering').glob('*/*/FORECAST.json')):
        footprint=read(path)["value"].get("footprint",{})
        if "linear_sampling" not in footprint:
            continue
        sample=footprint["linear_sampling"]
        name='artec' if footprint['considered_material_faces']>60000 else 'lee'
        archive=root/(name+'.json')
        model=read(archive)
        keep={tuple(row["texel_top_left"]) for row in footprint["proposed"]}
        rows=[t for t in model['rows'] if tuple(t['texel_top_left']) in keep]
        digest=sha256()
        for row in rows:
            digest.update(json.dumps(row,sort_keys=True,allow_nan=False).encode())
        matched=digest.hexdigest()==sample['paired_rays_sha256']
        out.append(dict(input=pin(path),serialized=pin(archive),count_matches=len(rows)*2==sample['ray_hits'],
                        digest=digest.hexdigest(),matches=matched,first_matches=rows[0]==sample['example']))
        print(path.parent.parent.name,len(rows),matched,rows[0]==sample['example'])
    save(root/'COMPARISON.json',out)


if __name__=="__main__":
    if "--" in sys.argv:
        import bpy
        job=Path(sys.argv[-1])
        registry=read(decode(read(job)))
        for character,key in (("artec","cases"),("lee","lee")):
            row=registry[key]['texture']
            bpy.ops.wm.open_mainfile(filepath=str(decode(row['blend'])),load_ui=False)
            target=bpy.context.scene.objects[row['object_name']]
            measure(job.parent/(character+'.json'),target,row,character)
    else:
        root=(FIX/sys.argv[1]).resolve()
        assert root.parent==FIX
        root.mkdir()
        job=root/'JOB.json'
        save(job,pin(REGISTERED))
        run(root,Path(__file__).resolve(),[job])
        reconcile(root)
