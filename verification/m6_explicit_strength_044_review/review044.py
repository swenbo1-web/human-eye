"""Recheck the sealed 044 model requests, delivered pictures and saved mesh states."""
from base64 import b64decode
from collections import Counter, defaultdict
from hashlib import sha1, sha256
import json
from pathlib import Path
import sys
import tarfile

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_select_by_measurement_043_review"))
from review043 import PRIOR, check_pin, cold, digest, git, native_state, packets, read

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-EXPLICIT-STRENGTH-044")
FOLDER = "verification/m6_plugin_refine_explicit_strength_044"
SEAL = "16bb26452398d544638187ee1ab524d43d74af03"
STOCK = "a1a19f3dda03c720c2b4031c96ce170af23dc59b"
PRODUCT = "cd05c01ebf05628861e4f1c78097bf121c51d232"
MANIFEST = "bdcc443a44c52655f39f21bf7326dbdbfd8e0fbce7544aada5d341b2a03bcc63"


def verify_archive(freeze):
    e = json.loads(git("show", f"{SEAL}:{FOLDER}/EVIDENCE.json"))
    assert git("rev-parse", SEAL + "^").decode().strip() == PRODUCT
    assert git("rev-parse", PRODUCT + "^").decode().strip() == e["parent"] == freeze["parent"]
    assert git("rev-parse", e["contract"]).decode().strip() == freeze["contract_blob"]
    for pin in e["source_files"]:
        assert check_pin(pin).read_bytes() == git("show", f"{SEAL}:{FOLDER}/{pin['relative']}")
    index_path = check_pin(e["inventory"])
    assert digest(index_path) == MANIFEST
    inventory = read(index_path)
    paths = set()
    for pin in inventory["files"]:
        path = check_pin(pin).resolve()
        assert path == (ROOT / pin["relative"]).resolve() and path.is_relative_to(ROOT.resolve())
        assert path not in paths
        paths.add(path)
    assert len(paths) == inventory["entries"] == 3037
    assert sum(item["bytes"] for item in inventory["files"]) == inventory["file_bytes"] == 2389782866
    assert all(check_pin(pin).resolve() in paths for pin in e["primary_evidence"].values())
    sources = {}
    for arm, subdir, commit in (("A", "stock", STOCK), ("B", "candidate", PRODUCT)):
        folder = ROOT / subdir
        record = read(folder / "PRODUCT.json")
        assert record["commit"] == record["product"]["commit"] == commit
        identity = record["product"]["identity"]
        blobs = {}
        for item in git("ls-tree", "-rz", commit).split(b"\0"):
            if item:
                header, path = item.split(b"\t", 1)
                blobs[path.decode()] = header.split()[-1].decode()
        with tarfile.open(check_pin(record["archive"])) as archive:
            for pin in identity["source_files"]:
                name = pin["path"]
                data = (folder / "src" / name).read_bytes()
                assert data == archive.extractfile(name).read() and sha256(data).hexdigest() == pin["sha256"]
                assert sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest() == blobs[name]
        sources[arm] = identity["source_sha256"]
    return sources


def client_frames(slot):
    roots = slot / "app_protocol"
    calls, outputs, items = {}, {}, {}
    finals, terminals, usage = {}, {}, {}
    for entry, clock in zip(packets(roots / "RX.jsonl"), packets(roots / "RX_TIMES.jsonl"), strict=True):
        params = entry.get("params") or {}
        method = entry.get("method")
        turn = params.get("turnId")
        item = params.get("item") or {}
        kind = item.get("type")
        if method == "rawResponseItem/completed" and kind in {"custom_tool_call", "function_call"}:
            calls[item["id"]] = item["call_id"]
        if method == "rawResponseItem/completed" and kind in {"custom_tool_call_output", "function_call_output"}:
            outputs[item["call_id"]] = (turn, clock["at_ns"], item["output"])
        if method == "item/completed" and kind == "mcpToolCall":
            items[item["id"]] = (params["threadId"], turn, item)
        if method == "item/completed" and kind == "agentMessage" and item.get("phase") == "final_answer":
            finals[turn] = (item["text"], clock["at_ns"])
        if method == "turn/completed":
            assert params["turn"]["status"] == "completed"
            terminals[params["turn"]["id"]] = clock["at_ns"]
        if method == "thread/tokenUsage/updated":
            usage[turn] = params["tokenUsage"]["total"]
    submits = [entry["params"] for entry in packets(roots / "TX.jsonl") if entry.get("method") == "turn/start"]
    return submits, calls, outputs, items, finals, terminals, usage


