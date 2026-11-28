"""Bind the private X1 run to reviewed source, offline receipts and a frozen runner."""
from __future__ import annotations

import argparse
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from prepare import CANDIDATE, HERE, RAW, STOCK, STOCK_PIN, checked, pin, read, require, save


TARGET = "human_eye_plugin/live_spatial_mcp.py"
OFFLINE = RAW / "audit/attempt_001/RESULT.json"
REGRESSIONS = RAW / "regressions/qualified/RESULT.json"
REVIEW = RAW / "SOURCE_REVIEW.json"
RUNNER = HERE / "runtime/run.py"
TRIAL = RAW / "LIVE_PLAN.json"


def source_review():
    old, new = read(STOCK), read(CANDIDATE)
    require(pin(STOCK)["sha256"] == STOCK_PIN and new["baseline"] == pin(STOCK),
            "002 release or candidate parent differs")
    checked(new["patch"])
    wheels = [checked(edition["wheel"]) for edition in (old, new)]
    patch = HERE / "candidate/PAIR_DISPLAY.patch"
    require(patch.read_bytes() == checked(new["patch"]).read_bytes(), "Build used another patch")
    manifests = []
    for edition in (old, new):
        site = Path(edition["site"]).resolve(strict=True)
        manifest = {row["path"]: row["sha256"] for row in edition["source_manifest"]}
        require(len(manifest) == 145 and all(pin(site / name)["sha256"] == digest
                                             for name, digest in manifest.items()),
                "Installed source files differ from their fixed manifest")
        manifests.append(manifest)
    require(manifests[0].keys() == manifests[1].keys()
            and [name for name in manifests[0] if manifests[0][name] != manifests[1][name]] == [TARGET],
            "Candidate changes another installed source file")
    with ZipFile(wheels[0]) as left, ZipFile(wheels[1]) as right:
        paths = lambda z: {name for name in z.namelist() if ".dist-info/" not in name}
        members = paths(left)
        require(members == paths(right) and [p for p in members if left.read(p) != right.read(p)] == [TARGET],
                "Candidate wheel payload differs beyond ordinary MCP presentation")
        with TemporaryDirectory(prefix="006-patch-proof-") as scratch:
            path = Path(scratch) / TARGET
            path.parent.mkdir()
            path.write_bytes(left.read(TARGET))
            command = ["git", "-c", "core.autocrlf=false", "apply", "--whitespace=nowarn", str(patch)]
            done = subprocess.run(command, cwd=scratch, capture_output=True, timeout=20, check=False)
            require(done.returncode == 0 and path.read_bytes() == right.read(TARGET),
                    f"Frozen patch did not reproduce the new wheel bytes: {done.stderr!r}")
    return save(REVIEW, {"status": "pass", "changed_source": TARGET, "wheels": [pin(p) for p in wheels],
                         "core_per_arm": len(manifests[0]), "patch": pin(patch),
                         "installed_target": {arm: pin(Path(doc["site"]) / TARGET)
                                              for arm, doc in zip("AB", (old, new), strict=True)}})


def gate():
    review = source_review() if not REVIEW.exists() else pin(REVIEW)
    for ref in read(checked(review))["installed_target"].values():
        checked(ref)
    require(read(checked(review))["status"] == "pass", "Frozen source review failed")
    stock = read(STOCK)
    candidate = read(CANDIDATE)
    trial = read(TRIAL)
    require(checked(trial["installed_A"]) == STOCK.resolve() and trial["model_turns"] == 0,
            "Wrong live fixture or stock source")
    audit = read(OFFLINE)
    require(audit["status"] == "pass" and audit["source_identified_AB"] == {
        "A": stock["source_sha256"], "B": candidate["source_sha256"]}
        and audit["ordinary_archive_replays_by_arm"] == {"A": 8, "B": 8}
        and audit["direct_archived_005_visible_candidate_matches"] == 4
        and audit["same_return_object_twice_unmodified"] and audit["outer_before_write_budget_unchanged"],
        "Offline replay did not qualify these installed bytes")
    regression = read(REGRESSIONS)
    require(regression["status"] == "pass" and regression["tests_per_arm"] == 30,
            "Existing regression comparison did not pass")
    for arm, doc in zip("AB", (stock, candidate), strict=True):
        test = read(checked(regression["arms"][arm]))
        require(test["identity"][0]["source_sha256"] == doc["source_sha256"], "Regressions used another source")
    return save(RAW / "RUN_GATE.json", {"status": "pass", "trial": pin(TRIAL),
                                       "candidate": pin(CANDIDATE), "offline": pin(OFFLINE),
                                       "runner": pin(RUNNER), "regressions": pin(REGRESSIONS),
                                       "source_review": review})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("source", "gate"))
    args = parser.parse_args()
    print(source_review() if args.phase == "source" else gate())
