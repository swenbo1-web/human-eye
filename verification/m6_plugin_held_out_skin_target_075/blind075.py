"""Seal target predictions before the independent scorer opens the hidden surface."""
from argparse import ArgumentParser
from hashlib import file_digest
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
from time import perf_counter_ns

import numpy as np


HERE = Path(__file__).resolve().parent
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-HELD-OUT-SKIN-TARGET-075")
FIXTURE = ROOT / "fixture" / "runner_input"
SUBJECTS = ("artec", "lee_perry_smith")
UNSEEN = ("narrow", "wide", "foreground")
CONTROLS = ("healthy", "different_light")
LABELS = {"ring": "ring", "paired": "bilateral", "modes": "prior"}


def read(path):
    return json.loads(Path(path).read_bytes())


def pin(path):
    path = Path(path).resolve(strict=True)
    with path.open("rb") as stream:
        digest = file_digest(stream, "sha256").hexdigest()
    return {"path": str(path), "sha256": digest, "bytes": path.stat().st_size}


def checked(record):
    path = Path(record["path"])
    if pin(path) != record:
        raise ValueError("Frozen artifact contents changed")
    return path


def store(path, value):
    with path.open("x", newline="\n", encoding="utf8") as stream:
        json.dump(value, stream, indent=2, ensure_ascii=False, allow_nan=False)
        stream.write("\n")
    return pin(path)


def verified_solver(product):
    runtime = read(product)
    source = Path(runtime["path"]).resolve(strict=True)
    name = "human_eye_plugin/local_refine_surface_target.py"
    identity = runtime["product"]["identity"]
    entry, = [r for r in identity["source_files"] if r["path"] == name]
    assert pin(source / name)["sha256"] == entry["sha256"]
    spec = spec_from_file_location("pure_skin_target", source / name)
    algo = module_from_spec(spec)
    spec.loader.exec_module(algo)
    return algo


def packet_from(row, solver, leaf):
    raw = checked(row["real_arrays"])
    if not raw.resolve().is_relative_to(leaf.resolve()):
        raise ValueError("Current packet outside published state")
    fields = ("current", "valid", "peer_variants", "peer_valid", "source_ids", "barycentric",
              "uv", "areas", "target", "fit_ring", "validation_ring", "hard_protection", "line_h", "line_v", "line_p")
    with np.load(raw, allow_pickle=False) as data:
        result = {k: data[k] for k in fields}
    fixed = solver.chart_grid()
    for field in fields[6:]:
        if field != "areas" and not np.array_equal(result[field], fixed[field]):
            raise ValueError(f"Frozen chart differs: {field}")
    area = result["areas"]
    visible = result["valid"]
    if (not np.isfinite(area).all() or area.shape != visible.shape or np.any(area[~visible] != 0.)
            or np.any(area[visible] < solver.PITCH**2 * .9999)
            or np.any(area[visible] > solver.PITCH**2 * 4.0001)):
        raise ValueError("Current physical area weights do not match the visible chart")
    result["repeat_u"] = row["repeat_u"]
    return raw, result


def forecast(algo, calibration, leaf, output, subject, case):
    start = perf_counter_ns()
    packet_file = leaf / "PACKET.json"
    row = read(packet_file)
    source = checked(row["copy"])
    native, packet = packet_from(row, algo, leaf)
    state = {"subject": subject, "case": case, "current_data": pin(native), "current_scene": pin(source),
             "input_receipt": pin(packet_file)}
    evaluated = algo.assess(packet, calibration)
    # Locate affected areas from the current values, but a height proposal
    # must never learn the hidden interior from those same values.
    noisy = {**packet, "current": packet["current"].copy()}
    noisy["current"][packet["target"] & packet["valid"]] += .25
    changed = algo.infer(noisy, calibration.get("prior"))["methods"]
    for name, data in evaluated["methods"].items():
        assert np.array_equal(data["height"], changed[name][0], equal_nan=True), name
    public = algo.public_summary(packet, evaluated, points=True)
    receipt = store(output / "ESTIMATE.json", {**state, "summary": public,
        "hidden_current_depth_cannot_change_target_estimate": True, "wall_ns": perf_counter_ns()-start})
    for name, label in LABELS.items():
        data = evaluated["methods"].get(name)
        entry = {**state, "method": label, "model_name": name, "report": receipt}
        if data is None:
            yield {**entry, "not_run": "not_qualified_after_fit"}
            continue
        path = output / (label + ".npz")
        action = data["inward"].astype(np.int8) - data["outward"].astype(np.int8)
        with path.open("xb") as stream:
            np.savez_compressed(stream, estimate=data["height"], lower=data["lower"],
                upper=data["upper"], usable=data["usable"], action=action,
                visible=data["visible"], evidence_conflict=data["conflict"])
        yield {**entry, "forecast": pin(path)}


def run(args):
    start = perf_counter_ns()
    calibration = read(args.calibration)["calibration"]
    algo = verified_solver(args.product)
    conditions = CONTROLS if args.extend is not None else UNSEEN
    source = FIXTURE / (args.controls if args.extend is not None else "build_003")
    destination = ROOT / args.generation
    destination.mkdir(exist_ok=False)
    rows = read(args.extend)["rows"] if args.extend is not None else []
    for subject in SUBJECTS:
        for case in conditions:
            leaf = destination / subject / case
            leaf.mkdir(parents=True)
            rows.extend(forecast(algo, calibration, source / subject / case, leaf, subject, case))
    return store(destination / "FROZEN.json", {"rows": rows, "product": pin(args.product),
        "calibration": pin(args.calibration), "thresholds_frozen": pin(HERE / "STUDY.json"),
        "earlier_affected_freeze": pin(args.extend) if args.extend is not None else None,
        "read_only_scoring_inputs_excluded": True, "wall_ns": perf_counter_ns() - start})


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    cli.add_argument("product", type=Path)
    cli.add_argument("calibration", type=Path)
    cli.add_argument("--extend", type=Path)
    cli.add_argument("--controls", default="release_001")
    print(run(cli.parse_args()))
