"""Bind ordinary product originals to real App output and post-close user opens."""
from __future__ import annotations

import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from unittest.mock import patch

from freeze056 import HERE, ROOT, NATIVE, ROLES, SLOTS, pin, read, write
from open_originals056 import final_targets, local_spelling, open_exact
from audit054_blind import frames, require, seal
from audit055_images import native_manifest, png
import audit054_wire as wire
import audit_app054 as direct
import formal055 as prior


def source_pair(slot):
    sources = read(NATIVE / "intake" / "INPUTS.json")["inputs"]
    return tuple(sources[SLOTS[slot][side]]["source"]["sha256"] for side in ("before", "current"))


def draft_receipt(leaf, slot):
    original, current = source_pair(slot)
    cfg = read(leaf / "LIVE_SAVED_053.json")["local_refine"]
    require(pin(Path(cfg["input_blend"]))["sha256"] == cfg["input_sha256"] == current
            and pin(Path(cfg["review_file"]["path"]))["sha256"] == cfg["review_file"]["sha256"] == original,
            "live configured draft differs from the frozen authentic pair")
    return {"paired_file": original, "current_file": current, "session": cfg["session_id"]}


def direct_app(leaf, actual):
    app = leaf / "app_protocol"
    tx, _, answers = direct.pairs(app)
    times = {entry["offset"]: entry for entry, _ in frames(app)}
    binding = read(leaf / "LAUNCH_BINDING.json")
    sources = [direct.audited_source(trace.parent, binding["ordinary"]["identity"]["source_sha256"])
               for trace in sorted((leaf / "service_wire").glob("*/IN.jsonl"))]
    require(binding["ordinary"] == actual["product"] and not any(row.get("method") in {"turn/start", "turn/steer"} for _, row in tx)
            and actual["observed_turn_submissions"] == actual["models_allowed"] == 0, "baseline/candidate preflight had a model or source drift")
    budget = read(leaf / "BUDGET.json")
    tx_tools = [row for row in tx if row[1].get("method") == "mcpServer/tool/call"]
    payloads = []
    for tx_call, stamp in zip(tx_tools, actual["calls"], strict=True):
        call = read(direct.verified(stamp))
        candidates = [row for row in budget["requests"] if row["wire_sent_ns"] is not None
                      and call["begin_ns"] <= row["wire_sent_ns"] <= row["wire_returned_ns"] <= call["end_ns"]]
        if candidates:
            ledger, = candidates
            scoped = [{**row, "business": [i for i in row["business"] if i[0]["sha256"] == ledger["sha256"]
                        and row["spawn"]["wrapper"] == ledger["wrapper_pid"]]} for row in sources]
            receipt = direct.prove_call(call, [tx_call], answers, times, scoped, actual["opened"]["thread_id"], budget)
        else:
            mark, item = answers[tx_call[1]["id"]]
            require(item.get("result") == call["reply"] and call["reply"]["isError"], "a missing ordinary read was reported as a successful response")
            receipt = {"actual_app_refusal": mark, "app_receipt_ns": times[mark["offset"]]["at_ns"], "forwarded": False}
        payloads.append((call, receipt))
    return payloads


