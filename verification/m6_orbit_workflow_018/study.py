"""Freeze a blinded pair, run each approved local consumer once and collect saved endpoints."""
import argparse
import json
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
from native import BASE,CYCLE,HERE,PLAN_COMMIT,PRIVATE,PYTHON,SOURCE,SOURCE_SHA,artifact,read,render_views,write
from adapter import load_state,save_readback
from bridge import prepare
from consumer import execute, valid_plan

SEED=PRIVATE/"shared"
PLAN=HERE/"PLAN.json"
EXEC=HERE/"EXECUTION_FREEZE.json"

PROMPT="""请完成眼眶局部修复。以共同输入图的画面方向为准，修右侧橙框内眼眶的异常凹陷；左侧蓝框是同一角色的健康参考。先用工具读取修前彩图、当前版本和公开几何。保留眼睑开口、眉鼻、发边、贴图和其他脸形。只改公开可改 ID，遵守单次与累计坐标预算。可以自行用 NumPy/SciPy 计算或用当前公开工具预览。用真实图检查候选，再明确提交选定载荷并调用保存回读工具。若无法改进，也可提交零改并回读。完成后用中文简短说明实际提交了什么。仅使用当前会话工具。"""


def register(preflight):
    started=time.perf_counter()
    if subprocess.check_output(["git","rev-parse","HEAD"],cwd=HERE).decode().strip()!=BASE:
        raise ValueError("wrong_experiment_baseline")
    if not preflight.is_relative_to(PRIVATE) or read(preflight)["status"]!="pass":
        raise ValueError("two_real_stdio_preflights_required")
    qualification=PRIVATE/"consumer_qualification"/"LATEST.json"
    if read(qualification)["status"]!="pass" or read(PRIVATE/"NUMERIC_PREFLIGHT.json")["status"]!="candidate":
        raise ValueError("local_runtime_and_geometric_support_required")
    if artifact(SOURCE)["sha256"]!=SOURCE_SHA:
        raise ValueError("starting_asset_identity_changed")
    prompt_path=PRIVATE/"PROMPT.txt"
    with prompt_path.open("x",encoding="utf8",newline="\n") as pipe:
        pipe.write(PROMPT+"\n")
    random=secrets.SystemRandom()
    methods=["native","m6"]
    random.shuffle(methods)
    labels=dict(zip(("1","2"),methods,strict=True))
    opaque={method:"x"+secrets.token_hex(5) for method in methods}
    random.shuffle(methods)
    sequence=[dict(cell_id=opaque[method], route=method) for method in methods]
    assign=write(PRIVATE/"ASSIGNMENT.json",dict(nonce=secrets.token_hex(32),blind_labels=labels,
                                              opaque_cells=opaque,sequence=sequence))
    plan=write(PLAN,dict(cycle_id=CYCLE,base=BASE,planning_commit=PLAN_COMMIT,sequence=sequence,
        adapter="adapter.py",bridge="bridge.py",frozen_preflight=artifact(preflight),assign=assign,
        common_prompt=artifact(prompt_path),
        consumer=dict(model="gpt-6.1-sol",reasoning_effort="medium",max_tool_calls=18,
                      max_session_seconds=600,python_timeout_s=60,python_output_chars=12000),
        technical_budget=dict(approved_vertex_only_scope=True,paid_API=0,new_deployment=0,training=0)))
    stable=[plan,artifact(prompt_path),artifact(preflight),artifact(qualification)]
    stable.extend(artifact(path) for path in sorted(HERE.glob("*.py")))
    for row in sequence:
        name=row["cell_id"]
        case=PRIVATE/"consumer_cases"/name
        session=PRIVATE/"sessions"/name
        step=time.perf_counter()
        case.mkdir(parents=True,exist_ok=False)
        (case/"work").mkdir()
        for file in ("task.json","input.npz"):
            shutil.copyfile(SEED/file,case/file)
        shutil.copytree(SEED/"images",case/"images")
        prepare(case,session,HERE/"adapter.py")
        write(session/"PREPARATION.json",dict(wall_s=time.perf_counter()-step,
            initial_version=0,initial_state=artifact(session/"state.json"),
            empty_candidate_cache=True))
        stable.extend(artifact(file) for file in sorted(case.rglob("*")) if file.is_file())
    write(EXEC,dict(cycle_id=CYCLE,status="ready",sequence=sequence,files=stable,
        authorizations=[dict(row,allow_model_launch=True) for row in sequence]))
    write(PRIVATE/"RUN_REGISTRATION.json",dict(wall_s=time.perf_counter()-started,
        experiment_freeze=artifact(EXEC),initial_asset=artifact(SOURCE)))


def finalize_cell(row, record, started):
    cell=row["cell_id"]
    session=PRIVATE/"sessions"/cell
    folder=PRIVATE/"final"/cell
    folder.mkdir(parents=True,exist_ok=False)
    finish=save_readback(session)
    latest=load_state(session)
    frame_specs=read(SEED/"BUNDLE.json")["views"]
    views=render_views(finish["saved_model"],folder/"frames",[spec for spec in frame_specs
                    if spec["name"] in ("front","angled")])
    if not finish["independently_reopened"]:
        state="independent_readback_failed"
    elif not latest["operations"]:
        state="no_saved_edit"
    elif finish["technical"]["changed_points"]==0:
        state="saved_zero_edit"
    elif not record.get("valid_model_completion"):
        state="saved_edit_in_incomplete_session"
    else:
        state="saved_nonzero_and_completed"
    write(folder/"FINAL.json",dict(cell_id=cell,status=state,state=latest,
        native_finish=finish,frames=views,after_consumer_wall_s=time.perf_counter()-started,
        consumer_result=artifact(PRIVATE/"consumers"/cell/"CONSUMER.json")))


def run():
    plan=valid_plan()
    for row in plan["sequence"]:
        cell=row["cell_id"]
        full=PRIVATE/"consumers"/cell/"CONSUMER.json"
        final=PRIVATE/"final"/cell/"FINAL.json"
        if final.exists():
            continue
        record=read(full) if full.exists() else execute(cell)
        started=time.perf_counter()
        try:
            finalize_cell(row,record,started)
        except Exception:
            import traceback
            recovery=PRIVATE/"final"/cell/"endpoint_failure.log"
            recovery.parent.mkdir(parents=True,exist_ok=True)
            with recovery.open("x",encoding="utf8") as handle:
                handle.write(traceback.format_exc())
            if not record["safe_to_continue"]:
                raise
    existing=[(PRIVATE/"final"/row["cell_id"]/"FINAL.json").is_file() for row in plan["sequence"]]
    print(json.dumps(dict(cycle_id=CYCLE,retained_cells=len(existing),endpoint_records=sum(existing))))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preflight",type=Path)
    parser.add_argument("--run",action="store_true")
    options=parser.parse_args()
    if options.preflight:
        register(options.preflight.resolve(strict=True))
    if options.run:
        run()
