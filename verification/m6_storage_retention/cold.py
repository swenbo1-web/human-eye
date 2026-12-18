"""Optional NTFS storage optimization for *closed, indexed* M6 lab runs."""
import os
import re
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import argparse
from collections import Counter, defaultdict
import ctypes as ct
import json
import time
import uuid
from retention import safe, check, require, sha, digest, allocated, write, locked


def eligible(rel):
    parts = rel.lower().split("/")
    b = parts[-1]
    if len(parts) < 2 or set(parts) & {
        "vault","source","presentation","fixture","history","inputs","assets",
        "originals","baseline","holdout","references","selected","delivery_public",
        "deliverables","backup","backups","exports","user","public","releases"}:
        return
    if "delivery" in parts and ".local_refine_views" not in parts:
        return
    private = ".local_refine_views" in parts
    if private and b in ("render_snapshot.blend","corrected-colour.png"):
        return "private_render"
    if b in ("input.blend","source.blend") and (
            parts[-2] in ("native","read_reference") or parts[0].startswith(
                ("projection_readonly_","runtime","engineering","ordinary","consumer"))):
        return b
    if b.endswith(".npz") and parts[0].startswith(
            ("runtime","engineering","ordinary","consumer","scoring","audit","controls","projection_readonly_")):
        return "measurement"
    if b.endswith(".png") and (private or parts[0] in ("engineering","runtime","ordinary")
                               and "formal" not in rel.lower() and "delivery" not in parts):
        return "internal_photo"


def security(p):
    """Owner, group, DACL. Never coalesce independent streams."""
    info = ct.c_ulong()
    api = ct.windll.advapi32.GetFileSecurityW
    api(str(p), 7, None, 0, ct.byref(info))
    require(0 < info.value < 1024*1024, p)
    buf = ct.create_string_buffer(info.value)
    require(api(str(p), 7, buf, len(buf), ct.byref(info)), p)
    k = ct.WinDLL("kernel32", use_last_error=True)
    class Stream(ct.Structure):
        _fields_ = [("size",ct.c_longlong),("name",ct.c_wchar*296)]
    stream = Stream()
    api = k.FindFirstStreamW
    api.restype = ct.c_void_p
    hd = api(str(p), 0, ct.byref(stream), 0)
    if hd == ct.c_void_p(-1).value:
        raise ct.WinError(ct.get_last_error())
    try:
        require(stream.name == "::$DATA", p)
        more = k.FindNextStreamW(ct.c_void_p(hd), ct.byref(stream))
        require(not more and ct.get_last_error() == 38, p)
    finally:
        k.FindClose(ct.c_void_p(hd))
    return sha(buf.raw)


def ntfs(p, enable):
    import msvcrt
    with p.open("r+b", buffering=0) as f:
        mode = ct.c_ushort(int(enable))
        count = ct.c_ulong()
        if not ct.windll.kernel32.DeviceIoControl(
                ct.c_void_p(msvcrt.get_osfhandle(f.fileno())), 0x9C040,
                ct.byref(mode), 2, None, 0, ct.byref(count), None):
            raise ct.WinError()


def indexed(root, name):
    require(re.fullmatch(r"M6-PLUGIN-[A-Z0-9-]+-\d{3}(?:-R\d+)?", name), name)
    p = safe(root, name + "/RAW_INVENTORY.json")
    content = p.read_bytes()
    d = json.loads(content)
    require(d.get("cycle_id") == name and isinstance(d.get("files"),list), p)
    entries = {}
    for v in d["files"]:
        if not isinstance(v,dict) or not isinstance(v.get("relative"),str):
            continue
        key = v["relative"]
        size, h = v.get("bytes"), v.get("sha256")
        if type(size) is int and size >= 65536 and isinstance(h,str) and re.fullmatch("[a-f0-9]{64}",h):
            require(key not in entries, p)
            entries[key] = [size,h]
    return sha(content), entries