def legacy(leaf, slot):
    result = read(leaf / "RESULT.json")
    draft = draft_receipt(leaf, slot)
    native = wire.stable_native(leaf, result)
    calls = direct_app(leaf, result)
    require(len(calls) == 1, "legacy only-image control has unexpected scene operations")
    call, proven = calls[0]
    images = native_manifest(call["reply"], {item["sha256"]: item for item in native["private_render_artifacts"]})
    current = {row["role"]: row for row in images if row["role"] in ROLES}
    require(len(images) == 6 and set(current) == set(ROLES) and all(row["saved_state"]["preview_sha256"] == draft["current_file"]
            and row["saved_state"]["before_sha256"] == draft["paired_file"] for row in current.values()),
            "legacy real originals not tied to same native current draft")
    published = wire._packet_body(call["reply"])
    require(published.get("originals_delivery") is None and not any(row["type"] in {"resource", "resource_link", "resourceLink"}
            for row in call["reply"]["content"]) and not any(row["product_exposes_path"] for row in current.values()),
            "legacy transport already published a working public reference")
    history = read(leaf / "BASELINE_PERSISTENCE.json")
    usable_open = read(wire.checked(history["real_open"]["receipt"]))
    require(usable_open["status"] == "pass" and history["after_both_app_and_blender_exit"]
            and not history["private_paths_were_returned_to_ordinary_app"] and not history["workspace_files_after_exit"]
            and usable_open["begin_ns"] > native["resources_observed_released_ns"], "legacy reopen timing/provenance not true")
    require(all(usable_open["pngs"][role]["sha256"] == current[role]["pixels"]["sha256"]
                and usable_open["pngs"][role]["raster_sha256"] == current[role]["pixels"]["decoded_rgb_sha256"]
                for role in ROLES), "old private-cache open didn't actually decode the same original")
    return {"status": "actual_app_png_and_private_file_open_but_no_exposed_link", "real_direct_app": proven, "draft": draft,
            "known_current": current, "independently_reaped": native["owned_exit_receipts"], "private_file_open": history["real_open"]["receipt"]}


def qualification(root, out):
    by_case = {}
    for case in ("photos", "mixed", "missing", "invalid"):
        leaf = root / case
        result = read(leaf / "RESULT.json")
        scope = wire.stable_native(leaf, result)
        controlled = draft_receipt(leaf, "s01" if case in {"photos", "missing"} else "s02")
        original_root = (leaf / "review-originals").resolve(strict=True)
        files = {row["sha256"]: row for row in scope["private_render_artifacts"]}
        actual_reads = result["actual_reads"]
        first_originals = {}
        repeated = {}
        refused = []
        actual = []
        for label, (call, proof) in zip(actual_reads, direct_app(leaf, result), strict=True):
            reply = call["reply"]
            content = wire._packet_body(reply)
            published = publication({"provider_reply": reply}, controlled, files, original_root)
            audit = {"label": label, "actual_wire": proof, "scene_result": content["status"],
                     "original_publication": content.get("originals_delivery"), "actual_roles": published}
            if label in {"numeric", "plain_view"}:
                require(content.get("originals_delivery") is None and actual_reads[label]["before"] == actual_reads[label]["after"],
                        "ordinary read produced unrequested delivery files")
            elif label == "first_publish":
                first_originals = {row["role"]: row for row in published}
                require(set(first_originals) == set(ROLES) and content["originals_delivery"]["new_files"] == 2,
                        "first genuine request did not publish exactly both current originals")
            elif label == "repeat_publish":
                repeated = {row["role"]: row for row in published}
                recorded = actual_reads[label]
                require(set(repeated) == set(ROLES) and recorded["before"] == recorded["after"]
                        and content["originals_delivery"]["new_files"] == 0 and content["originals_delivery"]["reused_files"] == 2
                        and content["work"]["baseline_renders_this_request"] == content["work"]["preview_renders_this_request"] == 0,
                        "repeat requested expensive work, a write, or changed public bytes")
            else:
                refused.append(label)
                if label == "missing_publish" and published:
                    require({row["role"] for row in published} == {"portrait_preview"}
                            and content["originals_delivery"]["status"] == "partial" and content["originals_delivery"]["unavailable"],
                            "partial output incorrectly advertised the missing oblique original")
                else:
                    require(not published and reply["isError"] and actual_reads[label]["after"] == actual_reads[label]["before"],
                            "invalid or missing role leaked a publication")
            actual.append(audit)
        if repeated:
            require(all(repeated[k]["path"] == first_originals[k]["path"] and repeated[k]["sha256"] == first_originals[k]["sha256"] for k in ROLES),
                    "identical request changed the permanent current-original link")
        by_case[case] = {"actual_cases": actual, "rejected_labels": refused, "first_roles": first_originals,
                         "resources_reaped": scope["owned_exit_receipts"], "actual_close_ns": scope["resources_observed_released_ns"]}
    originals = {}
    for case in ("photos", "mixed"):
        stage = by_case[case]
        orig = stage["first_roles"]
        originals[case] = {role: open_exact(row["markdown_target"], row, root / case / "review-originals",
                           closed_ns=stage["actual_close_ns"], fresh_receipt_dir=out.parent / (out.stem + "_" + case + "_user_open"))
                            for role, row in orig.items()}
    require(all(set(roles) == set(ROLES) and all(row["status"] == "opened_exact_png" for row in roles.values())
                for roles in originals.values()), "genuine same-user preflight did not decode originals after both closures")
    require(all(originals["photos"][role]["opened"]["sha256"] != originals["mixed"][role]["opened"]["sha256"]
                for role in ROLES), "a link to one actual draft was reused for another")
    write(out, {"status": "pass", "actual_direct_preflight": by_case, "independently_after_close_opened_both_stages": originals,
                "real_desktop_display": None, "actual_user_click": None})


