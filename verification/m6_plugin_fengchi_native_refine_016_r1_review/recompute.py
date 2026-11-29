"""Recheck the blinded review boards and the recorded Fengchi test, without new model calls."""

import argparse
from collections import Counter
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess

import numpy as np
from PIL import Image, ImageChops


HERE = Path(__file__).resolve().parent
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-FENGCHI-NATIVE-REFINE-016-R1")
DEFAULT_OUTPUT = ROOT.with_name(ROOT.name + "-INDEPENDENT-REVIEW")
spec = importlib.util.spec_from_file_location(
    "archive_checks", HERE.parent / "m6_plugin_contour_evidence_013_review/recompute.py")
archive = importlib.util.module_from_spec(spec)
spec.loader.exec_module(archive)
read, pinned = archive.read, archive.pinned
VIEWS = ("portrait", "front", "target_angle", "reference_angle")


def reopen(executable, output, sources, renderer):
    for label, ref in sources.items():
        folder = output / label
        folder.mkdir(parents=True, exist_ok=False)
        tmp = folder / "temp"
        tmp.mkdir()
        job = folder / "job.json"
        job.write_text(json.dumps(dict(input=ref, renderer=renderer)), encoding="utf-8")
        env = dict(os.environ, BLENDER_USER_CONFIG=str(tmp), BLENDER_USER_SCRIPTS=str(tmp),
                   TEMP=str(tmp), TMP=str(tmp), PYTHONDONTWRITEBYTECODE="1")
        command = [str(executable), "--factory-startup", "--disable-autoexec", "--background",
                   str(pinned(ref)), "--python-exit-code", "7", "--python",
                   str(HERE / "read_blend.py"), "--", str(job)]
        with (folder / "blender.log").open("wb") as log:
            subprocess.run(command, cwd=folder, env=env, creationflags=subprocess.CREATE_NO_WINDOW,
                           stdout=log, stderr=subprocess.STDOUT, check=True, timeout=150)
        pinned(ref)


def mesh_digest(npz):
    with np.load(pinned(npz), allow_pickle=False) as mesh:
        return hashlib.sha256(mesh["vertices_local"].astype("<f4").tobytes()).hexdigest()


def rgb(path):
    with Image.open(path) as im:
        return im.convert("RGB")