def packable(p, rel):
    suffix = p.suffix.lower()
    parts = rel.lower().split("/")
    if set(parts) & {"delivery","user","presentation","exports","originals","assets","selected","public"}:
        return False
    if suffix not in (".json",".jsonl",".bin",".npy",".txt",".html",".log",".tar",".py",".blend",".npz"):
        return False
    if suffix == ".blend" and not eligible(rel):
        return False
    if suffix in (".blend",".npz"):
        with p.open("rb") as f:
            sig = f.read(10)
        return sig.startswith(b"BLENDER") or (sig.startswith(b"PK\x03\x04") and sig[8:10] == b"\0\0")
    return True


def pin(p,n,h):
    s = check(p,n,h)
    require(not s.st_file_attributes & (0x4000|0x1000|0x200|0x100),p)
    return [n,h,s.st_ino,s.st_mtime_ns,s.st_file_attributes,security(p),allocated(p)]


def inspect(root, name):
    manifest, items = indexed(root,name)
    groups = defaultdict(list)
    pack = {}
    skipped = Counter()
    for rel,(n,h) in items.items():
        p = root/name/rel
        try:
            s = p.lstat()
        except FileNotFoundError:
            skipped["previously_absent"] += 1
            continue
        if s.st_nlink != 1 or s.st_size != n or s.st_file_attributes & (0x4000|0x1000|0x200|0x400|1|0x100):
            skipped["protected_or_shared"] += 1
            continue
        if time.time() - s.st_mtime < 86400:
            skipped["recent"] += 1
            continue
        role = eligible(rel)
        if role:
            groups[role,h,n,s.st_file_attributes].append(rel)
        if not s.st_file_attributes & 0x800 and p.suffix.lower() not in (".png",".jpg",".jpeg",".webp"):
            if packable(safe(root,name+"/"+rel),rel):
                pack[rel] = [n,h]
    same = []
    for (role,h,n,flags),paths in groups.items():
        if len(paths) < 2:
            continue
        valid = defaultdict(dict)
        for rel in paths:
            p = safe(root,name+"/"+rel)
            try:
                row = pin(p,n,h)
            except (OSError,ValueError):
                skipped["not_verified"] += 1
                pack.pop(rel,None)
                continue
            valid[row[5]][rel] = row
        for group in valid.values():
            if 2 <= len(group) <= 250:
                same.append([role,group])
                for key in group:
                    pack.pop(key,None)
    compression = {}
    for rel,(n,h) in pack.items():
        try:
            compression[rel] = pin(safe(root,name+"/"+rel),n,h)
        except (OSError,ValueError):
            skipped["not_verified"] += 1
    return dict(inventory=manifest, links=same, compress=compression, skipped=skipped)


def harden(p):
    os.chmod(p, 0o444)
    require(p.stat().st_file_attributes & 1, p)


def same_bytes(source, dst):
    with source.open("rb") as a, dst.open("rb") as b:
        while True:
            block = a.read(1048576)
            require(b.read(1048576) == block, dst)
            if not block:
                return


def merge(paths, rows):
    require(len(paths) == len(rows) and 1 < len(paths) <= 250, "group")
    src, base = paths[0], rows[0]
    for p,t in zip(paths,rows):
        require(pin(p,*t[:2]) == t and t[:2] == base[:2] and t[4:6] == base[4:6],p)
    try:
        for i,(p,t) in enumerate(zip(paths[1:],rows[1:]),1):
            same_bytes(src,p)
            require(pin(p,*t[:2]) == t, p)
            link = p.with_name(".m6-" + uuid.uuid4().hex)
            os.link(src,link)
            try:
                require(os.path.samefile(link,src) and src.stat().st_nlink == i+1, link)
                require(src.stat().st_ino==base[2] and digest(src)==base[1],src)
                os.replace(link,p)
            finally:
                if link.exists() and os.path.samefile(link,src):
                    link.unlink()
    finally:
        if src.stat().st_nlink > 1:
            harden(src)
    verify_links(paths,rows)
    return sum(t[6] for t in rows[1:])


