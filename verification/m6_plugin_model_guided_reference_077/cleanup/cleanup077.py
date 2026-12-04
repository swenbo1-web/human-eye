"""Plan, execute and verify bounded reclamation of owned 077 scratch files."""
from argparse import ArgumentParser, Namespace
from datetime import datetime, timezone
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tarfile
import tempfile


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
RUNS = Path("D:/HumanEye/runs")
ROOT = RUNS / "M6-PLUGIN-MODEL-GUIDED-REFERENCE-077"
REPORT = "cleanup_077_receipts"
BLENDER = Path("D:/Tools/blender5.2/blender.exe")
EXPORTED = (
    "human_eye_plugin", "human_eye_module1_operators", "pyproject.toml", "README.md",
    "human_eye_foveated_renderer.py", "human_eye_hook.py", "module_2_low_token_mcp_scene_bridge.py",
    "module_3_1_mcp_protocol_ipc_engine.py", "module_3_2_vlm_grounding_closed_loop_agent.py",
    "module_3_3_closed_loop_control_engine.py", "native_3d_spatial_scratchpad.py",
)
COMMIT = re.compile("[a-f0-9]{40}")
AUTOSAVE = re.compile(r"(?:quit|[^/]+_autosave)\.blend", re.I)
NEUTRAL_PREFLIGHT = re.compile(r"neutral_review_preflight(?:_[0-9]+)?")
REFERENCE_ROOTS = (
    RUNS / "M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076",
    RUNS / "M6-PLUGIN-DENT-REPAIR-022",
)


def need(valid, reason):
    if not valid:
        raise ValueError(reason)


def path_inside(path, root):
    """Reject aliases and reparses on the whole path, including the root."""
    if not path.is_absolute():
        path = root / path
    need(path.is_relative_to(root) and path != root and ".." not in path.parts and
         not any(":" in part for part in path.parts[1:]), f"Outside the exact owning directory: {path}")
    return real(path)


def reparse(info):
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def real(path):
    need(path.is_absolute() and ".." not in path.parts, f"Noncanonical path: {path}")
    for item in (*reversed(path.parents), path):
        need(not reparse(item.lstat()), f"Reparse point: {item}")
    need(path.resolve(strict=True) == path, f"Path identity changed: {path}")
    return path


def record(path):
    info = path.lstat()
    need(stat.S_ISREG(info.st_mode) and not reparse(info), f"Not a normal file: {path}")
    with path.open("rb") as stream:
        sha = file_digest(stream, "sha256").hexdigest()
    end = path.lstat()
    need((info.st_ino, info.st_dev, info.st_size, info.st_mtime_ns) ==
         (end.st_ino, end.st_dev, end.st_size, end.st_mtime_ns), f"File changed during read: {path}")
    return {"bytes": info.st_size, "sha256": sha}


def read(path):
    return json.loads(path.read_bytes())


def save(path, value):
    with path.open("x", encoding="utf8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")


def tree(root, excludes=()):
    files, skipped = [], []
    dirs = [real(root)]
    while dirs:
        for path in sorted(dirs.pop().iterdir()):
            if path in excludes:
                continue
            kind = path.lstat()
            if reparse(kind):
                skipped.append(str(path.relative_to(root)))
            elif stat.S_ISDIR(kind.st_mode):
                dirs.append(path)
            elif stat.S_ISREG(kind.st_mode):
                files.append(path)
    return sorted(files), sorted(skipped)


def inventory(root):
    files, skipped = tree(root, (root / REPORT,))
    return ({"files": len(files), "bytes": sum(path.lstat().st_size for path in files),
             "untraversed_reparse_points": skipped}, files)


def relative(path, root):
    return path.relative_to(root).as_posix()


def issued(path, root):
    return {"relative": relative(path, root), **record(path)}


def pin_is(path, pin):
    return record(path) == {k: pin[k] for k in ("bytes", "sha256")}


