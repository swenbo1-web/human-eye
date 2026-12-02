"""Independent read-only acceptance of the 039 calls, model inputs, saved meshes and an occluded patch."""
from base64 import b64decode
from collections import Counter
from fractions import Fraction
from hashlib import sha1, sha256
from pathlib import Path
import json
import sys
import tarfile

import numpy as np
from PIL import Image

from hidden_patch import check_panel, face_control

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_stroke_choice_038_review"))
from verify038 import check_pin, digest, git, messages, read, read_calls, section

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-ORDINARY-INTENT-039")
DELIVERY = "0207d9ed42bba621088ea881fe875386b820dc13"
START = "5fe86896adcdf340d0bab300e00812e16f62053f"
FOLDER = "verification/m6_plugin_refine_ordinary_intent_039"
INVENTORY = "c2ce340ae704a4bbdbc019f7d65d24eeb161fab7eb553879e1b6ddc20cb2da50"
ARMS = {"A": ("stock", "587f2c8a834b3124ec07922286b167f545c9079c"),
        "B": ("candidate_fixed", "194ea4812286e86ad79eb484a83a737e4d4c16ea")}


def integrity():
    evidence = json.loads(git("show", f"{DELIVERY}:{FOLDER}/EVIDENCE.json"))
    assert evidence["parent"] == START and git("merge-base", "--is-ancestor", START, DELIVERY) == b""
    assert git("rev-parse", DELIVERY + "^").decode().strip() == ARMS["B"][1]
    assert git("rev-parse", evidence["contract"]).strip() == b"57df62c2c8450c741960714c7e8d6a9c313aea28"
    for pin in evidence["source_files"]:
        assert check_pin(pin).read_bytes() == git("show", f"{DELIVERY}:{FOLDER}/{pin['relative']}")
    manifest = check_pin(evidence["inventory"])
    assert manifest == ROOT / "RAW_INVENTORY.json" and digest(manifest) == INVENTORY
    index = read(manifest)
    seen = set()
    for v in index["files"]:
        path = check_pin(v).resolve()
        assert path == (ROOT / v["relative"]).resolve() and path.is_relative_to(ROOT.resolve()) and path not in seen
        seen.add(path)
    assert len(seen) == index["entries"] == 4483
    assert sum(v["bytes"] for v in index["files"]) == index["file_bytes"]
    for pin in evidence["primary_evidence"].values():
        assert check_pin(pin).resolve() in seen
    arms = {}
    for name, (subdir, commit) in ARMS.items():
        folder = ROOT / subdir
        pack = read(folder / "PRODUCT.json")
        identity = pack["product"]["identity"]
        assert pack["commit"] == pack["product"]["commit"] == commit
        blobs = {}
        for row in git("ls-tree", "-r", "-z", commit).split(b"\0"):
            if row:
                meta, filename = row.split(b"\t", 1)
                blobs[filename.decode()] = meta.split()[2].decode()
        with tarfile.open(check_pin(pack["archive"])) as archive:
            for file in identity["source_files"]:
                filename = file["path"]
                data = archive.extractfile(filename).read()
                assert (folder / "src" / filename).read_bytes() == data and sha256(data).hexdigest() == file["sha256"]
                assert sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest() == blobs[filename]
        arms[name] = {"commit":commit, "sources":len(identity["source_files"]), "sha256":identity["source_sha256"]}
    return {"files":len(seen), "bytes":index["file_bytes"], "sha256":INVENTORY, "arms":arms}


