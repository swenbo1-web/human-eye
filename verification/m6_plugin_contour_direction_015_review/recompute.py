"""Review the frozen 015 geometry, image crops, actual tool replies and answer clocks."""

import argparse
import base64
import importlib.util
import io
import json
from pathlib import Path
from statistics import median

import numpy as np
from PIL import Image


HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location(
    "local_recheck", HERE.parent / "m6_plugin_local_recheck_014_review/recompute.py"
)
previous = importlib.util.module_from_spec(spec)
spec.loader.exec_module(previous)
prior = previous.prior
images, read, pinned = prior.images, prior.read, prior.pinned

# The earliest streamed end of the complete location, observed shape and adjustment.
# Earlier commentary was inspected separately, including the partial judgment in s07.
ENDINGS = {
    "s01": "才更接近参照", "s02": "收，会更接近参照",
    "s03": "也就是朝身体内侧收", "s04": "将该段朝画面左侧收回",
    "s05": "即肩袖外侧局部外扩", "s06": "略微外扩，更接近参照",
    "s07": "即外侧调整，会更接近参照", "s08": "应向画面左侧略微外扩",
}


def comparison(body):
    entries = [body.get("focus") or {}, *body.get("ranked_candidate_regions", [])]
    facts = [entry["horizontal_comparison"] for entry in entries if "horizontal_comparison" in entry]
    assert len(facts) <= 1
    return facts[0]["relations"][0] if facts else None


def raster_edge(mask, row, bounds, side):
    left, _, right, _ = bounds
    xs = np.flatnonzero(mask[row, left:right])
    assert xs.size and xs[0] > 0 and xs[-1] < right - left - 1
    return int(left + (xs[-1] + 1 if side else xs[0]))


def geometry_case(receipt, inputs, camera, expected):
    first, detail = receipt["stages"]
    first_body, _ = previous.stage_response({**first, "owned_call": first["job"]})
    body, blocks = previous.stage_response({**detail, "owned_call": detail["job"]})
    assert first_body["status"] == body["status"] == expected
    reference = pinned(receipt["fixture"]["reference"])
    for descriptor, block in zip(body.get("crops", []), blocks, strict=True):
        file = reference if descriptor["role"] == "reference" else Path(detail["job"])/"render/CURRENT.png"
        assert images.digest(file) == descriptor["source_image_sha256"] and block["type"] == "image"
        with Image.open(file) as source, Image.open(io.BytesIO(base64.b64decode(block["data"], validate=True))) as actual:
            assert actual.mode == source.mode == "RGBA"
            expected_pixels = source.crop(descriptor["registered_pixel_window"])
            assert actual.size == expected_pixels.size and actual.tobytes() == expected_pixels.tobytes()

    root = Path(first["job"])/"contour"
    native = read(root/"BLENDER_RESULT.json")
    assert native["status"] == expected
    with np.load(pinned(inputs["geometry"]), allow_pickle=False) as archive:
        mesh = dict(archive)
    result = dict(status=expected, source=native["source_sha256"], metrics=native["metrics"],
                  text_bytes=[first["text_bytes"], detail["text_bytes"]], crops=len(blocks), witnesses=0)
    local = root/"LOCAL_NORMAL.json"
    if local.is_file():
        locations = [r["witness"] for side in read(local)["sides"].values() for r in side["rows"]]
        images.witness_vertices(mesh, {"witnesses": locations})
        result["witnesses"] += len(locations)
    evidence = root/"DIRECTION.json"
    if not evidence.is_file():
        assert comparison(first_body) is None
        return result
    direction = read(evidence)
    location = direction["verified_outer_edge"]
    witnesses = location["witnesses"]
    images.witness_vertices(mesh, location)
    px, py = images.screen_coordinates(np.asarray([w["xyz_world"] for w in witnesses]), camera)
    np.testing.assert_allclose(np.column_stack((px, py)), [w["pixel"] for w in witnesses], atol=.025, rtol=0)
    side = int(location["side"] == "image_right")
    rows = np.array([int(w["pixel"][1]) for w in witnesses])
    projected = images.projected_contour(mesh["world"], mesh["triangles"], camera, rows, side)
    ref_mask, current_mask = images.alpha(reference), images.alpha(pinned(inputs["current"]))
    # Use the shared framing box, with room outside the local candidate at both ends.
    box = [0, 0, camera["resolution"][0], camera["resolution"][1]]
    reference_x = np.array([raster_edge(ref_mask, row, box, side) for row in rows])
    raster_x = np.array([raster_edge(current_mask, row, box, side) for row in rows])
    signs = np.sign(projected - reference_x)
    assert np.all(signs == signs[0]) and np.all(signs == np.sign(raster_x - reference_x))
    relation = direction["measurement"]["relations"][0]
    delivered = comparison(first_body)
    if delivered is not None:
        assert relation == delivered == comparison(body)
    sample = relation["sample"]
    idx, = np.flatnonzero(rows == sample["row"])
    assert sample["source_triangle"] == witnesses[idx]["source_triangle"]
    assert sample["source_polygon"] == witnesses[idx]["source_polygon"]
    assert int(reference_x[idx]) == sample["reference_alpha_edge_x_px"]
    assert abs(projected[idx] - sample["current_projected_x_px"]) < .002
    assert abs(projected[idx] - reference_x[idx] - sample["current_minus_reference_px"]) < .002
    sign = int(signs[0])
    assert relation["current_relative_to_reference"] == ("right_of_reference" if sign > 0 else "left_of_reference")
    assert relation["shape"] == ("outward" if (sign > 0) == bool(side) else "inward")
    assert relation["adjust_toward_reference"] == ("image_left" if sign > 0 else "image_right")
    result.update(witnesses=result["witnesses"] + len(witnesses), sample=sample, side=side,
                  shape=relation["shape"], adjustment=relation["adjust_toward_reference"],
                  published_sample=delivered is not None,
                  row_signs={str(r): int(s) for r, s in zip(rows, signs, strict=True)})
    return result


