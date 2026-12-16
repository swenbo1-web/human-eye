"""Independent readback of the private Blender transcripts from live_review.py."""
from base64 import b64encode
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"m4_m6_current_point_113"))
from check_acceptance import as_bytes, check_evidence, digest, fetch, read, require, unpack


def business(root, n):
    """Reassemble in-process image blocks from the recorded original, never render."""
    work = root/"workspace"
    archive = read(work/"M6.json")
    require(archive["transport"] == "in_process_live_spatial_mcp" and archive["calls"] == n
            and len(archive["records"]) == n+2, "bad_call_count")
    wire = {}
    plan = read(root/"PLAN.json")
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
    return wire


def inspect_one(root, pin, *, verifier=check_evidence):
    initial, plan = unpack(pin), read(root/"PLAN.json")
    work = root/"workspace"
    result, before = read(root/"RESULT.json"), read(root/"BEFORE.json")
    n = result["calls"]["m6"]
    require(n in (2, 10) and (n == 10) == initial["profile"], "expected_selected_point")
    require(plan["owner_plan_sha256"] == pin["sha256"]
            and result["calls"] == dict(m4=2, m6=n) and result["writes"] == 0
            and result["requests"] == 5+n and fetch(result["response"]) == (work/"REGION.json").read_bytes(),
            "wrong_plan_or_result")
    for name in ("current", "launcher", "fixture", "example", "entrypoint"):
        fetch(plan[name])
    close = read(root/"BLENDER_CLOSED.json")
    require(close["exit_code"] == 0 and not close["forced"] and before["pid"] == close["pid"]
            and close == result["closed"] and b"Blender quit" in (root/"BLENDER.log").read_bytes()
            and before["dirty"] is False and before["auto_save"] is False
            and read(root/"AFTER.json") == dict(before, requests=5+n), "closure")
    require(not (work/"STATE.json").exists() and not any((work/"delivery").iterdir()), "write")
    installation = unpack(initial["installation"])
    require(unpack(plan["owner"])["installation"] == initial["installation"]
            and installation["kit_sha256"] == result["kit_sha256"] == initial["kit_sha256"]
            and installation["installed"] == result["installed"]
            and installation["source_sha256"] == result["source_sha256"], "wrong_installation")
    fetch(installation["wheel"])
    for item in installation["members"]:
        require(digest((Path(installation["installation"])/item["path"]).read_bytes()) == item["sha256"],
                "source_changed")
    # Original R3 checker binds the M4 photo, all native requests, and two ray tests per station.
    score = verifier(root, work, plan, before, installation, business(root, n), profile=n == 10)
    region = read(work/"REGION.json")
    context = read(work/"CONTEXT.json")
    profile = read(work/"PROFILE.json")
    con = region["current"]
    require(context["binding_sha256"] == profile["binding_sha256"] and region["calls"] == result["calls"]
            and con["status"] == context["status"] and con["measured"] == n//2
            and not any(con[k] is not None for k in ("strength_mm","target_surface","repair_direction",
                                                       "repair_boundary")), "context_claim")
    require([(r["triangle"],r["pixel"]) for r in con["stations"]] ==
            [(r["point"]["triangle"], r["point"]["pixel"]) for r in
             profile.get("profile", {}).get("stations", [profile])], "station_changed")
    rows = [region, con, context, profile]
    if initial["reference"] is not None:
        study = read(work/"STUDY.json")
        public = region["reference"]
        require(study["status"] == result["comparison"] == public["status"]
                and study.get("reason") == result["reason"] == public.get("reason")
                and study.get("candidate") == public.get("candidate")
                and not public["trial_authorized"] and not study["trial_authorized"], "trial_claim")
        rows += [study, public]
    else:
        require(not (work/"STUDY.json").exists() and region["reference"] is None, "unexpected_reference")
    for row in rows:
        require(row["writes"] == 0 and row["geometry_edit_authorized"] is False and row["read_only"] is True,
                "unexpected_authority")
    return dict(**score, binding=profile["binding_sha256"], reason=result["reason"],
                status=result["comparison"], seconds=result["elapsed_s"],
                timing={k:t for k,t in region.items() if k.endswith("_seconds")})


def inspect_all(parent, *, verifier=check_evidence):
    plans = read(parent/"PLAN_LOCK.json")["plans"]
    audited = {name:inspect_one(parent/name, pin, verifier=verifier) for name,pin in plans.items()}
    require(len({r["binding"] for r in audited.values()}) == len(audited), "binding_reused")
    return audited


if __name__ == "__main__":
    base = Path(sys.argv[1]).resolve(strict=True)
    rows = inspect_all(base)
    with Path(sys.argv[2]).open("x", encoding="ascii") as out:
        json.dump(rows, out, indent=2, allow_nan=False)
    print(json.dumps({k:[r["m6_calls"], r["first_layers"],r["host_peak_mm"],r["status"]] for k,r in rows.items()}))
