"""Prepare the 012 held-out fixture with independently sealed private deformation inputs."""

from __future__ import annotations

import argparse
from pathlib import Path
import secrets
import shutil
import sys
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
PRIOR = HERE.parent / "m6_plugin_reference_contour_011"
sys.path.insert(0, str(PRIOR))

from fixture_prepare import ART, ART_HASH, REG, SOURCE, SOURCE_HASH, owned, pin, read, save
import fixture_truth
from fixture_contact_baseline import ledger

CYCLE = "M6-PLUGIN-CONTOUR-EDGE-012"
RAW = Path("D:/HumanEye/runs") / CYCLE
ROOT = RAW / "fixtures"
OLD = RAW.parent / "M6-PLUGIN-REFERENCE-CONTOUR-011/fixtures/gen_002"
REFERENCE_HASH = "a143c349756b9c5970393ffdd8e16d439ca56434e8225b789e00b1e220a5a38c"


def prepare(generation, sealed_design):
    start = perf_counter_ns()
    source, art = pin(SOURCE), pin(ART)
    if (source["sha256"], art["sha256"]) != (SOURCE_HASH, ART_HASH):
        raise ValueError("Configured primary source identity drifted.")
    old_design = read(OLD/"private/DESIGN_FREEZE.json")
    design = read(sealed_design)
    spec = design["deformation"]
    if (spec["side"] not in (-1,1) or not 0 < spec["amplitude"] < .027
            or spec["side"] == old_design["deformation"]["side"]
            or abs(spec["z"]-old_design["deformation"]["z"]) < .012):
        raise ValueError("New single held-out pulse does not differ from 011.")
    render = read(REG)["views"][0]
    camera = {k: render[k] for k in ("target","offset","scale","resolution")}
    if camera != old_design["camera"]:
        raise ValueError("011 primary camera registration drifted.")
    root = ROOT/generation
    root.mkdir(exist_ok=False)
    public, private = root/"published", root/"private"
    public.mkdir()
    private.mkdir()
    processes = private/"processes"
    processes.mkdir()
    frozen = dict(status="frozen_before_candidates", source=source, design_art=art,
                  camera_registration=pin(REG), camera=camera, publication=str(public),
                  deformation=spec, slots=design["slots"], geometry_gate=old_design["geometry_gate"],
                  bound_design=pin(sealed_design), private_plan=True)
    freeze=save(private/"DESIGN_FREEZE.json",frozen)
    source_copy=private/"input.blend"
    shutil.copyfile(SOURCE, source_copy)
    if pin(source_copy)["sha256"] != SOURCE_HASH:
        raise ValueError("Source-copy integrity failed.")
    owned(processes/"build", source_copy, "build", freeze["path"])
    built=read(private/"BUILD.json")
    for i,row in enumerate(frozen["slots"], 1):
        stage=f"r{i}"
        restore=save(private/(stage+"_REOPEN_SPEC.json"), dict(body=built["source_name"],repeat_reference=i==1))
        owned(processes/stage, public/row["slot"]/"current.blend", "reopen", restore["path"], private/stage)
    target=public/"reference.png"
    shutil.copyfile(OLD/"published/reference.png",target)
    reference=pin(target)
    if reference["sha256"] != REFERENCE_HASH:
        raise ValueError("Expected exact 011 full-scene reference.")
    assert pin(SOURCE)==source and pin(ART)==art
    save(private/"PREPARED.json",dict(status="reopened", raw_plan=freeze, slots=len(frozen["slots"]),
              reference=reference, source_unchanged=True, original_art_unchanged=True,
              process_receipts={d.name:pin(d/"RESULT.json") for d in sorted(processes.iterdir())}))
    fixture_truth.ROOT=ROOT
    fixture_truth.freeze(generation)
    contacts=ledger(private/"TRUTH.json")
    old=read(OLD/"private/TRUTH.json")
    new=read(private/"TRUTH.json")
    if new["duplicate_pixel_tolerance"] != old["duplicate_pixel_tolerance"] or len(new["visible_deviation_rows"])<40:
        raise ValueError("The independently measured allowance or visible contour is inadmissible.")
    if new["camera"]!=old["camera"] or new["initial_error_l1_px"]==old["initial_error_l1_px"]:
        raise ValueError("Holdout differs beyond its intended deformation or does not distinguish 011.")
    return save(private/"QUALIFIED.json",dict(status="pass", truth=pin(private/"TRUTH.json"),
             contact_baseline=contacts, public_read_only_manifest=pin(public/"PUBLIC.json"),
             exact_same_reference_and_camera=True, same_thresholds_and_noise_tolerance=True,
             holdout_selected_without_candidate_effects=True,
             fixture_stages={d.name:pin(d/"RESULT.json") for d in sorted(processes.iterdir())},
             elapsed_ns=perf_counter_ns()-start))


def freeze_design(path, spec):
    case_order=((False,False,False,"AB"), (True,True,False,"BA"),
                (True,False,False,"AB"), (False,True,False,"BA"),
                (False,True,True,None))
    rows=[dict(slot="v"+secrets.token_hex(3),clutter=clutter,changed=changed,
               occlusion=occlusion,arms=arms) for clutter,changed,occlusion,arms in case_order]
    assert len({r["slot"] for r in rows})==len(rows)
    path.parent.mkdir(parents=True,exist_ok=True)
    return save(path,dict(task=CYCLE, fixed_before_effects=True, deformation=spec, slots=rows))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("generation",choices=("gen_001","gen_002"))
    parser.add_argument("--private-design",type=Path,required=True)
    args=parser.parse_args()
    print(prepare(args.generation,args.private_design))
