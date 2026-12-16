"""Check this report, optionally against the owner's closed local archive.

Run with -IB. No tools, hosts, nested file references or network services are
opened. The only executable input used is the adjacent repository summariser.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import runpy
import zipfile

HERE = Path(__file__).resolve().parent


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def finite_json(raw):
    def invalid(_):
        raise ValueError("nonfinite data")
    return json.loads(raw, parse_constant=invalid)


def check_bytes(raw, pin):
    require(len(raw) == pin["bytes"] and digest(raw) == pin["sha256"], pin["name"])


def check_public(ev, result):
    require(ev["schema"] == "m6.114.evidence.v1", "evidence version")
    require(result["schema"] == "m6.114.published_counts.v1", "result version")
    require(result["writes"] == 0 and result["trial_authorized"] is False, "read-only")
    for item in [ev["inventory"], ev["aggregate"], *ev["selected"]]:
        require(re.fullmatch("[0-9a-f]{64}", item["sha256"]) and
                type(item["bytes"]) is int and item["bytes"] >= 0, "invalid pin")
    selected = {i["name"] for i in ev["selected"]}
    require(len(selected) == len(ev["selected"]), "duplicate pins")
    require(all(p["archive"] in selected for p in ev["packages"].values()), "kit pins")
    require(ev["inventory"]["name"] == "RAW_INVENTORY.json", "inventory name")
    require(ev["aggregate"]["name"] == "RESULTS.json", "aggregate name")
    blind = result["blind"]
    require(set(blind) == set("ABC"), "arm IDs")
    fields = ("primary", "any", "adjacent", "distinct")
    # Planned denominators include registration failures and abstentions.
    expected = {
        "A": (70, 56, (9, 13, 8, 8), (4, 5, 2, 2)),
        "B": (19, 16, (0, 3, 3, 3), (0, 0, 0, 0)),
        "C": (70, 56, (14, 24, 18, 16), (6, 12, 8, 6)),
    }
    n_profiles = 0
    for key, arm in blind.items():
        complete, changed, single, both = expected[key]
        profile = arm["profile"]
        require(profile["confirmed_profiles"] == complete and
                profile["stations"] == complete * 5, "completed stations")
        require(80 == profile["total"] == complete + profile.get("no_m4_point", 0) +
                profile.get("m6_unconfirmed", 0) + profile["registration_rejected"], "sessions")
        require(profile["registration_rejected"] == 10 and arm["issued_changed"] == 56
                and arm["completed_changed"] == changed, "issued")
        require(profile["any_alert"] == profile["alerts"] == 0, "blind alerts")
        require(tuple(arm["raw_per_64"][k] for k in fields) == single, "changed")
        require(tuple(arm["both_per_32"][k] for k in fields) == both, "paired densities")
        for k in ("total", "issued", "complete", "any", "adjacent", "distinct", "primary"):
            count = sum(item[k] for item in arm["posthoc_absolute_y_mm"].values())
            target = {"total": 64, "issued": 56, "complete": changed}
            require(count == (target[k] if k in target else arm["raw_per_64"][k]), "strata")
        n_profiles += complete
    for k in fields:
        pair = result["paired_a_c"][k]
        require(pair["a_only"] + pair["both"] == blind["A"]["raw_per_64"][k], "A")
        require(pair["c_only"] + pair["both"] == blind["C"]["raw_per_64"][k], "C")
        require(pair["a_only"] + pair["c_only"] + pair["both"] == pair["pair_only_union"]
                == 64 - pair["neither"], "union")
    rays = result["rays"]
    require(n_profiles * 10 == rays["station_rays"] == 1590 and
            rays["stations_with_fit"] * 8 == rays["qr_solves"] == 4104, "rechecks")
    require(rays["sections"] == 164 and rays["path_faces"] == 1730, "intervals")
    calls = result["independent_sessions"].values()
    require(tuple(sum(r[k] for r in calls) for k in ("sessions", "m4", "m6", "writes"))
            == (26, 52, 234, 0), "owner calls")
    empty = result["no_primary"]
    require(empty["calls"] == {"m4": 2, "m6": 0} and empty["history_study"] is False,
            "no confirmed point")
    joint = result["paired_current"]
    require(joint["none"]["status"] is None and "estimated_peak_mm" not in joint["none"] and
            max(v["max_recheck_error_mm"] for v in joint.values()) <= 0.008 and
            joint["away"]["primary_delta_mm"] < 0 < joint["toward"]["primary_delta_mm"],
            "reference sign control")
    for name in ("away", "toward"):
        item = joint[name]
        require(item["status"] == "bounded_estimate" and item["vertices"] == 132
                and item["faces"] == 310 and item["fraction"] == 12/64
                and item["reference_residual"]["status"] == "partial_only_under_limits"
                and 0 < item["estimated_peak_mm"] <= 0.6
                and 0 < item["estimated_total_mm"] <= 16, name)
    controls = result["release_checks"]
    for key, reason in (("strict", "footprint_leaves_box"), ("primary", "no_supported_anchor"),
                        ("front", "front_occluded"), ("history_front", "front_occluded")):
        require(controls[key]["status"] == "unknown" and controls[key]["reason"] == reason, key)
    lee = result["conditional_lee"]
    require(lee["writes"] == 0 and lee["read_only"] is True and
            lee["geometry_edit_authorized"] is lee["trial_authorized"] is False, "authority")
    report, plan = lee["report"], lee["candidate"]
    require(plan["geometry"] == "analytical_estimate_only" and
            plan["fraction"] == 51/64 and plan["max_added_bend_deg"] <= 8, "plan")
    extent = result["lee_projection"]
    require(extent["fully_outside_faces"] == 4 and
            math.isclose(extent["fraction_outside"], report["outside_mm2"] / report["projected_mm2"]) and
            0.3545 < extent["fraction_outside"] < 0.3547 and
            (report["vertices"], report["affected_faces"], report["extended_faces"],
             report["fixed_boundary"]) == (12, 40, 28, 18), "extent")
    residual = plan["reference_residual"]
    bound = residual["necessary_minimum"]["peak_mm"]
    require(math.isclose(bound, residual["before_max_mm"] - residual["tolerance_mm"])
            and plan["peak_mm"] <= residual["limits"]["peak_mm"] < bound
            and residual["remaining_excess_mm2"] > 0, "partial only")
    domains = result["lee_domains"]
    saved, equal = domains["saved112"], domains["area_and_gradient"]
    require(all(math.isclose(saved[k], equal[k], abs_tol=1e-8) for k in ("peak", "total"))
            and 0 < saved["fixed67"]["rms_mm"] - equal["fixed67"]["rms_mm"] < 0.021,
            "matched travel")
    controls = result["posthoc_numerical_controls"]
    require(len(controls) == 12 and sum(x["proved_incompatible"] for x in controls) == 8,
            "edge controls")
    require(all(0 <= x["rms_gain_mm"] < 0.008 for x in controls if not x["proved_incompatible"]),
            "edge effect")


def check_archive(base, ev, result):
    root = base.resolve(strict=True)
    require(root.is_dir(), "archive root")
    # Read only ordinary files under the supplied root. Neither file names in
    # nested payloads nor paths in the inventory determine where we go.
    actual = {}
    pending = [root]
    while pending:
        for path in pending.pop().iterdir():
            require(not path.is_symlink() and not getattr(path, "is_junction", lambda: False)()
                    and path.resolve(strict=True) == path, "redirected file")
            if path.is_dir():
                pending.append(path)
            else:
                require(path.is_file(), "non-file")
                actual[path.relative_to(root).as_posix()] = path
    inventory = ev["inventory"]
    raw = actual.pop(inventory["name"]).read_bytes()
    check_bytes(raw, inventory)
    catalog = finite_json(raw)
    require(catalog["schema"] == "m6.114.inventory.v1", "inventory version")
    by_name = {d["name"]: d for d in catalog["items"]}
    require(set(by_name) == set(actual) and len(actual) == len(catalog["items"]) ==
            inventory["files"] == catalog["files"], "missing, extra or duplicate files")
    for item in ev["selected"]:
        require(by_name[item["name"]] == item, "inconsistent evidence")
    for name, path in actual.items():
        check_bytes(path.read_bytes(), by_name[name])
    require(sum(f["bytes"] for f in by_name.values()) == catalog["sum_bytes"] ==
            inventory["sum_bytes"], "logical byte count")
    for prefix, kit in ev["packages"].items():
        meta = finite_json(actual[prefix + "/DEPLOYMENT.json"].read_bytes())
        require(all(meta[k] == kit[k] for k in ("commit", "version", "source_sha256",
                                               "kit_sha256")), "installation")
        with zipfile.ZipFile(actual[kit["archive"]]) as bundle:
            require(bundle.testzip() is None and
                    digest(bundle.read("KIT.json")) == kit["kit_sha256"], "kit hash")
            wheel, = [n for n in bundle.namelist() if n.endswith(".whl")]
            require(digest(bundle.read(wheel)) == kit["wheel_sha256"], "wheel hash")
    for label, directory in (("portable", "portable_001"), ("transitions", "transition_tests_001")):
        stats = ev["tests"][label]
        log = actual[directory + "/OUTPUT.log"].read_bytes().decode("utf-8")
        final = "OK" if not stats["skipped"] else "OK (skipped=%d)" % stats["skipped"]
        require("Ran %d tests" % stats["ran"] in log and log.strip().endswith(final), "tests")
    mod = runpy.run_path(str(HERE / "summarise.py"))
    recomputed = mod["aggregate"](root)
    require(recomputed == result, "recomputed summary")
    print(f"Archive verified: {len(actual)} files, {catalog['sum_bytes']} logical bytes")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", nargs="?", type=Path)
    args = parser.parse_args()
    evidence = finite_json((HERE / "EVIDENCE.json").read_bytes())
    # Accept a checkout using CRLF, but hash the canonical published LF bytes.
    raw = (HERE / "RESULTS.json").read_bytes().replace(b"\r\n", b"\n")
    check_bytes(raw, evidence["aggregate"])
    result = finite_json(raw)
    check_public(evidence, result)
    print("Published counts and bounds verified:", digest(raw))
    if args.archive is not None:
        check_archive(args.archive, evidence, result)


if __name__ == "__main__":
    main()
