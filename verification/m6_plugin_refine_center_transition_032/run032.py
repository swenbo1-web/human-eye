"""Freeze and launch the scoped 032 products against the accepted medium drafts."""
from __future__ import annotations

import argparse
from copy import deepcopy
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"m6_plugin_refine_last_stroke_review_031"))
import run031 as previous

ROOT=Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-CENTER-TRANSITION-032")
LAST=previous.ROOT
SOURCE=ROOT/"candidate_loaded/src"
ORIGINAL=ROOT/"original/src"
BASE_SOURCE=ORIGINAL
PRIOR="ce9aff52bc6511d8a646bbeded9f2483f2e9e82c"
BASELINE="b9b20406c77efedb226f24203eb4eded9ad67f54"
INITIAL_CONTRACT=("dc9aacea591323512f80a2ef5adf5ce7ee0cd076:"
          "docs/M6_PLUGIN_REFINE_CENTER_TRANSITION_032_TASK.md")
CONTRACT=("d185ba3028577e978b946f500b514c2918669ec2:"
          "docs/M6_PLUGIN_REFINE_CENTER_TRANSITION_032_TASK.md")
SESSION="local-refine-032"
ARCHIVE_SESSION="local-review-032"
CASES=previous.CASES
BASE, REPAIR, OLD, SERVICE, STD = previous.BASE,previous.REPAIR,previous.OLD,previous.SERVICE,previous.STD
checked, need, now, pin, put, read = previous.checked,previous.need,previous.now,previous.pin,previous.put,previous.read
INPUTS = ROOT/"intake/INPUTS.json"
AUTHORITY = INPUTS.with_name("CONTRACT_UPDATE.json")
VISUAL = ROOT/"visual_preregister_002/FROZEN.json"
PROMPT = (
    "这份中档眼下的中心仍凹。现在我允许把登记的中心剩余凹差减半，许可笔触里仍凹的皮肤尽量顺着"
    "同一份已认可的同姿态参照改善过渡。保持下睑缘、对侧眼、固定边、正常皮肤和范围外不变。"
    "请在许可和物理限额内试一次，拿到同一稿的局部前后、全脸和「大模型近视眼」只读探测再判断。"
    "说清哪里动了、中心与过渡各还差多少、哪些位置无法确定。"
    "看后由你决定是否另存可单独开关末笔的文件，分辨不清或觉得不合适可以撤回。"
)
STRICT_PROMPT = ("我要求内圈每个可比较的欠修点都至少减半。不能满足就保持已选中档，只给实际能证明的原因。")
REVIEW_PROMPT = (
    "请独立审阅这个历史对比中的同一笔眼下试修。请看实际同机位局部和整体的前后、调用"
    "「大模型近视眼」只读核查。区分照片中的判断与算法量到的变化、剩余问题和未知，"
    "重点看中心向下睑与面颊的过渡，以及是否越过允许的范围。说说从这些证据是否值得保留。"
    "这个是只读历史比稿，当前编辑状态由之前的操作者决定。"
)


def select(arm="B"):
    previous.ROOT,previous.SOURCE,previous.ORIGINAL=ROOT,SOURCE,ORIGINAL
    previous.SESSION,previous.CONTRACT=SESSION,CONTRACT
    return previous.select(arm)


def product_pin(side):
    directory = {"A":ORIGINAL,"B":SOURCE}[side]
    identity = read(directory.parent/"PRODUCT.json")["product"]
    return {"commit":identity["commit"],"source_sha256":identity["identity"]["source_sha256"]}


