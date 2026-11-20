"""Create new neutral research cells using the versioned 011 packet layout."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
VERIFICATION = HERE.parent
PRIVATE = HERE / "private"
PRIOR = "verification/m6_repair_consumption_010"
BASELINE = "3887d37dff009208551d3a175ed6a3fd5abff782"
CYCLE = "M6-SESSION-INPUT-011"
WINDOWS_PYTHON = VERIFICATION / "m6_shape_train_001/private/venv/Scripts/python.exe"

MODULES = (
    "background.py", "blender_common.py", "blender_edit.py", "blender_fixture.py", "blender_read.py",
    "blender_render.py", "bridge_preflight.py", "common.py", "consumer_bridge.py", "evaluate.py",
    "fast_png.py", "image_inputs.py", "neutral_blend.py", "png_neutral.py", "prepare_inputs.py",
    "probe_jobs.py", "python_executor.py", "quality.py", "response_worker.py", "run_measured.py",
    "session_api.py", "solver.py", "suggestion.py", "weights.py",
)
# The nested run directory holds artifacts. Keep dependencies anchored at verification/.
# These replacements leave the bridge, its state guard and its file policy byte-identical.
DEPENDENCY_MODULES = ("background.py", "common.py", "python_executor.py", "quality.py",
                      "run_measured.py", "suggestion.py", "weights.py")
PACKET_BEFORE = b'        payload=endpoint/"input.npz"\n        checked_bytes(payload,bundle["packet"].read_bytes())'
PACKET_AFTER = b'''        packet_bytes=bundle["packet"].read_bytes()
        public_packet=endpoint/"input.npz"
        checked_bytes(public_packet,packet_bytes)
        payload=session/"input.npz"
        checked_bytes(payload,packet_bytes)'''
ENTRY_BEFORE = b"before=abs_id(models),input=abs_id(payload),spec=abs_id(spec_path)"
ENTRY_AFTER = b"before=abs_id(models),input=abs_id(public_packet),session_input=abs_id(payload),spec=abs_id(spec_path)"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def identity(path):
    path = Path(path)
    data = path.read_bytes()
    return dict(path=str(path.resolve()), bytes=len(data), sha256=digest(data))


def read(path):
    return json.loads(Path(path).read_bytes())


def write(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".next")
    temp.write_bytes((json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2) + "\n").encode("utf-8"))
    temp.replace(path)


def frozen(name):
    return subprocess.check_output(
        ["git", "show", f"{BASELINE}:{PRIOR}/{name}"], cwd=VERIFICATION.parent)


def replace_exact(data, old, new):
    if data.count(old) != 1:
        raise ValueError("frozen_source_patch_context_does_not_match")
    return data.replace(old, new, 1)


def own_run(tag):
    if not re.fullmatch(r"[a-z][a-z0-9_-]{0,30}", tag):
        raise ValueError("invalid_run_tag")
    root = PRIVATE / tag
    if root.resolve() != root:
        raise ValueError("run_path_may_not_be_redirected")
    return root


def build_runtime(tag):
    root = own_run(tag)
    root.mkdir(parents=True, exist_ok=False)
    sources = {}
    for name in MODULES:
        original = data = frozen(name)
        if name in DEPENDENCY_MODULES:
            data = data.replace(b"HERE.parent/", b"HERE.parents[2]/").replace(
                b"HERE.parent /", b"HERE.parents[2] /")
            if data == original:
                raise ValueError("nested_dependency_root_patch_missing_" + name)
        if name == "blender_fixture.py":
            data = replace_exact(data, b'meshes.new("mesh")', b'meshes.new("surface_data")')
            data = replace_exact(data, b'    scene.render.threads_mode="FIXED"',
                                 b'    scene.render.filepath="//render/"\n    scene.render.threads_mode="FIXED"')
            data = replace_exact(data, b"check_existing=False,relative_remap=False)",
                                 b"check_existing=False,relative_remap=False,compress=False)")
        if name == "prepare_inputs.py":
            (root / "legacy_prepare_inputs.py").write_bytes(original)
            data = replace_exact(data, PACKET_BEFORE, PACKET_AFTER)
            data = replace_exact(data, b"files=[task_path,payload,", b"files=[task_path,public_packet,payload,")
            data = replace_exact(data, ENTRY_BEFORE, ENTRY_AFTER)
        (root / name).write_bytes(data)
        sources[name] = dict(input_sha256=digest(original), runtime=identity(root / name))
    plan = json.loads(frozen("PLAN.json"))
    write(root / "PLAN.json", {key: plan[key] for key in ("weights", "solver", "fit_views", "public_view_aliases")})
    write(root / "RUNTIME.json", dict(cycle_id=CYCLE, base=BASELINE, modules=sources,
        legacy_creator=identity(root / "legacy_prepare_inputs.py"), plan=identity(root / "PLAN.json")))
    return root


def load_bundle(path):
    import numpy as np
    from consumer_bridge import CAMERA_KEYS, ROLES
    from prepare_inputs import ALLOWED_ARRAYS, SAVED_ARRAYS
    from png_neutral import neutral_png

    path = Path(path).resolve()
    data = read(path)

    def bound(value):
        candidate = (path.parent / value).resolve()
        if Path(value).is_absolute() or not candidate.is_relative_to(path.parent) or not candidate.is_file():
            raise ValueError("prepared_source_reference_must_be_local")
        return candidate

    if set(data) != {"saved", "packet", "scene", "spec", "images"}:
        raise ValueError("invalid_prepared_source_fields")
    source = {key: bound(data[key]) for key in ("saved", "packet", "scene", "spec")}
    with np.load(source["packet"], allow_pickle=False) as packet:
        arrays = {key: packet[key] for key in packet.files}
    required = SAVED_ARRAYS | {"F_source_ids", "I_ids", "B0_ids", "B1_ids", "protected_ids", "local_edges"}
    if not required <= arrays.keys() <= ALLOWED_ARRAYS:
        raise ValueError("unexpected_prepared_geometry_fields")
    spec = read(source["spec"])
    ell = spec["ell"]
    if spec["object_name"] != "surface" or any(not np.isfinite(spec[key]) or spec[key] <= 0 for key in (
            "ell", "max_operation_displacement_m", "max_cumulative_displacement_m")):
        raise ValueError("invalid_neutral_source_spec")
    if len(data["images"]) != 4 or {row["role"] for row in data["images"]} != set(ROLES):
        raise ValueError("expected_four_fit_image_roles")
    images, rows = {}, []
    for role in ROLES:
        row = next(item for item in data["images"] if item["role"] == role)
        image = bound(row["path"])
        camera = row["camera"]
        if set(camera) != set(CAMERA_KEYS) or camera["specification"]["name"] != role.rsplit("_", 1)[-1]:
            raise ValueError("expected_role_matched_numeric_camera")
        raw = image.read_bytes()
        if raw != neutral_png(raw):
            raise ValueError("fit_image_requires_neutral_png")
        images[role] = image
        width, height = camera["specification"]["resolution"]
        rows.append(dict(role=role, path=f"images/{role}.png", camera=camera,
                         width=width, height=height, mimeType="image/png"))
    if any(rows[i]["camera"] != rows[i + 2]["camera"] for i in range(2)):
        raise ValueError("reference_and_current_cameras_differ")
    return dict(saved=source["saved"], packet=source["packet"], initial={"scene": source["scene"]},
                original_spec=spec, arrays=arrays, source={"ell": ell}, images=images, rows=rows)


def _create(root, cell, bundle_file, legacy):
    wall, cpu = time.perf_counter(), time.process_time()
    sys.path.insert(0, str(root))
    if legacy:
        from legacy_prepare_inputs import create_cell as create
    else:
        from prepare_inputs import create_cell as create

    case = root / "private/consumer_cases" / cell
    session = root / "private/sessions" / cell
    if case.exists() or session.exists():
        raise ValueError("fresh_cell_id_required")
    bundle = load_bundle(bundle_file)
    source_identity = identity(bundle["packet"])
    # Atomically reserve this fresh cell before the inherited creator materializes it.
    case.mkdir(parents=True, exist_ok=False)
    timings = {}
    entry = create(cell, bundle, timings)
    actual = read(session / "session.json")
    spec = read(session / "spec.json")
    expected = case / "input.npz" if legacy else session / "input.npz"
    if actual["version"] != 0 or actual["operations"] != [] or actual["pending"] is not None:
        raise ValueError("expected_pristine_created_cell")
    if not spec["initial_npz"] == actual["initial_npz"] == actual["current_npz"] == str(expected):
        raise ValueError("created_cell_packet_binding_mismatch")
    if identity(bundle["packet"]) != source_identity:
        raise ValueError("prepared_source_changed_during_creation")
    for packet in (expected, case / "input.npz"):
        if identity(packet)["sha256"] != source_identity["sha256"]:
            raise ValueError("prepared_packet_copy_changed")
    report = dict(cycle_id=CYCLE, cell=cell, legacy=legacy,
        creator_source=identity(root / ("legacy_prepare_inputs.py" if legacy else "prepare_inputs.py")),
        source=identity(bundle_file), input_packet=source_identity, entry=entry, timings=timings,
        wall_s=time.perf_counter() - wall, CPU_s=time.process_time() - cpu)
    write(root / "private/creation" / (cell + ".json"), report)
    return report


def create_cell(runtime, cell, bundle_file, *, legacy=False):
    runtime = Path(runtime).resolve()
    if runtime != own_run(runtime.name) or not (runtime / "RUNTIME.json").is_file():
        raise ValueError("initialized_owned_runtime_required")
    if not re.fullmatch(r"[cx][0-9]{2}", cell):
        raise ValueError("invalid_neutral_cell_id")
    command = [str(WINDOWS_PYTHON), "-I", "-B", "-X", "utf8", str(__file__), "_create",
               "--tag", runtime.name, "--cell", cell, "--bundle", str(Path(bundle_file).resolve())]
    if legacy:
        command.append("--legacy")
    wall = time.perf_counter()
    result = subprocess.run(command, cwd=runtime, capture_output=True, timeout=150)
    logs = runtime / "private/creation"
    logs.mkdir(parents=True, exist_ok=True)
    prefix = logs / f"{cell}_attempt{len(list(logs.glob(cell + '_attempt*.json'))):02d}"
    prefix.with_suffix(".stdout.log").write_bytes(result.stdout)
    prefix.with_suffix(".stderr.log").write_bytes(result.stderr)
    write(prefix.with_suffix(".json"), dict(command=command, returncode=result.returncode,
        wall_s=time.perf_counter() - wall, stdout=identity(prefix.with_suffix(".stdout.log")),
        stderr=identity(prefix.with_suffix(".stderr.log"))))
    if result.returncode:
        raise RuntimeError(f"creator_failed_{cell}: {result.stderr.decode('utf-8', errors='replace')}")
    return read(logs / (cell + ".json"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for cmd in ("init", "create", "_create"):
        option = commands.add_parser(cmd)
        option.add_argument("--tag", required=True)
        if cmd != "init":
            option.add_argument("--cell", required=True)
            option.add_argument("--bundle", type=Path, required=True)
        if cmd == "_create":
            option.add_argument("--legacy", action="store_true")
    args = parser.parse_args()
    if args.command == "init":
        print(build_runtime(args.tag))
    elif args.command == "create":
        result = create_cell(own_run(args.tag), args.cell, args.bundle)
        print(result["entry"]["session_path"])
    else:
        if not re.fullmatch(r"[cx][0-9]{2}", args.cell):
            raise ValueError("invalid_neutral_cell_id")
        _create(own_run(args.tag), args.cell, args.bundle, args.legacy)


if __name__ == "__main__":
    main()
