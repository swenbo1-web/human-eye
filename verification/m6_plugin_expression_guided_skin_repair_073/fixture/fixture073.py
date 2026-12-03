"""Freeze and create the Smile geometry experiment in independent Blender processes."""
from argparse import ArgumentParser
import os
from pathlib import Path
from subprocess import CREATE_NO_WINDOW, DEVNULL, PIPE, STDOUT, Popen, TimeoutExpired
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/"m6_plugin_eye_surface_reconstruction_066"))
from fixture066 import BLENDER, BLENDER_SHA, need, pin, put, read

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-EXPRESSION-GUIDED-SKIN-REPAIR-073/geometry")
STUDIO = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-CAUSE-018/fixtures/face/public_002/t8e17b04f25ca/current.blend")
DEFAULT = {"eyes":{"screen_left":[[130,578],[520,583]],"screen_right":[[933,590],[1325,570]]},
           "local_bbox_px":[296,625,506,826],"local_center_px":[407,714],"edit_top_limit_px":602,
           "aperture_mm":4.55,"ring_mm":[5.40,8.30],"peak_mm":.50,"amount_mm":11.0,
           "private_manufacture_center_px":[411.5,718.5],"private_manufacture_axes_mm":[3.45,3.15],
           "private_manufacture_peak_mm":1.12,
           "frozen_acceptance":{"repeat_mm":.003,"unmarked_depth_min_gain_mm":.018,"in_scope_healthy_peak_mm":.10,
                                "outward_overrun_limit_mm":.15,"new_edge_fold_alert_deg":8.,"protected_mm":.003,
                                "dosage_match_tolerance_mm":.012,"paired_nominal_area_threshold_mm":.15}}


def owned(folder,source,script,info,deadline=75):
    folder.mkdir(parents=True,exist_ok=False)
    binary=pin(BLENDER)
    need(binary["sha256"]==BLENDER_SHA,"Unexpected Blender binary")
    job=folder/"JOB.json"
    put(job,{"source":pin(source),**info})
    args=[binary["path"],"-b","--factory-startup","--disable-autoexec","-t","2",str(source),
          "--python-exit-code","37","--python",str(script),"--",str(job)]
    start=perf_counter_ns()
    with TemporaryDirectory(prefix="owned-",dir=folder) as home:
        env={k:v for k,v in os.environ.items() if not k.upper().startswith(("BLENDER_","PYTHON"))}
        for key in ("APPDATA","LOCALAPPDATA","BLENDER_USER_RESOURCES","TEMP","TMP"):
            path=Path(home)/key.lower(); path.mkdir()
            env[key]=str(path)
        with (folder/"BLENDER.log").open("xb") as log:
            proc=Popen(args,cwd=folder,env=env,stdin=DEVNULL,stdout=log,stderr=STDOUT,creationflags=CREATE_NO_WINDOW)
            forced=False
            try:
                proc.wait(timeout=deadline)
            except TimeoutExpired:
                forced=True; proc.kill(); proc.wait(timeout=6)
    state=put(folder/"PROCESS.json",{"wall_ns":perf_counter_ns()-start,"pid":proc.pid,"exit_code":proc.returncode,
                 "forced":forced,"profile_removed":not Path(home).exists(),"binary":binary,"argv":args})
    need(not forced and proc.returncode==0,"Independent Blender failure: "+str(folder/"BLENDER.log"))
    return pin(folder/"RESULT.json"),state


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("mode",choices=("intake","build"))
    cli.add_argument("generation")
    cli.add_argument("--freeze",type=Path)
    args=cli.parse_args()
    ROOT.mkdir(parents=True,exist_ok=True)
    private=ROOT/("DESIGN_"+args.generation+".json")
    design=put(private,read(args.freeze) if args.freeze else DEFAULT)
    print(owned(ROOT/args.generation,STUDIO,HERE/"native_fixture073.py",{"mode":args.mode,"design":design}))
