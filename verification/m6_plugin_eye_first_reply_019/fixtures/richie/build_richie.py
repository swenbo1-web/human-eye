"""Build and qualify six Richie eye cases using separate native Blender processes."""

from hashlib import sha256
import itertools
import json
import os
from pathlib import Path
from subprocess import Popen, STDOUT, CREATE_NO_WINDOW, TimeoutExpired
from time import perf_counter_ns
import uuid

import numpy as np
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
RAW = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-FIRST-REPLY-019/fixtures/richie").resolve()
SOURCE = Path("D:/codex data/2026-10-02/fps-blender-models/Richie/outputs/Richie_Appearance.blend").resolve()
ORIGINAL_SHA = "3e6d3a477c516e625515c327f6d4365da6821835206a5d8ce51779bdaba7aba0"
BLENDER = Path("D:/Tools/blender5.2/blender.exe")
ROLES = ["reference", "geometry", "normals", "light", "normal", "mixed", "masked", "hidden_base", "hidden_variant"]
CONTRACT = "472bf1bb28a3484e0ac582e5bb375b293e75cc69"


def pin(path):
    p = Path(path).resolve(strict=True)
    return dict(path=str(p),bytes=p.stat().st_size,sha256=sha256(p.read_bytes()).hexdigest())


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def json_save(path,value):
    with Path(path).open("x",encoding="utf8",newline="\n") as out:
        json.dump(value,out,ensure_ascii=False,indent=2,allow_nan=False)
        out.write("\n")
    return pin(path)


def run(root, key, entry):
    for n in itertools.count(1):
        folder=root/f"{key}_{n:03}"
        if folder.exists():
            if (folder/"PROCESS.json").is_file():
                done=read(folder/"PROCESS.json")
                if done["exit_code"] == 0:
                    receipt=read(folder/"RESULT.json")
                    assert read(folder/"REQUEST.json")==entry
                    assert receipt["pid"]==done["pid"]
                    return receipt,pin(folder/"PROCESS.json")
        else:
            folder.mkdir(parents=True)
            break
    request=json_save(folder/"REQUEST.json",entry)
    flags=[str(BLENDER),"--factory-startup","--disable-autoexec","-b","-t","2",entry["input"]["path"],
           "--python-exit-code","23","--python",str(HERE/"native_richie.py"),"--",request["path"]]
    env={k:v for k,v in os.environ.items() if not k.upper().startswith(("BLENDER_","BLENDERMCP_","PYTHON"))}
    profile=folder/"isolated_profile"
    profile.mkdir()
    for key in ("BLENDER_USER_CONFIG","BLENDER_USER_SCRIPTS","BLENDER_USER_DATAFILES","TEMP","TMP"):
        env[key]=str(profile)
    start=perf_counter_ns()
    with (folder/"PROCESS.log").open("xb") as fp:
        p=Popen(flags,stdout=fp,stderr=STDOUT,env=env,cwd=folder,creationflags=CREATE_NO_WINDOW)
        try:
            code=p.wait(timeout=120)
        except TimeoutExpired:
            p.kill()
            code=p.wait(timeout=10)
    proof=json_save(folder/"PROCESS.json",dict(pid=p.pid,wall_ns=perf_counter_ns()-start,exit_code=code,
               command=flags,request=request,log=pin(folder/"PROCESS.log")))
    if code:
        raise RuntimeError(f"Actual Blender failed, see {proof['path']}")
    saved=read(folder/"RESULT.json")
    assert saved["pid"]==p.pid and saved["source"]==entry["input"]
    return saved,proof


def images(row,view="front"):
    with Image.open(row["views"][view]["png"]["path"]) as im:
        return np.asarray(im.convert("RGB"))


def data(row):
    with np.load(row["native"]["path"],allow_pickle=False) as f:
        return dict(f)


def degrees(a,b):
    v,w=np.asarray(a),np.asarray(b)
    return float(np.rad2deg(np.arctan2(np.linalg.norm(np.cross(v,w)),v@w)))


