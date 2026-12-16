"""Compare the five M6-issued public reports. No access to their owner files."""
import hashlib
import json
from math import isclose
from pathlib import Path
import sys


SHA = {
    "current": "780599a13b0aab58fe3c8b8d5c6f1585b2e5e10fba8c899a8357dc60c29c4812",
    "toward": "ed2414fd2462915018dd49b38df945e8cbeedc688cad45278e34f780acc46c86",
    "away": "f9aeff8d2b584572f711ac27793c781e75473bac8f1b21e038b4b6323da347a1",
    "skip": "d66f920d45be114cc96055f6e16a370bbede6fe29e732fe33360a85683dd355d",
    "offset": "d63fce5cd0140543c8d451f7cebe1764bf24c5b9978e090e326cfebc5e2e791e"
}


def need(test):
    if not test:
        raise ValueError("unexpected numerical report")


def receipt(root, case):
    # Read only the separately released numeric view.
    raw = (root/case/"NUMBERS.json").read_bytes()
    need(hashlib.sha256(raw).hexdigest() == SHA[case])
    return json.loads(raw)


def verify(joint, standalone):
    issued = {key:receipt(joint,key) for key in SHA}
    for key, report in issued.items():
        need(report["schema"] == "m6.surface_numbers.v1" and report["read_only"] is True
             and report["writes"] == 0 and report["trial_authorized"] is False
             and report["geometry_edit_authorized"] is False and report["health"] == "unknown")
        if key in ("current", "toward", "away"):
            need(report == receipt(standalone,key) and report["current"] == issued["current"]["current"])
        else:
            need(report["reference"] is report["estimate"] is None)
    current = issued["current"]
    need(current["reference"] is current["estimate"] is None
         and current["reason"] == "no_designated_reference"
         and current["current"]["primary_index"] == 2 and not current["chord_is_target"])
    middle = current["current"]["stations"][2]
    need(middle["pixel"] == [320., 320.] and issued["skip"]["status"] == "unknown"
         and issued["skip"]["current"] is None)
    offset = issued["offset"]["current"]["stations"][2]
    # Round once, after the affine transformation, as the original producer did.
    need(offset["pixel"] == [(144*26+352*n)/26 for n in (17,9)])
    sides = {}
    for key, sign in (("toward",1),("away",-1)):
        ref = issued[key]["reference"]
        est = issued[key]["estimate"]
        anchor = ref["anchor_index"]
        need(est["kind"] == "analytical_only" and est["outcome"] == "partial_only_under_limits"
             and ref["stations"][anchor]["reason"] == "supported_anchor"
             and ref["stations"][anchor]["licensed_corners"] == 3 and anchor != 2)
        delta = est["station_depth_change_mm"]
        residual = est["station_remaining_mm"]
        for r, step, after in zip(ref["stations"],delta,residual,strict=True):
            if step is None:
                need(after is None)
            else:
                need(isclose(r["current_minus_target_mm"]+step,after,abs_tol=2.e-9))
        initial = ref["stations"][2]["current_minus_target_mm"]
        need(sign*initial > 0 > sign*delta[2] and abs(residual[2]) < abs(initial)
             and abs(residual[2]) > ref["tolerance_mm"])
        sides[key] = dict(anchor_index=anchor, primary_minus_target_mm=initial,
                          estimated_depth_change_mm=delta[2], remaining_mm=residual[2],
                          conditional_vertex_peak_mm=est["peak_mm"], fixed_boundary=est["fixed_boundary_vertices"],
                          status=est["outcome"])
    return dict(method="numeric_reports_only", same_as_standalone=3, independent_joint_cases=5,
                depth_positive="away_from_front_camera", primary_index=2,
                minus_chord_mm=middle["minus_chord_mm"], no_target_estimate=None,
                different_targets=sides, offset=offset["pixel"], skip=issued["skip"]["reason"],
                authorized=False, writes=0, source_digests=SHA)


if __name__ == "__main__":
    report = verify(Path(sys.argv[1]),Path(sys.argv[2]))
    with Path(sys.argv[3]).open("x",encoding="utf8") as out:
        json.dump(report,out,sort_keys=True,indent=2,allow_nan=False)
    print(json.dumps(report["different_targets"]))
