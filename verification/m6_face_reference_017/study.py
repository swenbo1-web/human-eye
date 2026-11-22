"""Preregister rules, bind the public c06 workpiece and seal two new native candidates."""
import json
import os
from pathlib import Path
import platform
import secrets
import shutil
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from runtime import (BASE, BLENDER, CYCLE, FIT_ROLES, HERE, NINE, PLANNING, PRIOR, PRIVATE, PYTHON,
                     READBACK_KEYS, SHARED, TEN, arrays, artifact, exact, fresh, measure, np,
                     pixel_band, raw_pixels, read, require, run_process)
from face_math import public_spec

PLAN = HERE / "PLAN.json"
ASSIGNMENT = PRIVATE / "ASSIGNMENT.json"
CANDIDATES = PRIVATE / "CANDIDATES.json"
CASE = "private/consumer_cases/c06"
SESSION = "private/sessions/c06"
HISTORICAL_CODE = "private/consumers/c06/bridge/tool_08/python/CODE.py"
PUBLIC = dict(task=f"{CASE}/task.json", public_packet=f"{CASE}/input.npz", initial=f"{SESSION}/before.blend",
    original_readback=f"{SESSION}/v00/readback.npz", scene=f"{SESSION}/v00/scene.json",
    spec=f"{SESSION}/spec.json",
    **{f"{column}_{role}": f"{CASE}/images/{column}_{role}.png"
       for column in ("current", "reference") for role in FIT_ROLES})
REGISTERED_NORMAL = "private/preparation/face_damage/r/build/00/model.blend"
FULL_FACE = dict(name="face_front", resolution=[720, 720], ortho_scale=19.,
                 screen_up_world=[0., 1., 0.], camera_back_direction=[0., .12, 1.], distance=45.)


def archive_index(study):
    return {entry["path"]: entry for entry in read(study / "MANIFEST.json")["files"]}


def verify_old(study, rel, archived):
    path = study / rel
    actual = artifact(path)
    if any(actual[k] != archived[k] for k in ("bytes", "sha256")):
        raise ValueError("fixed_historical_artifact_bytes_changed")
    return path


def register():
    start = time.perf_counter()
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=HERE).decode().strip()
    branch = subprocess.check_output(["git", "branch", "--show-current"], cwd=HERE).decode().strip()
    if (head, branch) != (BASE, "codex/m6-model-selection-001"):
        raise ValueError("wrong_017_implementation_base")
    old = archive_index(TEN)
    dependencies = ("blender_common.py", "blender_edit.py", "blender_read.py", "common.py",
                    "correspondence.py", "image_inputs.py", "pixel_band.py", "png_neutral.py",
                    "fast_png.py", "probe_worker.py", "quality.py")
    verify_old(TEN, HISTORICAL_CODE, old[HISTORICAL_CODE])
    methods = ["geometry", "response"]
    rng = secrets.SystemRandom()
    rng.shuffle(methods)
    order = methods.copy()
    rng.shuffle(order)
    assignment = dict(cycle_id=CYCLE, nonce=secrets.token_hex(32),
        numbers=dict(zip(("1", "2"), methods, strict=True)), run_order=order,
        opaque_run_dir={method: secrets.token_hex(6) for method in methods})
    assignment_file = fresh(ASSIGNMENT, assignment)
    plan = dict(cycle_id=CYCLE, base=BASE, planning_commit=PLANNING, registered_at_epoch=time.time(),
        public_010_input={name: old[rel] for name, rel in PUBLIC.items()}, native_historical_algorithm=old[HISTORICAL_CODE],
        historical_010_manifest_sha256=artifact(TEN / "MANIFEST.json")["sha256"],
        code=[dict(artifact(p), path=p.name) for p in sorted(HERE.glob("*.py"))],
        dependencies_016=[dict(artifact(PRIOR / name), path=name) for name in dependencies],
        two_independent_historical_reruns=True, same_geometry_formula=public_spec(),
        projection_band=dict(rule=pixel_band.public_spec(),
            effective_same_side_context="c06 public F384 is the same-side ROI; visible frontmost triangle must have all 3 source IDs in F.",
            aliases=dict(near_normal="view1", oblique="view2"), actual_probe_frame_limit=12),
        full_face_camera=FULL_FACE, framing_anchor="Current full published mesh bounding box midpoint",
        crop=dict(source="same public F384 projected by two archived fit cameras",
            padding_pixels=20, minimum_side_pixels=192, square=True, common_side=True, scale=3),
        guide=dict(source="same public F384 projected by actual displayed full-face camera", padding_pixels=9,
            standalone_marked_picture_only=True),
        presentation_only_reference=dict(artifact_name=REGISTERED_NORMAL,
            access="exact 009 normal source identity checked and opened only by separate display process after both endpoint seals"),
        assignment_sha256=assignment_file["sha256"], independent_random_order_and_numbering=True,
        starting_state="One hot historical asset and a fresh numerical process per candidate with empty preexisting candidate cache. OS page cache not flushed.",
        environment=dict(platform=platform.platform(), python=sys.version, python_path=str(PYTHON),
            blender=artifact(BLENDER), flags=["--factory-startup", "--disable-autoexec", "--background", "--threads", "1"],
            math_threads=1),
        resources=dict(new_model_sessions=0, training=0, paid_API=0, deployment=0))
    fresh(PLAN, plan)
    fresh(PRIVATE / "REGISTRATION.json", dict(wall_s=time.perf_counter() - start, assignment=assignment_file))
    return plan, assignment


