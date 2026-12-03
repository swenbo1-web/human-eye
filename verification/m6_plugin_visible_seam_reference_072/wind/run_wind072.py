"""Freeze and execute non-saving Wind seam controls on private Blender copies."""
from argparse import ArgumentParser
from pathlib import Path
import os
import shutil
import subprocess
import sys
from time import perf_counter_ns


HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/"m6_plugin_coarse_eye_cause_071"/"wind"))
from run_wind071 import BLENDER,pin,put,read

RUNS = Path("D:/HumanEye/runs")
ROOT = RUNS/"M6-PLUGIN-VISIBLE-SEAM-REFERENCE-072"/"wind"
OLDER = RUNS/"M6-PLUGIN-COARSE-EYE-CAUSE-071"/"wind"
REVIEW = "d1d762a807aac64799240fc98c78edb89efcb064"
SCOPE = RUNS/"M6-PLUGIN-EYE-REFERENCE-GUIDED-TRANSITION-068"/"ordinary/physical_002/wind/BOUND.json"
EARLY_SCOPE = RUNS/"M6-PLUGIN-LOCAL-REFINE-ENTRY-021"/"fixture/REGISTRATION.json"
HISTORY = Path("D:/codex data/2026-09-22/fps-blender-models/work/eye_symmetry_v18_topology.json")
MODES = ("current","local_base_color","explicit_original","donor_a","donor_b")
MATCHED_FACTORS = ("light_shift","no_custom_normal")
PLAN = ROOT/"plan_002/PLAN.json"
OBSERVED_PLAN = ROOT/"observed_plan_001/PLAN.json"
MATCHED_PLAN = ROOT/"matched_rig_plan_002/PLAN.json"


def freeze():
    folder = PLAN.parent
    folder.mkdir(parents=True,exist_ok=False)
    prior = read(OLDER/"factor_plan_001/PLAN.json")
    for name in ("IMAGE_PROBE.json","DONOR.json"):
        content = subprocess.check_output(["git","-C",str(HERE.parents[2]),"show",
                       f"{REVIEW}:verification/m6_coarse_eye_071_review/{name}"])
        with (folder/name).open("xb") as stream:
            stream.write(content)
    probe = read(folder/"IMAGE_PROBE.json")["results"]["shading_disabled"][0]
    historical = read(folder/"DONOR.json")
    assert historical["historical_map_sha256"] == pin(HISTORY)["sha256"]
    assert historical["historical_scope_sha256"] == pin(EARLY_SCOPE)["sha256"]
    points = probe["strongest_edge"]
    witness_data = {tuple(row["pixel"]): row for row in historical["records"]}
    put(PLAN,{**prior,"project_history":pin(HISTORY),"bound_scope":pin(SCOPE),
        "historical_hard_regions":pin(EARLY_SCOPE),"probe":pin(folder/"IMAGE_PROBE.json"),
        "geometry_records":pin(folder/"DONOR.json"),
        "target_roles":[witness_data[tuple(p)]["target"]["first"] for p in points],
        "primary_edge_pixels":points,"front_core_box":probe["image_box"],
        "transition_pixels":[[985,814],[1030,809]],
        "base_color_change": {"front_windows":[[903,765,968,820],[970,799,1001,830],[1015,794,1046,825]],
             "active_sockets":[0,4],"uniform_rgb_linear":[.35,.35,.35,1.],
             "method":"Only override the terminal Base Color wire of local first/second-hit faces. Preserve the input to Specular, geometry, normal, UV, other sockets and all other materials. Distinct material aliases are recorded."},
        "fixed_thresholds":{"ray_eps_mm":.008,"minimum_dn":4,"uv_epsilon":1e-6},
        "reuse_071_actual":{mode:pin(OLDER/generation/mode/"ACTUAL.json") for mode,generation in
               (("baseline","controls_001"),("repeat","controls_001"),("light_shift","controls_002"),
                ("no_custom_normal","controls_002"))}})


def bind_observed(receipt):
    original=read(PLAN)
    response=read(receipt)
    assert not response["is_error"]
    value=response["value"]
    first=value["candidates"][0]
    assert value["armed_source_file_sha256"]==original["source"]["sha256"] and first["both_source_points_verified_in_two_views"]
    assert value["writes"]==0 and first["write_permission"] is False
    assert len(first["strongest_edge"])==len(first["native_edge"])==2
    assert [row["pixel"] for row in first["native_edge"]]==first["strongest_edge"]
    OBSERVED_PLAN.parent.mkdir(exist_ok=False)
    put(OBSERVED_PLAN,{**original,"initial_development_plan":pin(PLAN),"actual_ordinary_receipt":pin(receipt),
        "primary_edge_pixels":first["strongest_edge"],"front_core_box":first["image_box"],
        "target_roles":[row["source_polygon"] for row in first["native_edge"]]})


