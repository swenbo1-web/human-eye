"""Read only the original private receipts. No host, file mutation or new requests."""
import json
from pathlib import Path
import sys
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import joint
from audit import as_bytes, check_seal, digest, fetch, pinned, require, unpack


def wire(pin):
    records = [json.loads(line) for line in fetch(pin).splitlines()]
    calls = [row for row in records if "id" in row]
    require([r["id"] for r in calls] == list(range(1, len(calls)+1)), "order")
    return {r["id"]: r for r in calls}


def text(row):
    return json.loads(row["result"]["content"][0]["text"])


def closed(summary, *, reopened=False):
    before, after = summary["before"], summary["after"]
    require(summary["status"] == "passed" and summary["source_unchanged"]
            and before["dirty"] is after["dirty"] is False
            and summary["closed"]["exit_code"] == 0 and summary["closed"]["status"] == "pass"
            and summary["closed"]["pid"] == before["pid"], "closure")
    allowed = {"epoch"}
    if reopened:
        allowed.update(("object_id", "mesh_id", "scene_id"))
    require(before.keys() == after.keys() and before["epoch"] is None and after["epoch"]
            and {k for k in before if before[k] != after[k]} == allowed, "unexpected_change")


def old_comparison(score, profile):
    """Separate historical service. Only valid for the registered axial fixture."""
    if not score["paired_comparison"]:
        require(score["prior_measurement_count"] == 0 and score["paired_source"] is None,
                "unexpected_history")
        return []
    raw = wire(score["paired_source"])
    require(len(raw) == 8 and score["prior_measurement_count"] == 6, "comparison_count")
    result = []
    for i, (r, station) in enumerate(zip(score["rows"], profile["profile"]["stations"], strict=True)):
        require(r["historical_rpc"] == i+4, "wrong_history_index")
        body = text(raw[i+4])
        a, b = body["target"], body["reference"]
        delta = (b["world"][2]-a["world"][2])*1000
        require(not raw[i+4]["result"]["isError"] and body["status"] == "reference_compared"
                and a["source"] == "current" and b["source"] == "historical"
                and a["pixel"] == b["pixel"] == station["point"]["pixel"] == r["pixel"]
                and a["triangle"] == station["point"]["triangle"] == r["triangle"]
                and abs(delta-r["current_deeper_mm"]) < 1e-9
                and body["transfer"] == r["transfer"] == "unknown"
                and body["geometry_edit_authorized"] is False and body["writes"] == 0, "old_value")
        result.append(delta)
    return result


def replay(score, owner, site_check):
    summary, lock, profile = [unpack(score[key]) for key in ("scene_summary", "lock", "profile")]
    closed(summary)
    box = [950, 527, 1081, 638]
    pins = summary["m4_receipts"]
    home = Path(pins["seal"]["path"]).parent
    tx, rx = wire(lock["protocol_tx"]), wire(lock["protocol_rx"])
    require(len(tx) == len(rx) == 12 and lock["primary"] == pins["observation"]
            and lock["profile"] == score["profile"] == summary["profile"]
            and score["photo_and_point_request_count"] == summary["scene_calls"] == 10
            and not score["execution_authority"] and not score["writes"], "wrong_counts")
    obs, live = check_seal(home, owner, box)
    start = summary["before"]
    bind = live["binding"]
    require(bind["mesh_instance"] == start["mesh_id"]
            and list(bind["identity"]["object_instances"].values()) == [str(start["object_id"])]
            and bind["arrays"]["triangles"]["sha256"] == start["triangles"]
            and live["host_port"] == summary["port"] and live["source"]["path"] == start["file"],
            "different_live_source")
    if site_check:
        joint._check_site(joint._method(owner, box)[0])
    if "stdout" in summary:
        stdout = fetch(summary["stdout"])
        require(stdout == (home/"OWNER_STDOUT.json").read_bytes()
                and json.loads(stdout) == pins and fetch(summary["example"]) == (HERE/"joint.py").read_bytes(),
                "wrong_owner")
    else:
        stdout = as_bytes(pins)
    context = dict(binding_pin=owner, current_file=Path(start["file"]), out=home,
                   host_port=summary["port"], session_id=summary["session"], region_xyxy_px=box)
    seen = []

    def recorded(name, args):
        i = 3+len(seen)
        require(tx[i]["method"] == "tools/call" and tx[i]["params"] == dict(name=name, arguments=args),
                "different_wire")
        seen.append(i)
        return rx[i]["result"]

    for deep, count in ((False, 2), (True, 10)):
        seen.clear()
        result = joint._consume(stdout, call_tool=recorded, include_profile=deep, **context)
        expected = dict(profile)
        if not deep:
            expected.pop("profile")
        require(result == expected and result["status"] == "confirmed_current_point"
                and len(seen) == count and result["point"]["pixel"] == obs["point"]["pixel"]
                and result["binding_sha256"] == live["binding_sha256"], "changed_result")
    require(len(score["rows"]) == 5, "station_count")
    for i, (station, row) in enumerate(zip(profile["profile"]["stations"], score["rows"], strict=True)):
        n = [6, 8, 4, 10, 12][i]
        require(row["rpc"] == [n-1, n] and station["origin"] == row["origin"]
                and row["pixel"] == tx[n]["params"]["arguments"]["pixel"] == station["point"]["pixel"]
                and row["triangle"] == text(rx[n])["triangle"] == station["point"]["triangle"],
                "station_order")
    metrics = dict(m4_calls=live["tool_calls"], m6_calls=len(seen), world_delta_mm=profile["delta_mm"],
                   prior_mm=old_comparison(score, profile), seconds=summary["wall_s"],
                   primary_triangle=profile["point"]["triangle"],
                   example_live="stdout" in summary, observation_sha256=pins["observation"]["sha256"])
    return metrics, {k: v for k, v in profile.items() if k != "binding_sha256"}