def publication(packet, scene, files, authorized):
    body = wire._packet_body(packet["provider_reply"])
    exposed = body.get("originals_delivery") or {}
    if not exposed or not exposed.get("files"):
        return []
    require(exposed.get("current_file_sha256") == scene["current_file"]
            and exposed.get("comparison_file_sha256") == scene["paired_file"] and exposed.get("scene_writes") == 0,
            "product original handoff isn't from the registered read-only comparison")
    expected = native_manifest(packet["provider_reply"], files)
    rows = []
    for entry in exposed["files"]:
        role = entry["role"]
        require(role in ROLES and entry.get("state") == "current" and (entry["width"], entry["height"]) == ROLES[role],
                "product advertised a before-draft or resized output")
        source, = [row for row in expected if row["role"] == role and row["pixels"]["sha256"] == entry["sha256"]]
        require(source["saved_state"]["preview_sha256"] == scene["current_file"]
                and source["saved_state"]["before_sha256"] == scene["paired_file"]
                and entry["bytes"] == source["pixels"]["bytes"], "published original differs from captured pixels/current draft")
        found, = final_targets(entry["markdown_link"])
        local = local_spelling(found["target"])
        require(local == Path(entry["path"]) and local.is_relative_to(authorized) and local.parent == authorized / scene["current_file"],
                "product exposed an unrelated workspace or internal cache path")
        rows.append({**entry, "source": source, "markdown_target": found["target"],
                     "decoded_rgb_sha256": source["pixels"]["decoded_rgb_sha256"]})
    return rows


def official_visible(leaf):
    schedule = tuple((name, "056", "photo" if config["case"] == "photos" else "mixed") for name, config in SLOTS.items())
    with patch.object(prior, "ORDER", schedule):
        return prior.visible(leaf)


def extract_slot(leaf, out):
    import audit054_blind as blinded

    with patch.object(blinded, "visible_from_raw", official_visible):
        return blinded.anonymize(leaf, out)


