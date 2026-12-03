"""Resume the unstarted B business path after its resident bundle startup error."""
from pathlib import Path

import run046 as run


ORIGINAL = run.ROOT / "engineering/controlled_pair_001"
RECOVERED = run.ROOT / "engineering/controlled_pair_bundle_recovery_001"
SOURCE = run.ROOT / "candidate_bundle_recovery/src"
COMMIT = "3522e7331f75543e0914b8f1ea847a48b3ecbb5a"


def main():
    prior = run.read(ORIGINAL / "RESULT.json")
    a, b = ORIGINAL / "A", ORIGINAL / "B"
    run.need(prior["arms"]["A"]["status"] == "saved_verified" and prior["arms"]["B"]["status"] == "fail",
             "Only the never-started B lane may recover")
    stderr = b / "ordinary/STDERR.txt"
    tx, rx = b / "ordinary/TX.jsonl", b / "ordinary/RX.jsonl"
    run.need("local_refine_blender_source_limit" in stderr.read_text("utf8")
             and rx.stat().st_size == 0 and tx.read_bytes().count(b"\n") == 1
             and b'"method": "initialize"' in tx.read_bytes() and not list((b / "delivery").glob("*.blend*")),
             "The first B run might have consumed a scientific trial")
    cfg = run.read(run.ROOT / "intake/FROZEN.json")
    public_path = run.checked(cfg["locked"]["main_public"])
    public, guide = run.checked_public_package(public_path)
    plan = run.read(ORIGINAL / "PLAN.json")
    run.need(plan["public_input"] == run.pin(public_path) and plan["runner"] == run.pin(Path(run.__file__)),
             "The solver comparison inputs or original runner drifted")
    run.archive.ROOT, run.archive.CONTRACT, run.archive.SESSION = run.ROOT, run.CONTRACT, run.SESSION
    run.archive.select(SOURCE).stage_source(COMMIT)
    exported = run.select(SOURCE)
    root = SOURCE / "human_eye_plugin"
    sizes = {name: (root / f"{name}.py").stat().st_size
             for name in ("local_refine_native", "local_refine_transition_guide")}
    run.need(max(sizes.values()) <= 128 * 1024 and exported["commit"] == COMMIT, "Bundle identity mismatch")
    run.put(run.ROOT / "intake/BUNDLE_RECOVERY.json", {
        "same_public": run.pin(public_path), "same_frozen_method": cfg["locked"]["method"],
        "original_A": run.pin(a / "RESULT.json"), "original_B": run.pin(b / "RESULT.json"),
        "startup_stderr": run.pin(stderr), "original_B_tx": run.pin(tx), "original_B_rx": run.pin(rx),
        "new_B_commit": COMMIT, "original_B_commit": run.CANDIDATE, "old_source_ceiling_bytes": 128 * 1024,
        "actual_module_sizes": sizes, "accepted_business_in_first_B": 0,
        "only_change": "move new helper to its resident module, register module, retain original size cap and solver",
    })
    RECOVERED.mkdir(parents=True, exist_ok=False)
    result = run.run_case(RECOVERED / "B", public, arm="B", source_dir=SOURCE,
                          expected_commit=COMMIT, guide=guide)
    status = "both_saved_verified" if result["status"] == "saved_verified" else "pair_incomplete"
    run.put(RECOVERED / "RESULT.json", {"status": status, "original_A": run.pin(a/"RESULT.json"),
                                       "B": run.pin(RECOVERED/"B/RESULT.json"), "models": 0})


if __name__ == "__main__":
    main()
