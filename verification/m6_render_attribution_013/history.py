"""Bind the 012 archive and its actual saved-file history without editing it."""

import hashlib
import json
from pathlib import Path
import struct
import subprocess


ROOT = Path(__file__).resolve().parents[2]
PRIOR = ROOT / "verification" / "m6_local_repair_pair_012"
REVISION = "84ee794020a756f142db2927918be50d28abaeda"
CYCLE = "M6-LOCAL-REPAIR-PAIR-012"
MANIFEST_SHA = "218b116ee1385591afc3dad19458bcf2dfb623911eb3fa2ba8de3716420431c7"
STATE_FIELDS = ("blend", "readback", "scene", "receipt")
CAMERA_FIELDS = ("specification", "camera_matrix_world", "world_to_image_affine_2_by_3",
                 "world_to_image_offset", "pixel_convention")
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def _identity(path):
    path = path.resolve(strict=True)
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    return dict(path=str(path), bytes=path.stat().st_size, sha256=digest)


def _json(identity):
    return json.loads(Path(identity["path"]).read_bytes())


def _git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, check=True, capture_output=True).stdout


def _inventory():
    manifest = _identity(PRIOR / "MANIFEST.json")
    data = _json(manifest)
    members = data["files"]
    if (manifest["sha256"] != MANIFEST_SHA or data["cycle_id"] != CYCLE
            or data["file_count"] != len(members) or len(members) != 171
            or data["bytes"] != sum(row["bytes"] for row in members) or data["bytes"] != 10_092_768):
        raise ValueError("012_manifest_identity_or_denominator_changed")
    files = {}
    for wanted in members:
        path = (PRIOR / wanted["path"]).resolve(strict=True)
        if (not path.is_relative_to(PRIOR) or path in files
                or path.relative_to(PRIOR).as_posix() != wanted["path"]):
            raise ValueError("invalid_or_duplicate_012_manifest_member")
        actual = _identity(path)
        if any(actual[key] != wanted[key] for key in ("bytes", "sha256")):
            raise ValueError(f"012_manifest_member_changed: {wanted['path']}")
        files[path] = actual
    seen = {path.resolve() for path in PRIOR.rglob("*")
            if path.is_file() and path.name not in {"MANIFEST.json", "HANDOFF.json"}}
    if seen != set(files):
        raise ValueError("012_manifest_inventory_changed")
    return manifest, files


def _git_inventory():
    _git("merge-base", "--is-ancestor", REVISION, "HEAD")
    subdirectory = PRIOR.relative_to(ROOT).as_posix()
    tree = _git("ls-tree", "-rz", "--full-tree", REVISION, "--", subdirectory)
    object_format = _git("rev-parse", "--show-object-format").decode().strip()
    paths = {}
    for item in filter(None, tree.split(b"\0")):
        metadata, encoded_path = item.split(b"\t", 1)
        _, kind, blob = metadata.split()
        path = encoded_path.decode()
        body = (ROOT / path).read_bytes()
        git_blob = hashlib.new(object_format, b"blob %d\0" % len(body) + body).hexdigest()
        if kind != b"blob" or git_blob != blob.decode():
            raise ValueError(f"012_Git_blob_changed: {path}")
        paths[path] = git_blob
    if not paths or f"{subdirectory}/MANIFEST.json" not in paths:
        raise ValueError("012_Git_inventory_unavailable")
    if _git("diff", "--name-only", "-z", REVISION, "--", subdirectory):
        raise ValueError("012_Git_paths_changed")
    return dict(revision=REVISION, object_format=object_format, blob_count=len(paths), blobs=paths)


