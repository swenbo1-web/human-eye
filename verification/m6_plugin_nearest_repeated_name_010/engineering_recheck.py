"""Recheck sealed 010 lane receipts with the exact added public selector wording."""
from __future__ import annotations

import importlib.util
from pathlib import Path
from time import perf_counter_ns as now


DRIVER = Path(__file__).resolve().with_name("engineering.py")
spec = importlib.util.spec_from_file_location("_m6_010_engineering", DRIVER)
original = importlib.util.module_from_spec(spec)
spec.loader.exec_module(original)
read, check, pin, need, save = original.read, original.check, original.pin, original.need, original.save


def exact_catalog(a, b):
    left, right = [{tool["name"]: tool for tool in read(check(row["catalog"]))} for row in (a, b)]
    name = original.OBSERVE
    need(list(left) == list(right), "visible tool index changed")
    original_text = left[name]["description"]
    prefix = "Global surface_nearest instead uses one query.objects selector without "
    old = prefix + "focal_id, or focal_id with query="
    new = prefix + "top-level focal_id, or top-level focal_id with query="
    need(original_text.count(old) == 1 and right[name]["description"] == original_text.replace(old, new),
         "out-of-contract observation description change")
    need(left[name]["inputSchema"] != right[name]["inputSchema"], "strict observation schema did not change")
    left[name]["description"] = right[name]["description"]
    left[name]["inputSchema"] = right[name]["inputSchema"]
    need(left == right, "unrelated visible tools or catalog metadata changed")


def recheck():
    root = original.RAW
    source = root / "attempt_001"
    target = root / "comparison_001"
    target.mkdir()
    prior = pin(source / "RESULT.json")
    plan = read(root / "FREEZE.json")
    need(check(plan["driver"]) == DRIVER, "original driver has changed")
    installs = {key: original.eng.install(path)
                for key, path in (("A", original.BASE_PINS), ("B", original.CANDIDATE))}
    begin = now()
    receipts = read(check(prior))["outcomes"]

    def load_lane(folder, arm, edition, case, *unused):
        ref = read(check(receipts[folder.parent.name]["receipt"]))["lanes"][arm]
        need(check(ref) == (folder / "RESULT.json").resolve(), "misaligned original lane")
        record = read(check(ref))
        need(check(record["install"]) == check(edition["pin"]) and record["asset"] == case["asset"],
             "wrong original lane source")
        return record

    def save_comparison(path, value):
        return save(target / path.relative_to(source), value)

    original.lane = load_lane
    original.validate_catalog = exact_catalog
    original.save = save_comparison
    for ci in plan["cases"]:
        original.primary(source / ci["case_id"], ci, installs, None, None)
    original.protected(source / "protected", plan, installs, None, None)
    original.switch_assets(source / "scene_identity", plan, installs, None, None)
    results = {k: {"status": read(target / k / "RESULT.json")["status"],
                   "receipt": pin(target / k / "RESULT.json")} for k in receipts}
    ok = all(r["status"] == "pass" for r in results.values())
    output = save(target / "RESULT.json", {
        "status": "pass" if ok else "fail", "outcomes": results,
        "original_attempt": prior, "original_driver": pin(DRIVER), "recheck_driver": pin(Path(__file__)),
        "live_reruns": 0, "new_model_turns": 0, "elapsed_ns": now()-begin,
        "change": "accept only the two 'top-level focal_id' clarifications in the otherwise identical description",
    })
    print(output)
    return ok


if __name__ == "__main__":
    raise SystemExit(0 if recheck() else 1)
