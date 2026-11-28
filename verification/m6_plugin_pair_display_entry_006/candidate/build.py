"""Build one privately installed 006 candidate from the accepted 002 wheel bytes."""
from __future__ import annotations

import argparse
import ast
import importlib.util
import json
from pathlib import Path
from time import perf_counter_ns
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
OUT = Path("D:/HumanEye/runs/M6-PLUGIN-PAIR-DISPLAY-ENTRY-006/candidate")
BASE = OUT.parents[1] / "M6-PLUGIN-NEAREST-ENTRY-002/candidate/PINS.json"
BASE_PINS_SHA = "10b9f9f70c0d83d517ed064f1971015a661ae5aeaf64bef82b26602865b08f0f"
BASE_SOURCE = "656130e8a19803ca6b56f376bd45e3a19f90cc3381929e277653a8be948424f8"
BASE_WHEEL = "6a1c971da66c968e160ac034707c2f4e564545c6867b60e9d23ef42d93107a3c"
EDITION = "9.7.2+k049ne002mm006"
PATCH = HERE / "PAIR_DISPLAY.patch"
PREVIOUS = HERE.parents[1] / "m6_plugin_nearest_entry_002/candidate/build.py"
spec = importlib.util.spec_from_file_location("_m6_006_managed_release", PREVIOUS)
managed = importlib.util.module_from_spec(spec)
spec.loader.exec_module(managed)
# Select the exact parent installation and new private destination for the
# already verified source inventory, wheel extraction and fixed launcher code.
managed.BASE, managed.BASE_PINS_SHA, managed.BASE_SOURCE, managed.BASE_WHEEL = BASE, BASE_PINS_SHA, BASE_SOURCE, BASE_WHEEL
managed.OUT, managed.EDITION = OUT, EDITION
sha, pin, read, write, save, verify = managed.sha, managed.pin, managed.read, managed.write, managed.save, managed.verify


DISTANCE_HELPER = b'''def _distance_mm_for_display(distance_m):
    """Convert a validated metre value with the scan table's overflow rule."""
    distance_mm = distance_m * 1000
    if type(distance_mm) is float and not math.isfinite(distance_mm):
        # A finite binary64 this large already has integral metre value.
        return str(int(distance_m) * 1000)
    return distance_mm


'''

PAIR_HELPER = b'''def _pair_distance_display(value, query):
    """Add millimetres only to a bound, named, ordinary pair measurement."""
    if (value.get('result_kind') != 'task_query' or value.get('unit') != 'm'
            or value.get('coordinate_frame') != 'world' or value.get('execution_authority') is not False
            or not isinstance(query, dict) or query.get('mode') != 'task'):
        return value
    objects, requested_facts = query.get('objects'), query.get('requested_facts')
    # Ordinary arguments have already passed the original query validator.
    if (not isinstance(objects, list) or len(objects) != 2
            or not isinstance(requested_facts, list) or 'surface_proximity' not in requested_facts
            or any(type(obj) is not dict or obj.keys() != {'name'} for obj in objects)):
        return value
    first, second = (obj['name'] for obj in objects)
    binding, facts = value.get('binding'), value.get('facts')
    if first == second or not isinstance(binding, dict) or not isinstance(facts, dict):
        return value
    bindings = binding.get('objects')
    if (not isinstance(bindings, list) or len(bindings) != 2
            or any(not isinstance(row, dict) for row in bindings)
            or tuple(row.get('name') for row in bindings) != (first, second)):
        return value
    fact = facts.get('surface_proximity')
    if not isinstance(fact, dict) or fact.get('status') != 'measured':
        return value
    measurement = fact.get('value')
    if not isinstance(measurement, dict) or 'distance_mm' in measurement:
        return value
    distance = measurement.get('distance_m')
    if type(distance) not in (int, float) or distance < 0 or type(distance) is float and not math.isfinite(distance):
        return value
    distance_mm = _distance_mm_for_display(distance)
    if type(distance_mm) is int:
        try:
            str(distance_mm)
        except ValueError:
            # Keep an otherwise encodable reply if the derived integer exceeds Python's decimal digit limit.
            return value
    displayed = {}
    for key, item in measurement.items():
        displayed[key] = item
        if key == 'distance_m':
            displayed['distance_mm'] = distance_mm
    return {**value, 'facts': {**facts, 'surface_proximity': {**fact, 'value': displayed}}}


'''


def patch_source(source):
    replace = managed.replace
    source = replace(source, b"def project_surface_scan_brief(value):",
                     DISTANCE_HELPER + b"def project_surface_scan_brief(value):")
    source = replace(source, b"        distance_mm = distance * 1000\n"
        b"        if type(distance_mm) is float and not math.isfinite(distance_mm):\n"
        b"            # A finite binary64 this large already has integral metre value.\n"
        b"            distance_mm = str(int(distance) * 1000)\n",
        b"        distance_mm = _distance_mm_for_display(distance)\n")
    anchor = b"def _tool_result(value: Any, *, is_error: bool, response_detail: str | None = None,"
    source = replace(source, anchor, PAIR_HELPER + anchor)
    anchor = b"        spatial_relations = name == 'human_eye_spatial_relations'\n"
    source = replace(source, anchor, b"        ordinary_observe = name == 'human_eye_scene_observe'\n" + anchor)
    source = replace(source, b"                result = _tool_result(value, is_error=is_error,\n"
        b"                    response_detail=response_detail,\n",
        b"                displayed = _pair_distance_display(value, query) if ordinary_observe and not is_error else value\n"
        b"                result = _tool_result(displayed, is_error=is_error,\n"
        b"                    response_detail=response_detail,\n")
    ast.parse(source, filename=managed.TARGET)
    return source


