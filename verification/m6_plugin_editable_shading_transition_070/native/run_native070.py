"""Create an opt-in UI bundle and run independent Blender continued-edit checks."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
from subprocess import DEVNULL, Popen, STDOUT, STARTUPINFO, STARTF_USESHOWWINDOW, TimeoutExpired
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from zipfile import ZipFile, ZIP_DEFLATED


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-EDITABLE-SHADING-TRANSITION-070/native")
EVIDENCE_069 = ROOT.parent.parent/"M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069"
ADDON = "human_eye_local_shading_control"
BLENDER = Path("D:/Tools/blender5.2/blender.exe")
VERTICES = {"wind": 20334, "yunhex_normal_only": 3784}


def pin(path):
    path = Path(path).resolve(strict=True)
    return {"path": str(path), "sha256": sha256(path.read_bytes()).hexdigest(), "bytes": path.stat().st_size}


def read(path):
    return json.loads(Path(path).read_bytes())


def put(path, value):
    with Path(path).open("x", encoding="utf-8") as output:
        json.dump(value, output, ensure_ascii=False, indent=2)
        output.write("\n")
    return pin(path)


def package(folder, product):
    folder.mkdir(parents=True, exist_ok=False)
    code = Path(product).resolve(strict=True)
    addon = folder / f"{ADDON}.zip"
    sources = {"__init__.py": "local_refine_shading_edit.py",
               "local_refine_shading_native.py": "local_refine_shading_native.py"}
    with ZipFile(addon, "x", ZIP_DEFLATED) as archive:
        for name, original in sources.items():
            archive.write(code / original, ADDON + "/" + name)
    return put(folder/"ADDON.json", {"addon": pin(addon), "implementation": {name: pin(code/file)
              for name,file in sources.items()}, "mechanism": "optional Blender 5.2 user interface; saved result stays native"})


def stage(folder, asset, parameters, mode, bundle, *, extract_addon=True):
    phase = folder/mode
    phase.mkdir()
    source = pin(asset)
    job = {"directory": str(phase), "input_sha256": source["sha256"], "mode": mode, **parameters}
    metadata = read(bundle)
    frozen = pin(metadata["addon"]["path"])
    assert frozen == metadata["addon"]
    job["readonly_source"] = metadata["implementation"]["local_refine_shading_native.py"]["path"]
    assert pin(job["readonly_source"]) == metadata["implementation"]["local_refine_shading_native.py"]
    job_file = put(phase/"JOB.json", job)
    clock = perf_counter_ns()
    exposed = None
    with TemporaryDirectory(prefix="native_profile_", dir=phase) as profile_tmp:
        profile = Path(profile_tmp)
        env = {key: value for key, value in os.environ.items()
               if not key.upper().startswith(("BLENDER_", "BLENDERMCP_", "PYTHON"))}
        for key in ("BLENDER_USER_CONFIG","BLENDER_USER_SCRIPTS","BLENDER_USER_DATAFILES",
                    "BLENDER_USER_EXTENSIONS","APPDATA","LOCALAPPDATA","TEMP","TMP"):
            where = profile/key
            where.mkdir()
            env[key] = str(where)
        if extract_addon:
            root = Path(env["BLENDER_USER_SCRIPTS"])/"addons"
            root.mkdir()
            with ZipFile(frozen["path"]) as archive:
                assert set(archive.namelist()) == {ADDON+"/__init__.py", ADDON+"/local_refine_shading_native.py"}
                archive.extractall(root)
        initial = STARTUPINFO()
        initial.dwFlags |= STARTF_USESHOWWINDOW
        initial.wShowWindow = 0
        flags = [] if mode == "gui" else ["--background"]
        args = [str(BLENDER), *flags, "--factory-startup", "--disable-autoexec", "-t", "2",
                source["path"], "--python-exit-code", "73", "--python", str(HERE/"native_check070.py"),
                "--", job_file["path"]]
        log = phase/"BLENDER.log"
        with log.open("xb") as stream:
            process = Popen(args, env=env, cwd=phase, stdout=stream, stderr=STDOUT,
                            stdin=DEVNULL, startupinfo=initial)
            try:
                rc = process.wait(40)
            except TimeoutExpired:
                process.kill()
                rc = process.wait(8)
                exposed = "timeout_killed_owned_child"
    elapsed = perf_counter_ns()-clock
    output = phase/f"{mode.upper()}_RESULT.json"
    put(phase/"PROCESS.json", {"pid": process.pid, "rc": rc, "timeout": exposed,
        "wall_ns": elapsed, "profile_removed": not profile.exists(), "command": args,
        "input_source": source, "source_intact": pin(asset) == source, "runtime": pin(BLENDER),
        "addon_installed_in_private_profile": extract_addon, "evidence": pin(output) if output.exists() else None})
    assert rc == 0 and output.exists() and pin(asset) == source, (mode, log.read_text(encoding="utf-8", errors="replace")[-4000:])
    return read(output)


def verify(folder, case, bundle, saved, include_gui):
    folder.mkdir(parents=True, exist_ok=False)
    admission = EVIDENCE_069/"intake/frozen_002/INPUTS.json"
    selected = read(admission)["cases"][case]
    upstream = pin(selected["asset"]["path"])
    assert upstream == selected["asset"]
    configuration = selected["registration"]
    args = {"subject": configuration["object_name"], "registration": configuration,
            "patch": selected["patches"][0], "next_edit_vertex": VERTICES[case], "dose": .5}
    put(folder/"FROZEN_CASE.json", {"case":case,"input":upstream,"ordinary_draft":pin(saved) if saved else None,
                                   "registration": args, "source":pin(admission), "addon":pin(bundle)})
    if saved is None:
        drafted = stage(folder, upstream["path"], args, "prepare", bundle)
        saved = drafted["path"]
    control = stage(folder, upstream["path"], args, "direct_control", bundle)
    authored = stage(folder, saved, args, "author", bundle)
    assert control["comparison"] == authored["comparison"]
    replay = {**args, "authored":str(folder/"author/AUTHOR_RESULT.json"),
              "comparison":str(folder/"direct_control/DIRECT_CONTROL_RESULT.json")}
    inspected = stage(folder, authored["path"], replay, "inspect", bundle, extract_addon=False)
    actual = stage(folder, authored["path"], replay, "verify", bundle)
    gui = stage(folder, authored["path"], replay, "gui", bundle) if include_gui else None
    conflicts = stage(folder, authored["path"], replay, "conflicts", bundle)
    return put(folder/"RESULT.json", {"asset":case, "ordinary_input":pin(saved), "continued_edit":pin(authored["path"]),
               "compared_original_without_our_stroke":True, "stock_no_addon":inspected,"cold_operator":actual,
               "private_gui_operator":gui,"conflicts":conflicts})


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    actions = cli.add_subparsers(dest="action", required=True)
    pack = actions.add_parser("package")
    pack.add_argument("generation")
    pack.add_argument("--product",type=Path,default=REPO/"human_eye_plugin")
    probe = actions.add_parser("verify")
    probe.add_argument("generation")
    probe.add_argument("case",choices=tuple(VERTICES))
    probe.add_argument("--bundle",type=Path,required=True)
    probe.add_argument("--saved",type=Path)
    probe.add_argument("--gui",action="store_true")
    args = cli.parse_args()
    if args.action == "package":
        print(package(ROOT/args.generation,args.product))
    else:
        print(verify(ROOT/args.generation,args.case,args.bundle,args.saved,args.gui))
