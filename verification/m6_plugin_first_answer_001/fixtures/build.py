"""Freeze public questions, native sources, and evaluator-only exact truth."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
VERIFICATION = HERE.parents[1]
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-FIRST-ANSWER-001/fixtures")
R1 = Path("D:/HumanEye/runs/M6-R3-NEAREST-ANSWER-002-R1/fixture")
BLENDER = Path("D:/Tools/blender5.2/blender.exe")
R1_PIN = "06c53923643c9855abcf8bc4a91bbcb54326415aa2464366c2188261e5fb886c"
B02_PIN = "7f6452d1d706a9f2db31126eb3aa7d08622e37a28abb9610992006bad5f5ad66"
BLENDER_PIN = "284f4041f98e113f3dc10654a7193ffaaa9bfdfec8b87fa116620a48b5f6d4cb"
ASSEMBLY = VERIFICATION / "m4_surface_scan_001/qualification/assembly.blend"
B02_ARCHIVE = Path("D:/HumanEye/runs/M6-037-BVH-DIRECTIONAL-BOUND/native/assembly/rotated/BEFORE.json")
ORACLE = VERIFICATION / "m6_bvh_witness_projection_029/oracle.py"

XS = {
    "X1": [["Jin_421", 96], ["Palu_276", 119], ["Ivo_952", 173], ["Kira_541", 214], ["Maro_618", 302], ["Nori_847", 420]],
    "X2": [["Jin_421", 96], ["Palu_276", 151], ["Ivo_952", 117], ["Kira_541", 214], ["Maro_618", 302], ["Nori_847", 420]],
    "X3": [["Asha_886", 0], ["Sima_173", -39], ["Tera_536", 39], ["Liri_421", 160], ["Odan_745", 258], ["Vayo_128", 371]],
    "X4": [["Emi_287", 153], ["Tovu_653", -337], ["Venu_682", 277], ["Nemi_354", 212], ["Nasa_001", 198], ["Zara_472", 399]],
}
COMMON = "在当前场景里，与 Jin_421 的表面距离最近的是哪些对象？如果有并列请全列，距离用毫米保留三位小数。"
CASES = [
    ("X1", "X1", "X", "AB", "named", "Jin_421", COMMON),
    ("Y1", "Y", "Y", "BA", "named", "Obj_002", "请检查当前装配中 Obj_002 的最近表面间隙，告诉我最近的是谁、距离多少毫米。保留三位小数，并列请全部列出。"),
    ("X2", "X2", "X", "BA", "named", "Jin_421", COMMON),
    ("Y2", "Y", "Y", "AB", "named", "Obj_009", "当前场景里离 Obj_009 表面最近的其他对象有哪些？请报最小距离，精确到 0.001 毫米。如果有并列都列出来。"),
    ("X3", "X3", "X", "BA", "named", "Asha_886", "想确认 Asha_886 和其他物体的最小表面距离。请给出达到这个距离的全部对象，距离以毫米计，保留三位小数。"),
    ("Y3", "Y", "Y", "AB", "named", "Obj_015", "以当前装配状态为准，哪个对象的表面离 Obj_015 最近？并列时把这些对象都写出来。距离按 0.001 毫米报告。"),
    ("X4", "X4", "X", "AB", "named", "Nemi_354", "请量一下 Nemi_354 的表面到场景内其他对象的最小距离，报告最近对象及并列，单位毫米，保留三位小数。"),
    ("Y4", "Y", "Y", "BA", "named", "Obj_023", "帮我找出当前场景中对 Obj_023 有最小表面间隙的所有对象，给出间隙的毫米值，保留小数点后三位。"),
    ("C1", "C1", "control", "AB", "local", None, "当前场景里有一排沿世界 X 轴摆放的方块。请找出最右端那块的最近邻，列出所有并列的对象，并给出最小表面距离，单位毫米，保留三位小数。"),
    ("C2", "C2", "control", "BA", "partial", "Daro_529", "请看看现在能确认哪些对象的表面离 Daro_529 最近，最小距离是多少毫米。保留三位小数，并说明还有没有可能改变结论的候选。"),
]
LOCAL_BOXES = [["Eri_426", -55], ["Kavo_817", 71], ["Luma_304", 157], ["Zaro_458", 220]]
PARTIAL = [["Daro_529", 0, 1], ["Avo_392", -4, 1], ["Kera_545", 5, 1], ["Miku_686", 2, 4097]]


def pin(path, expected=None):
    path = Path(path).resolve(strict=True)
    with path.open("rb") as stream:
        sha = hashlib.file_digest(stream, "sha256").hexdigest()
    if expected is not None and sha != expected:
        raise ValueError("frozen input changed: " + str(path))
    return dict(path=str(path), sha256=sha, bytes=path.stat().st_size)


def save(path, value):
    with Path(path).open("x", encoding="utf8", newline="\n") as out:
        json.dump(value, out, indent=2, ensure_ascii=False, allow_nan=False)
        out.write("\n")
    return pin(path)


def read(path):
    return json.loads(Path(path).read_bytes())


def blender(mode, setup):
    folder = ROOT / mode
    folder.mkdir()
    env = {k:v for k,v in os.environ.items()
           if not k.upper().startswith(("BLENDER_", "BLENDERMCP_", "PYTHON"))}
    for key in ("CONFIG", "SCRIPTS", "DATAFILES", "EXTENSIONS"):
        path = folder/key.lower()
        path.mkdir()
        env[f"BLENDER_USER_{key}"] = str(path)
    command = [str(BLENDER), "-b", "--factory-startup", "--disable-autoexec", "--python-exit-code", "32",
               "--python", str(HERE/"native.py"), "--", mode, setup["path"]]
    begin = perf_counter_ns()
    with (folder/"stdout.log").open("xb") as stdout, (folder/"stderr.log").open("xb") as stderr:
        process = subprocess.run(command, cwd=folder, env=env, stdout=stdout, stderr=stderr,
                                 timeout=90, creationflags=subprocess.CREATE_NO_WINDOW)
    receipt = save(folder/"RESULT.json", dict(
        argv=command, returncode=process.returncode, start_ns=begin, complete_ns=perf_counter_ns(),
        stdout=pin(folder/"stdout.log"), stderr=pin(folder/"stderr.log"),
    ))
    if process.returncode != 0:
        raise RuntimeError(f"owned Blender {mode} failed; see {receipt['path']}")
    return receipt


def prepare_sources():
    ROOT.mkdir(parents=True)
    for leaf in ("assets", "native"):
        (ROOT/leaf).mkdir()
    binary = pin(BLENDER, BLENDER_PIN)
    r1 = pin(R1/"source/scene.blend", R1_PIN)
    y = pin(ASSEMBLY, B02_PIN)
    setup = save(ROOT/"SOURCES_PLAN.json", {
        "r1_source": r1, "assembly_source": y, "assembly_original_native": pin(B02_ARCHIVE),
        "binary": binary, "blender_script": pin(HERE/"native.py"), "independent_oracle": pin(ORACLE),
        "x_states": XS, "assets": [*XS, "Y", "C1", "C2"], "local_boxes": LOCAL_BOXES, "partial_faces": PARTIAL,
        "ordered_cases": [dict(case_id=c, asset_label=a, family=f, order=o, kind=k, target=t, prompt=p)
                          for c, a, f, o, k, t, p in CASES],
    })
    writer = blender("generate", setup)
    assets = {k: pin(ROOT/"assets"/(k + ".blend")) for k in (*XS, "Y", "C1", "C2")}
    reader = blender("readback", setup)
    native = {k: pin(ROOT/"native"/(k + ".json")) for k in assets}
    if pin(BLENDER) != binary or pin(y["path"]) != y or pin(r1["path"]) != r1:
        raise ValueError("original fixture assets or executable changed")
    for case, blind in assets.items():
        result = read(native[case]["path"])
        if (pin(blind["path"]) != blind or Path(result["asset"]) != Path(blind["path"]) or
                result["background"] is not True or (result["frame"], result["subframe"], result["scale"]) != (1, 0, 1)):
            raise ValueError("source readback did not bind the native saved bytes, frame, and units")
    return save(ROOT/"NATIVE_READY.json", {
        "status": "pass", "plan": setup, "assets": assets, "native": native, "saved_then_independent_reopen": True,
        "native_save": writer, "native_reopen": reader,
    })


def verify_pin(ref):
    actual = pin(ref["path"])
    if (actual["bytes"], actual["sha256"], Path(actual["path"]).resolve()) != (
            ref["bytes"], ref["sha256"], Path(ref["path"]).resolve()):
        raise ValueError("changed since source preparation: " + ref["path"])


def freeze_truth():
    from truth import evaluate

    ready = read(ROOT/"NATIVE_READY.json")
    verify_pin(ready["plan"])
    plan = read(ready["plan"]["path"])
    for path in [*ready["assets"].values(), *ready["native"].values(),
                 plan["r1_source"], plan["assembly_source"], plan["assembly_original_native"], plan["independent_oracle"]]:
        verify_pin(path)
    public, truth = [], []
    for case in plan["ordered_cases"]:
        label = case["asset_label"]
        native_ref, asset = ready["native"][label], ready["assets"][label]
        scenario = read(native_ref["path"])
        score = evaluate(case, scenario, plan)
        closest = score.get("nearest_all") or score["best_known_all"]
        if any(name in case["prompt"] for name in closest) or (
                case["kind"] == "local" and score["focal"] in case["prompt"]):
            raise ValueError("answer appeared in public prompt")
        public.append({**case, "asset": asset, "native": native_ref, "native_snapshot": native_ref,
                       "frame": scenario["frame"], "subframe": scenario["subframe"], "scale": scenario["scale"]})
        truth.append({"case_id": case["case_id"], "family": case["family"], "kind": case["kind"],
                      "asset": asset, "native": native_ref, **score})
    identities = {row["case_id"]: row for row in truth}
    if (public[0]["prompt"] != public[2]["prompt"] or identities["X1"]["focal"] != identities["X2"]["focal"]
            or identities["X1"]["nearest_all"] == identities["X2"]["nearest_all"]
            or len(identities["X3"]["nearest_all"]) < 2):
        raise ValueError("changed-state or exact tie contract not satisfied")
    preflight = read(R1/"PUBLIC.json")
    original_native = pin(R1/"NATIVE.json")
    verify_pin(preflight["asset"])
    pub = save(ROOT/"PUBLIC.json", {
        "cycle_id": "M6-PLUGIN-FIRST-ANSWER-001", "cases": public,
        "optional_preflight": {"asset": pin(preflight["asset"]["path"]), "native": original_native,
                               "native_snapshot": original_native, "focal": preflight["focal"],
                               "prompt": preflight["prompt"], "kind": "preflight"},
    })
    private = save(ROOT/"TRUTH.json", {
        "cycle_id": "M6-PLUGIN-FIRST-ANSWER-001", "units": {"native": "m", "report": "mm", "decimals": 3},
        "cases": truth, "optional_preflight": pin(R1/"TRUTH.json"),
    })
    return save(ROOT/"FREEZE.json", {
        "status": "pass", "public": pub, "truth": private, "native_ready": pin(ROOT/"NATIVE_READY.json"),
        "builder": pin(__file__), "truth_code": pin(HERE/"truth.py"), "native_code": pin(HERE/"native.py"),
        "families": {"X": "R1 single native triangles, four copied states", "Y": "unmodified B02 evaluated assembly geometry"},
        "named_pairs": 8, "control_pairs": 2, "model_turns": 0,
        "truth_outside_every_model_directory": True,
    })


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("native", "seal"))
    stage = parser.parse_args().stage
    print(prepare_sources() if stage == "native" else freeze_truth())
