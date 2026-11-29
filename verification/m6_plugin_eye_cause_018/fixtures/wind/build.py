"""Freeze, save and reopen the exact Wind development family without any model."""
from __future__ import annotations

import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import secrets
import subprocess
from time import perf_counter_ns

import numpy as np
from PIL import Image

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-CAUSE-018/fixtures/wind")
PREVIOUS = ROOT.parents[2] / "M6-PLUGIN-SCENE-FIND-LOCAL-PULL-017/wind/fixture/PUBLIC.json"
ORIGINAL = Path("D:/codex data/2026-09-22/fps-blender-models/outputs/character_orbit_seam_v21.blend1")
ORIGINAL_HASH = "7a2fd095bd746be978e8265841090a0f3c107023e8f1b03b1fcccf14d5f1f1fb"
NEUTRAL_HASH = "0cd714cd972ad89ea56d2d66cdba15f9f0802d943bc01185d7dd93dceab3b7a3"
BLENDER = Path("D:/Tools/blender5.2/blender.exe")
NATIVE = Path(__file__).with_name("wind018_native.py")
WIDTH = 512
KINDS = ("approved", "geometry", "normals", "lighting", "mixed", "hidden")


def pin(path):
    p = Path(path).resolve(strict=True)
    with p.open("rb") as f:
        digest = file_digest(f, "sha256").hexdigest()
    return {"path": str(p), "sha256": digest, "bytes": p.stat().st_size}


def read(path):
    return json.loads(Path(path).read_bytes())


