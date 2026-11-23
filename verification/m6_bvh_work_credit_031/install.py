"""Build and install verification-only wheels from the three audited source trees."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import tomllib


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PRIVATE = HERE / "private"
BASE = "ba79e2f1ca79f4651a3acaef90988fef9a1a9fc6"
CANDIDATE_BUILDER = BASE + ":verification/build_candidate_release.py"
ARMS = "AFG"


def artifact(path):
    path = Path(path).resolve(strict=True)
    with path.open("rb") as stream:
        return {"path": str(path), "bytes": path.stat().st_size,
                "sha256": hashlib.file_digest(stream, "sha256").hexdigest()}


def read(path):
    return json.loads(Path(path).read_bytes())


def save(path, value):
    with path.open("x", encoding="utf8", newline="\n") as stream:
        json.dump(value, stream, indent=2, ensure_ascii=False, allow_nan=False)
        stream.write("\n")


def bind_installer():
    folder = PRIVATE / "install_support"
    folder.mkdir(parents=True, exist_ok=False)
    source = subprocess.check_output(["git", "show", CANDIDATE_BUILDER], cwd=ROOT)
    stored = folder / "build_candidate_release.py"
    stored.write_bytes(source)
    compiler = importlib.util.spec_from_file_location("_frozen_manifest_wheel_builder", stored)
    module = importlib.util.module_from_spec(compiler)
    compiler.loader.exec_module(module)
    return module, {**artifact(stored), "git": CANDIDATE_BUILDER}


def all_bound(root, records):
    for row in records:
        path = (root / row["relative_path"]).resolve(strict=True)
        assert path.is_relative_to(root)
        current = artifact(path)
        assert all(current[key] == row[key] for key in ("bytes", "sha256")), row["relative_path"]


def install_arm(arm, builder, builder_ref, gate):
    start = time.perf_counter_ns()
    source = (PRIVATE / "runtime" / arm / "repo").resolve(strict=True)
    build_ref = source.parent / "BUILD.json"
    build = read(build_ref)
    assert build["arm"] == arm and build["baseline_commit"] == BASE
    records = build["files"]
    all_bound(source, records)
    project = tomllib.loads((source / "pyproject.toml").read_text(encoding="utf8"))["project"]
    runtime_sources = sorted(({"path": row["relative_path"], "sha256": row["sha256"]}
                               for row in records if row["relative_path"].endswith(".py")),
                              key=lambda item: item["path"])
    version = "9.7.2+m6.workcredit31." + arm.lower()
    folder = PRIVATE / "installed" / arm
    folder.mkdir(parents=True)
    site = folder / "site"
    temp = folder / "tmp"
    temp.mkdir()
    wheel_clock = time.perf_counter_ns()
    wheel_name, wheel_data = builder.wheel_bytes(source, runtime_sources, project, version)
    wheel = folder / wheel_name
    with wheel.open("xb") as stream:
        stream.write(wheel_data)
    wheel_validation = builder.verify_wheel(wheel_data)
    assert builder.wheel_bytes(source, runtime_sources, project, version)[1] == wheel_data
    wheel_wall = time.perf_counter_ns() - wheel_clock
    python = Path(sys._base_executable).resolve(strict=True)
    env = {name: value for name, value in os.environ.items()
           if not name.upper().startswith(("PYTHON", "PIP", "HUMAN_EYE_"))}
    env.update(TEMP=str(temp), TMP=str(temp), PIP_CONFIG_FILE=os.devnull)
    command = [str(python), "-I", "-B", "-X", "utf8", "-m", "pip", "--disable-pip-version-check",
               "install", "--no-index", "--no-deps", "--no-compile", "--no-cache-dir",
               "--target", str(site), str(wheel)]
    mark = time.perf_counter_ns()
    with (folder / "PIP.stdout").open("xb") as stdout, (folder / "PIP.stderr").open("xb") as stderr:
        result = subprocess.run(command, cwd=folder, env=env, stdout=stdout, stderr=stderr,
                                timeout=90, check=False,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    pip_wall = time.perf_counter_ns() - mark
    if result.returncode:
        save(folder / "FAILURE.json", {"stage": "offline pip", "wall_ns": pip_wall,
                                      "exit": result.returncode, "command": command})
        result.check_returncode()
    proof = []
    by_name = {row["relative_path"]: row for row in records}
    bound = [record["path"] for record in runtime_sources] + ["human_eye_plugin/plugin.json",
                                                               "human_eye_plugin/mcp_config.json"]
    for name in bound:
        current = artifact(site / name)
        original = by_name[name]
        assert all(current[key] == original[key] for key in ("bytes", "sha256")), name
        proof.append({"relative_path": name, **current})
    assert sorted(path.relative_to(site).as_posix() for path in site.rglob("*.py")) == sorted(
        item["path"] for item in runtime_sources)
    assert not list(site.rglob("*.pyc")) and not (site / "pyproject.toml").exists()
    info, = site.glob("human_eye_spatial_plugin-*.dist-info")
    identity = {"arm": arm, "baseline_commit": BASE, "install_kind": "isolated installed_distribution",
                "distribution_version": version, "site": str(site), "wheel": artifact(wheel),
                "wheel_validation": wheel_validation, "builder": builder_ref, "source_build": artifact(build_ref),
                "numeric_gate": gate, "files": proof,
                "distribution_metadata": [artifact(path) for path in sorted(info.iterdir()) if path.is_file()],
                "installed_entry_scripts": [artifact(path) for path in sorted(site.rglob("human-eye-*.exe"))],
                "stdout": artifact(folder / "PIP.stdout"), "stderr": artifact(folder / "PIP.stderr"),
                "python": artifact(python), "command": command, "wheel_wall_ns": wheel_wall,
                "pip_wall_ns": pip_wall, "total_wall_ns": time.perf_counter_ns() - start}
    all_bound(source, records)
    save(folder / "INSTALL.json", identity)
    print("installed", arm, version, len(proof), "runtime files", flush=True)
    return artifact(folder / "INSTALL.json")


def verify_executable(install_receipt):
    begun = time.perf_counter_ns()
    install = read(install_receipt["path"])
    folder = Path(install_receipt["path"]).parent / "identity"
    folder.mkdir()
    command = [install["python"]["path"], "-I", "-B", "-X", "utf8", str(HERE / "runtime_entry.py"),
               install["site"], str(folder / "no_live_config.json"), "--dependencies",
               str(Path(sys.prefix) / "Lib" / "site-packages"), "--proof-dir", str(folder), "--verify-only"]
    env = {name: value for name, value in os.environ.items()
           if not name.upper().startswith(("PYTHON", "HUMAN_EYE_"))}
    result = subprocess.run(command, cwd=install["site"], env=env, capture_output=True, timeout=60,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    (folder / "PROBE.stdout").write_bytes(result.stdout)
    (folder / "PROBE.stderr").write_bytes(result.stderr)
    result.check_returncode()
    proof = read(folder / "LOADED.json")
    assert proof["identity"]["source_kind"] == "installed_distribution"
    assert proof["identity"]["distribution_version"] == install["distribution_version"]
    assert proof["installed_entry"]["name"] == "human-eye-mcp-server"
    assert not read(folder / "EXIT.json")["returned_from_original_production_main"]
    return {"loaded": artifact(folder / "LOADED.json"), "exited": artifact(folder / "EXIT.json"),
            "wall_ns": time.perf_counter_ns() - begun, "calls_to_product": 0, "Blender": 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("gate", type=Path)
    args = parser.parse_args()
    assert read(args.gate)["status"] == "pass"
    gate = artifact(args.gate)
    helper, source = bind_installer()
    receipts = {arm: install_arm(arm, helper, source, gate) for arm in ARMS}
    identities = {arm: verify_executable(install_ref) for arm, install_ref in receipts.items()}
    save(PRIVATE / "INSTALLED.json", {"status": "pass", "arms": receipts, "executing_identity_probes": identities,
                                       "scope": "wheel installation to new targets without network or activation"})


if __name__ == "__main__":
    main()
