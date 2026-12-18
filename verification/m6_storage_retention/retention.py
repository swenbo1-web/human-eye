"""Reclaim closed M6 work products. Explicit roots, immutable receipts, no tree deletion."""
import argparse
import ctypes as ct
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import zipfile

WORK = Path(__file__).resolve().parents[2]
BASE = "937192446fd4a1bc7616361aac0b46edcabded31"
SCANS = "M6-SURFACE-COMPARISON-SCANS-001"
EARLY = "M6-SURFACE-AMBIGUITY-RESEARCH-001"
LAST = "M6-SURFACE-STENCILS-001"
LOCKS = {
    EARLY: ("CLEAN_PLAN.json", "091e629572151edf33bd5d0d515eb4adc0ec4fdeca38efbd448b4e17af5f2c10"),
    LAST: ("CLEANUP_PLAN.json", "0df74c91aa1267b8728a8662c1012d63103838a6b1345e44ad97dabbeb8b8283"),
}
INVENTORIES = {
    EARLY: "f1f871d51ef95034f84b661fc94a00a02083b1cddd07bfb3f38de4a84dad099a",
    SCANS: "b52e87ea21ad898de212b98f4f9d1aaac98943edb79abbf0a3b0dc20739a84e7",
    LAST: "8b0cd91841b97567479d2e35bafd376f1321f84ded0514b440c1a8ef5f292bf0",
    "M6-SURFACE-COMPLETION-001": "ebf096ffe2867d03d42ffaec93e8f82bba8b573e86a40885989b292b24747af6",
}


def require(ok, reason):
    if not ok:
        raise ValueError(str(reason))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def write(path, obj):
    with path.open("x", encoding="utf8", newline="\n") as f:
        json.dump(obj, f, ensure_ascii=True, sort_keys=True, indent=1)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())
    return digest(path)


def locked(path, expected):
    data = path.read_bytes()
    require(sha(data) == expected, path)
    return json.loads(data)


def safe(root, rel):
    require(root.is_absolute() and isinstance(rel, str) and rel, rel)
    parts = rel.split("/")
    for k in parts:
        require(k not in ("", ".", "..") and not k.endswith((" ", ".")) and
                not re.search(r'[:\\*?<>|"\x00-\x1f]', k) and not Path(k).is_reserved(), rel)
    p = root.joinpath(*parts)
    require(p.is_relative_to(root) and p.resolve() == p, p)
    for part in (p, *p.parents):
        try:
            s = part.lstat()
        except FileNotFoundError:
            continue
        require(not stat.S_ISLNK(s.st_mode) and not getattr(s, "st_file_attributes", 0) & 1024, part)
    return p


def check(path, size, h, single=True):
    s = path.lstat()
    require(stat.S_ISREG(s.st_mode) and not getattr(s, "st_file_attributes", 0) & 1024, path)
    if single:
        require(s.st_nlink == 1 and not getattr(s, "st_file_attributes", 0) & 1, path)
    require(s.st_size == size and digest(path) == h, path)
    t = path.lstat()
    require((s.st_ino, s.st_mtime_ns, s.st_nlink) == (t.st_ino, t.st_mtime_ns, t.st_nlink), path)
    return s


def allocated(p):
    if os.name != "nt":
        return p.stat().st_blocks * 512
    import msvcrt
    class Info(ct.Structure):
        _fields_ = [("size", ct.c_longlong), ("end", ct.c_longlong), ("links", ct.c_uint32),
                    ("pending", ct.c_ubyte), ("directory", ct.c_ubyte)]
    info = Info()
    with p.open("rb") as f:
        handle = ct.c_void_p(msvcrt.get_osfhandle(f.fileno()))
        if not ct.windll.kernel32.GetFileInformationByHandleEx(handle, 1, ct.byref(info), ct.sizeof(info)):
            raise ct.WinError()
    return info.size


