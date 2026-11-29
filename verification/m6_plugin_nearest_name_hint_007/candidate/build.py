"""Create a private installed release from the exact 006 wheel and fixed patch."""
from __future__ import annotations

import argparse
import ast
import importlib.util
from pathlib import Path
import subprocess
from time import perf_counter_ns
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
WORKTREE = HERE.parents[2]
OUT = Path("D:/HumanEye/runs/M6-PLUGIN-NEAREST-NAME-HINT-007/candidate")
BASE = OUT.parents[1] / "M6-PLUGIN-PAIR-DISPLAY-ENTRY-006/candidate/PINS.json"
BASE_PINS_SHA = "99c227339dcbef8d1d4f96e0a3397fb25de324e128b525535a6e032b7b98ce68"
BASE_SOURCE = "3227b50f63de0af593184e9426b4afb437b879a13379e27e1e0168caac62ec8d"
BASE_WHEEL = "7b5c445c5ba0aecd7c48e2a438bfc471d89597ebe7ddfe94e36c24368a49f96c"
EDITION = "9.7.2+k049ne002mm006hint007"
PATCH = HERE / "NEAREST_NAME_HINT.patch"
PREVIOUS = HERE.parents[1] / "m6_plugin_nearest_entry_002/candidate/build.py"
TOUCHED = {"human_eye_plugin/" + name for name in (
    "blender_host.py", "blender_mcp_host.py", "blender_worker.py", "live_spatial_mcp.py")}

spec = importlib.util.spec_from_file_location("m6_007_managed_release", PREVIOUS)
managed = importlib.util.module_from_spec(spec)
spec.loader.exec_module(managed)
managed.BASE, managed.BASE_PINS_SHA, managed.BASE_SOURCE, managed.BASE_WHEEL = BASE, BASE_PINS_SHA, BASE_SOURCE, BASE_WHEEL
managed.OUT, managed.EDITION = OUT, EDITION
sha, pin, read, write, save, verify = managed.sha, managed.pin, managed.read, managed.write, managed.save, managed.verify


def require(condition, message):
    if not condition:
        raise ValueError(message)


def main():
    began = perf_counter_ns()
    base_pin, base, binding, original = managed.baseline()
    # Also establish parity to the same release installed in the desktop,
    # while using the preexisting private dependency Python for this build.
    official = Path("D:/hefe/.human-eye/releases/9.7.2+k049ne002mm006")
    for name, blob in original.items():
        require(blob == (official / "site-packages" / name).read_bytes(),
                "Current 006 desktop source differs: " + name)

    OUT.mkdir(parents=True, exist_ok=False)
    write(OUT / PATCH.name, PATCH.read_bytes())
    source = OUT / "source"
    for path, blob in original.items():
        write(source / path, blob)
    extras = base["packaging_sources"]
    for path, ref in extras.items():
        blob = verify(ref).read_bytes()
        require(blob == (Path(base["source"]) / path).read_bytes(), "006 packaging source differs: " + path)
        write(source / path, blob)
    subprocess.run(["git", "-c", "core.autocrlf=false", "apply", "--whitespace=nowarn", str(PATCH)],
                   cwd=source, check=True, timeout=30)
    patched = {name: (source / name).read_bytes() for name in original}
    require({name for name in original if original[name] != patched[name]} == TOUCHED, "unexpected patch scope")
    for name in TOUCHED:
        ast.parse(patched[name], filename=name)

    dependency = verify(pin(base["dependency_python"]))
    manifest = [{"path": name, "sha256": sha(blob)} for name, blob in sorted(patched.items())]
    build_dir = OUT / "build"
    t0 = perf_counter_ns()
    managed.process([str(dependency), "-I", "-B", str(source / managed.BUILD), "--output", str(build_dir),
                     "--version", EDITION], source, "BUILDER", 90)
    t1 = perf_counter_ns()
    build = read(build_dir / "BUILD.json")
    runtime = build["runtime_identity"]
    require(runtime["source_files"] == manifest and build["deterministic_rebuild"], "unexpected source/build")
    item, = [ref for ref in build["artifacts"] if ref["file"].endswith(".whl")]
    wheel = build_dir / item["file"]
    require(pin(wheel)["sha256"] == item["sha256"], "wheel hash mismatch")
    with ZipFile(verify(base["wheel"])) as a, ZipFile(wheel) as b:
        paths = lambda z: {name for name in z.namelist() if ".dist-info/" not in name}
        require(paths(a) == paths(b)
                and {name for name in paths(a) if a.read(name) != b.read(name)} == TOUCHED,
                "candidate package changes outside the patch scope")

    release = (OUT / ".human-eye/releases" / EDITION).resolve()
    site = release / "site-packages"
    managed.extract_wheel(wheel, site, manifest)
    identity, launcher, admin, bound = managed.install_binding(base, binding, manifest, runtime, release)
    command = [str(dependency), "-I", "-B", launcher["path"]]
    t2 = perf_counter_ns()
    managed.process([*command, "identity"], OUT, "STARTUP", 40)
    startup = read(OUT / "STARTUP.stdout")
    require(startup["runtime_identity"]["source_files"] == manifest
            and startup["launcher"]["binding_sha256"] == bound["sha256"]
            and all(startup["runtime_identity"][key] == value for key, value in identity.items()),
            "candidate launch identity disagrees")
    t3 = perf_counter_ns()
    cost = save(OUT / "COST.json", {
        "site_prepare_ns": t0 - began, "wheel_and_determinism_ns": t1 - t0,
        "install_ns": t2 - t1, "launcher_identity_ns": t3 - t2,
        "full_wall_ns": t3 - began, "blender_starts": 0, "model_turns": 0,
    })
    info = dict(status="installed_identity_verified", version=EDITION, source=str(source),
                release=str(release), site=str(site), source_count=len(manifest),
                source_sha256=identity["source_sha256"], source_manifest=manifest, identity=identity,
                dependency_python=str(dependency), wheel=pin(wheel), launcher=launcher, admin=admin,
                binding=bound, baseline=base_pin, baseline_wheel=base["wheel"], packaging_sources=extras,
                official_006_site=str(official / "site-packages"), patch=pin(OUT / PATCH.name),
                changed_sources=sorted(TOUCHED), builder=pin(Path(__file__)),
                reused_install_builder=pin(PREVIOUS), startup=pin(OUT / "STARTUP.stdout"), cost=cost,
                arm=dict(command_prefix=command, site_packages=str(site), binding=bound,
                         source_sha256=identity["source_sha256"], source_file_count=len(manifest),
                         version=EDITION, role="007 private name-hint candidate"))
    print(save(OUT / "PINS.json", info))


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    main()
