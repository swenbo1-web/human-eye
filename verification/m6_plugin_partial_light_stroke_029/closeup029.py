"""Freeze and independently audit one optical Yunhex close-up for 029."""
from __future__ import annotations

import argparse
from hashlib import file_digest
import json
from pathlib import Path
import struct

import numpy as np


RUN = Path("D:/HumanEye/runs/M6-PLUGIN-PARTIAL-LIGHT-STROKE-029")
OLD = RUN.with_name("M6-PLUGIN-GUIDED-REFINE-ACTIONS-028")
HOLDOUT = OLD/"engineering/guided_b_002/holdout"
NATIVE = RUN.with_name("M6-PLUGIN-SPARSE-REFINE-TARGET-026") / "fixture_026a/truth_private/holdout/reopen_input/NATIVE.npz"
NATIVE_SHA256 = "d124c41bb37f882c16e78a5bd5cfb456400a0ef64893839094bd4cc4cbfba246"


def read(path):
    return json.loads(path.read_bytes())


def pin(path):
    with path.open("rb") as source:
        stamp = file_digest(source, "sha256").hexdigest()
    return {"path":str(path), "bytes":path.stat().st_size, "sha256":stamp}


def verified(record):
    source = Path(record["path"])
    assert pin(source) == record, source
    return source