def raw(root):
    for group, pin in INVENTORIES.items():
        items = locked(safe(root, group + "/RAW_INVENTORY.json"), pin)["files"]
        if isinstance(items, list):
            items = {v["file"]: [v["bytes"], v["sha256"]] for v in items}
        for name, spec in items.items():
            yield group + "/" + name, spec[:2]


def git(*args, data=None):
    return subprocess.check_output(["git", *args], input=data, cwd=WORK)


def owned(root):
    first, last = [locked(safe(root, k + "/" + name), h) for k, (name, h) in LOCKS.items()]
    pins = dict(raw(root))
    rows = {}
    for item in first["reviewed"]:
        rel = EARLY + "/" + item["file"]
        rows[rel] = "pack", item["bytes"], item["sha256"]
    for item in last["files"]:
        p = Path(item["path"])
        if item["folder"] in ("release_check_001", "convex_tools"):
            rel = p.relative_to(root).as_posix()
            require(rel.startswith(SCANS + "/" + item["folder"] + "/"), p)
            op = "git" if item["folder"] == "release_check_001" else "pack"
        else:
            rel = "workspace/" + p.relative_to(WORK).as_posix()
            require(re.fullmatch(r"workspace/verification/m6_surface_(completion|scans)/__pycache__/[a-z_]+\.cpython-\d+\.pyc", rel), p)
            op = "cache"
        require(rel not in rows, rel)
        rows[rel] = op, item["bytes"], item["sha256"]
    require(len(rows) == 2368, "count")
    for k, (op, n, h) in rows.items():
        if op != "cache":
            require(pins[k] == [n, h], k)
        else:
            require(not git("ls-files", "--", k.split("/", 1)[1]), k)
    return rows


def file_at(root, name):
    return safe(WORK, name[10:]) if name.startswith("workspace/") else safe(root, name)


def git_blobs(rows):
    keys = [r for r in rows if rows[r][0] == "git"]
    queries = [BASE + ":" + k.split("/", 2)[2] for k in keys]
    from io import BytesIO
    stream = BytesIO(git("cat-file", "--batch", data=("\n".join(queries) + "\n").encode()))
    for k in keys:
        oid, kind, size = stream.readline().split()
        require(kind == b"blob" and int(size) == rows[k][1], k)
        data = stream.read(int(size))
        require(stream.read(1) == b"\n" and sha(data) == rows[k][2], k)
        yield k, data


def restore_one(where, data, n, h):
    require(len(data) == n and sha(data) == h, where)
    where.parent.mkdir(exist_ok=True, parents=True)
    with where.open("xb") as out:
        out.write(data)
        out.flush()
        os.fsync(out.fileno())
    check(where, n, h)


def prepare(root, dest):
    rows = owned(root)
    git("merge-base", "--is-ancestor", BASE, "origin/codex/m6-surface-ambiguity-research")
    require(len(dict(git_blobs(rows))) == 663, "missing Git objects")
    files = {}
    for k, (op, n, h) in rows.items():
        p = file_at(root, k)
        s = check(p, n, h)
        files[k] = [allocated(p), s.st_ino, s.st_mtime_ns]
    archive = dest / "recovery.zip"
    with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_LZMA) as z:
        for k, (op, n, h) in rows.items():
            if op == "pack" and h not in z.NameToInfo:
                z.write(file_at(root, k), h)
    plan = dict(root=str(root), base=BASE, archive_sha256=digest(archive), archive_bytes=archive.stat().st_size,
                archive_allocation=allocated(archive), original_allocation=sum(a[0] for a in files.values()),
                original_bytes=sum(a[1] for a in rows.values()), files=files)
    verify_archive(dest, plan, rows)
    print("Reviewed", len(files), "allocation", plan["original_allocation"], "archive", plan["archive_allocation"])
    print("Plan SHA256", write(dest/"plan.json", plan))


def verify_archive(dest, plan, rows):
    archive = dest / "recovery.zip"
    require(digest(archive) == plan["archive_sha256"], "recovery.zip")
    with zipfile.ZipFile(archive) as z:
        expected = {h:n for op, n, h in rows.values() if op == "pack"}
        require(len(expected) == len(z.namelist()) and set(z.namelist()) == set(expected), archive)
        for h, n in expected.items():
            require(z.getinfo(h).file_size == n and sha(z.read(h)) == h, h)
    return dict(git_blobs(rows))