def save(path, data):
    with path.open("x", encoding="utf8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write("\n")
    return pin(path)


def native(folder, request):
    folder.mkdir(parents=True, exist_ok=False)
    profile = folder / "profile"
    profile.mkdir()
    start = perf_counter_ns()
    job = folder / "REQUEST.json"
    save(job, request)
    command = [str(BLENDER), "--background", "--factory-startup", "--disable-autoexec", "--threads", "2",
               request["asset"]["path"], "--python-exit-code", "1", "--python", str(NATIVE), "--", str(job)]
    env = {key: value for key, value in os.environ.items()
           if not key.upper().startswith(("BLENDER_", "BLENDERMCP_", "PYTHON"))}
    env.update({k: str(profile) for k in ("BLENDER_USER_CONFIG", "BLENDER_USER_SCRIPTS", "BLENDER_USER_DATAFILES",
                                          "BLENDER_USER_EXTENSIONS", "TEMP", "TMP")})
    with (folder / "BLENDER.log").open("xb") as log:
        proc = subprocess.Popen(command, cwd=folder, env=env, stdout=log, stderr=subprocess.STDOUT,
                                creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            ret = proc.wait(timeout=120)
        except subprocess.TimeoutExpired:
            proc.kill()
            ret = proc.wait(timeout=10)
    save(folder / "PROCESS.json", {"argv": command, "pid": proc.pid, "exit_code": ret,
                                   "wall_ns": perf_counter_ns()-start, "log": pin(folder/"BLENDER.log")})
    if ret or not (folder / "RESULT.json").is_file():
        raise ValueError("Wind Blender process failed: "+str(folder))
    out = read(folder / "RESULT.json")
    if out["pid"] != proc.pid or out["source"] != request["asset"] or pin(out["source"]["path"]) != out["source"]:
        raise ValueError("Wind Blender process or source identity mismatch")
    return out


def freeze(folder):
    a = pin(ORIGINAL)
    current = read(PREVIOUS)["current_blend"]
    if a["sha256"] != ORIGINAL_HASH or current["sha256"] != NEUTRAL_HASH or current != pin(current["path"]):
        raise ValueError("Wrong archived original or prior verified neutral source")
    center = (-.49, 1.4205, 1.505)
    studio = {"center": center, "scale": .112, "width": WIDTH,
              "views": [{"name": "Camera 01", "degrees": 0.}, {"name": "Camera 02", "degrees": 25.}],
              "lights": [{"location": [center[0]+x, center[1]+y, center[2]+z], "energy": watts, "size": size}
                         for x, y, z, watts, size in ((.52,-.34,.53,18.,.50),(.42,.46,.16,9.,.58),(.02,0.,.55,7.,.38))]}
    settings = {"studio": studio, "surface": {"center_yz": [1.4357443, 1.4958222], "radii_yz": [.008,.007],
                                               "min_x": -.493, "depth_m": .0011},
                "angle_deg": 34., "alternate_energy": 5., "cover_xyz": [-.442,1.4357443,1.4958222]}
    ids = {kind: "w"+secrets.token_hex(5) for kind in KINDS}
    rows = {}
    for kind, role in ids.items():
        rows[kind] = {"asset": current, "phase": "prepare", **settings,
                      "geometry": kind in ("geometry", "mixed", "hidden"), "shading": kind in ("normals", "mixed"),
                      "lighting": kind == "lighting", "cover": kind == "hidden",
                      "destination": str(ROOT / "public" / folder.name / role / "current.blend")}
    return {"source": a, "verified_017_neutral": pin(PREVIOUS), "sources": [pin(Path(__file__)), pin(NATIVE)],
            "ids": ids, "cases": rows,
            "historical_cause": "unresolved_one_appearance_without_an_independent_cause_label"}


def evaluate(packets):
    proof = {}
    with np.load(packets["approved"]["native"]["path"], allow_pickle=False) as ref:
        for role, row in packets.items():
            with np.load(row["native"]["path"], allow_pickle=False) as curr:
                local = np.linalg.norm((curr["world"]-ref["world"]).astype(np.float64),axis=1)
                layout_unchanged = np.array_equal(curr["triangles"], ref["triangles"])
                proof[role] = {"topology_equal": layout_unchanged, "changed_vertices": int((local>0).sum()),
                               "max_displacement_m": float(local.max()),
                               "changed_explicit_corner_values": int((curr["custom_raw"]!=ref["custom_raw"]).any(axis=1).sum()),
                               "changed_evaluated_corner_values": int((curr["evaluated_shading"]!=ref["evaluated_shading"]).any(axis=1).sum()),
                               "light_equal": row["lights"]==packets["approved"]["lights"],
                               "cover_present": row["cover_present"]}
    start = Image.open(packets["approved"]["current_image"]["path"]).convert("RGB")
    section = (278, 257, 370, 346)
    base = np.asarray(start.crop(section),dtype=np.int16)
    for role, row in packets.items():
        with Image.open(row["current_image"]["path"]) as source:
            curr = np.asarray(source.convert("RGB").crop(section),dtype=np.int16)
        diff = np.abs(curr-base).max(axis=2)
        proof[role]["visible_crop_delta_at_least_3"] = int((diff>=3).sum())
    with Image.open(packets["mixed"]["current_image"]["path"]) as mixed:
        both = np.asarray(mixed.convert("RGB").crop(section),dtype=np.int16)
    for role in ("geometry", "normals"):
        with Image.open(packets[role]["current_image"]["path"]) as single:
            diff = np.abs(np.asarray(single.convert("RGB").crop(section),dtype=np.int16)-both).max(axis=2)
        proof["mixed"][f"visible_delta_vs_{role}_at_least_3"] = int((diff>=3).sum())
    return proof


def main(generation):
    folder = ROOT / generation
    folder.mkdir(parents=True, exist_ok=False)
    began = perf_counter_ns()
    cfg = freeze(folder)
    locked = save(folder / "FREEZE.json", cfg)
    built, readbacks = {}, {}
    for label, job in cfg["cases"].items():
        key = cfg["ids"][label]
        authored = native(folder / "author" / key, job)
        destination = folder / "reopen" / key
        reopened = native(destination, {"asset": authored["published_copy"], "phase": "audit", "render": True})
        if reopened["pid"] == authored["pid"]:
            raise ValueError("Wind did not independently reopen")
        built[label], readbacks[label] = authored, reopened
    reference = built["approved"]["published_copy"]
    directions = readbacks["approved"]["cameras"]
    points = [[round(x*WIDTH/720), round(y*WIDTH/720)] for y in (398,409,419,430,441)
                                                                for x in (439,448,458,467,476)]
    public = {"family": "wind_development", "purpose": "development_only", "states": [
        {"id": cfg["ids"][role], "current_blend": built[role]["published_copy"], "reference_blend": reference,
         "subject_name": "Character", "reference_subject_name": "Character", "camera": directions["front"],
         "cameras": directions, "pixels": points} for role in KINDS]}
    props = evaluate(readbacks)
    cleanup = all(pin(job["destination"]) == built[role]["published_copy"] for role, job in cfg["cases"].items())
    report = {"status": "captured", "recipe": locked, "snapshots": readbacks, "properties": props,
              "approval_reference": reference, "no_source_change": pin(ORIGINAL) == cfg["source"] and cleanup,
              "wall_ns": perf_counter_ns()-began, "formal_model_eligible": False}
    save(folder / "RESULT.json", report)
    save(folder / "PUBLIC.json", public)
    print(str(folder / "RESULT.json"), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--generation", default="generation_001")
    main(parser.parse_args().generation)