def check_ref(path, root):
    for allowed in (root, *REFERENCE_ROOTS):
        if path.is_relative_to(allowed):
            return path_inside(path, allowed)
    raise ValueError(f"Duplicate source is outside the frozen archives: {path}")


def ownership(results, extra_closures, root, files=()):
    closed, background, pids, ports = [], [], set(), set()
    for path in (*results, *extra_closures):
        path = path_inside(path, root)
        row = read(path)
        owner = row.get("closed") or row.get("owner_exit")
        if path.name == "OWNER_EXIT.json":
            owner = row
        native = path.parent / "native"
        if owner is None:
            standalone = path.parent / "OWNER_EXIT.json"
            owner = read(path_inside(standalone, root))
        need(type(owner) is dict and owner.get("process_reaped") is True and
             type(owner.get("exit_code")) is int and type(owner.get("pid")) is int,
             f"Missing actual owned Blender reap: {path}")
        port = owner.get("released_port", {})
        need(port.get("owned_listener") is False and port.get("any_listener") is False and
             type(port.get("port")) is int, f"Missing actual lease release: {path}")
        ports.add(port["port"])
        pids.add(owner["pid"])
        close = row.get("app_close")
        if "opened" in row:
            need(type(close) is dict and close.get("pids") == [] and close.get("readers_joined") is True and
                 type(close.get("exit_code")) is int, f"Missing actual App job and reader closure: {path}")
            pids.add(row["opened"]["pid"])
            for worker in row.get("relay_shutdown", {}).values():
                need(worker.get("scope") == "empty_app_job_and_absent_recorded_pids" and
                     type(worker.get("pids_absent")) is list, f"Missing relay closure: {path}")
                pids.update(worker["pids_absent"])
        stdio = path.parent / "stdio" / "CLOSED.json"
        stdio_close = None
        if stdio.is_file():
            stdio = path_inside(stdio, root)
            ending = read(stdio)
            need(ending.get("reader_closed") is True and type(ending.get("pid")) is int and
                 type(ending.get("exit_code")) is int, f"Missing actual stdio process closure: {stdio}")
            pids.add(ending["pid"])
            stdio_close = {"receipt": issued(stdio, root), "result": ending}
        closed.append({"result": issued(path, root), "native": relative(native, root),
                       "owner": owner, "stdio_close": stdio_close, "app_close": close,
                       "relays": row.get("relay_shutdown", {})})
    for path in files:
        group = path.relative_to(root).parts[0]
        if path.name != "CLOSED.json" or not (group == "gallery" or NEUTRAL_PREFLIGHT.fullmatch(group)):
            continue
        ended = read(path_inside(path, root))
        need(type(ended.get("pid")) is int and type(ended.get("exit_code")) is int,
             f"Missing actual background renderer closure: {path}")
        pids.add(ended["pid"])
        background.append({"receipt": issued(path, root), "result": ended})
    return {"slots": closed, "background": background, "pids": sorted(pids), "ports": sorted(ports)}


