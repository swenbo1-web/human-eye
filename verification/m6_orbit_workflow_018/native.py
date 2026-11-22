"""Isolated source binding and factory-background Blender operations."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
PRIVATE = HERE / "private"
SOURCE = Path(json.loads((PRIVATE/"SOURCE_BINDING.json").read_bytes())["path"])
SOURCE_SHA = "92070bdc4af299a0623929c5b2e3d0f42788d9c6ccf8094c3d66205cfb812924"
CYCLE = "M6-ORBIT-WORKFLOW-018"
BASE = "7cd3554c6cd2ca580d722b6b88b1098691767190"
PLAN_COMMIT = "98a0fa8725e9e3aff93a1c69ed02567072a9cd71"
PRIOR = HERE.parent / "m6_local_reference_016"
sys.path.insert(1, str(PRIOR))
from common import BLENDER, PYTHON
from fast_png import read_png_rgb
from png_neutral import neutral_png
import numpy as np


def artifact(path):
    path = Path(path).resolve(strict=True)
    raw = path.read_bytes()
    return dict(path=str(path), bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())


def read(path):
    return json.loads(Path(path).read_bytes())


def write(path, record, *, replace=False):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    save = path.with_name(path.name + ".next") if replace else path
    with save.open("x", encoding="utf8", newline="\n") as handle:
        json.dump(record, handle, ensure_ascii=False, indent=2, allow_nan=False)
        handle.write("\n")
    if replace:
        save.replace(path)
    return artifact(path)


def arrays(path):
    with np.load(path, allow_pickle=False) as data:
        return {key:data[key] for key in data.files}


def equal(first, second):
    return first.dtype==second.dtype and first.shape==second.shape and first.tobytes()==second.tobytes()


def save_arrays(path, **values):
    with Path(path).open("xb") as handle:
        np.savez_compressed(handle, **values)
    return artifact(path)


def worker(operation, blend, directory, **kwargs):
    blend = Path(blend).resolve(strict=True)
    directory = Path(directory).resolve()
    if not directory.is_relative_to(PRIVATE):
        raise ValueError("background_run_must_be_owned")
    initial = artifact(blend)
    if (not blend.is_relative_to(PRIVATE)
            and (blend != SOURCE.resolve() or initial["sha256"]!=SOURCE_SHA or operation not in ("survey","render"))):
        raise ValueError("operation_on_unapproved_input")
    directory.mkdir(parents=True, exist_ok=False)
    job = write(directory/"job.json", dict(operation=operation, current_blend=str(blend),
        expected_input_sha256=initial["sha256"], receipt_path=str(directory/"receipt.json"), **kwargs))
    command=[str(BLENDER),"--factory-startup","--disable-autoexec","--background","--threads","1",str(blend),
             "--python-exit-code","23","--python",str(HERE/"blender_step.py"),"--","--job",job["path"]]
    with (directory/"process.log").open("xb") as log:
        epoch,start=time.time(),time.perf_counter()
        result=subprocess.run(command,cwd=HERE,stdout=log,stderr=subprocess.STDOUT,timeout=180,check=False)
        wall=time.perf_counter()-start
    write(directory/"PROCESS.json",dict(wall_s=wall,launch_epoch=epoch,returncode=result.returncode,command=command))
    if result.returncode or artifact(blend)!=initial:
        raise RuntimeError("background_operation_incomplete")
    receipt=read(directory/"receipt.json")
    if receipt["initial"]!=initial:
        raise ValueError("background_operation_input_mismatch")
    return receipt


def render_views(blend, output, views):
    result = worker("render",blend,output,output_dir=str(output/"raw"),views=views)
    (output/"images").mkdir()
    rows=[]
    for row in result["views"]:
        ref=row["image"]
        path=Path(ref["path"])
        if artifact(path)!=ref:
            raise ValueError("render_receipt_image_fingerprint_changed")
        raw=path.read_bytes()
        cleaned=neutral_png(raw)
        if not equal(read_png_rgb(raw), read_png_rgb(cleaned)):
            raise ValueError("metadata_filter_changed_real_render")
        destination=output/"images"/(row["role"]+".png")
        destination.write_bytes(cleaned)
        rows.append(dict(role=row["role"],path=str(destination),image=artifact(destination),camera=row["camera"]))
    return rows


def discover():
    folder=PRIVATE/"acquisition"
    baseline=worker("survey",SOURCE,folder,output_npz=str(folder/"full.npz"),scene=str(folder/"scene.json"))
    print(json.dumps({key:baseline[key] for key in ("object","objects","active_camera","assets","materials","custom_normals")},
        ensure_ascii=False))


if __name__=="__main__":
    discover()
