"""Freeze and create additional causal controls beside a blind Face holdout."""
from pathlib import Path
from time import perf_counter_ns
import subprocess
import sys

from capture071 import BLENDER
from fixtures071 import ROOT,pin,put,read


if __name__=="__main__":
    folder=ROOT/sys.argv[1]
    folder.mkdir(exist_ok=False)
    source_path=Path(sys.argv[2])
    specs={"shading_bias":[.48,-.85,-.12],"shading_rotation_degrees":38.,"lamp_watts":9.,"plate_margin_m":.00030,
           "cases":{"f03":{"load":"f01","kind":"normal"},"f04":{"load":"f02","kind":"mixed"},
                    "f05":{"load":"f01","kind":"light"},"f06":{"load":"f02","kind":"occluded"}}}
    job=put(folder/"FIXED_DESIGN.json",{"directory":str(folder),"source_pin":pin(source_path),
               "source_public":read(source_path),"specs":specs})
    args=[str(BLENDER),"-b","--factory-startup","--disable-autoexec","-t","2","--python-exit-code","31",
          "--python",str(Path(__file__).with_name("variants071.py").resolve()),"--",job["path"]]
    started=perf_counter_ns()
    with (folder/"BLENDER.log").open("xb") as stream:
        rc=subprocess.run(args,stdout=stream,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW,
                          timeout=90).returncode
    print(put(folder/"BUILD_PROCESS.json",{"rc":rc,"wall_ns":perf_counter_ns()-started,"args":args}))
