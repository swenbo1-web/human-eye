"""Local numerical controls only. Production Blender checks live under engineering/."""
import hashlib
import json
import sys
import time
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import patch

import numpy as np

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104")
PKG = Path(__file__).resolve().parents[2] / "human_eye_plugin"
sys.modules["human_eye_plugin"] = package = ModuleType("human_eye_plugin")
package.__path__ = [str(PKG)]
from human_eye_plugin import local_refine_colour_footprint as ft


def select(mode, *, origins=(3.125,4.25), permitted=(0,), hook=lambda: None, edge=0):
    uv = np.asarray([[start+dx, 3.125+dy] for start in origins
                     for dx,dy in ((0,0),(.125,0),(0,.25))],np.float32)/8
    rows = np.arange(len(uv),dtype=np.int32).reshape(-1,3)
    mesh = dict(uv=uv,loops=rows,faces=rows,points=np.tile([[0.,0.,0.],[1.,0.,0.],[0.,1.,0.]],(len(rows),1)),
                world=np.eye(4),texel_interpolation=mode)
    mask=np.zeros((8,8),dtype=bool)
    mask[3,3]=True
    camera=SimpleNamespace(position=(0,0,1),right=(1,0,0),up=(0,1,0),back=(0,0,1),
                           size=256,world_per_pixel=.1)
    return ft.selection(mesh,mask,range(len(rows)),permitted,{"f":camera,"s":camera},
                        "f",(edge,0),(256,256),hook)


def check():
    taps=ft.linear_taps
    k=(3,3)
    assert taps((.4375,.4375),8,8)=={k:1}
    assert taps((.5,.5),8,8)=={(i,j):.25 for i in (3,4) for j in (3,4)}
    assert taps((0.,0.),8,8)=={(0,0):.25}
    assert taps((1.,1.),8,8)=={(7,7):.25}
    for axis in (0,1):
        for sign in (-1,1):
            test=np.array([.4375,.4375])
            test[axis]+=sign*.125
            assert k not in taps(test,8,8)
            test[axis]-=sign/2**20
            assert taps(test,8,8)[k]==8/2**20
    a,b=select("Closest"),select("Linear")
    assert k in a["qualified"] and a["owner_rows"][k]==[0]
    assert k not in b["qualified"] and b["owner_rows"][k]==[0,1]
    assert b["rejected"][k]=={"face":1,"reason":"shared_with_unpermitted_face"}
    assert len(select("Linear",permitted=(0,1))["qualified"][k])==2
    within=select("Linear",origins=(3.125,4.5+8/2**21),permitted=(0,1))
    assert not within["qualified"] and within["rejected"][k]["reason"]=="linear_guard_only_tap_unverified"
    assert k in select("Linear",origins=(3.125,4.5+8/2**19))["qualified"]
    assert not select("Linear",origins=(3.125,),edge=128)["qualified"]
    bad=select("Cubic")
    assert not bad["qualified"] and bad["reason"]=="texel_filter_support_unverified"
    def stop():
        raise ValueError("deadline_control")
    early=select("Linear",hook=stop)
    assert early["reason"]=="deadline_control" and not early["qualified"]
    with patch.object(ft,"_MAX_FOOTPRINTS",1):
        work=select("Linear")
    assert work["reason"]=="selected_colour_footprint_budget" and not work["qualified"]
    return {"unit_only":True,"modes":{"Closest":a["owner_rows"][k],"Linear":b["owner_rows"][k]},
            "clip_edge_weight":.25,"zero_at_radius":True,"xy_signs":4,"guard":within["rejected"][k],
            "denied":[b["rejected"][k]["reason"]]+[x["reason"] for x in (bad,early,work)]}


if __name__=="__main__":
    started=time.perf_counter_ns()
    data=check()
    data.update(elapsed_ns=time.perf_counter_ns()-started,
                product_sha256=hashlib.sha256(Path(ft.__file__).read_bytes()).hexdigest())
    print(data)
    if "--seal" in sys.argv:
        with (ROOT/"checks/NUMERICAL.json").open("xb") as f:
            f.write(json.dumps(data,sort_keys=True,indent=2).encode("ascii"))
