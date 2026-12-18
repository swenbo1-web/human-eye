"""A second public-source block. The first block's algorithms and trial paths are reused as-is."""
from pathlib import Path
import sys
import time
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import (need, verify_sources, sources_lock, ensure_isolated, loaded, pin, read, verify, save,
                   HERE)
import obtain
import decode
import specimens


def entries():
    records = read(HERE/"transfer_sources.json")
    need(len(records)==6 and all(t["url"].startswith("https://3d-api.si.edu/content/document/3d_package:"
          +t["id"]+"/") and t["url"].endswith("1024-low.glb") and t["name"].replace("_","").isalpha()
          and t["bytes"]<5_000_000 for t in records))
    return {v["name"]:v for v in records}


def input_lock(root):
    out = root/"transfer"
    out.mkdir()
    anchor = pin(root/"trial01/LOCK.json")
    inherited = loaded(anchor)
    verify_sources(inherited["files"])
    code = sources_lock([HERE/n for n in ("transfer.py","transfer_sources.json","TRANSFER.md",
              "replicate.py","reissue.py","score_resume.py","report_data.py","ledger.py")])
    start = loaded(loaded(inherited["inputs"])["plan"])
    verify_sources(start["files"])
    frozen = dict(start["files"])
    frozen.update(inherited["files"])
    frozen.update(code)
    data = {k:pin(root/"newinputs"/(k+".glb")) for k in entries()}
    for k,q in data.items():
        need(q["sha256"]==entries()[k]["sha256"] and q["bytes"]==entries()[k]["bytes"])
    return save(out/"START.json",dict(prior=anchor, files=frozen,sources=data,seed=start["seed"],
                order=list(entries()),locked_ns=time.time_ns()))


def prepare(root,seal):
    out = root/"transfer"
    start = pin(out/"START.json")
    need(start["sha256"]==seal)
    lock = loaded(start)
    verify_sources(lock["files"])
    plan = loaded(lock["prior"])
    lib = decode.bridge(verify(loaded(plan["deployment"])["blender"]))
    decode.entries = entries
    folder = out/"specimens"
    folder.mkdir()
    sites,records = {},{}
    for i,k in enumerate(lock["order"],1):
        verify(lock["sources"][k])
        xyz,faces = decode.get_mesh(root/"newinputs",k,lib)
        summary = decode.summary(xyz,faces)
        regions,sample = specimens.candidates(k,xyz.astype(float),faces,
                            np.random.default_rng([lock["seed"],i]))
        records[k] = dict(model=summary,selection=sample)
        for item,data in regions:
            key = "H%d%d"%(i,item["site"])
            file = folder/(key+".npz")
            with file.open("xb") as stream:
                np.savez_compressed(stream,**data)
            sites[key] = dict(data=pin(file),**item)
    need(len(sites)==18)
    assets = save(folder/"SITES.json",dict(plan=start,sites=sites,records=records))
    verify_sources(lock["files"])
    trial = out/"trial01"
    trial.mkdir()
    return save(trial/"LOCK.json",dict(plan,files=lock["files"],inputs=assets,order=list(sites),
                             previous=lock["prior"],sealed_ns=time.time_ns()))


if __name__=="__main__":
    ensure_isolated()
    mode,key,*args = sys.argv[1:]
    root = Path(key).resolve()
    if mode=="fetch":
        obtain.entries = entries
        obtain.obtain(root/"newinputs")
    elif mode=="lock":
        print(input_lock(root))
    elif mode=="prepare":
        print(prepare(root,*args))
    else:
        raise ValueError(mode)
