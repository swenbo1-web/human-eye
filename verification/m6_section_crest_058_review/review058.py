"""Independently audit the Fengchi section maxima, ordinary responses and model intake."""
import argparse
import hashlib
import json
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_paired_point_detail_057_review"))
import review057 as previous

wire, geometry, read = previous.wire, previous.geometry, previous.read
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-SECTION-CREST-058")
BASE = previous.PRODUCT
PRODUCT = "a3e5d32f8a7038c196ceac1831bf3fa0ae393049"
DELIVERY = "a84c5812a8ac22ccc1f1fdf6c11010820f2a9602"
INVENTORY = "ac0ea8247a71cd65dc1f7cb75845a3ba01b31b0487777042ae32dd0ec3629bc3"
CONTRACT = HERE.parents[1] / "docs/M6_PLUGIN_REFINE_SECTION_CREST_058_TASK.md"


def inventory_and_source():
    path = ROOT / "RAW_INVENTORY.json"
    assert wire.digest(path) == INVENTORY
    rows = read(path)["files"]
    assert len(rows) == len({r["relative"] for r in rows}) == 1382
    for row in rows:
        file = (ROOT / row["relative"]).resolve()
        assert file.is_relative_to(ROOT.resolve()) and file == Path(row["path"]).resolve()
        assert file.stat().st_size == row["bytes"] and wire.digest(file) == row["sha256"], file
    total = sum(r["bytes"] for r in rows)
    assert total == read(path)["file_bytes"] == 570648993
    src = ROOT / "candidate_B/src"
    manifest = read(ROOT / "candidate_B/PRODUCT.json")["product"]
    assert manifest["commit"] == PRODUCT
    listed = {r["path"]: r["sha256"] for r in manifest["identity"]["source_files"]}
    assert listed == {p.relative_to(src).as_posix(): wire.digest(p) for p in src.rglob("*.py")}
    files = [*listed, "pyproject.toml"]
    tree = subprocess.check_output(["git", "ls-tree", "-r", "-z", "--full-tree", PRODUCT], cwd=HERE)
    git_ids = {}
    for record in tree.rstrip(b"\0").split(b"\0"):
        meta, name = record.split(b"\t", 1)
        git_ids[name.decode()] = meta.split()[-1].decode()
    for name in files:
        data = (src / name).read_bytes()
        assert hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest() == git_ids[name], name
    assert len(files) == manifest["module_count"] == 175
    return {"files": len(rows), "bytes": total, "inventory_sha256": INVENTORY, "git_source_files": len(files),
            "source_sha256": manifest["identity"]["source_sha256"]}


def ordinary(batch, case):
    leaf = ROOT / "preflight" / batch / case
    previous.custody(leaf, BASE if batch == "base_001" else PRODUCT)
    tx, frames = wire.app(leaf)
    assert not any(e["method"] == "turn/start" for e in tx)
    req, = [e for e in tx if e["method"] == "mcpServer/tool/call"]
    res, = [e["result"] for _, e in frames if e.get("id") == req["id"]]
    text = res["content"][0]["text"]
    return leaf, json.loads(text), len(text.encode("utf-8"))


def check_source(mesh, center, side, sign, sample):
    u = sample["offset_from_center_mm"]
    source = sample["source"]
    face, weights = source["source_triangle"], np.asarray(source["barycentric"])
    assert mesh.faces[face].tolist() == source["source_vertices"] and mesh.polygons[face] == source["source_polygon"]
    assert mesh.slots[face] == source["material_slot"] and min(weights) >= -1e-7 and abs(sum(weights) - 1) < 1e-7
    point = weights @ mesh.xyz[mesh.faces[face]]
    y, z = center[0] + sign*u/1000, center[1]
    np.testing.assert_allclose(point, [mesh.depth("front", y, z), y, z], atol=1e-8, rtol=0)
    x2, y2, z2 = point @ mesh.axes[side]
    assert abs(mesh.depth(side, y2, z2) - x2) < 1e-8
    assert abs(mesh.height(center, u, 0, sign) - sample["outward_above_own_chord_mm"]) < 1e-8
    return point