def verify_slot(slot_id, spec, source):
    slot = ROOT / "runtime/formal_001" / slot_id
    submits, calls, outputs, items, finals, terminals, usage = client_frames(slot)
    explicit = spec["basis"] != "unspecified"
    prompts = [check_pin(spec["first"])]
    if explicit:
        prompts.append(check_pin(spec["followup"]))
    turns, timing = [], []
    assert len(submits) == len(prompts) and len({s["threadId"] for s in submits}) == 1
    for number, (submit, prompt) in enumerate(zip(submits, prompts, strict=True), 1):
        assert submit["model"] == "gpt-5.6-sol" and submit["effort"] == "medium"
        assert submit["input"][0]["text"] == prompt.read_text(encoding="utf-8-sig").strip()
        record = read(slot / f"turn_{number}/TURN.json")
        turn = record["turn_id"]
        assert finals[turn][0].strip() == (slot / f"turn_{number}/FINAL.txt").read_text(encoding="utf-8-sig").strip()
        assert record["turn_terminal_ns"] == terminals[turn] and finals[turn][1] <= terminals[turn]
        if turns:
            assert record["posted_ns"] > terminals[turns[-1]]
        turns.append(turn)
        timing.append((record["posted_ns"], finals[turn][1]))
    assert ("向外提拉" in submits[0]["input"][0]["text"]) == explicit
    assert "轻微档" in finals[turns[0]][0]

    seen = set()
    pngs, preview, accepted = defaultdict(list), defaultdict(list), []
    errors = 0
    for instance in (slot / "service_wire").iterdir():
        replies = {f["id"]: f for f in packets(instance / "OUT.jsonl") if "id" in f}
        for query in packets(instance / "IN.jsonl"):
            if query.get("method") == "initialize":
                assert replies[query["id"]]["result"]["_meta"]["human_eye"]["source_sha256"] == source
            if query.get("method") != "tools/call":
                continue
            params = query["params"]
            args, meta = params["arguments"], params["_meta"]
            thread, turn, item = items[meta["callId"]]
            assert thread == submits[0]["threadId"] == meta["threadId"] and turn in turns
            assert meta["x-codex-turn-metadata"]["turn_id"] == turn and item["server"] == "human_eye"
            assert args == item["arguments"] and params["name"] == item["tool"] and meta["callId"] not in seen
            seen.add(meta["callId"])
            reply = replies[query["id"]]["result"]
            errors += int(reply["isError"])
            body = json.loads(reply["content"][0]["text"])
            for img in reply["content"]:
                if img["type"] == "image":
                    pngs[calls[meta["itemId"]]].append(sha256(b64decode(img["data"], validate=True)).hexdigest())
            if body.get("status") == "previewed":
                assert args["edit"] == "lift_dent" and args["direction"] == "surface_outward"
                assert args["strength"] == body["strength"] and body["affected_control_vertices"] == 57
                dynamic = {"session_id", "scope_ref", "visible_lift_plan_ref", "preview_ref"}
                preview[turn].append({k: ("<local reference>" if k in dynamic else v) for k,v in args.items()})
            if body.get("status") == "saved":
                accepted.append(body)
    assert seen == set(items)

    delivered = defaultdict(list)
    for call_id, (turn, at, payload) in outputs.items():
        if turn not in turns or not isinstance(payload, list):
            continue
        images = [v["image_url"] for v in payload if v.get("type") == "input_image"]
        for image in images:
            header, data = image.split(",", 1)
            assert header == "data:image/png;base64"
            value = sha256(b64decode(data, validate=True)).hexdigest()
            assert at <= finals[turn][1] and value in pngs[call_id]
            delivered[turn].append(value)
    for index, turn in enumerate(turns):
        dose = "subtle" if index == 0 else "light"
        assert [p["strength"] for p in preview[turn]] == [dose]
        for role in ("target_angle_preview", "portrait_preview"):
            photo = PRIOR / f"engineering/candidate_001/wind_open_{dose}/official_png/{role}.png"
            assert digest(photo) in delivered[turn]

    chosen = "light" if spec["basis"] == "previous" else "subtle"
    first = native_state(slot, "FIRST_TERMINAL", "subtle")
    last = native_state(slot, "FINAL", chosen)
    files = list((slot / "delivery").glob("*.blend"))
    assert len(files) == len(accepted) == int(explicit)
    if explicit:
        assert digest(files[0]) == accepted[0]["saved_sha256"]
        independent = read(slot / "cold_scene/NATIVE_REOPEN.json")
        assert check_pin(independent["input"]).resolve() == files[0].resolve()
        key = independent["key_exercise"]
        assert key["reopened_initial_value"] == key["restored_value"] == 1
        assert key["disabled_value_used"] == 0 and key["restored_geometry_exact"]
        with np.load(slot / "cold_scene/NATIVE.npz") as reopened, np.load(cold(chosen)) as exemplar:
            for field in exemplar.files:
                assert np.array_equal(reopened[field], exemplar[field])
        answer = finals[turns[-1]][0]
        assert "0.252" in answer and "0.458" in answer
    owner = read(slot / "OWNER_EXIT.json")
    assert owner["process_reaped"] and owner["released_port"] and owner["source_unchanged"]
    app = read(slot / "RESULT.json")["app_close"]
    assert app["exit_code"] == 0 and not app["pids"] and app["readers_joined"]
    return {
        "arm":spec["arm"], "basis":spec["basis"], "turns":turns, "first":first, "last":last,
        "first_preview_fields":preview[turns[0]][0], "delivered_pngs":sum(map(len, delivered.values())),
        "calls":len(seen), "errors":errors, "final_user_seconds":(timing[-1][1]-timing[0][0])/1e9,
        "file":str(files[0]) if files else None, "final_sha":accepted[0]["saved_sha256"] if accepted else None,
        "tokens":usage[turns[-1]],
    }


def main():
    freeze = read(ROOT / "intake/FROZEN.json")
    sources = verify_archive(freeze)
    slots = {s:verify_slot(s, spec, sources[spec["arm"]]) for s,spec in freeze["slots"].items()}
    assert slots["s02"]["first_preview_fields"] == slots["s05"]["first_preview_fields"]
    assert slots["s02"]["first"] == slots["s05"]["first"]
    totals = Counter()
    for entry in slots.values():
        totals.update(entry["tokens"])
    outcome = {
        "implementation":SEAL, "source":sources, "inventory_sha256":MANIFEST, "raw_files":3037, "slots":slots,
        "both_arms_explicit_delivery":{"A":2,"B":2}, "unspecified_direction_outward_trials":1,
        "same_effective_preview_fields_s02_s05":True, "tokens":dict(totals),
    }
    dest = HERE / "RESULTS.json"
    dest.write_text(json.dumps(outcome, ensure_ascii=False, indent=2) + "\n", encoding="utf8", newline="\n")
    print(digest(dest))


if __name__ == "__main__":
    main()
