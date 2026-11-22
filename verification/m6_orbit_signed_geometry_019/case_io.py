"""Bind only the previously published starting workpiece and two v22 before frames."""
import hashlib
import json
from pathlib import Path
import shutil
import sys
import time

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
PRIVATE=HERE/"private"
OLD=ROOT/"m6_orbit_workflow_018"
CYCLE="M6-ORBIT-SIGNED-GEOMETRY-019"
BASE="c9b9b920a8af845ab0811bc23f4d89e7ca71edb9"
CONTRACT="c74fe76f91eb4eb96dea610fc6c48a02fedbe67e"
SOURCE_SHA="92070bdc4af299a0623929c5b2e3d0f42788d9c6ccf8094c3d66205cfb812924"
MOTION_CAP=.004118374491091161
ROLES=("front","angled")
sys.path.insert(1,str(ROOT/"m6_local_reference_016"))
from common import PYTHON
import numpy as np


def artifact(path):
    p=Path(path).resolve(strict=True)
    raw=p.read_bytes()
    return dict(path=str(p),bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())


def read(path):
    return json.loads(Path(path).read_bytes())


def fresh(path,value):
    path=Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("x",encoding="utf8",newline="\n") as stream:
        json.dump(value,stream,indent=2,ensure_ascii=False,allow_nan=False)
        stream.write("\n")
    return artifact(path)


def arr(path):
    with np.load(path,allow_pickle=False) as data:
        return {key:data[key] for key in data.files}


def check(ref):
    p=Path(ref["path"])
    if artifact(p)!=ref:
        raise ValueError("bound_asset_identity_changed")
    return p


def copy_checked(ref,destination):
    p=check(ref)
    if not p.resolve().is_relative_to(OLD/"private") or not destination.resolve().is_relative_to(PRIVATE):
        raise ValueError("expected_018_read_only_source_and_019_output")
    destination.parent.mkdir(parents=True,exist_ok=True)
    with p.open("rb") as src,destination.open("xb") as out:
        shutil.copyfileobj(src,out)
    received=artifact(destination)
    if any(ref[key]!=received[key] for key in ("bytes","sha256")):
        raise ValueError("bound_source_copy_differed")
    return received


def bind():
    step=time.perf_counter()
    data=read(OLD/"private/shared/BUNDLE.json")
    work=PRIVATE/"bound"
    if data["initial"]["sha256"]!=SOURCE_SHA or data["approved_source"]["sha256"]!=SOURCE_SHA:
        raise ValueError("expected_the_registered_v22_original")
    check(data["initial"])
    check(data["approved_source"])
    images=[]
    before=read(OLD/"private/public_initial/VIEWS.json")
    for role in ROLES:
        row=next(row for row in before if row["role"]==role)
        images.append(dict(role=role,camera=row["camera"],image=copy_checked(row["image"],work/(role+".png"))))
    packet=copy_checked(data["packet"],work/"input.npz")
    p=arr(check(packet))
    if len(p["I_ids"])!=170 or len(p["source_ids"])!=28318:
        raise ValueError("registered_initial_mesh_or_domain_changed")
    return fresh(PRIVATE/"BOUND.json",dict(cycle_id=CYCLE,source=data["approved_source"],
        prior_initial_model=data["initial"],packet=packet,starting_scene=data["scene"],
        object_name=data["object_name"],before=images,editable_count=170,
        old_forward_draft_receipt_identity=artifact(OLD/"private/NUMERIC_PREFLIGHT.json"),
        old_draft_scope="Prior 018 evidence is retained. No prior candidate coordinates opened.",
        binding_wall_s=time.perf_counter()-step))