def box_for(obs, padding=34):
    x,y=obs["center"]
    return [x-padding,y-padding,x+padding,y+padding]


def image_delta(a,b,box):
    x0,y0,x1,y1=box
    v,w=(x[y0:y1,x0:x1].astype(np.int16) for x in (a,b))
    delta=v-w
    return dict(mean=float(delta.mean()),mean_abs=float(np.abs(delta).mean()),max_abs=int(np.abs(delta).max()),
                pixels_ge4=int(np.count_nonzero(np.abs(delta).max(axis=-1)>=4)))


def ray_rows(case,ref,ref_raw,cur_raw):
    rows=[]
    for a,b in zip(case["rays"],ref["rays"],strict=True):
        assert a["pixel"]==b["pixel"]
        if (a["status"]!="first_visible_subject" or b["status"]!="first_visible_subject"
                or min(a["normal_facing"],b["normal_facing"])<.20):
            continue
        identical=(a["source_polygon"]==b["source_polygon"] and
                   a["source_corner_loops"]==b["source_corner_loops"] and a["source_vertices"]==b["source_vertices"])
        raw_change = (not np.array_equal(cur_raw[a["source_corner_loops"]],ref_raw[b["source_corner_loops"]])
                      if identical else None)
        rows.append(dict(pixel=a["pixel"],current_depth_minus_ref_m=a["depth"]-b["depth"],
            source_corners_match=identical,same_corner_authored_values_differ=raw_change,
            geometric_angle_deg=degrees(a["normal"],b["normal"]), shading_angle_deg=degrees(a["shade"],b["shade"]),
            source_triangle_current=a["source_triangle"],source_triangle_ref=b["source_triangle"]))
    return rows


