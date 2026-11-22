"""Bind the current-only v22 starting evidence."""
import hashlib
import json
from pathlib import Path
import subprocess
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PRIVATE = HERE / "private"
BIND19 = ROOT / "m6_orbit_signed_geometry_019/private/BOUND.json"
MARK19 = ROOT / "m6_orbit_signed_geometry_019/private/PRIMARY_MARKS.json"
BASE = "995ace4ec97d5c7d5047e4e54a11a9a4c760b313"
CONTRACT = "85ca6c33152253f407e6e2c9f778540717271286"
CYCLE = "M6-ORBIT-LAYER-WITNESS-020"
SOURCE_SHA = "92070bdc4af299a0623929c5b2e3d0f42788d9c6ccf8094c3d66205cfb812924"
ROLES = ("front", "angled")


def artifact(path):
    p = Path(path).resolve(strict=True)
    raw = p.read_bytes()
    return dict(path=str(p), bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())


def read(path):
    return json.loads(Path(path).read_bytes())


def verify(ref):
    p = Path(ref["path"])
    if artifact(p) != ref:
        raise ValueError("registered_artifact_identity_changed")
    return p


def fresh(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf8", newline="\n") as out:
        json.dump(data, out, ensure_ascii=False, indent=2, allow_nan=False)
        out.write("\n")
    return artifact(path)


def bind():
    t = time.perf_counter()
    branch = subprocess.check_output(["git", "branch", "--show-current"], cwd=HERE).decode().strip()
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=HERE).decode().strip()
    if (branch, commit) != ("codex/m6-model-selection-001", BASE):
        raise ValueError("wrong_020_worktree")
    old = read(BIND19)
    source, safe_copy, packet = (old[k] for k in ("source", "prior_initial_model", "packet"))
    if source["sha256"] != SOURCE_SHA or safe_copy["sha256"] != SOURCE_SHA:
        raise ValueError("wrong_registered_v22")
    for row in (source, safe_copy, packet):
        verify(row)
    views = old["before"]
    if tuple(view["role"] for view in views) != ROLES:
        raise ValueError("exact_two_fixed_views_required")
    for view in views:
        verify(view["image"])
    prior = read(MARK19)["core"]
    selected = {site: {side: row[side] for side in ("left", "right")}
                for site, row in zip(("A", "B"), prior, strict=True)}
    return fresh(PRIVATE / "BOUND.json", dict(cycle_id=CYCLE, base=BASE, contract=CONTRACT,
        source=source, loaded_safe_v22_identity=safe_copy, current_numeric_packet=packet, before=views,
        prior_neighborhoods=selected, prior_neighborhood_identity=artifact(MARK19),
        previous_base_identity=artifact(BIND19), display_components=dict(main=[4598], thin=[5221, 27638]),
        layers_are_geometric=True, material_alpha_evaluated=False, screen_side="left reference, right target",
        binding_wall_s=time.perf_counter()-t))


if __name__ == "__main__":
    print(bind()["sha256"])
