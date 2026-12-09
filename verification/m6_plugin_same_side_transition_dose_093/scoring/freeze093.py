"""Pin the inherited 67-face and five-shift Lee evaluation before any 093 draft."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

import numpy as np


HERE = Path(__file__).resolve().parent
VERIFY = HERE.parents[1]
sys.path.insert(0, str(VERIFY / "m6_plugin_restoration_reference_choice_092/scoring"))
import freeze092 as previous

MASTER = "880bbc8b509a79acc96073d57a003f06699e49f7"
SOURCE = "verification/m6_same_side_transition_dose_093/BASELINE.json"
RUNS = previous.RUNS
ROOT = RUNS / "M6-PLUGIN-SAME-SIDE-TRANSITION-DOSE-093"
PRIVATE = ROOT / "scoring"
LOCK = PRIVATE / "INDEPENDENT_SCOPE_093.json"
BASELINE = PRIVATE / "BASELINE.json"
ARCHIVE = previous.ROOT

assert_that, exact, pin, read, save = (previous.assert_that, previous.exact,
                                       previous.pin, previous.read, previous.save)


def from_git():
    return subprocess.check_output(["git", "show", f"{MASTER}:{SOURCE}"], cwd=VERIFY.parent)


def prepare(raw):
    plan = json.loads(raw)
    inventory = pin(ARCHIVE / "RAW_INVENTORY.json")
    assert_that(inventory["sha256"] == plan["prior_inventory_sha256"], "Prior inventory is different")
    rows = {entry["relative"]: entry for entry in read(exact(inventory))["files"]}
    inherited = {}
    for relative, digest in plan["verified_092_inputs"].items():
        entry = rows[relative]
        assert_that(entry["sha256"] == digest, "Inherited evidence digest differs")
        inherited[relative] = pin(exact(entry))
    published = read(exact(inherited["scoring/INDEPENDENT_DOMAIN.json"]))
    known = read(exact(inherited["scoring/LEE_ACTUAL_ARMS_092.json"]))["B"]
    validation = plan["evaluation"]
    lee = published["lee"]
    for label, scene_digest in plan["lee_scene_sha256"].items():
        scene = lee[label]
        assert_that(scene["scene"]["sha256"] == scene_digest, "Source root differs from contract")
        for value in (scene["scene"], scene["registration"], scene["arrays"], *scene["photos"].values()):
            exact(value)
    truth = lee["private_truth_envelope_checked_but_not_loaded"]
    for value in (truth["seal"], truth["truth"], known["media"]["actual_file"], known["numeric"]["arrays"]):
        exact(value)
    for value in known["media"]["actual_four_originals"].values():
        exact(value)
    ids = [f for f in lee["native_domain_face_ids"] if f != lee["center"]["triangle"]]
    public_permit = read(exact(inherited["engineering_inputs/LEE_READY.json"]))
    permitted = public_permit["public_permit"]["licensed"]
    with np.load(exact(known["numeric"]["arrays"]), allow_pickle=False) as old:
        used = np.flatnonzero(np.any(old["world"] != old["off_world"], axis=1))
        assert_that(len(used) == plan["lee_cold_baseline"]["moved"]
                    and set(used) <= set(permitted) and len(permitted) == 30,
                    "Old physical 6-point stroke or 30-point owner scope changed")
    assert_that(lee["center"]["triangle"] == 6873
                and lee["lines"]["line_p"]["stations"] == validation["parallel_line_stations"]
                and lee["nominal_registration_perturbations_U"] == validation["shifts"]
                and lee["strict_gain_U"] == validation["area_gain_strict_U"]
                and len(ids) == validation["unmarked_faces"]
                and [len(published["artec"]["components"][x]) for x in ("near", "far")] == [243, 281],
                "Score roles or denominators changed")
    return {**published, "scope": "093 independent verification only; no solver or App inputs",
            "contract": MASTER, "plan_blob_sha256": sha256(raw).hexdigest(),
            "original_092_inventory": inventory, "inherited_pinned_receipts": inherited,
            "locked_unmarked_face_ids": ids, "inherited_old_moved_ids": used.tolist(),
            "strict_transition_gain_per_shift": validation["parallel_slope_gain_strict"],
            "strict_transition_full_cover_and_both_directions_required": True}


if __name__ == "__main__":
    raw = from_git()
    expected = prepare(raw)
    PRIVATE.mkdir(parents=True, exist_ok=True)
    if not BASELINE.exists():
        with BASELINE.open("xb") as f:
            f.write(raw)
    assert_that(BASELINE.read_bytes() == raw, "Baseline already written with different bytes")
    if not LOCK.exists():
        save(LOCK, expected)
    assert_that(read(LOCK) == expected, "Independent 093 scope already fixed differently")
    print(pin(LOCK))
