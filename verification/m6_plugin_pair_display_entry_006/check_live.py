"""Verify live qualification against actual MCP frames and owned host receipts."""
from __future__ import annotations

from fractions import Fraction
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from prepare import RAW, checked, pin, read, require, save


STAGE = RAW / "runtime/formal_001"


def verify():
    summary = read(STAGE / "RESULT.json")
    plan = read(RAW / "LIVE_PLAN.json")
    truth = plan["truth"]
    require(summary["status"] == "pass" and summary["measured_business_calls"] == 4,
            "Formal direct production run did not pass")
    lanes = {}
    compare = {}
    trace_ids = set()
    for arm, ref in summary["arms"].items():
        folder = STAGE / arm
        run = read(checked(ref))
        edition = read(checked(run["install"]))
        close = read(checked(run["service_close"]))
        host = read(folder / "native/TERMINAL_OWNERSHIP.json")
        launch = read(folder / "service/LAUNCH.json")
        before, after = (read(folder / f"{step}.json") for step in ("BEFORE", "AFTER"))
        require(before["pid"] == after["pid"] == host["pid"] and before["geometry"] == after["geometry"]
                and not before["background"] and before["main_thread"], "Wrong Blender geometry or host")
        require(launch["no_intermediary_relay"] and launch["launcher"] == edition["launcher"]
                and run["identity"]["runtime_constructor"]["identity_check"]["actual"]["source_sha256"]
                == edition["source_sha256"], "Wrong service installation or transport")
        require(close["reader_joined"] and not close["forced"] and close["clean"]
                and all(proc["exit_code"] == proc["wait_result"] == 0 and proc["owned_held_handle"]
                        for proc in close["processes"].values())
                and host["process_reaped"] and host["exit_code"] == 0 and not host["forced"]
                and not host["released_port"]["rows"], "Owned process or TCP shutdown incomplete")
        native = run["actual_blender_reads"]
        stdout = checked(native["native_stdout"]).read_text(encoding="utf-8")
        require(all(command in stdout for command in native["queued_commands"])
                and native["accepted_socket_connections"] == len(native["queued_commands"]) == 6
                and len(native["verified_QA_commands"]) == 4 and native["business_native_request_count"] == 2,
                "Unexpected native reads")
        rows = []
        equivalent = []
        for label, record in run["calls"].items():
            request = read(checked(record["tx"]))
            reply = read(checked(record["rx"]))
            proof = run["proof"][label]
            content, = reply["result"]["content"]
            body = json.loads(content["text"])
            require(request["id"] == reply["id"] == record["id"]
                    and request["params"] == {"name": "human_eye_scene_observe", "arguments": plan["arguments"]}
                    and not reply["result"]["isError"] and body == proof["reply_body"], "Incorrect wire proof")
            trace = proof["trace"]
            trace_id = body.pop("trace_id")
            require(trace_id == trace["trace_id"] == proof["observation"]["trace_id"]
                    and trace_id not in trace_ids, "Wrong or reused trace ID")
            trace_ids.add(trace_id)
            binding = body["binding"]
            require(binding.pop("runtime_source_sha256") == edition["source_sha256"]
                    and binding.pop("scene_revision") == proof["observation"]["scene_revision"]
                    and binding.pop("scene_fingerprint")
                    and [obj["name"] for obj in binding["objects"]] == truth["names"], "Wrong pair source")
            measurement = body["facts"]["surface_proximity"]["value"]
            witness = measurement["nearest_witness"]
            separation = sum((Fraction(y) - Fraction(x)) ** 2
                             for x, y in zip(witness["a"], witness["b"], strict=True))
            expected_mm = truth["distance_mm"] if arm == "B" else None
            require(separation == Fraction(truth["exact_squared_m"]) and witness == truth["witness"]
                    and measurement["distance_m"] == truth["distance_m"]
                    and measurement.pop("distance_mm", None) == expected_mm, "Wrong geometry or display")
            work = proof["observation"]["task_work"]
            require(work["result_cache_hit"] == (label == "repeat")
                    and work["surface_pair_count"] == int(label == "cold"), "Wrong compute/cache counters")
            rows.append({"label": label, "trace_id": trace_id, "distance_mm": expected_mm,
                         "tx": record["tx"], "rx": record["rx"], "wall_ns": record["read_ns"] - record["write_ns"]})
            equivalent.append(body)
        compare[arm] = (before["geometry"], run["catalog"], equivalent)
        lanes[arm] = {"source_sha256": edition["source_sha256"], "arm": ref, "calls": rows,
                      "host_exit_pid": host["pid"], "natural_native_reads": native["business_native_request_count"]}
    require(compare["A"] == compare["B"] and len(trace_ids) == 4, "Pair/case/catalog mismatch between arms")
    require([b["rx"]["bytes"] - a["rx"]["bytes"] for a, b in zip(lanes["A"]["calls"], lanes["B"]["calls"],
                                                                  strict=True)] == [26, 26],
            "Unexpected original wire growth")
    return save(RAW / "INDEPENDENT_LIVE_CHECK.json", {"status": "pass", "model_turns": 0, "arms": lanes})


if __name__ == "__main__":
    print(verify())
