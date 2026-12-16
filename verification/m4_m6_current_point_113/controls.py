"""Public stdio boundary checks against an owned private Blender replica."""
import base64
import json
from pathlib import Path
import runpy
import sys

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1]/"m4_m6_registered_strip_live_112"))
from harness import blender, data, need, put, read, verified
from stdio import digest, endpoint

MODE = "current_surface_focus"
INVALID = "current_focus_invalid_request"
EXPIRED = "registered_strip_photo_expired"
STALE = "registered_strip_source_unavailable"


def serve(root):
    plan = data(root/"LAUNCH.json")
    spec = read(plan["binding"])
    ops = runpy.run_path(str(verified(spec["reader"])))
    parts = ops["check_binding"](plan["binding"]["sha256"])
    service, channel = ops["open_channel"](parts, verified(plan["current"]), plan["port"], root)
    from human_eye_plugin.live_spatial_mcp import run_stdio_mcp_server
    enabled = data(root/"STDIO.json")["enabled"]
    run_stdio_mcp_server(service, **({"current_surface_focus": channel} if enabled else {}))
    put(root/"MCP_EOF.json", dict(host_closed=not service.host.is_alive, enabled=enabled))


def photo():
    return dict(include_image=True, query=dict(mode=MODE))


def query(ref, box):
    return dict(include_image=False, query=dict(mode=MODE, photo_ref=ref, region_xyxy_px=box))


def connection(root, plan, port, enabled):
    root.mkdir()
    put(root/"LAUNCH.json", dict(binding=plan["binding"], current=plan["current"], port=port))
    record = read(read(plan["binding"])["registration"])
    return endpoint(root, plan, port, enabled, launcher=HERE, expected=record["files"]["views"]["front"])


def recheck(root):
    closed = data(root/"MCP_CLOSED.json")
    need(closed["returncode"] == 0 and closed["stdout_eof"] and not closed["forced"]
         and data(root/"MCP_EOF.json")["host_closed"], "stdio_abnormal_exit")
    rows = closed["replies"]
    for row in rows:
        folder = root/"rpc"/("%03d" % row["id"])
        tx, rx = ((folder/key).read_bytes() for key in ("TX.bin", "RX.bin"))
        if "inline_image" in row:
            base = base64.b64encode(verified(row["inline_image"]).read_bytes())
            rx = rx.replace(b"<BASE64_OF_PINNED_IMAGE>", base)
        need(len(tx) == row["tx_bytes"] and digest(tx) == row["tx_sha256"]
             and len(rx) == row["rx_bytes"] and digest(rx) == row["rx_sha256"]
             and json.loads(tx)["id"] == json.loads(rx)["id"] == row["id"], "mcp_changed")
    return dict(rpc=len(rows), calls=sum("error" in r for r in rows),
                delivered_images=sum("inline_image" in r for r in rows),
                refused=[r["label"] for r in rows if r.get("error")],
                tx=sum(r["tx_bytes"] for r in rows), rx=sum(r["rx_bytes"] for r in rows))


def handshake(send, enabled):
    send("initialize", method="initialize")
    tools = send("catalog", method="tools/list")["tools"]
    tool, = (x for x in tools if x["name"] == "human_eye_scene_observe")
    need((MODE in json.dumps(tool)) == enabled, "wrong_mode_visibility")
    names = [t["name"] for t in tools]
    if enabled:
        need(names == ["human_eye_scene_observe"], "expected_registered_only")
        query = tool["inputSchema"]["properties"]["query"]
        need(query["properties"]["mode"]["const"] == MODE, "unexpected_schema")
    else:
        need("human_eye_transform" in names, "changed_default")
    return names


def run(plan, root):
    box = plan["region"]
    with blender(plan, root) as (port, change):
        with connection(root/"default", plan, port, False) as send:
            handshake(send, False)
            send("unconfigured", photo(), refusal="query.mode")
        with connection(root/"enabled", plan, port, True) as send:
            handshake(send, True)
            reason = "current_focus_registered_observation_only"
            for name in ("human_eye_transform", "human_eye_connection_status",
                         "human_eye_surface_nearest", "human_eye_scene_observe"):
                send("blocked_"+name, {}, refusal=reason, tool_name=name)
            send("blocked_native", dict(query=dict(mode="native_appearance")), refusal=reason)
            need(not (root/"tcp"/"001"/"REQUEST.json").exists(), "unexpected_dispatch")
            ref = send("issue", photo())["photo_ref"]
            test = query(ref, box)
            a = send("observed", test)
            need(a["point"]["role"] == "primary" and a["status"] == "observed", "missing_point")
            send("other_session", dict(test, session_id="other"), refusal=EXPIRED)
            send("corrupt", query("focus-photo:"+"0"*32, box), refusal=EXPIRED)
            send("path", dict(test, path="injected"), refusal=INVALID)
            send("seed", dict(test, query=dict(test["query"], pixel=[42, 86])), refusal=INVALID)
            send("reference", dict(test, reference="other"), refusal=INVALID)
            send("boolean", query(ref, [True, 1, 2, 3]), refusal=INVALID)
            send("past_edge", query(ref, [1, 2, 1e6, 1e6]), refusal=INVALID)
            recovered = send("bad_input_recovery", test)
            need(recovered["point"] == a["point"] and recovered["evidence_ref"] != a["evidence_ref"],
                 "recovery_changed_point")
            change("reopen")
            send("same_path_new_document", test, refusal=EXPIRED)
            for method in ["foreground", "mesh", "camera"]:
                fresh = query(send("before_"+method, photo())["photo_ref"], box)
                change(method)
                send(method, fresh, refusal=STALE)
                change("reopen")
                send("expired_after_"+method, fresh, refusal=EXPIRED)
            ref = send("restored", photo())["photo_ref"]
            need(send("fresh", query(ref, box))["point"] == a["point"], "restored_changed_point")
        with connection(root/"replacement", plan, port, True) as send:
            handshake(send, True)
            send("process_changed", query(ref, box), refusal=EXPIRED)
            new = send("new_session", photo())["photo_ref"]
            new_result = send("new_point", query(new, box))
            need(new != ref and new_result["point"] == a["point"], "wrong_new_session")
    results = {k: recheck(root/k) for k in ("default", "enabled", "replacement")}
    verified(plan["current"])
    stats = dict(clients=results, host_requests=data(root/"WIRE.json")["checked"],
                 calls=sum(row["calls"] for row in results.values()),
                 refusals=sum(len(row["refused"]) for row in results.values()),
                 blender_exit=data(root/"CLOSED.json")["returncode"], geometry_changes_saved=0)
    put(root/"RESULT.json", stats)
    print(json.dumps(stats))


if __name__ == "__main__":
    if sys.argv[1] == "serve":
        serve(Path(sys.argv[2]))
    else:
        run(data(Path(sys.argv[1])), Path(sys.argv[2]).resolve())