def intake(leaf, thread, turn, public, current):
    from base64 import b64decode

    first = defaultdict(dict)
    received = []
    summaries = []
    for mark, row in frames(leaf / "app_protocol"):
        meta = row.get("params") or {}
        item = meta.get("item") or {}
        if ((meta.get("threadId"), meta.get("turnId")) != (thread, turn)
                or row.get("method") != "rawResponseItem/completed"
                or item.get("type") not in {"custom_tool_call_output", "function_call_output"}):
            continue
        output = item.get("output")
        if isinstance(output, str):
            output = [{"text": output}]
        if not isinstance(output, list):
            continue
        for index, part in enumerate(output):
            if part.get("text"):
                text = part["text"]
                for role, values in public.items():
                    for manifest in values:
                        target = manifest["markdown_target"]
                        # Exact matching on the published Markdown or normal path text
                        # is valid even if the model chooses to print only two fields.
                        if (mark["at_ns"] >= manifest["reply_at_ns"] and (manifest["markdown_link"] in text
                                or target in text or str(Path(target)) in text or str(Path(target)).replace("\\", "\\\\") in text)):
                            first[role].setdefault("link", {"clock": mark, "ordinal": index, "model_call_id": item["call_id"],
                                                            "exact_text_sha256": sha256(text.encode()).hexdigest(), "path": manifest["path"]})
                summaries.append({"clock": mark, "call_id": item["call_id"], "text": text})
            elif part.get("type") == "input_image":
                url = part.get("image_url") or ""
                if not url.startswith("data:image/png;base64,"):
                    continue
                data = b64decode(url.split(",", 1)[1], validate=True)
                key = sha256(data).hexdigest()
                evidence = {"clock": mark, "ordinal": index, "model_call_id": item["call_id"], "sha256": key, "bytes": len(data)}
                for role, values in current.items():
                    if any(manifest["pixels"]["sha256"] == key and mark["at_ns"] >= manifest["reply_at_ns"] for manifest in values):
                        first[role].setdefault("png", evidence)
                received.append(evidence)
    return dict(first), received, summaries


def text_originals(public, pairs, final_text, posted):
    endings = final_targets(final_text)
    ordered = {}
    for role, sources in pairs.items():
        for link in endings:
            # The actual installed 056 desktop tokenizer was observed to keep
            # angle brackets in the href and fail native path extraction.
            if link["angle_delimited"]:
                continue
            for genuine in sources:
                if local_spelling(link["target"]) != Path(genuine["path"]):
                    continue
                parts = defaultdict(str)
                appearance = None
                for step in public:
                    item = step["item_id"]
                    if step["event"] == "item/agentMessage/delta":
                        parts[item] += step["text"]
                    else:
                        parts[item] = step["text"]
                    if step["at_ns"] >= genuine["reply_at_ns"] and any(candidate["target"] == link["target"] for candidate in final_targets(parts[item])):
                        appearance = (step["at_ns"] - posted) / 1.e6
                        break
                if appearance is not None:
                    ordered[role] = {"exact_link_from_final": link, "product_binding": genuine, "first_public_ms": appearance}
                    break
    return ordered, endings


def installed_final_routes(leaf, observed, directory):
    if not observed:
        return set(), None
    installed_proof = ROOT / "client" / "CANDIDATE_DESKTOP_SYNTAX_002.json"
    installed = read(installed_proof)
    require(installed["status"] == "pass_installed_client_local_path_and_file_open", "installed plain link support wasn't qualified")
    frozen = directory / (leaf.name + "_FINAL_LINKS_LITERAL.json")
    output = directory / (leaf.name + "_DESKTOP_LITERAL_REPLAY.json")
    # The installed extraction replay's existing input adapter uses its historical s06 field.
    payload = {role: {"source_artifact": pin(Path(row["product_binding"]["path"])),
                      "markdown_link": row["exact_link_from_final"]["spelling"]}
               for role, row in observed.items()}
    write(frozen, {"slots": [{"slot": "s06", "preserved_private_originals": payload}], "ordinary_actual_slot": leaf.name,
                   "actual_final": pin(leaf / "turn_1" / "FINAL.txt"), "qualification": pin(installed_proof)})
    process = subprocess.run(["node.exe", str(HERE / "Desktop-Link056.cjs"), installed["package_path"], str(frozen), str(output)],
                             timeout=20, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW, check=False)
    if process.returncode != 0 or not output.is_file():
        return set(), {"status": "actual_installed_route_replay_failed", "actual_literal_input": pin(frozen),
                       "exit_code": process.returncode, "stderr": process.stderr.decode("utf-8", "replace")}
    report = read(output)
    require(report["module_pins"] == installed["module_pins"] and not report["live_app_render_observed"]
            and not report["user_click_observed"], "installed pure route source drift or unsupported live view claim")
    opened = {row["role"] for row in report["opened"] if row["syntax"] == "product_exact" and row["local"] and row["bytesMatch"]
              and row["markdown"] == payload[row["role"]]["markdown_link"]
              and Path(row["resolved"]) == Path(payload[row["role"]]["source_artifact"]["path"])}
    return opened, {"actual_literal_input": pin(frozen), "installed_router_output": pin(output), "roles_resolved": sorted(opened)}


