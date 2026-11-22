"""Build the common eye-orbit case solely from the observed, frozen v22 workpiece."""
import json
from pathlib import Path
import shutil
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from native import (CYCLE, HERE, PRIVATE, SOURCE, SOURCE_SHA, arrays, artifact, np, read,
                    save_arrays, write)
from PIL import Image, ImageDraw, ImageFont

SHARED = PRIVATE/"shared"
FRONT_PUPILS = ((223.,355.), (458.,355.))
DENT_CENTER = (469.,385.)
DENT_AXES = (69.,45.)
APERTURE_AXES = (51.,24.)
SKIN_SLOTS = (0,4)
MIN_WORLD_X = -.521
CAP_FRACTION = .11


def project(world, camera):
    return world @ np.asarray(camera["world_to_image_affine_2_by_3"]).T + camera["world_to_image_offset"]


def surface_at(point, v, f, image, allowed_faces):
    triangles=image[f[allowed_faces]]
    a=triangles[:,0,:]
    e=triangles[:,1,:]-a
    g=triangles[:,2,:]-a
    q=np.asarray(point)-a
    det=e[:,0]*g[:,1]-e[:,1]*g[:,0]
    good=np.abs(det)>1e-12
    u=np.divide(q[:,0]*g[:,1]-q[:,1]*g[:,0],det,out=np.full(len(det),-1.),where=good)
    w=np.divide(e[:,0]*q[:,1]-e[:,1]*q[:,0],det,out=np.full(len(det),-1.),where=good)
    hit=(u>=-1e-9)&(w>=-1e-9)&(u+w<=1+1e-9)
    pos=v[f[allowed_faces[hit]]]
    samples=pos[:,0]+u[hit,None]*(pos[:,1]-pos[:,0])+w[hit,None]*(pos[:,2]-pos[:,0])
    if not len(samples):
        raise ValueError("public_eye_anchor_has_no_skin_surface_intersection")
    return samples[np.argmax(samples[:,0])]


def ellipse(points, center, radii):
    return np.sum(((points-np.asarray(center))/np.asarray(radii))**2,axis=1)<=1.


def make_packet(full, camera):
    v,f,ids=full["vertices_world"],full["faces"],full["source_ids"]
    if not np.array_equal(ids,np.arange(len(ids))) or len(v)!=28318:
        raise ValueError("registered_global_source_ID_order_required")
    image=project(v,camera)
    materials=full["polygon_materials"][full["triangle_polygon_ids"]]
    skin_triangle=np.isin(materials,SKIN_SLOTS)&np.all(v[f,0]>MIN_WORLD_X,axis=1)
    anchors=np.asarray([surface_at(p,v,f,image,np.nonzero(skin_triangle)[0]) for p in FRONT_PUPILS])
    mid=anchors.mean(axis=0)
    separation=anchors[1]-anchors[0]
    magnitude=float(np.linalg.norm(separation))
    if magnitude<=0 or not .02<magnitude<.07:
        raise ValueError("invalid_eye_separation")
    normal=separation/magnitude
    front=np.cross(normal,[0.,0.,1.])
    front/=np.linalg.norm(front)
    up=np.cross(front,normal)
    distances=(v-mid)@normal
    incident_non_skin=np.unique(f[~np.isin(materials,SKIN_SLOTS)].ravel())
    skin_ids=np.unique(f[skin_triangle].ravel())
    pupil_reference,pupil_target=FRONT_PUPILS
    reference_center=(pupil_reference[0]-(DENT_CENTER[0]-pupil_target[0]),DENT_CENTER[1])
    lower_region=ellipse(image,DENT_CENTER,DENT_AXES) & ~ellipse(image,pupil_target,APERTURE_AXES)
    ref_region=ellipse(image,reference_center,(1.32*DENT_AXES[0],1.32*DENT_AXES[1]))
    eye_reference_protected=ellipse(image,pupil_reference,(.94*APERTURE_AXES[0],.94*APERTURE_AXES[1]))
    target=np.intersect1d(np.flatnonzero(lower_region & (distances>0.007)),skin_ids)
    target=np.setdiff1d(target,incident_non_skin)
    healthy=ref_region & ~eye_reference_protected & (distances<-.006)
    reference=np.flatnonzero(skin_triangle & healthy[f].all(axis=1))
    if len(target)<20 or len(reference)<20:
        raise ValueError("insufficient_allowed_target_or_healthy_triangles")
    neighborhoods=np.flatnonzero(((ellipse(image,DENT_CENTER,(113.,88.)) & (distances>0))
        | (ellipse(image,reference_center,(113.,88.)) & (distances<0))) & (v[:,0]>MIN_WORLD_X))
    f_ids=np.union1d(np.union1d(target,neighborhoods),np.unique(f[reference].ravel()))
    local_faces=f[np.isin(f,f_ids).all(axis=1)]
    edges=np.vstack([local_faces[:,[0,1]],local_faces[:,[1,2]],local_faces[:,[0,2]]])
    edges=np.unique(np.sort(edges,axis=1),axis=0)
    properties=dict(F_source_ids=f_ids,I_ids=target,protected_ids=np.setdiff1d(ids,target),
        skin_source_ids=skin_ids,reference_face_ids=reference, fixed_source_ids=np.empty(0,dtype=np.int64),
        mirror_plane_origin=mid,mirror_plane_normal=normal,front_direction=front,up_direction=up,
        local_edges=edges,eye_anchors=anchors)
    public=dict(source="same starting mesh, visible-eye anchors", anatomical_side_convention=
        "Right means the right side of the published frontal image. Blue is the current healthy left eye.",
        frontal_eye_center_pixels=[list(row) for row in FRONT_PUPILS], eye_anchors_world=anchors.tolist(),
        mirror_plane_origin=mid.tolist(),mirror_plane_normal=normal.tolist(),front_direction=front.tolist(),
        up_direction=up.tolist(), observation_points=len(f_ids), editable_points=len(target),
        skin_material_slots=list(SKIN_SLOTS), reference_triangle_count=len(reference),
        eye_aperture_excluded=True, max_operation_displacement=magnitude*CAP_FRACTION,
        max_cumulative_displacement=magnitude*CAP_FRACTION, world_preservation_tolerance=2e-7,
        unit="stage source units", image_target_region=dict(center=list(DENT_CENTER),radii=list(DENT_AXES)))
    required=("vertices_world","vertices_local","faces","source_ids","matrix_world","polygon_materials",
              "triangle_polygon_ids","poly_offsets","poly_vertices","vertices")
    return dict({key:full[key] for key in required},**properties),public


