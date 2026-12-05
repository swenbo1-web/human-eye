"""Reclaim only reproducible 078 files after all owned processes have closed."""
from argparse import ArgumentParser, Namespace
from datetime import datetime, timezone
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
import subprocess
import sys


HERE = Path(__file__).resolve().parent
PRIOR_CODE = HERE.parents[1] / "m6_plugin_model_guided_reference_077/cleanup/cleanup077.py"
spec = spec_from_file_location("cleanup077_basis", PRIOR_CODE)
base = module_from_spec(spec)
spec.loader.exec_module(base)

RUNS = base.RUNS
ROOT = RUNS / "M6-PLUGIN-BOUND-REFERENCE-TO-PREVIEW-078"
REPORT = "cleanup_078_receipts"
PRIOR = RUNS / "M6-PLUGIN-MODEL-GUIDED-REFERENCE-077"
GALLERY = PRIOR / "gallery/GALLERY.json"
GALLERY_SHA = "4723f399d8e144b2b636a3a10c3589939fddc288c7b5d240f5b152d8af69df4b"
REFERENCE_ROOTS = (*base.REFERENCE_ROOTS, PRIOR)
base.ROOT, base.REPORT, base.REFERENCE_ROOTS = ROOT, REPORT, REFERENCE_ROOTS

need, read, save, issued, path_inside = base.need, base.read, base.save, base.issued, base.path_inside
read_ownership = base.ownership
UNIX_FILETIME_EPOCH = 116444736000000000


def ownership(results, gui_exit, root, files):
    """Bind the closure receipts and PID generation facts used by census."""
    observed = read_ownership(results, gui_exit, root, files)
    record_by_pid = {}

    def attach(pid, close, creation=None):
        if type(pid) is not int:
            return
        received = close.stat().st_mtime_ns // 100 + UNIX_FILETIME_EPOCH
        previous = record_by_pid.get(str(pid), {})
        if received >= previous.get("closure_written_filetime", 0):
            record_by_pid[str(pid)] = {"receipt": close.relative_to(root).as_posix(),
                                       "closure_written_filetime": received,
                                       "process_creation_filetime": creation}

    for slot in observed["slots"]:
        closure = root / slot["result"]["relative"]
        native = root / slot["native"]
        owner = slot["owner"]["pid"]
        signature = native / "OWNERSHIP.json"
        process = read(path_inside(signature, root)).get("process",{}) if signature.is_file() else {}
        need(not process or process["pid"] == owner, f"Lease owner identity disagrees: {closure}")
        attach(owner, closure, process.get("creation_filetime"))
        payload = read(closure)
        attach(payload.get("opened",{}).get("pid"), closure)
        if slot["stdio_close"]:
            stdio = slot["stdio_close"]
            attach(stdio["result"]["pid"], root / stdio["receipt"]["relative"])
        for relay in slot["relays"].values():
            for pid in relay["pids_absent"]:
                attach(pid, closure)
    for worker in observed["background"]:
        attach(worker["result"]["pid"],root / worker["receipt"]["relative"])
    observed["closed_process_generations"] = record_by_pid
    return observed