def formal(leaf, blind, neutral, out):
    actual = read(leaf / "RESULT.json")
    slot = leaf.name
    draft = draft_receipt(leaf, slot)
    shape = wire.stable_native(leaf, actual)
    work = leaf / "turn_1"
    turn = read(work / "TURN.json")
    posted, publicly_streamed, final_text = official_visible(leaf)
    blind_mapping = read(blind / "mapping" / (neutral + ".json"))
    claim_file = blind / "sealed" / (neutral + ".json")
    claim = read(claim_file)
    require(blind_mapping["same_slot"] == str(leaf.resolve()) and claim["blinded_text"] == blind_mapping["sealed_anonymous_public"]
            == pin(blind / "blind" / (neutral + ".json")) and blind_mapping["exact_app_bytes"] == pin(leaf / "app_protocol" / "RX.jsonl"),
            "formal answer was not independently bound in blind scoring")
    packets, budget = wire.ledger(leaf, actual)
    counts = prior.actual_attempts(leaf, actual, turn, budget)
    provided = defaultdict(list)
    current = defaultdict(list)
    shape_files = {item["sha256"]: item for item in shape["private_render_artifacts"]}
    root = (leaf / "review-originals").resolve()
    compared = []
    render_work = []
    old_native = read(NATIVE.with_name("M6-PLUGIN-REFINE-PAIRED-REVIEW-ENTRY-055") / "audit" / "NATIVE_MIXED_001.json")["independent"]
    before_and_after = [draft["paired_file"], draft["current_file"]]
    for packet in packets:
        reply = packet["provider_reply"]
        body = wire._packet_body(reply)
        when = packet["clock"]["wire_returned_ns"]
        if packet["args"].get("op") == "view_preview":
            render_work.append({"sequence": packet["clock"]["sequence"], "asked_to_publish": packet["args"].get("deliver_originals") == "current",
                                "image_work": body.get("work"), "delivery_work": body.get("originals_delivery"),
                                "ordinary_error": body.get("error"), "wire_returned_ns": when})
        if body.get("images"):
            for row in native_manifest(reply, shape_files):
                if row["role"] in ROLES and row["saved_state"]["preview_sha256"] == draft["current_file"]:
                    current[row["role"]].append({**row, "reply_at_ns": when})
        for row in publication(packet, draft, shape_files, root):
            provided[row["role"]].append({**row, "reply_at_ns": when, "reply_sha256": packet["reply_sha256"],
                                          "sequence": packet["clock"]["sequence"]})
        compared.append(prior.authenticate_pair(packet, before_and_after, old_native) if slot == "s02" else None)
    thread = actual["opened"]["thread_id"]
    seen, all_images, _ = intake(leaf, thread, turn["turn_id"], provided, current)
    final_linked, finals = text_originals(publicly_streamed, provided, final_text, posted)
    app_roles, desktop_route = installed_final_routes(leaf, final_linked, out.parent)
    opened = {role: open_exact(row["exact_link_from_final"]["target"], row["product_binding"], root,
                               closed_ns=shape["resources_observed_released_ns"], fresh_receipt_dir=out.parent / (slot + "_exact_open"))
              for role, row in final_linked.items() if role in app_roles}
    geom = prior.model_intake(leaf, actual, turn, packets, compared)
    evidence_fields = {"center", "coverage", "old_pair_labels", "noncenter_site", "noncenter_direction", "noncenter_alignment"}
    paired = min((item["actual_model_frame"]["at_ns"] for row in geom for item in row["model_intake"]
                  if evidence_fields <= set(item["facts"])), default=None)
    required = ("basis", "center", "review_site", "alignment_limit", "coverage")
    words = claim["independent_claims"]
    real_geometry = slot == "s01" or bool(paired and all(words.get(role, {}).get("supported_in_final_text")
                   and words[role].get("meaning", {}).get("independent_truth_match") is True for role in required)
                   and not claim["final_contradictions"] and turn["final_ns"] >= paired)
    usage = wire.prior.prior.last_turn_usage(leaf, actual, turn)
    at = lambda time: (time - posted)/1.e6 if time is not None else None
    first_roles = {role: {suffix: at(event["clock"]["at_ns"]) for suffix, event in entries.items()} for role, entries in seen.items()}
    has_originals = set(opened) == set(ROLES) and all(row["status"] == "opened_exact_png" for row in opened.values())
    clip_intake = set(seen) == set(ROLES) and all({"png", "link"} <= row.keys() for row in seen.values())
    good = has_originals and real_geometry and bool(final_text) and not claim["final_contradictions"] and counts["exact_combined"] <= 12
    reason = (None if good else "genuine_current_originals_not_published" if set(provided) != set(ROLES) else
              "published_links_not_all_visible_in_final" if set(final_linked) != set(ROLES) else
              "installed_client_did_not_resolve_all_literal_final_links" if app_roles != set(ROLES) else
              "user_open_did_not_verify" if not has_originals else "paired_geometry_or_final_incomplete")
    write(out, {"slot": slot, "passed": good, "first_unresolved": reason, "actual_scene_bindings": draft,
                "last_actual_pngs_entered_model_and_links": clip_intake, "per_role_actual_intake": seen,
                "all_model_pngs": all_images, "ordinary_published_roles": provided, "resolved_final_links": final_linked,
                "actual_final_link_syntax": finals, "user_file_opens": opened, "known_user_can_open_originals": has_originals,
                "installed_literal_path_route": desktop_route,
                "desktop_preview_actually_displayed": None, "human_click_observed": None,
                "blinded_final_contradictions": claim["final_contradictions"],
                "geometry_supported_and_correct": real_geometry, "geometry_real_intake_ms": at(paired), "geometry_calls": geom,
                "actual_guide_sent_to_model": prior.actual_guide(leaf, actual, turn), "real_render_and_publication_work": render_work,
                "ordinary_wire_bytes": {"requests": sum(packet["wire_tx_bytes"] for packet in packets),
                                        "responses": sum(packet["wire_rx_bytes"] for packet in packets)},
                "original_custody": shape, "actual_attempts": counts, "latest_model_usage": usage,
                "visible_claims_sealed": pin(claim_file), "wall_times": {"model_intake_ms": first_roles,
                    "first_provider_roles_ms": {role: at(min(item["reply_at_ns"] for item in values)) for role, values in provided.items()},
                    "both_visible_links_ms": max(row["first_public_ms"] for row in final_linked.values()) if has_originals else None,
                    "final_ms": at(turn["final_ns"]), "terminal_ms": at(turn["turn_terminal_ns"]),
                    "reaped_ms": at(shape["resources_observed_released_ns"]), "full_window_ns": actual["wall_ns"]}})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("legacy", "candidate", "extract", "seal", "formal"))
    parser.add_argument("--leaf", type=Path)
    parser.add_argument("--blind", type=Path)
    parser.add_argument("--decision", type=Path)
    parser.add_argument("--id")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.phase == "legacy":
        write(args.out, {slot: legacy(args.leaf / source["case"], slot) for slot, source in SLOTS.items()})
    elif args.phase == "candidate":
        qualification(args.leaf, args.out)
    elif args.phase == "extract":
        print(extract_slot(args.leaf, args.out))
    elif args.phase == "seal":
        seal(args.blind, args.decision, args.out)
    else:
        formal(args.leaf, args.blind, args.id, args.out)
