"""Measured archive binding and isolated factory-background Blender jobs."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PRIVATE = HERE / "private"
CYCLE = "M6-FINCH-SKIN-ATTRIBUTION-021"
BASE = "5f61ec79c0976edbaae50c7594da91e48f9ddcc6"
CONTRACT = "e9b06e51ac62e43102f088699107aa1a3767b942"

sys.path.insert(1, str(ROOT / "m6_local_reference_016"))
from common import BLENDER, PYTHON
import numpy as np

FILES = dict(
    base="neck_shoulder_fix/FengChi_candidate.blend",
    binding_data="binding_data.npz",
    shoulder_baseline="shoulder_refine/baseline.npz",
    candidate_data="neck_shoulder_fix/candidate_data.npz",
    components="source_components.json",
    pose_source="shoulder_refine_extract.py",
    poses="shoulder_refine/poses.json",
    historical_roi_source="optimize_weights.py",
    fbx_before="neck_shoulder_fix/SKM_Finch_previous.fbx",
    fbx_after="neck_shoulder_fix/SKM_Finch.fbx",
    legacy_fbx_receipt="neck_shoulder_fix/delivery_report.json",
)


def artifact(path):
    path = Path(path).resolve(strict=True)
    raw = path.read_bytes()
    return dict(path=str(path), bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())


def read(path):
    return json.loads(Path(path).read_bytes())


def fresh(path, record):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf8", newline="\n") as out:
        json.dump(record, out, ensure_ascii=False, indent=2, allow_nan=False)
        out.write("\n")
    return artifact(path)


def checked(ref):
    if artifact(ref["path"]) != ref:
        raise ValueError("bound_file_bytes_changed")
    return Path(ref["path"])


def arrays(path):
    with np.load(path, allow_pickle=False) as data:
        return {key:data[key] for key in data.files}


def save_arrays(path, **data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        np.savez_compressed(stream, **data)
    return artifact(path)


def unit(a):
    return a / np.linalg.norm(a)


def match_archive(source, archive):
    p = PRIVATE / "source_v0.blend"
    if p.exists():
        raise FileExistsError("owned_starting_file_already_exists")
    p.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, p)
    full = artifact(p)
    if (full["bytes"], full["sha256"]) != (archive["bytes"], archive["sha256"]):
        raise ValueError("isolated_archive_copy_changed")
    return full


def bind(archive):
    started = time.perf_counter()
    branch = subprocess.check_output(["git","branch","--show-current"], cwd=HERE).decode().strip()
    head = subprocess.check_output(["git","rev-parse","HEAD"], cwd=HERE).decode().strip()
    if (branch, head)!=("codex/m6-model-selection-001", BASE):
        raise ValueError("wrong_worktree_or_implementation_base")
    if archive.name != "fengchi_rig" or not archive.is_dir():
        raise ValueError("use_fixed_archive_directory")
    source = {key:artifact(archive / name) for key,name in FILES.items()}
    expected = read(checked(source["legacy_fbx_receipt"])).get("fbx_sha256")
    if not expected or source["fbx_after"]["sha256"] != expected:
        raise ValueError("historical_post_FBX_not_bound_to_audited_delivery")
    original = match_archive(checked(source["base"]), source["base"])
    return fresh(PRIVATE/"BINDING.json",dict(cycle_id=CYCLE,base=BASE,contract=CONTRACT,archives=source,
        source_copy=original,fbx_role=dict(pre_regression_backup=source["fbx_before"],
            historically_delivered_weight_pass=source["fbx_after"],
            after_hash_matches_delivery_record=True,used_for_candidate_mesh=False),
        binding_wall_s=time.perf_counter()-started))


def run_blender(operation, directory, initial, archives, **parameters):
    directory = directory.resolve()
    if not directory.is_relative_to(PRIVATE) or not checked(initial).is_relative_to(PRIVATE):
        raise ValueError("Blender must operate on its owned copies and paths")
    directory.mkdir(parents=True, exist_ok=False)
    receipt = directory/"RECEIPT.json"
    job = fresh(directory/"JOB.json", dict(operation=operation, current_blend=initial,
        object_name="SKM_Finch",armature_name="root",
        archives={key:archives[key] for key in ("binding_data","shoulder_baseline","candidate_data")},
        output_dir=str(directory),receipt_path=str(receipt),**parameters))
    command = [str(BLENDER),"--factory-startup","--disable-autoexec","--background","--threads","1",
        initial["path"],"--python-exit-code","23","--python",str(HERE/"blender_attribution.py"),
        "--","--job",job["path"]]
    with (directory/"PROCESS.log").open("xb") as log:
        start, epoch = time.perf_counter(), time.time()
        result = subprocess.run(command, cwd=HERE, stdout=log, stderr=subprocess.STDOUT,
                                check=False, timeout=300)
        wall = time.perf_counter()-start
        log_path=Path(log.name)
    process = fresh(directory/"PROCESS.json",dict(operation=operation,wall_s=wall,epoch=epoch,
        returncode=result.returncode,command=command,job=job,log=artifact(log_path)))
    checked(initial)
    if result.returncode or not receipt.exists():
        raise RuntimeError("Blender archive stage did not close; see " + str(directory))
    return read(receipt),process
