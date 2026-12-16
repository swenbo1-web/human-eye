"""Read-only audit of the in-process M6 kit, separate from stdio evidence."""
from base64 import b64encode
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_acceptance import (as_bytes, check_evidence, check_seal, digest, fetch,
                              read, require, unpack, verify_host)


def audit_kit(root, mode):
    require(mode in ("primary", "profile"), "expected_mode")
    result = read(root/"RESULT.json")
    empty = result.get("expect_empty") is True
    n = 0 if empty else (2 if mode == "primary" else 10)
    host_calls = 4 if empty else 5+n
    plan = read(root/"PLAN.json")
    workspace = root/"workspace"
    require(result["mode"] == mode and result["calls"] == [2, n] and result["writes"] == 0
            and result["host_calls"] == host_calls and fetch(result["response"]) == (workspace/"PROFILE.json").read_bytes(),
            "result_scope")
    for name in ("current", "launcher", "fixture", "example", "entrypoint"):
        fetch(plan[name])
    close = read(root/"BLENDER_CLOSED.json")
    before = read(root/"BEFORE.json")
    require(close["exit_code"] == 0 and not close["forced"] and before["pid"] == close["pid"]
            and b"Blender quit" in (root/"BLENDER.log").read_bytes()
            and before["dirty"] is False and before["auto_save"] is False
            and read(root/"AFTER.json") == dict(before, requests=host_calls), "closing")
    require(not (workspace/"STATE.json").exists() and not any((workspace/"delivery").iterdir()), "write")
    registration = unpack(plan["owner"])
    installation = unpack(registration["installation"])
    fetch(installation["wheel"])
    for row in installation["members"]:
        require(digest((Path(installation["installation"])/row["path"]).read_bytes()) == row["sha256"],
                "source_changed")
    archive = read(workspace/"M6.json")
    if "context" in result:
        detail, compact = unpack(result["context"]), unpack(result["region"])
        require(compact["calls"] == {"m4": 2, "m6": n} and compact["reference"] is None
                and compact["read_only"] is True and compact["geometry_edit_authorized"] is False
                and compact["writes"] == 0 and not (workspace/"STUDY.json").exists(), "wrong_scope")
        require(compact["current"]["status"] == detail["status"]
                and len(detail["stations"]) == n//2, "wrong_coverage")
        if empty:
            profile = read(workspace/"PROFILE.json")
            require(archive["calls"] == 0 and archive["records"] == [] and profile["point"] is None
                    and profile["status"] == detail["status"] == "unknown" and profile["writes"] == 0
                    and profile["geometry_edit_authorized"] is False, "unexpected_candidate")
            obs, live = check_seal(workspace/"m4_actual", plan["owner"],
                                   plan["spec"]["current_reference"]["region_xyxy_px"])
            require(obs["point"] is None and live["binding"] is None and
                    live["host_port"] == read(root/"READY.json")["port"] and
                    live["source"] == plan["current"], "wrong_unknown_source")
            raw = read(root/"01"/"RX.bin")
            binding = json.loads(raw["result"]["result"].removeprefix(
                "HUMAN_EYE_BLENDER_MCP:"))["result"]
            require(binding["mesh_instance"] == before["mesh"], "wrong_mesh")
            verify_host(root, plan, binding, {}, expected=4)
            return dict(m4_calls=2, m6_calls=0, host_calls=4, reason=obs["reason"],
                        writes=0, source=installation["source_sha256"])
        stations = read(workspace/"PROFILE.json")
        points = ([q["point"] for q in stations["profile"]["stations"]]
                  if mode == "profile" else [stations["point"]])
        require(detail["binding_sha256"] == stations["binding_sha256"] and all(
            row["pixel"] == point["pixel"] and row["triangle"] == point["triangle"]
            for row, point in zip(detail["stations"], points)), "context_relocated")
    require(archive["transport"] == "in_process_live_spatial_mcp" and archive["calls"] == n
            and len(archive["records"]) == n+2, "call_count")
    wire = {}
    front = fetch(plan["spec"]["current_reference"]["views"]["front"]["file"])
    for index, row in enumerate(archive["records"], 1):
        req = row["request"]
        require(req["id"] == index and req["jsonrpc"] == "2.0", "rpc_sequence")
        if index <= 2:
            require(req["method"] == ("initialize" if index == 1 else "tools/list"), "startup")
            continue
        content = [dict(type="text", text=row["text"])]
        if index % 2:
            require(row["photo_sha256"] == digest(front), "photo_identity")
            content.append(dict(type="image", mimeType="image/png", data=b64encode(front).decode("ascii")))
        else:
            require("photo_sha256" not in row, "unexpected_photo")
        reply = dict(content=content, isError=False)
        require(digest(as_bytes(reply)) == row["result_sha256"], "tool_result")
        wire[index] = req, reply
    return check_evidence(root, workspace, plan, before, installation, wire, profile=mode == "profile")


if __name__ == "__main__":
    print(json.dumps(audit_kit(Path(sys.argv[1]).resolve(strict=True), sys.argv[2]), sort_keys=True))
