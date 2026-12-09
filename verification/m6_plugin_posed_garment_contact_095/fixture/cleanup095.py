"""Freeze and apply just the approved 095 discardable copies after closure."""
from argparse import Namespace
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


VERIFY = Path(__file__).resolve().parents[2]
spec = spec_from_file_location(
    "cleanup094_basis", VERIFY / "m6_plugin_skin_appearance_layer_094/fixture/cleanup094.py")
old = module_from_spec(spec)
spec.loader.exec_module(old)
base = old.base
ROOT = old.ROOT.with_name("M6-PLUGIN-POSED-GARMENT-CONTACT-095")
REPORT = "cleanup_095_receipts"
old.ROOT, old.REPORT = ROOT, REPORT
base.ROOT, base.REPORT = ROOT, REPORT


def plan(root):
    _, files = base.inventory(root)
    slots = []
    for path in files:
        if path.name in {"READY.json", "SPAWN.json"} and path.parent.name == "native":
            result = path.parent.parent / "RESULT.json"
            base.need(result in files, f"095 GUI started without a terminal receipt: {path}")
            slots.append(result)
    slots = sorted(set(slots))
    base.need(slots, "No actual 095 closed native GUI")
    before_app = []
    for result in slots:
        row = base.read(result)
        if not result.is_relative_to(root / "consumer") or "opened" in row:
            continue
        folder = result.parent
        if not (folder / "service_wire").exists():
            base.need(row.get("status") == "failed" and row.get("count_actual_turns") == 0
                      and not (folder / "app_protocol").exists()
                      and "FileExistsError" in row.get("failure", "")
                      and "NATIVE_BEFORE_APP.json" in row.get("failure", ""),
                      f"Unclassified private initialization failure: {result}")
            before_app.append(result)
    assets = set()
    for result in slots:
        config = result.parent / "native/CONFIG.json"
        if config.is_file():
            assets.add(base.check_ref(Path(base.read(config)["asset"]), root))
    kept = set()
    for file in files:
        relative = file.relative_to(root).parts
        if file.suffix.lower() not in {".png", ".blend"}:
            continue
        if (relative[0] == "fixture" or ("delivery" in relative or
                relative[0] == "consumer" and "work" in relative)
                and not set(relative) & {".local_refine_views", "temp"}):
            kept.add(file)
    kept.update(path for path in assets if path.is_relative_to(root))
    external = [{"path": str(path), **base.record(path)} for path in sorted(assets) if not path.is_relative_to(root)]
    builds = [file for file in files if file.name == "PRODUCT.json" and file.parent.parent == root]
    params = Namespace(result=[row for row in slots if row not in before_app],
                       gui_exit=[row.with_name("OWNER_EXIT.json") for row in before_app], build=builds,
                       copy_of=[Path(item["path"]) for item in external], keep=sorted(kept))
    return {"cycle_id": root.name, "cleanup": base.make_plan(root, params), "shared_read_only_links": external,
            "private_failure_before_app_process": [base.issued(row, root) for row in before_app]}


old.plan = plan


if __name__ == "__main__":
    old.main()