def verify_links(paths, rows):
    for p,t in zip(paths,rows):
        s = check(p,*t[:2],single=False)
        require(os.path.samefile(p,paths[0]) and s.st_nlink == len(paths) and
                s.st_file_attributes & 1 and security(p) == t[5], p)


def compress(p,t):
    require(pin(p,*t[:2]) == t and not t[4] & 0x800, p)
    ntfs(p,True)
    check(p,*t[:2])
    if allocated(p) >= t[6]:
        ntfs(p,False)
    check(p,*t[:2])
    require(security(p)==t[5],p)
    return t[6]-allocated(p)


def plan(root):
    groups = {}
    excluded = {}
    for f in sorted(root.glob("M6-PLUGIN-*/RAW_INVENTORY.json")):
        name = f.parent.name
        if not re.fullmatch(r"M6-PLUGIN-[A-Z0-9-]+-\d{3}(?:-R\d+)?",name):
            continue
        try:
            groups[name] = inspect(root,name)
        except (ValueError,OSError) as exc:
            excluded[name] = str(exc)
    return dict(groups=groups,excluded=excluded)


def verify_scope(root, name, details):
    inventory, items = indexed(root,name)
    require(inventory == details["inventory"],name)
    seen = set()
    for role, group in list(details["links"])+[(None,details["compress"])]:
        for k,t in group.items():
            p = safe(root,name+"/"+k)
            require(p not in seen and items[k] == t[:2],k)
            require((eligible(k)==role and role) if role else packable(p,k),k)
            seen.add(p)


def service(root,dest,action,token):
    if action == "plan":
        print(write(safe(dest,"cold-plan.json"),plan(root)))
        return
    plans = locked(safe(dest,"cold-plan.json"),token)
    do_links = action in ("merge","verify-links")
    apply = action in ("merge","compress")
    for name, data in plans["groups"].items():
        verify_scope(root,name,data)
    audit = Counter()
    with safe(dest,action+".jsonl").open("x",encoding="utf8") as log:
        for name,data in plans["groups"].items():
            if do_links:
                for role,group in data["links"]:
                    paths = [safe(root,name+"/"+k) for k in group]
                    rows = list(group.values())
                    if apply:
                        merge(paths,rows)
                    verify_links(paths,rows)
                    saved = sum(t[6] for t in rows)-allocated(paths[0])
                    audit.update(groups=1,paths=len(group),redundant=len(group)-1,saved=saved)
                    print(json.dumps([name,role,list(group),saved]),file=log,flush=True)
            else:
                for k,t in data["compress"].items():
                    p = safe(root,name+"/"+k)
                    if apply:
                        compress(p,t)
                    s = check(p,*t[:2])
                    require(s.st_ino==t[2] and security(p)==t[5],p)
                    saved = t[6]-allocated(p)
                    audit.update(files=1,saved=saved,effective=int(saved>0))
                    print(json.dumps([name,k,saved]),file=log,flush=True)
    result = dict(plan=token,mode=action,counts=dict(audit))
    write(safe(dest,action+".json"),result)
    print(json.dumps(result))


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("action",choices=["plan","merge","compress","verify-links","verify-compression"])
    cli.add_argument("runs",type=Path)
    cli.add_argument("receipts",type=Path)
    cli.add_argument("--plan-sha256")
    args = cli.parse_args()
    root,dest = args.runs,args.receipts
    require(os.name=="nt" and root.is_absolute() and root.is_dir() and root.resolve()==root and
            dest.parent==root and dest.is_dir() and dest.name.startswith("STORAGE-CLEANUP-M6-") and
            dest.resolve()==dest,"expected NTFS archive and dedicated receipt directory")
    service(root,dest,args.action,args.plan_sha256)


if __name__=="__main__":
    main()
