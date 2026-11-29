"""The single additive 017 whole-scene inspection tool, over owned Blender's real queue."""
from __future__ import annotations

import argparse
from base64 import b64encode
from hashlib import sha256
import json
from pathlib import Path
import os
import socket
import sys
from time import perf_counter_ns, process_time_ns

import numpy as np
from PIL import Image


HERE = Path(__file__).resolve().parent
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-SCENE-FIND-LOCAL-PULL-017/scene")
NAME = "inspect_scene_shape"
SPEC = {
    "name": NAME,
    "description": "Inspect visible geometry over the whole principal object in current Blender, without a clean comparison asset. "
                   "Returns possible review regions, measured visible signs, coverage and obstruction. These are geometric suggestions; "
                   "design intent may explain the shapes. Pass an evidence_ref for the recorded source faces and an optional local image.",
    "inputSchema": {"type":"object","properties":{"evidence_ref":{"type":"string"},"include_image":{"type":"boolean"}},
                    "additionalProperties":False}
}


def pack(value):
    return json.dumps(value,ensure_ascii=False,allow_nan=False,separators=(",",":")).encode("utf8")


def load(path):
    return json.loads(path.read_bytes())


def save(path,value):
    with path.open("xb") as dest:
        dest.write(pack(value)+b"\n")


def pin(path):
    contents=path.read_bytes()
    return {"path":str(path),"bytes":len(contents),"sha256":sha256(contents).hexdigest()}


def send_owned(config, job):
    command="import runpy\nrunpy.run_path("+repr(str(HERE/"native_scan.py"))+",init_globals={'REQUEST':"+repr(str(job))+"})"
    request=pack({"type":"execute_code","params":{"code":command}})
    raw=bytearray()
    received=None
    t0=perf_counter_ns()
    deadline=t0+85_000_000_000
    (job.parent/"NATIVE_TX.bin").write_bytes(request)
    category="incomplete"
    try:
        with socket.create_connection((config["host"],config["port"]),timeout=2.0) as sock:
            sock.sendall(request)
            while received is None:
                left=(deadline-perf_counter_ns())/1e9
                if left<=0:
                    raise TimeoutError("owned_blender_scene_scan_original_deadline")
                sock.settimeout(left)
                batch=sock.recv(8192)
                if not batch:
                    raise EOFError("native_scene_exit_before_result")
                raw.extend(batch)
                if len(raw)>256*1024:
                    raise ValueError("native_scene_receipt_exceeds_budget")
                try:
                    received=json.loads(raw)
                except (json.JSONDecodeError,UnicodeDecodeError):
                    continue
        category=received.get("status")
        if category!="success":
            raise ValueError("actual_owned_scene_scan_refused")
    finally:
        (job.parent/"NATIVE_RX.bin").write_bytes(raw)
        save(job.parent/"NATIVE_CLOCK.json",{"begin_ns":t0,"end_ns":perf_counter_ns(),
                      "tx_bytes":len(request),"rx_bytes":len(raw),"status":category})
    packet=load(job.parent/"NATIVE.json")
    if packet["status"]=="observed_whole_subject" and packet["native_pid"]!=config["blender_pid"]:
        raise ValueError("current_owned_blender_process_changed")
    return packet