def require(test, text):
    if not test:
        raise ValueError(text)


def verify_wheels(original, new, before, after):
    with ZipFile(verify(original)) as old, ZipFile(new) as candidate:
        payload = lambda z: {name: z.read(name) for name in z.namelist() if '.dist-info/' not in name}
        a, b = payload(old), payload(candidate)
    require(a.keys() == b.keys() and a[managed.TARGET] == before and b[managed.TARGET] == after
            and [p for p in a if a[p] != b[p]] == [managed.TARGET], "unexpected non-metadata wheel diff")


def main(write_patch=False):
    started = perf_counter_ns()
    base_pin, base, binding, files = managed.baseline()
    original = files[managed.TARGET]
    candidate = patch_source(original)
    patch = managed.make_patch(original, candidate)
    if write_patch:
        write(PATCH, patch)
        print(json.dumps(pin(PATCH)))
        return
    require(patch == PATCH.read_bytes() and candidate != original, "candidate differs from frozen patch")
    source_started = perf_counter_ns()
    OUT.mkdir(parents=True, exist_ok=False)
    write(OUT/PATCH.name, patch)
    source = OUT/"source"
    combined = {**files, managed.TARGET: candidate}
    manifest = [{"path": path, "sha256": sha(blob)} for path, blob in sorted(combined.items())]
    extras = base["packaging_sources"]
    for path, blob in combined.items():
        write(source/path, blob)
    for path, ref in extras.items():
        blob = verify(ref).read_bytes()
        require((Path(base["source"])/path).read_bytes() == blob, "packaging input differs from 002")
        write(source/path, blob)
    dependency = verify(pin(base["dependency_python"]))
    build_dir = OUT/"build"
    build_started = perf_counter_ns()
    managed.process([str(dependency), "-I", "-B", str(source/managed.BUILD), "--output", str(build_dir),
                     "--version", EDITION], source, "BUILDER", 90)
    build_finished = perf_counter_ns()
    build = read(build_dir/"BUILD.json")
    runtime = build["runtime_identity"]
    require(runtime["source_files"] == manifest and runtime["source_sha256"] != BASE_SOURCE
            and build["deterministic_rebuild"], "candidate build identity differs")
    selected, = [row for row in build["artifacts"] if row["file"].endswith(".whl")]
    wheel = build_dir/selected["file"]
    require(pin(wheel)["sha256"] == selected["sha256"], "candidate wheel changed")
    verify_wheels(base["wheel"], wheel, original, candidate)
    release = (OUT/".human-eye/releases"/EDITION).resolve()
    site = release/"site-packages"
    managed.extract_wheel(wheel, site, manifest)
    identity, launcher, admin, new_binding = managed.install_binding(base, binding, manifest, runtime, release)
    command = [str(dependency), "-I", "-B", launcher["path"]]
    launcher_started = perf_counter_ns()
    managed.process([*command, "identity"], OUT, "STARTUP", 40)
    launcher_finished = perf_counter_ns()
    startup = read(OUT/"STARTUP.stdout")
    require(all(startup["runtime_identity"][key] == v for key, v in identity.items())
            and startup["launcher"]["binding_sha256"] == new_binding["sha256"]
            and startup["runtime_identity"]["source_files"] == manifest, "fixed installed startup identity mismatch")
    require(managed.baseline()[3] == files, "baseline changed during private build")
    cost = save(OUT/"COST.json", {
        "baseline_and_patch_wall_ns": source_started - started,
        "source_staging_wall_ns": build_started - source_started,
        "wheel_builder_including_determinism_check_wall_ns": build_finished - build_started,
        "package_validation_and_local_install_wall_ns": launcher_started - build_finished,
        "actual_launcher_identity_wall_ns": launcher_finished - launcher_started,
        "post_identity_baseline_reread_wall_ns": perf_counter_ns() - launcher_finished,
        "elapsed_through_baseline_reread_wall_ns": perf_counter_ns() - started,
        "distribution_editions_built": 1, "blender_starts": 0, "model_turns": 0,
        "existing_dependency_python": pin(dependency),
    })
    pins = dict(
        schema="m6-plugin-pair-display-entry-006-candidate-v1", status="installed_identity_verified",
        source_sha256=identity["source_sha256"], source_count=len(manifest), source_manifest=manifest,
        version=EDITION, identity=identity, site=str(site), release=str(release), source=str(source),
        dependency_python=str(dependency), binding=new_binding, launcher=launcher, admin=admin, wheel=pin(wheel),
        build=pin(build_dir/"BUILD.json"), startup=pin(OUT/"STARTUP.stdout"), patch=pin(OUT/PATCH.name),
        design=pin(HERE/"DESIGN.md"), builder=pin(__file__), reused_install_builder=pin(PREVIOUS),
        baseline=base_pin, baseline_wheel=base["wheel"], baseline_source_sha256=BASE_SOURCE,
        packaging_sources=extras, changed_sources=[managed.TARGET], cost=cost,
        arm=dict(source_sha256=identity["source_sha256"], version=EDITION, source_file_count=len(manifest),
                 site_packages=str(site), role="006 pair display private candidate", command_prefix=command,
                 binding=new_binding),
    )
    print(json.dumps(save(OUT/"PINS.json", pins), ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write-patch", action="store_true")
    main(parser.parse_args().write_patch)
