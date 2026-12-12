"""Independent geometry enumeration using source UV, guarded support and original orthographic views."""
import sys
import json
from collections import defaultdict
from fractions import Fraction as Q
from hashlib import sha256
from pathlib import Path
from time import perf_counter

import numpy as np

sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/"m6_plugin_dense_skin_colour_102/fixture"))
from check102 import save,run
ROOT=Path("D:/HumanEye/runs/M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104")
FIX=ROOT/"fixture"
ORIGINAL=ROOT.with_name("M6-PLUGIN-COLOUR-FILE-DELIVERY-103")/"engineering/inputs/PUBLIC.json"
REGISTERED=ROOT/"source/PUBLIC.json"
SHA="182c77d8b9238e50a80a9e300279cb90ae05fcd0d44d7c8d33d4b84569e785e5"
REGIONS={"artec":[930,500,1080,660],"lee":[965,570,1065,645]}


def decode(pin):
    data=Path(pin["path"])
    assert sha256(data.read_bytes()).hexdigest()==pin["sha256"]
    return data


def rgb(pin):
    import bpy
    path=decode(pin)
    pic=bpy.data.images.load(str(path),check_existing=False)
    w,h=pic.size
    values=np.empty(w*h*4,np.float32)
    pic.pixels.foreach_get(values)
    pixels=(values.reshape(h,w,4)*255).round().astype(np.uint8)
    bpy.data.images.remove(pic)
    return pixels


def weight(sample,x,y):
    return max(0.,1-abs(sample[0]-x-.5))*max(0.,1-abs(sample[1]-y-.5))


def proof_ray(fp,owner,graph,camera,centre,face,world,uv,x,y,linear):
    result=fp.verify_ray(owner,graph,camera,centre,face,world,uv,x,y)
    if not linear or 'uv_bottom' not in result:
        return result
    sample=np.asarray(result['uv_bottom'])
    p,q,r=uv
    # Recover the actual contributing four texels, even when the nearest is elsewhere.
    denom=np.linalg.det(np.stack((q-p,r-p)))
    second=np.linalg.det(np.stack((sample-p,r-p)))/denom
    third=np.linalg.det(np.stack((q-p,sample-p)))/denom
    bary=[float(1-second-third),float(second),float(third)]
    result["uv_barycentric"]=bary
    left,bottom=np.floor(sample-.5).astype(int).tolist()
    result["weights_top"]=[[a,fp.SIZE-1-b,float(weight(sample,a,b))]
                           for a in (left,left+1) for b in (bottom,bottom+1)]
    contribution=weight(sample,x,y)
    result["target_weight"]=float(contribution)
    assert abs(sum(k[2] for k in result["weights_top"])-1)<1e-12
    if result["reason"]=="off_address":
        result["reason"]=None
    if min(bary)<=1e-5:
        result["reason"]="native_border"
    elif result["delta_m"]>2e-6:
        result["reason"]="other_position"
    elif contribution<=0.:
        result["reason"]="no_measured_contribution"
    return result


