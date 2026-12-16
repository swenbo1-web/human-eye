"""Private, single-request M4 owner entry for an already-open Blender.

The operator chooses the release, current file, port and a new output directory.
A client supplies only one continuous image coordinate on stdin. The ordinary
observation tool performs both calls. No path or evidence token comes from
stdin. Do not use this process as a shared file service.
"""
import argparse
import base64
import hashlib
import json
import math
from pathlib import Path
import sys
import time
import uuid

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
RELEASE = HERE / "BINDING.json"


def need(value, reason):
    if not value:
        raise ValueError(reason)


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def canonical(value):
    return json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":")).encode("ascii")


def pin(path):
    raw = path.read_bytes()
    return {"path":str(path), "bytes":len(raw), "sha256":digest(raw)}


def verified(item):
    p = Path(item["path"])
    need(p.is_absolute() and pin(p) == item, "owner_file_changed")
    return p


def read(item):
    return json.loads(verified(item).read_bytes())


def put(path, obj):
    with path.open("xb") as stream:
        stream.write(canonical(obj))
    return pin(path)


def unique(pairs):
    value = dict(pairs)
    need(len(value) == len(pairs), "duplicate_key")
    return value


def coordinate(data, size):
    need(0 < len(data) <= 4096, "coordinate_only")
    value = json.loads(data.decode("utf8"), object_pairs_hook=unique)
    need(type(value) is dict and set(value) == {"origin_xy_px"}, "coordinate_only")
    xy = value["origin_xy_px"]
    need(type(xy) is list and len(xy) == 2 and all(
        type(v) in (float, int) and 0 <= v < bound and math.isfinite(v)
        for v,bound in zip(xy,size)), "invalid_coordinate")
    return xy


def check_binding(expected):
    need(pin(RELEASE)["sha256"] == expected, "wrong_release")
    spec = json.loads(RELEASE.read_bytes())
    need(verified(spec["reader"]) == Path(__file__).resolve(), "reader_changed")
    install = read(spec["installation"])
    site = Path(install["installation"]).resolve()
    verified(install["wheel"])
    need(site.is_dir() and len(install["members"]) == install["installed"], "wrong_runtime")
    for row in install["members"]:
        p = (site / row["path"]).resolve()
        need(p.is_relative_to(site) and pin(p)["sha256"] == row["sha256"], "runtime_drift")
    verified(spec["pair"])
    verified(spec["registration"])
    request = read(spec["contract"])["request"]
    return spec, site, install, request


def open_channel(spec, site, install, request, current, port, root):
    sys.path.insert(0, str(site))
    from human_eye_plugin import registered_strip_live as live
    from human_eye_plugin.registered_strip import ReferenceIntent
    from human_eye_plugin.production_server import construct_live_service
    from human_eye_plugin.runtime_identity import runtime_identity
    need(Path(live.__file__).resolve() == site/"human_eye_plugin"/"registered_strip_live.py",
         "wrong_runtime")
    identity = runtime_identity()
    need(identity["source_sha256"] == install["source_sha256"]
         and identity["distribution_version"] == install["version"], "wrong_runtime_identity")
    current_pin = pin(current)
    source = spec["current"]
    need(current_pin["sha256"] == source["sha256"] and current_pin["bytes"] == source["bytes"],
         "wrong_live_copy")
    config = root / "OWNER.json"
    put(config, dict(schema_version="1.0", enabled=True, project_root=str(site),
                     state_file="state.json",audit_file="trace.jsonl",request_budget_s=15.,
                     blender=dict(host="127.0.0.1",port=port,timeout_s=12.)))
    pair = spec["pair"]["sha256"]
    intent = ReferenceIntent(pair,spec["object_name"],"same_index_from_owned_copy")
    channel = live.RegisteredStripSession(spec["registration"],pair_sha256=pair, intent=intent,
                                          request=request, current_file=current)
    return construct_live_service(config), channel, current_pin


def invoke(server, root, index, args):
    start = time.perf_counter_ns()
    tx = dict(jsonrpc="2.0", id=index, method="tools/call",
              params=dict(name="human_eye_scene_observe", arguments=args))
    answer = server.handle_jsonrpc_message(tx)
    stop = time.perf_counter_ns()
    need(answer["id"] == index and "result" in answer, "missing_reply")
    response = answer["result"]
    blocks = response["content"]
    need(blocks[0]["type"] == "text", "missing_text")
    body = json.loads(blocks[0]["text"])
    images = []
    for item in blocks[1:]:
        need(item["type"]=="image" and item["mimeType"]=="image/png","invalid_image_block")
        data = base64.b64decode(item["data"],validate=True)
        images.append(dict(bytes=len(data),sha256=digest(data)))
    # Archive text exactly, bind the image to its existing private immutable file.
    put(root/("RPC_%02d.json"%index),dict(tx=tx,text=blocks[0]["text"],isError=response["isError"],
            images=images, canonical_reply_sha256=digest(canonical(answer)),elapsed_ns=stop-start))
    need(not response["isError"], body.get("error","tool_rejected"))
    need(body["read_only"] and body["geometry_edit_authorized"] is False and
         body["execution_authority"] is False and body["writes"]==0, "unexpected_authority")
    return body,images,stop-start


