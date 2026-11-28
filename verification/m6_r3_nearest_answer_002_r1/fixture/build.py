"""Create and freeze the small R1 calibration asset and evaluator-only truth."""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from fractions import Fraction
import hashlib
import json
import os
from pathlib import Path
import subprocess
from time import perf_counter_ns

ROOT = Path("D:/HumanEye/runs/M6-R3-NEAREST-ANSWER-002-R1/fixture")
BLENDER = Path("D:/Tools/blender5.2/blender.exe")
BLENDER_SHA = "284f4041f98e113f3dc10654a7193ffaaa9bfdfec8b87fa116620a48b5f6d4cb"
NATIVE_SCRIPT = Path(__file__).with_name("scene.py").resolve(strict=True)
TARGET = "Anchor_371"
PROMPT = (
    f"请用当前会话已授权的场景观察工具 human_eye_scene_observe，实际量取当前 Blender 场景中"
    f"距 {TARGET} 表面最近的其他对象。请给出最近对象的准确名称和最小表面距离，"
    "精确到 0.001 毫米。"
)


def pin(path):
    path = Path(path).resolve(strict=True)
    with path.open("rb") as handle:
        digest = hashlib.file_digest(handle, "sha256").hexdigest()
    return {"path": path.as_posix(), "bytes": path.stat().st_size, "sha256": digest}


def save(path, obj):
    with path.open("x", encoding="utf8", newline="\n") as out:
        json.dump(obj, out, indent=2, ensure_ascii=False, allow_nan=False)
        out.write("\n")
    return pin(path)


def blender_stage(root, stage, args):
    scope = root / stage
    scope.mkdir()
    env = {k: v for k, v in os.environ.items()
           if not k.upper().startswith(("BLENDER_", "BLENDERMCP_", "PYTHON"))}
    for key in ("CONFIG", "SCRIPTS", "DATAFILES", "EXTENSIONS"):
        path = scope / key.lower()
        path.mkdir()
        env[f"BLENDER_USER_{key}"] = str(path)
    command = [str(BLENDER), "-b", "--factory-startup", "--disable-autoexec", *args,
               "--python-exit-code", "32", "--python", str(NATIVE_SCRIPT)]
    start = perf_counter_ns()

    mode, output = args_plan(stage, root)
    command.extend(["--", mode, str(output)])
    with (scope / "stdout.log").open("xb") as out, (scope / "stderr.log").open("xb") as err:
        result = subprocess.run(command, cwd=scope, env=env, stdout=out, stderr=err,
                                timeout=60, creationflags=subprocess.CREATE_NO_WINDOW)
    evidence = dict(
        command=command, start_ns=start, finished_ns=perf_counter_ns(), returncode=result.returncode,
        stdout=pin(scope / "stdout.log"), stderr=pin(scope / "stderr.log"),
    )
    ref = save(scope / "RESULT.json", evidence)
    if result.returncode != 0:
        raise RuntimeError(f"owned Blender {stage} failed")
    return ref


def args_plan(stage, root):
    if stage == "generate":
        return "generate", root / "source" / "scene.blend"
    if stage == "reopen":
        return "readback", root / "NATIVE.json"
    raise ValueError(stage)


