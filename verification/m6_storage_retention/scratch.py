"""Lifecycle for future M6 work. No argument silently requests deletion."""
import argparse
import json
import os
from pathlib import Path
import re
import stat
import sys
import uuid

sys.path.insert(0,str(Path(__file__).resolve().parent))
from retention import allocated, check, digest, locked, require, safe, write


def location(root, run):
    require(root.is_absolute() and root.resolve() == root and root.is_dir(), root)
    require(re.fullmatch(r"M6-[A-Z0-9][A-Z0-9-]{1,100}",run),run)
    permanent = safe(root, run)
    require(permanent.is_dir(),permanent)
    area = safe(root, "STORAGE-M6-SCRATCH/"+run)
    return permanent,area


def begin(root, run):
    permanent,area = location(root,run)
    area.mkdir(parents=True)
    for sub in ("cache","copies"):
        (area/sub).mkdir()
    write(area/"owner.json",dict(phase=run,source=str(permanent),instance=uuid.uuid4().hex))
    return area


def guard(path):
    require(path.is_file() and not path.is_symlink(),path)
    s = path.lstat()
    require(stat.S_ISREG(s.st_mode) and s.st_nlink==1 and not getattr(s,"st_file_attributes",0)&(1024|1),path)
    if os.name == "nt":
        from cold import security
        security(path)
    return [s.st_size,digest(path),s.st_ino,s.st_mtime_ns,allocated(path)]


def inspect(root,run):
    source,area = location(root,run)
    owner = safe(area,"owner.json")
    d = json.loads(owner.read_bytes())
    require(d["phase"]==run and d["source"]==str(source), "owner")
    files,keep = {},{}
    for kind in ("cache","copies"):
        folder = safe(area,kind)
        require(folder.is_dir(),folder)
        paths = [folder]
        while paths:
            for q in sorted(paths.pop().iterdir()):
                name = q.relative_to(area).as_posix()
                try:
                    p = safe(area,name)
                    if p.is_dir():
                        paths.append(p)
                        continue
                    row = guard(p)
                    if kind=="cache":
                        require(p.suffix.lower() in (".pyc",".pyo",".tmp"),"unrecognized")
                    else:
                        ref = safe(source,p.relative_to(folder).as_posix())
                        check(ref,*row[:2],single=False)
                    files[name]=row
                except (OSError,ValueError,RuntimeError) as exc:
                    keep[name]=type(exc).__name__
    return dict(owner=digest(owner), files=files, kept=keep)


def prepare(root,run):
    _,area=location(root,run)
    plan=inspect(root,run)
    key=write(area/("plan-"+uuid.uuid4().hex+".json"),plan)
    return dict(key=key,candidates=len(plan["files"]),held=plan["kept"],
                allocated=sum(v[4] for v in plan["files"].values()))


def execute(root,run,key):
    src,area=location(root,run)
    require(isinstance(key,str) and re.fullmatch("[0-9a-f]{64}",key),"pin")
    plans=[p for p in area.glob("plan-*.json") if not p.is_symlink() and digest(p)==key]
    require(bool(plans),"unknown plan")
    plan=locked(safe(area,plans[0].name),key)
    require(plan==inspect(root,run),"inventory changed, review a new plan")
    removed,freed = [],0
    parents=set()
    with (area/("journal-"+uuid.uuid4().hex+".jsonl")).open("x",encoding="utf8") as log:
        for name,row in plan["files"].items():
            p=safe(area,name)
            require(guard(p)==row,p)
            if name.startswith("copies/"):
                check(safe(src,name[7:]),*row[:2],single=False)
            else:
                require(name.startswith("cache/") and p.suffix.lower() in (".pyc",".pyo",".tmp"),p)
            for d in p.parents:
                if d.parent==area:
                    break
                parents.add(d)
            p.unlink()
            require(not p.exists(),p)
            removed.append(name)
            freed+=row[4]
            print(json.dumps([name,row]),file=log,flush=True)
    for d in sorted(parents,key=lambda p:-len(p.parts)):
        safe(area,d.relative_to(area).as_posix())
        if not any(d.iterdir()):
            d.rmdir()
    for name in removed:
        if name.startswith("copies/"):
            check(safe(src,name[7:]),*plan["files"][name][:2],single=False)
    post=inspect(root,run)
    result=dict(plan=key,removed=len(removed),allocated=freed,remaining=len(post["files"]),
                held=post["kept"],complete=not post["files"] and not post["kept"])
    write(area/("result-"+uuid.uuid4().hex+".json"),result)
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("op",choices=["init","plan","apply"])
    p.add_argument("runs",type=Path)
    p.add_argument("run")
    p.add_argument("--plan-sha256")
    a=p.parse_args()
    if a.op=="init":
        print(begin(a.runs,a.run))
    elif a.op=="plan":
        print(json.dumps(prepare(a.runs,a.run)))
    else:
        result=execute(a.runs,a.run,a.plan_sha256)
        print(json.dumps(result))
        sys.exit(0 if result["complete"] else 4)
