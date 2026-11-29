"""Create an isolated private fixture generation and launch owned background Blender."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import secrets
import shutil
import subprocess
from time import perf_counter_ns
from zipfile import ZipFile

CYCLE = "M6-PLUGIN-REFERENCE-CONTOUR-011"
ROOT = Path("D:/HumanEye/runs") / CYCLE / "fixtures"
SOURCE = Path("D:/codex data/2026-10-02/fps-blender-models/Yanyite/outputs/Yanyite_Appearance.blend")
ART = Path("D:/Projects/fps/outputs/character-design/Yanyite/Yanyite_Front_v1.png")
REG = SOURCE.parent.parent / "work/reference_optimization_20261103/baseline/render_setup.json"
BLENDER = Path("D:/Tools/blender5.2/blender.exe")
HERE = Path(__file__).resolve().parent
SOURCE_HASH = "614684bb54bcbea6f2494fe704a0f77dd2a607fdba115a391686abdb362b8a7d"
ART_HASH = "5a261d83fee2c4a49dc59f6d1fb1ba5090b91ad301902986d089541d103caba6"


def pin(path):
    path = Path(path).resolve(strict=True)
    with path.open("rb") as stream:
        return {"path": str(path), "bytes": path.stat().st_size, "sha256": hashlib.file_digest(stream, "sha256").hexdigest()}


def read(path):
    return json.loads(Path(path).read_bytes())


def save(path, data):
    with path.open("x", encoding="utf8", newline="\n") as file:
        json.dump(data, file, indent=2, ensure_ascii=False, allow_nan=False)
        file.write("\n")
    return pin(path)


def owned(stage, source, *args):
    folder = stage
    folder.mkdir(exist_ok=False)
    argv = [str(BLENDER), "--factory-startup", "--background", "--disable-autoexec", str(source),
            "--python-exit-code", "8", "--python", str(HERE/"fixture_blender.py"), "--", *map(str,args)]
    began = perf_counter_ns()
    with (folder/"stdout.log").open("xb") as out, (folder/"stderr.log").open("xb") as err:
        status = {"returncode": None, "wait_finished": False}
        try:
            proc = subprocess.Popen(argv, stdout=out, stderr=err, creationflags=subprocess.CREATE_NO_WINDOW)
            status.update(pid=proc.pid)
            try:
                status["returncode"] = proc.wait(timeout=90)
            except subprocess.TimeoutExpired:
                proc.kill()
                status.update(returncode=proc.wait(timeout=5), forced=True)
            status["wait_finished"] = True
        finally:
            save(folder/"RESULT.json", dict(stage=folder.name, argv=argv, elapsed_ns=perf_counter_ns()-began,
                                           stdout=pin(folder/"stdout.log"), stderr=pin(folder/"stderr.log"), **status))
    if status["returncode"] != 0 or status.get("forced"):
        raise RuntimeError(f"Owned Blender failed: {folder}")


def prepare(name):
    source, art = pin(SOURCE), pin(ART)
    assert (source["sha256"], art["sha256"]) == (SOURCE_HASH, ART_HASH)
    root = ROOT/name
    root.mkdir(exist_ok=False)
    public, private = root/"published", root/"private"
    public.mkdir()
    private.mkdir()
    notes = private/"processes"
    notes.mkdir()
    render = read(REG)["views"][0]
    view = {k: render[k] for k in ("target", "offset", "scale", "resolution")}
    rows = [dict(slot="c"+secrets.token_hex(2), clutter=clutter, changed=changed, occlusion=occlusion,
                 arms=arms) for clutter,changed,occlusion,arms in (
        (False,False,False,"AB"), (True,True,False,"BA"),
        (True,False,False,"AB"), (False,True,False,"BA"),
        (False,True,True,None))]
    assert len({r["slot"] for r in rows}) == len(rows)
    spec = dict(side=secrets.choice((-1,1)), y=.143, z=.772, slope=-.51, half_y=.034, half_z=.043, amplitude=.016)
    prior = None
    if name == "gen_002":
        prior = pin(ROOT / "gen_001/private/DESIGN_FREEZE.json")
        original = read(prior["path"])
        rows, spec = original["slots"], original["deformation"]
    plan = save(private/"DESIGN_FREEZE.json", {
        "status": "frozen_before_candidates", "source": source, "design_art": art,
        "camera_registration": pin(REG), "camera": view, "publication": str(public),
        "deformation": spec, "slots": rows,
        "geometry_gate": {"max_edit_m": .027, "out_of_domain_changed": 0, "relative_contour_reduction": .5,
            "min_deviation_coverage": .5, "max_full_body_box_area_fraction": .2,
            "occluded_mu": 1.0, "pose_tolerance_pixels_from_duplicate": True},
        "private_plan": True, "same_frozen_design_prior_attempt": prior,
    })
    copy = private/"input.blend"
    shutil.copyfile(SOURCE, copy)
    assert pin(copy)["sha256"] == SOURCE_HASH
    owned(notes/"build", copy, "build", plan["path"])
    built=read(private/"BUILD.json")
    for i, row in enumerate(rows):
        stage=f"r{i+1}"
        reopen = save(private/(stage+"_REOPEN_SPEC.json"),
                      dict(body=built["source_name"], repeat_reference=i==0))
        owned(notes/stage, public/row["slot"]/"current.blend", "reopen", reopen["path"], private/stage)
    target = public/"reference.png"
    shutil.copyfile(private/"r1/front.png", target)
    assert pin(SOURCE) == source and pin(ART) == art
    result={"status":"reopened", "raw_plan":plan, "slots":len(rows), "reference": pin(target),
            "source_unchanged":True, "original_art_unchanged":True,
            "blender_processes":{d.name:pin(d/"RESULT.json") for d in sorted(notes.iterdir())}}
    print(save(private/"PREPARED.json", result))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("generation", choices=("gen_001", "gen_002"))
    args=parser.parse_args()
    prepare(args.generation)
