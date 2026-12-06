"""Bind fresh 087 scenes to the two actual 086 argument failures."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_refine_reviewed_draft_decision_086" / "consumer"))
import app086 as prior

CONTRACT = "d9d92eeda"
OBJECT = "verification/m6_decision_argument_recovery_087/CASEBOOK.json"
RAW = subprocess.check_output(["git", "show", f"{CONTRACT}:{OBJECT}"], cwd=HERE)
CASEBOOK = json.loads(RAW)
ROOT = prior.ROOT.parent / CASEBOOK["cycle_id"]
need, pin, checked, put, read = prior.need, prior.pin, prior.checked, prior.put, prior.read
OLD = prior.ROOT / "consumer/formal_001"


def item(folder, ident, direction):
    path = folder / (direction + ".jsonl")
    with path.open("rb") as stream:
        line, = (line for line in stream if str(json.loads(line).get("id")) == str(ident))
    return json.loads(line), {"file": pin(path), "line_sha256": sha256(line).hexdigest()}


def body(frame):
    return json.loads(frame["result"]["content"][0]["text"])


def historical_wires():
    proofs = {}
    for slot, earlier in CASEBOOK["historical_requests_engineering_only"].items():
        proofs[slot] = {}
        for kind, wire in earlier["wires"].items():
            folder = OLD / slot / "service_wire" / str(wire["wrapper_pid"])
            frames = {}
            for direction in ("IN", "OUT"):
                frames[direction], proof = item(folder, wire["rpc_id"], direction)
                need(proof["line_sha256"] == wire[direction.lower() + "_line_sha256"], "Frozen previous ordinary line changed")
                proofs[slot].setdefault(kind, {})[direction] = proof
            if kind == "rejected":
                need(frames["IN"]["params"]["arguments"] == earlier["error_request"] and
                     body(frames["OUT"]) == earlier["error_reply"], "Earlier actual failure material changed")
            if kind == "accepted":
                need(frames["IN"]["params"]["arguments"] == earlier["issued_correct_request"] and
                     body(frames["OUT"])["status"] == "verified", "Earlier actual accepted result changed")
    return proofs


def replay():
    older = prior.ROOT / "consumer/replay_001/SUMMARY.json"
    seed = read(older)["seed_protocol"]
    planned = CASEBOOK["formal"]
    old = prior.CASEBOOK["formal"]["end_to_end_and_wind"]
    need(planned["artec"]["questions"] == old["artec_questions"] and
         planned["wind"]["questions"][:1] == old["wind_questions"] and
         prior.MODE.photo_pin()["sha256"] == planned["artec"]["initial_png"], "Original prompt/photo drift")
    folder = OLD / "end_to_end_B" / "service_wire" / str(CASEBOOK["historical_requests_engineering_only"]["end_to_end_B"]["wires"]["view"]["wrapper_pid"])
    regional, issued = item(folder, 5, "OUT")
    prep, actual = item(folder, 8, "IN")
    args = prep["params"]["arguments"]
    chosen, = (candidate for candidate in body(regional)["observation_to_trial"]["candidates"]
               if candidate["next_request"]["arguments"]["observation_ref"] == args["observation_ref"])
    need(chosen["target_triangle"] == chosen["reference_triangle"] == 73260 and args["strength"] == "moderate",
         "Previous natural second point did not have actual same-material preparation")
    native, verified = item(folder, 8, "OUT")
    need(body(native)["status"] == "prepared" and
         body(native)["source_region"]["region_ref"]["source_triangle_indices"] == [73260], "Prior resolved geometry changed")
    alternate = {"op": "prepare_reference_trial", "session_id": args["session_id"],
                 "strength": args["strength"], **chosen["selection"]}
    return {"status": "passed", "casebook_sha256": sha256(RAW).hexdigest(), "historical": historical_wires(),
            "engineering_only": {"73271": seed, "73260": alternate}, "seed_from_086": pin(older),
            "actual_73260_selection": {"regional": issued, "request": actual, "preparation": verified},
            "new_model_turns": 0}


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("generation")
    args = parser.parse_args()
    need(args.generation.isidentifier(), "Generation must stay within the isolated 087 artifact tree")
    output = ROOT / "consumer" / args.generation
    output.mkdir(parents=True, exist_ok=False)
    print(put(output / "SUMMARY.json", replay()))