def qualify(spec,sets,writes):
    ref=sets["reference"]
    g={tag:data(sets[tag]) for tag in ROLES}
    window=box_for(ref["views"]["front"])
    source_images={tag:images(sets[tag]) for tag in ROLES}
    tolerance=spec["minimum_appearance_pixels"]
    ready={}
    for role in ("normal","geometry","normals","light","mixed"):
        cur=sets[role]
        n0,n1=g["reference"],g[role]
        geom_same=np.array_equal(n0["local"],n1["local"])
        derived_same=np.array_equal(n0["evaluated_shading_corner"],n1["evaluated_shading_corner"])
        exact_shading_same=np.array_equal(n0["custom_encoded_corner"],n1["custom_encoded_corner"])
        lights_same=cur["lights"]==ref["lights"]
        assert cur["author_labels"]==ref["author_labels"]
        for col in ("triangles","loops","polygon_ids","matrix_world","uv_0"):
            assert np.array_equal(n0[col],n1[col]),col
        a=source_images[role]
        delta=image_delta(a,source_images["reference"],window)
        witnesses={k:ray_rows(cur["views"][k],ref["views"][k],n0["custom_encoded_corner"],n1["custom_encoded_corner"])
                   for k in ("front","oblique")}
        same_faces=sum(x["source_corners_match"] for x in witnesses["front"])
        recess=sum(x["current_depth_minus_ref_m"]>=spec["minimum_depth_m"] for x in witnesses["front"])
        geom_angle=sum(x["geometric_angle_deg"]>=spec["minimum_optical_angle_deg"] for x in witnesses["front"])
        optical=sum(x["shading_angle_deg"]>=spec["minimum_optical_angle_deg"] for x in witnesses["front"])
        independently_authored=sum(x["same_corner_authored_values_differ"] is True for x in witnesses["front"])
        changed_vertex_count=int(np.sum(np.any(n0["local"]!=n1["local"], axis=1)))
        flags=dict(visible=len(witnesses["front"])>=spec["minimum_pair_component_members"],
                   matched_source=same_faces>=spec["minimum_same_face_pairs"],
                   light_only_effect=(not lights_same)==(role=="light"),
                   geometry_only_effect=(not geom_same)==(role in ("geometry","mixed")),
                   authored_separate=(not exact_shading_same)==(role in ("normals","mixed")),
                   appearance_same_or_measured=(delta["max_abs"]==0 if role=="normal" else delta["pixels_ge4"]>=tolerance),
                   normal_invariance=(derived_same if role in ("light","normal") else True))
        if role in ("geometry","mixed"):
            flags["inward_actual"] = recess>=spec["minimum_changed_ray_count"]
            flags["geometry_face_direction_changes"] = geom_angle>=spec["minimum_changed_ray_count"]
        if role in ("normals","mixed"):
            flags["optical_actual"] = optical>=spec["minimum_changed_ray_count"]
            flags["extra_native_corner_data_confirmed"] = independently_authored>=spec["minimum_changed_ray_count"]
        ready[role]=dict(status="pass" if all(flags.values()) else "fail",checks=flags,
            coordinates_unchanged=geom_same,decoded_optics_unchanged=derived_same,authored_native_stream_unchanged=exact_shading_same,
            actual_lights_unchanged=lights_same,changed_native_vertices=changed_vertex_count,
            same_face_pairs=same_faces,recess_pairs=recess,face_angle_pairs=geom_angle,optical_changed_pairs=optical,
            authored_changed_same_source_pairs=independently_authored,registered_witnesses=witnesses,pixels=delta)
    assert np.array_equal(g["mixed"]["local"],g["geometry"]["local"])
    mix_images=dict(same_shape_adding_authored_normals=image_delta(source_images["mixed"],source_images["geometry"],window),
        same_normal_design_adding_geometry=image_delta(source_images["mixed"],source_images["normals"],window))
    mix_ok=all(x["pixels_ge4"]>=tolerance for x in mix_images.values())
    assert set(sets["masked"]["author_labels"]["mesh_data"])=={"Mesh","Layer Surface"}
    assert not sets["masked"]["author_labels"]["libraries"] and not sets["masked"]["author_labels"]["scripts"]
    exists=(writes["masked"]["facts"]["native_authoring"]["public_kept_vertices"])
    private_changed=np.flatnonzero(np.any(g["hidden_base"]["local"]!=g["hidden_variant"]["local"],axis=1)).tolist()
    matches={}
    for view in ("front","oblique"):
        marked=sets["masked"]["views"][view]
        assert all(row["first_object"]=="Layer" and row["status"]=="unknown_primary" for row in marked["rays"])
        private_a,private_b=(images(sets[tag],view) for tag in ("hidden_base","hidden_variant"))
        matches[view]=dict(physical_foreground_samples=len(marked["rays"]),hidden_variants_same_rgb=np.array_equal(private_a,private_b))
    assert set(private_changed).isdisjoint(exists)
    hide_ok=bool(private_changed) and all(item["hidden_variants_same_rgb"] for item in matches.values())
    ready["occlusion"]=dict(status="pass" if hide_ok else "fail",actual_front_layer=matches,
        private_counterfactual_changed=int(len(private_changed)),changes_absent_in_public=True,
        current_and_ref_use_same_masked_public_geometry=True)
    return ready,mix_images,mix_ok,window


def png_save(p,im):
    with Path(p).open("xb") as stream:
        with im:
            im.save(stream,"PNG")
    with Image.open(p) as r:
        assert not r.info
    return pin(p)


