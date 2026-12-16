"""Check the two released kits, their cold sessions and the unchanged R1 pilots.

This checker opens only closed local artifacts. It never starts Blender, imports
the installed distribution, requests new pixels or uses the change labels.
"""
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile
import json
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m4_m6_current_point_113"))
from check_kit_run import audit_kit
from setup_owner import check_kit, need

KITS = {
    "directed": ("HumanEye-114-directed-r2.zip",
                 "26a94128dc99c1e763af85fd413707f861661a6ec7b890ab017482f24ed90200",
                 "e30910590c966069c69bddfd34009a8cc29a75b430c5560f660819672313ba9c",
                 "46a22cb5d3581eb0aa249260681d6ee011a9fefc"),
    "joint": ("HumanEye-114-joint-r1.zip",
              "c021bf12a8ea820f3148166a87c657f362efe4217737ba57bbd26e40d306b831",
              "a427c2018987faf660240c5cb0a08732637ed184533a5f91f475a55c8d061d81",
              "0ca05f8939f0db7398388c2370059b04f678bcb9"),
}
SLOTS = {"center": ("profile", "P3"), "primary": ("primary", "P3"),
         "legacy": ("profile", "P2"), "flat": ("profile", None),
         "flat_empty": ("profile", None)}


def load(p):
    return json.loads(p.read_bytes())


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def measured(workspace):
    answer = load(workspace / "PROFILE.json")
    return {key: value for key, value in answer.items() if key != "binding_sha256"}


def count_tests(path):
    data = path.read_text(encoding="utf-8")
    ran, = re.findall(r"^Ran (\d+) tests in ", data, re.MULTILINE)
    skips, = re.findall(r"^OK \(skipped=(\d+)\)$", data, re.MULTILINE)
    return dict(run=int(ran), passed=int(ran)-int(skips), skipped=int(skips))


def package(root, tag):
    name, expected, manifest, commit = KITS[tag]
    archive = root / name
    need(digest(archive) == expected, "zip_hash")
    kit, _, _ = check_kit(root / "kit", manifest)
    with ZipFile(archive) as z:
        files = set(kit["files"]) | {"KIT.json"}
        need(sorted(z.namelist()) == sorted(files) and
             all(z.read(f) == (root / "kit" / f).read_bytes() for f in files), "different_kit")
    binding = load(root / "INSTALL_PIN.json")
    installed = root / "installed" / "INSTALL.json"
    need(Path(binding["path"]) == installed and installed.stat().st_size == binding["bytes"]
         and digest(installed) == binding["sha256"], "install_pin")
    info = load(installed)
    build = load(root / "package" / "INSTALL.json")
    need(build["commit"] == commit and build["members"] == info["members"]
         and build["wheel"]["sha256"] == info["wheel"]["sha256"] == kit["files"][kit["wheel"]]
         and info["kit_sha256"] == manifest and info["version"] == kit["version"]
         and info["source_sha256"] == build["source_sha256"] == kit["source_sha256"]
         and info["default_changed"] is False, "different_runtime")
    return dict(commit=commit, version=info["version"], runtime_sha256=info["source_sha256"],
                files=info["installed"], wheel_sha256=info["wheel"]["sha256"],
                zip_sha256=expected, kit_sha256=manifest, zip_bytes=archive.stat().st_size)