def representation(path, row, raw):
    wall,cpu=perf_counter_ns(),process_time_ns()
    source=path/"SURFACES.npz"
    ang=row["yaw"]
    with np.load(source,allow_pickle=False) as full:
        depth=full[f"depth_{ang}"]
        normals=full[f"normal_{ang}"]
        visible=full[f"visibility_{row['evidence_ref']}"]
    x0,y0,x1,y1=row["crop_window_xyxy"]
    unit=raw["registered_views"][str(ang)]["world_step_per_pixel"]
    depth=depth[y0:y1,x0:x1]
    normals=normals[y0:y1,x0:x1]
    src=np.full((*depth.shape,3),21,dtype=np.uint8)
    if visible.shape!=depth.shape or np.any((visible==0)!=~np.isfinite(depth)):
        raise ValueError("recorded_crop_visibility_and_raster_misaligned")
    view=raw["registered_views"][str(ang)]
    ambient=np.array(view["camera_back"])*.8+np.array([0.,0.,.6])
    radiance=np.clip(.48+.40*(normals @ ambient),.08,.97)
    grey=(255*radiance).astype(np.uint8)
    src[visible==1]=np.stack((grey,grey,grey),axis=-1)[visible==1]
    src[visible==2]=(147,104,44)
    # Pixel positions in the response refer to the original buffer, before 5x display sampling.
    img=Image.fromarray(src).resize((src.shape[1]*5,src.shape[0]*5),Image.Resampling.NEAREST)
    return img,{"wall_ns":perf_counter_ns()-wall,"process_cpu_ns":process_time_ns()-cpu,
                "projected_grid_window_xyxy":[x0,y0,x1,y1],"physical_pixel_step":unit,
                "source_mode":"current_subject_ray_cast_with_scene_visibility_no_material_or_background",
                "unavailable_pixel_display":"ocher marks occluded or unbound subject pixels",
                "image_expansion_nearest_factor":5}


def brief(result):
    if result["status"]!="observed_whole_subject":
        return result
    hits=result["verified_candidates"]
    choices=[{k:item[k] for k in ("evidence_ref","kind","yaw","position_height_fraction_from_bottom",
                       "representative_world","status","sign","amount_world","checks")} for item in hits]
    ordered=[]
    for kind in ("localized_outline_turn","local_recess_of_visible_surface"):
        primary=next((x for x in choices if x["kind"]==kind and x["yaw"] in (0,25,-25)),None)
        if primary is not None:
            ordered.append(primary)
    ordered.extend(x for x in choices if x not in ordered)
    return {"status":result["status"],"source_object":result["source_object"],"source_version_sha256":result["source_sha256"],
            "scope":result["scope"],"views":list(result["registered_views"]),
            "visible_scene_objects":result["observed_scene_object_count"],
            "sampled_scene_visibility":[{"yaw_deg":k,"subject_raster_hits":v["subject_raster_pixels"],
                  "sampled_scene_cells":v["probed_source_cells"],"blocked_scene_cells":v["blocked_cells"],
                  "facing_blockers":v["facing_blockers"]} for k,v in result["coverage"].items()],
            "candidates":ordered[:4],"additional_region_refs":[{k:x[k] for k in ("evidence_ref","kind","yaw",
                   "position_height_fraction_from_bottom","representative_world","sign","amount_world")} for x in ordered[4:]],
            "candidate_total":len(choices),"obstructed_unresolved":[{k:v for k,v in x.items() if k!="provisional_support"}
                                                               for x in result["visibility_unknown_regions"][:10]],
            "interpretation":"These observed local shapes are possible review points only. " \
                             "This inspection does not establish a design error or meaning for hidden geometry."}


