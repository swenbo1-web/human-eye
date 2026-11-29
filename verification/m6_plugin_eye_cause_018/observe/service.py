"""Read-only eye observation on an isolated current Blender and approved reference."""
from __future__ import annotations

import argparse
from base64 import b64encode
from hashlib import sha256
import json
import os
from pathlib import Path
import socket
from statistics import median
import sys
from time import perf_counter_ns, process_time_ns

from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-CAUSE-018")
NAME = "observe_eye_region"
ATOMS = ("appearance", "lighting", "surface", "normals")
INTENTS = ("skin_surface", "final_appearance")
ROLES = {"appearance": ("current_current","reference_reference"),
         "lighting": ("current_reference","reference_current")}
CAPTURE_TIMEOUT_NS = 120_000_000_000


def pack(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf8")


def save(path, value):
    with path.open("xb") as target:
        target.write(pack(value)+b"\n")


def read(path):
    return json.loads(path.read_bytes())


def pin(path):
    raw = path.read_bytes()
    return {"path": str(path),"sha256": sha256(raw).hexdigest(),"bytes": len(raw)}


def spec(variant):
    properties = {
        "evidence": {"type":"string","enum":list(ATOMS),
                     "description":"Read one evidence section: current vs approved appearance, crossed lighting, visible matching surface, or face versus shading normals."},
        "evidence_ref": {"type":"string","description":"Expand a section from a recorded observation in this session."},
        "include_images": {"type":"boolean","description":"Include the section's actual same-camera eye crops when available."},
    }
    description = ("Inspect the registered eye region in the current Blender scene against the approved reference. "
                   "Read actual matched appearance, crossed lighting, visible surface or normals. "
                   "Only the first visible native surface can support a main-surface comparison. Use evidence_ref for detail.")
    if variant == "B":
        properties["intent"]={"type":"string","enum":list(INTENTS),
               "description":"Organize the same observations for deciding whether the main skin surface or the final appearance calls for adjustment."}
        description += " You may instead specify intent for a single organized observation covering the available evidence."
    return {"name":NAME,"description":description,"inputSchema":{
                "type":"object","properties":properties,"additionalProperties":False}}


def queue(config, job):
    code = f"import runpy\nrunpy.run_path({str(HERE/'native.py')!r},init_globals={{'REQUEST':{str(job)!r}}})"
    request = pack({"type":"execute_code","params":{"code":code}})
    (job.parent/"NATIVE_TX.bin").write_bytes(request)
    received=bytearray()
    reply=None
    start=perf_counter_ns()
    end=start+CAPTURE_TIMEOUT_NS
    try:
        with socket.create_connection((config["host"],config["port"]),timeout=2) as conn:
            conn.sendall(request)
            while reply is None:
                budget=(end-perf_counter_ns())/1e9
                if budget<=0:
                    raise TimeoutError("actual_native_observation_deadline")
                conn.settimeout(budget)
                block=conn.recv(65536)
                if not block:
                    raise EOFError("actual_native_observation_missing")
                received.extend(block)
                if len(received)>1_000_000:
                    raise ValueError("actual_native_observation_response_exceeds_bound")
                try:
                    reply=json.loads(received)
                except (json.JSONDecodeError,UnicodeDecodeError):
                    continue
    finally:
        (job.parent/"NATIVE_RX.bin").write_bytes(received)
        save(job.parent/"NATIVE_CLOCK.json",{"begin_ns":start,"end_ns":perf_counter_ns(),
              "request_bytes":len(request),"reply_bytes":len(received)})
    if reply.get("status")!="success":
        raise RuntimeError("actual_registered_blender_observation_failed")
    result=read(job.parent/"NATIVE.json")
    if result["pid"]!=config["blender_pid"] or not result["read_case_owned"] or not result["current_scene_restored"]:
        raise RuntimeError("current_private_blender_identity_changed")
    return result


def crop_window(pixels, resolution):
    pad=40
    xs, ys = zip(*pixels)
    out=[max(0,min(xs)-pad),max(0,min(ys)-pad),min(resolution[0],max(xs)+pad+1),min(resolution[1],max(ys)+pad+1)]
    if out[2]-out[0]>288 or out[3]-out[1]>288:
        raise ValueError("registered_eye_crop_exceeds_fixed_ocular_budget")
    return out


def luminance(sample):
    r,g,b=sample
    return (.2126*r+.7152*g+.0722*b)/255.0


def image_section(native, folder, atom, registration, pairs):
    window=crop_window(registration["pixels"],registration["camera"]["resolution"])
    frames=[]
    imgs=[]
    image_cost=[]
    for role in ROLES[atom]:
        if role not in native["frames"]:
            continue
        started,cpu=perf_counter_ns(),process_time_ns()
        record=native["frames"][role]
        whole=folder/record["file"]
        path=folder/f"CROP_{role.upper()}.png"
        with Image.open(whole) as raw:
            rgb=raw.convert("RGB")
            assert list(rgb.size)==registration["camera"]["resolution"]
            region=rgb.crop(tuple(window))
            region.info.clear()
            values=[luminance(rgb.getpixel(tuple(s["pixel"]))) for s in pairs]
        with path.open("xb") as out:
            region.save(out,format="PNG",compress_level=3)
        frames.append({"surface":record["geometry"],"lighting":record["lighting"],"crop_xyxy":window,
                       "paired_visible_pixels":len(values),"median_display_luma_0_to_1":median(values) if values else None,
                       "min_max_display_luma_0_to_1":[min(values),max(values)] if values else None})
        image_cost.append({"source":pin(whole),"crop":pin(path),"encode_ns":perf_counter_ns()-started,
                           "encode_cpu_ns":process_time_ns()-cpu})
        imgs.append(path)
    return {"frames":frames,
            "meaning":"Display luminance samples use only pixels where both registered first-hit main surfaces are visible.",
            "approved_reference_withheld":native["approved_reference_image_withheld_for_visibility"]},imgs,image_cost


def numerical_section(atom, rows):
    comparable = [r for r in rows if r["status"]=="paired_visible_main_surface"]
    reasons={}
    for row in rows:
        if row["status"]!="paired_visible_main_surface":
            reason=row["reason"]
            reasons[reason]=reasons.get(reason,0)+1
    common={"sampled_registered_pixels":len(rows),"paired_visible_main_surface_pixels":len(comparable),
            "unknown_counts_by_reason":reasons}
    if atom=="surface":
        depths=[r["current_minus_reference_view_depth_m"] for r in comparable]
        return {**common,"depth_positive_direction":"Current surface farther from the registered camera.",
                "median_current_minus_reference_view_depth_m":median(depths) if depths else None,
                "min_max_current_minus_reference_view_depth_m":[min(depths),max(depths)] if depths else None,
                "native_corner_matched_pixels":sum(r["same_native_triangle_corners"] for r in comparable)}
    same=[r["authored_corner_normal_values_differ"] for r in comparable
          if r["authored_corner_normal_values_differ"] is not None]
    geo=[r["geometric_face_angle_difference_deg"] for r in comparable]
    shaded=[r["shading_angle_difference_deg"] for r in comparable]
    residual=[r["shading_minus_geometry_vector_delta_norm"] for r in comparable]
    return {**common,"same_native_corner_authored_checks":len(same),"pixels_with_different_authored_corner_values":sum(same),
            "median_face_orientation_angle_delta_deg":median(geo) if geo else None,
            "max_face_orientation_angle_delta_deg":max(geo) if geo else None,
            "median_evaluated_shading_angle_delta_deg":median(shaded) if shaded else None,
            "max_evaluated_shading_angle_delta_deg":max(shaded) if shaded else None,
            "median_shading_minus_face_vector_delta":median(residual) if residual else None,
            "meaning":"A shading difference may accompany geometry. Authored corner value comparisons are available only for the same native corners."}


def image_content(paths):
    return [{"type":"image","mimeType":"image/png","data":b64encode(path.read_bytes()).decode("ascii")} for path in paths]


def details_for(atom, all_rows):
    if atom in ROLES:
        return None
    paired=[]
    for row in all_rows:
        if row["status"]!="paired_visible_main_surface":
            paired.append(row)
        elif atom=="surface":
            keep=("pixel","status","current_minus_reference_view_depth_m","same_native_triangle_corners")
            source_fields=("source_triangle","source_polygon","source_vertices","source_corner_loops","barycentric","point_world","depth_world")
            joined={k:row[k] for k in keep}
            joined.update({side:{k:row[side][k] for k in source_fields} for side in ("current","reference")})
            paired.append(joined)
        else:
            keep=("pixel","status","same_native_triangle_corners","authored_corner_normal_values_differ",
                  "geometric_face_angle_difference_deg","shading_angle_difference_deg","shading_minus_geometry_vector_delta_norm")
            joined={k:row[k] for k in keep}
            source_fields=("source_triangle","source_polygon","source_corner_loops","geometric_normal_world",
                           "interpolated_shading_normal_world","shading_vs_face_angle_deg")
            joined.update({side:{k:row[side][k] for k in source_fields} for side in ("current","reference")})
            paired.append(joined)
    return paired


class Session:
    def __init__(self,config):
        self.config=config
        self.archived={}

    def capture(self,requested,folder):
        job=folder/"COMMAND.json"
        config=self.config
        save(job,{**{k:config[k] for k in ("input_blend","reference_blend","registration","blender_pid")},"atoms":list(requested)})
        native=queue(config,job)
        registration=config["registration"]
        rows=native["native_witnesses"]
        visible=[row for row in rows if row["status"]=="paired_visible_main_surface"]
        settings={}
        for atom in requested:
            start=perf_counter_ns()
            if atom in ROLES:
                public,images,timing=image_section(native,folder,atom,registration,visible)
            else:
                public=numerical_section(atom,rows)
                images,timing=[],[]
            token="eye-"+sha256(f"{os.getpid()}:{folder.name}:{atom}:{start}".encode()).hexdigest()[:24]
            entry={"evidence":atom,"evidence_ref":token,"facts":public}
            self.archived[token]=(entry,images,details_for(atom,rows))
            settings[atom]=(entry,images,timing)
        save(folder/"MEASURED_PROCESSING.json",{"new_capture":True,"native_render_count":native["render_count"],
             "postprocess_by_atom":{a:setting[-1] for a,setting in settings.items()}})
        return settings

    def call(self,args,folder):
        allowed={"evidence","evidence_ref","include_images"}
        if self.config["variant"]=="B":
            allowed.add("intent")
        if not isinstance(args,dict) or set(args)-allowed:
            raise ValueError("unexpected_eye_observation_arguments")
        if "include_images" in args and type(args["include_images"]) is not bool:
            raise ValueError("include_images_must_be_boolean")
        purpose=args.get("intent")
        atom=args.get("evidence")
        token=args.get("evidence_ref")
        if sum(k in args for k in ("intent","evidence","evidence_ref"))>1:
            raise ValueError("specify_one_evidence_section_purpose_or_reference")
        if "evidence_ref" in args:
            if not isinstance(token,str) or token not in self.archived:
                raise ValueError("unknown_eye_evidence_reference_in_this_session")
            body,images,rows=self.archived[token]
            save(folder/"MEASURED_PROCESSING.json",{"new_capture":False,"reused":token,"native_render_count":0})
            return {"status":"snapshot_detail",**body,"visible_source_samples":rows},image_content(images if args.get("include_images",False) else [])
        if "intent" in args and purpose not in INTENTS:
            raise ValueError("declare_supported_eye_review_intent")
        if "evidence" in args and atom not in ATOMS:
            raise ValueError("declare_supported_eye_observation_section")
        if purpose:
            order=("surface","normals","appearance","lighting") if purpose=="skin_surface" else ("appearance","lighting","surface","normals")
            settings=self.capture(order,folder)
            sections=[settings[name][0] for name in order]
            images=[img for name in order for img in settings[name][1]]
            facts=settings["surface"][0]["facts"]
            limitations=["Only registered, verified visible paired main-surface samples support a geometry comparison."]
            if facts["paired_visible_main_surface_pixels"]<facts["sampled_registered_pixels"]:
                limitations.append("Some registered pixels do not establish a comparable main surface.")
            return {"status":"organized_observation","intent":purpose,"sections":sections,
                    "limits":limitations,
                    "reading":"Use current versus approved shape and normal records for the skin decision. Use the same-camera appearance and crossed lights to judge the final image. The observations do not establish artistic preference."},image_content(images if args.get("include_images",True) else [])
        atom=atom or "appearance"
        settings=self.capture((atom,),folder)
        body,images,_=settings[atom]
        return {"status":"observation",**body},image_content(images if args.get("include_images",True) else [])


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--config",type=Path,required=True)
    config=read(cli.parse_args().config)
    root=Path(config["root"]).resolve(strict=True)
    if (not root.is_relative_to(ROOT.resolve(strict=True)) or config["host"]!="127.0.0.1" or
            type(config["port"]) is not int or not 1024<=config["port"]<=65535 or
            type(config["blender_pid"]) is not int or config["blender_pid"]<1 or config["variant"] not in ("A","B")):
        raise ValueError("read_only_owned_blender_configuration_required")
    for key in ("input_blend","reference_blend"):
        if not Path(config[key]).resolve(strict=True).is_relative_to(ROOT.resolve(strict=True)):
            raise ValueError("observation_asset_outside_owned_batch")
    folder=root/str(os.getpid())
    folder.mkdir()
    save(folder/"INSTANCE.json",{"pid":os.getpid(),"native_pid":config["blender_pid"],"variant":config["variant"]})
    state=Session(config)
    seq=0
    with (folder/"MCP_IN.bin").open("xb") as inc,(folder/"MCP_OUT.bin").open("xb") as out,(folder/"WIRE.jsonl").open("xb") as wire:
        for frame in sys.stdin.buffer:
            began=perf_counter_ns()
            input_offset=inc.tell()
            inc.write(frame)
            inc.flush()
            req=json.loads(frame)
            method,ident,args=req["method"],req.get("id"),req.get("params",{})
            if ident is None:
                continue
            if method=="initialize":
                result={"protocolVersion":args["protocolVersion"],"capabilities":{"tools":{}},
                        "serverInfo":{"name":"owned-eye-evidence","version":"018"}}
            elif method=="tools/list":
                result={"tools":[spec(config["variant"])]}
            elif method in {"resources/list","resources/templates/list","prompts/list"}:
                key={"resources/list":"resources","resources/templates/list":"resourceTemplates","prompts/list":"prompts"}[method]
                result={key:[]}
            elif method=="ping":
                result={}
            elif method=="tools/call":
                seq+=1
                call=folder/f"{seq:03d}"
                call.mkdir()
                save(call/"MCP_REQUEST.json",req)
                try:
                    if args["name"]!=NAME:
                        raise ValueError("tool_not_registered_in_this_session")
                    body,imgs=state.call(args.get("arguments",{}),call)
                    failure=False
                except (ValueError,OSError,RuntimeError,EOFError,KeyError,AssertionError) as error:
                    detail=str(error)
                    save(call/"ERROR.json",{"type":type(error).__name__,"detail":detail})
                    reason=detail if detail and all(word.isalpha() or word=="_" for word in detail) else "registered_observation_failed"
                    body={"status":"observation_unavailable","reason":reason}
                    imgs=[]
                    failure=True
                save(call/"PUBLIC_RESULT.json",body)
                result={"content":[{"type":"text","text":pack(body).decode("utf8")},*imgs],"isError":failure}
            else:
                result=None
            response={"jsonrpc":"2.0","id":ident,**({"result":result} if result is not None else
                      {"error":{"code":-32601,"message":"Method not found"}})}
            payload=pack(response)+b"\n"
            offset=out.tell()
            out.write(payload)
            out.flush()
            wire.write(pack({"id":ident,"method":method,"input_offset":input_offset,"input_bytes":len(frame),
                "output_offset":offset,"output_bytes":len(payload),"received_ns":began,"before_reply_ns":perf_counter_ns()})+b"\n")
            wire.flush()
            sys.stdout.buffer.write(payload)
            sys.stdout.buffer.flush()
    save(folder/"CLOSED.json",{"pid":os.getpid(),"calls":seq,"normal_eof":True})


if __name__=="__main__":
    main()
