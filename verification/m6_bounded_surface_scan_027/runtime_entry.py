"""Launch production stdio with an offline replay at the archived host boundary."""
import argparse
from collections import defaultdict
from functools import wraps
import importlib.metadata
import json
import os
from pathlib import Path
import sys
import time


def write(path, value):
    with path.open("x", encoding="utf8") as stream:
        json.dump(value, stream, indent=2, ensure_ascii=False, allow_nan=False)
        stream.write("\n")


def profile_stages(service):
    """Worker-only probes for a separate attribution run. Durations may nest."""
    from human_eye_plugin import live_service, live_spatial_mcp, scene_cache
    from human_eye_plugin import surface_proximity, surface_scan, task_query

    stages = defaultdict(lambda: defaultdict(lambda: {"calls": 0, "wall_ns": 0}))
    phase = "startup"

    def wrap(owner, attr, label):
        original = getattr(owner, attr)

        @wraps(original)
        def timed(*args, **kwargs):
            mark = time.perf_counter_ns()
            try:
                return original(*args, **kwargs)
            finally:
                elapsed = time.perf_counter_ns() - mark
                row = stages[phase][label]
                row["calls"] += 1
                row["wall_ns"] += elapsed

        setattr(owner, attr, timed)

    hooks = (
        (live_service, "_validated_scene", "geometry.scene_normalization"),
        (surface_scan, "_packet", "source.acquisition_and_prefilter_validation"),
        (surface_scan, "surface_scan_result", "result.reducer_inclusive"),
        (scene_cache.SpatialSceneCache, "_bind_surface_scan_meshes", "cache.bind_dependencies"),
        (scene_cache.SpatialSceneCache, "pair_measurement", "cache.pair_lookup_compute_publish"),
        (task_query, "measure_surface_proximity", "geometry.kernel_inclusive"),
        (surface_proximity, "_admit", "geometry.admit"),
        (surface_proximity, "_integer_frame", "geometry.integer_frame"),
        (surface_proximity, "_distance_roots", "geometry.dual_tree_build"),
        (surface_proximity, "_nearest_linear", "search.linear_inclusive"),
        (surface_proximity, "_nearest_tree", "search.dual_tree_inclusive"),
        (surface_proximity, "_nearest_pair", "search.exact_leaf"),
        (surface_scan, "_deliver", "result.reducer_delivery"),
        (live_spatial_mcp, "_tool_result", "result.public_projection"),
    )
    for owner, attr, label in hooks:
        wrap(owner, attr, label)

    original = service._observe_surface_scan
    cursor = iter(("BASE", "REPEAT", "EDIT"))

    def observe(*args, **kwargs):
        nonlocal phase
        phase = next(cursor)
        return original(*args, **kwargs)

    service._observe_surface_scan = observe
    return stages


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runtime", type=Path)
    parser.add_argument("config", type=Path)
    parser.add_argument("archive", type=Path)
    parser.add_argument("dependencies", type=Path)
    parser.add_argument("archive_sha256")
    parser.add_argument("--profile", action="store_true")
    opt = parser.parse_args()
    runtime = opt.runtime.resolve(strict=True)
    here = Path(__file__).resolve().parent
    sys.path[:0] = [str(runtime), str(here), str(opt.dependencies.resolve(strict=True))]
    from human_eye_plugin import production_server
    from human_eye_plugin.runtime_identity import runtime_identity
    import inputs

    if not Path(production_server.__file__).resolve().is_relative_to(runtime):
        raise RuntimeError("production stdio source escaped its isolated runtime")
    identity = runtime_identity(mode="live")
    write(opt.config.with_name("LOADED.json"), {
        "pid": os.getpid(), "runtime": str(runtime), "identity": identity,
        "python": sys.executable, "version": sys.version,
        "dependencies": {name: importlib.metadata.version(name) for name in ("numpy", "Pillow")},
        "origin": "archived_transport_replay", "new_Blender": False,
    })
    original = production_server.construct_live_service
    installed = {}

    def construct(config):
        service = original(config)
        mark = time.perf_counter_ns()
        installed["transport"] = inputs.install(service.host, opt.archive,
                                                manifest_sha256=opt.archive_sha256)
        installed["install_wall_ns"] = time.perf_counter_ns() - mark
        if opt.profile:
            installed["profile"] = profile_stages(service)
        return service

    production_server.construct_live_service = construct
    try:
        return production_server.main(["--config", str(opt.config)])
    finally:
        transport = installed.pop("transport", None)
        if transport is not None:
            installed["frames"] = transport.records
            installed["installation_stages"] = transport.installation
            transport.restore()
        write(opt.config.with_name("REPLAY.json"), installed)


if __name__ == "__main__":
    raise SystemExit(main())