def scan(character,entry,actual,linear):
    import bpy
    import footprint102 as fp
    started=perf_counter()
    size=4096 if character=="artec" else 1024
    fp.SIZE=size
    fp.EPS=Q(size,2**20)+(Q(1,2) if linear else 0)
    blend=decode(entry["blend"])
    bpy.ops.wm.open_mainfile(filepath=str(blend),load_ui=False)
    scene=bpy.context.scene
    ob=scene.objects[entry["object_name"]]
    assert len([o for o in scene.objects if o.type=="MESH"])==1
    mesh=ob.data
    mesh.calc_loop_triangles()
    faces=fp.column(mesh.polygons,"vertices")
    loops=np.arange(len(faces)*3).reshape(-1,3)
    assert np.array_equal(faces,fp.column(mesh.loop_triangles,"vertices"))
    uv=fp.column(mesh.uv_layers[entry["uv_map"]].uv,"vector")[loops].astype(float)
    points=fp.column(mesh.vertices,"co")
    matrix=np.asarray(ob.matrix_world)
    world=points.astype(float)@matrix[:3,:3].T+matrix[:3,3]
    with np.load(decode(entry["native"]),allow_pickle=False) as frozen:
        for key,values in dict(faces=faces,uv=uv.reshape(-1,2),points=points,world=matrix).items():
            assert np.array_equal(frozen[key],values)
        assert set(frozen["materials"].tolist())=={entry["material_slot"]}
    images=[n for n in mesh.materials[entry["material_slot"]].node_tree.nodes if n.type=="TEX_IMAGE"]
    assert len(images)==1 and images[0].extension=="CLIP" and images[0].projection=="FLAT"
    assert images[0].interpolation==("Linear" if actual else "Closest")
    uv*=size
    scene_data=dict(material=mesh.materials[entry["material_slot"]].name,interpolation=images[0].interpolation,
                    extension=images[0].extension,projection=images[0].projection,colour_space=images[0].image.colorspace_settings.name,
                    input=entry["blend"],native=entry["native"],columns=len(uv),dimension=size)
    seed,prior=(rgb(entry["colour_source"][k]["image"]) for k in ("current","reference"))
    assert seed.shape==prior.shape==(size,size,4) and np.array_equal(seed[:,:,3],prior[:,:,3])
    cells=[(int(x),int(y)) for y,x in np.argwhere(np.any(seed!=prior,axis=2))]
    assert len(cells)==197
    allowed=set(entry["writable_faces"])-set(entry["protected_faces"])
    graph=bpy.context.evaluated_depsgraph_get()
    lowx,lowy,highx,highy=REGIONS[character]
    by_view=entry["views"]
    triangle_tests=sorted(fp.all_pairs(uv,cells))
    candidates,clipped=sha256(),sha256()
    checked=perf_counter()
    parts=[]
    owners=defaultdict(list)
    rejected=defaultdict(set)
    for f,y,x in triangle_tests:
        line=f"{f},{y},{x}\n".encode("ascii")
        candidates.update(line)
        polygon=fp.clipping(uv[f],x,y)
        if not polygon:
            continue
        clipped.update(line)
        for a in polygon:
            clipped.update((",".join(map(str,a))+"\n").encode("ascii"))
        triangle=fp.exact_face(points,matrix,faces[f])
        coords=[fp.evaluate(triangle,bary) for bary in polygon]
        centre=tuple(sum(values)/len(values) for values in zip(*coords))
        mask=(x,size-1-y)
        row=dict(face=f,texel_top=mask,xyz=coords,centre=centre,
                 barycentric=[[str(k) for k in a] for a in polygon],rays={})
        owners[mask].append(f)
        if f not in allowed:
            rejected[mask].add("protection")
        parts.append(row)
    clipped_at=perf_counter()
    for row in parts:
        f=row["face"]
        mask=row["texel_top"]
        for label,camera in by_view.items():
            pose=np.asarray(camera["world_camera"])
            eye=scene.objects[label]
            assert np.array_equal(np.asarray(eye.matrix_world),pose) and eye.data.ortho_scale==camera["scale"]
            depths=(pose[:3,3]-np.asarray(row["xyz"],float))@pose[:3,2]
            if depths.min()<=eye.data.clip_start+2e-6 or depths.max()>=eye.data.clip_end-2e-6:
                rejected[mask].add("clip_range")
            view_px=np.asarray([fp.camera_point(camera,u) for u in row["xyz"]])
            width,height=camera["full_resolution"]
            if np.any(view_px<=0) or np.any(view_px>=np.array([width,height])):
                rejected[mask].add("outside_camera")
            if label=="front":
                row["inset_px"]=float(min((view_px-[lowx,lowy]).min(),([highx,highy]-view_px).min()))
                if row["inset_px"]<2:
                    rejected[mask].add("border")
            ray=proof_ray(fp,ob,graph,camera,row["centre"],f,world[faces[f]],uv[f],mask[0],size-1-mask[1],linear)
            if ray["reason"] is not None:
                rejected[mask].add(ray["reason"])
            row["rays"][label]=ray
    probed=perf_counter()
    visibility={name:fp.continuous(camera,world,points,matrix,faces,parts) for name,camera in by_view.items()}
    for view in visibility.values():
        for problem in view["issues"]:
            rejected[tuple(problem["cell"])].add("blocked_or_unknown")
    for row in parts:
        row["xyz"]=[list(map(float,v)) for v in row["xyz"]]
        row["centre"]=list(map(float,row["centre"]))
    needed=sorted((x,size-1-y) for x,y in cells)
    assert set(owners)==set(needed)
    done=perf_counter()
    return dict(model=character,registration=scene_data,assumed="Linear" if linear else "Closest",guard_px=str(fp.EPS),
                box=REGIONS[character],changed=len(cells),boxes=len(cells)*len(faces),candidates=len(triangle_tests),
                candidate_sha256=candidates.hexdigest(),clipped_sha256=clipped.hexdigest(),clipped=len(parts),
                owners=[dict(top_left=k,faces=owners[k],reasons=sorted(rejected.get(k,set()))) for k in needed],
                licensed_faces=sorted(allowed),rejected=sorted(rejected),eligible=len(set(needed)-set(rejected)),
                visibility=visibility,elapsed_s=dict(read_and_enumerate=checked-started,clip=clipped_at-checked,
                    two_views=probed-clipped_at,continuous=done-probed),
                rays=len(parts)*len(by_view),parts=parts)


def baseline(folder,public,actual,scans):
    book=json.loads(public.read_bytes())
    if not actual:
        assert sha256(public.read_bytes()).hexdigest()==SHA
    for char,section in (("artec","cases"),("lee","lee")):
        for linear in scans:
            row=scan(char,book[section]["texture"],actual,linear)
            print({key:row[key] for key in ("model","assumed","candidates","clipped","eligible","rejected")},flush=True)
            with (folder/(char+"_"+row["assumed"]+".json")).open("x") as stream:
                json.dump(row,stream)


if __name__=="__main__":
    if "--" in sys.argv:
        request=Path(sys.argv[sys.argv.index("--")+1])
        arg=json.loads(request.read_bytes())
        baseline(request.parent,decode(arg),arg["actual"],arg["scans"])
    else:
        _,label,kind=sys.argv
        assert kind in ("base","linear")
        folder=(FIX/label).resolve()
        assert folder.parent==FIX
        folder.mkdir(parents=True)
        path=REGISTERED if kind=="linear" else ORIGINAL
        job=folder/"JOB.json"
        save(job,dict(path=str(path),sha256=sha256(path.read_bytes()).hexdigest(),
                      actual=kind=="linear",scans=[True] if kind=="linear" else [True,False]))
        run(folder,Path(__file__).resolve(),[job])