def probe(root, closure):
    """Check active processes and ports without disclosing their command lines."""
    census = r"""
$root078 = $env:HE078_CLEAN_ROOT
$old078 = $env:HE078_CLEAN_PIDS | ConvertFrom-Json -AsHashtable
$port078 = @($env:HE078_CLEAN_PORTS -split ',' | Where-Object {$_} | ForEach-Object {[int]$_})
$self078 = [int]$env:HE078_CLEAN_PID
$shim078 = [int]$env:HE078_CLEAN_PARENT
$image078 = '^(blender|codex|python|pythonw|uv|uvx)([.].*)?$'
$all078 = @(Get-CimInstance Win32_Process -ErrorAction Stop)
$launch078 = @($all078 | Where-Object {
    $_.ProcessId -eq $shim078 -and $_.ExecutablePath -eq $env:HE078_CLEAN_PARENT_PATH
})
$skip078 = @($self078,$PID) + @($launch078 | ForEach-Object { $_.ProcessId })
$active078 = @()
$reused078 = @()
foreach($process078 in $all078) {
    if ($skip078 -contains $process078.ProcessId) { continue }
    $registered078 = $old078[[string]$process078.ProcessId]
    $mentions078 = $process078.Name -match $image078 -and $process078.CommandLine -and
        $process078.CommandLine.Replace('/','\').IndexOf($root078,[StringComparison]::OrdinalIgnoreCase) -ge 0
    if ($registered078 -or $mentions078) {
        $creation078 = if ($process078.CreationDate) { $process078.CreationDate.ToFileTimeUtc() } else { 0 }
        $row078 = [ordered]@{pid=$process078.ProcessId; image=$process078.ExecutablePath;
             name=$process078.Name; parent=$process078.ParentProcessId; creation_filetime=$creation078;
             path_mentions_run=[bool]$mentions078}
        if ($registered078 -and -not $mentions078 -and $creation078 -gt 0 -and
            $creation078 -gt $registered078.closure_written_filetime -and
            $creation078 -gt $registered078.process_creation_filetime) {
            $row078.reaped_receipt=$registered078.receipt
            $reused078 += $row078
        } else {
            $active078 += $row078
        }
    }
}
$listeners078 = @(Get-NetTCPConnection -State Listen -ErrorAction Stop |
  Where-Object { $port078 -contains $_.LocalPort } | Select-Object LocalPort,OwningProcess)
[pscustomobject]@{processes=$active078;listeners=$listeners078;confirmed_pid_reuse=$reused078;
    census_pid=$PID;cleanup_process=$self078;cleanup_launchers=@($launch078.ProcessId)} | ConvertTo-Json -Depth 6 -Compress
"""
    config = {"HE078_CLEAN_ROOT": str(root), "HE078_CLEAN_PID": str(os.getpid()),
              "HE078_CLEAN_PARENT": str(os.getppid()), "HE078_CLEAN_PARENT_PATH": str(Path(sys.prefix)/"Scripts/python.exe"),
              "HE078_CLEAN_PIDS": json.dumps(closure["closed_process_generations"]),
              "HE078_CLEAN_PORTS": ",".join(map(str, closure["ports"]))}
    process = subprocess.run(["pwsh","-NoProfile","-NonInteractive","-Command",census],
                             env={**os.environ, **config}, capture_output=True, text=True,
                             timeout=30, check=True)
    row = json.loads(process.stdout)
    need(not row["processes"] and not row["listeners"], f"Run resource still present: {row}")
    return {"observed_utc": datetime.now(timezone.utc).isoformat(), **row}


base.ownership, base.probe = ownership, probe


def collect_slots(root, files):
    results, extras, covered = [], [], set()
    for path in files:
        group = path.relative_to(root).parts[0]
        if group not in ("consumer", "engineering") or path.name != "RESULT.json":
            continue
        info = read(path)
        standalone = path.parent / "OWNER_EXIT.json"
        if info.get("closed") or info.get("owner_exit") or standalone.is_file():
            results.append(path)
            covered.add(path.parent)
    for path in files:
        if path.name == "OWNER_EXIT.json" and path.parent not in covered:
            extras.append(path)
            covered.add(path.parent)
    launches = [path for path in files if path.name in ("READY.json", "SPAWN.json")
                and path.parent.name == "native"]
    need(all(path.parent.parent in covered for path in launches),
         "At least one newly started GUI has no collected terminal receipt")
    return results, extras


def gather_pinned(value):
    if isinstance(value, dict):
        if {"path","bytes","sha256"} <= value.keys():
            path = Path(value["path"])
            if path.suffix.lower() in (".blend",".png"):
                yield path, value
        for nested in value.values():
            yield from gather_pinned(nested)
    elif isinstance(value,list):
        for nested in value:
            yield from gather_pinned(nested)


