"""Reuse the actual-source checkout safety protocol for only the isolated 093 run."""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


VERIFY = Path(__file__).resolve().parents[2]
descriptor = spec_from_file_location(
    "cleanup092_basis", VERIFY / "m6_plugin_restoration_reference_choice_092/scoring/cleanup092.py")
prior = module_from_spec(descriptor)
descriptor.loader.exec_module(prior)
old, base = prior.old, prior.base
archive = old.ROOT
old.ROOT = archive.with_name("M6-PLUGIN-SAME-SIDE-TRANSITION-DOSE-093")
old.REPORT = "cleanup_093_receipts"
base.ROOT, base.REPORT = old.ROOT, old.REPORT
base.REFERENCE_ROOTS = (*base.REFERENCE_ROOTS, archive)
prior.__doc__ = __doc__
previous_ownership = base.ownership
previous_save = base.save


def ownership(results, extras, root, files):
    released = previous_ownership(results, extras, root, files)
    generations = released["closed_process_generations"]
    cold_children = {}
    for slot in released["slots"]:
        result = root / slot["result"]["relative"]
        link = base.read(result).get("independent_native_process")
        if not link:
            continue
        process = base.path_inside(Path(link["path"]), root)
        base.need(process == result.parent / "native_evaluation/PROCESS.json" and base.pin_is(process, link),
                  "093 cold evaluator is not the exact process pinned by its actual ordinary result")
        cold_children[process] = link
    for p in files:
        parts = p.relative_to(root).parts
        if p in cold_children:
            proof = base.read(p)
            base.need(proof["exit_code"] == 0 and not proof["forced"] and proof["profile_removed"]
                      and Path(proof["argv"][-1]) == p.with_name("JOB.json"),
                      "093 cold evaluator has no successful wait and profile release")
            kind = "actual_cold_evaluator"
        elif len(parts) == 3 and parts[0] == "engineering" and parts[1].startswith("archive_probe_") \
                and parts[2] == "PROCESS.json":
            proof = base.read(p)
            base.need(proof["kind"] == "independent_native_archive_library_inspection"
                      and proof["owned_handle_waited"] is True and Path(proof["command"][-1]) == p.parent,
                      "093 background archive inspect lacks actual process ownership")
            kind = "audited_archive_probe"
        else:
            continue
        pid, stamp = old.cleanup.completion_group(proof, p, root)
        if stamp["closure_written_filetime"] >= generations.get(str(pid), {}).get("closure_written_filetime", 0):
            generations[str(pid)] = stamp
        released["companion_owners"].append({"kind": kind, "closed": base.issued(p, root),
                                             "result": proof})
    return {**released, "pids": sorted(map(int, generations))}


base.ownership = ownership


def save_receipt(path, value):
    if path == old.ROOT / old.REPORT / "CLEANUP_RESULT.json":
        value = {**value, "cycle_id": old.ROOT.name, "scope": "Only isolated 093 scratch; retained bytes re-opened"}
    return previous_save(path, value)


base.save = save_receipt


if __name__ == "__main__":
    prior.main()
