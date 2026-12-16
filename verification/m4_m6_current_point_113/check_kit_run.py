"""Read-only audit of the in-process M6 kit, separate from stdio evidence."""
from base64 import b64encode
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_acceptance import as_bytes, check_evidence, digest, fetch, read, require, unpack


def audit_kit(root, mode):
    require(mode in ("primary", "profile"), "expected_mode")
    n = 2 if mode == "primary" else 10
    result = read(root/"RESULT.json")
    plan = read(root/"PLAN.json")
    workspace = root/"workspace"
    require(result["mode"] == mode and result["calls"] == [2, n] and result["writes"] == 0
            and result["host_calls"] == 5+n and fetch(result["response"]) == (workspace/"PROFILE.json").read_bytes(),
            "result_scope")
    for name in ("current", "launcher", "fixture", "example", "entrypoint"):
        fetch(plan[name])
    close = read(root/"BLENDER_CLOSED.json")
    before = read(root/"BEFORE.json")
    require(close["exit_code"] == 0 and not close["forced"] and before["pid"] == close["pid"]
            and b"Blender quit" in (root/"BLENDER.log").read_bytes()
            and before["dirty"] is False and before["auto_save"] is False
            and read(root/"AFTER.json") == dict(before, requests=5+n), "closing")
    require(not (workspace/"STATE.json").exists() and not any((workspace/"delivery").iterdir()), "write")
    registration = unpack(plan["owner"])
    installation = unpack(registration["installation"])
    fetch(installation["wheel"])
    for row in installation["members"]:
        require(digest((Path(installation["installation"])/row["path"]).read_bytes()) == row["sha256"],
                "source_changed")
    archive = read(workspace/"M6.json")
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