def create_light_detail(spec,reference,light,dest,filename="LIGHT_DETAIL.png"):
    current,approved=images(light),images(reference)
    luma=np.array([.2126,.7152,.0722])
    a=approved@luma
    b=current@luma
    x0,y0,x1,y1=box_for(reference["views"]["front"],30)
    diff=a[y0:y1,x0:x1]-b[y0:y1,x0:x1]
    # Use strongest 7x7 mean in the locked local section, with a neighborhood away from the crop edge.
    densities=np.lib.stride_tricks.sliding_window_view(diff,(7,7)).mean(axis=(2,3))
    yy,xx=np.unravel_index(np.argmax(np.abs(densities)),densities.shape)
    x,y=x0+int(xx)+3,y0+int(yy)+3
    total=dict(pixel=[x,y],window=[x-3,y-3,x+4,y+4],delta_luma=float(densities[yy,xx]),
               approved_rgb_mean=approved[y-3:y+4,x-3:x+4].mean(axis=(0,1)).tolist(),
               current_rgb_mean=current[y-3:y+4,x-3:x+4].mean(axis=(0,1)).tolist(),
               sign=("approved lighting reveals a brighter small patch than current lighting"
                     if densities[yy,xx]>0 else "current lighting reveals a brighter small patch than approved lighting"))
    paired=np.concatenate([approved[y0:y1,x0:x1],current[y0:y1,x0:x1]],axis=1)
    im=Image.fromarray(paired)
    draw=ImageDraw.Draw(im)
    for offset in (0,x1-x0):
        px=x-x0+offset
        py=y-y0
        draw.rectangle((px-5,py-5,px+5,py+5),outline=(255,189,33))
    total["private_pair_png"]=png_save(dest/filename,im.resize((600,300)))
    total["native_shots"]=dict(approved=reference["views"]["front"]["png"], current=light["views"]["front"]["png"])
    return total


def public_row(role,asset,ref_pin,ref_facts,root):
    main=ref_facts["views"]["front"]
    files=root/"public"
    ref_file=files/("masked" if role=="masked" else "ref")/"reference.png"
    guide=files/("masked" if role=="masked" else "ref")/"guide.png"
    if not ref_file.exists():
        im=Image.fromarray(images(ref_facts))
        png_save(ref_file,im.copy())
        x,y=main["center"]
        draw=ImageDraw.Draw(im)
        draw.rounded_rectangle((x-36,y-32,x+36,y+32),radius=6,outline=(249,170,42),width=2)
        png_save(guide,im)
    row=dict(current=asset,current_blend=asset,reference=ref_pin,reference_blend=ref_pin,
             subject_name="Subject",reference_subject_name="Subject",camera=main["camera"],
             views={k:v["camera"] for k,v in ref_facts["views"].items()},pixels=main["pixels"],
             region=dict(label="marked under-eye patch",pixels=main["pixels"]),guide=pin(guide),
             reference_image=pin(ref_file))
    if role!="masked":
        assert main["anchor"] is not None
        row["principal_anchor"]={k:main["anchor"][k] for k in ("pixel","reference")}
    return row


def recover_light(private, initial, baseline_ids):
    prior = private/"TRUTH.json"
    a = read(prior)
    assert a["status"]=="fixture_failed"
    assert [role for role,row in a["independent"].items() if row["status"]!="pass"]==["light"]
    name=private/"RECOVERY_001.json"
    replacement=5.0
    if not name.exists():
        json_save(name,dict(reason="Isolated spotlight's physical relighting contrast was below the fixture gate.",
            prior_truth=pin(prior),original_locked_design=initial,old_light_id=baseline_ids["light"],
            new_light_id=uuid.uuid4().hex[:10],spot_energy_current_w=replacement,
            neutral_rule="Fixed approved light/camera/target; only current spot power changes. Existing equally qualified originals reused.",
            code=pin(HERE/"build_richie.py")))
    row=read(name)
    assert row["spot_energy_current_w"]==replacement and row["prior_truth"]==pin(prior)
    return row,pin(name)