def _worker(record, script_name, bound, file_ref):
    evidence = {key: bound(record[key]) for key in ("receipt", "run", "job", "worker", "monitor")}
    receipt, run, job, process = (_json(evidence[key]) for key in ("receipt", "run", "job", "monitor"))
    script = file_ref(script_name)
    helper = file_ref("blender_common.py")
    execution = receipt["execution"]
    if (process != run["process"] or process != record["process"]
            or process["status"] != "completed" or process["returncode"] != 0
            or Path(run["receipt_path"]).resolve() != Path(evidence["receipt"]["path"])
            or run["receipt"] != receipt or bound(run["job"]) != evidence["job"]
            or Path(job["receipt_path"]).resolve() != Path(evidence["receipt"]["path"])
            or bound(run["script"]) != script or bound(execution["script"]) != script
            or bound(execution["shared_helper"]) != helper
            or evidence["worker"]["sha256"] != script["sha256"]):
        raise ValueError(f"012_worker_evidence_changed: {evidence['job']['path']}")
    exe = execution["Blender_binary"]
    command = [exe, "--factory-startup", "--disable-autoexec", "--background", "--threads", "1",
               job["current_blend"], "--python-exit-code", "23", "--python", script["path"],
               "--", "--job", evidence["job"]["path"]]
    if execution["thread_limit"] != 1 or process["command"] != command:
        raise ValueError(f"012_Blender_command_changed: {evidence['job']['path']}")
    evidence.update(script=script, shared_helper=helper, blender_binary=exe,
                    blender_version=execution["Blender_version"], thread_limit=1, command=command)
    return evidence, receipt, job


def _critical_png(data):
    if not data.startswith(PNG_SIGNATURE):
        raise ValueError("012_expected_PNG")
    parts = [PNG_SIGNATURE]
    at = len(PNG_SIGNATURE)
    while at < len(data):
        count, tag = struct.unpack_from(">I4s", data, at)
        end = at + count + 12
        if not tag[0] & 32:
            parts.append(data[at:end])
        at = end
        if tag == b"IEND" and at == len(data):
            return b"".join(parts)
    raise ValueError("012_invalid_PNG_chunks")