def compare_art(output, freeze, public, sources):
    boards = [rgb(pinned(ref)) for ref in public["images"]]
    source_rows = {r["label"]: r for r in read(ROOT / "presentation_002/private/BLIND_MAP.json")["rows"]
                   if r.get("anonymous_output")}
    assert set(source_rows) == {"1", "2"}
    original = read(pinned(freeze["original_material_views"]))
    registration = read(pinned(freeze["view_config"]))["studio_registration"]
    pids, texture_sets, evaluated, tiles, frames = set(), set(), [], 0, 0
    for col, (label, ref) in enumerate(sources.items()):
        folder = output / label
        receipt = read(folder / "receipt.json")
        pids.add(receipt["pid"])
        texture_sets.add(tuple(receipt["textures"]))
        assert pinned(ref).is_file() and ref["sha256"] == receipt["input_sha256"]
        assert receipt["vertices"] == 28318 and len(receipt["textures"]) == 4
        if label == "before":
            registered = original
            assert receipt["base"] == receipt["evaluated"]
        else:
            row = source_rows[label]
            assert row["anonymous_output"]["sha256"] == ref["sha256"]
            child_path = pinned(row["actual_public_file_reopen"])
            child = read(child_path)
            published = read(child_path.with_name("RECEIPT.json"))
            assert child["returncode"] == 0 and child["pid"] == published["pid"]
            registered = read(pinned(row["registered_readback"]))
            assert pinned(row["source"]) == pinned(registered["input"])
            assert pinned(published["input"]) == pinned(ref)
            for saved in [registered, published]:
                assert receipt["base"] == mesh_digest(saved["survey"]["native"])
                assert receipt["evaluated"] == mesh_digest(saved["saved_deformation"]["evaluated"]["native"])
        evaluated.append(receipt["evaluated"])
        assert receipt["base"] == mesh_digest(registered["survey"]["native"])
        for role in VIEWS:
            metadata = receipt["frames"][role]
            for key in ("world_camera", "resolution", "eyes", "scale", "view", "style"):
                assert metadata[key] == registration[role][key]
            actual = rgb(folder / (role + ".png"))
            expected = rgb(pinned(registered["studio_frames"][role]["image"]))
            assert actual.size == expected.size and ImageChops.difference(actual, expected).getbbox() is None
            frames += 1
        # Read each display tile from the independent 720 px render, using the registered eye projection.
        rows = [("portrait", None), ("front", "target"), ("target_angle", "target"),
                ("front", "reference"), ("reference_angle", "reference")]
        for index, (role, side) in enumerate(rows):
            width, height = (243, 214) if side else (312, 312)
            left = (108 if side else 22) + col * (width + 12)
            top = 64 + (index - 1) * (height + 12) if side else 64
            tile = rgb(folder / (role + ".png"))
            if side:
                tile = tile.crop(receipt["frames"][role]["crops"][side])
            tile = tile.resize((width, height), Image.Resampling.LANCZOS)
            displayed = boards[int(bool(side))].crop((left, top, left + width, top + height))
            assert ImageChops.difference(tile, displayed).getbbox() is None
            tiles += 1
    assert len(pids) == len(evaluated) == len(set(evaluated)) == 3 and len(texture_sets) == 1
    return dict(independent_disk_opens=len(pids), saved_candidates=len(source_rows),
                registered_frames_exact=frames, published_tiles_rgb_exact=tiles,
                unchanged_packed_textures=4, saved_effective_geometries_distinct=True)


def check_over_limit(folder, last_id):
    replies = []
    for sender in (folder / "connector").glob("*/TX.jsonl"):
        for request in map(json.loads, sender.read_bytes().splitlines()):
            if request.get("params", {}).get("_meta", {}).get("callId") != last_id:
                continue
            received = map(json.loads, sender.with_name("RX.jsonl").read_bytes().splitlines())
            replies += [packet["result"] for packet in received if packet.get("id") == request["id"]]
    response, = replies
    assert not response.get("isError") and any("Code executed successfully" in part.get("text", "")
                                               for part in response["content"])


