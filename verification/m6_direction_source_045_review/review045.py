"""Verify the source, ordinary read-only exchange, and matched 044 trials without hosting Blender."""
import ast
from hashlib import sha1, sha256
import json
from pathlib import Path
import sys
import tarfile

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_explicit_strength_044_review"))
from review044 import check_pin, client_frames, digest, git, packets, read

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-DIRECTION-SOURCE-045")
OLD = ROOT.with_name("M6-PLUGIN-REFINE-EXPLICIT-STRENGTH-044")
FOLDER = "verification/m6_plugin_refine_direction_source_045"
SEAL = "4d9d094c984267a8f07a60905ad887100851a7dc"
PARENT = "16bb26452398d544638187ee1ab524d43d74af03"
PRODUCT = "cd05c01ebf05628861e4f1c78097bf121c51d232"
INVENTORY_SHA = "f597e1ba7383b9d828a60f32ba2948c893a4f292d7c777e73e6d074061a51d5a"


def provenance():
    evidence = json.loads(git("show", f"{SEAL}:{FOLDER}/EVIDENCE.json"))
    assert git("rev-parse", SEAL + "^").decode().strip() == evidence["parent"] == PARENT
    assert all(p.startswith(FOLDER + "/") for p in git("diff", "--name-only", PARENT, SEAL).decode().splitlines())
    assert git("rev-parse", evidence["contract"]).decode().strip() == read(ROOT/"intake/FROZEN.json")["contract_blob"]
    for e in evidence["source_files"]:
        assert check_pin(e).read_bytes() == git("show", f"{SEAL}:{FOLDER}/{e['relative']}")
    manifest = check_pin(evidence["inventory"])
    assert digest(manifest) == INVENTORY_SHA
    index = read(manifest)
    paths = set()
    for e in index["files"]:
        path = check_pin(e).resolve()
        assert path == (ROOT / e["relative"]).resolve() and path.is_relative_to(ROOT.resolve()) and path not in paths
        paths.add(path)
    assert len(paths) == index["entries"] == 268
    assert sum(e["bytes"] for e in index["files"]) == index["file_bytes"] == 46689247
    assert all(check_pin(p).resolve() in paths for p in evidence["primary_evidence"].values())
    record = read(ROOT/"candidate/PRODUCT.json")
    assert record["commit"] == record["product"]["commit"] == PRODUCT
    identity = record["product"]["identity"]
    tree = {}
    for row in git("ls-tree", "-rz", PRODUCT).split(b"\0"):
        if row:
            header, name = row.split(b"\t", 1)
            tree[name.decode()] = header.split()[-1].decode()
    with tarfile.open(check_pin(record["archive"])) as archive:
        for e in identity["source_files"]:
            name = e["path"]
            data = (ROOT/"candidate/src"/name).read_bytes()
            assert data == archive.extractfile(name).read() and sha256(data).hexdigest() == e["sha256"]
            assert sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest() == tree[name]
    return identity


def read_only_run(source):
    bench = ROOT / "bench/native_001"
    measured = read(bench/"RESULT.json")
    tx = packets(check_pin(measured["ordinary_tx"]))
    rx = {f["id"]: f["result"] for f in packets(check_pin(measured["ordinary_rx"]))}
    calls = [f for f in tx if f["method"] == "tools/call"]
    assert len(calls) == 4
    assert rx[tx[0]["id"]]["_meta"]["human_eye"]["source_sha256"] == source
    args = [f["params"]["arguments"] for f in calls]
    assert [a.get("op") for a in args] == [None, "measure", "measure", "measure"]
    assert args[1] == args[2] and args[1] == {k:v for k,v in args[3].items() if k != "user_direction"}
    assert "_meta" not in calls[1]["params"] and calls[2]["params"]["_meta"]["user_direction"] == "surface_outward"
    results = [rx[f["id"]] for f in calls]
    assert [r["isError"] for r in results] == [False, False, False, True]
    assert all(all(item["type"] == "text" for item in r["content"]) for r in results)
    obs, plain, tagged, denied = [json.loads(r["content"][0]["text"]) for r in results]
    assert obs["read_only"] and not obs["execution_authority"]
    assert plain == tagged and plain["main_surface_source_triangle"] == 50570
    assert plain["status"] == "target_depth_unknown" and plain["target_depth_mm"] is None and plain["writes"] == 0
    assert denied["error"] == "local_refine_operation_arguments_invalid" and not denied["host_mutation_started"]
    assert measured["native_scope_before"] is measured["native_scope_after"] is None
    with np.load(check_pin(measured["before"])) as pre, np.load(check_pin(measured["after"])) as post:
        assert set(pre.files) == set(post.files) == {"world", "local", "triangles", "matrix"}
        assert all(np.array_equal(pre[k], post[k]) for k in pre.files)
        vertices, faces = len(pre["local"]), len(pre["triangles"])
    owner = read(check_pin(measured["owner_exit"]))
    assert owner["source_unchanged"] and owner["owned_copy_unchanged"] and owner["original_addon_unchanged"]
    assert owner["process_reaped"] and not owner["released_port"]["any_listener"] and owner["exit_code"] == 0
    closed = read(bench/"production/CLOSED.json")
    assert closed["exit_code"] == 0 and closed["reader_closed"] and not closed["forced"]
    return {"calls":len(calls), "geometry_unchanged":{"vertices":vertices,"faces":faces},
            "extra_metadata_same_answer":True, "unsupported_argument_rejected":True,
            "seconds":measured["complete_wall_ns"]/1e9}


