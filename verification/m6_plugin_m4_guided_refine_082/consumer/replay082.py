"""Freeze the public 082 input and exercise dual-provider accounting before inference."""
from argparse import ArgumentParser
from base64 import b64decode
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_refine_prepare_selected_reference_081" / "consumer"))
import replay081 as prior
from replay080 import provider_requests
import meter078
import relay082 as relay

ROOT = prior.ROOT.parent / "M6-PLUGIN-M4-GUIDED-REFINE-082"
CONTRACT = "85a03217:verification/m6_m4_guided_refine_082/CASEBOOK.json"
need, pin, put, read, old = prior.need, prior.pin, prior.put, prior.read, prior.old
counter = relay.counter
SERVERS = frozenset({relay.NATIVE, relay.COMPANION})


def public_casebook():
    raw = subprocess.check_output(["git", "show", CONTRACT])
    _ = json.loads(raw)
    return raw


def historical_attachment():
    base = ROOT.parent / "M6-PLUGIN-EYE-SURFACE-DAMAGE-DISCRIMINATION-067/vision/formal/gated_001/s01"
    before = read(base / "RESULT.json")["front_attachment"]
    rx = base / "app_protocol/RX.jsonl"
    for off, frame in old.old.stream(rx):
        item = (frame.get("params") or {}).get("item") or {}
        if frame.get("method") != "rawResponseItem/completed" or item.get("role") != "user":
            continue
        blocks = [b for b in item.get("content", ()) if b.get("type") == "input_image"]
        if not blocks:
            continue
        block, = blocks
        header, encoded = block["image_url"].split(",", 1)
        data = b64decode(encoded, validate=True)
        need(header == "data:image/png;base64" and sha256(data).hexdigest() == before["sha256"]
             and len(data) == before["bytes"], "Earlier localImage user/model byte identity differs")
        return {"source": before, "actual_historic_user_model_frame": pin(rx), "frame_offset": off,
                "same_native_png_sha256": before["sha256"]}
    raise ValueError("Prior actual user-image input frame unavailable")


def mixed(original, out):
    old_rx = original / "app_protocol/RX.jsonl"
    timestamps = {row["offset"]: row["at_ns"] for _, row in old.old.stream(old_rx.with_name("RX_TIMES.jsonl"))}
    window = read(original / "MODEL_WINDOW.json")
    follow = read(original / "SECOND_QUESTION_WRITE_WINDOW.json")
    q1 = read(original / "turn_1/TURN.json")
    q2 = read(original / "turn_2/TURN.json")
    archived, native = provider_requests(original)
    rows = {row["execution_id"]: row for row in archived}
    out.mkdir(parents=True, exist_ok=False)
    for n in (1, 2):
        (out / f"turn_{n}").mkdir()
    put(out / "MODEL_WINDOW.json", window)
    put(out / "turn_1/TURN.json", {k: q1[k] for k in ("status", "turn_id", "turn_terminal_ns")})
    put(out / "turn_2/PROMPT.json", read(original / "turn_2/PROMPT.json"))
    ledger = old.old.APP.SERVICE.SETUP.new(out / "BUDGET.sqlite", "082-mixed-readonly-replay", relay.CAP)
    actual = {}
    crossed = None
    with patch.object(counter, "CAP", relay.CAP), patch.object(counter, "_state", relay.provider_state), \
         patch.object(meter078, "QUESTIONS", old.ARTEC):
        relay.initialize(ledger)
        relay.inherited.bind_operator(ledger, window["thread_id"])
        counter.bind_thread(ledger, window["thread_id"])
        relay.prepare_questions(ledger)
        old.old.APP.arm(ledger, window["begin_ns"], window["absolute_deadline_ns"])
        relay.inherited.transition(ledger, "setup", "formal")
        watch = meter078.SecondTurnObserver(out, lambda db, at, event: relay.app_observe(db, at, event, SERVERS))
        for offset, frame in old.old.stream(old_rx):
            stamp = timestamps[offset]
            if frame.get("id") == follow["turn_start_transport_id"]:
                relay.allow_second_question(ledger, follow["posted_ns"])
                watch.posted(follow)
            received = counter.app_execution(frame)
            if received:
                identity = received[0]
                orig = rows[identity]
                ordinal = orig["ordinal"]
                provider = orig["provider"]
                server = relay.NATIVE if ordinal % 2 else relay.COMPANION
                frame["params"]["item"]["server"] = server  # Label substitution in this test, no live M4 call.
            watch(ledger, stamp, frame)
            if received and received[4] == "item/started" and provider:
                _, _, wire, want = native[identity]
                need(sha256(wire).hexdigest() == provider["sha256"], "Recorded original provider bytes changed")
                with counter.connect(ledger) as db, patch.object(counter, "perf_counter_ns", return_value=provider["decided_ns"]):
                    if ordinal == 18:
                        with patch.object(counter, "SERVER", relay.NATIVE if server == relay.COMPANION else relay.COMPANION):
                            _, rejected, _ = counter.admit(db, counter.SERVER, want, wire, allowed=True)
                            crossed = rejected
                    with patch.object(counter, "SERVER", server):
                        seq, decision, deadline = counter.admit(db, server, want, wire, allowed=True)
                need(decision == provider["reason"] and deadline == window["absolute_deadline_ns"],
                     "Dual provider admission changed the original common total or old deadline")
                actual[ordinal] = {"provider_namespace_test_label": server, "app_offset": offset, "decision": decision, "row": seq}
    need(watch.advanced and actual[18]["decision"] == "admitted" and actual[19]["decision"] == "budget"
         and actual[18]["provider_namespace_test_label"] != actual[19]["provider_namespace_test_label"]
         and crossed == "unbound_execution", "Separate namespace reused another provider's execution identity")
    return {"status": "passed", "source_raw_080": pin(old_rx), "ordinal_18_19": {n: actual[n] for n in (18, 19)},
            "crossed_namespace_refused": crossed, "same_thread_q2": q2["turn_id"], "all_mixed_admissions": actual,
            "simulation_boundary": "original hashed App/request frames with synthetic alternating namespace labels; no live provider was dispatched"}


def freeze(out):
    raw = public_casebook()
    cfg = json.loads(raw)
    picture = cfg["m6_first_user_image_artec_both_arms"]
    p = pin(Path(picture["path"]))
    need(p["sha256"] == picture["sha256"] and p["bytes"] == picture["bytes"]
         and cfg["slot_order"] == ["artec_A", "artec_B", "wind_readonly"], "Frozen 082 public casebook changed")
    older = prior.last.ROOT / "consumer/formal_001/artec_B"
    raw_replay = prior.replay(older, out / "historical_exact_single_server")
    mix = mixed(older, out / "mixed_label_control")
    return put(out / "SUMMARY.json", {"status": "passed", "casebook_git_object": CONTRACT, "sha256": sha256(raw).hexdigest(),
               "frozen_original_public_image": p, "actual_earlier_app_attachment": historical_attachment(),
               "historical_exact_cap_replay": raw_replay, "mixed_namespace_test": mix,
               "controller_pins": {source.name: pin(source) for source in (Path(__file__), Path(relay.__file__))},
               "model_calls": 0, "blender_started": 0})


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    print(freeze(ROOT / "consumer" / cli.parse_args().generation))
