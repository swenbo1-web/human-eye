"""Exercise optional original PNG publication through the real same ordinary tool."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import traceback
from urllib.parse import unquote
from unittest.mock import patch

import run056 as driver

app = driver.app
previous, scene, witness = app.previous, app.scene, app.witness
ROOT, CASES, ORDER, WANTED = driver.ROOT, driver.CASES, driver.ORDER, driver.WANTED
need, pin, checked, read, put, now = driver.need, driver.pin, driver.checked, driver.read, driver.put, driver.now
SET = {
    "photos": ("balanced", "base", True, ("first_publish", "repeat_publish")),
    "mixed": ("light", "base", True, ("numeric", "plain_view", "first_publish")),
    "missing": ("balanced", "base", True, ("plain_view", "missing_publish")),
    "invalid": ("light", "base", True, ("bad_draft", "bad_session", "path_override")),
}
LINK = re.compile(r"\[[^\]\r\n]+\]\(([^<>\r\n]+)\)")


def publication_root(leaf):
    return leaf / "review-originals"


def shared_work(leaf):
    return {str(path.resolve()): {**pin(path), "mtime_ns": path.stat().st_mtime_ns}
            for path in sorted(publication_root(leaf).rglob("*")) if path.is_file()}


def configured_owned(original_owned):
    def own(leaf, selected, baseline, source, *, admitted_dossier=None, inlet=None):
        need(inlet is None, "Unexpected other registered fixture in 056")
        def mount(leaf, owner, registration, content):
            root = publication_root(leaf)
            root.mkdir(exist_ok=False)
            content["local_refine"]["review_originals_root"] = str(root.resolve())
            return content
        return original_owned(leaf, selected, baseline, source, admitted_dossier=admitted_dossier, inlet=mount)
    return own


def argument_for(name, ref):
    session = driver.SESSION
    if name == "numeric":
        return {"op": "review", "profile_detail": "opposite_eye_change", "reference_ref": ref,
                "preview_ref": "current", "session_id": session}
    args = {"op": "view_preview", "preview_ref": "current", "view_set": "complete", "session_id": session}
    if name != "plain_view":
        args["deliver_originals"] = "current"
    if name == "bad_draft":
        args["preview_ref"] = "previous"
    elif name == "bad_session":
        args["session_id"] = session + "-different"
    elif name == "path_override":
        args["output_path"] = "other-original.png"
    return args


def prove_same_machine_link(leaf, file, checked_image, draft):
    path = Path(file["path"])
    link = LINK.fullmatch(file["markdown_link"])
    need(link is not None and path.is_absolute() and path.resolve(strict=True).parent == publication_root(leaf).resolve(strict=True) / draft
         and Path(unquote(link.group(1))).resolve(strict=True) == path.resolve(strict=True),
         "Returned link is not ordinary same-account trusted-drop path")
    stamp = pin(path)
    have = checked_image["receipt"]
    need(file["state"] == "current" and stamp["sha256"] == file["sha256"] == have["sha256"]
         and stamp["bytes"] == file["bytes"] == have["bytes"]
         and file["width"] == have["width"] and file["height"] == have["height"]
         and ".local_refine_views" not in path.parts and stamp not in checked_image["rendered_exact_bytes"],
         "Published path failed ordinary role/current/native byte binding")
    source_png, = [checked(row) for row in checked_image["rendered_exact_bytes"] if row["sha256"] == stamp["sha256"]]
    need(path.samefile(source_png) and path.stat().st_nlink >= 2, "Publication was not a same-byte hard link")
    return {**stamp, "width": file["width"], "height": file["height"],
            "markdown": file["markdown_link"], "publication": file["publication"], "original_source_link": pin(source_png)}


def move_one_actual_output(leaf, result):
    old = result["actual_reads"]["plain_view"]["image_evidence"]
    group = read(checked(old))
    point = group["roles"]["target_angle_preview"]
    record, = point["rendered_exact_bytes"]
    path = checked(record)
    root = leaf / "delivery" / ".local_refine_views"
    need(path.is_relative_to(root.resolve()) and path.suffix == ".png", "Only own generated exact cropped PNG may be withheld")
    withheld = leaf / "withheld_original"
    withheld.mkdir(exist_ok=False)
    moved = path.rename(withheld / path.name)
    need(not path.exists() and pin(moved)["sha256"] == record["sha256"], "Missing-output experiment did not preserve exact original")
    receipt = {"exact_before": record, "quarantined": pin(moved), "moved_at_ns": now(), "source_or_scene_changed": False}
    put(leaf / "ACTUAL_MISSING_ORIGINAL.json", receipt)
    return receipt


def read_request(leaf, app_client, opened, info, result, label, ref, selected, baseline):
    before = shared_work(leaf)
    if label == "missing_publish":
        move_one_actual_output(leaf, result)
    args = argument_for(label, ref)
    message = previous.APP.old.invoke(app_client, opened, app.SERVER, app.TOOL, args, result["calls"])
    data = previous.body(message)
    after = shared_work(leaf)
    receipt = {"artifact": result["calls"][-1], "status": data["status"], "before": before, "after": after,
               "ordinary_error": message["isError"]}
    delivery = data.get("originals_delivery")
    if label == "numeric":
        need(not message["isError"] and before == after and not delivery, "Only numeric review unexpectedly published a PNG")
        scene.verdict("mixed", baseline, selected, data, False, read(scene.INPUTS))
    elif label in {"bad_draft", "bad_session", "path_override", "missing_publish"}:
        if message["isError"]:
            need(before == after and not (delivery or {}).get("files"), "Rejected or unknowable original leaked a file")
            receipt["error"] = data.get("error") or data.get("reason")
        elif label == "missing_publish" and delivery:
            need(delivery["unavailable"] and all(item["role"] != "target_angle_preview" for item in delivery["files"]),
                 "The product advertised a missing claimed role")
            receipt["reported_files"] = delivery["files"]
        else:
            raise ValueError(f"{label} was unexpectedly accepted")
    else:
        image = app.image_evidence(leaf, message, info, selected, baseline)
        file = leaf / f"{label.upper()}_IMAGE_EVIDENCE.json"
        put(file, image)
        receipt.update(image_evidence=pin(file), render_work=data["work"])
        if label == "plain_view":
            need(before == after and not delivery, "Ordinary plain view performed unrequested publication")
        else:
            need(delivery and set(row["role"] for row in delivery["files"]) == set(WANTED)
                 and len(delivery["files"]) == 2 and not delivery["unavailable"] and delivery["scene_writes"] == 0,
                 "The requested two exact current-role originals did not come back from the ordinary App")
            identity = image["current_and_before_file"]
            need(delivery["current_file_sha256"] == identity["preview_sha256"]
                 and delivery["comparison_file_sha256"] == identity["before_sha256"]
                 and delivery["file_payload_bytes_written"] == 0,
                 "Returned original generation changed its saved-pair identity or wrote a separate payload")
            opened_files = {row["role"]: prove_same_machine_link(leaf, row, image["roles"][row["role"]],
                                                                 delivery["current_file_sha256"])
                            for row in delivery["files"]}
            newly = sum(file["publication"] == "written" for file in opened_files.values())
            reused = sum(file["publication"] == "reused" for file in opened_files.values())
            need(delivery["new_files"] == newly and delivery["reused_files"] == reused and len(after) == 2,
                 "Actual publication counts and file system differ")
            if label == "first_publish":
                need(not before and newly == 2 and reused == 0, "First explicit delivery did not create exactly two original PNGs")
            else:
                old = result["actual_reads"]["first_publish"]["published_files"]
                need(newly == 0 and reused == 2 and before == after
                     and all({k: v for k, v in old[role].items() if k != "publication"} ==
                             {k: v for k, v in opened_files[role].items() if k != "publication"} for role in WANTED)
                     and data["work"]["baseline_renders_this_request"] == data["work"]["preview_renders_this_request"] == 0,
                     "A repeated request changed links, source bytes, mtime or required another native render")
            receipt["published_files"] = opened_files
            receipt["delivery_reply"] = delivery
    return receipt


def exact_direct(reading_leaf, result):
    # Direct MCP method requests are sequential and may deliberately repeat the exact arguments.
    # Bound matches by their real enqueue/end timestamps, then require the original untouched App
    # output and byte-identical provider frame for that one business request.
    leaf = reading_leaf
    frames, incoming, answers = witness.pairs(leaf / "app_protocol")
    need(not any(req.get("method") in {"turn/start", "turn/steer"} for _, req in frames), "Preflight consumed a model")
    clocks = [row for _, row in witness.wire(leaf / "app_protocol/RX_TIMES.jsonl")]
    need(len(clocks) == len(incoming) and all(clock["offset"] == raw["offset"] and clock["bytes"] == raw["bytes"]
         for clock, (raw, _) in zip(clocks, incoming, strict=True)), "Closed actual App receive clock has gaps")
    times = {clock["offset"]: clock for clock in clocks}
    binding = read(leaf / "LAUNCH_BINDING.json")
    sources = [witness.audited_source(path.parent, binding["ordinary"]["identity"]["source_sha256"])
               for path in sorted((leaf / "service_wire").glob("*/IN.jsonl"))]
    tables = [row["catalog"] for row in sources if row["catalog"] is not None]
    need(tables and all(table == tables[0] for table in tables), "Ordinary App has differing catalogue processes")
    witness.compare_catalog(read(leaf / "VISIBLE_CATALOG.json")[app.SERVER], tables[0])
    meter, opened = read(leaf / "BUDGET.json"), result["opened"]
    actual_calls = [row for row in frames if row[1].get("method") == "mcpServer/tool/call"]
    need(len(actual_calls) == len(result["calls"]) and meter["gate"]["cap"] == previous.CAP
         and meter["gate"]["deadline_ns"] - meter["gate"]["begin_ns"] == previous.WINDOW_NS,
         "Closed preflight App denominator differs")
    calls = []
    for request, saved in zip(actual_calls, result["calls"], strict=True):
        call = read(checked(saved))
        selected_rows = [row for row in meter["requests"] if row["wire_sent_ns"] is not None
                         and call["begin_ns"] <= row["wire_sent_ns"] <= row["wire_returned_ns"] <= call["end_ns"]]
        if not selected_rows:
            reply, packet = answers[request[1]["id"]]
            need(packet.get("result") == call["reply"] and call["reply"]["isError"],
                 "Unforwarded response did not give a refusal")
            calls.append({"app_response": reply, "forwarded": False})
            continue
        event, = selected_rows
        matching = []
        for source in sources:
            proof = [row for row in source["business"] if row[0]["sha256"] == event["sha256"]
                     and source["spawn"]["wrapper"] == event["wrapper_pid"]]
            matching.append({**source, "business": proof})
        calls.append(witness.prove_call(call, [request], answers, times, matching, opened["thread_id"], meter))
    return {"models": 0, "calls": calls, "catalog": opened["catalog"], "frames": pin(leaf / "app_protocol/RX.jsonl"),
            "native": driver.r1.previous_wire.stable_native(leaf, result)}


def closure(leaf, result):
    files = result["actual_reads"].get("first_publish", {}).get("published_files")
    if not files:
        need(not shared_work(leaf), "Rejected control left a published path")
        return {"status": "pass", "actual_publish_count": 0, "closed_native": result["native_unchanged"]}
    owned = result["direct_wire"]["native"]["owned_exit_receipts"]
    need(owned["all_owned_closed"], "Open verification must follow real App and Blender exits")
    reopened = driver.reopen_pngs(leaf, files, name="USER_LINK_PERSISTENCE")
    result = {"status": "pass", "images": files, "after_app_relay_blender_exit": True, "actual_open": reopened,
              "actual_publish_count": len(shared_work(leaf)), "real_desktop_preview": False, "actual_user_click": False}
    put(leaf / "CANDIDATE_PERSISTENCE.json", result)
    return result


def run(generation, record):
    root = ROOT / "preflight" / generation
    root.mkdir(parents=True, exist_ok=False)
    out = {}
    published = {}
    for name in SET:
        leaf = root / name
        with (patch.object(app, "CONTROLS", SET), patch.object(scene, "owned", configured_owned(scene.owned)),
              patch.object(app, "capture_call", read_request), patch.object(app, "direct_wire", exact_direct)):
            result = app.case(leaf, "B", record, name)
        try:
            need(previous.safe(result) and result.get("direct_wire"), "Candidate ordinary App and native read did not qualify")
            proof = closure(leaf, result)
            out[name] = {"status": "pass", "actual": pin(leaf / "RESULT.json"), "after_close": proof}
            if proof["actual_publish_count"] == 2:
                published[name] = proof["images"]
        except Exception:
            out[name] = {"status": "failed", "actual": pin(leaf / "RESULT.json"), "error": traceback.format_exc()}
            if not result.get("owner_exit") or result.get("app_cleanup_failure"):
                break
    after_next = None
    if set(published) == set(CASES):
        old, changed = published["photos"], published["mixed"]
        need(all(old[role]["path"] != changed[role]["path"] and old[role]["sha256"] != changed[role]["sha256"]
                 and Path(old[role]["path"]).name != Path(changed[role]["path"]).name for role in WANTED),
             "Two genuine saved stages did not receive distinct original identities")
        after_next = driver.reopen_pngs(root, {"joint_" + role: old[role] for role in WANTED} |
                                                    {"light_" + role: changed[role] for role in WANTED},
                                       name="BOTH_REAL_STAGES_AFTER")
    passed = set(out) == set(SET) and all(row["status"] == "pass" for row in out.values()) and after_next is not None
    put(root / "RESULT.json", {"status": "pass" if passed else "failed", "models": 0, "product": record,
                               "cases": out, "both_real_sources_still_open": after_next})
    return passed


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--generation", required=True)
    cli.add_argument("--source", required=True, type=Path)
    cli.add_argument("--commit", required=True)
    opts = cli.parse_args()
    need(re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", opts.generation), "Invalid new candidate generation")
    driver.prepare()
    path = opts.source.resolve(strict=True)
    record = {"path": str(path), "product": scene.select(path, opts.commit)}
    return run(opts.generation, record)


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)