def check_plan(plan):
    if (artifact(ASSIGNMENT)["sha256"] != plan["assignment_sha256"]
            or any(artifact(HERE / row["path"])["sha256"] != row["sha256"] for row in plan["code"])
            or any(artifact(PRIOR / row["path"])["sha256"] != row["sha256"] for row in plan["dependencies_016"])):
        raise ValueError("frozen_code_or_assignment_changed")


def fit_crops(packet, before, plan):
    roi = packet["vertices_world"][np.isin(packet["source_ids"], packet["F_source_ids"])]
    config = plan["crop"]
    projected = []
    for row in before:
        camera = row["camera"]
        p = roi @ np.asarray(camera["world_to_image_affine_2_by_3"]).T + camera["world_to_image_offset"]
        projected.append((row["role"], p.min(axis=0), p.max(axis=0)))
    side = int(min(640, max([config["minimum_side_pixels"]] +
        [int(np.ceil(np.max(hi - lo))) + 2 * config["padding_pixels"] for _, lo, hi in projected])))
    crops = {}
    for role, lo, hi in projected:
        x, y = np.clip(np.floor((lo + hi - side) / 2), 0, 640 - side).astype(int).tolist()
        crops[role] = [x, y, x + side, y + side]
    return crops


def prepare(plan):
    start = time.perf_counter()
    copies = {}
    for key, record in plan["public_010_input"].items():
        original = verify_old(TEN, record["path"], record)
        target = SHARED / (key + original.suffix)
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as out, original.open("rb") as src:
            shutil.copyfileobj(src, out)
        published = artifact(target)
        if published["sha256"] != record["sha256"]:
            raise ValueError("copy_of_registered_public_input_changed")
        copies[key] = published
    task = read(require(copies["task"]))
    spec = read(require(copies["spec"]))
    packet = arrays(require(copies["public_packet"]))
    initial = arrays(require(copies["original_readback"]))
    if (task["observation_points"] != 384 or task["editable_points"] != 220
            or len(packet["F_source_ids"]) != 384 or len(packet["I_ids"]) != 220
            or task["ell"] != spec["ell"] or any(not exact(initial[k], packet[k]) for k in READBACK_KEYS)):
        raise ValueError("wrong_historical_geometry_or_domain")
    fitted_images = {}
    for column in ("current", "reference"):
        fitted_images[column] = []
        for role in FIT_ROLES:
            key = f"{column}_{role}"
            declared = next(item for item in task["images"] if item["role"] == key)
            frame = dict(role=role, camera=declared["camera"], image=copies[key])
            if declared["sha256"] != frame["image"]["sha256"] or raw_pixels(frame["image"]).shape != (640, 640, 3):
                raise ValueError("wrong_archived_fit_RGB")
            fitted_images[column].append(frame)
    before, reference = fitted_images["current"], fitted_images["reference"]
    views = [row["camera"]["specification"] for row in before]
    if views != spec["render_views"] or any(a["camera"] != b["camera"] for a, b in zip(before, reference, strict=True)):
        raise ValueError("historical_fit_camera_match_failed")
    camera = dict(plan["full_face_camera"])
    direction = np.asarray(camera.pop("camera_back_direction"))
    boss = camera.pop("distance")
    verts = packet["vertices_world"]
    target = .5 * (verts.max(axis=0) + verts.min(axis=0))
    location = target + boss * direction / np.linalg.norm(direction)
    camera.update(location=location.tolist(), target=target.tolist())
    ref = fresh(SHARED / "INPUT.json", dict(copies, before=before, reference=reference, views=[*views, camera],
        crop=fit_crops(packet, before, plan)))
    fresh(PRIVATE / "PREPARED.json", dict(wall_s=time.perf_counter() - start, shared=ref))
    return ref


def execute(plan, assignment, shared):
    check_plan(plan)
    extra, records = {}, {}
    for method in assignment["run_order"]:
        with measure(extra, "route_intake_and_receipt"):
            output = PRIVATE / "routes" / assignment["opaque_run_dir"][method]
            output.mkdir(parents=True, exist_ok=False)
            settings = fresh(output / "route.json", dict(route=method, shared=shared))
        result = run_process([str(PYTHON), "-I", "-B", "-X", "utf8", str(HERE / "run_route.py"),
            settings["path"]], output / "worker.log")
        with measure(extra, "route_intake_and_receipt"):
            endpoint = output / "FINAL.json"
            records[method] = dict(worker=result, endpoint=artifact(endpoint) if endpoint.exists() else None)
            fresh(output / "EXECUTION.json", records[method])
    complete = all(row["worker"]["returncode"] == 0 and row["endpoint"] is not None for row in records.values())
    fresh(CANDIDATES, dict(cycle_id=CYCLE, complete=complete, candidate_records=records, extra=extra,
        registered_plan=artifact(PLAN), assignment_sha256=plan["assignment_sha256"]))
    print(json.dumps(dict(cycle_id=CYCLE, complete_candidates=sum(row["endpoint"] is not None for row in records.values()))))


if __name__ == "__main__":
    plan, assignment = register()
    shared = prepare(plan)
    execute(plan, assignment, shared)