def run(root, dest, action, pin, target):
    rows = owned(root)
    plan = locked(safe(dest, "plan.json"), pin)
    require(plan["root"] == str(root) and plan["base"] == BASE and set(plan["files"]) == set(rows), "scope")
    blobs = verify_archive(dest, plan, rows)
    if action == "restore":
        require(target is not None and target.is_absolute() and not target.exists(), "new restore path required")
        target.mkdir()
        with zipfile.ZipFile(dest/"recovery.zip") as z:
            for k, (op, n, h) in rows.items():
                if op != "cache":
                    restore_one(safe(target, k), blobs[k] if op == "git" else z.read(h), n, h)
        print("Restored in new folder", len(rows)-4)
        return
    if action == "check":
        retained, gone, size = 0, 0, 0
        for k, (n,h) in raw(root):
            p = root/k
            if k in rows and not p.exists():
                gone += 1
                continue
            check(p, n, h, single=False)
            retained += 1
            size += n
        missing = [k for k in rows if not file_at(root,k).exists()]
        print(json.dumps(dict(archived_or_git=gone, kept_verified=retained, kept_bytes=size,
                              absent=len(missing), present=len(rows)-len(missing))))
        return
    require(action == "apply" and not (dest/"retired.json").exists(), "already processed")
    pending = {}
    for k,(op,n,h) in rows.items():
        p = file_at(root,k)
        s = check(p,n,h)
        require(plan["files"][k] == [allocated(p), s.st_ino, s.st_mtime_ns], p)
        pending[k] = p
    dirs, removed = set(), []
    with (dest/"retired.jsonl").open("x", encoding="utf8") as journal:
        for k,p in pending.items():
            op,n,h = rows[k]
            s = check(file_at(root,k), n, h)
            require([s.st_ino, s.st_mtime_ns] == plan["files"][k][1:], k)
            if op == "cache":
                dirs.add(p.parent)
            else:
                for d in p.parents:
                    if d == root/k.split("/")[0]:
                        break
                    dirs.add(d)
            p.unlink()
            require(not p.exists(), k)
            removed.append(k)
            journal.write(json.dumps([k,op,n,h]) + "\n")
            journal.flush()
    empty = []
    for d in sorted(dirs, key=lambda t: -len(t.parts)):
        if (d.is_relative_to(root) and len(d.relative_to(root).parts) >= 2 and
                safe(root, d.relative_to(root).as_posix()) == d) or (
                d.name == "__pycache__" and safe(WORK, d.relative_to(WORK).as_posix()) == d):
            if d.is_dir() and not any(d.iterdir()):
                d.rmdir()
                empty.append(str(d))
    results = dict(plan_sha256=pin, removed=len(removed), empty_dirs=len(empty),
                   bytes=sum(rows[k][1] for k in removed),
                   allocation=sum(plan["files"][k][0] for k in removed),
                   archive_allocation=allocated(dest/"recovery.zip"))
    write(dest/"retired.json", results)
    print(json.dumps(results))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["prepare","apply","check","restore"])
    parser.add_argument("runs", type=Path)
    parser.add_argument("receipts", type=Path)
    parser.add_argument("--plan-sha256")
    parser.add_argument("--target", type=Path)
    args = parser.parse_args()
    root, dest = args.runs, args.receipts
    require(root.is_absolute() and root.is_dir() and dest.is_absolute() and dest.is_dir(), "absolute directories")
    require(root.resolve() == root and dest.resolve() == dest and dest.parent == root and
            dest.name.startswith("STORAGE-CLEANUP-M6-"), "receipt location")
    if args.action == "prepare":
        prepare(root, dest)
    else:
        run(root, dest, args.action, args.plan_sha256, args.target)


if __name__ == "__main__":
    main()