def guide_image(source, destination, packet, view, *, portrait=False):
    with Image.open(source) as img:
        output=img.convert("RGB")
    draw=ImageDraw.Draw(output)
    vertex=packet["vertices_world"]
    facets=packet["faces"][packet["reference_face_ids"]]
    for indices,label,color in ((packet["I_ids"],"修复区", "#ffae29"),
                                (np.unique(facets),"参考侧","#4ddcf4")):
        px=project(vertex[indices],view["camera"])
        x0,y0=px.min(axis=0)-8
        x1,y1=px.max(axis=0)+8
        draw.rounded_rectangle((x0,y0,x1,y1),radius=7,outline="#121212",width=6)
        draw.rounded_rectangle((x0,y0,x1,y1),radius=7,outline=color,width=3)
        font=ImageFont.truetype("C:/Windows/Fonts/msyhbd.ttc",size=23 if portrait else 19)
        draw.text((x0,max(4,y0-29)),label,fill=color,stroke_width=2,stroke_fill="#101010",font=font)
    output.info.clear()
    with destination.open("xb") as stream:
        output.save(stream,"PNG")


def prepare():
    step=time.perf_counter()
    full=arrays(PRIVATE/"acquisition/full.npz")
    acquisition=read(PRIVATE/"acquisition/receipt.json")
    images=read(PRIVATE/"public_initial/VIEWS.json")
    front=next(row for row in images if row["role"]=="front")
    if artifact(SOURCE)["sha256"]!=SOURCE_SHA or any(not asset["packed"] for asset in acquisition["assets"]
                        if asset["source"]=="FILE"):
        raise ValueError("registered_source_or_packed_material_changed")
    SHARED.mkdir(parents=True,exist_ok=False)
    dataset, public=make_packet(full,front["camera"])
    payload=save_arrays(SHARED/"input.npz",**dataset)
    shutil.copyfile(SOURCE,SHARED/"model.blend")
    initial=artifact(SHARED/"model.blend")
    if initial["sha256"]!=SOURCE_SHA:
        raise ValueError("neutral_source_copy_not_bitwise_equal")
    public_images=[]
    directory=SHARED/"images"
    directory.mkdir()
    for view in images:
        name=view["role"]
        output=directory/(name+".png")
        if name in ("portrait","front"):
            guide_image(view["path"],output,dataset,view,portrait=name=="portrait")
        else:
            shutil.copyfile(view["path"],output)
        ref=artifact(output)
        public_images.append(dict(ref,path=f"images/{name}.png",role=name,camera=view["camera"],
                                 width=720,height=720))
    task=write(SHARED/"task.json",dict(case_id="orbit",instruction="只修橙框内眼眶凹陷。蓝框为同一头部的正常对照。",
        local_array_file="input.npz",public_intent=public,images=public_images,
        completion="在当前版本预览并实际提交。用保存回读工具确认结果。零编辑也请如实提交。"))
    receipt=write(SHARED/"BUNDLE.json",dict(cycle_id=CYCLE,approved_source=artifact(SOURCE),object_name=acquisition["object"],
        initial=initial,packet=payload,task=task,scene=acquisition["scene"],full_packet=acquisition["readback"],
        views=[image["camera"]["specification"] for image in images],wall_s=time.perf_counter()-step,
        public_domain_counts=dict(editable=public["editable_points"],reference_faces=public["reference_triangle_count"],
                                  observation=public["observation_points"])))
    print(json.dumps(dict(prepared=True,counts=read(receipt["path"])["public_domain_counts"])))


if __name__=="__main__":
    prepare()
