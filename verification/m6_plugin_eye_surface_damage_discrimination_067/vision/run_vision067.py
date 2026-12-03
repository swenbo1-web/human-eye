"""Lead one existing Pro session to actual same-turn evidence before opening remaining slots."""

from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import sys
from threading import Lock
from time import perf_counter_ns as now
import traceback
from unittest.mock import patch

from prepare_vision067 import HERE, ROOT, SLOTS, pin
from binding_vision067 import SecondTurnBinding

sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_eye_surface_reconstruction_066" / "vision"))
import run_vision066 as prior
from audit_vision066 import inspect_slot

need, put, read, checked = prior.need, prior.put, prior.read, prior.checked
PROMPT = prior.PROMPT
FOLLOW = ("请复核刚才的判断。请用普通只读观察，取得当前同一张脸的斜侧、中性材质原图，并对你认为最值得复看的"
          "一至两处实际做三维表面位置与周围起伏核实。位置由你根据首图决定。请说清哪处证据支持几何、哪处可能只是法线"
          "或光照、哪里因遮挡或证据不足仍不明确，最多报告两处。若现场数字或图没到达，请直说。不要试修、改形或保存。")
PROBES = [[.37, .66], [.62, .68]]
CAP, WINDOW_NS, SERVICE, TOOLS = prior.CAP, prior.WINDOW_NS, prior.SERVICE, prior.TOOLS
APP, OLD = prior.APP, prior.OLD


class BoundVisionApp(prior.VisionApp):
    def __init__(self, leaf, work, route_file, ledger):
        self.observer = None
        self.second_expected = None
        self.counter_error = None
        self.ledger = ledger
        self.frame_guard = Lock()
        super().__init__(leaf, work, route_file)

    def accept_second(self, thread):
        need(self.observer is None and self.second_expected is None, "Existing second-turn authorization")
        self.second_expected = thread

    def send_request(self, method, params):
        if method != "turn/start" or self.second_expected is None:
            return super().send_request(method, params)
        with self.frame_guard:
            need(params.get("threadId") == self.second_expected and params["input"] ==
                 [{"type": "text", "text": FOLLOW, "text_elements": []}], "Cannot authorize changed second turn")
            self.observer = SecondTurnBinding(self.ledger, self.second_expected)
            receipt = super().send_request(method, params)
            self.observer.arm(receipt[0])
            self.second_expected = None
            return receipt

    def _read(self, stream, leaf, listen):
        if not listen:
            return super()._read(stream, leaf, listen)
        offset = 0
        with (self.archive / leaf).open("xb", buffering=0) as wire:
            with (self.archive / "RX_TIMES.jsonl").open("xb", buffering=0) as clocks:
                for line in iter(stream.readline, b""):
                    stamp = now()
                    mark = (json.dumps({"at_ns": stamp, "offset": offset, "bytes": len(line)}, separators=(",", ":"))
                            + "\n").encode("utf8")
                    need(wire.write(line) == len(line) and clocks.write(mark) == len(mark), "Owned App trace truncated")
                    offset += len(line)
                    with self.frame_guard:
                        if self.observer is not None and self.counter_error is None:
                            try:
                                self.observer.observe(stamp, json.loads(line))
                            except Exception:
                                self.counter_error = {"at_ns": stamp, "reason": traceback.format_exc()}
                                put(self.folder / "COUNTER_OBSERVER_ERROR.json", self.counter_error)
                                APP.close(self.ledger)
                    self.messages.put((stamp, line))
        self.messages.put((now(), None))

    def route_failure(self, since):
        return self.counter_error or super().route_failure(since)


def application_cleanup(leaf, app, ledger, result, *, formal):
    if app is not None:
        result["observed_turn_submissions"] = prior.submission(leaf, result, formal)
        if app.observer is not None:
            record = leaf / "SECOND_TURN_BINDING.json"
            put(record, {"request": app.observer.request, "actual_app_turn": app.observer.turn, "events": app.observer.events,
                         "observer_error": app.counter_error})
            result["exact_app_execution_binding"] = pin(record)
    OLD.close(leaf, app, ledger, result)


