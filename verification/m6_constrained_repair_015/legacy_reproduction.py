"""Replay the archived 010 c06 numerical fit without saving or opening a model."""

import argparse
import contextlib
import ctypes
import hashlib
import io
import json
import os
from pathlib import Path
import platform
import re
import sys
import time

ENTRY_WALL = time.perf_counter()
for _name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[_name] = "1"

HERE = Path(__file__).resolve().parent
DEPS = HERE.parent / "m6_shape_pretrain_001/private/deps"
sys.path.insert(0, str(DEPS))
import numpy as np
import scipy

OLD = HERE.parent / "m6_repair_consumption_010"
BRIDGE = OLD / "private/consumers/c06/bridge"
PAYLOAD_ID = "p848f336f76734c9fa7f5fe2b80e5fc3f"
MANIFEST_SHA256 = "a2552f7e6e0045da2f52be3ba05bb0acf4b4c4384fa2053715a7e01cdfcf2422"
EXPECTED = {
    "code": (1666, "7ef451eaf017a60b06953c7080b9708f2c3629e1774d5087207a9992fc0f101c"),
    "packet": (4694210, "1441961a501c553ceae681229c92a6627eac711a368c3130f890c453b9303004"),
    "native_input": (2993051, "f8cb7696f06386fc5becac57272f584f66f25811ecf840ec010542d5c28592c7"),
    "historical_payload": (2737, "6ec3bd1df598d9b6100dd387286a6d3d118931fa7f9b6ffb8af553300010bdd9"),
}


def identity(path):
    path = Path(path).resolve()
    data = path.read_bytes()
    return dict(path=str(path), bytes=len(data), sha256=hashlib.sha256(data).hexdigest())


def read(path):
    return json.loads(Path(path).read_bytes())


def packet(path):
    with np.load(path, allow_pickle=False) as archive:
        return {name: archive[name] for name in archive.files}


def exact(left, right):
    return left.dtype == right.dtype and left.shape == right.shape and left.tobytes() == right.tobytes()


def array_identity(value):
    value = np.ascontiguousarray(value)
    return dict(dtype=str(value.dtype), shape=list(value.shape), bytes=value.nbytes,
                raw_sha256=hashlib.sha256(value.tobytes()).hexdigest())


def resources():
    result = dict(process_CPU_s=time.process_time(), pid=os.getpid())
    if os.name == "nt":
        class Counters(ctypes.Structure):
            _fields_ = [("cb", ctypes.c_ulong), ("PageFaultCount", ctypes.c_ulong)] + [
                (name, ctypes.c_size_t) for name in ("PeakWorkingSetSize", "WorkingSetSize",
                "QuotaPeakPagedPoolUsage", "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage",
                "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage")]
        counters = Counters()
        counters.cb = ctypes.sizeof(counters)
        process = ctypes.windll.kernel32.GetCurrentProcess()
        if ctypes.windll.psapi.GetProcessMemoryInfo(process, ctypes.byref(counters), counters.cb):
            result.update(peak_working_set_bytes=counters.PeakWorkingSetSize,
                          working_set_bytes=counters.WorkingSetSize)
    return result


def source_paths():
    return dict(
        code=BRIDGE / "tool_08/python/CODE.py",
        request=BRIDGE / "tool_08/python/REQUEST.json",
        historical_worker=BRIDGE / "tool_08/python/COMPLETE_RESULT.json",
        historical_worker_process=BRIDGE / "tool_08/PRIVATE_RESULT.json",
        witness_request=BRIDGE / "tool_09/REQUEST.json",
        witness=BRIDGE / "tool_09/PRIVATE_RESULT.json",
        packet_manifest=OLD / "private/sessions/c06/snapshots/v0/manifest.json",
        packet=OLD / "private/sessions/c06/snapshots/v0/geometry.npz",
        native_input=OLD / "private/sessions/c06/input.npz",
        historical_payload=OLD / ("private/sessions/c06/payloads/" + PAYLOAD_ID + ".npz"),
        payload_metadata=OLD / ("private/sessions/c06/payloads/" + PAYLOAD_ID + ".json"),
        operation=OLD / "private/sessions/c06/versions/001/OPERATION.json",
        historical_score=OLD / "private/assessment/c06/SCORE.json",
        historical_evaluation=OLD / "private/assessment/c06/EVALUATION.json",
        historical_executor=OLD / "python_executor.py",
        input_freeze=OLD / "CONSUMER_INPUT_FREEZE.json")