def formal_slot(root, assigned, plan, condition):
    folder = root/"runtime/formal_001"/assigned["id"]/"attempt_001"
    receipt, turn = read(folder/"RESULT.json"), read(folder/"turn_1/TURN.json")
    assert receipt["slot_consumed"] and receipt["observed_turn_submissions"] == 1
    assert receipt["gui_close"]["process_reaped"] and receipt["gui_close"]["released_port"]
    assert all(receipt[k] == assigned[k] for k in ["arm", "pair", "fixture_id", "input_blend", "reference"])
    tx = map(json.loads, (folder/"app_protocol/TX.jsonl").read_bytes().splitlines())
    req, = [e["params"] for e in tx if e.get("method") == "turn/start"]
    assert req["model"] == plan["model"] and req["effort"] == plan["effort"]
    assert [i["text"] for i in req["input"] if i["type"] == "text"] == [plan["prompt"]]

    messages, completed, final, usage, claim_clock = {}, {}, None, None, None
    ending = ENDINGS[assigned["id"]]
    for at, method, params in prior.read_frames(folder, turn["turn_id"]):
        if method == "thread/tokenUsage/updated":
            usage = params["tokenUsage"]["total"]
        if method == "item/agentMessage/delta":
            key = params["itemId"]
            messages[key] = messages.get(key, "") + params["delta"]
            if claim_clock is None and ending in messages[key]:
                claim_clock = at
        if method == "item/completed":
            item = params["item"]
            if item["type"] == "mcpToolCall":
                completed[item["id"]] = at, item
            if item["type"] == "agentMessage":
                assert messages[item["id"]] == item["text"]
                if item.get("phase") == "final_answer":
                    final = at, item["text"]
    owner = folder/"server"/read(folder/"server/BUSINESS_OWNER.json")["relative_instance"]
    calls = prior.service_calls(owner, completed)
    first = calls[0]
    assert first["name"] == "find_reference_contour" and not first["failed"]
    assert first["body"]["status"] == condition["status"] and first["at"] <= claim_clock <= final[0]
    assert final[1] == pinned(turn["final"]["artifact"]).read_text(encoding="utf-8-sig")
    assert ending in final[1]
    assert ("画面右侧" if condition["side"] else "画面左侧") in final[1]
    assert any(word in final[1] for word in (("外鼓",) if condition["shape"] == "outward" else ("内收","内缩","更收")))
    if assigned["arm"] == "B":
        fact = comparison(first["body"])
        assert fact["sample"] == condition["sample"] and str(fact["sample"]["row"]) in final[1]
    assert usage == turn["token_usage_notifications"][-1]["tokenUsage"]["total"]
    def elapsed(t):
        return round((t - turn["posted_ns"])/1e9, 7)
    return dict(slot=assigned["id"], pair=assigned["pair"], arm=assigned["arm"], first_reply_s=elapsed(first["at"]),
                complete_claim_s=elapsed(claim_clock), final_s=elapsed(final[0]),
                tools=[call["name"] for call in calls], input=usage["inputTokens"], cached=usage["cachedInputTokens"],
                uncached=usage["inputTokens"]-usage["cachedInputTokens"], output=usage["outputTokens"])


