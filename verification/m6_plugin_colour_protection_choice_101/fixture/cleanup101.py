"""Bounded 101-only cleanup. Preserve trial and error records. Recheck every retained image and editable file."""
from argparse import ArgumentParser, Namespace
from ast import literal_eval
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
from urllib.parse import unquote
import json
import re
import sys

sys.dont_write_bytecode = True
from oracle101 import ROOT, PREV, pin
import cleanup100 as previous

base = previous.base
base.REFERENCE_ROOTS = (PREV, *base.REFERENCE_ROOTS)
previous.ROOT = base.ROOT = ROOT
base.REPORT = "cleanup_101_receipts"
prior_ownership = base.ownership
prior_probe = base.probe


def collect(records, negatives, root, files):
    result = prior_ownership(records, negatives, root, files)
    extra = []
    pids = set(result["pids"])
    for path in files:
        if path.name == "SPAWN.json" and path.parent.parent.name == "service_wire":
            data = base.read(path)
            assert int(path.parent.name) == data["wrapper"]
            pids.update((data["wrapper"], data["downstream"]))
            extra.append({"issued": base.issued(path, root), "relay": data["wrapper"], "service": data["downstream"]})
        if path.name == "PROCESS.json" and ".delivery_verification" in path.relative_to(root).parts:
            data = base.read(path)
            assert data["process_reaped"] and data["private_profile_removed"] and not data["forced"]
            assert data["exit_code"] == 0
            pids.add(data["pid"])
            extra.append({"issued": base.issued(path, root), "delivery_verifier": data["pid"]})
    return {**result, "pids": sorted(pids), "relays_and_delivery_verifiers_including_failed_drivers": extra}


def probe(root, closure):
    """Check Windows process creation against the last individual receipt for a recycled PID."""
    try:
        return prior_probe(root, closure)
    except ValueError as exc:
        label = "Run resource still present: "
        if not str(exc).startswith(label):
            raise
        first = literal_eval(str(exc)[len(label):])
    assert first["processes"] and not first["listeners"]
    ends = {}

    def note(pid, record):
        file = base.path_inside(Path(record["relative"]), root)
        assert base.pin_is(file, record)
        ends.setdefault(pid, []).append((file.stat().st_mtime_ns, file))

    for row in closure["slots"]:
        file = row["result"]
        path = base.path_inside(Path(file["relative"]), root)
        owner = path.with_name("OWNER_EXIT.json")
        note(row["owner"]["pid"], base.issued(owner, root) if owner.exists() else file)
        source = base.read(path)
        if source.get("opened"):
            note(source["opened"]["pid"], file)
            for item in source.get("relay_shutdown", {}).values():
                for pid in item["pids_absent"]:
                    note(pid, file)
    for name in ("owned_renderers", "production_stdio"):
        for pid, file in closure[name].items():
            note(int(pid), file)
    for row in closure["independent_cold_workers"]:
        note(row["pid"], row["original"])
    for row in closure["relays_and_delivery_verifiers_including_failed_drivers"]:
        if "delivery_verifier" in row:
            note(row["delivery_verifier"], row["issued"])
        else:
            report = base.path_inside(Path(row["issued"]["relative"]), root).parents[2] / "RESULT.json"
            for name in ("relay", "service"):
                note(row[name], base.issued(report, root))
    late = {}
    for live in first["processes"]:
        pid = live["ProcessId"]
        assert pid in closure["pids"] and pid in ends
        cutoff, path = max(ends[pid])
        birth = datetime.fromisoformat(live["CreationDate"])
        assert birth.timestamp() > cutoff / 1e9 + 0.5
        late[pid] = {"current":live,"last_closed_record":base.issued(path, root),
                     "closed_before_utc":datetime.fromtimestamp(cutoff / 1e9, timezone.utc).isoformat()}
    # Keep run-specific command-line and port checks in force. Never close other processes.
    checked = prior_probe(root, {**closure, "pids":sorted(set(closure["pids"])-set(late))})
    return {**checked, "initial_pid_scan":first, "new_processes_born_after_last_individual_reap":list(late.values())}


