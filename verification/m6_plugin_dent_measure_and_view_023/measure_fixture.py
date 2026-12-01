"""Freeze approved sources, save private controls and score independent readbacks."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from hashlib import file_digest
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

import numpy as np


ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-DENT-MEASURE-AND-VIEW-023").resolve()
HERE = Path(__file__).resolve().parent
BLENDER = Path("D:/Tools/blender5.2/blender.exe")
BLENDER_SHA = "284f4041f98e113f3dc10654a7193ffaaa9bfdfec8b87fa116620a48b5f6d4cb"
FACE = Path("D:/HumanEye/runs/M6-PLUGIN-DENT-REPAIR-022")
RICHIE = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-FIRST-REPLY-019/fixtures/richie")
MATRIX_FIELDS = ("object_name","mesh_name","frame","units_m","matrix_world","topology_sha256",
                 "same_source_identity","pose_keys")
FACE_ID = "Face-018-approved-baked-main-skin"
RICHIE_ID = "Richie-019-approved-posed-main-skin"


def read(path):
    return json.loads(Path(path).read_bytes())


def write(path, value, compact=False):
    path=Path(path)
    with path.open("x",encoding="utf8",newline="\n") as stream:
        json.dump(value,stream,ensure_ascii=False,allow_nan=False,indent=None if compact else 2)
        stream.write("\n")
    return pin(path)


def pin(path):
    path=Path(path).resolve(strict=True)
    with path.open("rb") as stream:
        return dict(path=str(path),bytes=path.stat().st_size,sha256=file_digest(stream,"sha256").hexdigest())


def copy(info,destination):
    assert info==pin(info["path"])
    with Path(destination).open("xb") as output, Path(info["path"]).open("rb") as source:
        shutil.copyfileobj(source,output)
    result=pin(destination)
    assert result["sha256"]==info["sha256"]
    return result


def run(folder,source,identity,**options):
    folder.mkdir()
    request=dict(input=source["path"],input_sha=source["sha256"],same_source_identity=identity,**options)
    request_pin=write(folder/"REQUEST.json",request)
    code=pin(HERE/"measure_fixture_native.py")
    cmd=[str(BLENDER),"--background","--factory-startup","--disable-autoexec","-t","2",
         source["path"],"--python-exit-code","43","--python",code["path"],"--",request_pin["path"]]
    started=time.perf_counter_ns()
    with tempfile.TemporaryDirectory(prefix="blender_",dir=folder) as tmp, (folder/"PROCESS.log").open("xb") as log:
        env={k:v for k,v in os.environ.items() if not k.upper().startswith(("BLENDER_","BLENDERMCP_","PYTHON"))}
        for key in ("APPDATA","LOCALAPPDATA","BLENDER_USER_CONFIG","BLENDER_USER_SCRIPTS",
                    "BLENDER_USER_DATAFILES","BLENDER_USER_EXTENSIONS","TMP","TEMP"):
            location=Path(tmp)/key.lower()
            location.mkdir()
            env[key]=str(location)
        child=subprocess.Popen(cmd,cwd=folder,env=env,stdout=log,stderr=subprocess.STDOUT,
                               creationflags=subprocess.CREATE_NO_WINDOW)
        forced=False
        try:
            child.wait(timeout=100)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait(timeout=8)
            forced=True
    proc=write(folder/"PROCESS.json",dict(pid=child.pid,exit_code=child.returncode,wall_ns=time.perf_counter_ns()-started,
                process_reaped=child.poll() is not None,force_terminated=forced,profile_removed=not Path(tmp).exists(),
                argv=cmd,script=code,request=request_pin,log=pin(folder/"PROCESS.log")))
    if child.returncode:
        raise RuntimeError(f"Native Blender exited {child.returncode}, see {folder/'PROCESS.log'}")
    evidence=read(folder/"NATIVE.json")
    assert evidence["pid"]==child.pid and evidence["source_sha256"]==source["sha256"] and evidence["source_unchanged"]
    return dict(proof=pin(folder/"NATIVE.json"),arrays=pin(folder/"NATIVE.npz"),process=proc)


def make_reference(folder,source,evidence):
    details=read(evidence["proof"]["path"])
    with np.load(evidence["arrays"]["path"],allow_pickle=False) as data:
        rows=data["world"].tolist()
    return write(folder/"APPROVED_SURFACE.json",dict(schema="human-eye-dent-reference-v1",
                source_blend_sha256=source["sha256"],correspondence="same_source_native_vertex",
                layer="evaluated_main_skin",positions_world=rows,**{k:details[k] for k in MATRIX_FIELDS}),compact=True)


def read_plan():
    richie=pin(RICHIE/"public_002/309beacb99/reference.blend")
    assert richie["sha256"]=="7ea57975652b11681a15edba47f046425645bc498b6c006cc87e2373fa6ac356"
    assert pin(BLENDER)["sha256"]==BLENDER_SHA
    official=RICHIE/"public_002/PUBLIC.json"
    slot=read(official)["slots"][0]
    assert slot["reference"]==richie
    region=dict(camera=slot["camera"],anchor_pixel=[405,353],transition=[369,325,447,392],
                lower_lid=[[354,307],[368,315],[387,318],[406,316],[421,311],[432,303]],
                other_eye=[206,274,308,338])
    richie_cases=(
        ("s14", "unrepaired", [0.,.0045,0.]),
        ("s21", "underfill", [0.,.0024,0.]),
        ("s37", "overfill", [0.,-.003,0.]),
        ("s40", "zero", None),
        ("s52", "far_control", [.007,-.004,-.005]),
    )
    face_damaged=pin(FACE/"fixture_face/damaged/input.blend")
    face_normal=pin(FACE/"fixture_face/normal/input.blend")
    face_lift=pin(FACE/"runtime/face_lift_001/delivery/lift-dent-022-lift.blend")
    assert face_lift["sha256"]=="bddb266b3c6cb7028ab11e55148cc0a0fe76738d0d36d3459b8cd1111b4c279f"
    return dict(contract="60622654a3c5ead4e2fd0a5eb4822d787b6bd506:docs/M6_PLUGIN_DENT_MEASURE_AND_VIEW_023_TASK.md",
                source_registrations=dict(richie_019=pin(official),
                    face_022=pin(FACE/"fixture_face/QUALIFIED.json"),
                    face_normal_previous_score_lock=pin(FACE/"fixture_face/private_scoring/LOCKED_TRUTH.json")),
                source_build=pin(BLENDER),
                source_parts=dict(richie=richie,face_damaged=face_damaged,face_normal=face_normal,face_lift=face_lift),
                richie=dict(region=region,scope_appearance_views=["View 01","View 02"],
                    visual_local_specs={
                        "front":{"target":[.053,-.144,1.599],"back":[0.,-1.,0.],"up":[0.,0.,1.],"scale":.077},
                        "target_angle":{"target":[.053,-.144,1.599],"back":[.5,-.86,.07],"up":[0.,0.,1.],"scale":.077},
                        "portrait":{"target":[0.,-.125,1.625],"back":[0.,-1.,0.],"up":[0.,0.,1.],"scale":.32}},
                    construction=[dict(case_key=case,classification=label,move_world=move,
                        pixel=[321,475] if label=="far_control" else [405,353],
                        radii_px=[37,28] if label=="far_control" else [28,24])
                        for case,label,move in richie_cases],
                    authorization="019 owner-approved matching posed main skin; 023 comparison only on private copies"),
                measurement=dict(read_radius_mm=18.,tolerance_mm=.10,lateral_limit_mm=.15,evidence_error_mm=.003,
                    basis="Same native vertex correspondence. 3 µm support limit is the existing 2 µm ray verification with 1 µm paired position margin. 0.10 mm decision band and 0.15 mm transverse limit frozen for classification, not measured aesthetic values."),
                output_labels_private=True, added_controls_commit_allowed=False,
                prior_face_score_only_not_exported=True)


def details(path):
    return read(path["proof"]["path"])


def classify(folder, reference, evidence, registration, thresholds):
    """Independent subtraction of separately loaded native vertices."""
    ref, current=map(details,(reference,evidence))
    assert {k:ref[k] for k in MATRIX_FIELDS} == {k:current[k] for k in MATRIX_FIELDS}
    with np.load(reference["arrays"]["path"],allow_pickle=False) as rd, np.load(evidence["arrays"]["path"],allow_pickle=False) as cd:
        for field in ("triangles","loops","polygons","matrix"):
            assert np.array_equal(rd[field],cd[field])
        mm=ref["units_m"]*1000
        delta=(rd["world"]-cd["world"])*mm
        moved=np.linalg.norm(delta,axis=1)>0
        axis=np.asarray(registration["view_direction_outward"])
        axis/=np.linalg.norm(axis)
        signed=delta@axis
        lateral=np.linalg.norm(delta-signed[:,None]*axis,axis=1)
        anchor=np.asarray(registration["barycentric"])@rd["world"][registration["source_vertices"]]
        rel=(rd["world"]-anchor)*mm
        radius=np.linalg.norm(rel,axis=1)<=thresholds["read_radius_mm"]
        zones={"writable":np.asarray(registration["transition_vertices"], dtype=int),
                **{k:np.asarray(v,dtype=int) for k,v in registration["hard_regions"].items()}}
        cutoff=thresholds["tolerance_mm"]+thresholds["evidence_error_mm"]
        counts={}
        domain=np.zeros(len(delta),bool)
        for tag,ids in zones.items():
            domain[ids]=True
            sel=ids[radius[ids]]
            d=signed[sel]
            counts[tag]=dict(registered=len(ids),in_radius=len(sel),physically_moved_total=int(np.sum(moved[ids])),
                     above_tolerance=int(np.count_nonzero(d>cutoff)),below_minus_tolerance=int(np.count_nonzero(d< -cutoff)),
                     max_dent_mm=float(d.max(initial=0)), max_excess_mm=float((-d).max(initial=0)),
                     highest_lateral_mm=float(lateral[sel].max(initial=0)))
        result=dict(total_vertices=len(delta),all_moved=int(moved.sum()),outside_registered_moved=int(moved[~domain].sum()),
                    registered_barycentric_target_mm=(np.asarray(registration["barycentric"])@
                        delta[registration["source_vertices"]] @ axis),
                    maximum_absolute_mm=float(np.linalg.norm(delta,axis=1).max(initial=0)),zones=counts,
                    reader_pids={"reference":ref["pid"],"current":current["pid"]})
        arrays=folder/"SCORE_ROWS.npz"
        np.savez_compressed(arrays,signed_mm=signed,lateral_mm=lateral,reference_radius=radius)
    result["pointwise_arrays"]=pin(arrays)
    return write(folder/"GEOMETRY_SCORE.json",result)


def run_suite(generation):
    root=ROOT/generation
    if not root.is_relative_to(ROOT) or root.parent!=ROOT:
        raise ValueError("Use a new simple fixture generation name")
    root.mkdir(exist_ok=False,parents=True)
    frozen=read_plan()
    plan=write(root/"FROZEN_DESIGN.json",frozen)
    richie=root/"richie"
    face=root/"face"
    richie.mkdir()
    face.mkdir()
    richie_ref=copy(frozen["source_parts"]["richie"],richie/"Reference.blend")
    face_ref=copy(frozen["source_parts"]["face_normal"],face/"Reference.blend")
    frame=frozen["richie"]["region"]
    render=[{"name":short,"native_camera":native,"size":608} for short,native in
            zip(("front","oblique"),frozen["richie"]["scope_appearance_views"],strict=True)]

    def richie_case(spec):
        key=spec["case_key"]
        case=richie/key
        case.mkdir()
        blend=case/"Scene.blend"
        stage=None
        if spec["move_world"] is not None:
            stage=run(case/"prepare",richie_ref,RICHIE_ID,region={**frame,"deformation":spec},
                      deform=True,repository=str(HERE.parents[1]),output=str(blend))
            source=pin(blend)
            assert details(stage)["saved_sha256"]==source["sha256"]
        else:
            source=copy(richie_ref,blend)
        captured=run(case/"reopen",source,RICHIE_ID,region=frame,render=render)
        state=details(captured)
        if stage:
            assert state["pid"]!=details(stage)["pid"]
        reg=write(case/"REGISTRATION.json",state["registration"])
        return key,dict(source=source,reader=captured,writer=stage,registration=reg,
                    view_files={view["name"]:pin(case/"reopen"/f'{view["name"]}.png') for view in render})

    def face_case(code,source,ref_type):
        case=face/code
        case.mkdir()
        copied=copy(source,case/"Scene.blend")
        readback=run(case/"reopen",copied,FACE_ID)
        reg=read(FACE/"fixture_face"/ref_type/"REGISTRATION.json")
        if code=="s72":
            # Compute the witness from the real post-write shape-key endpoint.
            with np.load(readback["arrays"]["path"],allow_pickle=False) as data:
                reg["point_world"]=(np.asarray(reg["barycentric"])@data["world"][reg["source_vertices"]]).tolist()
            reg.pop("visibility_ray")
        return code,dict(source=copied,reader=readback,registration=write(case/"REGISTRATION.json",reg))

    with ThreadPoolExecutor(max_workers=2) as executor:
        rr=executor.submit(run,richie/"read_reference",richie_ref,RICHIE_ID,region=frame)
        fr=executor.submit(run,face/"read_reference",face_ref,FACE_ID)
        richie_read=rr.result()
        face_read=fr.result()
        face_jobs=[("s61",frozen["source_parts"]["face_damaged"],"damaged"),
                   ("s72",frozen["source_parts"]["face_lift"],"damaged"),
                   ("s86",frozen["source_parts"]["face_normal"],"normal")]
        r_jobs=[executor.submit(richie_case,s) for s in frozen["richie"]["construction"]]
        f_jobs=[executor.submit(face_case,*case) for case in face_jobs]
        richie_cases=dict(job.result() for job in r_jobs)
        face_cases=dict(job.result() for job in f_jobs)
    for directory,ref,capture,cases in ((richie,richie_ref,richie_read,richie_cases),(face,face_ref,face_read,face_cases)):
        export=make_reference(directory,ref,capture)
        for key,case in cases.items():
            case["strict_score"]=classify(directory/key,capture,case["reader"],read(case["registration"]["path"]),
                                          frozen["measurement"])
        if directory==richie:
            far=read(richie_cases["s52"]["strict_score"]["path"])
            for protected in ("writable","lower_lid","contralateral_eye"):
                assert far["zones"][protected]["physically_moved_total"]==0
        support={k:frozen["measurement"][k] for k in ("read_radius_mm","tolerance_mm","lateral_limit_mm","evidence_error_mm")}
        write(directory/"MEASUREMENT.json",dict(**support,
              reference=dict(path=export["path"],sha256=export["sha256"],source_blend=ref["path"])))
        write(directory/"NO_REFERENCE.json",dict(**support,reference=None))
    result=write(root/"QUALIFIED_INPUTS.json",dict(plan=plan,richie=richie_cases,face=face_cases,
        measurement={"richie":pin(richie/"MEASUREMENT.json"),"face":pin(face/"MEASUREMENT.json")},
        current_only={"richie":pin(richie/"NO_REFERENCE.json"),"face":pin(face/"NO_REFERENCE.json")},
        visual_config=frozen["richie"]["visual_local_specs"],score_is_separate_from_reference=True))
    print(result)


def face_saved_ray(generation):
    source_root=ROOT/generation
    fixture=read(source_root/"QUALIFIED_INPUTS.json")
    pin_original=fixture["face"]["s72"]["source"]
    assert pin(pin_original["path"])==pin_original
    old=read(fixture["face"]["s61"]["registration"]["path"])
    frozen=details(fixture["face"]["s72"]["reader"])
    directory=source_root/"face_saved_ray_001"
    proof=run(directory,pin_original,FACE_ID,recast_registration=old)
    saved=details(proof)
    assert all(saved[k]==frozen[k] for k in MATRIX_FIELDS)
    with np.load(proof["arrays"]["path"],allow_pickle=False) as first, np.load(fixture["face"]["s72"]["reader"]["arrays"]["path"],allow_pickle=False) as second:
        assert np.array_equal(first["world"],second["world"])
    registration=write(directory/"REGISTRATION.json",saved["registration"])
    print(write(directory/"QUALIFIED.json",dict(unchanged_native_saved_endpoint=True,registration=registration,
                source=pin_original,original_registration=fixture["face"]["s61"]["registration"],proof=proof)))


if __name__=="__main__":
    if sys.argv[1]=="face-saved-ray":
        face_saved_ray(sys.argv[2])
    else:
        run_suite(sys.argv[1])