def require_identity(reference):
    if identity(reference["path"]) != reference:
        raise ValueError("bound_identity_changed: " + reference["path"])


def reproduce(output_dir=None):
    """Return a bound report, or verify and reuse its already-complete private result."""
    output = Path(output_dir or HERE / "private/legacy_reproduction").resolve()
    if not output.is_relative_to((HERE / "private").resolve()):
        raise ValueError("legacy_outputs_must_stay_inside_015_private")
    result_path = output / "RESULT.json"
    if result_path.exists():
        previous = read(result_path)
        if previous["status"] != "exact_numeric_reproduction":
            raise ValueError("existing_legacy_result_is_not_complete")
        for row in [previous["implementation"], previous["archive_manifest"],
                    *previous["sources"].values(), *previous["outputs"].values()]:
            require_identity(row)
        return previous

    began, cpu = time.perf_counter(), time.process_time()
    paths = source_paths()
    manifest_path = OLD / "MANIFEST.json"
    manifest_id = identity(manifest_path)
    if manifest_id["sha256"] != MANIFEST_SHA256:
        raise ValueError("010_archive_manifest_changed")
    ledger = {row["path"].replace("\\", "/"): row for row in read(manifest_path)["files"]}
    sources = {name: identity(path) for name, path in paths.items()}
    for name, reference in sources.items():
        archived = ledger[paths[name].relative_to(OLD).as_posix()]
        if (archived["bytes"], archived["sha256"]) != (reference["bytes"], reference["sha256"]):
            raise ValueError("010_manifest_source_mismatch: " + name)
    for name, expected in EXPECTED.items():
        if (sources[name]["bytes"], sources[name]["sha256"]) != expected:
            raise ValueError("fixed_c06_source_mismatch: " + name)

    request, witness_request, witness, historical = [read(paths[name]) for name in
        ("request", "witness_request", "witness", "historical_worker")]
    code = paths["code"].read_text(encoding="utf8")
    if request["code"] != code or request["observed_version"] != 0:
        raise ValueError("010_request_does_not_bind_original_code_and_version")
    for reference in (request["array_packet"], read(paths["packet_manifest"])):
        if any(reference[key] != sources["packet"][key] for key in ("path", "bytes", "sha256")):
            raise ValueError("010_native_worker_packet_binding_changed")
    for reference in request["array_packet"]["binding"]["sources"]:
        if any(reference[key] != sources["native_input"][key] for key in ("path", "bytes", "sha256")):
            raise ValueError("010_packet_native_source_changed")
    freeze_rows = read(paths["input_freeze"])["files"]
    if not any(all(row.get(key) == sources["native_input"][key] for key in ("path", "bytes", "sha256"))
               for row in freeze_rows):
        raise ValueError("010_native_input_is_not_in_input_freeze")
    created = historical["created_payloads"]
    if historical["error"] is not None or len(created) != 1 or created[0]["payload_id"] != PAYLOAD_ID:
        raise ValueError("010_historical_fit_did_not_create_expected_payload")
    if witness_request["name"] != "render_candidate" or witness_request["arguments"] != {"payload_id": PAYLOAD_ID}:
        raise ValueError("010_tool09_is_not_expected_payload_witness")
    if any(witness["proposal"][key] != sources["historical_payload"][key] for key in ("bytes", "sha256")):
        raise ValueError("010_render_witness_payload_changed")
    operation = read(paths["operation"])
    if operation["payload_sha256"] != sources["historical_payload"]["sha256"]:
        raise ValueError("010_actual_saved_operation_does_not_bind_payload")

    arrays = packet(paths["packet"])
    for value in arrays.values():
        value.setflags(write=False)
    recorded = packet(paths["historical_payload"])
    captures = []

    def capture_edit(source_ids, values, mode="positions_world"):
        ids = np.asarray(source_ids).astype(np.int64)
        values = np.asarray(values, dtype=np.float64)
        if mode != "displacements_world" or not exact(ids, arrays["I_ids"]):
            raise ValueError("unexpected_c06_capture_domain_or_mode")
        if values.shape != (len(ids), 3) or not np.isfinite(values).all():
            raise ValueError("unexpected_c06_capture_values")
        captures.append(dict(source_ids=ids.copy(), displacements_world=values.copy()))
        # Preserve the archived printout's logical ID; no native session is called.
        return dict(payload_id=PAYLOAD_ID, observed_version=0, points=len(ids), mode=mode)

    namespace = dict(np=np, V=arrays["vertices"], I_ids=arrays["I_ids"],
        image_cameras={row["role"]: row["camera"] for row in request["image_inputs"]},
        save_edit=capture_edit)
    stdout = io.StringIO()
    exec_wall, exec_cpu = time.perf_counter(), time.process_time()
    with contextlib.redirect_stdout(stdout):
        exec(compile(code, str(paths["code"]), "exec"), namespace, namespace)
    exec_wall, exec_cpu = time.perf_counter() - exec_wall, time.process_time() - exec_cpu
    if len(captures) != 1:
        raise ValueError("c06_code_must_create_exactly_one_numeric_payload")
    reproduced = captures[0]
    result = namespace["result"]
    fresh_residual = namespace["error"](result.x)
    historical_rms = float(re.search(r"fit rms ([^\s]+)", historical["stdout"])[1])
    actual_rms = float(np.sqrt(np.mean(result.fun ** 2)))
    displacement_residual = reproduced["displacements_world"] - recorded["displacements_world"]
    checks = dict(source_ids_bitwise=exact(reproduced["source_ids"], recorded["source_ids"]),
        displacements_bitwise=exact(reproduced["displacements_world"], recorded["displacements_world"]),
        recomputed_fit_residual_bitwise=exact(fresh_residual, result.fun),
        fit_RMS_matches_archived_full_precision_scalar=actual_rms == historical_rms,
        stdout_exact=stdout.getvalue() == historical["stdout"])
    if not all(checks.values()):
        raise ValueError("c06_reproduction_mismatch: " + json.dumps(checks))

    output.mkdir(parents=True, exist_ok=True)
    payload_path, diagnostics_path = output / "reproduced_payload.npz", output / "fit_diagnostics.npz"
    with payload_path.open("xb") as stream:
        np.savez_compressed(stream, **reproduced)
    checks["payload_NPZ_bytes_exact"] = payload_path.read_bytes() == paths["historical_payload"].read_bytes()
    if not checks["payload_NPZ_bytes_exact"]:
        raise ValueError("numeric_payload_arrays_match_but_NPZ_container_differs")
    diagnostics = dict(parameters=result.x, fit_residual=result.fun, recomputed_fit_residual=fresh_residual,
        fit_source_ids=namespace["fit_ids"], outer_source_ids=namespace["outer"],
        near_source_ids=namespace["near_ids"], center=namespace["center"], PCA_basis=namespace["basis"],
        PCA_singular_values=namespace["singular"], initial_parameters=namespace["initial"],
        displacement_residual=displacement_residual)
    with diagnostics_path.open("xb") as stream:
        np.savez_compressed(stream, **diagnostics)
    historical_score = read(paths["historical_score"])
    evaluation = read(paths["historical_evaluation"])
    report = dict(cycle_id="M6-CONSTRAINED-REPAIR-015", status="exact_numeric_reproduction",
        execution_kind="Original 010 c06 tool_08 CODE.py bytes executed with archived v0 arrays/camera and a numeric save_edit capture",
        implementation=identity(__file__), archive_manifest=manifest_id, sources=sources,
        outputs=dict(payload=identity(payload_path), diagnostics=identity(diagnostics_path)), checks=checks,
        historical_tool_index=dict(fit="tool_08/python/CODE.py", witness="tool_09 render_candidate", witness_has_python_code=False),
        payload=dict(source_ids=array_identity(reproduced["source_ids"]),
            displacements_world=array_identity(reproduced["displacements_world"]),
            points=len(reproduced["source_ids"]), nonzero_rows=int(np.any(reproduced["displacements_world"] != 0, axis=1).sum()),
            maximum_displacement=float(np.linalg.norm(reproduced["displacements_world"], axis=1).max()),
            maximum_absolute_residual=float(np.abs(displacement_residual).max()),
            RMS_residual=float(np.sqrt(np.mean(displacement_residual ** 2)))),
        fit=dict(parameters=result.x.tolist(), center_source_id=int(np.argmin(np.sum((namespace["pixels"] - [317, 319]) ** 2, axis=1))),
            center=namespace["center"].tolist(), near_points=len(namespace["near_ids"]), fit_points=len(namespace["fit_ids"]),
            outer_points=len(namespace["outer"]), PCA_basis=namespace["basis"].tolist(),
            fit_RMS=actual_rms, historical_fit_RMS=historical_rms,
            residual_array=array_identity(result.fun), residual_recompute_maximum=float(np.abs(fresh_residual - result.fun).max()),
            residual_evidence_scope="The archive stores full-precision fit RMS and the actual payload, but no historical residual vector; the replay vector is retained and recomputed exactly.",
            optimizer_success=bool(result.success), optimizer_status=int(result.status), nfev=int(result.nfev),
            njev=int(result.njev), cost=float(result.cost), optimality=float(result.optimality)),
        historical_actual_outcome=dict(technical_status=evaluation["technical_status"],
            restoration_quality_pass=historical_score["restoration_quality_pass"], checks=historical_score["checks"],
            support=historical_score["metrics"]["support_35"], ROI=historical_score["metrics"]["observation_384"],
            normal_editable=historical_score["normal_editable_misedit"],
            provenance="Existing 010 actual saved/reopened endpoint, not a new model or new score"),
        adaptation_facts=dict(
            historical_center="Nearest source vertex projected to manually selected current_view1 pixel [317,319]",
            historical_chart="Euclidean radius 0.65 PCA neighborhood; SVD sign left unchanged; no orientation alignment to current surface",
            historical_fit="Ten total-degree <=3 polynomial coefficients plus five elliptical Gaussian parameters jointly optimized",
            historical_fit_domain="chart radius <0.60 and |normal coordinate|<0.10; initial cubic fit on radius >0.30",
            historical_initial_gaussian=[0.0, 0.0, 0.12, 0.12, 0.018],
            historical_gaussian_bounds=dict(center=[-0.1,0.1], widths=[0.04,0.25], amplitude=[0.0,0.04]),
            historical_output="Negative fitted Gaussian along PCA basis[2], only I220; magnitudes <0.0001 set to zero",
            historical_optimizer="scipy.optimize.least_squares defaults; no fixed max_nfev in original code",
            historical_ell=request["task"]["ell"],
            image_use="The fit code reads camera calibration and a fixed pixel center; it does not decode or compare reference pixels",
            new_asset_required_by_contract="Pre-register public center/scale/chart-orientation rules, same-surface context and shared finite budget; this replay changes none of them and performs no new-asset adaptation",
            normal_zero_difference_path="Not present in the archived tool_08 code; a shared zero-change rule is required separately for 015"),
        stdout=stdout.getvalue(), software=dict(python=sys.version, Python_executable=sys.executable,
            platform=platform.platform(), numpy=np.__version__, scipy=scipy.__version__, thread_limits=1),
        costs=dict(numeric_exec_wall_s=exec_wall, numeric_exec_CPU_s=exec_cpu,
            reproduction_wall_s=time.perf_counter()-began, reproduction_CPU_s=time.process_time()-cpu,
            entry_wall_s_before_result_write=time.perf_counter()-ENTRY_WALL, resources=resources(),
            historical_numeric_worker=read(paths["historical_worker_process"])["worker"]["process"],
            historical_worker_wall_s_before_write=historical["worker_wall_s_before_write"],
            new_Blender_processes=0, new_model_saves=0, model_sessions=0, paid_API=0,
            scope="Numeric replay and verification only; archived historical process costs are separate"))
    with result_path.open("x", encoding="utf8", newline="\n") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()
    result = reproduce(args.output_dir)
    print(json.dumps(dict(status=result["status"], output_dir=str(Path(result["outputs"]["payload"]["path"]).parent),
        checks=result["checks"], maximum_absolute_residual=result["payload"]["maximum_absolute_residual"],
        numeric_exec_wall_s=result["costs"]["numeric_exec_wall_s"], new_Blender_processes=0), ensure_ascii=False))


if __name__ == "__main__":
    main()