def check_prior():
    """Verify frozen files and return absolute historical descriptors for 013."""
    manifest, files = _inventory()
    git = _git_inventory()

    def file_ref(name):
        return files[(PRIOR / name).resolve()]

    def bound(descriptor):
        actual = file_ref(descriptor["path"])
        if any(descriptor[key] != actual[key] for key in ("bytes", "sha256")):
            raise ValueError(f"012_historical_reference_changed: {descriptor['path']}")
        return actual

    records = {key: file_ref(name) for key, name in (
        ("seal", "SEALED_PAIR.json"), ("plan", "PLAN.json"), ("frame_freeze", "FRAME_FREEZE.json"),
        ("assessment", "ASSESSMENT.json"), ("delivery", "DELIVERY.json"),
        ("prepared", "PREPARED.json"), ("truth_preparation", "private/truth/PREPARATION.json"),
        ("inherited_workers", "WORKER_SOURCES.json"))}
    seal, prepared, truth, frame, assessment, delivery = (_json(records[key]) for key in (
        "seal", "prepared", "truth_preparation", "frame_freeze", "assessment", "delivery"))
    views = frame["views"]
    public_packet, spec = bound(seal["public_packet"]), bound(seal["spec"])
    normal_descriptor = bound(seal["private_truth_descriptor"])
    initial, a, b = seal["sources"]["initial"], seal["candidates"]["A"], seal["candidates"]["B"]
    if (seal["cycle_id"] != CYCLE or seal["status"] != "sealed" or delivery["status"] != "pass"
            or delivery["fixed_pair_denominator"] != 1 or bound(delivery["seal"]) != records["seal"]
            or bound(delivery["assessment"]) != records["assessment"] or bound(assessment["seal"]) != records["seal"]
            or bound(seal["plan"]) != records["plan"] or bound(prepared["frame_receipt"]) != records["frame_freeze"]
            or bound(frame["plan"]) != records["plan"] or len(views) != 2
            or prepared["frame"] != seal["public_frame"] or views != seal["public_frame"]["views"]
            or bound(prepared["packet"]) != public_packet or bound(prepared["spec"]) != spec
            or bound(prepared["private_truth_descriptor"]) != normal_descriptor
            or prepared["initial"] != initial or truth["initial_read"] != initial
            or _json(normal_descriptor) != {key: truth["clean_read"][key] for key in STATE_FIELDS}):
        raise ValueError("012_preparation_frame_seal_or_assessment_binding_changed")

    cases = {}
    for key, record in (("normal", truth["clean_read"]), ("initial", initial), ("AA", a), ("BB", b)):
        state = {field: bound(record[field]) for field in STATE_FIELDS}
        proof, receipt, job = _worker(record, "blender_read.py", bound, file_ref)
        if (receipt["status"] != "read_actual_saved_blend" or receipt["object_name"] != "surface"
                or receipt["input_unchanged"] is not True or receipt["writer_arrays_or_receipts_read"] is not False
                or job["current_blend"] != state["blend"]["path"]
                or job["expected_input_sha256"] != state["blend"]["sha256"]
                or bound(receipt["input_blend"]) != state["blend"]
                or bound(receipt["readback_npz"]) != state["readback"]
                or bound(receipt["scene_signature_json"]) != state["scene"]):
            raise ValueError(f"012_independent_readback_identity_changed: {key}")
        scene = _json(state["scene"])
        if any(scene[k] != v for k, v in receipt["scene_fingerprints"].items()):
            raise ValueError(f"012_reader_scene_fingerprints_changed: {key}")
        cases[key] = dict(state, independent_reader=proof)

    references = seal["sources"]["reference"]
    endpoint_images = {"AA": a["rendered"]["views"], "BB": b["rendered"]["views"]}
    render_sets = {"normal": truth["clean_reference"], "initial": truth["initial_render"],
                   "AA": a["rendered"], "BB": b["rendered"]}
    if (prepared["reference"] != references or references != render_sets["normal"]["views"]
            or prepared["baseline"] != render_sets["initial"]["views"]
            or prepared["baseline"] != seal["sources"]["initial_images"]):
        raise ValueError("012_reference_or_initial_views_disagree")
    render_evidence = {}
    for key, rendered in render_sets.items():
        record = rendered["render"]
        proof, receipt, job = _worker(record, "blender_render.py", bound, file_ref)
        blend = cases[key]["blend"]
        if (receipt["status"] != "rendered_actual_saved_full_character" or job["object_name"] != "surface"
                or job["views"] != views or bound(record["blend"]) != blend
                or bound(receipt["current_blend"]) != blend or bound(receipt["source_original"]) != blend
                or receipt["scene_changes_saved"] is not False
                or receipt["geometry_scale"] != 1.0 or receipt["displacement_scale"] != 1.0
                or len(rendered["views"]) != 2 or len(receipt["views"]) != 2 or len(record["views"]) != 2):
            raise ValueError(f"012_render_job_binding_changed: {key}")
        originals = []
        for view, raw, saved, row, reference in zip(
                views, receipt["views"], record["views"], rendered["views"], references, strict=True):
            camera = {k: raw[k] for k in CAMERA_FIELDS}
            raw_png, neutral = bound(raw["image"]), bound(row["image"])
            width, height = view["resolution"]
            if (saved != dict(raw, name=view["name"]) or bound(saved["image"]) != raw_png
                    or camera["specification"] != view or row["role"] != view["name"]
                    or row["camera"] != camera or reference["camera"] != camera
                    or row["samples"] != width * height * 3
                    or _critical_png(Path(raw_png["path"]).read_bytes()) != Path(neutral["path"]).read_bytes()):
                raise ValueError(f"012_render_camera_or_neutral_image_binding_changed: {key}/{view['name']}")
            originals.append(dict(role=row["role"], image=raw_png, camera=camera))
        render_evidence[key] = dict(proof, originals=originals)

    runs = [row["independent_reader"] for row in cases.values()] + list(render_evidence.values())
    runtimes = {(row["blender_binary"], row["blender_version"]) for row in runs}
    if len(runtimes) != 1:
        raise ValueError("012_Blender_runtime_identity_disagrees")
    exe, version = runtimes.pop()
    live_exe = Path(exe)
    renderer = dict(engine="BLENDER_WORKBENCH", version=version, historical_binary_path=exe,
                    historical_binary_sha256=None, current_binary=_identity(live_exe) if live_exe.is_file() else None,
                    script=file_ref("blender_render.py"), shared_helper=file_ref("blender_common.py"),
                    scope="The archived receipts record the executable path and version. The SHA256 is from the current installation.")
    return dict(records, cases=cases, references=references, endpoint_images=endpoint_images,
                views=views, public_packet=public_packet, spec=spec, normal_descriptor=normal_descriptor,
                manifest=manifest, manifest_members=len(files), manifest_bytes=10_092_768,
                git=git, renderer=renderer, render_evidence=render_evidence)
