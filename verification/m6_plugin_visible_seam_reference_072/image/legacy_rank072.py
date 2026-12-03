"""Replay the unchanged 071 native ranking on an exact 072 public case."""
from argparse import ArgumentParser
from importlib.util import module_from_spec, spec_from_file_location
import os
from pathlib import Path
import subprocess
from time import perf_counter_ns

import numpy as np

from archive_rank072 import HERE, ROOT, RUNS, checked, pin, read, write


PRODUCT = RUNS / "M6-PLUGIN-COARSE-EYE-CAUSE-071/candidate_002"
EXPECTED_COMMIT = "007a98965a03066050cb35331814bde14c5037ee"
BLENDER = Path("D:/Tools/blender5.2/blender.exe")
NATIVE = HERE.parents[1] / "m6_plugin_coarse_eye_cause_071/rank/native_rank071.py"


def compare(archive):
    old = read(PRODUCT/"PRODUCT.json")
    if old["product"]["commit"] != EXPECTED_COMMIT:
        raise ValueError("Actual 071 product not pinned")
    source = Path(old["path"])
    for row in old["product"]["identity"]["source_files"]:
        if pin(source/row["path"])["sha256"] != row["sha256"]:
            raise ValueError("071 native comparison byte identity changed")
    prediction = read(archive/"PREDICTIONS.json")
    published = read(checked(prediction["public"]))
    config = read(checked(published["configuration"]))
    model = checked(config["asset"])
    target = archive/"legacy"
    target.mkdir()
    host = target/"private_runtime"
    host.mkdir()
    job = write(target/"CALL.json",{"config":config,"output":str(target),"repository":str(source),"rule_immediately":True})
    env = dict(os.environ)
    env.update({key:str(host) for key in ("TMP","TEMP","BLENDER_USER_RESOURCES")})
    env.update(OMP_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1")
    command = [str(BLENDER),"--background",str(model),"--factory-startup","--disable-autoexec","-t","2",
               "--python-exit-code","71","--python",str(NATIVE),"--",job["path"]]
    begin = perf_counter_ns()
    with (target/"BLENDER.log").open("xb") as log:
        try:
            code = subprocess.run(command,stdout=log,stderr=subprocess.STDOUT,env=env,
                                  creationflags=subprocess.CREATE_NO_WINDOW,timeout=45).returncode
        except subprocess.TimeoutExpired:
            code = "timeout"
    process = write(target/"PROCESS.json",{"exit":code,"elapsed_ns":perf_counter_ns()-begin,"cmd":command,
                 "source_after":pin(model),"log":pin(target/"BLENDER.log")})
    if code != 0 or pin(model) != config["asset"]:
        raise ValueError("Exact-source legacy comparison failed")
    rule = read(target/"RULE_BEFORE_TRUTH.json")
    optical = prediction["trials"]["combined"]
    limit = min(rule["area_budget"]["permitted_px2"],optical["area_budget_px2"])
    native_used = rule["area_budget"]["allocated_px2"]
    image_used = optical["allocated_window_area_px2"]
    return write(target/"COMPARISON.json",{"process":process,"actual_product":pin(PRODUCT/"PRODUCT.json"),
                 "native_rank":pin(target/"RULE_BEFORE_TRUTH.json"),"native_arrays":pin(target/"ARRAYS.npz"),
                 "native_visibility":pin(target/"VISIBILITY.json"),"optical_rank":pin(archive/"PREDICTIONS.json"),
                 "same_canthus_registration":published["configuration"],"shared_ceiling_px2":limit,
                 "original_071_patch_sample_area_px2":native_used,"image_window_area_px2":image_used,
                 "both_feasible_at_shared_ceiling":max(native_used,image_used)<=limit})


def tighten(archive):
    target = archive/"legacy"
    comparison = read(target/"COMPARISON.json")
    old = read(checked(comparison["actual_product"]))
    script = Path(old["path"])/"human_eye_plugin/local_refine_coarse_eye_rank.py"
    source_row, = [row for row in old["product"]["identity"]["source_files"]
                   if row["path"] == "human_eye_plugin/local_refine_coarse_eye_rank.py"]
    if pin(script)["sha256"] != source_row["sha256"]:
        raise ValueError("071 ranking source changed")
    spec = spec_from_file_location("frozen_legacy_rank",script)
    rank = module_from_spec(spec)
    spec.loader.exec_module(rank)
    with np.load(checked(comparison["native_arrays"]),allow_pickle=False) as packet:
        arrays = {key:packet[key] for key in packet.files}
    visibility = read(checked(comparison["native_visibility"]))
    prepared = rank.prepare_eye({**arrays,"seeds":visibility["seeds"]})
    cap = comparison["shared_ceiling_px2"]
    limited = rank.rank_prepared({**prepared,"screen_area_px2":4*cap})
    if limited["area_budget"]["allocated_px2"] > cap:
        raise ValueError("Capped 071 path violated the common budget")
    return write(target/"COMMON_BUDGET_PREDICTIONS.json",{"same_fixed_071_native_feature_rule":True,
        "only_effective_area_allowance_changed":True,"true_uncapped_native_front_area_px2":prepared["screen_area_px2"],
        "raw":pin(target/"COMPARISON.json"),"actual_shared_ceiling_px2":cap,"result":limited})


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("archive")
    parser.add_argument("--tighten",action="store_true")
    args = parser.parse_args()
    print((tighten if args.tighten else compare)(ROOT/args.archive))
