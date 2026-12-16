"""Reproducible offline build in an operator-owned, isolated target."""
from pathlib import Path
from zipfile import ZipFile
import hashlib
import json
import runpy
import subprocess
import sys
import tomllib

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from stage import save, need, pin


def build(checkout, destination, commit):
    def git(*args):
        return subprocess.check_output(["git","-C",str(checkout),*args])

    need(git("rev-parse","HEAD").decode().strip()==commit and
         not git("status","--porcelain"), "source_drift")
    spec = tomllib.loads((checkout/"pyproject.toml").read_text(encoding="utf8"))
    builder = runpy.run_path(str(checkout/"verification"/"build_candidate_release.py"))
    sys.path.insert(0, str(checkout))
    from human_eye_plugin.runtime_identity import runtime_identity, check_source_drift
    identity = runtime_identity()
    need(check_source_drift()["compatible"], "runtime_drift")
    members = identity["source_files"]
    project = spec["project"]
    name, data = builder["wheel_bytes"](checkout,members,project,project["version"])
    builder["verify_wheel"](data)
    destination.mkdir(parents=True,exist_ok=False)
    wheel = destination/name
    wheel.write_bytes(data)
    target = destination/"site-packages"
    cmd = [sys.executable,"-IB","-m","pip","--isolated","install","--no-index","--no-deps",
           "--no-compile","--no-cache-dir","--disable-pip-version-check","--target",str(target),str(wheel)]
    with (destination/"PIP.log").open("xb") as log:
        ret=subprocess.run(cmd,cwd=destination,stdout=log,stderr=subprocess.STDOUT,timeout=90)
    need(ret.returncode==0,"install_error")
    tree = {k.split(b"\t",1)[1].decode():k.split(b"\t",1)[0].split()[2]
            for k in git("ls-tree","-r","-z",commit).split(b"\0") if k}
    assets = {}
    with ZipFile(wheel) as archive:
        for rel, raw in builder["package_data"](checkout):
            blob = b"blob " + str(len(raw)).encode() + b"\0" + raw
            need(hashlib.sha1(blob).hexdigest().encode() == tree[rel]
                 and (target/rel).read_bytes() == archive.read(rel) == raw, "wrong_data_"+rel)
            assets[rel] = hashlib.sha256(raw).hexdigest()
        for item in members:
            rel = item["path"]
            read = (target/rel).read_bytes()
            blob = b"blob "+str(len(read)).encode()+b"\0"+read
            need(hashlib.sha1(blob).hexdigest().encode()==tree[rel]
                 and read == archive.read(rel) == (checkout/rel).read_bytes()
                 and hashlib.sha256(read).hexdigest()==item["sha256"], "wrong_install_"+rel)
    check = ("import sys,json;sys.path.insert(0,sys.argv[1]);"
             "from human_eye_plugin.runtime_identity import runtime_identity,check_source_drift;"
             "print(json.dumps([runtime_identity(),check_source_drift()['compatible']]))")
    loaded, valid = json.loads(subprocess.check_output([sys.executable,"-IB","-c",check,str(target)],
                                                       cwd=destination))
    need(valid and loaded["source_sha256"]==identity["source_sha256"] and
         loaded["distribution_version"]==project["version"],"wrong_identity")
    return save(destination/"INSTALL.json",dict(commit=commit,version=project["version"],cmd=cmd,
                wheel=pin(wheel),source_sha256=loaded["source_sha256"],members=members,package_data=assets,
                installed=len(members),installation=str(target),default_changed=False))


if __name__ == "__main__":
    print(json.dumps(build(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3])))