def review(root):
    inventory = prior.check_inventory(root)
    assert inventory["sha256"] == "2030c9b2ffb1eb0ffcda188bb2beb219ced519e2ad13c50997c95b1e59355a3f"
    inputs = read(root/"fixtures/private/AUDIT_INPUTS.json")
    cases = read(root/"runtime/preflight_002/RESULT.json")["cases"]
    statuses = dict(p01="local_deviation", p02="local_deviation", p03="unknown", p04="unknown",
                    normal="no_change", occlusion="unknown")
    checks = {}
    for case, arms in cases.items():
        pair = {}
        for arm, ref in arms.items():
            rec = read(pinned(ref))
            source = inputs["slots"][rec["fixture"]["fixture_id"]]
            pair[arm] = geometry_case(rec, source, inputs["camera"], statuses[case])
        assert pair["A"]["source"] == pair["B"]["source"]
        if "sample" in pair["B"]:
            assert pair["A"]["sample"] == pair["B"]["sample"]
            assert not pair["A"]["published_sample"] and pair["B"]["published_sample"]
        for metric in ("expanded_objects", "expanded_vertices", "expanded_triangles", "full_scene_renders"):
            assert pair["A"]["metrics"][metric] == pair["B"]["metrics"][metric]
        checks[case] = pair
    swapped = {}
    for i, j in [("p01", "p04"), ("p02", "p03")]:
        a, b = (checks[k]["B"]["row_signs"] for k in [i, j])
        common = set(a).intersection(b)
        assert common and all(a[k] == -b[k] for k in common)
        swapped[i+"_"+j] = len(common)
    frozen = read(root/"runtime/formal_001/RESULT.json")
    plan = read(pinned(frozen["plan"]))
    assert frozen["model_turns_submitted"] == len(plan["slots"]) == len(ENDINGS)
    rows = [formal_slot(root, s, plan, checks[f"p{int(s['pair']):02}"]["B"]) for s in plan["slots"]]
    published = {r["slot"]:r for r in read(root/"scoring/formal_001/RESULT.json")["rows"]}
    for row in rows:
        ref = published[row["slot"]]
        assert round(row["final_s"]*1e9) == ref["raw_final_ns"]
        assert round(row["complete_claim_s"]*1e9) == ref["first_complete_claim_ns"]
        assert ref["first_complete_judgment_correct"] and ref["complete_final_correct_and_checkable"]
    deltas = []
    for pair in range(1, 5):
        by_arm = {r["arm"]:r for r in rows if int(r["pair"]) == pair}
        deltas.append({field:round(by_arm["B"][field]-by_arm["A"][field], 7)
                       for field in ("first_reply_s", "complete_claim_s", "final_s")})
    counts = {a:{f:sum(r[f] for r in rows if r["arm"] == a) for f in ("input","cached","uncached","output")}
              for a in ("A","B")}
    engineering = {k:{"status":pair["B"]["status"], "new_body_bytes":[b-a for a,b in zip(
        pair["A"]["text_bytes"], pair["B"]["text_bytes"], strict=True)], "sample":pair["B"].get("sample"),
        "source_witnesses_both_arms":sum(x["witnesses"] for x in pair.values()),
        "crops_both_arms":sum(x["crops"] for x in pair.values())} for k,pair in checks.items()}
    return dict(inventory=inventory, engineering=engineering, swapped_common_rows=swapped, formal=rows,
                paired_B_minus_A=deltas, median_final_B_minus_A_s=median(r["final_s"] for r in deltas),
                usage=counts, complete_and_correct=dict(A=4,B=4), newly_correct=0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    payload = json.dumps(review(args.root), ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.write_text(payload, encoding="utf-8", newline="\n")
    else:
        print(payload)