def native_sections():
    _, centers, _, perturbations = geometry.registration()
    sections = {}
    for case in ("light", "balanced", "subtle"):
        leaf, body, size = ordinary("candidate_001", case)
        result = body["opposite_eye_comparison"]
        section, patch = result["section"], result["patch"]
        assert (patch["status"], patch["valid"], patch["total"]) == ("unknown", 251, 377)
        mesh = geometry.Native(leaf/"profile_endpoints/current.npz", read(leaf/"OPPOSITE_EYE_DOSSIER.json")["angle_world"])
        target, reference = centers["target"], centers["reference"]
        sag_gap = mesh.height(reference, 0, 0, -1) - mesh.height(target, 0, 0, 1)
        assert abs(sag_gap - section["target_excess_sag_mm"]) < 1e-8
        row = {"file_sha256": wire.digest(leaf/"native/input.blend"), "app_body_bytes": size,
               "central_excess_sag_mm": sag_gap, "work": result["work"], "native_measurement_ns": result["wall_ns"]}
        for side, sign in (("target", 1), ("reference", -1)):
            center = centers[side]
            peak = section[side]["nasal_half_maximum"]
            native = previous.half_section_maximum(mesh, center, sign)
            assert abs(peak["offset_from_center_mm"] - native["toward_temple_mm"]) < 1e-8
            assert abs(peak["outward_above_own_chord_mm"] - native["height_mm"]) < 1e-8 and peak["unique"]
            point = check_source(mesh, center, side, sign, peak)
            row[side] = {"height_mm": native["height_mm"], "toward_nose_mm": -native["toward_temple_mm"],
                         "native_face": peak["source"]["source_triangle"], "location": peak["location"]}
            crest = section[side]["nasal_crest"]
            if side == "reference":
                assert peak["location"] == "center_boundary" and peak["toward_nose_mm"] == 0
                assert crest == {"status":"unknown", "reason":"maximum_at_center_boundary"}
            else:
                assert peak["location"] == "interior" and crest["status"] == "measured"
                drops = {}
                for direction, flank in crest["flanks"].items():
                    check_source(mesh, center, side, sign, flank)
                    drop = native["height_mm"] - flank["outward_above_own_chord_mm"]
                    assert abs(drop - flank["drop_mm"]) < 1e-8 and drop > section["numeric_resolution_mm"]
                    assert (flank["toward_nose_mm"] > peak["toward_nose_mm"]) == (direction == "toward_nose")
                    drops[direction] = drop
                row[side]["flank_drops_mm"] = drops
                if case == "balanced":
                    main, alternate = mesh.faces[50566], mesh.faces[50588]
                    shared = sorted(set(main) & set(alternate))
                    assert len(shared) == 2
                    a, b = mesh.xyz[shared]
                    t = np.dot(point-a,b-a)/np.dot(b-a,b-a)
                    assert 0 <= t <= 1 and np.linalg.norm(a+t*(b-a)-point) < 1e-8
                    row[side]["also_on_neighbor_face"] = 50588
        sections[case] = row
    leaf, old, size = ordinary("base_001", "light")
    mesh = geometry.Native(leaf/"profile_endpoints/current.npz", read(leaf/"OPPOSITE_EYE_DOSSIER.json")["angle_world"])
    comparison = old["opposite_eye_comparison"]
    original = comparison["section"]["reference"]["nasal_crest"]
    check_source(mesh, centers["reference"], "reference", -1, original)
    probes = [{"toward_nose_mm": u, "height_mm": mesh.height(centers["reference"], -u, 0, -1)}
              for u in (3.100, 2.729, 2.250, .125, 0.)]
    assert probes[1]["height_mm"] > max(probes[i]["height_mm"] for i in (0,2)) + .008
    assert probes[3]["height_mm"] > original["outward_above_own_chord_mm"] + .016
    light, balanced = sections["light"], sections["balanced"]
    assert abs(light["central_excess_sag_mm"] - balanced["central_excess_sag_mm"]) < 1e-10
    h, l, b = (light["reference"]["height_mm"], light["target"]["height_mm"], balanced["target"]["height_mm"])
    # A front-only scout expresses why the preference question fixes the registration.
    # It does not certify a new registration, material membership or an aesthetic target.
    positions = np.unique(perturbations, axis=0)
    raw = [previous.half_section_maximum(mesh, p, -1)["height_mm"] for p in positions]
    return {"saved_stages": sections, "old_reported_reference_mm": original["outward_above_own_chord_mm"],
            "old_payload_bytes": size, "old_native_measurement_ns": comparison["wall_ns"],
            "reference_probe_points": probes,
            "nominal_draft_choice": {"height_lowering_mm":l-b, "absolute_height_gap_light_mm":abs(l-h),
                                     "absolute_height_gap_balanced_mm":abs(b-h)},
            "front_only_scout_unqualified": {"unique_positions":len(raw), "min_mm":min(raw), "max_mm":max(raw),
                                             "closer_to_balanced_height":int(sum(abs(x-b)<abs(x-l) for x in raw))}}


