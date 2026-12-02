"""Read-only acceptance of the five 038 sessions and reproduction of the ordinary bind diagnostic."""
from base64 import b64decode
from collections import Counter
from fractions import Fraction
from hashlib import sha1, sha256
from importlib import import_module
from pathlib import Path
from types import ModuleType, SimpleNamespace
import json
import sys
import tarfile

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_remaining_reach_036_review"))
from review import read, git, digest, check_pin
from wind_section import section

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-STROKE-CHOICE-038")
PREVIOUS = ROOT.with_name("M6-PLUGIN-REFINE-LOCAL-PROFILE-037")
SLOTS = ROOT / "runtime/formal_001"
DELIVERY = "5fe86896adcdf340d0bab300e00812e16f62053f"
PREVIOUS_DELIVERY = "c62485ee131c922bfce4f981b9109bd707e3994f"
FOLDER = "verification/m6_plugin_refine_stroke_choice_038"
SEAL = "aee69be2fc737a2b7c9db0a895672cdadd242dddef2811953d249cabee128ba1"
PRODUCTS = {"stock": "4b9beb74dbd242d13b062c4d668a4da2336df4c5",
            "candidate": "587f2c8a834b3124ec07922286b167f545c9079c"}
PLAN = {"s01": None, "s02": ("subtle", .20, .40), "s03": None, "s04": "obstructed", "s05": ("light", .04, .10)}


def verify_inventory():
    entry = json.loads(git("show", f"{DELIVERY}:{FOLDER}/EVIDENCE.json"))
    assert entry["parent"] == git("rev-parse", DELIVERY + "^").decode().strip() == PREVIOUS_DELIVERY
    assert git("rev-parse", entry["contract"]).strip() == b"fc0164689e73760a2f7bb2005dc949af388f98ec"
    assert all(s.decode().startswith(FOLDER + "/") for s in git("diff", "--name-only", "-z", PREVIOUS_DELIVERY, DELIVERY).split(b"\0") if s)
    for row in entry["source_files"]:
        assert check_pin(row).read_bytes() == git("show", f"{DELIVERY}:{FOLDER}/{row['relative']}")
    assert check_pin(entry["inventory"]) == ROOT / "RAW_INVENTORY.json" and entry["inventory"]["sha256"] == SEAL
    index = read(ROOT / "RAW_INVENTORY.json")
    members = set()
    for row in index["files"]:
        path = check_pin(row).resolve()
        assert path == (ROOT / row["relative"]).resolve() and path.is_relative_to(ROOT.resolve()) and path not in members
        members.add(path)
    assert len(members) == index["entries"] == 2009
    assert sum(r["bytes"] for r in index["files"]) == index["file_bytes"]
    assert all(check_pin(row).resolve() in members for row in entry["primary_evidence"].values())
    products = {}
    for arm, commit in PRODUCTS.items():
        pack = read(ROOT / arm / "PRODUCT.json")
        assert pack["commit"] == pack["product"]["commit"] == commit
        identity = pack["product"]["identity"]
        blobs = {}
        for item in git("ls-tree", "-r", "-z", commit).split(b"\0"):
            if item:
                metadata, name = item.split(b"\t", 1)
                blobs[name.decode()] = metadata.split()[2].decode()
        with tarfile.open(check_pin(pack["archive"])) as archive:
            for info in identity["source_files"]:
                name = info["path"]
                data = archive.extractfile(name).read()
                assert data == (ROOT / arm / "src" / name).read_bytes() and sha256(data).hexdigest() == info["sha256"]
                assert sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest() == blobs[name]
        products[arm] = {"sources": len(identity["source_files"]), "source_sha256": identity["source_sha256"]}
    return {"count": len(members), "bytes": index["file_bytes"], "sha256": SEAL, "products": products}


def messages(file):
    return [json.loads(line) for line in file.read_bytes().splitlines()]