def assemble(root, files):
    hosts = sorted({p.parent for p in files if p.name == "SPAWN.json" and p.parent.name == "native"})
    records = [host.parent / "RESULT.json" for host in hosts]
    available = set(files)
    assert records and all(path in available for path in records)
    sources = sorted({base.check_ref(Path(base.read(host / "CONFIG.json")["asset"]), root) for host in hosts})
    manifests = sorted(p for p in files if p.name == "PRODUCT.json" and p.parent.parent == root)
    failed = tuple(p.parent for p in records if base.read(p).get("failure")
                   or base.read(p).get("status") in ("failed", "driver_failure"))
    retained = set()
    for path in files:
        parts = path.relative_to(root).parts
        if "temp" in parts or path.parent.name == "native" and path.name == "input.blend":
            continue
        if path.suffix.lower() in (".png", ".blend"):
            if (".local_refine_views" not in parts or path.suffix.lower() == ".blend"
                    or any(path.is_relative_to(s) for s in failed)):
                retained.add(path)
    # Mark even unlinked image variants as essential unless bytes are fully represented elsewhere.
    staged = base.candidate_files(root, files, {"slots": []}, sources, [], retained)
    duplicates = {p for p, what, _ in staged if what == "byte_identical_to_retained_source"}
    for p in files:
        if p.suffix.lower() == ".png" and ".local_refine_views" in p.parts and p not in duplicates:
            retained.add(p)
    return Namespace(result=records, gui_exit=[], build=manifests, copy_of=sources, keep=sorted(retained))


base.ownership = collect
base.probe = probe
previous.source_inputs = assemble


def links(root, opened):
    assets = {root / item["receipt"]["relative"]: item for item in opened}
    results = []
    for path in sorted((root / "consumer").rglob("FINAL.txt")):
        text = path.read_text(encoding="utf8")
        refs = []
        for raw in re.findall(r"\]\(([^\n)]+)\)", text):
            clean = unquote(raw).replace("\\", "/")
            if re.match("^/[Dd]:/", clean):
                clean = clean[1:]
            name = Path(clean)
            safe = name.is_relative_to(root) and ".." not in name.parts
            entry = assets.get(name) if safe else None
            refs.append({"literal": raw, "opened_file": bool(entry and base.pin_is(name, entry["receipt"])),
                         "retained": entry["receipt"] if entry else None, "decoded_as": entry["kind"] if entry else None})
        results.append({"literal_answer": base.issued(path, root), "markdown_links": refs})
    return results


def verify(root, plan, report):
    start = perf_counter()
    opened = base.reopens(root, plan, report)
    items = plan["resource_release"]
    workers = {q["new_pid"] for q in opened if "new_pid" in q}
    probe = base.probe(root, {**items, "pids": sorted(workers | set(items["pids"]))})
    originals = []
    for name, spec in base.read(root / "engineering/inputs/PUBLIC.json")["cases"].items():
        for view, source in spec["views"].items():
            item = source["file"]
            base.need(base.pin_is(base.check_ref(Path(item["path"]), root), item), "Original picture changed")
            originals.append({"case": name, "view": view, "stamp": item})
    return {"reopened": opened, "terminal_links": links(root, opened),
            "sources": originals, "final_process_port_probe": probe, "reopen_total_s": perf_counter() - start}


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=("draft", "plan", "apply", "verify"))
    cli.add_argument("--receipt", default="PLAN_001.json")
    cli.add_argument("--approved-plan-sha256")
    args = cli.parse_args()
    root = base.real(ROOT)
    out = root / base.REPORT
    out.mkdir(exist_ok=True)
    base.path_inside(out, root)
    path = out / args.receipt
    assert re.fullmatch(r"(?:PLAN|DRAFT)_\d+\.json", args.receipt) and path.parent == out
    if args.mode == "draft":
        assert args.receipt.startswith("DRAFT")
        return previous.draft(root, path)
    assert args.receipt.startswith("PLAN")
    if args.mode == "plan":
        plan = previous.checked_plan(root)
        base.save(path, plan)
        print(previous.report_summary(base.issued(path, root), plan), flush=True)
        return
    base.need(args.approved_plan_sha256 == base.record(base.path_inside(path, root))["sha256"],
              "Parent-agent approval of the exact final plan is required.")
    plan = base.read(path)
    assert plan["root"] == str(root)
    previous.protect_reused_pids(root, plan)
    journal = out / "ACTUAL_DELETIONS.jsonl"
    totals = out / "COUNTS.json"
    if args.mode == "apply":
        base.save(totals, base.unlink_plan(root, plan, journal))
    changes = base.read(totals)
    assert [json.loads(line) for line in journal.read_bytes().splitlines()] == plan["actions"]
    assert base.inventory(root)[0] == changes["after"]
    print(changes, flush=True)
    reader = out / ("cold_reopen" if args.mode == "apply" else "cold_reopen_recovery")
    reader.mkdir()
    verified = verify(root, plan, reader)
    assert base.inventory(root)[0] == changes["after"]
    dest = out / "CLEANUP_RESULT.json"
    base.save(dest, {"approval": base.issued(path, root), "actual": changes, "post_cleanup_proof": verified,
                     "notes": "101-only logical file bytes excluding cleanup receipts. No directory removal."})
    print(pin(dest), flush=True)


if __name__ == "__main__":
    main()