def main(recover=False):
    RAW.mkdir(parents=True,exist_ok=True)
    private=RAW/"private"
    private.mkdir(exist_ok=True)
    public=RAW/"public"
    public.mkdir(exist_ok=True)
    frozen=private/"FREEZE.json"
    origin=pin(SOURCE)
    assert (origin["bytes"],origin["sha256"])==(5374796,ORIGINAL_SHA)
    recipe=HERE/"RECIPE.json"
    spec=read(recipe)
    if not frozen.exists():
        ids={role:uuid.uuid4().hex[:10] for role in ROLES}
        json_save(frozen,dict(contract=CONTRACT,original=origin,design=pin(recipe),ids=ids,spec=spec,
            source_survey=pin(RAW/"survey_002"/"SURVEY.json"),models=0,
            code=[pin(HERE/n) for n in ("build_richie.py","native_richie.py")]))
    freeze=read(frozen)
    ids=dict(freeze["ids"])
    recovery=None
    if recover:
        correction,recovery=recover_light(private, pin(frozen),ids)
        ids["light"]=correction["new_light_id"]
    assert freeze["original"]==origin and freeze["spec"]==spec
    assets,states,writes,invent={}, {}, {}, {}
    start=perf_counter_ns()
    for role in ROLES:
        key=ids[role]
        if role.startswith("hidden"):
            destination=private/key/"current.blend"
        elif role=="reference":
            destination=public/"ref"/"reference.blend"
        elif role=="masked":
            destination=public/key/"current.blend"
        else:
            destination=public/key/"current.blend"
        condition=dict(spec)
        if recover and role=="light":
            condition["alternate_spot_w"]=correction["spot_energy_current_w"]
        result,process_a=run(private,f"stage_{key}",dict(**condition,input=origin,action="write",target=str(destination),job_role=role))
        created=result["result"]
        replay,process_b=run(private,f"inspect_{key}",dict(**spec,input=created["saved"],action="read"))
        assert result["pid"]!=replay["pid"] and created["saved"]==replay["source"]==pin(destination)
        assets[role]=created["saved"]
        writes[role]=created
        states[role]=replay["result"]
        invent[role]=dict(write=process_a,reopen=process_b,readback_process_pid=replay["pid"],
                          readback=pin(Path(process_b["path"]).parent/"RESULT.json"))
    assert pin(SOURCE)==origin
    verdict,contrast,mix_ok,watched=qualify(spec,states,writes)
    overall=all(x["status"]=="pass" for x in verdict.values()) and mix_ok
    detail=create_light_detail(spec,states["reference"],states["light"],private,
                               "LIGHT_DETAIL_002.png" if recover else "LIGHT_DETAIL.png")
    overall=overall and abs(detail["delta_luma"])>=4.
    truth=json_save(private/("TRUTH_002.json" if recover else "TRUTH.json"),dict(status="pass" if overall else "fixture_failed",freeze=pin(frozen),
        source=origin,output_geometry=assets,roles=ids,independent=verdict, recovery=recovery,counterfactual_mixed=contrast,
        analysis_box=watched,lighting_followup_truth=detail,processes=invent,controller_wall_ns=perf_counter_ns()-start))
    if not overall:
        raise RuntimeError(f"Truth frozen with failed qualification at {truth['path']}")
    masked_dir=public/"masked"
    masked_dir.mkdir()
    masked_ref=masked_dir/"reference.blend"
    with Path(assets["masked"]["path"]).open("rb") as a, masked_ref.open("xb") as b:
        b.write(a.read())
    assert pin(masked_ref)["sha256"]==assets["masked"]["sha256"]
    slot_set=[]
    for role in ("geometry","normals","light","normal","mixed","masked"):
        occluded=role=="masked"
        values=public_row(role,assets[role],pin(masked_ref) if occluded else assets["reference"],
                          states["masked" if occluded else "reference"],RAW)
        slot_set.append(dict(id=ids[role],**values))
    publish=json_save(public/"PUBLIC.json",dict(status="ready",family_id="richie",
        slots=sorted(slot_set,key=lambda x:x["id"]),common_settings=dict(renderer="BLENDER_EEVEE",
        registration="fixed same pose under-eye camera and original native skin IDs",public_identity_neutral=True)))
    print(json_save(private/"RESULT.json",dict(status="pass",truth=truth,public=publish,source=origin,
          models=0,native_processes=len(invent)*2,wall_ns=perf_counter_ns()-start)))


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--recover-light",action="store_true")
    main(parser.parse_args().recover_light)