def read_calls(leaf, source_sha):
    budget = read(leaf / "BUDGET.json")
    assert budget["gate"]["cap"] == 30 and budget["gate"]["deadline_ns"] - budget["gate"]["begin_ns"] == 540_000_000_000
    assert budget["forwarded"] == budget["returned"] == len(budget["requests"]) <= 30
    processes, calls = {}, []
    for entry in budget["requests"]:
        pid, request_id = entry["wrapper_pid"], int(entry["request_id"])
        if pid not in processes:
            streams = {}
            for kind in ("IN", "OUT"):
                file = leaf / "service_wire" / str(pid) / (kind + ".jsonl")
                streams[kind] = {msg["id"]: (msg, raw) for raw in file.read_bytes().splitlines(keepends=True)
                                 if "id" in (msg := json.loads(raw))}
            assert streams["OUT"][0][0]["result"]["_meta"]["human_eye"]["source_sha256"] == source_sha
            processes[pid] = streams
        rq, rq_bytes = processes[pid]["IN"][request_id]
        rp, rp_bytes = processes[pid]["OUT"][request_id]
        assert sha256(rq_bytes).hexdigest() == entry["sha256"] and rq["method"] == "tools/call"
        assert entry["admitted"] and entry["wire_sent_ns"] < budget["gate"]["deadline_ns"]
        assert 0 < entry["wire_sent_ns"] <= entry["wire_returned_ns"]
        assert entry["sequence"] == len(calls) + 1 and rq["params"]["name"] == entry["tool"]
        blocks = rp["result"]["content"]
        assert blocks[0]["type"] == "text"
        body = json.loads(blocks[0]["text"])
        images = [sha256(b64decode(b["data"], validate=True)).hexdigest() for b in blocks if b["type"] == "image"]
        args = rq["params"]["arguments"]
        calls.append({"i":entry["sequence"], "name":entry["tool"], "op":args.get("op","observe"), "args":args, "body":body, "wire_text":blocks[0]["text"],
                      "status":body["status"], "is_error":rp["result"]["isError"], "pictures":images,
                      "start":entry["wire_sent_ns"], "end":entry["wire_returned_ns"], "rx_bytes":len(rp_bytes)})
    return calls


def capture_app(leaf, calls):
    turn = read(leaf / "turn_1/TURN.json")
    prompt = read(leaf / "turn_1/PROMPT.json")
    transmitted = [m for m in messages(leaf / "app_protocol/TX.jsonl") if m.get("method") == "turn/start"]
    assert len(transmitted) == 1 and transmitted[0]["params"] == prompt
    assert prompt["model"] == "gpt-5.6-sol" and prompt["effort"] == "medium"
    thread = prompt["threadId"]
    events, starts, finishes, got_images, profiles = [], [], {}, [], []
    totals, final, offset = None, None, 0
    outer_requests, natural_observation = {}, None
    clocks = messages(leaf / "app_protocol/RX_TIMES.jsonl")
    for timestamp, line in zip(clocks, (leaf / "app_protocol/RX.jsonl").read_bytes().splitlines(keepends=True), strict=True):
        assert timestamp["offset"] == offset and timestamp["bytes"] == len(line)
        offset += len(line)
        event = json.loads(line)
        params = event.get("params", {})
        if params.get("threadId") != thread:
            continue
        typ, clock = event["method"], timestamp["at_ns"]
        if typ == "turn/completed":
            assert params["turn"]["id"] == turn["turn_id"] and params["turn"]["status"] == "completed"
            assert clock == turn["turn_terminal_ns"]
        if params.get("turnId") != turn["turn_id"]:
            continue
        item = params.get("item", {})
        kind = item.get("type")
        if kind == "mcpToolCall" and typ == "item/started":
            starts.append((clock,item))
        if kind == "mcpToolCall" and typ == "item/completed":
            finishes[item["id"]] = clock, item
        if kind == "agentMessage" and item.get("phase") == "final_answer" and typ == "item/completed":
            assert final is None and clock == turn["final_ns"]
            final = item["text"].strip()
        if typ == "thread/tokenUsage/updated":
            totals = params["tokenUsage"]["total"]
        if typ == "rawResponseItem/completed" and kind == "custom_tool_call":
            outer_requests[item["call_id"]] = clock, item["input"]
        if typ != "rawResponseItem/completed" or kind not in ("custom_tool_call_output", "function_call_output"):
            continue
        parts = item["output"]
        if isinstance(parts, str):
            parts = [{"type":"input_text","text":parts}]
        for part in parts:
            if part["type"] == "input_image":
                prefix, encoded = part["image_url"].split(",", 1)
                assert prefix == "data:image/png;base64"
                data = b64decode(encoded, validate=True)
                assert data.startswith(b"\x89PNG\r\n\x1a\n")
                got_images.append((clock, sha256(data).hexdigest(), len(data)))
                if leaf.name in ("s01", "s03"):
                    begin, code = outer_requests[item["call_id"]]
                    source, = [c for c in calls if begin <= c["start"] <= c["end"] <= clock]
                    text_part, = [v["text"] for v in parts if v["type"] == "input_text" and v["text"].startswith("{")]
                    assert source["op"] == "observe" and source["args"]["query"]["mode"] == "source_region"
                    assert source["body"]["region_ref"]["source_triangle_indices"] == [50570]
                    assert source["pictures"] == [got_images[-1][1]] and "image(c)" in code.replace(" ", "")
                    assert source["wire_text"].startswith(text_part) and natural_observation is None
                    matched = text_part == source["wire_text"]
                    old = read(ROOT / "scoring/final_001/wire" / leaf.name / "attempt_01/WIRE.json")
                    old_media_call, = [v for v in old["calls"] if v.get("pictures")]
                    assert bool(old_media_call["model_output"]) == matched == (leaf.name == "s03")
                    assert matched or ("slice(0,20000)" in code and len(text_part) == 20000)
                    natural_observation = {"call":source["i"], "outer_call_id":item["call_id"], "received_ns":clock,
                        "png_bytes":len(data), "png_sha256":got_images[-1][1], "triangle":50570,
                        "provider_text_chars":len(source["wire_text"]), "forwarded_text_chars":len(text_part),
                        "entire_text_and_image_match":matched, "image_individually_matches":True}
            elif part["type"] in ("input_text", "text"):
                text = part["text"].lstrip()
                if text.startswith("{") and '"local_profile"' in text:
                    try:
                        report = json.loads(text)
                    except ValueError:
                        continue
                    if report.get("status") == "reviewed" and isinstance(report.get("local_profile"), dict):
                        profiles.append((clock, report))
    assert final == (leaf / "turn_1/FINAL.txt").read_text("utf-8-sig").strip()
    for (t0, started), call in zip(starts, calls, strict=True):
        t1, ended = finishes[started["id"]]
        assert started["tool"] == ended["tool"] == call["name"] and started["arguments"] == call["args"]
        assert t0 <= call["start"] <= call["end"] <= t1
        assert (ended["status"] == "failed") == call["is_error"]
        call["app_start"], call["app_end"] = t0,t1
        events.append(started["id"])
    assert len(events) == len(set(events)) == len(finishes)
    confirmed = []
    for t, value in profiles:
        match = [c for c in calls if c["body"] == value and c["app_end"] <= t]
        assert match and value["preview_ref"] == value["local_profile"]["binding"]["preview_ref"]
        confirmed.append((match[-1]["i"],t,value))
    return {"posted":turn["posted_ns"], "final_ns":turn["final_ns"], "text":final,
            "usage":totals, "images":got_images, "profiles":confirmed, "thread":thread, "prompt":prompt["input"],
            "natural_observation":natural_observation}