def probe(root, closure):
    """Verify recorded PIDs and listeners after receipts, including product users under the run root."""
    source = r"""
$root077 = $env:HE077_CLEANUP_TARGET
$wantPid077 = @($env:HE077_CLEANUP_PIDS -split ',' | Where-Object {$_} | ForEach-Object {[int]$_})
$wantPort077 = @($env:HE077_CLEANUP_PORTS -split ',' | Where-Object {$_} | ForEach-Object {[int]$_})
$self077 = [int]$env:HE077_CLEANUP_PID
$ownedImages077 = '^(blender|codex|python|pythonw|uv|uvx)([.].*)?$'
$all077 = @(Get-CimInstance Win32_Process -ErrorAction Stop)
$census077 = @($all077 | Where-Object { $_.ProcessId -eq $PID } |
 Select-Object Name,ProcessId,ParentProcessId,ExecutablePath,CreationDate)
$parentPID077 = ($all077 | Where-Object { $_.ProcessId -eq $self077 }).ParentProcessId
$launcher077 = @($all077 | Where-Object {
    $_.ProcessId -eq $parentPID077 -and $_.ProcessId -eq ([int]$env:HE077_CLEANUP_PPID) -and
    $_.ExecutablePath -eq $env:HE077_CLEANUP_SHIM
} | Select-Object Name,ProcessId,ParentProcessId,ExecutablePath,CreationDate)
$matching077 = @($all077 |
 Where-Object { $_.ProcessId -ne $self077 -and $_.ProcessId -ne $PID -and
    $launcher077.ProcessId -notcontains $_.ProcessId -and (
     $wantPid077 -contains $_.ProcessId -or (
      $_.Name -match $ownedImages077 -and
      $_.CommandLine -and $_.CommandLine.Replace('/','\').IndexOf($root077,[StringComparison]::OrdinalIgnoreCase) -ge 0)) } |
 Select-Object Name,ProcessId,ParentProcessId,ExecutablePath,CreationDate)
$reused077 = @($matching077 | Where-Object {
    $wantPid077 -contains $_.ProcessId -and
    (($_.Name -eq 'conhost.exe' -and $_.ExecutablePath -eq "$env:windir\System32\conhost.exe") -or
     ($_.Name -eq 'pwsh.exe' -and $_.ProcessId -eq $launcher077.ParentProcessId))
})
$process077 = @($matching077 | Where-Object { $reused077.ProcessId -notcontains $_.ProcessId })
$port077 = @(Get-NetTCPConnection -State Listen -ErrorAction Stop |
 Where-Object { $wantPort077 -contains $_.LocalPort } | Select-Object LocalPort,OwningProcess)
[pscustomobject]@{processes=$process077;listeners=$port077;reused_console_pids=$reused077;cleanup_launcher=$launcher077;census_process=$census077} | ConvertTo-Json -Compress
"""
    env = {**os.environ, "HE077_CLEANUP_TARGET": str(root), "HE077_CLEANUP_PID": str(os.getpid()),
           "HE077_CLEANUP_PPID": str(os.getppid()),
           "HE077_CLEANUP_SHIM": str(Path(sys.prefix)/"Scripts/python.exe"),
           "HE077_CLEANUP_PIDS": ",".join(map(str, closure["pids"])),
           "HE077_CLEANUP_PORTS": ",".join(map(str, closure["ports"]))}
    result = subprocess.run(["pwsh", "-NoProfile", "-NonInteractive", "-Command", source],
                            env=env, capture_output=True, text=True, timeout=30, check=True)
    status = json.loads(result.stdout)
    need(not status["processes"] and not status["listeners"], f"Run resource still present: {status}")
    return {"observed_utc": datetime.now(timezone.utc).isoformat(), **status}


def approved_build(path, root):
    manifest = read(path)
    commit = manifest["product"]["commit"]
    need(type(commit) is str and COMMIT.fullmatch(commit), "Noncanonical product commit")
    archive = path_inside(Path(manifest["archive"]["path"]), root)
    expanded = path_inside(Path(manifest["path"]), root)
    need(path.name == "PRODUCT.json" and archive == path.parent / "source.tar" and
         expanded == path.parent / "src", "Unexpected product extraction")
    need(pin_is(archive, manifest["archive"]), "Product source archive differs from manifest")
    command = ["git", "-C", str(REPO), "archive", "--format=tar", commit, *EXPORTED]
    produced = subprocess.run(command, check=True, capture_output=True, timeout=30)
    exact = sha256(produced.stdout).hexdigest()
    need(exact == manifest["archive"]["sha256"], "Archived build is not byte reproducible from pinned Git")
    provenance = {"commit": commit, "manifest": issued(path, root), "git_archive_sha256": exact}
    extracted = []
    with tarfile.open(archive, "r:") as blob:
        for member in blob:
            if not member.isfile():
                continue
            item = path_inside(Path(member.name), expanded)
            with blob.extractfile(member) as source:
                sha = file_digest(source, "sha256").hexdigest()
            need(record(item) == {"bytes": member.size, "sha256": sha},
                 f"Expanded build source differs from the archive: {item}")
            extracted.append((item, "git_reproducible_expansion", provenance))
    return [(archive, "git_reproducible_archive", provenance), *extracted]


