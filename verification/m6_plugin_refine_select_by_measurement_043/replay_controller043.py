"""Reconcile an already consumed first turn, without a new question or Blender."""
from __future__ import annotations

import argparse
from pathlib import Path
from shutil import copyfile, copytree
from tempfile import TemporaryDirectory
from unittest.mock import patch

import continue043 as transport

model, wire = transport.model, transport.wire
read, pin, checked, need, put = model.read, model.pin, model.checked, model.need, model.put


def replay(leaf, written):
    closed = read(leaf / "RESULT.json")
    native = read(leaf / "T1_NATIVE_QUALIFICATION.json")
    turn_file = leaf / "turn_1/TURN.json"
    turn = read(turn_file)
    prompt = read(turn_file.with_name("PROMPT.json"))
    expected, stage = native.get("draft"), None
    gate = {"eligible": False, "reasons": ["native_current_draft_missing"], "images": {}}
    original_namespace = None
    original_artifacts = [leaf / name for name in ("RESULT.json", "T1_NATIVE_QUALIFICATION.json",
                         "FIRST_GATE.json", "turn_1/TURN.json", "turn_1/PROMPT.json",
                         "app_protocol/RX.jsonl", "app_protocol/RX_TIMES.jsonl", "app_protocol/TX.jsonl")]
    original_artifacts.extend(sorted((leaf / "service_wire").glob("*/IN.jsonl")))
    original_artifacts.extend(sorted((leaf / "service_wire").glob("*/OUT.jsonl")))
    proof = {"no_model_submissions_made": 0, "no_blender_launches": 0, "original_slot": closed["id"],
             "original_submissions": closed["observed_turn_submissions"], "original_native_status": native["status"],
             "original_gate": read(leaf / "FIRST_GATE.json"), "original_inputs": [pin(p) for p in original_artifacts],
             "budget": closed["budget"], "catalog": closed["opened"]["catalog"],
             "controller": {"original": pin(Path(wire.__file__)), "live": pin(Path(transport.__file__)),
                            "offline_replay": pin(Path(__file__))}}
    raw_prefix = transport.prefix(leaf / "app_protocol", prompt["threadId"],
                                  turn["turn_id"], turn["turn_terminal_ns"])
    proof["actual_original_prefix"] = {"frames_through_first_terminal": len(raw_prefix),
                                       "terminal": raw_prefix[-1][0]}
    if expected is not None:
        stage = expected["strength"]
        oracle = wire.score043.load_oracle()
        need(stage in ("subtle", "light") and expected["evaluated_geometry_sha256"] == oracle["geometry"][stage],
             "Closed current draft does not match one frozen engineering exposure")
        stage_draft = {**expected, "strength": "subtle"}
        # The original gate accepts a subtle identity only. For a light-only
        # observation, redirect this local comparator to the archived light
        # images and geometry. The published experiment state remains light.
        oracle["stages"]["subtle"] = oracle["stages"][stage]
        oracle["geometry"]["subtle"] = oracle["geometry"][stage]
        actual_catalog = read(checked(closed["opened"]["catalog"]))
        tools = {(server, tool) for server, names in actual_catalog.items() for tool in names}
        need({server for server, _ in tools} == {model.SERVICE.SERVER}, "Original service catalog changed")
        original_wire_rows = wire.STOCK.wire_rows

        def from_actual_catalog(path, budget, _obsolete_namespace):
            return original_wire_rows(path, budget, tools)

        budget = read(checked(closed["budget"]))
        with TemporaryDirectory(prefix="he043_wire_replay_") as scratch:
            folder = Path(scratch)
            for child in ("app_protocol", "service_wire", "turn_1"):
                copytree(leaf / child, folder / child)
            kwargs = {"turn_path": folder / "turn_1/TURN.json", "budget_record": budget, "active_draft": stage_draft}
            with patch.object(wire.score043, "load_oracle", lambda: oracle):
                original_namespace = wire.first_turn_gate(folder, **kwargs)
                with patch.object(wire.STOCK, "wire_rows", from_actual_catalog):
                    gate = wire.first_turn_gate(folder, **kwargs)
            if gate["images"]:
                images = written.parent / (closed["id"] + "_REPLAY_PNG")
                images.mkdir(exist_ok=False)
                for role, evidence in gate["images"].items():
                    result_file = images / (role + ".png")
                    copyfile(checked(evidence["provider_png"]), result_file)
                    evidence["provider_png"] = pin(result_file)
    put(written, {**proof, "observed_original_draft": stage, "actual_namespace": model.SERVICE.SERVER,
                  "untreated_original_namespace_reader": original_namespace,
                  "offline_receipt_using_actual_namespace": gate,
                  "independently_proved_eligible_original_subtle": native["status"] == "pass" and gate["eligible"],
                  "qualified_live_dispatch_or_replacement": False})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--closed-slot", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    replay(args.closed_slot, args.output)


if __name__ == "__main__":
    main()