def original_parser(arm, leaf):
    package = "planner_038_" + arm
    if package not in sys.modules:
        module = ModuleType(package)
        module.__path__ = [str(ROOT / arm / "src/human_eye_plugin")]
        sys.modules[package] = module
    source = import_module(package + ".local_refine")
    cfg = leaf / ("LIVE_PROFILE_038.json" if arm == "candidate" else "LIVE_EDITABLE.json")
    # Initialization enables the private editing interface. Only the argument parser is called.
    inert = SimpleNamespace(production_mode=True, config_path=cfg, host=SimpleNamespace(enable_local_refine=lambda: None))
    return source.LocalRefinement(inert, read(cfg)["local_refine"])


def entry_diagnosis(arm, leaf, calls):
    editor = original_parser(arm, leaf)
    assert not editor.guided_actions
    binds = [c for c in calls if c["op"] == "bind"]
    first = binds[0]
    received = next(c for c in reversed(calls[:first["i"]-1]) if c["body"].get("region_ref",{}).get("source_triangle_indices") == [50570])
    region = received["body"]["region_ref"]
    args = first["args"]
    assert args["region_ref"] == region and set(args["protect"]) == set(editor.spec["registration"]["hard_regions"])
    assert args["goal"] == "repair_dent" and set(args) == {"op","session_id","region_ref","protect","goal","evidence_ref"}
    assert first["body"]["error"] == "local_refine_operation_arguments_invalid"
    def validate(values):
        try:
            editor._request(values, editor.session_id)
        except ValueError as exc:
            return str(exc)
        return "argument_check_passed"
    assert validate(args) == first["body"]["error"]
    add_layer = validate({**args,"layer":"shape_key"})
    exact = args["evidence_ref"] == region["region_id"]
    assert (add_layer == "argument_check_passed") == exact
    # Construct two non-writing bind proposals from the observed triangle. Neither is dispatched.
    proposals = {}
    for goal in ("repair_dent","lift_dent"):
        planned = {**args,"layer":"shape_key","evidence_ref":region["region_id"],"goal":goal}
        assert validate(planned) == "argument_check_passed"
        assert validate({**planned,"evidence_ref":"source-region-image:unrelated"}) == "local_refine_evidence_must_match_current_source_region_id"
        assert validate({**planned,"protect":[]}) == "local_refine_bind_requires_registered_shape_key_and_protections"
        proposals[goal] = {"tool":first["name"], "arguments":planned}
    assert "next_actions" not in received["body"]
    refusals = [c for c in calls if c["status"] == "no_repair"]
    for c in refusals:
        assert c["body"]["reason"] == "nearby_surface_does_not_support_a_smooth_shoulder" and c["body"]["wrote_shape_key"] is False
        assert "next_actions" not in c["body"] and c["args"]["edit"] == "repair_dent"
        estimate = c["body"]["surface_estimate"]
        assert estimate["shoulder_scatter_mm"] > .035 * estimate["radius_mm"]
    bound = [c for c in binds if c["status"] == "bound"]
    scoped = {c["body"]["scope_ref"]:c["args"]["goal"] for c in bound}
    cross_goal = [c["i"] for c in calls if c["op"] == "preview" and c["args"].get("edit") == "lift_dent"
                  and scoped.get(c["args"].get("scope_ref")) == "repair_dent"
                  and c["body"].get("error","").endswith("local_refine_preview_scope_or_intent_invalid")]
    return {"source_call":received["i"], "first_bind_call":first["i"], "binds":len(binds),
            "bind_errors":sum(c["is_error"] for c in binds), "first_input_region_exact":True, "first_missing":"layer",
            "first_evidence_is_region_id":exact, "when_only_layer_added_to_first_input":add_layer,
            "two_goals_with_actual_evidence_and_layer":"argument_check_passed_only_no_host_replay",
            "two_example_requests_compact_bytes_no_envelope":len(json.dumps(proposals,ensure_ascii=False,separators=(",",":")).encode()),
            "ordinary_observe_supplied_bind":False, "automatic_fit_no_trial":[c["i"] for c in refusals],
            "fixed_preview_refused_under_automatic_fit_scope":cross_goal,
            "seconds_observation_return_to_first_successful_bind":None if not bound else (bound[0]["end"]-received["end"])/1e9,
            "successful_bind_goals":[c["args"]["goal"] for c in binds if c["status"] == "bound"]}


