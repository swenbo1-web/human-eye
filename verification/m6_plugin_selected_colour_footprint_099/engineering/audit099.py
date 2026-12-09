"""Index actual native, wire, PNG and exit receipts without launching an engineering slot."""
from argparse import ArgumentParser
from pathlib import Path

from PIL import Image

from ordinary099 import ROOT, ensure, pin, put, read


def audited(path):
    stored = read(path)
    owner = stored["owned_close"]
    closed_stdio = path.parent / "production/CLOSED.json"
    ensure(owner["process_reaped"] and not owner["released_port"]["any_listener"] and
           read(closed_stdio)["reader_closed"] and stored["source_unchanged"], "Native or ordinary close did not hold")
    calls = []
    for p in sorted(path.parent.glob("*.json")):
        wire = read(p)
        if not isinstance(wire, dict) or not {"arrived_op", "request", "wall_ns", "value", "is_error", "rpc_id"} <= wire.keys():
            continue
        reply = wire["value"]
        row = {"op": wire["arrived_op"], "wire": pin(p), "rpc": wire["rpc_id"], "elapsed_ns": wire["wall_ns"],
               "status": reply.get("status"), "reason": reply.get("reason", reply.get("error")),
               "is_error": wire["is_error"], "uses": len(wire["images"])}
        if "layers" in reply:
            row["coverage"] = reply.get("coverage")
            row["base_colour"] = reply["layers"].get("base_colour")
            row["classification"] = reply["classification"]
        if "footprint" in reply:
            row["footprint"] = reply["footprint"]
        if "rendered_fit" in reply:
            row["rendered_fit"] = reply["rendered_fit"]
        calls.append(row)
    closed = []
    for row in stored.get("review_originals", []):
        file = pin(row["path"])
        ensure(file["sha256"] == row["sha256"], "A delivered original has changed")
        with Image.open(file["path"]) as picture:
            picture.load()
            ensure(picture.format == "PNG" and picture.size == (1440, 1440), "Reviewed original no longer opens")
        closed.append({"role": row["role"], "source": file})
    return {"case": stored["case"], "whole_ns": stored["wall_ns"], "wire": sorted(calls, key=lambda row: row["rpc"]),
            "status": stored["status"], "result": pin(path), "product": stored["product"],
            "opened_originals_after_exit": closed, "saved": stored.get("delivery"),
            "qa_only": stored.get("active_QA_readback"), "expected_native_unchanged": stored.get("native_unchanged"),
            "normal_stdio_close": pin(closed_stdio), "native_close": owner["released_port"],
            "external_lane_failure": stored.get("exception")}


def compare_selected_rows():
    inputs = ROOT / "engineering"
    pairs = [
        ("full", "b_full_002/texture", "b_final_full_revert_004/texture"),
        ("half", "b_half_002/texture", "b_final_half_004/texture"),
        ("holdout", "b_hold_002/holdout", "b_final_saved_holdout_004/holdout"),
    ]
    output = []
    for label, old, new in pairs:
        p, q = (inputs / item / "RESULT.json" for item in (old, new))
        if not p.exists() or not q.exists():
            continue
        a, b = read(p), read(q)

        def measured(record):
            perf = record["formation"]
            return {tuple(row["texel_top_left"]): tuple(row["native_faces"]) for row in perf["proposed"]}

        first, second = measured(a), measured(b)
        same_camera = (a["rendered_fit"]["selected_photo_box"] == b["rendered_fit"]["selected_photo_box"]
                       and a["current_photo"] == b["current_photo"])
        output.append({"case": label, "earlier": pin(p), "final": pin(q), "same_selected_native_photo": same_camera,
                       "earlier_proposed": len(first), "final_proposed": len(second),
                       "same_coordinates_and_native_owners": first == second,
                       "removed": [[list(uv), list(first[uv])] for uv in sorted(first.keys() - second.keys())],
                       "added": [[list(uv), list(second[uv])] for uv in sorted(second.keys() - first.keys())],
                       "changed_owners": [list(uv) for uv in sorted(first.keys() & second.keys())
                                          if first[uv] != second[uv]]})
    return output


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--output", type=Path, default=ROOT / "engineering/ORDINARY_099.json")
    args = cli.parse_args()
    ensure(args.output.resolve().is_relative_to(ROOT / "engineering"), "Ordinary audit leaves owned scope")
    slots = [audited(path) for path in sorted((ROOT / "engineering").glob("*/*/RESULT.json"))]
    print(put(args.output, {"cycle_id": ROOT.name, "slots": slots,
                           "actual_scene_business": sum(len(row["wire"]) for row in slots),
                           "selected_texture_revision_comparison": compare_selected_rows(),
                           "preopen_failures": [pin(receipt) for receipt in (ROOT / "engineering").glob(
                               "*/PREOPEN_FAILURE.json")]}))