def directory_roots(root, slots):
    return [(root / row["native"]) for row in slots if (root / row["native"]).is_dir()]


def aliases(paths, root):
    saved = {}
    for path in paths:
        item = check_ref(path, root)
        anchor = {"path": str(item), **record(item)}
        saved[(anchor["sha256"], anchor["bytes"])] = anchor
    return saved


def candidate_files(root, files, closure, sources, builds, protected_paths):
    native_roots = directory_roots(root, closure["slots"])
    gallery_and_open = [
        path for path in files if path.suffix.lower() == ".png" and
        (path.relative_to(root).parts[0] == "gallery" or
         any(part.startswith("open_") for part in path.relative_to(root).parts[:-1]))]
    known_canonical = aliases([*sources, *gallery_and_open, *sorted(protected_paths)], root)
    result = []
    for path in files:
        parts = path.relative_to(root).parts
        if path in protected_paths:
            continue
        native = next((scope for scope in native_roots if path.is_relative_to(scope)), None)
        if "__pycache__" in parts and path.suffix == ".pyc":
            result.append((path, "python_bytecode", None))
        elif native is not None and path.parent == native / "temp" and AUTOSAVE.fullmatch(path.name):
            result.append((path, "owned_blender_quit_or_autosave", relative(native, root)))
        elif (native is not None and path == native / "input.blend" or
              parts == ("fixture", "HISTORY_WORLD.npz") or path.suffix.lower() == ".png" and
              (".local_refine_views" in parts or NEUTRAL_PREFLIGHT.fullmatch(parts[0]))):
            stamp = record(path)
            key = (stamp["sha256"], stamp["bytes"])
            keeper = known_canonical.get(key)
            if keeper is not None and Path(keeper["path"]) != path:
                result.append((path, "byte_identical_to_retained_source", keeper))
    for manifest in builds:
        result.extend(approved_build(path_inside(manifest, root), root))
    return result


def make_plan(root, inputs):
    before, files = inventory(root)
    closure = ownership(inputs.result, inputs.gui_exit, root, files)
    process = probe(root, closure)
    retain = sorted({path_inside(path, root) for path in inputs.keep})
    candidates = candidate_files(root, files, closure, inputs.copy_of, inputs.build, set(retain))
    will_remove = {path for path, _, _ in candidates}
    need(len(will_remove) == len(candidates) and not (will_remove & set(retain)), "Conflicting removals")
    for path, action, proof in candidates:
        if action == "byte_identical_to_retained_source":
            need(Path(proof["path"]) not in will_remove, f"A sole surviving copy would be removed: {path}")
    rows = [{"file": issued(path, root), "basis": action, "recovery": proof}
            for path, action, proof in candidates]
    return {"root": str(root), "inputs": {key: [str(path) for path in getattr(inputs, key)]
            for key in ("result", "gui_exit", "build", "copy_of", "keep")},
            "resource_release": closure, "preflight_process_check": process,
            "before": before, "actions": rows, "keep_and_reopen": [issued(path, root) for path in retain]}


def unlink_plan(root, plan, journal):
    need(not journal.exists(), "An earlier cleanup journal exists and must be reconciled")
    regenerated = make_plan(root, Namespace(**{key: list(map(Path, paths))
                                                for key, paths in plan["inputs"].items()}))
    need(all(regenerated[key] == value for key, value in plan.items() if key != "preflight_process_check"),
         "Current reclaimable work differs from the frozen plan")
    before = regenerated["before"]
    current = regenerated["preflight_process_check"]
    deleted = []
    with journal.open("x", encoding="utf8", newline="\n") as stream:
        for row in plan["actions"]:
            path = path_inside(Path(row["file"]["relative"]), root)
            need(pin_is(path, row["file"]), f"Planned scratch file changed: {path}")
            path.unlink()
            deleted.append(row["file"])
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
    after, _files = inventory(root)
    need(before["files"] - after["files"] == len(deleted) and
         before["bytes"] - after["bytes"] == sum(pin["bytes"] for pin in deleted),
         "The observed cleanup totals differ from the actual journal")
    return {"before": before, "after": after, "removed_files": len(deleted),
            "removed_bytes": sum(pin["bytes"] for pin in deleted), "owner_exit_recheck": current}