def proof_from_mesh(mesh, reg, anchor):
    hard = set().union(*reg["hard_regions"].values())
    value = section(mesh["world"],mesh["triangles"],mesh["material_slots"],anchor,1,Fraction("0.0035"),
                    reg["source_triangle"],set(reg["transition_vertices"]),hard)
    assert value["status"] == "sampled_subject_surface"
    return value["offset_from_endpoint_line_mm"]


def check_slot(leaf, arm, target, seal):
    calls = read_calls(leaf, seal["products"][arm]["source_sha256"])
    app = capture_app(leaf, calls)
    diagnostic = entry_diagnosis(arm,leaf,calls)
    owner = read(leaf / "OWNER_EXIT.json")
    app_job = read(leaf / "APP_CPU.json")
    full = read(leaf / "RESULT.json")
    assert owner["process_reaped"] and owner["released_port"] and owner["exit_code"] == 0 and owner["source_unchanged"]
    assert full["observed_turn_submissions"] == 1 and full["app_close"]["exit_code"] == 0 and full["app_close"]["readers_joined"]
    assert app_job["active_processes"] == 0
    draft = [c for c in calls if c["status"] == "previewed"]
    saves = [c for c in calls if c["status"] == "saved"]
    reverts = [c for c in calls if c["status"] == "reverted"]
    files = list((leaf / "delivery").glob("*.blend"))
    root = PREVIOUS / "independent_capture_001/wind"
    reg = read(root / "before/JOB.json")["registration"]
    expected = target[0] if isinstance(target,tuple) else "before"
    result = {"actual_doses":[c["body"]["strength"] for c in draft], "distinct_draft_geometries":len({c["body"]["evaluated_geometry_sha256"] for c in draft}),
              "accepted_saves":len(saves), "reverted":len(reverts), "delivered_files":len(files)}
    with np.load(root / "before/NATIVE.npz") as base, np.load(root / expected / "NATIVE.npz") as reference, np.load(leaf / "NATIVE_AFTER_MODEL.npz") as live:
        assert base["triangles"][reg["source_triangle"]].tolist() == reg["source_vertices"]
        assert np.array_equal(live["coords"], reference["local"]) and np.array_equal(live["matrix"], base["matrix"])
        moved = set(np.flatnonzero(np.any(live["coords"] != base["local"], axis=1)).tolist())
        protected = set().union(*reg["hard_regions"].values())
        assert moved <= set(reg["transition_vertices"]) and moved.isdisjoint(protected)
        result["final_moved_vertices"] = len(moved)
        if target is None:
            assert not draft and not saves and not files and not moved and not app["profiles"]
            assert len(app["images"]) == 1 and app["natural_observation"] is not None
            result["source_region_image_reaching_model"] = app["natural_observation"]
        else:
            assert len(draft) == 1 and len(app["profiles"]) == 1
            prof_call, measured_ns, answer = app["profiles"][0]
            preview = draft[0]["body"]
            proof = answer["local_profile"]
            identity = preview["preview_ref"]
            assert answer["preview_ref"] == proof["binding"]["preview_ref"] == identity
            assert proof["binding"]["current_geometry_sha256"] == preview["evaluated_geometry_sha256"]
            cut = proof["sections"]["horizontal_radius_div_2"]
            choice, = reverts if target == "obstructed" else saves
            assert choice["args"]["preview_ref"] == identity and measured_ns <= choice["app_start"]
            result.update(profile_call=prof_call,evidence_s=(measured_ns-app["posted"])/1e9,choice_s=(choice["app_start"]-app["posted"])/1e9)
            contact = answer["checks"]["contact_and_face_orientation"]
            assert contact["status"] == "pass" and contact["flips"]["checked"] == 138 and contact["contacts"]["new_penetration_count"] == 0
            if target == "obstructed":
                assert not saves and not files and not moved and cut["status"] == "unknown"
                assert all(cut[end]["reason"] == "foreign_first_layer" for end in ("before","after"))
                hits = {v["offset_mm"]:v["visible_top"] for v in read(leaf / "REAL_FIRST_HITS.json")["rays"]}
                assert all(hits[k] == reg["object_name"] for k in (-3.5, -1.75, 0, 1.75, 3.5)) and hits[0.87] != hits[0]
                assert read(leaf / "NATIVE_BEFORE.json")["response"] == read(leaf / "NATIVE_AFTER_MODEL.json")["response"]
                result["shape_status"] = "unknown_and_reverted"
            else:
                cold = leaf / "cold_geometry"
                reopened = read(cold / "NATIVE_REOPEN.json")
                assert check_pin(reopened["input"]) == files[0] and len(files) == len(saves) == 1
                assert reopened["input"]["sha256"] == choice["body"]["saved_sha256"]
                assert reopened["pid"] != owner["pid"] and read(cold / "CLOSED.json")["exit_code"] == 0
                keys = reopened["key_exercise"]
                assert keys["restored_geometry_exact"] and (keys["reopened_initial_value"],keys["disabled_value_used"],keys["restored_value"]) == (1,0,1)
                assert len(moved) == 59 and draft[0]["body"]["strength"] == expected and not reverts
                with np.load(cold / "NATIVE.npz") as native, np.load(cold / "SHAPE_KEYS.npz") as key_file:
                    for field in ("local","world","triangles","polygons","triangle_loops","material_slots","matrix","native_base"):
                        assert np.array_equal(native[field],reference[field])
                    keys = key_file["key_coordinates"]
                    assert np.array_equal(keys[0],base["local"]) and np.array_equal(keys[1],native["local"])
                    weights = list(map(Fraction,reg["barycentric"]))
                    anchor = [sum(w*Fraction(float(v)) for w,v in zip(weights,col))/sum(weights) for col in base["world"][reg["source_vertices"]].T]
                    sag = proof_from_mesh(native,reg,anchor)
                    assert abs(sag - cut["after"]["center_sag_mm"]) < 1e-7 and target[1]+.008 <= sag <= target[2]-.008
                    indexes = np.flatnonzero(np.isin(native["triangles"],list(moved)).any(axis=1))
                    assert len(indexes) == 138
                    def normals(world):
                        t = world[native["triangles"][indexes]]
                        return np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0])
                    assert np.all(np.einsum("ij,ij->i",normals(base["world"]),normals(native["world"])) > 0)
                pictures = {}
                for view in ("target_angle","portrait"):
                    for stage in ("before","saved"):
                        role = view + "_" + ("preview" if stage == "saved" else stage)
                        key = digest(cold / f"{view}_{stage}.png")
                        view_calls = [c for c in calls if c["status"] == "preview_view" and c["body"]["preview_ref"] == identity and key in c["pictures"]
                                      and any(i["role"] == role and i["sha256"] == key for i in c["body"]["images"])]
                        assert view_calls and any(c["app_end"] <= clock <= choice["app_start"] and got == key
                                                 for c in view_calls for clock,got,_ in app["images"])
                        pictures[role] = key
                assert any(c["status"] == "verified" and c["args"]["operation_id"] == choice["args"]["operation_id"] for c in calls)
                assert sum(digest(f) == choice["body"]["saved_sha256"] for f in (ROOT/"scoring/final_001/model_files").glob("*/*.blend")) == 1
                result.update(center_below_chord_mm=sag,guard_mm=.008,in_range=True,independent_reopen_views=pictures,checked_changed_faces=138)
    errors = Counter(c["op"] for c in calls if c["is_error"])
    return {"arm":arm,"entry":diagnostic,"outcome":result,"calls":len(calls),"errors":dict(errors),
            "model_images":len(app["images"]),"model_bytes":sum(n for _,_,n in app["images"]),
            "seconds_to_final":(app["final_ns"]-app["posted"])/1e9,"whole_seconds":(full["ended_ns"]-full["began_ns"])/1e9,
            "tokens":{k:app["usage"][k] for k in ("inputTokens","cachedInputTokens","outputTokens","reasoningOutputTokens")},
            "prompt":app["prompt"][0]["text"],"thread":app["thread"]}


