"""Measure before, eligible and registered-source renders, including adverse controls."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.parent / "m6_selected_colour_footprint_099_review"))
from cold_evidence import BLENDER, ROOT, box_mask, checked, read, rgb


def score(before, after, reference, mask):
    previous = np.abs(before.astype(np.int16) - reference)
    proposed = np.abs(after.astype(np.int16) - reference)
    delta = np.abs(before.astype(np.int16) - after)
    moved = (delta > 0).any(axis=2) & mask
    closer = (proposed < previous).any(axis=2)
    farther = (proposed > previous).any(axis=2)
    return dict(
        pixels=int(mask.sum()),
        changed=int(moved.sum()),
        changed_max_dn=int(delta[mask].max()),
        closer_only=int((moved & closer & ~farther).sum()),
        farther_only=int((moved & farther & ~closer).sum()),
        mixed_channels=int((moved & closer & farther).sum()),
        equal_distance=int((moved & ~closer & ~farther).sum()),
        previously_equal_now_different=int((moved & ~previous.any(axis=2)).sum()),
        remaining_off_reference=int((mask & proposed.any(axis=2)).sum()),
        max_new_error_dn=int((proposed - previous)[mask].max(initial=0)),
        mean_absolute_channel_error_reduction_dn=float((previous - proposed)[mask].mean()),
    )


def native(work, *extra):
    command = [
        BLENDER, "-b", "--factory-startup", "--disable-autoexec", "-t", "3",
        "--python-exit-code", "13", "-P", str(HERE / "render_reference.py"),
        "--", str(work), *extra,
    ]
    result = subprocess.run(
        command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        timeout=180, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    assert result.returncode == 0, result.stdout.decode(errors="replace")[-2300:]


def trace_changed_pixels(work, spec, source, mask, before, proposal, reference, adverse):
    delta = np.abs(proposal.astype(np.int16) - before).max(axis=2)
    positions = np.argwhere((delta > 0) & ~mask).tolist()
    positions.sort(key=lambda pos: (-int(delta[tuple(pos)]), pos[0], pos[1]))
    pixels = [
        dict(xy=[x, y], before=before[y, x].tolist(), proposal=proposal[y, x].tolist(),
             reference=reference[y, x].tolist(), adverse=adverse[y, x].tolist())
        for y, x in positions
    ]
    witnesses = dict(
        source=str(source), object=spec["object_name"], pixels=pixels,
        protected_faces=spec["protected_faces"], writable_faces=spec["writable_faces"],
    )
    (work / "witnesses.json").write_text(json.dumps(witnesses), encoding="utf-8")
    native(work, "trace")
    groups = read(work / "projections.json")
    assert sum(group["count"] for group in groups.values()) == len(pixels)
    return groups


def compare(slot, case, work):
    folder = ROOT / "engineering" / slot
    results = read(folder / "RESULT.json")
    selection = read(folder / "SELECTION.json")["value"]
    fixture = "holdout_001_corrected" if case == "holdout" else "reused_001"
    cases = read(ROOT / "fixture" / fixture / "PUBLIC.json")["cases"]
    spec = cases[case]
    source = checked(results["asset"])
    texture = spec["colour_source"]
    current = rgb(checked(texture["current"]["image"]))
    reference_path = checked(texture["reference"]["image"])
    target = rgb(reference_path)
    eligible = current.copy()
    away = current.copy()
    owners = set()
    for cell in selection["footprint"]["proposed"]:
        x, y = cell["texel_top_left"]
        owners.update(cell["native_faces"])
        eligible[y, x] = target[y, x]
        away[y, x] = np.clip(2 * current[y, x].astype(np.int16) - target[y, x], 0, 255)
    assert owners <= set(spec["writable_faces"]) - set(spec["protected_faces"])
    Image.fromarray(eligible).save(work / "eligible.png")
    Image.fromarray(away).save(work / "away.png")
    job = dict(
        source=str(source), object=spec["object_name"], material_slot=spec["material_slot"],
        eligible_faces=sorted(owners), registered_texture=str(reference_path),
    )
    (work / "job.json").write_text(json.dumps(job), encoding="utf-8")
    native(work)

    # The operator renders above have no access to either scoring photograph.
    ordinary = {item["role"]: checked(item) for item in results["review_originals"]}
    other_light = read(ROOT / "fixture/reused_001/PUBLIC.json")["cases"]["light"]
    outcomes = {}
    for view, ordinary_view in (("front", "front"), ("oblique", "target_angle")):
        before, proposal, ref, adverse = (
            rgb(work / f"{state}_{view}.png")
            for state in ("original", "proposal", "reference", "adverse")
        )
        assert np.array_equal(before, rgb(checked(spec["views"][view]["file"])))
        assert np.array_equal(before, rgb(ordinary[f"{ordinary_view}_before"])), (slot, view)
        assert np.array_equal(proposal, rgb(ordinary[f"{ordinary_view}_preview"])), (slot, view)
        assert np.array_equal(ref, rgb(checked(cases["healthy"]["views"][view]["file"]))), (slot, view)
        unmatched = rgb(checked(other_light["views"][view]["file"]))
        assert not np.array_equal(unmatched, ref)
        if view == "front":
            mask = box_mask(before.shape[:2], selection["selection"]["box"])
            subsets = {"inside": mask, "outside": ~mask}
        else:
            subsets = {"whole": np.ones(before.shape[:2], dtype=bool)}
        scores = {
            name: dict(
                matched=score(before, proposal, ref, subset),
                adverse=score(before, adverse, ref, subset),
                deliberately_wrong_light_reference=score(before, proposal, unmatched, subset),
            )
            for name, subset in subsets.items()
        }
        outcome = dict(
            scores=scores, actual_reference_rgb_sha256=sha256(ref.tobytes()).hexdigest(),
            source_and_proposal_match_ordinary=True, independent_healthy_matches_reference=True,
        )
        if view == "front":
            outcome["changed_outside_native_five_samples"] = trace_changed_pixels(
                work, spec, source, mask, before, proposal, ref, adverse,
            )
            changed_in_both = (proposal != before).any(axis=2) & (adverse != before).any(axis=2)
            outcome["outside_changed_in_both"] = int((changed_in_both & ~mask).sum())
        outcomes[view] = outcome
    assert source == checked(results["asset"])
    assert reference_path == checked(texture["reference"]["image"])
    return dict(
        input=results["asset"], reference=texture["reference"]["image"],
        box=selection["selection"]["box"],
        eligible_material_texels=int((eligible != current).any(axis=2).sum()),
        adverse_material_texels=int((away != current).any(axis=2).sum()),
        worker_seconds=read(work / "native.json")["scenes"], views=outcomes,
    )


if __name__ == "__main__":
    cases = (
        ("full", "b_final_full_revert_004/texture", "texture"),
        ("half", "b_final_half_004/texture", "texture"),
        ("independent_patch", "b_final_saved_holdout_004/holdout", "holdout"),
    )
    output = {}
    for name, slot, case in cases:
        with TemporaryDirectory(prefix="m6-plan-100-observe-") as folder:
            output[name] = compare(slot, case, Path(folder))
    (HERE / "REFERENCE.json").write_text(
        json.dumps(output, indent=2) + "\n", encoding="utf-8", newline="\n",
    )
