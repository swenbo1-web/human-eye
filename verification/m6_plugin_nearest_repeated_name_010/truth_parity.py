"""Compare the independent implementation truth with the separate planning reference."""
import hashlib
import json
from pathlib import Path
import subprocess

RAW = Path("D:/HumanEye/runs/M6-PLUGIN-NEAREST-REPEATED-NAME-010")
REF = "1dc0392e9fc805d546de1604380cdb56f9311632:verification/m6_plugin_nearest_repeated_name_010_plan/REFERENCE.json"
root = Path(__file__).resolve().parent
raw = subprocess.check_output(["git", "show", REF], cwd=root, timeout=15)
reference = json.loads(raw)
truth = json.loads((RAW / "truth/TRUTH.json").read_bytes())
plan = json.loads((RAW / "runtime/PLAN.json").read_bytes())
assert len(reference["cases"]) == len(truth["cases"]) == 8
for row, (key, case) in zip(reference["cases"], truth["cases"].items(), strict=True):
    frozen = plan["cases"][key]
    assert row["target"] == case["focal"] == frozen["focal"]
    assert row["asset_sha256"] == case["asset"]["sha256"] == frozen["asset"]["sha256"]
    assert row["native_sha256"] == case["native"]["sha256"] == frozen["native"]["sha256"]
    assert sorted(row["winners"]) == sorted(case["nearest_all"])
    assert row["squared_m2"] == case["exact_squared_m"]
    assert row["other_objects"] == len(case["competitors"])
    assert row["display_mm"] == case["display_mm"]
    assert row["arms"].replace(" → ", "") == case["arm_order"]
    slots = [slot["arm"] for slot in plan["slots"] if slot["case_id"] == key]
    assert "".join(slots) == case["arm_order"]
output = RAW / "truth/INDEPENDENT_REFERENCE_CHECK.json"
with output.open("x", encoding="utf-8", newline="\n") as handle:
    json.dump({"status": "pass", "independent_plan_reference": REF,
               "reference_sha256": hashlib.sha256(raw).hexdigest(), "cases": len(reference["cases"]),
               "matches": ["asset", "native", "target", "all_winners", "exact_squared_m", "display_mm",
                           "competitor_count", "arm_order"]}, handle, indent=2)
    handle.write("\n")
print(output)

