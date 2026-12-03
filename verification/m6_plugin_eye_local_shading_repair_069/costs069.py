"""Summarize recorded wall time and bytes by actual ordinary operation."""
import json
from run069 import ROOT, put, read


def costs(folder):
    result = read(folder / "RESULT.json")
    ending = {}
    for name in ("production", "independent_client"):
        route = folder / name
        trace = route / "TX.jsonl"
        if not trace.exists():
            continue
        operations = []
        for row in trace.read_text("utf-8").splitlines():
            frame = json.loads(row)
            call = frame.get("id")
            clock = route / f"{call:03}_CLOCK.json" if call else None
            if clock is None or not clock.exists():
                continue
            times = read(clock)
            args = frame.get("params", {}).get("arguments", {})
            operations.append({"rpc_id": call, "method": frame["method"], "op": args.get("op"), "view": args.get("view_set"),
                               "wall_ns": times["received_ns"] - times["start_ns"], "tx_bytes": times["tx_bytes"],
                               "rx_bytes": times["rx_bytes"]})
        ending[name] = operations
    return {"status": result["status"], "wall_ns": result["wall_ns"], "calls": ending,
            "independent": result.get("reopen", {}).get("elapsed_ns"),
            "owned_close_ns": result.get("owned_close", {}).get("elapsed_ns")}


if __name__ == "__main__":
    slots = {str(path.parent.relative_to(ROOT)).replace("\\", "/"): costs(path.parent)
             for path in sorted((ROOT / "ordinary").rglob("RESULT.json"))}
    put(ROOT / "COSTS.json", {"ordinary": slots,
        "units": "Nanoseconds and bytes. Each full ordinary slot includes the actual owner lifecycle and independent verification.",
        "no_double_count": "Each client call is from its recorded send through first full receive. Component costs are inside the parent window."})