class Session:
    def __init__(self,config):
        self.config=config
        self.snapshots={}

    def call(self,args,folder):
        if not isinstance(args,dict) or set(args)-{"evidence_ref","include_image"} \
                or ("include_image" in args and not isinstance(args["include_image"],bool)):
            raise ValueError("unexpected_scene_inspection_arguments")
        token=args.get("evidence_ref")
        images=[]
        if token is None:
            if args.get("include_image"):
                raise ValueError("request_an_evidence_ref_for_a_local_image")
            job=folder/"REQUEST.json"
            save(job,{"owned_blend":self.config["input_blend"],"owned_blender_pid":self.config["blender_pid"]})
            result=send_owned(self.config,job)
            for region in result.get("verified_candidates",[]):
                self.snapshots[region["evidence_ref"]]=(result,folder,region)
            return brief(result),images
        if not isinstance(token,str) or token not in self.snapshots:
            raise ValueError("evidence_ref_is_not_a_recorded_current_session_region")
        result,original,row=self.snapshots[token]
        out={"status":"observed_snapshot_evidence","source_object":result["source_object"],
             "source_version_sha256":result["source_sha256"],"observation_id":result["observation_id"],
             "snapshot_reference":"Frozen observation; invoke without a ref to read the current scene.",
             "view":result["registered_views"][str(row["yaw"])],"region":row}
        if args.get("include_image"):
            picture,receipt=representation(original,row,result)
            filename=folder/"LOCAL.png"
            picture.save(filename,optimize=False)
            info={"crop":pin(filename),"encode":receipt,"source_packet":pin(original/"SURFACES.npz")}
            save(folder/"LOCAL_READBACK.json",info)
            out["image"]={**receipt,"width":picture.width,"height":picture.height}
            images=[{"type":"image","mimeType":"image/png","data":b64encode(filename.read_bytes()).decode("ascii")}]
        return out,images


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--config",type=Path,required=True)
    config=load(cli.parse_args().config)
    root=Path(config["root"]).resolve(strict=True)
    if not root.is_relative_to(ROOT.resolve(strict=True)) or config.get("host")!="127.0.0.1" \
          or type(config.get("port")) is not int or not 1024<=config["port"]<=65535 \
          or type(config.get("blender_pid")) is not int or config["blender_pid"]<1:
        raise ValueError("only_owned_private_scene_detector")
    entry=root/str(os.getpid())
    entry.mkdir(exist_ok=False)
    save(entry/"INSTANCE.json",{"pid":os.getpid(),"tool":NAME,"blender_pid":config["blender_pid"]})
    seq=0
    state=Session(config)
    with (entry/"MCP_IN.bin").open("xb") as incoming,(entry/"MCP_OUT.bin").open("xb") as outgoing, \
         (entry/"WIRE.jsonl").open("xb") as clocks:
        for frame in sys.stdin.buffer:
            began=perf_counter_ns()
            if len(frame)>65536:
                raise ValueError("scene_detector_wire_frame_too_large")
            offset=incoming.tell()
            incoming.write(frame)
            incoming.flush()
            actual=json.loads(frame)
            method=actual["method"]
            request_id=actual.get("id")
            params=actual.get("params",{})
            if request_id is None:
                continue
            if method=="initialize":
                result={"protocolVersion":params["protocolVersion"],"capabilities":{"tools":{}},
                        "serverInfo":{"name":"private-scene-shape","version":"017"}}
            elif method=="tools/list":
                result={"tools":[SPEC]}
            elif method in {"resources/list","resources/templates/list"}:
                result={"resources":[]} if method=="resources/list" else {"resourceTemplates":[]}
            elif method=="ping":
                result={}
            elif method=="tools/call":
                seq+=1
                job=entry/f"{seq:03d}"
                job.mkdir()
                save(job/"MCP_REQUEST.json",actual)
                try:
                    if params["name"]!=NAME:
                        raise ValueError("unregistered_tool_name")
                    body,images=state.call(params.get("arguments",{}),job)
                    error=False
                except (OSError,ValueError,KeyError,EOFError,TypeError) as exception:
                    body={"status":"error","reason":str(exception)}
                    images=[]
                    error=True
                result={"content":[{"type":"text","text":pack(body).decode("utf8")},*images],"isError":error}
                save(job/"PUBLIC_RESULT.json",body)
            else:
                result=None
            wire={"jsonrpc":"2.0","id":request_id,
                  **({"error":{"code":-32601,"message":"Method not found"}} if result is None else {"result":result})}
            payload=pack(wire)+b"\n"
            out_offset=outgoing.tell()
            outgoing.write(payload)
            outgoing.flush()
            clocks.write(pack({"id":request_id,"method":method,"input_offset":offset,"input_bytes":len(frame),
                  "output_offset":out_offset,"output_bytes":len(payload),"received_ns":began,"before_reply_ns":perf_counter_ns()})+b"\n")
            clocks.flush()
            sys.stdout.buffer.write(payload)
            sys.stdout.buffer.flush()
    save(entry/"CLOSED.json",{"pid":os.getpid(),"calls":seq,"normal_eof":True})


if __name__=="__main__":
    main()