def controls(guard, binding, primary):
    summary = unpack(guard["summary"])
    closed(summary, reopened=True)
    tx, rx = wire(guard["tx"]), wire(guard["rx"])
    require(len(tx) == len(rx) == 31 and summary["scene_calls"] == 29
            and binding == guard["same_live_owner"] and guard["closed"]["exit_code"] == 0
            and not guard["closed"]["forced"], "guard_setup")
    old = guard["epoch_rejected"]
    bodies = {i: text(rx[i]) for i in range(3, 32)}
    require(summary["old_live_replay"] == old and old["reason"] == "different_live_document"
            and old["measurement_calls"] == 0 and "pixel" not in tx[5]["params"]["arguments"]
            and old["binding_before"] == bodies[4]["binding_sha256"] != bodies[5]["binding_sha256"]
            and old["binding_after"] == bodies[5]["binding_sha256"] == bodies[7]["binding_sha256"]
            and unpack(guard["recovered"])["point"] == primary, "stale_epoch")
    reasons = {8: "current_point_read_only_session", 9: "current_point_read_only_session",
               10: "current_point_read_only_session", 13: "view_camera_changed",
               14: "view_camera_changed", 15: "current_point_photo_expired", 18: "geometry_changed",
               19: "geometry_changed", 20: "current_point_photo_expired",
               23: "scene_membership_changed", 24: "scene_membership_changed",
               25: "current_point_photo_expired", 28: "current_point_photo_expired",
               29: "current_point_photo_expired"}
    for i, body in bodies.items():
        require(rx[i]["result"]["isError"] is (i in reasons), "unexpected_outcome")
        if i in reasons:
            require(body.get("error", body.get("reason")) == reasons[i], "wrong_guard")
        else:
            require(body["writes"] == 0 and body["geometry_edit_authorized"] is False, "write")
            if "pixel" in tx[i]["params"]["arguments"]:
                require(body["status"] == "observed" and body["pixel"] == tx[i]["params"]["arguments"]["pixel"]
                        and tx[i]["params"]["arguments"]["photo_ref"] == bodies[i-1]["photo_ref"]
                        and bodies[i-1]["binding_sha256"] == body["binding_sha256"], "guard_recovery")
    return dict(calls=len(bodies), rejected=len(reasons), stale_points_sent=0, seconds=summary["wall_s"])


def verify(root, receiver, pins):
    def read(key):
        return json.loads(pinned(receiver / "scoring" / (key+".json"), pins[key]))

    wheel = read("DONE_JOINT_WHEEL001")
    info = unpack(wheel["installation"])
    require(wheel["product"] == info["commit"] and wheel["before"] == wheel["after"]
            and wheel["rows_verified"] == len(info["members"]) == info["installed"]
            and digest(fetch(info["wheel"])) == wheel["wheel_sha"]
            and len(wheel["services"]) == 2 and all(
                s["source"] == info["source_sha256"] == wheel["source"]
                and s["kind"] == "installed_distribution" and s["version"] == info["version"]
                and Path(s["cwd"]) == Path(info["installation"]) for s in wheel["services"]), "source")
    with ZipFile(info["wheel"]["path"]) as archive:
        for item in info["members"]:
            raw = (Path(info["installation"])/item["path"]).read_bytes()
            require(digest(raw) == item["sha256"] and raw == archive.read(item["path"]), "wheel_content")

    summary, base = {}, None
    for tag in ("R1_FINAL001", "R1_D1_001", "JOINT_WHEEL001", "JOINT_OWNER001"):
        same = tag.startswith("JOINT")
        owner = wheel["binding"] if same else json.loads(
            (receiver/"engineering"/tag/"m4_actual"/"SEAL.json").read_bytes())["method"]
        expected = (root/("compat" if same else "r1")/"dev"/"owner"/"BINDING.json").resolve()
        require(fetch(owner) == expected.read_bytes() and Path(owner["path"]) == expected, "method")
        metrics, clean = replay(read(tag+"_WIRE"), owner, same)
        summary[tag] = metrics
        if base is None:
            base = clean
        require(clean == base, "profile_changed")
    require(len({m["observation_sha256"] for m in summary.values()}) == 1, "observation_changed")
    return dict(install_count=info["installed"], measurements=summary,
                controls=controls(read("GUARD_JOINT_GUARD001"), wheel["binding"], base["point"]),
                historical_authority=False, writes=0)


if __name__ == "__main__":
    producer, receiver, pins = map(Path, sys.argv[1:])
    sys.path.insert(0, str((producer/"compat/package/site-packages").resolve(strict=True)))
    print(json.dumps(verify(producer, receiver, json.loads(pins.read_bytes())), sort_keys=True))
