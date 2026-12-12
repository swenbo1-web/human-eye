"""Verify the 103 inventory, scoped cleanup, shuttered processes and delivery files."""
from collections import Counter
from pathlib import Path
import json
import sys
import subprocess
from PIL import Image


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_colour_surround_reference_100_review"))
import custody
from native import checked
from custody import read, sha, check_files_at_git
SOURCE_DIR = "verification/m6_plugin_colour_file_delivery_103"

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-COLOUR-FILE-DELIVERY-103")
PRODUCT = "44c9035ea0961526dd1de1f2012d684bcf97afce"
PIN = "a102ede02cce5127f4a22b4a7f8f30eaa0442d82"
MANIFEST = "614ae160dd28fd6793863bcd65fc2bafc85d1ebb0e8a993f102c9a473fbaa761"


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
    assert len(records) == inventory["entries"] == 1940
    assert sum(row["bytes"] for row in records.values()) == inventory["file_bytes"]

    def retained(item):
        path = (ROOT / item["relative"]).resolve()
        assert all(records[path][key] == item[key] for key in ("sha256", "bytes")), path
        return path

    cleanup = ROOT / "cleanup_103_receipts"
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
            assert path.suffix in {".json", ".npz", ".log"}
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
    cleanup = ROOT / "cleanup_103_receipts"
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
    older = []
    for case in sorted((ROOT / "history/history_002").glob("*_SCRATCH.json")):
        detail = read(case)
        assert detail["temporary_directory_absent"]
        assert all(p["alias"] for p in detail["first"]["gallery"]["images"])
        change = detail["public_changed_source_and_second_publication"]
        assert change["overwrote_once"] and len(set(change["after"]))==1
        assert change["after"] != change["before"]
        older.append(detail["removed"]["logical_payload"])
    scratch = read(ROOT / "intake/FAULTS_001.json")["temporary"]
    assert scratch["absent"] and not Path(scratch["path"]).exists()
    assert scratch["logical"] == sum(val[3] for val in scratch["entries"].values())
    assert len(older)==3 and sum(older)==223460746 and scratch["logical"]==22926321 and opened==10
    return dict(**record,removal_reasons=dict(reasons), reopened_links=opened, source_photos=len(proof["sources"]),
                history_temp_logical_bytes=sum(older), faults_temp_logical_bytes=scratch["logical"],
                total_removed_logical_bytes=sum(older)+scratch["logical"]+record["removed_bytes"])


if __name__ == "__main__":
    summary=audit()
    (HERE/"CUSTODY.json").write_text(json.dumps(summary,indent=2,ensure_ascii=False)+"\n",encoding="utf8",newline="\n")