def retained(root, files, delivery):
    outside, inside = {}, set()
    if delivery:
        manifests = list(gather_pinned(read(delivery)))
    else:
        manifests = []
    need(base.record(base.real(GALLERY))["sha256"]==GALLERY_SHA, "Earlier gallery manifest changed")
    library = read(GALLERY)["cases"]
    manifests.extend((Path(v["file"]["path"]),v["file"]) for case in library.values()
                     for source in case["sources"].values() for v in source["views"].values())
    for path, pin in manifests:
        exact = base.check_ref(path,root)
        need(base.pin_is(exact,pin), f"A retained link differs from its recorded bytes: {exact}")
        if exact.is_relative_to(root):
            inside.add(exact)
        else:
            outside[exact] = {"path": str(exact), **base.record(exact)}
    inside.update(path for path in files if
                  (path.suffix.lower() == ".png" and
                   any(part.startswith("open_") for part in path.relative_to(root).parts[:-1])) or
                  (path.suffix.lower() == ".blend" and path.name.startswith("lift-") and path.parent.name == "delivery"))
    return inside, [outside[path] for path in sorted(outside)]


def external_reopen(root, rows):
    from PIL import Image

    reopened = []
    for row in rows:
        path = base.check_ref(Path(row["path"]),root)
        need(base.pin_is(path,row), f"Earlier read-only source changed: {path}")
        if path.suffix.lower()==".png":
            with Image.open(path) as picture:
                picture.load()
                dimensions = list(picture.size)
            reopened.append({"path":str(path),"kind":"shared_read_only_png","dimensions":dimensions,"receipt":row})
        else:
            reopened.append({"path":str(path),"kind":"shared_read_only_exact_bytes","receipt":row})
    return reopened


def prepare(root, delivery):
    _, files = base.inventory(root)
    results, extras = collect_slots(root,files)
    need(results or extras, "No actual lease closure receipts to check")
    inside, outside = retained(root,files,delivery)
    sources = [RUNS/"M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076"/"artec_input"/file
               for file in ("CURRENT.blend","HISTORY_WORLD.npz")]
    sources.append(RUNS/"M6-PLUGIN-DENT-REPAIR-022/fixture_wind/before.blend")
    sources.extend(Path(row["path"]) for row in outside)
    builds = [path for path in files if path.name=="PRODUCT.json" and path.parent.parent==root]
    inputs = Namespace(result=results,gui_exit=extras,build=builds,copy_of=sources,keep=sorted(inside))
    return {"cleanup":base.make_plan(root,inputs),"shared_read_only_links":outside}


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("operation",choices=("plan","apply","verify"))
    parser.add_argument("--deliveries",type=Path)
    args = parser.parse_args()
    root = base.real(ROOT)
    report = root/REPORT
    if args.operation=="plan":
        plan = prepare(root,args.deliveries)
        report.mkdir()
        save(report/"PLAN.json",plan)
        rows = plan["cleanup"]["actions"]
        print({"actions":len(rows),"bytes":sum(row["file"]["bytes"] for row in rows),
               "leased_slots":len(plan["cleanup"]["resource_release"]["slots"])})
        return
    plan_file = path_inside(report/"PLAN.json",root)
    plan = read(plan_file)
    if args.operation=="apply":
        deletion = base.unlink_plan(root,plan["cleanup"],report/"ACTUAL_DELETIONS.jsonl")
        save(report/"COUNTS.json",{"plan":issued(plan_file,root),**deletion})
    else:
        # Reopen retry never removes another path.
        deletion = read(path_inside(report/"COUNTS.json",root))
    need(not (report/"CLEANUP_RESULT.json").exists(), "Cleanup already verified")
    external = external_reopen(root,plan["shared_read_only_links"])
    attempt = report/("reopen_"+datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"))
    attempt.mkdir()
    opened = base.reopens(root,plan["cleanup"],attempt)
    probe_receipt = probe(root,plan["cleanup"]["resource_release"])
    result = {"reopened":opened,"reopened_shared_read_only_links":external,"final_process_check":probe_receipt,
              "counts":deletion,"scope":"078 only, logical bytes outside the cleanup receipt directory"}
    save(report/"CLEANUP_RESULT.json",result)
    print({"removed_files":deletion["removed_files"],"removed_bytes":deletion["removed_bytes"],
           "reopened":len(opened),"shared_read_only_links":len(external)})


if __name__ == "__main__":
    main()