def regressions():
    out = {}
    for case in ("selected_point", "same"):
        leaf, body, _ = ordinary("candidate_001", case)
        out[case] = previous.grid(leaf, body)
    assert out["same"]["max_native_error_mm"] == 0
    for batch, case in (("candidate_001","foreground"), ("candidate_001","foreign"), ("paired_foreground_001","foreground")):
        _, body, _ = ordinary(batch, case)
        assert body["status"] == "unknown"
        item = body.get("opposite_eye_comparison") or body["bilateral_change"]
        assert "point_detail" not in item and "target_excess_sag_mm" not in item.get("section",{})
        if "reference" in item.get("section",{}):
            ref = item["section"]["reference"]
            assert ref["reason"] == "foreign_first_layer" and "nasal_half_maximum" not in ref
            assert item["section"]["target"]["nasal_half_maximum"]["status"] == "measured"
        out[batch+"/"+case] = item.get("reason") or item["section"]["reason"]
    _, photo, _ = ordinary("candidate_001","photo_regression")
    verified = []
    for file in photo["originals_delivery"]["files"]:
        role, path = file["role"], Path(file["path"])
        opened = read(ROOT/"audit/photo_058_after_owner_exit"/(role+"_OPEN.json"))["actual_win_native_decoding"]
        assert wire.digest(path) == file["sha256"] == opened["sha256"] and not opened["administrator_token"]
        with Image.open(path) as image:
            assert image.size == previous.prior.WANTED[role]
            assert hashlib.sha256(image.convert("RGB").tobytes()).hexdigest() == opened["rgb_sha256"]
        verified.append(role)
    assert set(verified) == set(previous.prior.WANTED)
    out["photos_decoded"] = verified
    archive = read(ROOT/"geometry/ARCHIVED_CONSUMERS_001.json")
    archived = archive["050_live_report_replay"]
    stages = {}
    for name, stage in archived.items():
        wire.same_native_bytes(Path(stage["native_before"]["path"]), Path(stage["native_after"]["path"]))
        receipt = Path(stage["wire"]["receipt"]["path"])
        assert wire.digest(receipt) == stage["wire"]["receipt"]["sha256"]
        stages[name] = read(receipt)["body"]["opposite_eye_comparison"]
    compared = 0
    for name, stage in archived.items():
        result = stages[name]
        for basis, selection in stage["meaningful_selections"].items():
            current, original = result["section"], stages[selection["basis"]]["section"]
            delta = original["target_excess_sag_mm"] - current["target_excess_sag_mm"]
            gain = (current["target"]["nasal_crest"]["outward_above_own_chord_mm"]
                    - original["target"]["nasal_crest"]["outward_above_own_chord_mm"])
            assert abs(delta - result["comparison"][basis]["excess_sag_decrease_mm"]) < 1e-8
            assert abs(gain - result["comparison"][basis]["nasal_crest_change_mm"]) < 1e-8
            compared += 1
    assert compared == 8
    plan = archive["051_052_saved_and_plans"]
    a, b = plan["051_052_ordinary_plans"]
    assert all(a["coordinate_derived_limits"].values()) and a["coordinate_derived_limits"] == b["coordinate_derived_limits"]
    for field in ("reported_nasal_crest_height_mm", "reported_center_sag_mm", "reported_full_line_extrema_mm"):
        np.testing.assert_allclose(a[field],b[field],rtol=0,atol=1e-8)
    wire.same_native_bytes(Path(plan["selected_live_array"]["path"]), Path(plan["052_independent_reopened_array"]["path"]))
    with np.load(plan["selected_live_array"]["path"]) as a:
        moved = np.flatnonzero(np.any(a["shape_key_0"] != a["shape_key_1"],axis=1)).tolist()
        assert len(moved) == 56 and moved == plan["052_guard_recompute"]["moved_native_vertices"]
    tests = (ROOT/"audit/PRODUCT_TESTS_001.txt").read_text("utf-8")
    assert "Ran 36 tests in " in tests and tests.strip().endswith("OK")
    out["archival_checks"] = {"live_comparison_fields": compared,"saved_moved_vertices":len(moved),
                              "product_tests_in_original_receipt":36}
    return out