def reopens(root, plan, report):
    from PIL import Image

    kept = []
    for row in plan["keep_and_reopen"]:
        path = path_inside(Path(row["relative"]), root)
        need(pin_is(path, row), f"Retained user link differs: {path}")
        facts = {"path": str(path), "receipt": row}
        if path.suffix.lower() == ".png":
            with Image.open(path) as picture:
                picture.verify()
            with Image.open(path) as picture:
                picture.load()
                facts.update(kind="decoded_png", dimensions=list(picture.size))
        elif path.suffix.lower() == ".blend":
            command = ["--background", "--factory-startup", "--disable-autoexec", str(path),
                       "--python-exit-code", "7", "--python", str(HERE / "reopen077.py")]
            log = report / f"BLEND_REOPEN_{len(kept):03d}.log"
            with tempfile.TemporaryDirectory(prefix="readback_", dir=report) as temp:
                path_inside(Path(temp), report)
                env = {**os.environ, **{key: temp for key in
                       ("BLENDER_USER_CONFIG", "BLENDER_USER_SCRIPTS", "BLENDER_USER_DATAFILES", "TEMP", "TMP")}}
                with log.open("xb") as output:
                    job = subprocess.Popen([str(BLENDER), *command], stdout=output,
                                           stderr=subprocess.STDOUT, env=env)
                    try:
                        rc = job.wait(90)
                    except subprocess.TimeoutExpired:
                        job.kill()
                        job.wait(10)
                        raise
                path_inside(Path(temp), report)
            render = [json.loads(line.split("077_READBACK ", 1)[1]) for line in log.read_text(
                      encoding="utf8", errors="replace").splitlines() if "077_READBACK " in line]
            need(rc == 0 and len(render) == 1 and Path(render[0]["source"]) == path and render[0]["meshes"],
                 f"Failed a genuine cold Blender reopen: {path}")
            facts.update(kind="cold_blender_reopen", new_pid=job.pid, code=rc,
                         result=render[0], log=issued(log, root))
        else:
            facts.update(kind="reread_exact_bytes")
        kept.append(facts)
    return kept


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("operation", choices=("plan", "apply"))
    cli.add_argument("--result", type=Path, nargs="*", default=[])
    cli.add_argument("--gui-exit", type=Path, nargs="*", default=[])
    cli.add_argument("--build", type=Path, nargs="*", default=[])
    cli.add_argument("--copy-of", type=Path, nargs="*", default=[])
    cli.add_argument("--keep", type=Path, nargs="*", default=[])
    args = cli.parse_args()
    root = real(ROOT)
    report = root / REPORT
    if args.operation == "plan":
        plan = make_plan(root, args)
        report.mkdir()
        save(report / "PLAN.json", plan)
        print(f"planned {len(plan['actions'])} files and {sum(x['file']['bytes'] for x in plan['actions'])} bytes")
    else:
        plan_file = path_inside(report / "PLAN.json", root)
        plan = read(plan_file)
        facts = unlink_plan(root, plan, report / "ACTUAL_DELETIONS.jsonl")
        save(report / "COUNTS.json", {"plan": issued(plan_file, root), **facts})
        final = {"reopened": reopens(root, plan, report), "final_process_check": probe(root, plan["resource_release"]),
                 "counts": facts, "scope": "077 data only; excludes the cleanup's own receipts; logical file bytes"}
        save(report / "CLEANUP_RESULT.json", final)
        print(json.dumps(facts))


if __name__ == "__main__":
    main()
