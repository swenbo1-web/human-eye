"""Independent native acceptance, shared renders and private blind artifact mapping."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import secrets
from time import perf_counter_ns
import traceback

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from make016 import (BLENDER,FIXTURE,HERE,INPUT,PRIVATE,ROOT,STUDIO_ROLES,
                     checked,pin,raw_rgb,read,run,same_native,save)

WORK=ROOT/"presentation"
BASE=PRIVATE/"BASELINE.json"
FONT="C:/Windows/Fonts/msyh.ttc"


def native_equal_at(row,loaded):
    return (
        np.array_equal(np.asarray(row["co"],dtype=np.float32), loaded["vertices_local"][row["index"]])
        and np.array_equal(np.asarray(row["corner"],dtype=np.float32), loaded["corner_normals"][row["loop"]])
    )


def accept_preflight(preflight,output,reopened=None):
    output.mkdir(parents=True,exist_ok=False)
    baseline=read(BASE)
    baseline_arrays=checked(baseline["native"])
    rows=[]
    for arm in "AB":
        path=preflight/arm/"RESULT.json"
        item=read(path)
        gate=item["status_gate"]
        record=dict(arm=arm,observed=pin(path))
        if not gate.get("saved"):
            rows.append(dict(**record,status="no_actual_saved_artifact"))
            continue
        try:
            leaf=(reopened or output)/arm
            if reopened:
                actual=read(leaf/"RECEIPT.json")
                proc=pin(leaf/"PROCESS.json")
                assert read(checked(proc))["returncode"]==0 and read(checked(proc))["pid"]==actual["pid"]
                checked(gate["saved"])
            else:
                actual,proc=run(checked(gate["saved"]),leaf,allow_changed_topology=True)
            fresh=actual["survey"]
            init,edit,restored=(gate[k] for k in ("initial_value","edited_value","restored_value"))
            assert actual["pid"]!=item["owned_blender_pid"] and actual["input"]==gate["saved"]
            with (np.load(checked(fresh["native"]),allow_pickle=False) as edited,
                  np.load(baseline_arrays,allow_pickle=False) as frozen):
                same_id=init["index"]==edit["index"]==restored["index"] and init["loop"]==edit["loop"]==restored["loop"]
                index,loop=init["index"],init["loop"]
                matches=dict(initial_source=native_equal_at(init,frozen),
                    rolled_back_vertex_exact=np.array_equal(np.asarray(restored["co"],dtype=np.float32),frozen["vertices_local"][index]),
                    edited_saved_independently=native_equal_at(edit,edited),restored_is_not_saved_edit=not native_equal_at(restored,edited))
                same_topology=all(np.array_equal(edited[k],frozen[k]) for k in (
                    "triangles","triangle_polygon_ids","loop_vertex_indices","poly_offsets","edges","source_ids"))
                lengths=dict(local_displacement=float(np.linalg.norm(edited["vertices_local"][index]-frozen["vertices_local"][index])),
                    custom_corner_difference=float(np.linalg.norm(edited["corner_normals"][loop]-frozen["corner_normals"][loop])))
                rollback_corner=float(np.linalg.norm(np.asarray(restored["corner"],dtype=np.float32)-frozen["corner_normals"][loop]))
            record.update(status="pass" if same_id and same_topology and all(matches.values()) and all(lengths.values()) else "fail",
                        verification=matches,same_indices=same_id,same_topology=same_topology,
                        measure=lengths,reopen=pin(leaf/"RECEIPT.json"),process=proc,
                        unsaved_rollback_corner_residual_vector_norm=rollback_corner,
                        actual_input=actual["input"],target_geometry=fresh["native"])
        except Exception:
            record.update(status="fail",error=traceback.format_exc())
        print(arm,record["status"],record.get("measure"),flush=True)
        rows.append(record)
    return save(output/"RESULT.json",dict(status="pass" if all(r["status"]=="pass" for r in rows) else "fail",
        baseline=pin(BASE),sources=rows,launched_models=0,
        recovered_from=pin(reopened/"RESULT.json") if reopened else None,
        assessment="actual edited save matched independent Blender-only local and corner access"))


def equal(a,b):
    return (a.dtype,a.shape,a.tobytes())==(b.dtype,b.shape,b.tobytes())


def rotation_degrees(before,after):
    cosine=(before * after).sum(axis=1)
    length=np.linalg.norm(before,axis=1)*np.linalg.norm(after,axis=1)
    known=length>0
    theta=np.full(len(length),np.nan,dtype=np.float64)
    theta[known]=np.rad2deg(np.arccos(np.clip(cosine[known]/length[known],-1,1)))
    return theta


def stat(values,mask):
    picked=values[mask & np.isfinite(values)]
    return dict(available=len(picked),nonzero=int(np.count_nonzero(picked)),
         max=float(np.max(picked)) if len(picked) else None,
         p95=float(np.quantile(picked,.95)) if len(picked) else None)


def compare(original,delivered,geometry,protected):
    current=delivered["survey"]
    keys=("triangles","triangle_polygon_ids","loop_vertex_indices","poly_offsets","edges","source_ids")
    with (np.load(checked(original["survey"]["native"]),allow_pickle=False) as init,
          np.load(checked(geometry),allow_pickle=False) as end,
          np.load(checked(protected["data"]),allow_pickle=False) as regions):
        identity={key:key in end.files and equal(init[key],end[key]) for key in keys}
        unchanged={k:k in end.files and equal(init[k],end[k]) for k in init.files if k.startswith("uv_")}
        raw_before,raw_after=original["survey"],current
        same_textures=[(i["name"],i["packed"],i["file"],i["space"],i["alpha_mode"]) for i in raw_before["images"]]==[
                    (i["name"],i["packed"],i["file"],i["space"],i["alpha_mode"]) for i in raw_after["images"]]
        result=dict(same_native_topology=all(identity.values()),topology_identity=identity,uv_identity=unchanged,
            same_material_node_links=raw_before["texture_nodes"]==raw_after["texture_nodes"],
            same_packed_texture_bytes_and_settings=same_textures,
            same_render_visible_source_objects=raw_before["scene_objects"]==raw_after["scene_objects"],
            original_has_custom_normals=raw_before["normals"]["custom"],actual_has_custom_normals=raw_after["normals"]["custom"])
        if not all(identity.values()):
            return dict(**result,explicit_unaligned_positions_and_corners="topology or native source order changed",
                        point_delta_and_aperture_proxy=None)
        inner=regions["near_target_eye"]
        world_delta=end["vertices_world"]-init["vertices_world"]
        shift=np.linalg.norm(world_delta,axis=1)
        matrix=np.asarray(original["frames"]["front"]["world_to_image_affine_2_by_3"])
        shift_px=np.linalg.norm(world_delta@matrix.T,axis=1)
        start,end_normal=init["corner_normals"].astype(np.float64),end["corner_normals"].astype(np.float64)
        changed_normal=np.any(start!=end_normal,axis=1)
        degrees=rotation_degrees(start,end_normal)
        degrees[~changed_normal]=0
        loops=init["loop_vertex_indices"]
        native_normals="packed_corner_normals" in end.files
        packed_changed=np.any(init["packed_corner_normals"]!=end["packed_corner_normals"],axis=1) if native_normals else None
        domains={k:regions[k] for k in regions.files if k!="projected_initial_xy"}
        domains["outside_target_eye"]=~inner
        measurements={}
        for key in domains:
            mask=domains[key]
            measurements[key]=dict(coordinate_units=stat(shift,mask),front_projected_point_px=stat(shift_px,mask),
               displayed_corner_normal_angle_degrees=stat(degrees,mask[loops]),
               packed_custom_corner_entries_changed=int(np.count_nonzero(packed_changed & mask[loops])) if native_normals else None)
        xyz_nonzero=bool(np.any(world_delta!=0))
        norm_nonzero=bool(np.any(changed_normal))
        kind=("coordinates_and_normals" if xyz_nonzero and norm_nonzero else "coordinates" if xyz_nonzero
             else "normals" if norm_nonzero else "zero_coordinate_and_corner_normal_delta")
        return dict(**result,coordinate_or_shading_change=kind,regions=measurements,
            polygon_material_register_unchanged=equal(init["polygon_materials"],end["polygon_materials"]),
            point_delta_and_aperture_proxy="Native source row and fixed-camera projected point deltas within original aperture support; judge the rendered opening separately.")


def source_input_path(slot):
    return checked(slot["receipt"]) if slot.get("receipt") else None


def is_delivery(artifact,result):
    src=checked(artifact)
    owner=result.parent
    return src==owner/"native/result.blend" and src.is_file()


def check_no_route_tags(survey):
    terms=("inspect_fengchi","human_eye","local inspection"," arm-a"," arm-b","variant-a","variant-b")
    public_regions=json.dumps({k:survey[k] for k in ("scene_objects","materials","scene","texts","images")},ensure_ascii=False).lower()
    return not any(tag in public_regions for tag in terms)


def rendered_group(folder,labels,baseline,rows):
    shown=[("修前",baseline),*[(number,row["view_receipt"]) for number,row in zip(labels,rows,strict=True)]]
    sizes={"portrait":312,"close":243}
    palette={"page":(21,25,30),"tile":(26,31,38),"main":(232,235,239),"muted":(159,172,184)}
    font=ImageFont.truetype(FONT,21)
    title=ImageFont.truetype(FONT,24)
    gap=12

    def make_sheet(rowspec,name,width):
        left=108 if len(rowspec)>1 else 22
        top=64
        count=len(shown)
        row_heights=[width if scope is None else round(180*width/204) for _,_,scope in rowspec]
        h=top+sum(row_heights)+(len(row_heights)+1)*gap
        w=left+count*(width+gap)+gap
        sheet=Image.new("RGB",(w,h),palette["page"])
        draw=ImageDraw.Draw(sheet)
        for col,(label,receipt) in enumerate(shown):
            x=left+col*(width+gap)
            draw.text((x+width/2,28),label,font=title,fill=palette["main"],anchor="mm")
            y=top
            frames=receipt["studio_frames"]
            for (caption,view,which),height in zip(rowspec,row_heights,strict=True):
                frame=frames[view]
                with Image.open(checked(frame["image"])) as original:
                    tile=original.convert("RGB")
                if which is not None:
                    tile=tile.crop(frame["crops"][which])
                tile=tile.resize((width,height),Image.Resampling.LANCZOS)
                sheet.paste(tile,(x,y))
                if col==0 and caption:
                    draw.text((left/2,y+height/2),caption,fill=palette["muted"],font=font,anchor="mm",align="center")
                y+=height+gap
        output=folder/name
        with output.open("xb") as stream:
            sheet.save(stream,"PNG")
        return pin(output)

    return [make_sheet([("", "portrait",None)],"01.png",sizes["portrait"]),
            make_sheet([("目标眼\n正面","front","target"),("目标眼\n斜侧","target_angle","target"),
                        ("参照眼\n正面","front","reference"),("参照眼\n斜侧","reference_angle","reference")],
                       "02.png",sizes["close"])]


def review(formal):
    started=perf_counter_ns()
    raw=read(formal)
    WORK.mkdir(exist_ok=False)
    private=WORK/"private"
    private.mkdir()
    output=WORK/"review"
    output.mkdir()
    baseline=read(BASE)
    initial_native=read(checked(baseline["survey"]))
    initial_studio=read(PRIVATE/"studio_reopened/RECEIPT.json")
    assert pin(HERE.parent/"render_common.py")==read(FIXTURE/"VIEW_CONFIG.json")["material_render_source"]
    raw_slots=raw["slots"]
    rows=[]
    for slot in raw_slots:
        identity=slot["id"]
        record=dict(slot=identity,arm=slot["arm"])
        rows.append(record)
        try:
            attempt=source_input_path(slot)
            if attempt is None:
                record.update(status="not_run_or_no_observed_attempt")
                continue
            run_result=read(attempt)
            artifact=run_result.get("delivery")
            if artifact is None:
                record.update(status="no_saved_result")
                continue
            if not is_delivery(artifact,attempt):
                raise ValueError("sealed_delivery_not_owned_by_this_slot")
            current,process=run(checked(artifact),private/identity,studio_roles=STUDIO_ROLES,allow_changed_topology=True)
            assert current["pid"]!=run_result["owned_blender_pid"]
            assert current["input"]==artifact
            native=current["survey"]["native"]
            state=compare(initial_native,current,native,baseline["protected_domain"])
            neutral=check_no_route_tags(current["survey"])
            record.update(status="independently_reopened",source=artifact,process=process,
                private_view_receipt=pin(private/identity/"RECEIPT.json"),geometry_audit=state,
                clear_public_arm_metadata=neutral,view_receipt=current)
        except Exception:
            record.update(status="independent_reopen_or_render_failed",error=traceback.format_exc())
        print(identity,record["status"],flush=True)
    available=[v for v in rows if v["status"]=="independently_reopened" and v["clear_public_arm_metadata"]]
    if not available:
        return save(private/"RESULT.json",dict(status="no_eligible_anonymous_outputs",source_matrix=pin(formal),
                   rows=rows,independent_reopen_count=0,published_anonymous_count=0,
                   presentation_wall_ns=perf_counter_ns()-started))
    secrets.SystemRandom().shuffle(available)
    labels=[str(i+1) for i in range(len(available))]
    items=[]
    for label,result in zip(labels,available,strict=True):
        dest=output/(label+".blend")
        derived,saving=run(checked(result["source"]),private/("view_setup_"+label),
                           operation="anonymous_save",destination=str(dest))
        file=derived["anonymous"]
        anon,process=run(checked(file),private/("anonymous_"+label),
                         allow_changed_topology=True,studio_roles=STUDIO_ROLES)
        view=result["view_receipt"]
        assert same_native(view["survey"]["native"],anon["survey"]["native"])
        assert anon["survey"]["texture_nodes"]==view["survey"]["texture_nodes"]
        assert all(np.array_equal(raw_rgb(anon["studio_frames"][role]["image"]),
                                  raw_rgb(view["studio_frames"][role]["image"])) for role in STUDIO_ROLES)
        result.update(label=label,anonymous=file,anonymous_open_process=process,
                      anonymous_opening_view_save=saving,identical_native_and_four_registered_rgb_frames=True)
        items.append(dict(label=label,blend=file))
    views=rendered_group(output,labels,initial_studio,available)
    for row in rows:
        row.pop("view_receipt",None)
    secret=save(private/"BLIND_MAP.json",dict(status="sealed_pending_user_appearance_judgement",
                source_matrix=pin(formal),blind_labels={row["label"]:row["slot"] for row in available},rows=rows))
    public=save(output/"OPEN.json",dict(status="awaiting_appearance_judgement",views=views,files=items,
        instructions="逐件与修前比较，选择改善、相当或更差，并选择愿意保留或不愿保留。画面左侧是同一角色的参考眼，右侧是修整目标。"))
    return save(private/"RESULT.json",dict(status="sealed",public=public,private_mapping=secret,
                independent_reopen_count=sum(row["status"]=="independently_reopened" for row in rows),
                published_anonymous_count=len(items),presentation_wall_ns=perf_counter_ns()-started))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="stage",required=True)
    preflight=sub.add_parser("preflight")
    preflight.add_argument("--source",type=Path,required=True)
    preflight.add_argument("--out",type=Path,required=True)
    preflight.add_argument("--reopened",type=Path)
    finished=sub.add_parser("review")
    finished.add_argument("--source",type=Path,required=True)
    args=parser.parse_args()
    print(accept_preflight(args.source,args.out,args.reopened) if args.stage=="preflight" else review(args.source))