def run_case(leaf, fixture, source, *, formal=False, admitted=None):
    leaf.mkdir(parents=True, exist_ok=False)
    app = ledger = None
    start = now()
    result = {"status": "incomplete", "operator_calls": [], "model_slots_allowed": int(formal)}
    try:
        with patch.object(prior, "ROOT", ROOT), prior.native_case(leaf, fixture, source) as (owner, config, media, identity):
            try:
                work = leaf / "work"
                work.mkdir()
                route_file, ledger = prior.route(leaf, work, config, source, owner, identity)
                app = BoundVisionApp(leaf, work, route_file, ledger)
                result["opened"] = opened = prior.open_app(app, route_file, leaf)
                if admitted:
                    need(read(checked(opened["catalog"])) == read(checked(admitted["opened"]["catalog"])),
                         "Real formal and preflight App catalogs differ")
                prior.relay.controller.bind_operator(ledger, opened["thread_id"])
                front, content = prior.images(prior.ask(app, opened, ledger, "front", result["operator_calls"]), media, ("front",))
                with (work / "front.png").open("xb") as stream:
                    stream.write(content[0])
                need(all(row["width"] == row["height"] == 1440 for row in front["photo_delivery"]),
                     "Ordinary provider resized native front")
                result.update(front_attachment=pin(work / "front.png"), native_binding=front["native_binding"])
                if not formal:
                    raw = prior.ask(app, opened, ledger, "evidence", result["operator_calls"], points=PROBES)
                    proof, _ = prior.images(raw, media, ("oblique_a", "oblique_b", "neutral"))
                    good = [hit for hit in proof["point_checks"] if hit.get("status") == "measured_current_skin" and
                            hit.get("source", {}).get("native_triangle") is not None and hit.get("local_shape", {}).get("samples")]
                    need(proof["native_binding"] == front["native_binding"] and len(good) > 0,
                         "Actual App did not receive usable current native geometry")
                    result.update(status="pass_zero_model_all_originals_native", point_proofs=good,
                                  delivered_photo_roles=proof["photo_delivery"])
                else:
                    start_turn = now()
                    end = start_turn + WINDOW_NS
                    need(end + 18_000_000_000 < owner.deadline_ns, "No ordinary App double-turn owner window")
                    APP.arm(ledger, start_turn, end)
                    app.first_attachment = work / "front.png"
                    first = APP.ordinary_turn(app, opened["thread_id"], leaf, 1, PROMPT, end, {SERVICE: TOOLS})
                    result["first_read"] = pin(leaf / "turn_1/TURN.json")
                    if first["status"] == "pass":
                        put(leaf / "FIRST_DECISION_FROZEN.json", {"ordinary_turn": result["first_read"],
                            "user_visible_final": first["final"]["artifact"], "front_png": result["front_attachment"],
                            "frozen_before_ordinary_evidence": True, "frozen_ns": now()})
                        prior.relay.controller.transition(ledger, "setup", "formal")
                        app.accept_second(opened["thread_id"])
                        second = APP.ordinary_turn(app, opened["thread_id"], leaf, 2, FOLLOW, end, {SERVICE: TOOLS})
                        result["second_read"] = pin(leaf / "turn_2/TURN.json")
                        result["status"] = "answered" if second["status"] == "pass" else "second_turn_failure"
                    else:
                        result["status"] = "first_turn_failure"
            except Exception:
                result["client_failure"] = traceback.format_exc()
            finally:
                try:
                    with patch.object(prior, "FOLLOW", FOLLOW):
                        application_cleanup(leaf, app, ledger, result, formal=formal)
                except Exception:
                    result["close_failure"] = traceback.format_exc()
    except Exception:
        result["native_failure"] = traceback.format_exc()
    finally:
        result.update(wall_ns=now()-start, owner_exit=pin(leaf / "OWNER_EXIT.json") if (leaf / "OWNER_EXIT.json").is_file() else None)
        put(leaf / "RESULT.json", result)
        print(leaf, result["status"], result.get("client_failure") or result.get("close_failure") or result.get("native_failure") or "", flush=True)
    return result


