"""Build and verify the isolated 010 wheel from the installed 009 release."""
from __future__ import annotations

import ast
import importlib.util
from pathlib import Path
import subprocess
from time import perf_counter_ns
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-NEAREST-REPEATED-NAME-010")
OUT = ROOT / "candidate"
BASE = ROOT.parent / "M6-PLUGIN-NEAREST-ARGUMENT-RECOVERY-009/candidate/PINS.json"
EDITION = "9.7.2+k049ne002mm006arg009name010"
PATCH = HERE / "NEAREST_REPEATED_NAME.patch"
BUILDER = HERE.parent / "m6_plugin_nearest_entry_002/candidate/build.py"

spec = importlib.util.spec_from_file_location("managed_candidate", BUILDER)
managed = importlib.util.module_from_spec(spec)
spec.loader.exec_module(managed)
managed.BASE = BASE
managed.BASE_PINS_SHA = "bdf33dcc8c74fe08192b27fc6cf62d66c73ebeed906e11634cf66ceff81cd122"
managed.BASE_SOURCE = "3fb0dc5ef89372f58a22db944312efc1ba8c7f9efe34fb69f7f4d31257488aae"
managed.BASE_WHEEL = "c3446cce3a8ad9694de03cc4146b828b405ab213cf32b75ddebdae44c9aa539e"
managed.OUT, managed.EDITION = OUT, EDITION
TARGET = managed.TARGET


def require(condition, message):
    if not condition:
        raise ValueError(message)


def main():
    start = perf_counter_ns()
    base_ref, base, binding, originals = managed.baseline()
    extras = managed.read(managed.verify(base["baseline"]))["packaging_sources"]
    OUT.mkdir(parents=True, exist_ok=False)
    patch = PATCH.read_bytes().replace(b"\r\n", b"\n")
    managed.write(OUT / PATCH.name, patch)
    source = OUT / "source"
    for rel, blob in originals.items():
        managed.write(source / rel, blob)
    for rel, ref in extras.items():
        blob = managed.verify(ref).read_bytes()
        require((Path(base["source"]) / rel).read_bytes() == blob, "009 packaging input mismatch: " + rel)
        managed.write(source / rel, blob)
    subprocess.run(["git", "-c", "core.autocrlf=false", "apply", "--whitespace=nowarn", str(OUT / PATCH.name)],
                   cwd=source, check=True, timeout=25)
    patched = {rel: (source / rel).read_bytes() for rel in originals}
    require([rel for rel, blob in patched.items() if originals[rel] != blob] == [TARGET],
            "Unexpected product difference")
    ast.parse(patched[TARGET], filename=TARGET)
    manifest = [{"path": rel, "sha256": managed.sha(blob)} for rel, blob in sorted(patched.items())]

    dependency = Path(base["dependency_python"]).resolve(strict=True)
    require(str(dependency) == binding["dependency_python"], "009 interpreter binding mismatch")
    output = OUT / "build"
    prepared = perf_counter_ns()
    managed.process([str(dependency), "-I", "-B", str(source / managed.BUILD),
                     "--output", str(output), "--version", EDITION], source, "BUILDER", 90)
    built_at = perf_counter_ns()
    build = managed.read(output / "BUILD.json")
    runtime = build["runtime_identity"]
    require(runtime["source_files"] == manifest and build["deterministic_rebuild"]
            and runtime["source_sha256"] != managed.BASE_SOURCE, "Wheel manifest differs from frozen source")
    row, = [item for item in build["artifacts"] if item["file"].endswith(".whl")]
    wheel = output / row["file"]
    require(managed.pin(wheel)["sha256"] == row["sha256"], "010 wheel changed")
    with ZipFile(managed.verify(base["wheel"])) as a, ZipFile(wheel) as b:
        a_files = {n for n in a.namelist() if ".dist-info/" not in n}
        b_files = {n for n in b.namelist() if ".dist-info/" not in n}
        require(a_files == b_files and {n for n in a_files if a.read(n) != b.read(n)} == {TARGET},
                "Unexpected wheel difference")
    release = (OUT / ".human-eye/releases" / EDITION).resolve()
    site = release / "site-packages"
    managed.extract_wheel(wheel, site, manifest)
    identity, launcher, admin, installed_binding = managed.install_binding(base, binding, manifest, runtime, release)
    command = [str(dependency), "-I", "-B", launcher["path"]]
    installed_at = perf_counter_ns()
    managed.process([*command, "identity"], OUT, "STARTUP", 40)
    startup = managed.read(OUT / "STARTUP.stdout")
    require(startup["runtime_identity"]["source_files"] == manifest
            and startup["launcher"]["binding_sha256"] == installed_binding["sha256"]
            and all(startup["runtime_identity"][k] == v for k, v in identity.items()),
            "Candidate actual launch identity mismatch")
    require(managed.baseline()[3] == originals, "009 installed files changed")
    checked = perf_counter_ns()
    cost = managed.save(OUT / "COST.json", {
        "prepare_ns": prepared - start,
        "build_and_determinism_ns": built_at - prepared,
        "install_ns": installed_at - built_at,
        "startup_and_baseline_verify_ns": checked - installed_at,
        "complete_ns": checked - start,
        "model_turns": 0,
    })
    print(managed.save(OUT / "PINS.json", {
        "status": "installed_identity_verified", "version": EDITION,
        "source_sha256": identity["source_sha256"], "source_count": len(manifest),
        "site": str(site), "source": str(source), "release": str(release),
        "baseline": base_ref, "baseline_wheel": base["wheel"], "packaging_sources": extras,
        "patch": managed.pin(OUT / PATCH.name), "source_manifest": manifest, "identity": identity,
        "wheel": managed.pin(wheel), "binding": installed_binding, "launcher": launcher, "admin": admin,
        "dependency_python": str(dependency), "builder": managed.pin(Path(__file__)),
        "build": managed.pin(output / "BUILD.json"), "startup": managed.pin(OUT / "STARTUP.stdout"),
        "cost": cost, "changed_sources": [TARGET],
        "arm": {"command_prefix": command, "site_packages": str(site), "binding": installed_binding,
                "source_file_count": len(manifest), "source_sha256": identity["source_sha256"],
                "version": EDITION, "role": "010 isolated ordinary repeated-name compatibility"},
    }))


if __name__ == "__main__":
    main()