def compare_session(freeze):
    run = read(ROOT / "runtime/formal_001/RESULT.json")
    old = read(pinned(run["prior_formal"]))
    audit = read(ROOT / "engineering/audit/FINAL.json")
    evidence = {r["id"]: r for r in audit["R1_slots"]}
    counts = Counter()
    used = Counter()
    input_slots = [r["id"] for r in old["slots"] if r["observed_turn_submissions"]]
    assert input_slots == ["s01"] and [s["id"] for s in run["slots"]] == ["s02", "s03", "s04"]
    for slot in run["slots"]:
        recpath = pinned(slot["receipt"])
        receipt, folder = read(recpath), recpath.parent
        requests = list(map(json.loads, (folder / "app_protocol/TX.jsonl").read_bytes().splitlines()))
        post, = [r["params"] for r in requests if r.get("method") == "turn/start"]
        assert (post["model"], post["effort"]) == ("gpt-5.6-sol", "medium")
        assert post["input"][0]["text"] == freeze["prompt"]["text"]
        assert hashlib.sha256(Path(post["input"][1]["path"]).read_bytes()).hexdigest() == freeze["guide"]["sha256"]
        assert receipt["current_blend"]["sha256"] == freeze["current_blend"]["sha256"]
        turn = read(pinned(receipt["turn"]))
        frames = list(archive.read_frames(folder, turn["turn_id"]))
        starts = [p["item"]["id"] for _, method, p in frames if method == "item/started"
                  and p["item"]["type"] == "mcpToolCall"]
        ends = [p["item"]["id"] for _, method, p in frames if method == "item/completed"
                and p["item"]["type"] == "mcpToolCall"]
        assert starts == [r["item"]["id"] for r in turn["started_tool_attempts"]] and ends == starts[:len(ends)]
        final = [p["item"] for _, method, p in frames if method == "item/completed"
                 and p["item"].get("phase") == "final_answer" and p["item"].get("text")]
        assert not final and turn["final"] is None
        last_usage = [p["tokenUsage"]["total"] for _, method, p in frames if method == "thread/tokenUsage/updated"][-1]
        used.update({k: last_usage[k] for k in ("inputTokens", "cachedInputTokens", "outputTokens")})
        counts.update(new_turns=1, calls_started=len(starts), calls_clocked_complete=len(ends))
        if len(starts) > 30:
            assert len(starts) == 31 and len(ends) == 30 and "cap exceeded" in turn["failure"]
            check_over_limit(folder, starts[-1])
            counts["executed_over_call_cap"] += 1
        else:
            assert starts == ends and turn["failure"].strip().endswith("TimeoutError: application reply deadline")
            counts["reached_time_limit"] += 1
        assert receipt["app_close"]["exit_code"] == 0 and not receipt["app_close"]["pids"]
        close = receipt["blender_close"]
        assert close["process_reaped"] and close["exit_code"] == 0 and not close["released_port"]["any_listener"]
        marks = read(pinned(evidence[slot["id"]]["grounded_stage_marks"]))
        has_views = set()
        for img in marks["image_judgments"]["annotations"]:
            pinned(img["native_image"])
            if img["measured_local_clarity"] and img["app_typed_image"]:
                has_views.update(img["reviewed_views"])
        for v in sorted(has_views):
            counts["clear_" + v] += 1
        target = layer = False
        for annotation in marks["user_utterance_judgments"]["annotations"]:
            if not annotation.get("noticeably_grounded_in_earlier_response"):
                continue
            prefix = annotation["observed_message_prefix"]
            text = "".join(p.get("delta", "") for _, method, p in frames if method == "item/agentMessage/delta"
                           and p.get("itemId") == annotation["message_id"])
            assert prefix in text
            target |= annotation["correct_target_and_bounds"]
            layer |= annotation["layer_relationship_and_uncertainty"]
        counts.update(identified_region=int(target), explained_layer_from_evidence=int(layer))
    assert run["end_ns"] - run["begin_ns"] == read(ROOT / "runtime/formal_001/RUNTIME_SUMMARY.json")["wall_ns"]
    return dict(original_consumed=len(input_slots) + counts["new_turns"], continuation=dict(counts),
                complete_matched_pairs=0, final_answers_returned=0, continuation_seconds=(run["end_ns"]-run["begin_ns"])/1e9,
                last_nonterminal_usage=dict(used))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--render-with", type=Path, help="Run three new Blender processes into a fresh output directory")
    args = parser.parse_args()
    freeze = read(ROOT / "fixtures/FROZEN.json")
    public = read(ROOT / "presentation_002/review/OPEN.json")
    sources = {"before": freeze["current_blend"], **{r["label"]: r["file"] for r in public["blends"]}}
    if args.render_with:
        reopen(args.render_with, args.output, sources, freeze["material_renderer"])
    inventory = archive.check_inventory(ROOT)
    assert inventory["sha256"] == "a1fc9adcb917277ee63c9c9a59e222796868d1189059c010b070fbaf2fddd74f"
    result = dict(implementation="663892d74032548ab8243c4e95b0dee9ee6f94ca", original_evidence=inventory,
                  presentation=compare_art(args.output, freeze, public, sources), trial=compare_session(freeze),
                  appearance="awaiting_user_blind_review")
    (HERE / "RESULTS.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
