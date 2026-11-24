"""Same source-checkout production stdio launcher for both frozen 035 arms.

Only source/launch evidence is added. There is no host substitution, product
monkeypatch, request profiler, algorithm change or Blender launch here.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import marshal
import os
from pathlib import Path
import sys
import time
import types

HERE = Path(__file__).resolve().parent
PRIVATE = HERE / "private"
BASE = "ba79e2f1ca79f4651a3acaef90988fef9a1a9fc6"


def artifact(path):
    path = Path(path).resolve(strict=True)
    raw = path.read_bytes()
    return {"path": str(path), "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def write(path, value):
    path = Path(path).resolve()
    if not path.is_relative_to(PRIVATE.resolve()):
        raise ValueError("028 launch evidence must remain in private owned directory")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False).encode("utf8") + b"\n")


def checked(ref):
    current = artifact(ref["path"])
    if any(current[k] != ref[k] for k in ("bytes", "sha256")):
        raise ValueError("frozen runtime source changed: " + ref["path"])
    return current


def verify_runtime(runtime):
    runtime = Path(runtime).resolve(strict=True)
    if runtime not in tuple((PRIVATE / "runtime" / arm / "repo").resolve() for arm in ("A", "B0", "B")):
        raise ValueError("launcher accepts only frozen 035 A/B0/B runtime paths")
    marker = runtime.parent / "BUILD.json"
    build = json.loads(marker.read_bytes())
    if build["baseline_commit"] != BASE or Path(build["repo"]).resolve() != runtime:
        raise ValueError("runtime baseline binding differs")
    if build["arm"] != runtime.parent.name:
        raise ValueError("arm identity mismatch")
    bytecode = list(runtime.rglob("*.pyc"))
    if bytecode:
        raise ValueError("source-only runtime unexpectedly contains cached bytecode")
    refs = {}
    for row in build["files"]:
        path = (runtime / row["relative_path"]).resolve(strict=True)
        if path != Path(row["path"]).resolve() or not path.is_relative_to(runtime):
            raise ValueError("runtime inventory path escaped its checkout")
        refs[row["relative_path"]] = checked(row)
    return build, artifact(marker), refs


def module_rows(runtime, expected):
    result = []
    for name, module in sorted(tuple(sys.modules.items())):
        filename = getattr(module, "__file__", None)
        if not isinstance(filename, str):
            continue
        path = Path(filename).resolve()
        if not path.is_relative_to(runtime):
            continue
        relative = path.relative_to(runtime).as_posix()
        if relative not in expected:
            raise ValueError("unbound module imported inside runtime: " + relative)
        ref = artifact(path)
        if ref["sha256"] != expected[relative]["sha256"]:
            raise ValueError("loaded module disk bytes changed: " + relative)
        result.append({"module": name, "relative_path": relative, **ref})
    return result


def dependency_rows():
    result = {}
    for name in ("numpy", "Pillow"):
        distribution = importlib.metadata.distribution(name)
        metadata = next((path for path in distribution.files or () if str(path).replace('\\', '/').endswith('.dist-info/METADATA')), None)
        result[name] = {"version": distribution.version,
            "distribution_metadata": artifact(distribution.locate_file(metadata)) if metadata is not None else None}
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runtime", type=Path)
    parser.add_argument("config", type=Path)
    parser.add_argument("--dependencies", type=Path, required=True)
    parser.add_argument("--proof-dir", type=Path)
    parser.add_argument("--native-wire", "--profile", action="store_true")
    parser.add_argument("--verify-only", action="store_true", help="Import/source proof only; never construct service or serve requests")
    args = parser.parse_args(argv)
    runtime = args.runtime.resolve(strict=True)
    config = args.config.resolve()
    proof_dir = (args.proof_dir if args.proof_dir is not None else config.parent).resolve()
    if not config.is_relative_to(PRIVATE.resolve()) or not proof_dir.is_relative_to(PRIVATE.resolve()):
        raise ValueError("configuration and launch proof must be 035-owned")
    dependencies = args.dependencies.resolve(strict=True)
    build, build_ref, expected = verify_runtime(runtime)
    sys.dont_write_bytecode = True
    sys.path[:0] = [str(runtime), str(dependencies)]
    compiled, executed = [], []
    prefix = str(runtime).replace('\\', '/').casefold().rstrip('/') + '/'

    def source_audit(event, values):
        if event == 'compile':
            source, filename = values[:2]
            if not isinstance(filename, str) or not filename.replace('\\', '/').casefold().startswith(prefix):
                return
            relative = Path(filename).resolve().relative_to(runtime).as_posix()
            raw = source if isinstance(source, bytes) else source.encode('utf8') if isinstance(source, str) else None
            digest = None if raw is None else hashlib.sha256(raw).hexdigest()
            if relative not in expected or raw is not None and digest != expected[relative]["sha256"]:
                raise ValueError("actual compiler input differs from frozen runtime: " + relative)
            compiled.append({"relative_path": relative, "bytes": None if raw is None else len(raw),
                             "sha256": digest, "compiler_input_type": type(source).__name__})
        elif event == 'exec' and values and isinstance(values[0], types.CodeType):
            code = values[0]
            filename = code.co_filename
            if not filename.replace('\\', '/').casefold().startswith(prefix):
                return
            relative = Path(filename).resolve().relative_to(runtime).as_posix()
            if relative not in expected:
                raise ValueError("unbound runtime code executed: " + relative)
            executed.append({"relative_path": relative, "code_object_sha256": hashlib.sha256(marshal.dumps(code)).hexdigest(),
                             "scope": "actual module code object passed to exec, not a hash of source text"})

    sys.addaudithook(source_audit)
    from human_eye_plugin import production_server
    from human_eye_plugin.runtime_identity import runtime_identity
    if Path(production_server.__file__).resolve() != runtime / "human_eye_plugin/production_server.py":
        raise ValueError("production launcher resolved outside frozen runtime")
    identity = runtime_identity(mode="live")
    wire_tap = None
    if args.native_wire and not args.verify_only:
        sys.path.insert(0, str(HERE))
        import native_wire
        endpoint = json.loads(config.read_bytes())["blender"]
        wire_tap = native_wire.install(endpoint["host"], endpoint["port"], proof_dir)
    eager = module_rows(runtime, expected)
    loaded = {"schema": "m6-035-source-launch-proof-v1", "pid": os.getpid(), "arm": build["arm"],
        "runtime": str(runtime), "build": build_ref, "launcher": artifact(__file__),
        "identity": identity, "python": sys.executable, "python_file": artifact(sys.executable),
        "version": sys.version, "dependencies_path": str(dependencies), "dependencies": dependency_rows(),
        "config": artifact(config) if config.exists() else {"path": str(config), "exists": False},
        "eager_modules": eager, "compiler_inputs": list(compiled), "executed_module_code": list(executed),
        "expected_host_sources": {name: expected['human_eye_plugin/' + name] for name in ('blender_host.py', 'scene_residency.py')},
        "host_source_scope": "expected source bytes only; actual Blender-host load must be independently bound by host receipts",
        "launch_mode": "import_only_no_service" if args.verify_only else "source_checkout_original_production_stdio",
        "installation": "no wheel/venv installation; same source-only checkout launcher for both arms",
                "request_instrumentation": wire_tap is not None, "host_substitution": False,
        "wire_method": "in-memory recording on original direct connector socket operations" if wire_tap else None}
    write(proof_dir / "LOADED.json", loaded)
    returned, error = None, None
    try:
        returned = 0 if args.verify_only else production_server.main(["--config", str(config), "--source-region-measurement"])
        return returned
    except BaseException as exc:
        error = {"type": type(exc).__name__, "message": str(exc)}
        raise
    finally:
        if wire_tap:
            wire_tap.close()
        final = module_rows(runtime, expected)
        eager_names = {row['module'] for row in eager}
        for ref in expected.values():
            checked(ref)
        write(proof_dir / "MODULES.json", {"pid": os.getpid(), "arm": build["arm"], "eager_modules": eager,
            "lazy_modules": [row for row in final if row['module'] not in eager_names],
            "all_loaded_modules": final, "compiler_inputs": compiled, "executed_module_code": executed,
            "source_inventory_unchanged": True, "bytecode_cache_absent_at_launch": True,
            "source_proof_scope": "pre/post file bytes plus actual compiler inputs and module exec code objects observed in this process"})
        write(proof_dir / "EXIT.json", {"pid": os.getpid(), "arm": build["arm"], "returncode": returned,
            "exception": error, "source_inventory_unchanged": True,
            "launch_mode": loaded["launch_mode"], "Blender_started_by_launcher": False,
            "returned_from_original_production_main": not args.verify_only})


if __name__ == "__main__":
    raise SystemExit(main())