def app_input(folder, calls):
    turn = read(folder / "turn_1/TURN.json")
    prompt = read(folder / "turn_1/PROMPT.json")
    sent, = [m for m in messages(folder / "app_protocol/TX.jsonl") if m.get("method") == "turn/start"]
    assert sent["params"] == prompt and prompt["model"] == "gpt-5.6-sol" and prompt["effort"] == "medium"
    start, end, outer = [], {}, {}
    images, reports = [], []
    final, usage, offset = None, None, 0
    clocks = messages(folder / "app_protocol/RX_TIMES.jsonl")
    with (folder / "app_protocol/RX.jsonl").open("rb") as stream:
        for at, line in zip(clocks, stream, strict=True):
            assert (at["offset"], at["bytes"]) == (offset, len(line))
            offset += len(line)
            event = json.loads(line)
            params = event.get("params", {})
            if params.get("threadId") != prompt["threadId"]:
                continue
            typ, clock = event["method"], at["at_ns"]
            if typ == "turn/completed":
                assert params["turn"]["id"] == turn["turn_id"] and params["turn"]["status"] == "completed"
                assert clock == turn["turn_terminal_ns"]
            if params.get("turnId") != turn["turn_id"]:
                continue
            item = params.get("item", {})
            kind = item.get("type")
            if kind == "mcpToolCall":
                if typ == "item/started":
                    start.append((clock, item))
                if typ == "item/completed":
                    end[item["id"]] = clock, item
            if typ == "thread/tokenUsage/updated":
                usage = params["tokenUsage"]["total"]
            if typ == "item/completed" and kind == "agentMessage" and item.get("phase") == "final_answer":
                assert final is None and clock == turn["final_ns"]
                final = item["text"].strip()
            if typ != "rawResponseItem/completed":
                continue
            if kind in ("custom_tool_call", "function_call"):
                outer[item["call_id"]] = clock
            elif kind in ("custom_tool_call_output", "function_call_output") and isinstance(item["output"], list):
                owned = [c for c in calls if outer[item["call_id"]] <= c["start"] <= c["end"] <= clock]
                for part in item["output"]:
                    if part["type"] == "input_image":
                        head, data = part["image_url"].split(",", 1)
                        assert head == "data:image/png;base64"
                        image = b64decode(data, validate=True)
                        h = sha256(image).hexdigest()
                        offered = [c["i"] for c in owned if h in c["pictures"]]
                        assert image.startswith(b"\x89PNG\r\n\x1a\n") and offered
                        images.append((clock, h, len(image), offered))
                    if part["type"] == "input_text":
                        try:
                            body = json.loads(part["text"])
                        except ValueError:
                            continue
                        matches = [c for c in owned if c["body"] == body and
                                   c["status"] in ("reviewed", "target_depth_unknown")]
                        if matches:
                            reports.append((clock, matches[0]))
    assert final == (folder / "turn_1/FINAL.txt").read_text("utf-8-sig").strip() and usage
    assert len(start) == len(end) == len(calls)
    for c, (time, item) in zip(calls, start, strict=True):
        stop, completed = end[item["id"]]
        assert item["arguments"] == c["args"] and item["tool"] == c["name"] and time <= c["start"] <= c["end"] <= stop
        assert (completed["status"] == "failed") == c["is_error"]
        c["app_start"], c["app_end"] = time, stop
    assert reports
    return turn["posted_ns"], turn["final_ns"], images, reports, usage


def history():
    runs = ROOT / "historical_replay/actual_001"
    summary = read(runs / "RESULT.json")
    checked, no_change, rejected_bind_notes, delta = 0, 0, 0, []
    for slot, rows in summary["pairs"].items():
        native = []
        for arm in ARMS:
            ref = summary["paths"][slot + "_" + arm]
            path = check_pin(ref)
            replay = read(path)
            assert replay["status"] == "pass" and not replay["protection_broken"]
            packets = []
            for c in replay["calls"]:
                pos = c["ordinal"]
                packet = read(path.parent / f"CALL_{pos:02d}.json")
                assert c["known_fields_match_original"] and packet["body"]["status"] == c["original_status"]
                assert packet["full_reply_utf8_bytes"] == c["text_utf8_bytes"]
                if c["class"] in ("no_repair", "cross_intent"):
                    b, a = [read(path.parent / f"CALL_{pos:02d}_NATIVE_{t}.json") for t in ("BEFORE","AFTER")]
                    assert b["response"] == a["response"]
                    no_change += 1
                packets.append((packet, c["stable_visible_fields"]))
                checked += 1
            native.append(packets)
        for (a, sa), (b, sb), scored in zip(*native, rows, strict=True):
            assert all(k in sb and sb[k] == v for k,v in sa.items())
            assert a["is_error"] == b["is_error"]
            if set(sb) != set(sa):
                assert set(sb)-set(sa) == {"writes"} and sb["writes"] == 0 and a["arguments"]["op"] == "bind" and a["is_error"]
                rejected_bind_notes += 1
            size = b["full_reply_utf8_bytes"] - a["full_reply_utf8_bytes"]
            assert size == scored["actual_response_delta_utf8"] and size <= 4096
            delta.append(size)
    assert (checked, no_change) == (184, 14)
    return {"calls":checked,"unchanged_native_refusals":no_change,"new_zero_write_notes_on_old_bind_errors":rejected_bind_notes,
            "max_replay_text_delta_bytes":max(delta)}


