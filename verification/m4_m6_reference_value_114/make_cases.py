"""Evaluation-only generator and registrar. No discovery or reference queries."""
import hashlib
import hmac
import math
from pathlib import Path
import random
import subprocess
import sys
import time
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lab import HERE, load, save, sha, pin, checked, require, check_install
from orient import frame, first, read


def tag(secret, name):
    return hmac.digest(secret, name.encode("ascii"), "sha256").hex()


def draw(secret, name):
    rng = random.Random(int(tag(secret, "draw/"+name), 16))
    out = []
    while len(out) < 2:
        xy = [rng.uniform(-16,16) for _ in range(2)]
        if out and math.dist(xy, out[0]["xy_mm"]) < 12:
            continue
        out.append(dict(xy_mm=xy, angle_rad=rng.uniform(0, math.pi),
                        sigma_mm=[rng.uniform(5,7), rng.uniform(7,9)]))
    return out


def modify(v, f, site, sign):
    if sign == 0:
        return v.copy()
    x, y = np.asarray(site["xy_mm"])*.001
    front = first(v, f, v, x, y)
    xyz = (v-front)*1000.
    a = site["angle_rad"]
    u = math.cos(a)*xyz[:,0]+math.sin(a)*xyz[:,1]
    w = math.cos(a)*xyz[:,1]-math.sin(a)*xyz[:,0]
    r2 = (u/site["sigma_mm"][0])**2 + (w/site["sigma_mm"][1])**2
    ids = np.flatnonzero((r2 <= 9.) & (np.abs(xyz[:,2]) <= 30.))
    # Connected component of the nearest sheet within the envelope.
    universe = set(ids.tolist())
    adj = {i:set() for i in universe}
    for tri in f[np.isin(f,ids).sum(axis=1)>=2]:
        neighbors = universe.intersection(tri)
        for i in neighbors:
            adj[i].update(neighbors)
    out = v.copy()
    if len(ids):
        todo = [int(ids[np.argmin((xyz[ids]**2).sum(axis=1))])]
        seen = set()
        while todo:
            i = todo.pop()
            if i not in seen:
                seen.add(i)
                todo.extend(adj[i]-seen)
        ix = sorted(seen)
        # Positive signed change is increasing depth in the original front view.
        out[ix,2] -= sign*.0024*np.exp(-.5*r2[ix])
    return out


def materialize(base, label):
    path = base/label
    path.mkdir()
    (path/"inputs").mkdir()
    (path/"prepare").mkdir()
    hidden = path/"evaluator"
    hidden.mkdir()
    src = base/"preregister"/"SOURCES.json"
    require(sha(src) == "fbb513ca875e35b9285283699afeff884c3fd41a76c8ba6bbc8c99264ce311b7", "protocol")
    cfg=load(src)["design"]
    require(sha(HERE/"framing.json") == "65d3c3ce41a555a27f58bef578bdec8c150c8b19e7c0352dc895f17cf0dfa528", "landmarks")
    frames=load(HERE/"framing.json")
    salt=(base/"preregister"/"SALT").read_bytes()
    require(hashlib.sha256(salt).hexdigest()==cfg["public_salt_commitment"], "draw commitment")
    official=label=="formal"
    sources=cfg["sources"] if official else cfg["engineering_only"]
    rows={}
    for name in sources:
        sites=draw(salt,name)
        rot, scale, origin = frame(base,name,frames[name])
        for size in (cfg["faces"] if official else [28000]):
            raw, f=read(base,name,size)
            clean=((raw-origin)@rot.T*scale).astype("<f4").astype(float)
            require(len(clean)<=16384 and len(f)<=32768,"capacity")
            for k in (range(5) if official else [0,1]):
                sid=(k-1)//2 if k else None
                sign=0 if not k else (-1 if k%2 else 1)
                code="U"+tag(salt, f"instance/{name}/{size}/{k}")[:13]
                site=sites[sid] if k else None
                try:
                    v=modify(clean,f,site,sign).astype("<f4")
                    ready=True
                except ValueError as error:
                    if str(error)!="background_landmark":
                        raise
                    ready=False
                    v=clean.astype("<f4")
                require(code not in rows, "repeated identifier")
                mesh=hidden/(code+".npz")
                np.savez_compressed(mesh,vertices=v,triangles=f.astype("<i4"))
                rows[code]=dict(group=name,faces=size,site=None if not k else sid+1,
                    axis=sign,draw=site,formed=ready and (not k or bool(np.any(v!=clean))),
                    mesh=pin(mesh))
    require(len(rows)==(cfg["planned"] if official else 4), "incomplete frame")
    truth=save(hidden/"TRUTH.json", rows)
    save(path/"PLAN.json", dict(truth=truth, cases=sorted(rows),design=pin(src),
         method=[pin(HERE/x) for x in ("make_cases.py","register.py","orient.py","lab.py","framing.json")]))
    print("prepared",len(rows),truth["sha256"],flush=True)


def register(base, label, install, blender):
    path = base/label
    plan=load(path/"PLAN.json")
    for obj in plan["method"]:
        checked(obj)
    rows=load(plan["truth"])
    exe=pin(blender)
    require(exe["sha256"]==load(plan["design"])["binary"]["sha256"], "unrecognized Blender")
    site = check_install(install)
    receipts={}
    for start in range(0,len(rows),8):
        keys=plan["cases"][start:start+8]
        folder=path/"prepare"/f"{start:03}"
        plan_file=folder/"CURRENT_ONLY.json"
        if not folder.exists():
            folder.mkdir()
            save(plan_file,dict(site=str(site),installation=pin(install),inputs=[
                dict(mesh=rows[key]["mesh"],folder=str(path/"inputs"/key)) for key in keys]))
            log=folder/"BLENDER.log"
            t=time.monotonic()
            with log.open("xb") as stream:
                p=subprocess.Popen([str(blender),"--background","--factory-startup","--disable-autoexec",
                       "-t","2","--python-exit-code","1","--python",str(HERE/"register.py"),
                       "--",str(plan_file)],cwd=folder,stdout=stream,stderr=subprocess.STDOUT,
                       stdin=subprocess.DEVNULL,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
                try:
                    p.wait(timeout=600)
                except BaseException:
                    if p.poll() is None:
                        p.kill()
                    p.wait()
                    raise
            save(folder/"CLOSED.json", dict(pid=p.pid, returncode=p.returncode,
                seconds=time.monotonic()-t, binary=exe, log=pin(log), inputs=pin(plan_file)))
        receipt=pin(folder/"CLOSED.json")
        end=load(receipt)
        require(end["returncode"]==0 and b"Blender quit" in checked(end["log"]).read_bytes(), "registration exit")
        for key in keys:
            case=path/"inputs"/key
            cap=pin(case/"CAPTURE.json")
            source=pin(case/"SOURCE.json")
            require(load(cap)["pid"]==end["pid"] and all(load(cap)["matches"].values()), "wrong producer")
            receipts[key]=dict(source=source,capture=cap,closed=receipt)
        print(label,"registered",len(receipts),"of",len(rows),round(end["seconds"],3),flush=True)
    save(path/"REGISTERED.json",receipts)


if __name__=="__main__":
    root=Path(sys.argv[1]).resolve(strict=True)
    label=sys.argv[2]
    require(label in ("pilot","formal"),"study type")
    if not (root/label/"PLAN.json").exists():
        materialize(root,label)
    register(root,label,Path(sys.argv[3]).resolve(strict=True),Path(sys.argv[4]).resolve(strict=True))
