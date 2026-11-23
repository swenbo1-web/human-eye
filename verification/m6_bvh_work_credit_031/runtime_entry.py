"""Run the normal installed product entry with the audited process identity checks."""
from __future__ import annotations

import importlib.metadata
from functools import wraps
import importlib.util
import json
from pathlib import Path
import sys
import time


HERE = Path(__file__).resolve().parent
PRIVATE = HERE / "private"
BASE = "ba79e2f1ca79f4651a3acaef90988fef9a1a9fc6"
AUDITED = HERE.parent / "m6_bvh_witness_projection_029" / "runtime_entry.py"
ENTRY = "human-eye-mcp-server"


def load():
    spec = importlib.util.spec_from_file_location("_launcher_for_installed031", AUDITED)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def configure(bootstrap, arguments, diagnostic):
    def verify(runtime):
        runtime = Path(runtime).resolve(strict=True)
        accepted = {(PRIVATE / "installed" / arm / "site").resolve(): arm for arm in "AFG"}
        if runtime not in accepted or list(runtime.rglob("*.pyc")):
            raise ValueError("unexpected installed 031 runtime")
        marker = runtime.parent / "INSTALL.json"
        install = json.loads(marker.read_bytes())
        if install["baseline_commit"] != BASE or install["arm"] != accepted[runtime]:
            raise ValueError("031 installation does not match the source contract")
        if install["site"] != str(runtime) or bootstrap.artifact(sys.executable) != install["python"]:
            raise ValueError("installed artifact or selected executing interpreter changed")
        bootstrap.checked(install["wheel"])
        for row in install["distribution_metadata"] + install["installed_entry_scripts"]:
            bootstrap.checked(row)
        references = {}
        for item in install["files"]:
            path = (runtime / item["relative_path"]).resolve(strict=True)
            if path != Path(item["path"]).resolve(strict=True) or not path.is_relative_to(runtime):
                raise ValueError("installed file escaped its target")
            references[item["relative_path"]] = bootstrap.checked(item)
        return install, bootstrap.artifact(marker), references

    bootstrap.PRIVATE = PRIVATE
    bootstrap.verify_runtime = verify
    observed, credit_rows = {}, {}
    original_rows, original_write = bootstrap.module_rows, bootstrap.write

    def install_credit_profile():
        from human_eye_plugin import live_spatial_mcp, surface_proximity

        account = getattr(surface_proximity, "_ProjectionCredit", None)
        if account is None:
            return
        active = None

        def wrap(owner, name, label):
            original = getattr(owner, name)

            @wraps(original)
            def timed(*args, **kwargs):
                before = time.perf_counter_ns()
                try:
                    return original(*args, **kwargs)
                finally:
                    if active is not None:
                        sample = active.setdefault(label, {"calls": 0, "ns": 0})
                        sample["calls"] += 1
                        sample["ns"] += time.perf_counter_ns() - before
            setattr(owner, name, timed)

        wrap(account, "saved_bound", "credit_heap_account")
        wrap(account, "attempt", "credit_attempt_inclusive")
        wrap(surface_proximity, "_wp_attempt_work_bound", "credit_attempt_bound")
        server = live_spatial_mcp.LiveSpatialMCPServer
        dispatch = server.handle_jsonrpc_message

        def handle(self, request):
            nonlocal active
            if request.get("method") != "tools/call":
                return dispatch(self, request)
            active = {}
            try:
                return dispatch(self, request)
            finally:
                credit_rows[str(request.get("id"))] = active
                active = None
        server.handle_jsonrpc_message = handle

    def module_rows(runtime, expected):
        rows = original_rows(runtime, expected)
        if not observed:
            from human_eye_plugin import production_server
            distribution, = [item for item in importlib.metadata.distributions(path=[str(runtime)])
                             if item.metadata["Name"] == "human-eye-spatial-plugin"]
            entry, = [item for item in distribution.entry_points
                      if item.name == ENTRY and item.group == "console_scripts"]
            if entry.value != "human_eye_plugin.production_server:main" or entry.load() is not production_server.main:
                raise ValueError("the installed console entry must resolve to the ordinary production function")
            if diagnostic:
                install_credit_profile()
            observed.update(name=entry.name, value=entry.value, version=distribution.version,
                            interpreter=sys.executable, target=str(runtime))
        return rows

    def write(path, row):
        if Path(path).name == "LOADED.json":
            if row["identity"]["source_kind"] != "installed_distribution":
                raise ValueError("031 launcher cannot substitute a source checkout for an installed runtime")
            if row["identity"]["distribution_version"] != observed["version"]:
                raise ValueError("runtime identity differs from installed metadata")
            row.update(launch_mode="installed_distribution_declared_console_main",
                       installation="private wheel installation, no activation", installed_entry=observed,
                       launcher_031=bootstrap.artifact(__file__), launcher_029=bootstrap.artifact(AUDITED))
        if diagnostic and Path(path).name == "EXIT.json":
            original_write(Path(path).with_name("CREDIT_PROFILE.json"), credit_rows)
        return original_write(path, row)

    bootstrap.module_rows = module_rows
    bootstrap.write = write
    return bootstrap.main(arguments)


def main():
    previous = load()
    bootstrap = previous.helper()
    arguments = list(sys.argv[1:])
    diagnostic = "--profile" in arguments
    if diagnostic:
        arguments.remove("--profile")
        previous.install_profile(bootstrap)
    return configure(bootstrap, arguments, diagnostic)


if __name__ == "__main__":
    raise SystemExit(main())