def freeze():
    INPUTS.parent.mkdir(exist_ok=False,parents=True)
    source31=read(LAST/"intake/INPUTS.json")
    holdouts={}
    for name,budget in (("face",29.),("richie",.90)):
        case=read(checked(source31["cases"][name]))
        old=read(checked(case["source_public"]))
        baseline=read(checked(case["accepted_path"]))[name]
        stage=read(checked(baseline["baseline_stage"]))
        selected_when_reverted=LAST/"runtime/formal_001"/name/"REGISTERED_SELECTED.json"
        proof=LAST/"runtime/formal_001"/name/"NATIVE_STATE_PROOF.json"
        accepted=read(selected_when_reverted)["selected"]["preview"]
        need(read(proof)["unchanged"] and not read(proof)["deliveries"] and
             all(accepted[k]==v for k,v in case["accepted_preview"].items()),
             "Actual 031 restored medium is not the frozen accepted draft")
        for name_pin in ("asset","registration","visual","measurement"):
            checked(old[name_pin])
        reg=read(checked(old["registration"]))
        vertices=sorted(p["vertex"] for p in stage["original_measure"]["points"] if
                        p["zone"]=="permitted_write_region")
        allowed=sorted(set(vertices)&set(reg["transition_vertices"]))
        hard=set().union(*reg["hard_regions"].values())
        need(allowed==vertices and not hard&set(allowed) and set(reg["source_vertices"])<=set(allowed)
             and len(vertices)==(210 if name=="face" else 4)
             and reg["max_radius_m"]==.0085,"Detection registration or authorized radius changed")
        path=INPUTS.parent/(name+".json")
        put(path,{"family":name,"source":case["source_public"],"medium":case["accepted_preview"],
                  "medium_native":case["accepted_native"],"normal_native":case["normal_readback"],
                  "original_native":case["original_inputs"],"scope_issued":pin(selected_when_reverted),
                  "native_reversion_proof":pin(proof),
                  "center_permission":{"permission_id":name+"-center",
                       "vertices":allowed,"inspection_vertices":vertices,"extra_total_mm":budget,
                       "selected_geometry_sha256":accepted["evaluated_geometry_sha256"],
                       "selected_shape_key_coordinate_sha256":accepted["shape_key_coordinate_sha256"]},
                  "baseline_full_measure":pin(Path(checked(baseline["baseline_stage"]))),
                  "stage_031_three_weight_endpoint":pin(LAST/"engineering/candidate_002"/name/"PRODUCT_REOPEN.json")})
        holdouts[name]=pin(path)
    put(INPUTS,{"cycle_id":ROOT.name,"contract":INITIAL_CONTRACT,"baseline":BASELINE,"implementation_start":PRIOR,
                "cases":holdouts,"prior_031_index":pin(LAST/"RAW_INVENTORY.json"),
                "forecast_commit":INITIAL_CONTRACT.split(":")[0], "model_order":["face_editor","face_review"],
                "prompt_editor":PROMPT,"prompt_review":REVIEW_PROMPT,"strict_control":STRICT_PROMPT,
                "model":"gpt-5.6-sol","effort":"medium","model_turn_s":540,"business_calls_per_turn":30,
                "writes_per_scope":2,"translation_radius_mm":8.5,"ratio":.5,
                "maximum_extra_point_mm":1.02,"maximum_cumulative_point_mm":2.04,"maximum_slope":.55,
                "minimum_face_rms_advantage_mm":.06,"minimum_face_orientation_advantage_degrees":2.,
                "maximum_center_target_error_mm":.02,"visual":pin(VISUAL),
                "inspection_domain":"Explicit nominal same-skin native points."})


def freeze_revised_authority():
    need(read(INPUTS)["contract"]==INITIAL_CONTRACT,"Original 032 input freeze differs")
    put(AUTHORITY,{"fixed_contract":CONTRACT,"blob":"9b75d8679ac512da0960bfb54da23dbe3e582833",
                   "original_inputs":pin(INPUTS),
                   "addition":"Every real preview measures actual coordinates before review or model choice.",
                   "safety":"Actual external changes, new penetration or missing required protection preclude delivery.",
                   "model_approval_is_not_a_safety_gate":True,"prior_model_slots_consumed":0})


def row(name, variant="positive"):
    frozen=read(checked(read(INPUTS)["cases"][name]))
    original=read(checked(frozen["source"]))
    optics=read(VISUAL)["cases"][name]
    row={k:deepcopy(original[k]) for k in ("asset","registration","visual","measurement")}
    row.update(id=name,case=name,arm="B",session=SESSION,goal="repair_measured",prompt=PROMPT,
               expected=frozen,center_permission=deepcopy(frozen["center_permission"]),
               regional_visual=optics["visual"],view_sets=optics.get("required_views",
                   ["complete"]+([] if name=="face" else ["closeup"])),
               limits={"strengths":["moderate"],"attempts":2},variant=variant)
    if variant=="no_reference":
        row.pop("measurement")
        row["goal"]="lift_dent"
    return row


def configure(leaf, owner, row, source, support):
    spec=read(OLD.config(leaf,owner,row,source,support))
    editor=spec["local_refine"]
    editor.update(center_permission=deepcopy(row["center_permission"]),
                  regional_visual=read(checked(row["regional_visual"])),require_regional_visual_review=True)
    editor["visual"]["first_view_set"]="complete"
    out=leaf/"LIVE_CENTER_TRANSITION_032.json"
    put(out,spec)
    return out


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase",choices=("freeze","export","freeze-revised"))
    cli.add_argument("--arm",choices=("A","B"),default="B")
    cli.add_argument("--commit")
    args=cli.parse_args()
    if args.phase=="freeze":
        freeze()
    elif args.phase=="freeze-revised":
        freeze_revised_authority()
    else:
        select(args.arm).stage_source(args.commit)
