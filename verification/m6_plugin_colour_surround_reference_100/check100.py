"""Independent scalar RGB arithmetic checks for the read-only comparison and strict pixel rule."""
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from itertools import product
import json
from pathlib import Path

import numpy as np

from intake100 import ROOT


location = Path(__file__).resolve().parents[2] / "human_eye_plugin/local_refine_colour_surround.py"
loader = spec_from_file_location("colour_effect", location)
effect = module_from_spec(loader)
loader.loader.exec_module(effect)


def scalar(pixels, mask):
    counts = dict.fromkeys(("closer_only", "farther_only", "mixed_channels", "equal_distance"), 0)
    available = changed = new = off = maximum = increase = residual = 0
    for selected, (old, trial, reference) in zip(mask, pixels, strict=True):
        if not selected:
            continue
        available += 1
        off += trial != reference
        residual = max(residual, *(abs(p - r) for p, r in zip(trial, reference)))
        if trial == old:
            continue
        changed += 1
        new += old == reference
        maximum = max(maximum, *(abs(p - a) for p, a in zip(trial, old)))
        distances = [abs(p - r) - abs(a - r) for a, p, r in zip(old, trial, reference)]
        increase = max(increase, *distances)
        if min(distances) < 0:
            counts["mixed_channels" if max(distances) > 0 else "closer_only"] += 1
        else:
            counts["farther_only" if max(distances) > 0 else "equal_distance"] += 1
    return dict(counts, pixels=available, changed_pixels=changed, max_channel_delta_8bit=maximum,
                previously_equal_now_different=new, remaining_off_reference=off, max_error_increase_dn=increase,
                max_remaining_error_dn=residual)


def run():
    # Includes 8-bit endpoints, equidistant but opposite-signed error, ties and unchanged pixels.
    spectra = list(product([0, 127, 254, 255], repeat=3))
    triples = list(product(spectra, repeat=3))
    a, b, c = np.asarray(triples, dtype=np.uint8).transpose(1, 0, 2).reshape(3, 512, 512, 3)
    verified = {}
    mask = np.zeros(a.shape[:2], dtype=bool)
    mask[9:159, 75:140] = True
    for case, domain in [("all", None), ("box", mask), ("outside", ~mask), ("empty", mask & ~mask)]:
        result = effect.compare_arrays(a, b, c, domain)
        expected = scalar(triples, [True]*len(triples) if domain is None else domain.ravel().tolist())
        if result != expected:
            raise ValueError((case, result, expected))
        verified[case] = result
    refused = 0
    for wrong in [(a[:, :, :2], b, c), (a, b, c.astype(float)), (a, b, c, mask[1:]),
                  (a, b, c, mask.astype(np.int32))]:
        try:
            effect.compare_arrays(*wrong)
        except ValueError:
            refused += 1
    if refused != 4:
        raise ValueError("Invalid layout admitted")
    decisions = {}
    for number in [0, 1, 100]:
        measured = {"status": "measured", "views": {"front": {"regions": {"outside_box": {"changed_pixels": number}}}}}
        reason = effect.strict_result(measured, "front")
        if bool(reason) != bool(number):
            raise ValueError(reason)
        decisions[number] = reason
    decisions["unknown"] = effect.strict_result({"status": "unknown"}, "front")
    if not decisions["unknown"]:
        raise ValueError("Unknown effect accepted")
    return {"script_type": "numerical regression only", "module_sha256": sha256(location.read_bytes()).hexdigest(),
            "rgb_choices": len(spectra), "ordered_rgb_triples": len(triples), "scalar_checks": verified,
            "invalid_layout_refusals": refused, "strict_pixel_decisions": decisions}


if __name__ == "__main__":
    evidence = run()
    with (ROOT / "intake/ARITHMETIC_100.json").open("x") as dst:
        json.dump(evidence, dst, indent=2)
    print(evidence["scalar_checks"]["all"])