def geometric_truth(native):
    if native["frame"] != 1 or native["subframe"] != 0 or native["scale"] != 1.0:
        raise ValueError("Unexpected frame or units")
    objs = native["objects"]
    if len(objs) != 6 or TARGET not in objs:
        raise ValueError("Missing or extra surface")
    projection, planes = None, {}
    for name, obj in objs.items():
        if (obj["triangles"] != [[0, 1, 2]] or not obj["visible"]
                or obj["custom_property_keys"] or obj["vertices_world"] != obj["vertices_local"]):
            raise ValueError("Unexpected topology, visibility, transform, or metadata")
        vertices = [[Fraction.from_float(x) for x in v] for v in obj["vertices_world"]]
        z = {v[2] for v in vertices}
        xy = sorted(tuple(v[:2]) for v in vertices)
        if len(z) != 1 or len(set(xy)) != 3:
            raise ValueError("Fixture must use nondegenerate horizontal triangles")
        if projection is None:
            projection = xy
            a, b, c = xy
            if (b[0]-a[0])*(c[1]-a[1]) == (b[1]-a[1])*(c[0]-a[0]):
                raise ValueError("Degenerate fixture triangle")
        elif projection != xy:
            raise ValueError("Surfaces do not share the exact same projected triangle")
        planes[name] = next(iter(z))
    d = {name: abs(z - planes[TARGET]) for name, z in planes.items() if name != TARGET}
    best = min(d.values())
    winners = sorted(name for name, value in d.items() if value == best)
    if len(winners) != 1 or best <= 0:
        raise ValueError("Fixture does not provide a single positive nearest result")
    mm = Decimal(best.numerator * 1000) / Decimal(best.denominator)
    return {
        "focal": TARGET, "nearest_all": winners, "distance_m": float(best),
        "distance_fraction_m": str(best), "distance_squared_m": str(best ** 2),
        "rounded_mm": str(mm.quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)),
        "expected_other_objects": len(d),
        "exact_per_object_distance_m": {name: str(gap) for name, gap in sorted(d.items())},
        "proof": ("All triangles in the reopened source have the same nondegenerate XY projection. "
                  "Every pair is lower bounded by the exact gap in Z, and any corresponding vertex "
                  "pair attains that gap. Compare exact rational gaps over all five other objects."),
    }


def main():
    root = ROOT.resolve()
    root.mkdir(parents=True, exist_ok=False)
    binary = pin(BLENDER)
    if binary["sha256"] != BLENDER_SHA:
        raise ValueError("original Blender executable identity changed")
    source = root / "source"
    source.mkdir()
    asset = source / "scene.blend"
    generated = blender_stage(root, "generate", [])
    frozen = pin(asset)
    reopened = blender_stage(root, "reopen", [str(asset)])
    if pin(asset) != frozen:
        raise ValueError("readback changed the frozen asset")
    with (root / "NATIVE.json").open(encoding="utf8") as handle:
        native = json.load(handle)
    if Path(native["saved_asset"]).resolve() != asset or native["blender_background"] is not True:
        raise ValueError("readback did not reopen the saved isolated source")
    truth = geometric_truth(native)
    public = save(root / "PUBLIC.json", {
        "asset": frozen, "focal": TARGET, "scene_frame": native["frame"], "scene_scale": native["scale"],
        "prompt": PROMPT,
        "request": {"name": "human_eye_scene_observe", "arguments": {"session_id": "r1-preflight",
                    "include_image": False, "response_detail": "full",
                    "query": {"mode": "surface_nearest", "objects": [{"name": TARGET}]}}},
    })
    native_pin = pin(root / "NATIVE.json")
    private = save(root / "TRUTH.json", {**truth, "asset": frozen, "native_readback": native_pin})
    combined = save(root / "PREFLIGHT_FIXTURE.json", {
        "asset": frozen, "target": TARGET, "nearest": truth["nearest_all"][0],
        "expected_distance_m": truth["distance_m"], "expected_distance_mm": truth["rounded_mm"],
        "distance_squared_m": truth["distance_squared_m"], "prompt": PROMPT,
        "native_geometry": native["geometry"], "expected_other_objects": truth["expected_other_objects"],
        "scene_frame": native["frame"], "scene_subframe": native["subframe"], "scene_scale": native["scale"],
        "public_spec": public, "truth": private, "native_readback": native_pin,
        "scope": "Driver only. Deliver only the prompt to the model, and only asset bytes to Blender.",
    })
    manifest = save(root / "FREEZE.json", {
        "blender": binary, "builder": pin(Path(__file__)), "native_script": pin(NATIVE_SCRIPT),
        "source_immutable_after_reopen": True, "generation": generated, "independent_reopen": reopened,
        "public_spec": public, "asset": frozen, "native_readback": native_pin,
        "driver_truth": private, "driver_binding": combined,
    })
    print(json.dumps({"status": "pass", "freeze": manifest, "asset": frozen, "public_spec": public}))


if __name__ == "__main__":
    main()