def check_model_delivery(leaf, scoring, slot, fixtures):
    actual = inspect_slot(leaf, scoring, slot, fixtures[slot])
    turns = actual["turns"]
    first = turns.get(1, {})
    second = turns.get(2, {})
    evidence = [row for row in second.get("actual_model_echo_images", []) if row["sha_matches_original"]
                and tuple(row["size"]) == (1440, 1440)]
    supported = [record for record in second.get("matched_native_text", []) if any(
        row.get("status") == "measured_current_skin" and row.get("source", {}).get("native_triangle") is not None and
        row.get("local_shape", {}).get("samples") for row in record["native_points"])]
    expected_first = first.get("actual_model_echo_images", [])
    same_request = set()
    for entry in supported:
        matching = [row["sha_matches_original"] for row in evidence if row["call_id"] == entry["call_id"] and
                    row["turn"] == entry["turn"]]
        if matching == ["oblique_a", "oblique_b", "neutral"]:
            same_request.add(entry["call_id"])
    first_is_only_exact_front = len(expected_first) == 1 and expected_first[0]["sha_matches_original"] == "front" and (
        tuple(expected_first[0]["size"]) == (1440,1440))
    result = read(leaf / "RESULT.json")
    binding = read(checked(result["exact_app_execution_binding"])) if result.get("exact_app_execution_binding") else {}
    ok = (first_is_only_exact_front and actual["actual_declared_turns"] == 2 and bool(same_request) and
          binding.get("actual_app_turn") == second.get("id") and not binding.get("observer_error") and result.get("app_close", {}).get("exit_code") == 0
          and not result.get("close_failure") and read(checked(result["owner_exit"]))["status"] == "pass")
    return {"status": "pass" if ok else "missing_same_turn_originals_or_numeric_evidence", "first_is_only_exact_front": first_is_only_exact_front,
            "same_request_calls": sorted(same_request), "all_ordinary_evidence_originals_entered_second_turn": evidence,
            "independent_actual_wire": actual, "verified_binding": binding}


def run(args):
    fixture_envelope = read(args.rasters)
    fixtures = fixture_envelope["cases"]
    source = prior.source_identity(args.source)
    if args.mode == "preflight":
        destination = ROOT / "preflight" / args.generation
        destination.mkdir(parents=True, exist_ok=False)
        completed = {}
        for slot in args.slots:
            leaf = destination / slot
            run_case(leaf, fixtures[slot], args.source)
            completed[slot] = pin(leaf / "RESULT.json")
        put(destination / "SUMMARY.json", {"slots": completed, "vision_source": source, "raster_binding": pin(args.rasters), "models": 0})
        return True
    gate = read(args.gate)
    need(gate["status"] == "pass" and gate["vision_source"] == source and gate["rasters"] == pin(args.rasters)
         and gate["sequence"] == list(SLOTS) and gate["prompts"] == [PROMPT, FOLLOW], "No matching engineering gate for actual first session")
    scoring = read(checked(gate["scoring"]))
    controls = {slot: read(checked(pin_)) for slot,pin_ in gate["actual_app"].items()}
    checked(gate["r1_replay"])
    dest = ROOT / "formal" / args.generation
    dest.mkdir(parents=True, exist_ok=False)
    claim = {"gate": pin(args.gate), "destination": str(dest), "order": list(SLOTS),
             "slots_allowed": 4, "runner": pin(Path(__file__)), "tokens_provider": [prior.MODEL, prior.EFFORT],
             "began_ns": now(), "first_session_must_deliver_real_same_turn_originals_and_native_numbers": True}
    put(ROOT / "FORMAL_CLAIM.json", claim)
    results = {}
    for slot in SLOTS:
        leaf = dest / slot
        run_case(leaf, fixtures[slot], args.source, formal=True, admitted=controls[slot])
        path = leaf / "GATE_AND_SCORE.json"
        verdict = check_model_delivery(leaf, scoring, slot, fixtures)
        put(path, verdict)
        results[slot] = pin(path)
        if slot == "s01" and verdict["status"] != "pass":
            break
    put(dest / "SUMMARY.json", {"order": list(SLOTS), "results": results, "execution_gate": "same real second turn, images and native numeric text",
                               "no_repetitions": True, "unlaunched": [slot for slot in SLOTS if slot not in results]})
    return True


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("preflight", "formal"))
    parser.add_argument("generation")
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--rasters", type=Path, default=ROOT / "rasters/near_001/SUMMARY.json")
    parser.add_argument("--slots", nargs="+", choices=tuple(SLOTS), default=tuple(SLOTS))
    parser.add_argument("--gate", type=Path)
    raise SystemExit(0 if run(parser.parse_args()) else 1)