def write(path, value):
    with path.open("x", encoding="utf8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=False, allow_nan=False, indent=2)
        stream.write("\n")


def projected(camera, xyz):
    matrix = np.asarray(camera["world_camera"])
    camera_xyz = (np.asarray(xyz)-matrix[:3,3])@np.linalg.inv(matrix[:3,:3]).T
    size = np.asarray(camera["full_resolution"])
    return size/2 + camera_xyz[..., :2]*[1,-1]*size/np.float32(camera["scale"])


def freeze(output):
    row = read(OLD/"intake/holdout.json")
    before_file = HOLDOUT/"MEASURE_1.json"
    body = read(before_file)["body"]
    target = body["target_evidence"]
    assert target["status"] == "qualified"
    points = target["points"]
    assert len(points)==2 and all(p["classification"]=="outward_interval" for p in points)
    triangle_fields = ("triangle","polygon","vertices","corner_loops","barycentric")
    camera = target["cameras"]["target_angle"]
    native_pin = pin(NATIVE)
    assert native_pin["sha256"]==NATIVE_SHA256
    # Read only the unchanged present-state mesh. Private healthy truth is unused.
    with np.load(NATIVE) as geometry:
        world=geometry["world"]
    config=read(verified(row["visual"]))
    registration=read(verified(row["registration"]))
    original = projected(camera,[p["original_world"] for p in points])
    published = [p["views"]["target_angle"]["original_full_xy"] for p in points]
    assert np.allclose(original,published,atol=1e-8)
    smallest = min(points,key=lambda p:p["interval_mm"][0])
    assert smallest["triangle"]==37740
    # 16 mm is a fixed optical domain with 2.08 projected pixels for this
    # already-registered smaller step. Centre stays on the original mark.
    scale=.016
    close = {**camera,"scale":scale,"crop":None}
    transform = np.asarray(camera["world_camera"])
    transform[:3,3] += np.asarray(smallest["original_world"])-np.asarray(config["views"]["target_angle"]["target"])
    close["world_camera"]=transform.tolist()
    markers=[{f:p[f] for f in triangle_fields} for p in points]
    config["closeup"]={"center_triangle":smallest["triangle"], "target":smallest["original_world"],
                       "scale":scale, "markers":markers,
                       "outward":registration["view_direction_outward"]}
    initial_px = [np.asarray(p["views"]["target_angle"]["rate_px_per_mm"]) *
                  ((p["interval_mm"][0]-.002)/2) for p in points]
    close_px = np.asarray(initial_px)*np.float32(camera["scale"])/np.float32(scale)
    assert min(np.linalg.norm(close_px,axis=1)) >= 2
    projected_markers=projected(close,[p["original_world"] for p in points])
    sample=np.asarray([size/2 for size in close["full_resolution"]])
    assert np.linalg.norm(projected_markers[1]-sample)<.02
    def points_in_view(indices):
        image_xy = projected(close, world[indices])
        return int(np.all((0 <= image_xy) & (image_xy < sample*2), axis=1).sum())

    scopes = {name:{"inside_frame":points_in_view(ids),"registered_total":len(ids)}
              for name,ids in {"lower_lid":registration["hard_regions"]["lower_lid"],
                               "cheek_transition_domain":registration["transition_vertices"]}.items()}
    assert scopes["cheek_transition_domain"]["inside_frame"] >= 8
    baseline_png = HOLDOUT/"ACTUAL_VIEW/target_angle_before.png"
    output.mkdir(parents=True,exist_ok=False)
    write(output/"VISUAL.json",config)
    corners=sample+[[-sample[0],-sample[1]],[sample[0],sample[1]]]
    original_window=(corners-sample)*np.float32(scale)/np.float32(camera["scale"])+original[1]-camera["crop"][:2]
    write(output/"FROZEN.json",{"schema":"human_eye_029_native_closeup_plan","camera":pin(output/"VISUAL.json"),
          "inputs":{"original_visual":row["visual"],"registration":row["registration"],"native_before":native_pin,
                    "ordinary_measure":pin(before_file),"original_cropped_png":pin(baseline_png)},
          "pose_basis":"028 target_angle basis and existing studio, second original registered marker as camera target",
          "proposed_orthographic_span_mm":1000*scale,
          "sampling_pixels_per_mm_native":config["size"]/(1000*scale),
          "original_angle_px_motion":[v.tolist() for v in initial_px],
          "expected_closeup_px_motion":close_px.tolist(),
          "projected_marks":projected_markers.tolist(),
          "original_crop_xyxy_of_equivalent_world_window":original_window.round(3).ravel().tolist(),
          "registered_mesh_points_inside_projection_not_visibility_proof":scopes,
          "context":"Same cheek transition domain. Lower eyelid visible in unchanged larger view; only context proven by actual final renders can be asserted.",
          "stop":"One fixed scale. Capture native PNG and ray evidence for the same before/preview states."})


def check_pair(payload, images=None, ordinary_payload=None):
    body=payload.get("body",payload)
    assert body["view_set"]=="closeup" and body["status"]=="preview_view"
    delivered=payload["images"]
    rows=list(delivered.values()) if isinstance(delivered,dict) else delivered
    assert [row["role"] for row in rows]==["closeup_before","closeup_preview"]
    frame=read(RUN/"closeup_preregister_001/FROZEN.json")
    config=read(verified(frame["camera"]))
    assert rows[0]["camera"]==rows[1]["camera"] and rows[0]["camera"]["scale"]==config["closeup"]["scale"]
    assert rows[0]["camera"]["crop"] is None
    source_pins=[]
    for state,row in zip(("before","preview"),rows,strict=True):
        assert row["preview_ref"]==body["preview_ref"]
        assert row["evaluated_geometry_sha256"]==body["base_geometry_sha256" if state=="before"
                                                       else "evaluated_geometry_sha256"]
        assert row["width"]==row["height"]==config["size"]
        assert row["native_full_render"]["width"]==row["width"] and row["native_full_render"]["height"]==row["height"]
        image=images/f"closeup_{state}.png" if images is not None else Path(row["file"]["path"])
        actual=pin(image)
        assert actual["sha256"]==row["sha256"] and actual["bytes"]==row["bytes"]
        with image.open("rb") as source:
            assert struct.unpack(">II",source.read(24)[16:24])==(row["width"],row["height"])
        source_pins.append(actual)
    sampling=body["closeup_sampling"]
    assert sampling["closeup_rerender"] is True and abs(sampling["optical_span_mm"]-16)<.000001
    for mark in sampling["marks"]:
        assert mark["before"]["native_source_ray"]=="same_open_triangle"
        assert mark["preview"]["native_source_ray"]=="same_open_triangle"
        for position in (mark["before"],mark["preview"]):
            assert np.allclose(projected(rows[0]["camera"],position["point_world"]),
                               position["full_xy"],atol=1e-8,rtol=0)
        xy=np.subtract(mark["preview"]["full_xy"],mark["before"]["full_xy"])
        assert np.allclose(xy,mark["motion_px"],atol=1e-9,rtol=0)
    smallest = next(mark for mark in sampling["marks"] if mark["triangle"]==config["closeup"]["center_triangle"])
    assert np.linalg.norm(smallest["motion_px"])>=2.0
    assert np.allclose(smallest["before"]["full_xy"],[config["size"]/2]*2,atol=.05,rtol=0)
    if ordinary_payload is not None:
        ordinary=ordinary_payload.get("body",ordinary_payload)
        assert ordinary["view_set"]=="complete"
        for key in ("preview_ref","base_geometry_sha256","evaluated_geometry_sha256","render_appearance_sha256",
                    "base_render_state_sha256","preview_render_state_sha256","camera_registration_sha256"):
            assert ordinary[key]==body[key], key
        other=ordinary_payload["images"]
        angle=other["target_angle_before"]["camera"] if isinstance(other,dict) else next(
            row["camera"] for row in other if row["role"]=="target_angle_before")
        assert np.array_equal(np.asarray(angle["world_camera"])[:3,:3],
                              np.asarray(rows[0]["camera"]["world_camera"])[:3,:3])
        for mark in sampling["marks"]:
            for position in (mark["before"],mark["preview"]):
                assert np.allclose(projected(angle,position["point_world"]),
                                   position["original_angle_full_xy"],atol=1e-8,rtol=0)
    return {"preview_ref":body["preview_ref"],"optical_sampling":sampling,"work":body["work"],
            "received_images":source_pins,"verified_against_same_preview_complete_view":ordinary_payload is not None,
            "limits":"Point projection and source rays measure where the shape moved, not whether the change is discernible."}


def png_without_annotations(path):
    data=path.read_bytes()
    assert data[:8]==b"\x89PNG\r\n\x1a\n"
    kept=[data[:8]]
    offset=8
    while offset<len(data):
        length,kind=struct.unpack_from(">I4s",data,offset)
        end=offset+length+12
        assert end<=len(data)
        if kind not in {b"tEXt",b"zTXt",b"iTXt",b"tIME"}:
            kept.append(data[offset:end])
        offset=end
    return b"".join(kept)


def audit_native(leaf):
    captures={name:read(leaf/(name+"_CLOSEUP.json")) for name in ("FIRST","REPEAT","SELECTED")}
    full_views={name:read(leaf/(name+"_COMPLETE_VIEW.json")) for name in ("FIRST","SELECTED")}
    pairs={name:check_pair(payload,ordinary_payload=full_views["SELECTED" if name=="SELECTED" else "FIRST"])
           for name,payload in captures.items()}
    first=pairs["FIRST"]
    work=first["work"]
    assert work["baseline_renders_this_request"]==work["preview_renders_this_request"]==1
    assert not work["image_reuses"]
    for name in ("REPEAT","SELECTED"):
        current=pairs[name]
        assert current["work"]["image_reuses"]==2
        assert not current["work"]["baseline_renders_this_request"] and not current["work"]["preview_renders_this_request"]
        assert [p["sha256"] for p in current["received_images"]]==[p["sha256"] for p in first["received_images"]]
    assert pairs["SELECTED"]["preview_ref"]!=first["preview_ref"]
    candidates=list(leaf.rglob("closeup_full.png"))
    assert len(candidates)==2
    source_workers={}
    for state,advertised in (("before",work["baseline_closeup_worker"]),("preview",work["worker"])):
        folder,= [file.parent for file in candidates if read(file.parent/"RENDER_RESULT.json")["pid"]==advertised["pid"]]
        result=read(folder/"RENDER_RESULT.json")
        request=read(folder/"RENDER_REQUEST.json")
        process=read(folder/"RENDER_PROCESS.json")
        source=folder/"closeup_full.png"
        row=captures["FIRST"]["images"]["closeup_"+state]
        assert process["exit_code"]==0 and process["profile_removed"] and process["reaped"]
        assert process["pid"]==result["pid"]!=request["source_gui_pid"]
        assert request["roles"]==["closeup"]
        snapshot=pin(Path(request["snapshot_path"]))
        assert {k:snapshot[k] for k in ("sha256","bytes")}==request["snapshot"]
        assert pin(source)["sha256"]==row["native_full_render"]["sha256"]
        clean=Path(row["file"]["path"])
        assert png_without_annotations(source)==clean.read_bytes()
        assert result["appearance_sha256"]==captures["FIRST"]["body"]["render_appearance_sha256"]
        assert result["geometry_sha256"]==row["evaluated_geometry_sha256"]
        source_workers[state]={"native_png":pin(source),"render_job":pin(folder/"RENDER_REQUEST.json"),
                               "render_result":pin(folder/"RENDER_RESULT.json"),"process":pin(folder/"RENDER_PROCESS.json"),
                               "snapshot":snapshot,"sanitized_native_identical":True}
    for name,row in pairs.items():
        clock=read(leaf/(name+"_CLOSEUP_REQUEST.json"))["clock"]
        row["ordinary_wire"]={**clock,"request_wall_ns":clock["received_ns"]-clock["start_ns"]}
    return {"status":"verified","source_workers":source_workers,"captures":pairs,
            "visual_context":"Same cheek with a nose-side landmark and cheek contour at the image edges. "
                             "Use the unchanged registered context views for the eyelid. "
                             "The small move remains visually subtle at native sampling."}


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--freeze",type=Path)
    parser.add_argument("--check",type=Path)
    parser.add_argument("--ordinary",type=Path)
    parser.add_argument("--images",type=Path)
    parser.add_argument("--report",type=Path)
    parser.add_argument("--native-lane",type=Path)
    args=parser.parse_args()
    if args.freeze:
        freeze(args.freeze)
    if args.check or args.native_lane:
        result=(audit_native(args.native_lane) if args.native_lane else
                check_pair(read(args.check),args.images,read(args.ordinary) if args.ordinary else None))
        if args.report:
            write(args.report,result)
        else:
            print(json.dumps(result,indent=2,ensure_ascii=False,allow_nan=False))