def main():
    seal = verify_inventory()
    previous_index = PREVIOUS / "RAW_INVENTORY.json"
    assert digest(previous_index) == "76f25754db5b5b596544558385d3b030c47653ef33047ce6162668d74250b743"
    previous = {r["relative"].replace("\\","/"):r for r in read(previous_index)["files"]}
    for filename in ("before/JOB.json","before/NATIVE.npz","subtle/NATIVE.npz","light/NATIVE.npz"):
        check_pin(previous["independent_capture_001/wind/" + filename])
    slots = {n:check_slot(SLOTS / n,"stock" if n == "s01" else "candidate",target,seal) for n,target in PLAN.items()}
    assert len({s["thread"] for s in slots.values()}) == len(slots)
    assert slots["s01"]["prompt"] == slots["s03"]["prompt"] and slots["s02"]["prompt"] == slots["s04"]["prompt"]
    assert slots["s01"]["outcome"]["source_region_image_reaching_model"]["png_sha256"] == slots["s03"]["outcome"]["source_region_image_reaching_model"]["png_sha256"]
    assert slots["s02"]["prompt"].replace("0.20–0.40","0.04–0.10") == slots["s05"]["prompt"]
    errors = Counter()
    for row in slots.values():
        errors.update(row["errors"])
    totals = {"calls":sum(v["calls"] for v in slots.values()),"errors_by_operation":dict(errors),"errors":sum(errors.values()),
              "bind_attempts":sum(v["entry"]["binds"] for v in slots.values()),
              "all_five_missing_layer":all(v["entry"]["first_missing"] == "layer" for v in slots.values()),
              "first_would_pass_arguments_with_layer_only":sum(v["entry"]["first_evidence_is_region_id"] for v in slots.values()),
              "actual_adaptive_no_trials":sum(len(v["entry"]["automatic_fit_no_trial"]) for v in slots.values()),
              "input_output":{key:sum(s["tokens"][key] for s in slots.values()) for key in slots["s01"]["tokens"]}}
    assert sum(len(s["entry"]["fixed_preview_refused_under_automatic_fit_scope"]) for s in slots.values()) == 3
    record = {"delivery":DELIVERY,"inventory":seal,"formal_slots":slots,"totals":totals,
              "limits":"No new Blender session or model run. Parser-only counterfactuals use original inputs and make no host request. Appearance remains for the user."}
    (HERE / "RESULTS.json").write_bytes((json.dumps(record,indent=2,ensure_ascii=False)+"\n").encode())
    print(json.dumps(totals,ensure_ascii=False))


if __name__ == "__main__":
    main()
