"""Build the private 009 package from the accepted 006 wheel and use the 006 desktop interpreter."""
from __future__ import annotations

import ast
import importlib.util
import json
from pathlib import Path
import subprocess
from time import perf_counter_ns
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-NEAREST-ARGUMENT-RECOVERY-009")
OUT = ROOT / "candidate"
BASE = ROOT.parent / "M6-PLUGIN-PAIR-DISPLAY-ENTRY-006/candidate/PINS.json"
BASE_PINS_SHA = "99c227339dcbef8d1d4f96e0a3397fb25de324e128b525535a6e032b7b98ce68"
BASE_SOURCE = "3227b50f63de0af593184e9426b4afb437b879a13379e27e1e0168caac62ec8d"
BASE_WHEEL = "7b5c445c5ba0aecd7c48e2a438bfc471d89597ebe7ddfe94e36c24368a49f96c"
EDITION = "9.7.2+k049ne002mm006arg009"
PATCH = HERE / "NEAREST_ARGUMENT_RECOVERY.patch"
TARGET = "human_eye_plugin/live_spatial_mcp.py"
PREVIOUS = HERE.parents[1] / "m6_plugin_nearest_entry_002/candidate/build.py"
OFFICIAL_PIN = ROOT.parent / "M6-PLUGIN-006-DESKTOP-ACTIVATION/consumer/OFFICIAL_INSTALL.json"
OFFICIAL_INSTALL = ROOT.parent / "M6-PLUGIN-006-DESKTOP-ACTIVATION/control/INSTALL.json"

spec = importlib.util.spec_from_file_location("m6_009_managed_release", PREVIOUS)
managed = importlib.util.module_from_spec(spec)
spec.loader.exec_module(managed)
managed.BASE, managed.BASE_PINS_SHA, managed.BASE_SOURCE, managed.BASE_WHEEL = BASE, BASE_PINS_SHA, BASE_SOURCE, BASE_WHEEL
managed.OUT, managed.EDITION = OUT, EDITION
sha, pin, read, write, save, verify = managed.sha, managed.pin, managed.read, managed.write, managed.save, managed.verify


def require(value, detail):
    if not value:
        raise ValueError(detail)


def locked_official(base, original):
    receipt = read(OFFICIAL_PIN)
    arm = receipt["arm"]
    activation = read(OFFICIAL_INSTALL)
    require(arm["version"] == base["version"] and arm["source_sha256"] == BASE_SOURCE
            and verify(receipt["desktop_config"]).is_file() and verify(receipt["desktop_connector"]).is_file(),
            "Wrong official desktop generation")
    prefix = arm["command_prefix"]
    entry = Path(prefix[-1])
    binding_path = verify(arm["binding"])
    binding = read(binding_path)
    admin = entry.with_name("installed_release.py")
    require(entry == binding_path.with_name("target_runtime_entry.py")
            and str(Path(prefix[0])) == binding["dependency_python"]
            and binding["identity"] == base["identity"]
            and binding["source_files"] == base["source_manifest"]
            and pin(entry)["sha256"] == binding["launcher_sha256"] == activation["launcher_sha256"]
            and pin(admin)["sha256"] == binding["admin_sha256"] == activation["operator_helper_sha256"]
            and all((Path(arm["site_packages"]) / name).read_bytes() == content for name, content in original.items()),
            "Current 006 desktop manifest or binding differs")
    return {**base, "launcher": pin(entry), "admin": pin(admin)}, binding


def main():
    began = perf_counter_ns()
    base_ref, base, _, original = managed.baseline()
    template, binding = locked_official(base, original)
    OUT.mkdir(parents=True, exist_ok=False)
    write(OUT / PATCH.name, PATCH.read_bytes())
    source = OUT / "source"
    for name, blob in original.items():
        write(source / name, blob)
    for name, ref in base["packaging_sources"].items():
        write(source / name, verify(ref).read_bytes())
    subprocess.run(["git", "-c", "core.autocrlf=false", "apply", "--whitespace=nowarn", str(PATCH)],
                   cwd=source, check=True, timeout=25)
    patched = {name: (source / name).read_bytes() for name in original}
    require([name for name in original if original[name] != patched[name]] == [TARGET], "Unexpected product change")
    ast.parse(patched[TARGET], filename=TARGET)
    manifest = [{"path": name, "sha256": sha(blob)} for name, blob in sorted(patched.items())]

    # Reuse the validated 006 build environment; the candidate launches on the
    # exact interpreter already serving 006 on the desktop.
    build_python = verify(pin(base["dependency_python"]))
    output = OUT / "build"
    prepared = perf_counter_ns()
    managed.process([str(build_python), "-I", "-B", str(source / managed.BUILD), "--output",
                     str(output), "--version", EDITION], source, "BUILDER", 90)
    built_at = perf_counter_ns()
    built = read(output / "BUILD.json")
    runtime = built["runtime_identity"]
    require(runtime["source_files"] == manifest and built["deterministic_rebuild"], "Build identity mismatch")
    item, = [row for row in built["artifacts"] if row["file"].endswith(".whl")]
    wheel = output / item["file"]
    require(pin(wheel)["sha256"] == item["sha256"], "Wheel hash mismatch")
    with ZipFile(verify(base["wheel"])) as a, ZipFile(wheel) as b:
        paths = lambda z: {n for n in z.namelist() if ".dist-info/" not in n}
        require(paths(a) == paths(b) and {p for p in paths(a) if a.read(p) != b.read(p)} == {TARGET},
                "Wheel covers changes beyond the error path")

    release = (OUT / ".human-eye/releases" / EDITION).resolve()
    site = release / "site-packages"
    managed.extract_wheel(wheel, site, manifest)
    identity, launcher, admin, bound = managed.install_binding(template, binding, manifest, runtime, release)
    command = [binding["dependency_python"], "-I", "-B", launcher["path"]]
    installed_at = perf_counter_ns()
    managed.process([*command, "identity"], OUT, "STARTUP", 40)
    startup = read(OUT / "STARTUP.stdout")
    require(startup["runtime_identity"]["source_files"] == manifest
            and startup["launcher"]["binding_sha256"] == bound["sha256"]
            and all(startup["runtime_identity"][key] == value for key, value in identity.items()),
            "Candidate actual launcher identity mismatch")
    checked = perf_counter_ns()
    cost = save(OUT / "COST.json", {
        "prepare_ns": prepared - began, "wheel_build_and_determinism_ns": built_at - prepared,
        "install_ns": installed_at - built_at, "startup_identity_ns": checked - installed_at,
        "complete_ns": checked - began, "model_turns": 0,
    })
    print(save(OUT / "PINS.json", {
        "status":"installed_identity_verified", "version":EDITION, "source_sha256":identity["source_sha256"],
        "source_count":len(manifest), "site":str(site), "source":str(source), "release":str(release),
        "official_receipt":pin(OFFICIAL_PIN), "baseline":base_ref, "baseline_wheel":base["wheel"],
        "patch":pin(OUT / PATCH.name), "source_manifest":manifest, "identity":identity, "wheel":pin(wheel),
        "binding":bound, "launcher":launcher, "admin":admin, "dependency_python":command[0],
        "builder":pin(Path(__file__)), "build":pin(output / "BUILD.json"), "startup":pin(OUT / "STARTUP.stdout"),
        "cost":cost, "changed_sources":[TARGET],
        "arm": {"command_prefix":command, "site_packages":str(site), "binding":bound,
                "source_file_count":len(manifest), "source_sha256":identity["source_sha256"],
                "version":EDITION, "role":"009 isolated ordinary argument recovery"},
    }))


if __name__ == "__main__":
    main()
