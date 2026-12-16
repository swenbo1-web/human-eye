"""Compare archive, extracted kit, installed distribution, build provenance and Git blobs."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile

REPO=Path(__file__).resolve().parents[2]


def check(value):
    if not value:
        raise ValueError("release_mismatch")


def digest(data):
    return sha256(data).hexdigest()


def verify(root, version):
    manifest = json.loads((root/"PACKAGE.json").read_bytes())
    build=json.loads((root/"build/INSTALL.json").read_bytes())
    installed=json.loads((root/"installed/INSTALL.json").read_bytes())
    archive,=root.glob("*.zip")
    check(build["commit"]==version and len(version)==40 and
          all(c in "0123456789abcdef" for c in version))
    check(manifest["sha256"]==digest(archive.read_bytes()) and manifest["bytes"]==archive.stat().st_size)
    with ZipFile(archive) as f:
        listing=json.loads(f.read("KIT.json"))
        check(manifest["kit_sha256"]==digest(f.read("KIT.json"))==installed["kit_sha256"])
        check(sorted(f.namelist())==sorted(["KIT.json",*listing["files"]]))
        for name in f.namelist():
            check(f.read(name)==(root/"kit"/name).read_bytes())
            if name!="KIT.json":
                check(digest(f.read(name))==listing["files"][name])
        wheel=f.read(listing["wheel"])
    check(digest(wheel)==installed["wheel"]["sha256"]==build["wheel"]["sha256"])
    check(all(build[k]==installed[k] for k in
              ("source_sha256","members","installed","version","package_data","default_changed")))
    check(not installed["default_changed"] and listing["package_data"]==installed["package_data"])
    check(listing["source_sha256"]==build["source_sha256"])
    members={row["path"]:row["sha256"] for row in installed["members"]}
    check(len(members)==len(installed["members"])==listing["installed"])
    data=listing["package_data"]
    repo_blobs={}
    with ZipFile(BytesIO(wheel)) as z:
        check(len(z.namelist())==len(set(z.namelist())) and
              set(members)=={k for k in z.namelist() if k.endswith(".py")})
        for name,h in {**members,**data}.items():
            raw=z.read(name)
            check(digest(raw)==h and raw==(Path(installed["installation"])/name).read_bytes()
                  and raw==(Path(build["installation"])/name).read_bytes())
            repo_blobs[name]=raw
    for name,h in listing["files"].items():
        if name!=listing["wheel"]:
            suffix="KIT.md" if name=="README.md" else name
            repo_blobs["verification/m4_m6_current_point_113/"+suffix]=(root/"kit"/name).read_bytes()
    # batch mode reads exact blob bytes without expanding text filters
    stream=subprocess.check_output(["git","cat-file","--batch"],cwd=REPO,
                                   input="".join(version+":"+p+"\n" for p in repo_blobs).encode())
    file=BytesIO(stream)
    for path,raw in repo_blobs.items():
        key,kind,count=file.readline().split()
        check(kind==b"blob" and int(count)==len(raw) and file.read(len(raw))==raw and file.read(1)==b"\n")
    check(not file.read())
    return dict(manifest,version=listing["version"],commit=version,wheel=digest(wheel),
                sources=len(members),data=len(data),kit_files=len(listing["files"])-1,
                git_blobs=len(repo_blobs),source_sha256=listing["source_sha256"])


if __name__=="__main__":
    print(json.dumps(verify(Path(sys.argv[1]).resolve(strict=True),sys.argv[2]),indent=2))
