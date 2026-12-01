"""Bind a recorded human reading to actual model and native times."""
from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

import run024 as run
from scoring023 import phrase_at


def score(row, mark):
    audit=row.get("audit") or {}
    label={"id":row["id"],"model_terminal":row["status"],"posted":row["observed_turn_submissions"],**mark}
    if "decision_stream" not in audit:
        return label
    actions=audit["product_calls"]
    replies=[op for op in actions if not op.get("error")]
    visible=audit["decision_stream"]
    t=phrase_at(visible,mark.get("decision_phrase"))
    numbers=[x.get("provider_back_ms") for x in replies
             if x["op"]=="measure" and x["status"] in {"measured","target_depth_unknown"}]
    pictures=audit["images_first_received_ms"]
    impacts=[c["model_evidence_ms"] for c in audit["actual_calls"]
             if c.get("view_set")=="impact" and c.get("model_evidence_ms") is not None]
    selected=audit.get("actual_delivery") or {}
    media_calls=[c for c in audit["actual_calls"] if c.get("model_content") is not None]
    usage=(audit.get("usage") or {}).get("total") or {}
    valid=Counter((x["op"],x["status"]) for x in actions if "status" in x)
    exact_selected=selected.get("matching_model_images",[])
    targets={
        "measure":min(numbers, default=None),
        "local":max((pictures[r] for r in ("front_before","front_preview","target_angle_before","target_angle_preview")),
                    default=None) if all(r in pictures for r in ("front_before","front_preview","target_angle_before","target_angle_preview")) else None,
        "impact":min(impacts, default=None),
        "portrait":max(pictures["portrait_before"],pictures["portrait_preview"]) if "portrait_before" in pictures and "portrait_preview" in pictures else None,
        "saved_preview_shown":min((r[0] for r in exact_selected),default=None),
    }
    required=[targets[key] for key in mark.get("required",[])]
    supported=t is not None and bool(required) and all(s is not None and s<=t for s in required)
    return {**label,"first_marked_choice_ms":t,
        "decision_support_ms":required, "first_supported_decision_ms":t if supported else None,
        "first_meaningful_measure_ms":targets["measure"],
        "first_local_ms":targets["local"],"first_full_face_ms":targets["portrait"],"first_impact_ms":targets["impact"],
        "image_count_model":sum(len(c["pictures"]) for c in media_calls),
        "image_bytes_model":sum(c["image_bytes"] for c in media_calls),
        "ordinary_calls":len(actions),
        "tool_errors":sum(bool(a.get("error")) for a in actions),
        "preview_requests":sum(x["op"]=="preview" for x in actions),
        "preview_writes":valid[("preview","previewed")],
        "actual_reverts":valid[("revert","reverted")],
        "actual_commit_replies":valid[("commit","saved")],
        "separate_reopen_ok":selected.get("status")=="verified",
        "final_ms":audit["final_ms"],"terminal_ms":audit["turn_end_ms"],"total_ms":audit["total_ms"],
        "usage":usage,"process_costs":audit.get("process_costs"),"model_payload_source":row["receipt"]}


def summarize(audit, grades, out):
    doc, reading=run.read(audit), run.read(grades)
    mark={row["id"]:row for row in reading["rows"]}
    rows=[score(r, mark[r["id"]]) for r in doc["rows"]]
    usage=Counter()
    for row in rows:
        usage.update(row.get("usage") or {})
    run.put(out,{"source":run.pin(audit),"reading":run.pin(grades),
        "rows":rows,"usage_sum":dict(usage), "model_turns":sum(r["posted"]==1 for r in rows),
        "pay_api_calls":0,"dollar_telemetry_available":False})


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("audit",type=Path)
    cli.add_argument("grades",type=Path)
    cli.add_argument("out",type=Path)
    a=cli.parse_args()
    summarize(a.audit,a.grades,a.out)
