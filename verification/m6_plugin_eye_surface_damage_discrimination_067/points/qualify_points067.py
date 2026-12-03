"""Independently summarize the pinned real ordinary bridge replay."""

from argparse import ArgumentParser
import json
from pathlib import Path

from run_points067 import need, pin, put, read


def replay(generation, output):
    independent = read(generation / "INDEPENDENT_066_READBACK.json")
    plan = read(generation / "EVIDENCE_PLAN.json")
    archives = []
    for id in ("s01", "s02", "s03", "s04"):
        folder = generation / id
        owner = read(folder / "OWNER_EXIT.json")
        need(owner["process_reaped"] and owner["owned_copy_unchanged"] and not owner["forced"]
             and not owner["released_port"]["any_listener"], "Viewport ownership did not close")
        detail = read(folder / "RESULT.json")
        pair = {"slot": id, "native_points": [], "wall_ns": detail["wall_ns"],
                "owner_exit": pin(folder / "OWNER_EXIT.json"), "wire": {}, "evidence": {}}
        for arm in ("A", "B"):
            native = read(folder / f"{arm}_ACTUAL.json")
            stdio = read(folder / arm / "CLOSED.json")
            need(stdio["exit_code"] == 0 and stdio["reader_closed"] and not stdio["forced"]
                 and native["picture_blocks"] == 3 and not native["is_error"],
                 "Ordinary source bridge either failed or was not reaped")
            clock = native["clock"]
            pair["wire"][arm] = {"closure": pin(folder / arm / "CLOSED.json"),
                                 "wall_ns": clock["received_ns"]-clock["start_ns"],
                                 "native_ns": native["value"]["native_wall_ns"],
                                 "response_bytes": clock["rx_bytes"], "tx": pin(folder / arm / "TX.jsonl"),
                                 "rx": pin(folder / arm / "RX.jsonl")}
            pair["evidence"][arm] = pin(folder / f"{arm}_ACTUAL.json")
        before = read(folder / "A_ACTUAL.json")["value"]["point_checks"]
        after = read(folder / "B_ACTUAL.json")["value"]["point_checks"]
        for old, new, match in zip(before, after, independent[id], strict=True):
            source, = match["verified_options"]
            current = new["source"]
            error = max(abs(l - r) for l,r in zip(current["barycentric"], source["independent_weights"], strict=True))
            need(old["status"] == "unknown_native_triangle" and new["status"] == "measured_current_skin"
                 and match["xy"] == old["front_xy"] == new["front_xy"]
                 and match["polygon"] == new["first_front"]["polygon"]
                 and source["triangle"] == current["native_triangle"]
                 and error < .0005 and current["world_closure_mm"] <= .002,
                 "Raw patient source witness failed independent replay")
            pair["native_points"].append({"screen_xy": match["xy"], "first_polygon": match["polygon"],
                "evaluated_native_triangle": current["native_triangle"], "barycentric_max_abs_error": error,
                "world_closure_mm": current["world_closure_mm"],
                "nearest_triangle_edge_mm": current["nearest_triangle_edge_mm"],
                "independent_original_closure_mm": source["closure_mm"]})
        archives.append(pair)
    first = generation / "s01"
    names = ("EDGE", "FOREGROUND", "FRAME")
    expected = {"EDGE": "unknown_native_triangle", "FOREGROUND": "unknown_front_layer"}
    controls = {}
    for name in names:
        receipt = first / f"CONTROL_REAL_{name}.json"
        raw = read(receipt)
        value = raw["value"]
        if name == "FRAME":
            ok = (raw["is_error"] and raw["picture_blocks"] == 0
                  and "regional_registered_photos_geometry_or_pose_changed" in str(value))
        else:
            row, = value["point_checks"]
            ok = not raw["is_error"] and row["status"] == expected[name] and "source" not in row
        need(ok, "Native altered-scene control regained an undeserved source witness")
        controls[name] = {"qa_native": pin(first / f"CONTROL_{name}_NATIVE.json"), "ordinary": pin(receipt)}
    flat = [row for pair in archives for row in pair["native_points"]]
    return put(output, {"eight_probes_before_each_no_witness": len(flat), "eight_unique_native_witnesses_after": len(flat),
                       "closure_cap_mm": .002, "max_world_closure_mm": max(r["world_closure_mm"] for r in flat),
                       "maximum_barycentric_absolute_error": max(r["barycentric_max_abs_error"] for r in flat),
                       "smallest_edge_clearance_mm": min(r["nearest_triangle_edge_mm"] for r in flat),
                       "controls": controls, "cases": archives, "own_models": 0,
                       "plan": pin(generation / "EVIDENCE_PLAN.json"), "candidate": plan["candidate"]})


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("generation", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    print(json.dumps(replay(args.generation, args.output), ensure_ascii=False))
