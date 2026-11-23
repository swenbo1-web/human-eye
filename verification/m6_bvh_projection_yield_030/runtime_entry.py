"""Use the audited 028 source-checkout launcher with the frozen 030 arms."""
from __future__ import annotations

from collections import defaultdict
from functools import wraps
import importlib.util
import json
from pathlib import Path
import sys
import time


HERE = Path(__file__).resolve().parent
PRIVATE = HERE / "private"
BASE = "ba79e2f1ca79f4651a3acaef90988fef9a1a9fc6"
PRIOR = HERE.parent / "m6_bounded_surface_scan_live_028" / "runtime_entry.py"


def helper():
    spec = importlib.util.spec_from_file_location("_frozen_028_stdio_bootstrap", PRIOR)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def runtime_verifier(bootstrap):
    def verify(runtime):
        runtime = Path(runtime).resolve(strict=True)
        accepted = {(PRIVATE / "runtime" / arm / "repo").resolve(): arm for arm in "ADF"}
        if runtime not in accepted or list(runtime.rglob("*.pyc")):
            raise ValueError("expected one source-only 030 runtime")
        marker = runtime.parent / "BUILD.json"
        build = json.loads(marker.read_bytes())
        if build["baseline_commit"] != BASE or build["arm"] != accepted[runtime]:
            raise ValueError("030 baseline mismatch")
        references = {}
        for item in build["files"]:
            path = (runtime / item["relative_path"]).resolve(strict=True)
            if path != Path(item["path"]).resolve(strict=True) or not path.is_relative_to(runtime):
                raise ValueError("runtime file custody escaped its tree")
            references[item["relative_path"]] = bootstrap.checked(item)
        return build, bootstrap.artifact(marker), references
    return verify


def install_profile(bootstrap):
    """Separate diagnostic process only. All reported intervals may nest."""
    original_rows = bootstrap.module_rows
    original_write = bootstrap.write
    totals = {}
    current = None
    installed = False

    def wrap(owner, name, label):
        original = getattr(owner, name, None)
        if original is None:
            return

        @wraps(original)
        def timed(*args, **kwargs):
            mark = time.perf_counter_ns()
            try:
                return original(*args, **kwargs)
            finally:
                if current is not None:
                    row = current[label]
                    row["calls"] += 1
                    row["ns"] += time.perf_counter_ns() - mark

        setattr(owner, name, timed)

    def module_rows(runtime, expected):
        nonlocal installed
        result = original_rows(runtime, expected)
        if installed:
            return result
        installed = True
        from human_eye_plugin import live_spatial_mcp, surface_proximity as engine, task_query
        for owner, name, label in (
            (task_query, "measure_surface_proximity", "kernel"),
            (engine, "_integer_frame", "integer_frame"),
            (engine, "_distance_roots", "tree_build"),
            (engine, "_nearest_tree", "tree_traverse"),
            (engine, "_aabb_exceeds_best", "original_AABB"),
            (engine, "_triangle_plane_bounds", "original_plane"),
            (engine, "_nearest_pair", "exact_triangle"),
            (engine, "_publish_points", "point_publication"),
        ):
            wrap(owner, name, label)
        projection = getattr(engine, "_WitnessProjection", None)
        if projection is not None:
            for name, label in (("from_best", "axis_generation"), ("prunes", "projection_compare"),
                                ("interval", "projection_interval")):
                wrap(projection, name, label)
        dispatch = live_spatial_mcp.LiveSpatialMCPServer.handle_jsonrpc_message

        def handle(self, request):
            nonlocal current
            if request.get("method") != "tools/call":
                return dispatch(self, request)
            current = defaultdict(lambda: {"calls": 0, "ns": 0})
            try:
                return dispatch(self, request)
            finally:
                totals[str(request.get("id"))] = dict(current)
                current = None

        live_spatial_mcp.LiveSpatialMCPServer.handle_jsonrpc_message = handle
        return result

    def write(path, data):
        if Path(path).name == "LOADED.json":
            data["request_instrumentation"] = True
        if Path(path).name == "EXIT.json":
            original_write(Path(path).with_name("PROFILE.json"),
                           {"scope": "separate diagnostic, nesting retained", "spans": totals})
        return original_write(path, data)

    bootstrap.module_rows, bootstrap.write = module_rows, write


def main():
    audited = helper()
    audited.PRIVATE = PRIVATE
    audited.verify_runtime = runtime_verifier(audited)
    arguments = list(sys.argv[1:])
    if "--profile" in arguments:
        arguments.remove("--profile")
        install_profile(audited)
    return audited.main(arguments)


if __name__ == "__main__":
    raise SystemExit(main())
