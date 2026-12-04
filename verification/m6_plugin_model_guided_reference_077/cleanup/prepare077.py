"""Build the 077 cleanup plan from the final delivery and owner receipts."""
from argparse import Namespace
from pathlib import Path

from cleanup077 import HERE, ROOT, RUNS, REPORT, inventory, make_plan, need, pin_is, read, save


def main():
    raw = ROOT
    gallery = read(raw / "gallery/GALLERY.json")
    observed = [view["file"] for case in gallery["cases"].values()
                for source in case["sources"].values() for view in source["views"].values()]
    audit = read(raw / "consumer/app_formal_001/AUDITED.json")["panel"]
    links = [link["file"] for slot in audit["slots"].values() for link in slot["openable_final_links"]]
    delivered = read(HERE.parent / "DELIVERABLES.json")
    products = [row["file"] for row in delivered["engineering_editable_files"].values()]
    pictures = list(delivered["engineering_review_pngs"].values())
    need((len(observed), len(links), len(products), len(pictures)) == (16, 8, 2, 4),
         "Frozen output multiplicity differs")
    need({Path(row["path"]) for row in links} ==
         {Path(row["path"]) for rows in delivered["formal_user_links"].values() for row in rows},
         "Final reply links do not match the published delivery index")
    for data in (*observed, *links, *products, *pictures):
        need(pin_is(Path(data["path"]), data), f"Delivery differs from its exact receipt: {data['path']}")
    paths = {Path(data["path"]) for data in (*observed, *links, *products, *pictures)}
    before = raw / "preflight/p04/artec_B/delivery/.local_refine_views/14d28ff022c94e31a5e3ba9441a64c30/before"
    paths.update([before/"portrait.png", before/"target_angle.png"])
    _, files = inventory(raw)
    # Keep the exact paths of every published ordinary original and every
    # independently saved editable copy, including operator engineering copies.
    paths.update(path for path in files if path.suffix.lower() == ".png" and
                 any(part.startswith("open_") for part in path.relative_to(raw).parts[:-1]))
    paths.update(path for path in files if path.suffix.lower() == ".blend" and
                 path.name.startswith("lift-") and path.parent.name == "delivery")
    sources = (
        RUNS / "M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/artec_input/CURRENT.blend",
        RUNS / "M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/artec_input/HISTORY_WORLD.npz",
        RUNS / "M6-PLUGIN-DENT-REPAIR-022/fixture_wind/before.blend",
    )
    results = [file for file in files if file.name == "RESULT.json" and (
        file.relative_to(raw).parts[:1] == ("preflight",) or
        file.relative_to(raw).parts[:2] in (("consumer","app_formal_001"),("consumer","app_pre_002")))]
    need(len(results) == 20, "Expected all owned engineering and formal finished slots")
    builds = [path for path in files if path.name == "PRODUCT.json" and path.parent.parent == raw]
    request = Namespace(result=results, gui_exit=[], build=builds, copy_of=sources, keep=sorted(paths))
    plan = make_plan(raw, request)
    where = raw / REPORT
    where.mkdir()
    save(where/"PLAN.json", plan)
    print("preflight", plan["preflight_process_check"], "slots", len(plan["resource_release"]["slots"]),
          "background", len(plan["resource_release"]["background"]), "checks", len(plan["keep_and_reopen"]),
          "files", len(plan["actions"]), "bytes", sum(row["file"]["bytes"] for row in plan["actions"]))


if __name__ == "__main__":
    main()
