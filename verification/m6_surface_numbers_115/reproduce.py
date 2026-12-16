"""Rebuild and run the isolated read-only 115 controls. No live desktop connection."""
from argparse import ArgumentParser
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
import time
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
KIT = HERE.parent/"m4_m6_current_point_113"
PY = [sys.executable, "-IB"]
SOURCE = "e8b6e610b68460105093eedc1f81c74b58a9ef0c"
JOINT = "5fb5f6f099ede37d61d4e6801d9e928afd1be3c0"
SOURCE_HASH = "ee9c392af49a780e195fd3bcfc64eecf0ec68562cc0fce7f30852e3a861eed72"
JOINT_HASH = "ad23626e82f477ac371a74ab28a575eaed18bb396e19fbe5901a3bf591929db9"
JOINT_KIT = "7a81603a04fd2630f9fc7df59c7c4f415e28904b0e92587ba8c4a661adaa9551"


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def pin(path):
    data = path.read_bytes()
    return dict(path=str(path.resolve(strict=True)), bytes=len(data), sha256=sha256(data).hexdigest())


def save(path, obj):
    with path.open("xb") as stream:
        stream.write(json.dumps(obj, allow_nan=False, sort_keys=True).encode())
    return pin(path)


def execute(folder, command, cwd=ROOT):
    folder.mkdir(exist_ok=False)
    log = folder/"OUTPUT.log"
    started = time.perf_counter()
    with log.open("xb") as stream:
        proc = subprocess.Popen(list(map(str,command)), cwd=cwd, stdout=stream, stderr=subprocess.STDOUT,
                                creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        code = proc.wait()
    result = dict(pid=proc.pid, code=code, seconds=time.perf_counter()-started, sha256=pin(log)["sha256"])
    save(folder/"EXIT.json", result)
    print(folder.parent.name, folder.name, code, round(result["seconds"], 3), flush=True)
    require(code == 0, str(log))
    return log


def owner(directory, archive, commit, identity):
    """Install a verified local kit in a new private directory only."""
    raw = archive.read_bytes()
    if commit == JOINT:
        require(sha256(raw).hexdigest() == JOINT_KIT, "expected_joint_115_r1")
    bundle = directory/"private kit"
    bundle.mkdir(exist_ok=False)
    with ZipFile(BytesIO(raw)) as pack:
        for name in pack.namelist():
            require(name == Path(name).name and ":" not in name and name not in (".",".."), "member")
            with (bundle/name).open("xb") as f:
                f.write(pack.read(name))
    key = pin(bundle/"KIT.json")["sha256"]
    log = execute(directory/"setup", PY+[bundle/"setup_owner.py",key,directory/"runtime files"], bundle)
    installed = json.loads(log.read_bytes())
    path = Path(installed["path"])
    require(installed == pin(path), "receipt")
    record = json.loads(path.read_bytes())
    require(record["source_sha256"] == identity and record["kit_sha256"] == key, "runtime")
    deployment = directory/"DEPLOYMENT.json"
    save(deployment, dict(commit=commit, installation=installed, kit=str(bundle), kit_sha256=key, package=pin(archive)))
    return deployment, installed


def build(folder):
    folder.mkdir()
    output = folder/"build"
    version = "9.7.2+m6numbers115.r1"
    execute(folder/"package", PY+[HERE.parent/"build_candidate_release.py","--version",version,"--output",output])
    ident = json.loads((output/"BUILD.json").read_bytes())["runtime_identity"]
    require(ident["source_sha256"] == SOURCE_HASH, "wrong_build")
    wheel, = output.glob("*.whl")
    with ZipFile(wheel) as z:
        data = {f"human_eye_plugin/{p}":sha256(z.read("human_eye_plugin/"+p)).hexdigest()
                for p in ("plugin.json","mcp_config.json","local_refine_skill.md")}
        require(all(z.read(r["path"]) == (ROOT/r["path"]).read_bytes() for r in ident["source_files"]), "wheel")
    save(folder/"SEED.json",dict(version=version, wheel=pin(wheel), members=ident["source_files"],
                               source_sha256=SOURCE_HASH, package_data=data))
    archive = folder/"review.zip"
    execute(folder/"kit", PY+[KIT/"package_owner.py",folder/"SEED.json",archive])
    return owner(folder,archive,SOURCE,SOURCE_HASH)


def generate(folder, binary, installed):
    folder.mkdir()
    plan = save(folder/"BUILD_PLAN.json", dict(installation=installed,blender=pin(binary),
                                              generator=pin(HERE/"generate.py")))
    log = execute(folder/"generator", [binary, "--background", "--factory-startup", "--disable-autoexec",
                                      "--python-exit-code","17","--python",HERE/"generate.py","--",
                                      folder,plan["sha256"]],folder)
    recorded = json.loads((folder/"current"/"CAPTURE.json").read_bytes())
    entry = json.loads((log.parent/"EXIT.json").read_bytes())
    require(recorded["pid"] == entry["pid"] and b"Blender quit" in log.read_bytes(), "generator_closure")
    save(folder/"CLOSED.json",dict(pid=entry["pid"],binary=pin(binary),returncode=0,log=pin(log)))


def exercise(plans,live):
    lock = pin(plans/"LOCK.json")
    index = json.loads((plans/"LOCK.json").read_bytes())
    require(pin(HERE/"live_numbers.py") == index["driver"], "launcher")
    live.mkdir()
    for name in index["order"]:
        job = index["jobs"][name]
        execute(live/(name+"_log"),PY+[HERE/"live_numbers.py",job["path"],job["sha256"],live/name])
    return [plans, lock["sha256"], live]


def main():
    require(sys.flags.isolated and sys.dont_write_bytecode, "use python -IB")
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--blender",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--joint",type=Path,help="Optional exact 115 joint r1 kit")
    args = parser.parse_args()
    binary = args.blender.resolve(strict=True)
    path = args.out.resolve()
    require(args.blender.is_absolute() and binary.is_file() and args.out.is_absolute()
            and not path.is_relative_to(ROOT), "private_output_and_absolute_paths_required")
    if args.joint:
        require(pin(args.joint)["sha256"] == JOINT_KIT, "wrong_joint_kit")
    path.mkdir(exist_ok=False)
    deployment, installed = build(path/"bundle")
    sources, plans, live = path/"sources",path/"plans",path/"live"
    generate(sources,binary,installed)
    execute(path/"prepare",PY+[HERE/"plans.py",sources,deployment,plans])
    groups = exercise(plans,live)
    if args.joint:
        secondary = path/"joint"
        secondary.mkdir()
        pilot, _ = owner(secondary,args.joint.resolve(strict=True),JOINT,JOINT_HASH)
        extra = path/"jointplans"
        execute(path/"prepare_joint",PY+[HERE/"assisted_plans.py",plans/"LOCK.json",groups[1],pilot,extra])
        groups += exercise(extra,path/"jointlive")
    checked = path/"audit"/"CHECKED.json"
    execute(path/"check",PY+[HERE/"verify_records.py",path/"audit",*groups])
    execute(path/"screen",PY+[HERE/"build_view.py",live,path/"jointlive",checked,pin(checked)["sha256"],
                               path/"VIEW.html"])
    print((path/"audit"/"SUMMARY.json").read_text("utf8"))


if __name__ == "__main__":
    main()