def profile(before, after, reg, actual, family):
    order = [0,1,2] if family == "wind" else [2,0,1]
    assert reg["view_direction_outward"][order[0]] == 1 and reg["units_m"] == 1
    native = reg["source_triangle"]
    faces, mat = before["triangles"], before["material_slots"]
    weights = list(map(Fraction, reg["barycentric"]))
    anchor = [sum(w*Fraction(float(v)) for w,v in zip(weights,col)) / sum(weights)
              for col in before["world"][faces[native]][:,order].T]
    assert faces[native].tolist() == reg["source_vertices"]
    hard = set().union(*reg["hard_regions"].values())
    results = {}
    for axis, label in ((1,"horizontal"),(2,"vertical")):
        for divisor in (2,4):
            key = f"{label}_radius_div_{divisor}"
            pair = []
            for mesh, stage in ((before,"before"),(after,"after")):
                cut = section(mesh["world"][:,order], faces, mat, anchor, axis,
                              Fraction(str(reg["max_radius_m"])) / divisor, native, set(reg["transition_vertices"]), hard)
                if cut["status"] == "sampled_subject_surface":
                    value = cut["offset_from_endpoint_line_mm"]
                    assert actual[key]["status"] == "measured"
                    assert abs(value - actual[key][stage]["center_sag_mm"]) < .000001
                    pair.append(value)
                else:
                    assert actual[key]["status"] == "unknown"
                    pair.append(None)
            results[key] = pair
    return results


