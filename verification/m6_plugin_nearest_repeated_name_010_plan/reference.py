"""Derive the grading key for the eight approved questions from previously reopened meshes."""
from hashlib import sha256
import importlib.util
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
FIXTURES = Path("D:/HumanEye/runs/M6-PLUGIN-FIRST-ANSWER-001/fixtures")
REFERENCE = Path("D:/CodexStorage/worktrees/m6-model-selection/hefe/verification/m6_plugin_first_answer_001/fixtures/truth.py")
TASK = HERE.parents[1] / "docs/M6_PLUGIN_NEAREST_REPEATED_NAME_010_TASK.md"


def verified(item):
    path = Path(item["path"])
    data = path.read_bytes()
    assert len(data) == item["bytes"] and sha256(data).hexdigest() == item["sha256"], path
    return path


def main():
    ready = json.loads((FIXTURES / "NATIVE_READY.json").read_bytes())
    assert ready["status"] == "pass" and ready["saved_then_independent_reopen"] is True
    plan = json.loads(verified(ready["plan"]).read_bytes())
    for key in ("assembly_source", "assembly_original_native", "independent_oracle"):
        verified(plan[key])
    spec = importlib.util.spec_from_file_location("reference_geometry", REFERENCE)
    geometry = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(geometry)
    cases = []
    for line in TASK.read_text(encoding="utf-8").splitlines():
        columns = [c.strip() for c in line.strip("|").split("|")]
        if len(columns) != 4 or not columns[0].isdigit():
            continue
        order, label, name, arms = columns
        family = "Y" if label == "B02" else "X"
        source_label = "Y" if family == "Y" else label
        asset = verified(ready["assets"][source_label])
        scene = json.loads(verified(ready["native"][source_label]).read_bytes())
        assert Path(scene["asset"]).resolve() == asset.resolve() and scene["scale"] == 1
        result = geometry.evaluate({"family": family, "target": name}, scene, plan)
        assert not result["unknown_names"] and result["coverage_total"] == len(scene["objects"])-1
        cases.append({"order": int(order), "asset": label, "target": name, "arms": arms,
                      "asset_sha256": ready["assets"][source_label]["sha256"],
                      "native_sha256": ready["native"][source_label]["sha256"],
                      "winners": result["nearest_all"], "display_mm": result["display_mm"],
                      "squared_m2": result["exact_squared_m"], "other_objects": result["coverage_total"]})
    assert [r["order"] for r in cases] == list(range(1, 9))
    assert cases[0]["winners"] != cases[2]["winners"] and len(cases[4]["winners"]) == 2
    out = {"scope": "Archived native geometry. No model or live tool timing.",
           "contract_sha256": sha256(TASK.read_bytes()).hexdigest(),
           "geometry_reference_sha256": sha256(REFERENCE.read_bytes()).hexdigest(),
           "triangle_oracle_sha256": plan["independent_oracle"]["sha256"], "cases": cases}
    HERE.joinpath("REFERENCE.json").write_text(json.dumps(out, indent=2, ensure_ascii=False)+"\n",
                                                encoding="utf-8", newline="\n")
    print(f"Verified {len(cases)} questions against {sum(r['other_objects'] for r in cases)} object comparisons.")


if __name__ == "__main__":
    main()