def bind_matched_rig(runtime):
    previous=read(OBSERVED_PLAN)
    receipt=read(previous["actual_ordinary_receipt"]["path"])["value"]
    original_files={row["role"]:pin(row["path"]) for row in receipt["originals_delivery"]["files"]}
    assert set(original_files)=={"target_angle","portrait"}
    for row in receipt["images"]:
        assert original_files[row["role"]]["sha256"]==row["sha256"]
    renderer=Path(read(runtime)["path"])/"human_eye_plugin/local_refine_visual.py"
    assert receipt["render_controls"]["lighting_only"]["status"]=="rendered"
    MATCHED_PLAN.parent.mkdir(exist_ok=False)
    put(MATCHED_PLAN,{**previous,"renderer":pin(renderer),"runtime":pin(runtime),"use_actual_scene_lighting":True,
        "direct_ordinary_images":{"front":original_files["portrait"],"oblique":original_files["target_angle"]},
        "direct_ordinary_cameras": {("front" if row["role"]=="portrait" else "oblique"):row["camera"] for row in receipt["images"]},
        "actual_lighting_control":receipt["render_controls"]["lighting_only"]})


def acquire(generation,mode,plan):
    spec = read(plan)
    folder = ROOT/generation/mode
    folder.mkdir(parents=True,exist_ok=False)
    source = spec["source"]
    assert pin(source["path"]) == source
    copy = folder/"private.blend"
    shutil.copyfile(source["path"],copy)
    before = pin(copy)
    assert before["sha256"] == source["sha256"]
    job = folder/"JOB.json"
    put(job,{"phase":mode,"plan":pin(plan)})
    profile = folder/"profile"
    profile.mkdir()
    env = {name:value for name,value in os.environ.items() if not name.upper().startswith(("BLENDER_","PYTHON"))}
    env["BLENDER_USER_RESOURCES"] = str(profile)
    command = [str(BLENDER),"-b","--factory-startup","--disable-autoexec","-t","2",str(copy),
               "--python-exit-code","79","--python",str(HERE/"native_wind072.py"),"--",str(job)]
    started = perf_counter_ns()
    with (folder/"BLENDER.log").open("xb") as stream:
        with subprocess.Popen(command,stdin=subprocess.DEVNULL,stdout=stream,stderr=subprocess.STDOUT,
                              cwd=folder,env=env,creationflags=subprocess.CREATE_NO_WINDOW) as proc:
            try:
                exit_code = proc.wait(120)
            except subprocess.TimeoutExpired:
                proc.kill()
                exit_code = proc.wait(10)
    actual = folder/"ACTUAL.json"
    result = {"mode":mode,"wall_ns":perf_counter_ns()-started,"pid":proc.pid,"exit_code":exit_code,
          "asset_unchanged":pin(source["path"])==source,"private_copy_unchanged":pin(copy)==before,
          "actual":pin(actual) if actual.exists() else None}
    put(folder/"CLOSED.json",result)
    return result


if __name__=="__main__":
    cli = ArgumentParser(description=__doc__)
    subs = cli.add_subparsers(dest="operation",required=True)
    subs.add_parser("freeze")
    observed = subs.add_parser("bind_observed")
    observed.add_argument("receipt",type=Path)
    matched = subs.add_parser("bind_matched_rig")
    matched.add_argument("runtime",type=Path)
    run = subs.add_parser("acquire")
    run.add_argument("generation")
    run.add_argument("modes",nargs="+",choices=MODES+MATCHED_FACTORS+("donor_witness",))
    rig = run.add_mutually_exclusive_group()
    rig.add_argument("--observed",action="store_true")
    rig.add_argument("--matched",action="store_true")
    args = cli.parse_args()
    if args.operation=="freeze":
        freeze()
    elif args.operation=="bind_observed":
        bind_observed(args.receipt)
    elif args.operation=="bind_matched_rig":
        bind_matched_rig(args.runtime)
    else:
        for mode in args.modes:
            plan = MATCHED_PLAN if args.matched else OBSERVED_PLAN if args.observed else PLAN
            result = acquire(args.generation,mode,plan)
            print(result,flush=True)