def saved_file(folder, reg, calls, model_images, proof, family):
    ink, = [c for c in calls if c["status"] == "previewed"]
    save, = [c for c in calls if c["status"] == "saved"]
    assert any(c["status"] == "verified" and c["args"]["operation_id"] == save["args"]["operation_id"] for c in calls)
    review = proof[1]["body"]
    active = ink["body"]["preview_ref"]
    assert review["preview_ref"] == save["args"]["preview_ref"] == active
    binding = review["local_profile"]["binding"]
    assert binding["preview_ref"] == active and binding["current_geometry_sha256"] == ink["body"]["evaluated_geometry_sha256"]
    assert proof[0] <= save["app_start"] and review["checks"]["status"] == "pass"
    cold = folder / "cold_geometry"
    reopened = read(cold / "NATIVE_REOPEN.json")
    file, = list((folder / "delivery").glob("*.blend"))
    assert file == check_pin(reopened["input"]) and reopened["input"]["sha256"] == save["body"]["saved_sha256"]
    assert reopened["pid"] != read(folder / "OWNER_EXIT.json")["pid"] and read(cold / "CLOSED.json")["exit_code"] == 0
    exercise = reopened["key_exercise"]
    assert (exercise["reopened_initial_value"],exercise["disabled_value_used"],exercise["restored_value"]) == (1,0,1)
    assert exercise["restored_geometry_exact"]
    with np.load(folder / "cold_before/NATIVE.npz") as b, np.load(check_pin(read(cold/"NATIVE.json")["array_file"])) as a, \
         np.load(check_pin(reopened["mesh_input_arrays"])) as effective, \
         np.load(folder / "NATIVE_BEFORE.npz") as live_b, np.load(folder / "NATIVE_AFTER_MODEL.npz") as live_a, \
         np.load(check_pin(reopened["key_coordinates"])) as keys:
        for k, v in (("points","local"),("base","native_base"),("native_triangles","triangles"),("matrix_world","matrix")):
            assert np.array_equal(effective[k],a[v])
        for field in ("world","local","triangles","matrix"):
            assert np.array_equal(b[field],live_b[field]) and np.array_equal(a[field],live_a[field])
        for field in ("polygons","triangles","triangle_loops","material_slots","matrix","native_base"):
            assert np.array_equal(b[field],a[field])
        assert np.array_equal(b["local"],keys["key_coordinates"][0]) and np.array_equal(a["local"],keys["key_coordinates"][1])
        moved = np.flatnonzero(np.any(b["local"] != a["local"],axis=1))
        protected = set().union(*reg["hard_regions"].values())
        assert not set(moved)&protected and set(moved)<=set(reg["transition_vertices"])
        assert len(moved) == ink["body"]["affected_control_vertices"]
        changed = a["triangles"][np.any(np.isin(a["triangles"],moved),axis=1)]
        def normals(world):
            tri = world[changed]
            return np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0])
        assert np.all(np.einsum("ij,ij->i",normals(a["world"]),normals(b["world"])) > 0)
        measured = profile(b, a, reg, review["local_profile"]["sections"], family)
    facts = review["checks"]["contact_and_face_orientation"]
    assert facts["changed_face_count"] == len(changed) and facts["status"] == "pass"
    assert facts["contacts"]["new_penetration_count"] == facts["contacts"]["unknown_pair_count"] == 0
    numerical = {}
    acquired = []
    for view in ("front","target_angle","portrait"):
        parts = []
        for stage, role in (("before","before"),("saved","preview")):
            fp = cold / f"{view}_{stage}.png"
            h = digest(fp)
            matching = {c["i"] for c in calls if c["status"] == "preview_view" and c["body"]["preview_ref"] == active
                        and any(v["role"] == f"{view}_{role}" and v["sha256"] == h for v in c["body"]["images"])}
            times = [at for at,value,_,owners in model_images if h == value and matching.intersection(owners) and at < save["app_start"]]
            assert times
            if view != "front":
                acquired.append(min(times))
            with Image.open(fp) as image:
                parts.append(np.array(image.convert("RGB"),dtype=np.int16))
        diff = np.abs(parts[0] - parts[1]).max(axis=2)
        numerical[view] = {"max_8bit_channel_delta":int(diff.max()),"pixels_delta_at_least_four":int(np.count_nonzero(diff>=4))}
    return {"trial":ink["args"]["strength"], "moved":len(moved), "changed_faces":len(changed), "protected_moves":0,
            "moves_outside_permission":0,"sections_before_after_mm":measured,"flips":0,
            "contacts_checked_by_original":facts["contacts"]["eligible_pairs"],"rgb":numerical,
            "images_and_profile_before_save":True,"when_complete_ns":max([proof[0],*acquired]),
            "fixed_positions_derived_normal_max_degrees":review["checks"]["max_evaluated_normal_delta_deg_on_fixed_positions"]}


