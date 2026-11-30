"""Materialize and run the unmodified public portable suite on pinned runtime bytes."""

import argparse
from hashlib import sha256
import importlib.metadata
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import tomllib
from zipfile import ZipFile


PUBLIC_HARNESS = "6627a3921083bc7c8dacbda2d71ae5632fe29264"
BASELINE = "d2c054c533ea513ad2e2a03f846d43f7a3d4a73c"
ROOT_FILES = ("D:/hefe/.codex/config.toml", "D:/hefe/.codex/hooks.json",
              "D:/hefe/.human-eye/live-connector.routing-spatial.json")


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def snapshot(path):
    path = Path(path).resolve(strict=True)
    data = path.read_bytes()
    return {"path": str(path), "sha256": sha256(data).hexdigest(), "bytes": len(data)}


def write(path, data):
    with path.open("xb") as stream:
        stream.write(data)
    need(path.read_bytes() == data, "closed_output_or_materialized_source_failed_readback")


def save(path, data):
    raw = (json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()
    write(path, raw)
    need(json.loads(path.read_bytes()) == data, "full_receipt_readback_failed")


def git(repo, *argv, env=None):
    return subprocess.run(["git", *argv], cwd=repo, env=env, check=True, capture_output=True).stdout


def source_rows(runtime, rows):
    paths = {}
    for row in rows:
        name = row["path"]
        need(name not in paths and not Path(name).is_absolute() and ".." not in Path(name).parts,
             "noncanonical_or_duplicate_runtime_member")
        actual = snapshot(runtime / name)
        need(actual["sha256"] == row["sha256"], "runtime_source_changed/" + name)
        paths[name] = actual
    return paths


def dependency_environment(portable, python):
    local = portable / "python"
    result = subprocess.run([str(python), "-IB", "-c",
        "import importlib.metadata as m, json, sys; print(json.dumps({'base':sys.base_prefix,'site':sys.prefix,"
        "'dependencies':{k:m.version(k) for k in ['numpy','Pillow']},'version':sys.version}))"],
        check=True, capture_output=True)
    found = json.loads(result.stdout)
    need(found["dependencies"] == {"numpy": "2.3.5", "Pillow": "12.3.0"},
         "registered_runtime_dependency_versions_changed")
    if not local.exists():
        base = Path(found["base"])
        local.mkdir()
        for p in base.iterdir():
            if p.is_file():
                shutil.copyfile(p, local / p.name)
        for directory in ("DLLs", "tcl", "Lib"):
            if (base / directory).exists():
                def ignore(parent, names):
                    omitted = {"__pycache__"}
                    if Path(parent) == base / "Lib":
                        omitted.add("site-packages")
                    return omitted & set(names)
                shutil.copytree(base / directory, local / directory, ignore=ignore)
        site = local / "Lib/site-packages"
        site.mkdir()
        dep = Path(found["site"]) / "Lib/site-packages"
        for name in ("numpy", "numpy.libs", "numpy-2.3.5.dist-info", "PIL", "pillow-12.3.0.dist-info"):
            shutil.copytree(dep / name, site / name, ignore=shutil.ignore_patterns("__pycache__"))
        copied = local / "python.exe"
        save(portable / "PYTHON_CUSTODY.json", {"exact_dependency_reference": found,
             "registered_dependency_python": snapshot(python), "original_base_binary": snapshot(base / "python.exe"),
             "isolated_binary": snapshot(copied), "external_product_site_on_sys_path": False})
    return local / "python.exe", found


def clean_env(out):
    keep = {"path", "systemroot", "windir", "comspec", "pathext", "os", "processor_architecture",
            "number_of_processors", "systemdrive", "programfiles", "commonprogramfiles"}
    env = {k: v for k, v in os.environ.items() if k.lower() in keep}
    for child in ("tmp", "home", "home/roaming", "home/local"):
        (out / child).mkdir()
    env.update({"TEMP": str(out / "tmp"), "TMP": str(out / "tmp"),
                "USERPROFILE": str(out / "home"), "HOME": str(out / "home"), "APPDATA": str(out / "home/roaming"),
                "LOCALAPPDATA": str(out / "home/local"), "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1",
                "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "NUL", "GIT_OPTIONAL_LOCKS": "0",
                "GIT_TERMINAL_PROMPT": "0"})
    return env


def archive_source(repo, revision, work):
    archive = git(repo, "archive", "--format=zip", revision)
    with ZipFile(io.BytesIO(archive)) as stored:
        for item in stored.infolist():
            name = Path(item.filename)
            need(not name.is_absolute() and ".." not in name.parts, "source_archive_not_local")
            if item.is_dir():
                continue
            path = work / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(stored.read(item))


def isolated_source(out, repo, revision, source, installed, env, *, harness=PUBLIC_HARNESS):
    work = out / "source"
    work.mkdir()
    archive_source(repo, revision, work)
    if revision != harness:
        archive = git(repo, "archive", "--format=zip", harness, "verification")
        with ZipFile(io.BytesIO(archive)) as stored:
            for item in stored.infolist():
                name = Path(item.filename)
                need(not name.is_absolute() and ".." not in name.parts and name.parts[0] == "verification",
                     "public_test_source_only_archive_unexpected_root")
                if item.is_dir():
                    continue
                path = work / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(stored.read(item))
    for name in installed:
        dest = work / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / name, dest)
    need(set(str(p.relative_to(work)).replace("\\", "/") for p in (work / "human_eye_plugin").rglob("*.py"))
         == {x for x in installed if x.startswith("human_eye_plugin/") and x.endswith(".py")},
         "materialized_production_tree_contains_noninstalled_fallback_modules")
    for name, p in installed.items():
        need(snapshot(work / name)["sha256"] == p["sha256"], "materialized_runtime_is_not_registered/" + name)
    git(work, "init", "--quiet", env=env)
    shared = Path(git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir").decode().strip()).resolve()
    (work / ".git/objects/info/alternates").write_bytes(((shared / "objects").as_posix() + "\n").encode("ascii"))
    (work / ".git/HEAD").write_bytes((revision + "\n").encode("ascii"))
    need(git(work, "rev-parse", "HEAD", env=env).decode().strip() == revision, "zip_source_revision_not_retained")
    witness = git(work, "cat-file", "-t", "78f1faaab1c29293afded62fe0e317ac9d1650fc", env=env)
    need(witness == b"commit\n", "public_portable_historical_cost_blob_missing")
    return work


def known_files():
    return {path: snapshot(path) for path in ROOT_FILES if Path(path).is_file()}


def selected_tests(folder):
    selection = json.loads((folder / "verification/portable_modules.json").read_bytes())
    return selection["modules"], selection.get("maximum_timeout_s", 300)


def result_from(stdout, stderr):
    content = stderr.decode("utf8", "replace")
    summary = re.search(r"Ran (\d+) tests? in ([\d.]+)s", content)
    ending = re.search(r"(?:^|\n)(OK|FAILED)(?: \(([^\n\)]+)\))?\s*$", content)
    entries = re.findall(r"^(ERROR|FAIL): (.*?)\r?$", content, re.MULTILINE)
    need(summary and ending, "public_full_suite_did_not_reach_unittest_terminal_record")
    tallies = {a: int(b) for a, b in re.findall(r"(failures|errors|skipped|expected failures|unexpected successes)=(\d+)",
                                               ending[2] or "")}
    declared = re.search(r"Running (\d+) public source-only modules", stdout.decode("utf8", "replace"))
    need(declared, "public_unmodified_runner_module_banner_missing")
    return {"tests_reported": int(summary[1]), "unittest_wall_seconds": float(summary[2]), "passed": ending[1] == "OK",
            "outcomes": tallies, "failures_and_errors": [{"kind": kind, "test": case} for kind, case in entries],
            "selected_reported_modules": int(declared[1])}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch", type=Path)
    parser.add_argument("repo", type=Path)
    parser.add_argument("arm", choices=("A", "B"))
    parser.add_argument("--candidate-custody", type=Path)
    args = parser.parse_args()
    batch, repo = (p.resolve(strict=True) for p in (args.batch, args.repo))
    portable = batch / "preflight/portable"
    admitted = json.loads((batch / "review/ADMISSION.json").read_bytes())
    config = Path(ROOT_FILES[0])
    client = tomllib.loads(config.read_text(encoding="utf8"))["mcp_servers"]["human_eye_live"]
    launcher = Path(client["args"][2])
    registered = launcher.with_name("RUNTIME_BINDING.json")
    fixed = json.loads(registered.read_bytes())
    need(launcher.resolve() == Path(fixed["target_release"]) / "admin/target_runtime_entry.py"
         and Path(client["command"]) == Path(fixed["dependency_python"])
         and snapshot(launcher)["sha256"] == fixed["launcher_sha256"] == admitted["installed_registered"]["launcher_sha256"]
         and fixed["identity"]["source_sha256"] == admitted["installed_registered"]["source"]
         and fixed["identity"]["distribution_version"] == admitted["installed_registered"]["version"]
         and len(fixed["source_files"]) == admitted["installed_registered"]["files"] == 145,
         "exact_current_desktop_registration_and_runtime_binding_mismatch")
    before = known_files()
    launcher_before = snapshot(launcher)
    registered_runtime = Path(fixed["site_packages"])
    registered_sources = source_rows(registered_runtime, fixed["source_files"])
    arm = args.arm
    if arm == "A":
        revision, runtime, installed = BASELINE, registered_runtime, registered_sources
        receipt = snapshot(registered)
        version = fixed["identity"]["distribution_version"]
        runtime_sha = fixed["identity"]["source_sha256"]
    else:
        candidate = json.loads(args.candidate_custody.read_bytes())
        revision = candidate["commit"]
        runtime = Path(candidate["installed_site"])
        manifest = Path(candidate["manifest"]["path"])
        wheel = Path(candidate["wheel"]["path"])
        need(snapshot(manifest) == candidate["manifest"] and snapshot(wheel) == candidate["wheel"]
             and candidate["parent"] == PUBLIC_HARNESS and candidate["install"]["exit"] == candidate["build"]["exit"] == 0,
             "candidate_closed_build_install_or_exact_wheel_lineage_changed")
        runtime_rows = json.loads(manifest.read_bytes())
        installed = source_rows(runtime, runtime_rows)
        with ZipFile(wheel) as w:
            need(all(sha256(w.read(name)).hexdigest() == row["sha256"] for name, row in installed.items()),
                 "candidate_wheel_or_installed_source_bytes_differed_from_materialized_product")
        need(len(installed) == candidate["runtime_files"] == 147,
             "candidate_not_complete_actual_isolated_wheel_install")
        receipt = snapshot(args.candidate_custody)
        version = candidate["candidate_version"]
        runtime_sha = candidate["runtime_source_sha256"]
    want = portable / arm
    want.mkdir()
    python, deps = dependency_environment(portable, Path(fixed["dependency_python"]))
    env = clean_env(want)
    work = isolated_source(want, repo, revision, runtime, installed, env)
    names, timeout = selected_tests(work)
    probe = subprocess.run([str(python), "-IB", "-c", "import importlib.metadata as m, json, sys;"
        "print(json.dumps({'path':sys.path,'dependencies':{k:m.version(k) for k in ['numpy','Pillow']},"
        "'version':sys.version},ensure_ascii=False))"], cwd=work, env=env, check=True, capture_output=True)
    observed = json.loads(probe.stdout)
    need(observed["dependencies"] == deps["dependencies"] and observed["version"] == deps["version"]
         and all(Path(p).is_relative_to(portable / "python") for p in observed["path"]),
         "source_verification_subprocess_is_not_isolated_from_external_python_packages")
    argv = [str(python), "-IB", "-X", "utf8", str(work / "verification/run_portable_tests.py")]
    save(want / "START.json", {"arm": arm, "complete_unmodified_runner": snapshot(argv[-1]),
        "selection": snapshot(work / "verification/portable_modules.json"), "test_module_count": len(names),
        "production_source_revision_basis": revision, "common_test_harness": PUBLIC_HARNESS,
        "arm_runtime_origin": receipt, "armed_installed_version": version, "armed_installed_source_sha256": runtime_sha,
        "arm_runtime_source_manifest": installed, "environment": observed, "native_Blender_environment": None,
        "outer_watchdog_s": timeout, "argv": argv, "cwd": str(work)})
    started = time.perf_counter_ns()
    with (want / "STDOUT.bin").open("xb") as stdout, (want / "STDERR.bin").open("xb") as stderr:
        done = subprocess.run(argv, cwd=work, env=env, stdout=stdout, stderr=stderr, timeout=timeout)
    elapsed = time.perf_counter_ns() - started
    need(launcher_before == snapshot(launcher) and before == known_files()
         and source_rows(registered_runtime, fixed["source_files"]) == registered_sources,
         "actual_registered_release_or_configuration_modified")
    if arm == "B":
        need(source_rows(runtime, runtime_rows) == installed and snapshot(wheel) == candidate["wheel"],
             "candidate_installed_site_or_wheel_changed_during_local_source_tests")
    measured = result_from((want / "STDOUT.bin").read_bytes(), (want / "STDERR.bin").read_bytes())
    need(measured["selected_reported_modules"] == len(names) and measured["passed"] == (done.returncode == 0),
         "actual_runner_exit_code_or_full_original_selection_mismatch")
    result = {**measured, "arm": arm, "process_exit": done.returncode, "process_wall_ns": elapsed,
              "first_unmodified_run": True, "original_desktop_config_and_registered_sources_unchanged": True,
              "test_harness_inputs": snapshot(want / "START.json"), "stdout": snapshot(want / "STDOUT.bin"),
              "stderr": snapshot(want / "STDERR.bin"),
              "reports_include_mock_host_tests_only": True, "Blender_runs": 0, "models": 0}
    save(want / "RESULT.json", result)
    print(json.dumps(result, ensure_ascii=False, allow_nan=False))


if __name__ == "__main__":
    main()