def slot(root, name, joint, pilots):
    mode, pilot = SLOTS[name]
    sample = root / name
    work = sample / "workspace"
    item = audit_kit(sample, mode)
    activity = load(sample / "RESULT.json")
    observed = load(work / "m4_actual" / "OBSERVATION.json")
    data = measured(work)
    box = observed["request"]["region_xyxy_px"]
    need(box == [144, 144, 496, 496] and data["read_only"] is True
         and data["repair_direction"] == data["historical_correspondence"] == "unknown"
         and item["writes"] == 0, "capabilities")
    fixed = name not in ("legacy", "flat_empty")
    pin = observed["registration"]
    need(digest(Path(pin["path"])) == pin["sha256"], "registration")
    reg = load(Path(pin["path"]))
    need(reg.get("focus_policy") == ("horizontal_center" if fixed else None), "owner_policy")
    if data["point"] is not None:
        need(observed["work"]["front_probes"] == (5 if fixed else 169), "different_budget")
        if fixed:
            need(data["point"]["pixel"] == [320, 320]
                 and observed["profile"]["image_axis"] == "x", "wrong_origin")
    if pilot:
        old = pilots / pilot / "workspace"
        previous = load(old / "m4_actual" / "OBSERVATION.json")
        need(all(observed[k] == previous[k] for k in ("profile", "point", "current", "request"))
             and previous["work"]["front_probes"] == 169, "changed_pilot")
        prior = measured(old)
        if mode == "primary":
            prior.pop("profile")
        need(prior == data, "different_measurement")
    if name == "flat":
        need(observed["profile"]["chord_departures_mm"] == [0., 0.], "not_flat")
    if name == "flat_empty":
        need(item["m6_calls"] == 0 and observed["reason"] == "no_supported_profile",
             "fallback_instead_of_unknown")
    record = dict(mode=mode, closed=True, calls=activity["calls"], host_calls=item["host_calls"],
                  seconds=round(activity["seconds"], 4), writes=item["writes"],
                  independent_hits=item.get("first_layers", 0),
                  peak_native_error_mm=item.get("host_peak_mm"), pilot_match=bool(pilot) or None)
    if joint:
        context = load(work / "CONTEXT.json")
        need(context["health"] == "unknown" and context["historical_correspondence"] == "unknown"
             and all(context[k] is None for k in ("repair_boundary", "repair_direction",
                                                  "strength_mm", "target_surface"))
             and not context["priority_indices"] and not context["geometry_edit_authorized"]
             and context["writes"] == 0, "unsupported_claim")
        record.update(context=context["status"], context_rays=context.get("context_rays", {}))
        if pilot:
            need(data == measured(root.parent / name / "workspace"), "joint_difference")
    return record


def independent_counterexample(path):
    """Read the designated receiving-side report only. Follow no path in it."""
    expected = "cf9541545e4b28e3822098c12ad2a7989721f04562851bfef515ae6a6d066e96"
    raw = path.read_bytes()
    need(sha256(raw).hexdigest() == expected, "unexpected_receiving_report")
    result = json.loads(raw)
    runs = result["sessions"]
    need(len(runs) == 3 and result["current_equal"] and result["edits"] == 0 and
         len({r["binding"] for r in runs.values()}) == 3 and all(
             (r["m4_calls"], r["m6_calls"], r["first_layers"], r["grid_front"], r["writes"])
             == (2, 10, 10, 5, 0) for r in runs.values()), "different_comparison")
    paired = [r for r in runs.values() if "residual" in r]
    deltas = sorted(r["primary_delta_mm"] for r in paired)
    need(len(paired) == 2 and deltas[0] < 0 < deltas[1]
         and all(r["residual"]["status"] == "partial_only_under_limits" for r in paired)
         and len({r["residual"]["direction_toward_reference"] for r in paired}) == 2
         and all(r["fraction"] == 12/64 and r["vertices"] == 132
                 and r["faces"] == 310 and r["boundary"] == 48 for r in paired)
         and "residual" not in runs["none"], "unverified_contrast")
    return dict(sessions=3, same_current=True, independent_bindings=3,
                hypothetical_primary_depth_changes_mm=deltas, partial_only=2,
                edits=0, trial_fraction_of_axial_difference=12/64,
                max_native_error_mm=max(r["peak_mm"] for r in runs.values()),
                evidence_sha256=expected)


def verify(directory, receiver=None):
    root = directory.resolve(strict=True)
    pilots = root.parent / "pilot"
    output = {}
    for label in KITS:
        joint = label == "joint"
        base = root / "joint" if joint else root
        info = package(base, label)
        info["tests"] = count_tests(base / ("JOINT_VERIFIED.log" if joint else "R2_FINAL.log"))
        prior = (base / ("JOINT_FINAL.log" if joint else "R2_COMMITTED.log")).read_text(encoding="utf-8")
        test = ("test_expiry_while_fake_call_sleeps_rejects_late_result" if joint else
                "test_startup_wait_is_killed_at_shared_deadline")
        need("ERROR: " + test in prior and "FAILED (errors=1, skipped=18)" in prior, "missing_raw_failure")
        info["earlier_verification_error"] = test
        info["slots"] = {name: slot(base, name, joint, pilots)
                         for name in SLOTS if joint or SLOTS[name][1]}
        output[label] = info
    if receiver:
        output["independent_development_example"] = independent_counterexample(receiver)
    return output


if __name__ == "__main__":
    report = verify(Path(sys.argv[1]), Path(sys.argv[2]) if len(sys.argv) > 2 else None)
    print(json.dumps(report, sort_keys=True, indent=2, allow_nan=False))