def compare_044():
    request = {}
    active = {}
    answers = {}
    for slot_id in ("s02","s05"):
        slot = OLD/"runtime/formal_001"/slot_id
        submits, _, _, app_items, _, _, _ = client_frames(slot)
        prompt = submits[0]["input"][0]["text"]
        assert ("向外提拉" in prompt) == (slot_id == "s02")
        turn = read(slot/"turn_1/TURN.json")["turn_id"]
        accepted = []
        for service in (slot/"service_wire").iterdir():
            responses = {q["id"]:q for q in packets(service/"OUT.jsonl") if "id" in q}
            for q in packets(service/"IN.jsonl"):
                params = q.get("params", {})
                args = params.get("arguments", {})
                if q["method"] != "tools/call" or args.get("op") != "preview":
                    continue
                thread, call_turn, item = app_items[params["_meta"]["callId"]]
                if call_turn != turn:
                    continue
                body = json.loads(responses[q["id"]]["result"]["content"][0]["text"])
                if body.get("status") == "previewed":
                    assert thread == submits[0]["threadId"] and item["arguments"] == args
                    assert item["server"] == "human_eye" and args["direction"] == "surface_outward"
                    assert body["strength"] == args["strength"] == "subtle"
                    accepted.append((q["id"], args))
        assert len(accepted) == 1
        number, request[slot_id] = accepted[0]
        answers[slot_id] = {"request_id":number,"explicit_user_direction":slot_id == "s02"}
        with np.load(slot/"NATIVE_FIRST_TERMINAL.npz") as arr:
            active[slot_id] = {k:arr[k] for k in arr.files}
    a, b = request["s02"], request["s05"]
    assert set(a) == set(b)
    different = sorted(k for k in a if a[k] != b[k])
    assert different == ["scope_ref", "visible_lift_plan_ref"]
    assert set(active["s02"]) == set(active["s05"]) and all(
        np.array_equal(v, active["s05"][k]) for k,v in active["s02"].items())
    return {"requests":answers,"differing_arguments":different,"same_actual_first_geometry":True}


def source_paths():
    path = ROOT/"candidate/src/human_eye_plugin/live_spatial_mcp.py"
    selected = [n for n in ast.walk(ast.parse(path.read_text(encoding="utf8"))) if
                isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "_call_tool"
                and n.args and "params" in ast.unparse(n.args[0])]
    assert len(selected) == 1
    call = selected[0]
    assert [ast.unparse(x) for x in call.args] == ["params['name']", "params.get('arguments', {})"]
    assert {kw.arg:ast.unparse(kw.value) for kw in call.keywords} == {"mcp_request_id":"request_id"}
    research = read(ROOT/"HOST_SOURCES_001.json")
    for row in research["044_actual_ordinary"].values():
        assert "features.hooks=false" in read(check_pin(row["command"]))
    history = {k:read(check_pin(v)) for k,v in research["earlier_desktop_raw"].items()}
    assert not history["049_manual"]["desktop_automatic_dispatch_verified"]
    assert not history["006_trust"]["automatic_dispatch_verified"]
    return {"forwarded_fields":["name","arguments","mcp_request_id"],"dispatch_line":call.lineno,
            "044_hooks_enabled":False,"automatic_refine_authorization_demonstrated":False}


def main():
    identity = provenance()
    outcome = {"seal":SEAL, "product":PRODUCT, "source":identity["source_sha256"],
               "sources_verified":len(identity["source_files"]), "archive_files":268,
               "archive_bytes":46689247, "inventory_sha256":INVENTORY_SHA,
               "ordinary":read_only_run(identity["source_sha256"]), "historical":compare_044(),
               "authority_path":source_paths(), "decision":"user_direction_unavailable_in_tested_ordinary_path"}
    path = HERE/"RESULTS.json"
    path.write_text(json.dumps(outcome, ensure_ascii=False, indent=2)+"\n", encoding="utf8", newline="\n")
    print(digest(path))


if __name__ == "__main__":
    main()
