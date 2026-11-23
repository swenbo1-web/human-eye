"""Read the actual product geometry and call the ordinary e800 preview service."""
import argparse
from pathlib import Path
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
from driver import (PRIVATE,RUNTIME,REFERENCE,MOVER,artifact,fresh,read,verify_setup,owned,counters)


def preview(tag,points):
    root=PRIVATE/tag
    root.mkdir()
    setup=verify_setup()
    live=read(PRIVATE/"capture/LIVE_SOURCE.json")
    by_name={o["name"]:o for o in live["objects"]}
    ids={name:by_name[name]["object_id"] for name in (MOVER,REFERENCE)}
    goal=read(points)
    if goal.get("cycle_id")!=setup["cycle_id"]:
        raise ValueError("same-task preview plan required")
    native=None
    result={}
    started=time.perf_counter()
    try:
        native,result["host_start_wall_s"]=owned(setup,root/"native")
        config=root/"CONFIG.json"
        fresh(config,dict(schema_version="1.0",enabled=True,observe_on_prompt=False,
            project_root=str(RUNTIME),state_file=str(root/"STATE.json"),audit_file=str(root/"AUDIT.jsonl"),
            request_budget_s=30.,blender=dict(host=native.host,port=native.port,timeout_s=30.)))
        sys.path.insert(0,str(RUNTIME))
        from human_eye_plugin.live_service import LiveSpatialService
        from human_eye_plugin.runtime_identity import runtime_identity
        service=LiveSpatialService(str(config),production_mode=True)
        result["runtime_identity"]=runtime_identity(mode="live")
        try:
            mark=time.perf_counter()
            with service.host.observation_transaction():
                ordinary=service.host.capture_scene()
            result["ordinary_capture_wall_s"]=time.perf_counter()-mark
            result["ordinary_full_capture"]=fresh(root/"ORDINARY_CAPTURE.json",ordinary)
            captured={o["object_id"]:o for o in ordinary["meshes"]}
            if len(captured)!=28:
                raise ValueError("ordinary read must capture all 28 objects")
            for name,o in by_name.items():
                m=captured.get(o["object_id"])
                actual=o["evaluated"]
                if m is None or m["vertices"]!=actual["vertices_world_m"] or m["faces"]!=actual["triangles"]:
                    raise ValueError("normal product scene differs from independent evaluated source: "+name)
            result["geometry_binding"]="28/28 original source IDs, world vertices, triangles in the same order"
            out={}
            for name,row in goal["preview_points"].items():
                action=dict(focal_id=ids[MOVER],reference_id=ids[REFERENCE],translation=[*map(float,row),0.])
                begin,cpu=time.perf_counter(),time.process_time()
                try:
                    raw=service.preview_action("m6-025-"+name,action,include_image=False)
                    routing=raw.get("routing") or {}
                    summary=dict(status=raw.get("status"),allow_action=raw.get("allow_action"),
                        execution_scope=routing.get("execution_scope"),reason_codes=raw.get("reason_codes",routing.get("reason_codes")),
                        preview_only=raw.get("preview_only"),measurement_valid=routing.get("measurement_valid"))
                except Exception as exc:
                    raw={"exception":repr(exc)}
                    summary={"status":"exception","error":repr(exc)}
                wall=time.perf_counter()-begin
                receipt=fresh(root/(name+".json"),dict(action=action,response=raw,summary=summary,
                    preview_wall_s=wall,preview_CPU_s=time.process_time()-cpu,formal_action_sent=False))
                out[name]=dict(receipt=receipt,summary=summary,wall_s=wall)
            result["preview"]=out
        finally:
            closer=getattr(service,"close",None) or service.host.close
            closer()
    except Exception as exc:
        result["error"]=repr(exc)
    finally:
        if native is not None:
            result["Blender_peak"]=counters(native.process.pid)
            result["native_close"]=native.close()
        result["wall_s"]=time.perf_counter()-started
        print(fresh(root/"PREVIEW.json",result))
    return 1 if "error" in result else 0


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("points",type=Path)
    parser.add_argument("--tag",default="preview")
    opt=parser.parse_args()
    raise SystemExit(preview(opt.tag,opt.points))