def formal(arm, family, slot, seal):
    path = ROOT / "runtime/formal_001" / slot
    actual = read(path / "RESULT.json")
    assert actual["arm"] == arm and actual["observed_turn_submissions"] == 1 and actual["app_close"]["exit_code"] == 0
    owner = read(path / "OWNER_EXIT.json")
    assert owner["process_reaped"] and owner["released_port"] and owner["exit_code"] == 0 and owner["source_unchanged"]
    assert read(path / "APP_CPU.json")["active_processes"] == 0 and actual["app_close"]["readers_joined"]
    calls = read_calls(path,seal["arms"][arm]["sha256"])
    posted, end, pictures, evidence, tokens = app_input(path,calls)
    proof, = evidence
    reg = read(path / "LIVE_PROFILE_039.json")["local_refine"]["registration"]
    source = next(c for c in calls if c["body"].get("region_ref",{}).get("source_triangle_indices") == [reg["source_triangle"]])
    assert source["body"]["result_kind"] == "source_region"
    first_region = next(c for c in calls if c["args"].get("query",{}).get("mode") == "source_region")
    assert first_region["is_error"] and first_region["args"]["query"].get("requested_facts") in (None,[])
    choices = source["body"].get("next_actions",{})
    if arm == "B":
        assert set(choices) == {"bind_lift_dent","bind_repair_dent"}
        action = choices["bind_repair_dent" if slot == "s04" else "bind_lift_dent"]
        assert any(c["status"] == "bound" and c["args"] == action["arguments"] for c in calls)
    if slot == "s04":
        assert proof[1]["status"] == "target_depth_unknown" and not any(c["op"] in ("preview","commit") for c in calls)
        assert not list((path / "delivery").glob("*.blend"))
        assert read(path/"NATIVE_BEFORE.json")["response"] == read(path/"NATIVE_AFTER_MODEL.json")["response"]
        with np.load(path/"NATIVE_BEFORE.npz") as b, np.load(path/"NATIVE_AFTER_MODEL.npz") as a:
            assert all(np.array_equal(a[k],b[k]) for k in b)
        ring = proof[1]["body"]["current_ring_estimate"]
        assert ring["status"] == "insufficient_evidence" and ring["anchor_gap_mm"] < ring["minimum_resolvable_gap_mm"]
        assert proof[1]["body"]["writes"] == 0 and proof[1]["body"]["target_depth_mm"] is None
        result = {"read_only":True,"moved":0,"files":0,"anchor_estimate_mm":ring["anchor_gap_mm"],
                  "resolution_mm":ring["minimum_resolvable_gap_mm"],"when_complete_ns":proof[0]}
    else:
        result = saved_file(path,reg,calls,pictures,proof,family)
        bound = next(c for c in calls if c["status"] == "bound" and c["args"]["goal"] == "lift_dent")
        result["seconds_from_source_to_bind_sent_app"] = (bound["app_start"]-source["app_end"])/1e9
    result["evidence_seconds"] = (result.pop("when_complete_ns") - posted)/1e9
    return {"arm":arm,"family":family,"calls":len(calls),"errors":sum(c["is_error"] for c in calls),
            "binds":sum(c["op"]=="bind" for c in calls),"rejected_binds":sum(c["op"]=="bind" and c["is_error"] for c in calls),
            "images":len(pictures),"image_bytes":sum(n for _,_,n,_ in pictures),"tokens":tokens,
            "final_seconds":(end-posted)/1e9,"whole_seconds":(actual["ended_ns"]-actual["began_ns"])/1e9,
            "outcome":result}


def main():
    seal = integrity()
    frozen = read(ROOT / "intake/FROZEN.json")
    assert frozen["order"] == ["s01","s02","s03","s04"]
    assert check_pin(frozen["slots"]["s01"]["prompt"]).read_bytes() == check_pin(frozen["slots"]["s02"]["prompt"]).read_bytes()
    for v in frozen["assets"].values():
        for pin in v.values():
            check_pin(pin)
    slots = {k:formal(v["arm"],v["family"],k,seal) for k,v in frozen["slots"].items()}
    total = {k:sum(s[k] for s in slots.values()) for k in ("calls","errors","images","image_bytes","binds","rejected_binds")}
    usage = Counter()
    for s in slots.values():
        usage.update(s["tokens"])
    output = {"delivery":DELIVERY,"integrity":seal,"history":history(),"formal":slots,"totals":total,"usage":dict(usage),
              "archived_occluded_surface":check_panel(ROOT),"prospective_face_control":face_control(ROOT),
              "scope":"Offline review of original wires and native data; no new artist, model or Blender run. Native contact results come from the original engine."}
    (HERE / "RESULTS.json").write_bytes((json.dumps(output,indent=2,ensure_ascii=False)+"\n").encode())
    print(json.dumps({"totals":total,"files":seal["files"],"hidden_movement_mm":output["archived_occluded_surface"]["same_material_point_outward_change_mm"]}))


if __name__ == "__main__":
    main()
