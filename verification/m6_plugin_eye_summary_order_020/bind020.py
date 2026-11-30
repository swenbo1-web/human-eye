"""Bind unchanged frozen inputs to the exact executable sources for an isolated run."""
from __future__ import annotations

import argparse
from run020 import HERE, RUNTIME, SERVICE, check, need, pin, read, save, setup


def prepare(formal=False):
    original = RUNTIME / ("PLAN_CANDIDATES.json" if formal else "QUALIFICATION_INPUTS.json")
    destination = RUNTIME / ("FORMAL_PLAN.json" if formal else "QUALIFICATION_PLAN.json")
    spec = read(original)
    # Revalidate active 006 product bytes, then preserve the qualified original.
    need(spec["006"] == setup.production(), "Ordinary 006 binding drifted")
    related = [HERE / path for path in ("plan020.py", "bind020.py", "run020.py", "observe/service.py", "observe/native.py")]
    if formal:
        related += [HERE / path for path in ("turns020.py", "host_metadata.py", "wire020.py")]
    for directory,names in (
        ("m6_plugin_eye_first_reply_019", ("run019.py", "observe/service.py", "observe/native.py", "observe/presentation.py")),
        ("m6_plugin_eye_cause_018", ("setup018.py", "runtime.py", "turns.py", "observe/service.py", "observe/native.py")),
        ("m6_plugin_scene_find_local_pull_017", ("budget.py", "budget_relay.py", "runtime017.py")),
    ):
        related += [HERE.parent / directory / path for path in names]
    for row in spec["slots"]:
        for ref in (row["asset"], row["public"]["reference_blend"]):
            check(ref)
    spec.update(frozen_inputs=pin(original), service=pin(SERVICE),
                sources=[*spec["sources"], *(pin(path) for path in related)])
    if formal:
        manifest = RUNTIME / "plan_private/PRIVATE_MANIFEST.json"
        spec["private_manifest"] = pin(manifest)
        old = read(check(spec["historical_formal_plan"]))
        spec["condition_by_case_private"] = old["condition_by_case_private"]
        need(set(spec["condition_by_case_private"]) == {row["case"] for row in spec["slots"]},
             "Locked physical roles and formal cases diverge")
    save(destination, spec)
    print(pin(destination))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--formal", action="store_true")
    prepare(cli.parse_args().formal)
