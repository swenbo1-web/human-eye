"""Qualify all ordinary App catalogues while reusing the independently closed A."""
from argparse import ArgumentParser
from pathlib import Path

from app079 import (A_COMMIT, ORDER, QUESTIONS, ROOT, WINDOW_NS, checked, cleaned, lane,
                    meter_pins, need, pin, put, read, relay, run_cell)


def verify_lane(path, expected, slot):
    before = read(path)
    actual = read(path.with_name("OWNED_INPUT.json"))["cases"][slot]
    need(before["status"] == "client_preflight_pass" and before["count_actual_turns"] == 0
         and cleaned(path.parent, before) and actual == expected, "Preflight receipt changed its App or private source")
    return pin(path)


def qualification_identity(rows, slots):
    catalogs = {slot: read(checked(row["opened"]["catalog"]))["human_eye"] for slot, row in rows.items()}
    permissions = {}
    scope = {}
    for slot, mark in slots.items():
        leaf = checked(mark).parent
        record = read(leaf / "EFFECTIVE_READONLY.json")
        route = record["tool_route"]
        record["tool_route"] = {k: v for k, v in route.items() if k not in {"cwd", "args"}}
        record["tool_route"]["fixed_args"] = route["args"][:-1]
        permissions[slot] = record
        scope[slot] = read(leaf / "SERVICE_WIRE.json")["read_only_operations"]
    need(permissions["artec_A"] == permissions["artec_B"] == permissions["wind_B"],
         "Ordinary client's shared tool permissions or launch options changed")
    need(scope["artec_A"] == scope["artec_B"] and
         not set(scope["wind_B"]) & set(relay.WRITE), "Isolated visible observer permission or editor parity changed")
    left, right = catalogs["artec_A"], catalogs["artec_B"]
    need(set(left) == set(right) == set(catalogs["wind_B"]) and
         all(row == right[key] for key, row in left.items() if key != "human_eye_local_refine"),
         "Unrelated tools differed between contemporary Artec arms")
    for slot in ("artec_B", "wind_B"):
        declarations = catalogs[slot]["human_eye_local_refine"]["inputSchema"]["properties"]
        result = read(checked(rows[slot]["preflight"]["box_reply"]))["body"]
        need(result["status"] == "regional_reference_compared" and result["writes"] == 0
             and result["target"] and result["reference"]
             and all("box" in declarations[role]["properties"] for role in ("target", "reference")),
             "App did not advertise and receive both read-only sources")
    return {"permissions": permissions, "tool_scopes": scope}


def run(args):
    out = ROOT / "consumer" / args.generation
    out.mkdir(exist_ok=False)
    gallery = pin(ROOT / "fixture/GALLERY.json")
    baseline = ROOT / "product_078/PRODUCT.json"
    need(read(baseline)["product"]["commit"] == A_COMMIT and read(args.candidate)["product"]["commit"] != A_COMMIT,
         "Wrong source products for ordinary App qualification")
    categories = {slot: lane(*slot.split("_"), baseline if slot.endswith("_A") else args.candidate, gallery)
                  for slot in ORDER}
    plan = {"order": list(ORDER), "questions": QUESTIONS, "meter": meter_pins(),
            "budget": {"calls": relay.CAP, "shared_ns": WINDOW_NS},
            "engineering": pin(args.engineering), "cases": categories}
    plan_pin = put(out / "PLAN.json", plan)
    slots = {"artec_A": verify_lane(args.retained_A, categories["artec_A"], "artec_A")}
    status = "partial_or_failed"
    identity = None
    if args.retained_B:
        slots["artec_B"] = verify_lane(args.retained_B, categories["artec_B"], "artec_B")
    if args.retained_wind:
        slots["wind_B"] = verify_lane(args.retained_wind, categories["wind_B"], "wind_B")
    for slot in ("artec_B", "wind_B"):
        if slot in slots:
            continue
        leaf = out / slot
        result = run_cell(leaf, slot, categories[slot], "preflight", plan=plan_pin)
        slots[slot] = pin(leaf / "RESULT.json")
        if not cleaned(leaf, result):
            break
    rows = {slot: read(checked(row)) for slot, row in slots.items()}
    if set(rows) == set(ORDER) and all(row["status"] == "client_preflight_pass" and row["count_actual_turns"] == 0
                                      for row in rows.values()):
        if (rows["artec_A"]["preflight"]["gallery"] == rows["artec_B"]["preflight"]["gallery"] and
                all(cleaned(checked(slots[slot]).parent, rows[slot]) for slot in ORDER)):
            identity = qualification_identity(rows, slots)
            status = "passed"
    put(out / "SUMMARY.json", {"status": status, "slots": slots, "plan": plan_pin, "verified_common_app": identity,
                              "unlaunched": [slot for slot in ORDER if slot not in slots],
                              "actual_turns": sum(row["count_actual_turns"] for row in rows.values())})
    return status == "passed"


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    cli.add_argument("--engineering", required=True, type=Path)
    cli.add_argument("--candidate", required=True, type=Path)
    cli.add_argument("--retained-A", required=True, type=Path)
    cli.add_argument("--retained-B", type=Path)
    cli.add_argument("--retained-wind", type=Path)
    raise SystemExit(0 if run(cli.parse_args()) else 1)