def session(slot, product):
    leaf = ROOT/"formal/formal_001"/slot
    run = previous.custody(leaf, product)
    cfg = read(leaf/"EFFECTIVE_READONLY.json")
    assert (cfg["model"],cfg["reasoning_effort"],cfg["sandbox"]) == ("gpt-5.6-sol","medium","read-only")
    assert len(read(leaf/"VISIBLE_CATALOG.json")["human_eye"]) == 7
    tx, frames = wire.app(leaf)
    user, = [e["params"] for e in tx if e["method"] == "turn/start"]
    assert "> "+user["input"][0]["text"]+"\n" in CONTRACT.read_text("utf-8")
    assert not any(e["method"] == "turn/interrupt" for e in tx)
    turn = read(leaf/"turn_1/TURN.json")
    calls, cap = wire.business(leaf,user["threadId"],turn["turn_id"])
    assert len(calls) == 2 and cap == 12
    group, received, started = {}, {}, {}
    text, visible, pngs = defaultdict(str), [], []
    terminal = final_at = usage = None
    final = (leaf/"turn_1/FINAL.txt").read_text("utf-8").strip()
    for stamp, frame in frames:
        kind, p = frame.get("method"), frame.get("params",{})
        if p.get("threadId") != user["threadId"]:
            continue
        if kind == "turn/completed" and p["turn"]["id"] == turn["turn_id"]:
            terminal = p["turn"]["status"]
        if p.get("turnId") != turn["turn_id"]:
            continue
        item = p.get("item",{})
        if kind == "item/started" and item.get("type") == "mcpToolCall" and item["server"] == "human_eye":
            started[item["id"]] = stamp
        if kind == "rawResponseItem/completed" and item.get("type") == "custom_tool_call":
            group[item["id"]] = item["call_id"]
        if kind == "rawResponseItem/completed" and item.get("type") == "custom_tool_call_output":
            output = item["output"]
            received[item["call_id"]] = (stamp,output)
            if isinstance(output,list):
                pngs.extend(wire.png_key(z["image_url"].split(",",1)[1]) for z in output if z["type"] == "input_image")
        if kind == "item/agentMessage/delta":
            text[p["itemId"]] += p["delta"]
            visible.append((stamp,p["itemId"],text[p["itemId"]]))
        if kind == "item/completed" and item.get("phase") == "final_answer":
            assert text[item["id"]] == item["text"] == final
            final_at = stamp
        if kind == "thread/tokenUsage/updated":
            usage = p["tokenUsage"]["total"]
    assert terminal == "completed" and len(pngs) == 4
    assert Counter(pngs) == Counter(z for c in calls for z in c["pngs"]) and set(started) == {c["id"] for c in calls}
    view, measure = calls
    assert len(view["pngs"]) == 4 and "opposite_eye_comparison" in measure["body"]
    intake, output = received[group[measure["group"]]]
    payload, = [z["text"] for z in output if previous.prior.contains_result(z.get("text",""),measure["body"])]
    assert measure["ledger"]["wire_returned_ns"] <= intake
    sealed = read(ROOT/("audit/"+slot.upper()+"_ASSOCIATED_001.json"))
    verdict = product == PRODUCT
    complete = None
    if verdict:
        marks = read(Path(sealed["blind_seal"]["path"]))["independent_claims"]
        complete = max(next(at for at,i,t in visible if i == marks[k]["item"] and marks[k]["whole_phrase_first_seen"] in t)
                       for k in ("chord","target","reference"))
        assert intake < complete <= final_at and "一路升到中心" in final
    else:
        assert "0.52 mm" in final and "0.222 mm" in final
    def seconds(t):
        return round((t-turn["posted_ns"])/1e9,6) if t is not None else None
    assert abs(seconds(final_at) - sealed["timing_ms"]["final"]/1000) < 1e-6
    return {"calls":len(calls), "model_pngs":len(pngs), "first_scene_s":seconds(started[view["id"]]),
            "measure_in_model_s":seconds(intake), "payload_bytes":len(payload.encode("utf-8")),
            "grounded_highest_location_and_type":verdict,"first_complete_s":seconds(complete),
            "final_s":seconds(final_at), "full_window_s":run["wall_ns"]/1e9, "usage":usage}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path)
    args = parser.parse_args()
    result = {"product":PRODUCT, "delivery":DELIVERY, "inventory":inventory_and_source(),
              "geometry":native_sections(), "regressions":regressions(),
              "model_sessions":[session("s01",BASE),session("s02",PRODUCT)]}
    rendered = json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)+"\n"
    if args.output:
        args.output.write_bytes(rendered.encode("utf-8"))
    else:
        print(rendered,end="")
