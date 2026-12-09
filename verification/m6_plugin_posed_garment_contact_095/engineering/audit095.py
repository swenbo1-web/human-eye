"""Summarize actual ordinary requests, native custody, and closed process receipts."""
from collections import Counter

from ordinary095 import ROOT, ensure, pin, put, read


def collect(folder):
    result = read(folder / "RESULT.json")
    owner = result.get("owned_close")
    ensure(isinstance(owner, dict) and owner["exit_code"] == 0 and owner["process_reaped"]
           and not owner["released_port"]["any_listener"] and result["asset_unchanged"], f"Unclosed native slot {folder}")
    stdio = folder / "production/CLOSED.json"
    closed = read(stdio)
    ensure(closed["reader_closed"], f"Ordinary process reader not closed in {folder}")
    wire = []
    for path in sorted(folder.glob("*.json")):
        row = read(path)
        if not all(key in row for key in ("tool", "request", "rpc_id", "is_error", "value", "wall_ns")):
            continue
        body = row["value"]
        if row["request"].get("query", {}).get("mode") == "source_region":
            reason = body.get("task_result", {}).get("facts", {}).get("surface_proximity", {}).get("reason")
        else:
            reason = body.get("error") or body.get("facts", {}).get("surface_proximity", {}).get("reason")
        wire.append({"source": pin(path), "rpc_id": row["rpc_id"], "status": body.get("status"),
                     "what": row["request"].get("op", row["request"].get("query", {}).get("mode")),
                     "reason": reason, "is_error": row["is_error"], "wall_ns": row["wall_ns"],
                     "photos": len(row.get("images", []))})
    ordered = sorted(wire, key=lambda x: x["rpc_id"])
    return {"case": result["case"], "status": result["status"], "native_closure": {"pid": owner["pid"],
            "released_port": owner["released_port"], "stdio": pin(stdio)}, "receipt": pin(folder / "RESULT.json"),
            "result_wall_ns": result["wall_ns"], "business_count": len(wire), "ordinary_requests": ordered,
            "poses": result.get("poses"), "source_unchanged": result["asset_unchanged"],
            "prior_native_failure": result.get("exception")}


def main():
    base = ROOT / "engineering"
    index = [collect(path.parent) for path in sorted(base.glob("*/*/RESULT.json"))]
    ensure(index, "No ordinary receipts")
    cases = Counter(row["status"] for row in index)
    raw = {"cycle_id": ROOT.name, "product_context": "read-only, actual owned GUI/live product stdio",
           "slots": index, "status_counts": dict(cases), "actual_business": sum(r["business_count"] for r in index),
           "wall_ns_summed": sum(r["result_wall_ns"] for r in index),
           "production_is_distinct_from_operator_frame_control": True}
    print(put(ROOT / "ENGINEERING_POSED_CONTACT_095.json", raw))


if __name__ == "__main__":
    main()
