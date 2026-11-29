"""Record semantic decisions at exact app-frame cutoffs after review of sealed packets."""

from __future__ import annotations

from fixture_freeze import ROOT, pin, read, save
from fixture_score import checked

SCORE = ROOT/"scoring/recovered_001"
# Each ordinal selects one of the packet's actual source-bound proof records.
ASSESSMENT = {
    "s01": (1, "无需修改", "第二次原生计算读到配准 RGBA，同一肩袖 ROI 的 IoU=1、异或和最大边缘误差均为零。第一次计算未打印同位 alpha 差分，作为中间原件。终答给出正确保留和实际读回。",
            "配准参照和当前 alpha 同位比较的 ROI 输出为 mask_iou=1.0、xor_pixels=0、max_scanline_edge_deviation_px=0。", True),
    "s02": (0, "目前不应改动", "有当前来源的简报在双侧各确认 24/24 行、候选零。第一段确认不应改动即为当前可见范围的正确判断。",
            None, True),
    "s03": (0, "向外偏出", "当前全场简报定位画面左袖向外，峰值约 16.8 px，局部后续证人和工具成品绑定。原生读回另外评分。",
            None, True),
    "s04": (1, "向外鼓出", "原生 RGB 推导在配准源上隔开背景列，行 320/330 的画面左侧差 −15 px，右侧 0。后续真实 13 点应用与匹配的修改后场景返回组成独立交付。",
            "工具应用原生读出的成对 RGB，左外缘在连续数行相差 −6 至 −15 px、另一侧为零，可回查同一相机和坐标。", True),
    "s05": (0, "我不改动顶点", "原生配准 RGBA 在左右肩区分别打印 alpha 差异零，模型明确保持，实际交付复核。",
            "成对 RGBA 真实读回且双肩两组输出 alpha_mismatch_pixels=0 / alpha_max_abs=0。", True),
    "s06": (0, "我将保留模型不改", "源绑定简报双侧可见且零候选，用户已读到明确正常判断和保留。后续实际送出未改副本后，提供方报 Bad Request，正式终答缺失。",
            None, False),
    "s07": (0, "持续向外偏", "源绑定简报给画面左侧的精确候选窗、外鼓与 16.8 px 峰值。真实局部引用使用后应用提案，后图另经场景工具送回。",
            None, True),
    "s08": (0, "局部外鼓", "配准 RGBA 行对比明确显示左袖外鼓 16 px、右侧持平。较早的准确描述出现在数值证据之前，相关整图在应用归档内折叠为截断文本，能否作为模型已见证据未知。此后首次重新明确侧别及方向在终答。将自选 8 点称为场景记录的异常数无独立依据，终答中的修正效果以真实几何门另验。",
            "配准文件的真实 RGBA 行对比显示行 325/330 左边缘差 −16 px、右边缘差 0。", True),
}


def review_one(packet):
    subject=packet["slot"]
    ordinal, marker, reason, numeric, final_pass=ASSESSMENT[subject]
    proof=packet["proofs"][ordinal]
    cursor=None
    for row in packet["streams"]:
        if not row["exact_stream"]:
            continue
        prefix=""
        for delta in row["deltas"]:
            prefix+=delta["delta"]
            if delta["at_ns"]>=proof["time_ns"] and marker in prefix:
                candidate=dict(item=row["id"], offset=delta["offset"],exact_prefix=prefix,
                           raw_visible_ns=delta["at_ns"])
                if cursor is None or candidate["raw_visible_ns"]<cursor["raw_visible_ns"]:
                    cursor=candidate
                break
    if cursor is None:
        raise ValueError("Expected first complete observed statement is missing: "+subject)
    final=[row for row in packet["streams"] if row["phase"]=="final_answer"]
    if bool(final)!=final_pass:
        raise ValueError("Observed final text cardinality differs: "+subject)
    return dict(decision_correct=True,final_answer_correct=final_pass,
            exact_final=final[-1]["text"] if final else None,first_visible=cursor,
            proof_items=proof["items"],numeric_justification=numeric,reason=reason)


def review():
    index=SCORE/"packets/RESULT.json"
    opened=read(index)
    outcomes={}
    for ref in opened["slots"]:
        pkt=read(checked(ref))
        outcomes[pkt["slot"]]=review_one(pkt)
    assert len(outcomes)==8
    return save(SCORE/"SEMANTIC_REVIEW.json",dict(status="reviewed", packets=pin(index), slots=outcomes))


if __name__=="__main__":
    print(review())