def measure(spec, site, install, request, current, port, root, xy):
    svc, channel, live_copy = open_channel(spec, site, install, request, current, port, root)
    from human_eye_plugin.live_spatial_mcp import LiveSpatialMCPServer
    session = "m4owner-" + uuid.uuid4().hex
    try:
        server = LiveSpatialMCPServer(svc,session,registered_strip=channel)
        photo, images, t_photo = invoke(server,root,1,
                                      dict(include_image=True,query=dict(mode="reference_strip")))
        front = spec["front"]
        need(images==[dict(bytes=front["bytes"],sha256=front["sha256"])]
             and photo["image_sha256"]==front["sha256"] and photo["new_render"] is False
             and photo["size_px"]==spec["resolution"],"wrong_photo")
        body, images, t_query = invoke(server,root,2,
            dict(include_image=False,query=dict(mode="reference_strip",photo_ref=photo["photo_ref"],
                                                origin_xy_px=xy)))
        need(images==[] and body["origin_xy_px"]==xy and body["photo_ref"]==photo["photo_ref"],
             "incorrect_public_binding")
        need("evidence_ref" in body, "unavailable_strip")
        begin = time.perf_counter_ns()
        result = channel.handoff(body["evidence_ref"],session_id=session,origin_xy_px=xy)
        stop = time.perf_counter_ns()
        observation = result.pop("observation")
        need(digest(canonical(observation))==body["evidence_sha256"]==result["evidence_sha256"]
             and digest(canonical(result["binding"]))==result["binding_sha256"]
             and observation["case"]==spec["case"] and observation["evidence"]["pair"]==spec["pair"]
             and observation["evidence"]["registration"]==spec["registration"]
             and observation["request"]==dict(request,origin_xy_px=xy)
             and observation["anchor"]==body["anchor"] and observation["writes"]==0
             and observation["geometry_edit_authorized"] is False
             and body["segments"]==[{k:v for k,v in r.items() if k not in (
                 "pieces","correspondence","visibility")} for r in observation["segments"]],
             "evidence_binding_mismatch")
        need(pin(current)==live_copy and not (root/"state.json").exists(),"unexpected_change")
        return observation,dict(result, source=live_copy, host_port=port, registered_photo=front,
            elapsed_ns=dict(photo=t_photo, observation=t_query, handoff=stop-begin),
            selection=xy, observed_segments=body["observed_segments"],tool_calls=2,
            request_mode="in_process_live_spatial_mcp",new_render=False, session=session,
            rpc=[pin(root/("RPC_%02d.json"%n)) for n in (1,2)])
    finally:
        channel.close()
        svc.host.close()


def main():
    need(sys.flags.isolated and sys.dont_write_bytecode, "isolated_python_required")
    parser=argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--binding-sha256",required=True)
    parser.add_argument("--current-file",required=True,type=Path)
    parser.add_argument("--port",required=True,type=int)
    parser.add_argument("--out",required=True,type=Path)
    args=parser.parse_args()
    started = time.perf_counter()
    need(1<=args.port<=65535 and args.current_file.is_absolute() and args.out.is_absolute(),
         "trusted_launch_arguments")
    spec,site,install,request=check_binding(args.binding_sha256)
    xy=coordinate(sys.stdin.buffer.read(4097),spec["resolution"])
    current=args.current_file.resolve(strict=True)
    need(current.suffix.lower()==".blend" and 0<current.stat().st_size<=64_000_000,
         "invalid_current_file")
    out=args.out.resolve()
    out.mkdir(exist_ok=False)
    try:
        obs,live=measure(spec,site,install,request,current,args.port,out,xy)
        check_binding(args.binding_sha256)
        live_pin=put(out/"LIVE.json",live)
        path=put(out/"OBSERVATION.json",obs)
        need(path["sha256"]==live["evidence_sha256"],"serialized_evidence_changed")
        seal=put(out/"SEAL.json",dict(schema="m4.reference_strip.seal.v1",case=spec["case"],
           observation=path,**obs["evidence"],contract=spec["contract"],method=pin(RELEASE),
           read_only=True,geometry_edit_authorized=False,writes=0,observe_seconds=live["elapsed_ns"]["observation"]/1e9))
        print(json.dumps(dict(seal=seal,live=live_pin,observation=path,elapsed_s=time.perf_counter()-started,
                              observed_segments=live["observed_segments"],writes=0,geometry_edit_authorized=False)))
    except Exception as error:
        put(out/"REJECTED.json",dict(reason=str(error)[:180],writes=0,geometry_edit_authorized=False))
        raise


if __name__=="__main__":
    try:
        main()
    except Exception as exc:
        print(json.dumps(dict(rejected=str(exc)[:180],writes=0,geometry_edit_authorized=False)), file=sys.stderr)
        raise SystemExit(1)
