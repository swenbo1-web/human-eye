"""Resume the unchanged H block after the Garfield position accessor disagreement.

Keep the first fifteen numerical specimens intact, re-derive them in memory
and require array equality. No source GLB byte is replaced or discarded.
"""
from pathlib import Path
import time
import sys
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import (need,loaded,pin,verify,hashed,save,sources_lock,verify_sources,HERE,ensure_isolated)
from transfer import entries,decode,specimens

PIN = "35164738283640331c3b4ad5813b50407a89ee03ae857cc59f0e472f17f3bce8"
original = decode.parse


def parse(buf):
    payload,coord,index,tag = original(buf)
    if hashed(buf)==PIN:
        need(coord["count"]==86707 and index["count"]==450000,"different Garfield file")
        # The original caller still checks the native stream count before copying bytes.
        coord = dict(coord,count=86708)
    return payload,coord,index,tag


def resume(root,seal):
    folder = root/"transfer"
    start = pin(folder/"START.json")
    need(start["sha256"]==seal)
    lock = loaded(start)
    verify_sources(lock["files"])
    plan = loaded(lock["prior"])
    specimens_dir = folder/"specimens"
    specimens_dir.mkdir(exist_ok=True)
    files = sorted(specimens_dir.glob("*.npz"))
    need(len(files) in (0,15))
    script = sources_lock([HERE/"transfer_resume.py"])
    save(folder/"INPUT_CORRECTION.json",dict(original=start, first="count mismatch H6",
             repair="accept only pinned file with 86707 advertised, exactly 86708 decoded, check all indices",
             pin=PIN, already_created=list(map(pin,files)), frozen=script))
    lib = decode.bridge(verify(loaded(plan["deployment"])["blender"]))
    decode.entries = entries
    decode.parse = parse
    sites,records = {},{}
    for i,k in enumerate(lock["order"],1):
        verify(lock["sources"][k])
        xyz,faces = decode.get_mesh(root/"newinputs",k,lib)
        take,sample = specimens.candidates(k,xyz.astype(float),faces,
                                        np.random.default_rng([lock["seed"],i]))
        records[k] = dict(model=decode.summary(xyz,faces),selection=sample)
        for item,data in take:
            key = "H%d%d"%(i,item["site"])
            file = specimens_dir/(key+".npz")
            if file.is_file():
                with np.load(file,allow_pickle=False) as saved:
                    need(set(data)==set(saved.files) and all(np.array_equal(saved[t],arr) for t,arr in data.items()))
            else:
                with file.open("xb") as stream:
                    np.savez_compressed(stream,**data)
            sites[key] = dict(data=pin(file),**item)
    need(len(sites)==18)
    assets = save(specimens_dir/"SITES.json",dict(plan=start,sites=sites,records=records))
    all_files = {**lock["files"],**script}
    verify_sources(all_files)
    trial = folder/"trial01"
    trial.mkdir()
    return save(trial/"LOCK.json",dict(plan,files=all_files,inputs=assets,order=list(sites),
                                      previous=lock["prior"],sealed_ns=time.time_ns()))


if __name__=="__main__":
    ensure_isolated()
    print(resume(Path(sys.argv[1]).resolve(),sys.argv[2]))
