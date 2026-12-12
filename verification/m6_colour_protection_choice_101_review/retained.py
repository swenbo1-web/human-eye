"""Verify the 101 inventory, cleanup, delivery and all three-viewer states."""
from collections import Counter
from pathlib import Path
import json
import sys
import subprocess
from PIL import Image

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_colour_surround_reference_100_review"))
import custody
from native import box_mask, checked, pixels, rgb
from custody import read, sha, check_files_at_git
SOURCE_DIR = "verification/m6_plugin_colour_protection_choice_101"

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-COLOUR-PROTECTION-CHOICE-101")
PRODUCT = "144c8cc57dbdebe6d6ad38fcdd9634f6c7308291"
PIN = "9684bddf8ce85e268e2c088aafb5e9917f6de0b6"
MANIFEST = "a5ad26539c0b70bb2ca4fd9e4949fa865d7ffbf421bad6f4c09048095d2fa6e2"


def viewer():
    html = (ROOT / "VIEW.html").read_text("utf8")
    data = json.JSONDecoder().raw_decode(html.split("const data=",1)[1])[0]
    assert len(data) == 8
    rows = []
    for scene in data:
        photos = {}
        for key, name in scene["images"].items():
            source = (ROOT / name).resolve()
            assert source.is_relative_to(ROOT)
            photos[key] = rgb(source)
            assert photos[key].shape == (1440,1440,3)
        assert len(photos) == 6
        for view in ("front","oblique"):
            a,b,c = (photos[view+"_"+role] for role in ("source","candidate","registered_reference"))
            mask = ~box_mask(a.shape[:2],scene["box"]) if view=="front" else np.ones(a.shape[:2],bool)
            assert pixels(a,b,c,mask) == scene["views"][view]
        rows.append(dict(name=scene["name"], actual=scene["actual"], images=len(photos)))
    return rows


def audit_storage():
    index = json.loads(subprocess.check_output(["git", "show", f"{PIN}:{SOURCE_DIR}/EVIDENCE.json"]))
    source = [dict(path=row["relative"], sha256=row["sha256"]) for row in index["source_files"]]
    check_files_at_git(PIN, source, SOURCE_DIR + "/")
    product = read(ROOT / "product_B/PRODUCT.json")["product"]
    assert product["commit"] == PRODUCT
    check_files_at_git(PRODUCT, product["identity"]["source_files"])
    inventory_path = ROOT / "RAW_INVENTORY.json"
    assert sha(inventory_path) == index["inventory"]["sha256"] == MANIFEST
    inventory = read(inventory_path)
    records = {}
    for row in inventory["files"]:
        path = (ROOT / row["relative"]).resolve()
        assert path.is_relative_to(ROOT) and path == Path(row["path"]).resolve()
        assert path not in records and path.stat().st_size == row["bytes"] and sha(path) == row["sha256"], path
        records[path] = row
    assert len(records) == inventory["entries"] == 3041
    assert sum(row["bytes"] for row in records.values()) == inventory["file_bytes"]

    def retained(item):
        path = (ROOT / item["relative"]).resolve()
        assert all(records[path][key] == item[key] for key in ("sha256", "bytes")), path
        return path

    cleanup = ROOT / "cleanup_101_receipts"
    receipt = read(cleanup / "CLEANUP_RESULT.json")
    counts = receipt["actual"]
    removed = {}
    with (cleanup / "ACTUAL_DELETIONS.jsonl").open("rb") as stream:
        for line in stream:
            item = json.loads(line)["file"]
            path = (ROOT / item["relative"]).resolve()
            assert path.is_relative_to(ROOT) and path not in records and path not in removed and not path.exists()
            removed[path] = item["bytes"]
    assert len(removed) == counts["removed_files"] == counts["before"]["files"] - counts["after"]["files"]
    assert sum(removed.values()) == counts["removed_bytes"] == counts["before"]["bytes"] - counts["after"]["bytes"]
    proof = receipt["post_cleanup_proof"]
    pictures, scenes, diagnostics = set(), set(), set()
    for check in proof["reopened"]:
        path = retained(check["receipt"])
        assert path == Path(check["path"])
        if check["kind"] == "decoded_png":
            with Image.open(path) as image:
                image.load()
                assert list(image.size) == check["dimensions"]
            pictures.add(path)
        elif check["kind"] == "cold_blender_reopen":
            assert check["code"] == 0 and check["new_pid"] and Path(check["result"]["source"]) == path
            assert check["result"]["meshes"] and retained(check["log"]).stat().st_size
            scenes.add(path)
        elif check["kind"] == "reread_exact_bytes":
            assert path.suffix in {".json", ".log"}
            diagnostics.add(path)
        else:
            raise ValueError(check["kind"])
    for ext, visited in ((".png", pictures), (".blend", scenes)):
        assert {p for p in records if p.suffix.lower() == ext} == visited
    assert not proof["final_process_port_probe"]["listeners"] and not proof["final_process_port_probe"]["processes"]
    return dict(
        manifest=MANIFEST, count=len(records), bytes=inventory["file_bytes"],
        reviewed_commit=PIN, source_files=len(source), product_commit=PRODUCT,
        recorded_product_source_hashes=len(product["identity"]["source_files"]),
        removed_files=len(removed), removed_bytes=sum(removed.values()),
        png_decoded=len(pictures), cold_reopen_records=len(scenes), diagnostics=len(diagnostics),
        owned_processes_at_closure=0, owned_listeners_at_closure=0,
    )


def audit():
    record = audit_storage()
    cleanup = ROOT / "cleanup_101_receipts"
    proof = read(cleanup / "CLEANUP_RESULT.json")["post_cleanup_proof"]
    reasons, expanded = Counter(), []
    for line in (cleanup / "ACTUAL_DELETIONS.jsonl").read_bytes().splitlines():
        removal = json.loads(line)
        item, reason, source = removal["file"], removal["basis"], removal["recovery"]
        reasons[reason] += 1
        if reason=="byte_identical_to_retained_source":
            assert checked(source).resolve().is_relative_to(ROOT)
            assert source["sha256"] == item["sha256"]
        if reason=="git_reproducible_expansion":
            assert source["commit"] == PRODUCT
            expanded.append(dict(path=Path(item["relative"]).relative_to("product_B/src").as_posix(), sha256=item["sha256"]))
    custody.check_files_at_git(PRODUCT,expanded)
    opened = 0
    for row in proof["terminal_links"]:
        for delivered in row["markdown_links"]:
            path = (ROOT / delivered["retained"]["relative"]).resolve()
            assert path == Path(delivered["literal"]) and delivered["opened_file"]
            assert sha(path)==delivered["retained"]["sha256"]
            opened += 1
    for row in proof["sources"]:
        checked(row["stamp"])
    return dict(**record,removal_reasons=dict(reasons), reopened_links=opened, source_photos=len(proof["sources"]),
                viewer=viewer())


if __name__ == "__main__":
    summary=audit()
    (HERE/"CUSTODY.json").write_text(json.dumps(summary,indent=2,ensure_ascii=False)+"\n",encoding="utf8",newline="\n")
