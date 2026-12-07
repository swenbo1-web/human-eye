"""Freeze an actual native lane for the independent real App qualification."""
from argparse import ArgumentParser
from pathlib import Path

from app092 import CASES, CONSUMER, ROOT, SURFACE_READ, checked, intake, need, pin, put, read

NATIVE = {"s01": "same_side", "s02": "opposite", "s03": "light"}
EDIT = {"bind", "prepare_reference_trial", "preview", "review", "view_preview", "commit", "revert",
        "decide_preview", "verify_delivery", "diagnose_coarse_eye", "assess_eye_damage", "diagnose_visible_seam"}
def freeze(slot, source, gate, output):
    current = read(source)
    physical = NATIVE[slot]
    need(current["lane"] == physical and current["closed"]["process_reaped"] and
         not current["closed"]["released_port"]["any_listener"] and current["source_unchanged"],
         "Native 092 slot has no actually released ordinary source receipt")
    book = read(ROOT / "engineering_inputs/LEE_READY.json")
    entry = book["sources"]["c" if slot == "s03" else "a"]
    native = read(checked(current["actual_config"]))
    config = native["local_refine"]
    editable = "expression_repair" in config
    protected_ops = {SURFACE_READ} if slot == "s02" else {"reference_gallery", "compare_reference"}
    if editable:
        protected_ops |= EDIT
    elif slot == "s03":
        protected_ops.add("measure_same_side_surface")
    photos = {name: entry["views"][name]["file"] for name in ("front", "oblique")}
    ordinary = [current[key] for key in ("gallery_response", "ordinary_query", "exact_query", "orthogonal_query")
                if key in current]
    reads = [{"receipt": record, "label": Path(record["path"]).stem,
              "requires_current_media": Path(record["path"]).stem == "ACTUAL_SOURCE_GALLERY"} for record in ordinary]
    need(reads, "No archived actual ordinary dialogue could be repeated")
    spec = {"slot": slot, "asset": entry["source"], "photos": photos, "product": current["product"],
            "configuration": current["actual_config"], "operations": sorted(protected_ops), "editable": editable,
            "reads": reads, "native_receipt": pin(source), "geometry_only_current_material_authority": True}
    if gate:
        approved = read(gate)
        need(slot == "s01" and editable and approved["passed"] is True and approved["product"] == current["product"] and
             approved["native_result"] == pin(source) and current.get("preparation"),
             "No actual same-source independently qualified positive trial")
        spec["trial"] = {"native_result": pin(source), "native_prepare": current["preparation"], "independent_gate": pin(gate)}
    result = put(output, spec)
    intake(slot, output)
    return result


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--slot", choices=tuple(CASES), required=True)
    cli.add_argument("--native", type=Path, required=True)
    cli.add_argument("--independent-gate", type=Path)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    need(args.native.resolve(strict=True).is_relative_to((ROOT / "engineering").resolve()) and
         args.out.resolve().is_relative_to(CONSUMER.resolve()), "Lane files escaped actual ownership")
    print(freeze(args.slot, args.native, args.independent_gate, args.out), flush=True)


if __name__ == "__main__":
    main()
