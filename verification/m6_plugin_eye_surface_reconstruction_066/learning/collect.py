"""Pin approved references and run the read-only Blender surface extraction."""

import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import shutil
import subprocess
from time import perf_counter_ns


HERE = Path(__file__).resolve().parent
RUNS = Path("D:/HumanEye/runs")
ROOT = RUNS / "M6-PLUGIN-EYE-SURFACE-RECONSTRUCTION-066/learning"
BLENDER = Path("D:/Tools/blender5.2/blender.exe")
CHIPOW = Path("D:/codex data/2026-10-02/fps-blender-models/Chipow/outputs/Chipow_Appearance.blend")
CHIPOW_HASH = "52c11defc6892f339a691cfdede924455e813f2fb414d4092758a50e35462f2d"


def pin(path):
    path = Path(path).resolve(strict=True)
    with path.open("rb") as stream:
        return {"path": str(path), "sha256": file_digest(stream, "sha256").hexdigest(), "bytes": path.stat().st_size}


def dump(path, value):
    with path.open("x", encoding="utf8", newline="\n") as f:
        json.dump(value, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write("\n")


def read(path):
    return json.loads(path.read_bytes())


def eye(name, inner, outer, center):
    return {"id":name, "inner_canthus":inner, "outer_canthus":outer, "center":center}


def templates():
    path019 = RUNS / "M6-PLUGIN-EYE-FIRST-REPLY-019/fixtures"
    path018 = RUNS / "M6-PLUGIN-EYE-CAUSE-018/fixtures"
    records = {
        "richie": (path019 / "richie/public_002/PUBLIC.json", "0a36498c95", [
            eye("screen_left", (286,315),(209,304),(245,334)),
            eye("screen_right",(358,315),(423,301),(397,331))]),
        "yunhex": (path019 / "yunhex/run_003/public/PUBLIC.json", "w731d6830", [
            eye("screen_left",(272,302),(202,285),(233,318)),
            eye("screen_right",(333,303),(402,284),(372,319))]),
        "yanyite": (path018 / "yanyite/public/PUBLIC.json", "p043ea1f0bbf2", [
            eye("screen_left",(284,322),(207,314),(239,337)),
            eye("screen_right",(375,325),(456,313),(423,342))]),
    }
    for name, (manifest, ident, eyes) in records.items():
        slot = next(slot for slot in read(manifest)["slots"] if slot["id"] == ident)
        image = slot.get("reference_image")
        if name == "yunhex":
            image = pin(path019 / "yunhex/run_002/read_reference/front.png")
        yield {"id":name, "subject":slot["reference_subject_name"], "source":slot["reference_blend"],
               "source_manifest":pin(manifest), "registration_image":image, "camera":slot["views"]["front"],
               "background_pose":"approved reference at actual saved frame",
               "group":"football character production", "training_only":True, "eyes":eyes}


def runs(job, leaf):
    leaf.mkdir(parents=True, exist_ok=False)
    source = Path(job["source"]["path"])
    original = pin(source)
    if original["sha256"] != job["source"]["sha256"]:
        raise ValueError("Archive bytes differ")
    copy = leaf / "input.blend"
    shutil.copyfile(source, copy)
    dump(leaf / "JOB.json", {**job, "only_open": pin(copy)})
    env = dict(os.environ)
    env["OMP_NUM_THREADS"] = "1"
    env["BLENDER_USER_RESOURCES"]=str(leaf / "profile")
    arguments = [str(BLENDER), "-t", "2", "-b", "--factory-startup", "--disable-autoexec",
                 str(copy),"--python-exit-code","1","--python", str(HERE/"capture_surface.py"),"--",str(leaf/"JOB.json")]
    before = perf_counter_ns()
    with (leaf/"BLENDER_STDOUT.txt").open("xb") as stdout, (leaf/"BLENDER_STDERR.txt").open("xb") as stderr:
        with subprocess.Popen(arguments, cwd=leaf, env=env, stdin=subprocess.DEVNULL, stdout=stdout,
                              stderr=stderr, creationflags=subprocess.CREATE_NO_WINDOW) as child:
            dump(leaf/"SPAWN.json", {"pid":child.pid, "argv":arguments, "at_ns":before})
            try:
                exit_code=child.wait(timeout=65)
            except subprocess.TimeoutExpired:
                child.kill()
                exit_code=child.wait(timeout=6)
    dump(leaf / "PROCESS.json", {"exit":exit_code, "pid":child.pid, "wall_ns":perf_counter_ns()-before,
                                 "original_unchanged":original == pin(source),
                                 "copy_unchanged":pin(copy)["sha256"] == original["sha256"]})
    if exit_code:
        raise RuntimeError(f"Blender returned {exit_code} at {leaf}")


def new_holdout():
    original = pin(CHIPOW)
    if original["sha256"] != CHIPOW_HASH:
        raise ValueError("Unexpected source version")
    return {"id":"chipow", "source":original,
            "artist_archive":pin(CHIPOW.parents[1]/"处理记录.md"),
            "training_only":False, "group":"football character production",
            "validation":"unused character but same art pipeline; archived as approved static shape",
            "background_pose":"original saved static reference; no rig or blink in published source"}


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=["train","survey","holdout"])
    parser.add_argument("--train-generation", default="train_001")
    parser.add_argument("--only", nargs="+", choices=["richie","yunhex","yanyite"])
    opts=parser.parse_args()
    if opts.phase == "train":
        base=ROOT/opts.train_generation
        base.mkdir(parents=True, exist_ok=False)
        jobs=list(templates())
        dump(base / "FROZEN_SOURCES.json", {"intake":jobs, "holdout_excluded_from_fit":new_holdout(),
             "not_in_training":["Fengchi (either eye)", "Sumner/Popovic Face (any variant)",
                                "Chipow (either eye)", "all artificial damage or previous edits"]})
        for job in jobs:
            if opts.only is None or job["id"] in opts.only:
                runs(job, base/job["id"])
    if opts.phase == "survey":
        runs({**new_holdout(), "survey":True}, ROOT/"holdout_survey_001")
    if opts.phase == "holdout":
        survey = ROOT/"holdout_survey_001"
        model = ROOT/"fit_001/MODEL.json"
        runs({**new_holdout(), **read(survey / "SURVEY.json"), "model_prefrozen":pin(model),
              "registration_image":pin(survey / "FRONT.png"),
              "eyes":read(ROOT/"HOLDOUT_EYES.json")}, ROOT/"holdout_001")
