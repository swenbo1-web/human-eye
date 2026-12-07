"""Freeze an independent actual-Blender held-out mesh pair and a private material oracle."""
from argparse import ArgumentParser
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
from time import perf_counter_ns

import numpy as np


HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/"m6_plugin_regional_reference_check_079/scoring"))
from score079 import GALLERY, ScreenMesh, checked, pin, read, save

COMMIT = "5939ffc11d83e0447a852f4c4b044d6e0493b600"
CASEBOOK = f"{COMMIT}:verification/m6_skin_material_correspondence_089/CASEBOOK.json"
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-LOCAL-SURFACE-CORRESPONDENCE-089")
BLENDER = Path("D:/Tools/blender5.2/blender.exe")
OBJECT = "Registered surface"
REIDENTIFICATION_MM = .008
CHANGE_MM = .021


def frozen():
    return json.loads(subprocess.check_output(["git","show",CASEBOOK],cwd=HERE))


def assert_that(value, reason):
    if not value:
        raise ValueError(reason)


def actual_blender(phase, job):
    directory = job.parent
    private = directory/"blender_runtime"
    private.mkdir(exist_ok=True)
    env = {**os.environ, **{key: str(private) for key in
           ("BLENDER_USER_CONFIG","BLENDER_USER_SCRIPTS","BLENDER_USER_DATAFILES","TEMP","TMP")}}
    args = [str(BLENDER),"--factory-startup","--background","--disable-autoexec","--python-exit-code","5","--python",
            str(HERE/"build_holdout_blender089.py"),"--",phase,str(job)]
    start = perf_counter_ns()
    with (directory/(phase+"_BLENDER.log")).open("xb") as output:
        handle = subprocess.Popen(args,stdout=output,stderr=subprocess.STDOUT,cwd=private,env=env,creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            handle.wait(timeout=120)
        except subprocess.TimeoutExpired:
            handle.kill()
            handle.wait(timeout=10)
        finally:
            save(directory/(phase+"_PROCESS.json"),{"pid":handle.pid,"returncode":handle.returncode,"owned_handle_waited":handle.returncode is not None,
                 "command":args,"wall_ns":perf_counter_ns()-start})
    assert_that(handle.returncode==0,f"Actual Blender {phase} process failed. Its isolated proof is retained.")


def project_many(world, optics):
    m = np.asarray(optics["world_camera"])
    local = (world-m[:3,3]) @ m[:3,:3]
    size = np.asarray(optics["full_resolution"])
    pixels = size/2 + local[:,:2] * np.array([1.,-1.]) * size[0]/optics["scale"]
    return pixels, -local[:,2]


def construct(private, cameras):
    with np.load(private/"current_native.npz",allow_pickle=False) as c,np.load(private/"historical_native.npz",allow_pickle=False) as h:
        before, damaged, faces, smooth = h["world"],c["world"],h["faces"],h["smooth"]
        assert_that(np.array_equal(faces,c["faces"]) and len(before)==len(damaged)==150002 and len(faces)==300000,
                    "Calibrated original material topology is not the same authored pair")
    front = cameras["front"]
    basis = np.asarray(front["world_camera"])[:3,:3]
    delta = damaged.astype(float) - before.astype(float)
    axial = delta @ basis[:,2]
    assert_that(np.linalg.norm(delta - axial[:,None]*basis[:,2],axis=1).max()*1000<.000001 and np.count_nonzero(axial)==224,
                "Artec pre-holdout input changes are no longer the frozen actual depth displacement")
    current = (damaged - .5*np.abs(axial)[:,None]*basis[:,0]).astype(np.float32)
    centroids = before[faces].astype(float).mean(axis=1)
    pixels, depth = project_many(centroids,front)
    old_depth = depth[73260]
    split = np.flatnonzero((pixels[:,0]>=958)&(pixels[:,0]<=1046)&(pixels[:,1]>=514)&(pixels[:,1]<=613)&(abs(depth-old_depth)<.010))
    assert_that(len(split)>260,"Too few actual faces in the fixed independent fan area")
    seed = secrets.randbits(128)
    rng = np.random.default_rng(seed)
    weights = .12 + .64*rng.dirichlet([3.,3.,3.],size=len(split))
    assert_that(np.all(weights>.12) and not np.any(np.ptp(weights,axis=1)<1e-6),"Interior construction needs distinct positive chart weights")
    centers = (weights[:,:,None]*before[faces[split]].astype(float)).sum(axis=1).astype(np.float32)
    appended = np.arange(len(before),len(before)+len(split))
    orig = faces[split]
    kids = [np.stack((orig[:,i],orig[:,(i+1)%3],appended),axis=1) for i in range(3)]
    retained = np.ones(len(faces),dtype=bool)
    retained[split] = False
    raw_faces = np.concatenate([faces[retained],*kids])
    parents = np.concatenate([np.flatnonzero(retained),*([split]*3)])
    world_unordered = np.concatenate([before,centers])
    vertices_order = rng.permutation(len(world_unordered))
    order = rng.permutation(len(raw_faces))
    rev = np.empty_like(vertices_order)
    rev[vertices_order] = np.arange(len(vertices_order))
    remapped = rev[raw_faces[order]].astype(np.int32)
    rotations = rng.integers(0,3,size=(len(remapped),1))
    remapped = remapped[np.arange(len(remapped))[:,None],(rotations+np.arange(3))%3]
    artifact = private/"CONSTRUCTION_PRIVATE.npz"
    with artifact.open("xb") as stream:
        np.savez_compressed(stream,current_xyz=current,old_xyz=world_unordered[vertices_order],current_faces=faces,
                            old_faces=remapped,old_smooth=smooth[parents[order]],old_parent=parents[order],
                            vertex_permutation=vertices_order,native_face_permutation=order,face_corner_rotations=rotations,
                            true_interior_parent=split,true_interior_weights=weights)
    save(private/"CONSTRUCTION_PRIVATE.json",{"rng_seed_integer":str(seed),"nonuniform_weights_minimum":float(weights.min()),
         "subdivided_own_faces":int(len(split)),"before_depth_motion_vertices":int(np.count_nonzero(axial)),
         "opposite_axis_tangent_peak_mm":float(np.linalg.norm(current-damaged,axis=1).max()*1000),
         "geometry":pin(artifact)})


def midpoints(box):
    x = np.linspace(box["x1"],box["x2"],9)
    y = np.linspace(box["y1"],box["y2"],9)
    return [[float(xx),float(yy)] for yy in (y[:-1]+y[1:])/2 for xx in (x[:-1]+x[1:])/2]


def eligible_mate(seeing,surface,world,parents,expected_parent, original_pixel=None):
    px = surface.camera.project(world) if original_pixel is None else np.asarray(original_pixel)
    hit,error = surface.front_face(px)
    if error:
        return None,error
    row,bary,point = hit
    if parents[row]!=expected_parent or np.linalg.norm(point-world)*1000>REIDENTIFICATION_MM:
        return None,"first_surface_is_not_the_material_endpoint"
    return {"pixel":px.tolist(),"triangle":row,"world":point.tolist(),"barycentric":bary.tolist(),"view":seeing},None


def freeze_oracle(private,cameras,boxes):
    with np.load(private/"current_fresh.npz",allow_pickle=False) as c,np.load(private/"historical_fresh.npz",allow_pickle=False) as h, \
         np.load(private/"historical_native.npz",allow_pickle=False) as co,np.load(private/"CONSTRUCTION_PRIVATE.npz",allow_pickle=False) as tracing:
        old_canonical = co["world"].astype(float)
        world = {"current":c["world"].astype(float),"historical":h["world"].astype(float)}
        faces = {"current":c["faces"],"historical":h["faces"]}
        parents = {"current":np.arange(len(faces["current"])),"historical":tracing["old_parent"]}
    screen = {state:{role:ScreenMesh(world[state],faces[state],view) for role,view in cameras.items()} for state in world}
    axis = np.asarray(cameras["front"]["world_camera"])[:3,2]
    rows = {}
    for region,box in boxes.items():
        sampled=[]
        for pixel in midpoints(box):
            record={"original_grid_middle_pixel":pixel}
            hit,fail = screen["current"]["front"].front_face(np.asarray(pixel))
            if fail:
                sampled.append({**record,"status":"not_eligible","reason":"current/front/"+fail})
                continue
            row,w,pos=hit
            expected=w@old_canonical[faces["current"][row]]
            target = {"current":pos,"historical":expected}
            witness = {}
            reason = None
            for state in ("current","historical"):
                witness[state] = {}
                for scope in ("front","oblique"):
                    query = pixel if (scope,state)==("front","current") else None
                    actual, reason=eligible_mate(scope,screen[state][scope],target[state],parents[state],row,query)
                    if reason:
                        reason=f"{state}/{scope}/{reason}"
                        break
                    witness[state][scope]=actual
                if reason:
                    break
            if reason:
                sampled.append({**record,"status":"not_eligible","reason":reason})
                continue
            fixed_hit,_=screen["historical"]["front"].front_face(np.asarray(pixel))
            delta=(pos-expected)*1000
            signed=float(delta@axis)
            whole=float(np.linalg.norm(delta))
            sampled.append({**record,"status":"eligible","original_parent":row,"current_and_historical":witness,
                "private_canonical_historical_world":expected.tolist(),"signed_current_minus_historical_mm":signed,
                "tangential_mm":float(np.linalg.norm(delta-signed*axis)),"total_mm":whole,
                "above_existing_repeatability":whole>CHANGE_MM,
                "same_front_raster_pixel_error_mm":float(np.linalg.norm(fixed_hit[2]-expected)*1000) if fixed_hit else None})
        rows[region]=sampled
    counts={name:{"attempted":len(answers),"eligible":sum(row["status"]=="eligible" for row in answers),
                  "changed":sum(row.get("above_existing_repeatability",False) for row in answers),
                  "same_pixel_wrong_over_repeatability":sum((row.get("same_front_raster_pixel_error_mm") or 0)>CHANGE_MM for row in answers)}
            for name,answers in rows.items()}
    assert_that(counts["changed"]["changed"]>0 and counts["normal"]["eligible"]>0,"Frozen independent controls are degenerate")
    save(private/"TRUTH_8_BY_8_PRIVATE.json",{"native_immutable_pair":[pin(private/(role+"_fresh.npz")) for role in ("current","historical")],
         "frozen_task":COMMIT,"maximum_allowed_endpoint_error_mm":REIDENTIFICATION_MM,"change_threshold_mm":CHANGE_MM,
         "private_counts":counts,"material_station_rows":rows})


def main(generation,resume_oracle=False):
    private = ROOT/"scoring"/"holdout_private"/generation
    public = ROOT/"holdout_public"/generation
    if not resume_oracle:
        private.mkdir(parents=True,exist_ok=False)
        public.mkdir(parents=True,exist_ok=False)
    book = frozen()
    archive = read(checked({"path":str(GALLERY),"sha256":book["gallery_sha256"],"bytes":GALLERY.stat().st_size}))
    original = archive["cases"]["artec"]["sources"]
    sources = book["source_files"]["artec"]
    assert_that(all(pin(checked(sources[role]))==original[role]["source"] for role in sources), "Frozen Artec pairing changed")
    camera_keys = ("world_camera","scale","full_resolution","crop")
    cameras = {role:{key:original["current"]["views"][role][key] for key in camera_keys} for role in ("front","oblique")}
    boxes = book["planning_source_probe"]["public_front_boxes"]
    job = private/"NATIVE_JOB.json"
    expected_job={"work":str(private),"public":str(public),"sources":sources,"name":OBJECT}
    if resume_oracle:
        assert_that(read(job)==expected_job and all(read(private/(phase+"_PROCESS.json"))["returncode"]==0 for phase in ("extract","serialize")) and
                    not any(path.exists() for path in (public/"PUBLIC.json",private/"TRUTH_8_BY_8_PRIVATE.json",private/"FROZEN_PRIVATE.json")),
                    "Only resume a successfully serialized and as yet unsealed exact data pair")
    else:
        save(job,expected_job)
        actual_blender("extract",job)
        construct(private,cameras)
        actual_blender("serialize",job)
    freeze_oracle(private,cameras,boxes)
    assert_that(all(checked(value) for value in sources.values()),"Original immutable source changed after fixture generation")
    out=public/"PUBLIC.json"
    save(out,{"cycle":ROOT.name,"class":"independent held-out controlled registered scan","units_m":1,"frame":[1,0.],
         "subject":OBJECT,"materials_registered_skin_slots":[0],"shared_camera_frames":cameras,
         "frozen_public_front_box_controls":boxes,"material_continuity":"reindexed_intact_faces_or_interior_fans",
         "same_pose_and_original_material_coordinates_continuous":True,"history_from_before_test_edit":True,
         "actual_blender_inputs":{"current":pin(public/"CURRENT.blend"),"historical":pin(public/"HISTORY.blend")}})
    seal=private/"FROZEN_PRIVATE.json"
    save(seal,{"public_assets":pin(out),"private_ground_truth":pin(private/"TRUTH_8_BY_8_PRIVATE.json"),
         "private_construction":pin(private/"CONSTRUCTION_PRIVATE.json"),
         "capture_processes":[pin(private/(phase+"_PROCESS.json")) for phase in ("extract","serialize")]})
    print(json.dumps({"public":pin(out),"private_freeze_digest":pin(seal)["sha256"]}))


def publish_render_inputs(generation):
    private=ROOT/"scoring"/"holdout_private"/generation
    public=ROOT/"holdout_public"/generation
    sealed=read(private/"FROZEN_PRIVATE.json")
    source=read(checked(sealed["public_assets"]))
    true=read(checked(sealed["private_ground_truth"]))
    image_sources={}
    captions={"current":"Same pose current scan with a local controlled surface change.",
              "historical":"The same person's source before the controlled surface change."}
    for role,receipt in zip(("current","historical"),true["native_immutable_pair"],strict=True):
        path=public/(role.upper()+"_NATIVE.npz")
        with np.load(checked(receipt),allow_pickle=False) as native,path.open("xb") as output:
            np.savez_compressed(output,world=native["world"],triangles=native["faces"])
        image_sources[role]={"source":source["actual_blender_inputs"][role],"origin":captions[role],"readback":pin(path),
                             "array_fields":["world","triangles"],"millimetre_arrays":False}
    old=ROOT.parent/"M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076"/"artec_input"/"INPUT.json"
    observation=read(old)["expression_repair"]["observation"]
    out=public/"RENDER_INPUTS.json"
    save(out,{"observation":observation,"camera_frames":source["shared_camera_frames"],"sources":image_sources})
    print(json.dumps(pin(out)))


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("--new-generation",required=True,choices=("h01","h02","h03"))
    cli.add_argument("--resume-oracle",action="store_true")
    cli.add_argument("--publish-render-inputs",action="store_true")
    args=cli.parse_args()
    if args.publish_render_inputs:
        publish_render_inputs(args.new_generation)
    else:
        main(args.new_generation,args.resume_oracle)
