"""Check pure section summaries against the frozen numerical examples."""

import ast
from hashlib import sha256
from itertools import groupby
import json
from pathlib import Path
import subprocess


REPO = Path(__file__).resolve().parents[2]
PRODUCT = REPO / "human_eye_plugin/local_refine_guided_region_native.py"
CASEBOOK_REF = ("0c164256a232a510af262172b3a66eb9e4bfbf00:"
                "verification/m6_reference_shape_intent_088/CASEBOOK.json")


def test_cases():
    raw = subprocess.check_output(["git", "-C", str(REPO), "show", CASEBOOK_REF])
    assert sha256(raw).hexdigest() == "8d86e4392228d9e2f0486805e768bcf33466b0b053df1dd21f514a1ad603e01c"
    book = json.loads(raw)["baseline_wind"]
    tree = ast.parse(PRODUCT.read_bytes(), filename=str(PRODUCT))
    functions = {"_sample_extreme", "_sample_runs", "_shape_intent"}
    pure = ast.Module([node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in functions], [])
    namespace = {"groupby": groupby}
    exec(compile(pure, str(PRODUCT), "exec"), namespace)
    summarize, intent = namespace["_sample_runs"], namespace["_shape_intent"]
    inputs = {
        "interior_gap": [(0, 0.0), (.5, None), (1, .7), (1.5, .6)],
        "isolated": [(0, None), (.5, .4), (1, None)],
        "no_samples": [(0, None), (.5, None)],
        "declining": [(0, 0.0), (.5, -.25), (1, -.5)],
    }
    controls = {name: summarize(rows) for name, rows in inputs.items()}
    assert controls == book["numeric_controls"]
    assert summarize([]) == []

    observations = {}
    for axis, event in book["actual_087"].items():
        rows, sources = {}, {}
        for role, (source, facts) in zip(("target", "reference"), event["sources"].items()):
            trace = facts["trace_mm"]
            covered = sum(value is not None for _, value in trace)
            rows[role] = {"source": source, "image_ref": facts["image_ref"], "section": {
                "axis": axis, "trace_mm": trace, "anchor_pixel": facts["anchor_pixel"],
                "anchor_triangle": facts["anchor_face"], "stations": len(trace),
                "status": "measured" if covered == len(trace) else "unknown",
                "missing_station_reasons": facts["missing_reasons"],
            }}
            sources[source] = {"skin_material_slots": [1] if facts["skin_material_registered"] else None}
            assert summarize(trace) == facts["same_source_groups"], (axis, role, trace)
        summary = intent(rows, sources, event["cross_draft"], {"status": "unknown"})
        assert not summary["separate_sections"]["reference"]["skin_material_registered"]
        assert summary["restoration"]["restoration_direction"] is None
        assert summary["restoration"]["target_surface"] is None
        assert summary["restoration"]["displacement_mm"] is None
        assert summary["preference_comparison"]["geometry_edit_authorized"] is False
        swapped = intent({"target": rows["reference"], "reference": rows["target"]}, sources,
                         event["cross_draft"], {"status": "unknown"})
        assert swapped["separate_sections"]["reference"] == summary["separate_sections"]["target"]
        assert swapped["preference_comparison"]["current_selection_role"] == "reference"
        observations[axis] = summary
    assert observations["toward_cheek"]["preference_comparison"]["contiguous_from_current_anchor_mm"] == [
        [0.0, -0.0], [0.5, .385582], [1.0, .802189], [1.5, 1.513809],
    ]
    return {"status": "passed", "numeric_controls": controls, "old_trace_checks": observations}


if __name__ == "__main__":
    print(json.dumps(test_cases(), ensure_ascii=False, indent=2))
