"""Independently check 057 qualification bodies at the recorded App and service edges."""
from hashlib import sha256
import json
from pathlib import Path

from geometry057 import ROOT, check_pin, check_reply, pin, put, read, require


def wire_frame(path, cursor):
    with path.open("rb") as source:
        source.seek(cursor["offset"])
        data = source.read(cursor["bytes"])
    require(sha256(data).hexdigest() == cursor["sha256"], "ordinary wire frame moved")
    return json.loads(data)


def evidence(leaf, index, recovered=None):
    receipt = read(recovered or leaf / "RESULT.json")
    trace = receipt["direct_wire"]
    require(trace["models"] == 0 and trace["native"]["owned_exit_receipts"]["all_owned_closed"]
            and trace["native"]["unchanged_before"]["sha256"] == trace["native"]["unchanged_after"]["sha256"],
            "recorded route lacks zero-model close or native custody")
    call = trace["calls"][index - 1]
    app_q = wire_frame(leaf / "app_protocol/TX.jsonl", call["app_request"])
    app_r = wire_frame(leaf / "app_protocol/RX.jsonl", call["app_response"])
    service_q = wire_frame(Path(call["provider_in"]["path"]), call["provider_request"])
    service_r = wire_frame(Path(call["provider_out"]["path"]), call["provider_response"])
    service = service_q["params"]
    app = app_q["params"]
    require(app_q["method"] == "mcpServer/tool/call" and app_q["id"] == app_r["id"]
            and service_q["method"] == "tools/call" and service_q["id"] == service_r["id"]
            and app["threadId"] == receipt["opened"]["thread_id"]
            and app["tool"] == service["name"] and app["arguments"] == service["arguments"]
            and app_r["result"] == service_r["result"], "tool call did not round-trip to actual same host")
    packet = app_r["result"]
    action = leaf / f"CLIENT_ACTION_{index:02d}.json"
    require(read(action)["reply"] == packet, "derived client action receipt is not actual reply")
    body = json.loads(packet["content"][0]["text"])
    return app["arguments"], body, {"client": pin(action), "provider": call["provider_response"],
                                   "app": call["app_response"], "business_wall_ns": call["business_wall_ns"],
                                   "app_is_error": packet["isError"], "reply_blocks": len(packet["content"])}


def binding_check(body, case, stages):
    for role in ("before", "current"):
        phase = case[role]
        binding = body["bilateral_change"]["binding"]
        require(binding[role + "_stage"] == phase and
                binding[role + "_file_sha256"] == stages[phase]["source"]["sha256"] and
                binding[role + "_native_sha256"] == stages[phase]["array"]["sha256"],
                "ordinary case was measured from a different saved draft")


def prove():
    fixed = read(ROOT / "geometry/POINT_TRUTH_001.json")
    cases, stages = fixed["cases"], fixed["native_stages"]
    run = ROOT / "preflight/candidate_001"
    reports = []
    for slot, key in (("s01_p05","base_to_subtle"), ("s02_p01","base_to_subtle"), ("s03_p01","base_to_light"),
                      ("same","same_light")):
        request, body, raw = evidence(run / slot, 1)
        case = cases[key]
        binding_check(body, case, stages)
        result = check_reply(body, case)
        detail = body["bilateral_change"]
        require(request["measurement_detail"] == "points" and body["read_only"] is True and body["writes"] == 0
                and raw["reply_blocks"] == 1 and type(detail["point_detail_format_wall_ns"]) is int
                and detail["point_detail_format_wall_ns"] >= 0, "ordinary detail boundary differs")
        record = {"slot": slot, "pair": key, "explicit": {**raw, **result}, "work": detail["work"],
                  "point_detail_format_wall_ns": detail["point_detail_format_wall_ns"]}
        if slot != "same":
            fallback, summary, summary_raw = evidence(run / slot, 2)
            require({k: v for k, v in request.items() if k != "measurement_detail"} == fallback,
                    "fallback changed more than the detail selector")
            binding_check(summary, case, stages)
            require(detail["work"] == summary["bilateral_change"]["work"] and summary_raw["reply_blocks"] == 1,
                    "ordinary point mode changed ray counts or media traffic")
            record["default"] = {**summary_raw, **check_reply(summary, case, detail=False)}
        reports.append(record)
    controls = []
    for slot, index, reason in (
        ("foreground", 1, "historical_live_reopen_does_not_match_pinned_draft"),
        ("foreign", 1, "opposite_eye_reference_mismatch_or_expired"),
        ("foreign", 2, "opposite_eye_session_mismatch"),
        *(("invalid", index, "local_refine_operation_arguments_invalid") for index in (1, 2, 3)),
    ):
        recovered = None
        if slot == "foreign":
            recovered = run.parent / "recovery_001/FOREIGN_REASSESSMENT.json"
            require(read(recovered)["model_or_host_reexecuted"] is False,
                    "foreign control was rerun")
        _, body, raw = evidence(run / slot, index, recovered)
        paired = body.get("bilateral_change", {})
        require("point_detail" not in paired and (paired.get("reason") or body.get("error")) == reason,
                "invalid source or selector yielded points")
        controls.append({"slot": slot, "call": index, "reason": reason, **raw})
    base_input, base_measure, base_receipt = evidence(ROOT / "preflight/base_001/s03_p01", 5)
    cand_input, cand_measure, cand_receipt = evidence(run / "s03_p01", 5)
    require(base_measure.pop("scope_ref") == base_input["scope_ref"]
            and cand_measure.pop("scope_ref") == cand_input["scope_ref"]
            and base_measure == cand_measure and cand_measure["status"] == "target_depth_unknown",
            "ordinary standalone measure(points) changed on this saved source")
    image_proof = run / "photo_regression/USER_LINK_PERSISTENCE.json"
    photo_open = read(image_proof)
    _, photo_reply, photo_raw = evidence(run / "photo_regression", 1)
    before = ROOT.with_name("M6-PLUGIN-REFINE-USER-OPENABLE-ORIGINALS-056") / "audit/S02_ASSOCIATED_001.json"
    preserved = read(before)["user_file_opens"]
    require(photo_open["status"] == "pass" and set(photo_open["pngs"]) == set(preserved),
            "existing photo route did not independently reopen both current views")
    for role, previous in preserved.items():
        pixels = photo_open["pngs"][role]
        for field in ("sha256", "bytes", "height", "width"):
            require(pixels[field] == previous["pixels"][field], "056 source photo fingerprint changed")
        require(pixels["raster_sha256"] == previous["pixels"]["rgb_sha256"], "056 source photo pixels changed")
        check_pin(previous["opened"])
    require(photo_reply["status"] == "preview_view", "photo regression request did not use normal view")
    return {"status":"pass", "slots":reports, "source_and_argument_controls":controls,
            "ordinary_measure_points": {"A": base_receipt, "B": cand_receipt, "status": cand_measure["status"]},
            "ordinary_photo_control":{"actual":photo_raw, "current_receipt":pin(image_proof), "056_prior":pin(before)}}


if __name__ == "__main__":
    put(ROOT / "geometry/REAL_B_POINT_PROOF_001.json", prove())
