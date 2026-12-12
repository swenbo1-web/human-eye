"""Verify the 108 inventory, scoped cleanup, shuttered processes and delivery files."""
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
SOURCE_DIR = "verification/m6_plugin_photo_colour_direction_108"

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-DIRECTION-108")
PRODUCT = "1bc47c9ff32b50c346ec16a099baf489c2baed0d"
PIN = "8d5b951f6732a54ca42251a07154d7582233b4c0"
MANIFEST = "e568fb5fefcda6641765f91aa67702c86567a8235615b41fc6b1207a7cf37fb5"


def audit_storage():
    index = json.loads(subprocess.check_output(["git", "show", f"{PIN}:{SOURCE_DIR}/EVIDENCE.json"]))
    source = [dict(path=row["relative"], sha256=row["sha256"]) for row in index["source_files"]]
    check_files_at_git(PIN, source, SOURCE_DIR + "/")
    product = read(ROOT / "product_B2/PRODUCT.json")["product"]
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
    assert len(records) == inventory["entries"] > 0
    assert sum(row["bytes"] for row in records.values()) == inventory["file_bytes"]

    def retained(item):
        path = (ROOT / item["relative"]).resolve()
        assert all(records[path][key] == item[key] for key in ("sha256", "bytes")), path
        return path

    cleanup = ROOT / "cleanup_108_receipts"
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
            assert path.suffix in {".json", ".npz", ".zip", ".exr", ".log", ".bin", ".jsonl", ".py", ".lock", ".html", ".txt", ".md", ".npy"}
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
    cleanup = ROOT / "cleanup_108_receipts"
    proof = read(cleanup / "CLEANUP_RESULT.json")["post_cleanup_proof"]
    seven=ROOT.parent/"M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107"
    assert sha(seven/"RAW_INVENTORY.json")=="6966cbb3759a19816098a85b0f4a95900019024b55d864405cc976881bc43764"
    explained=Counter()
    commits={name:read(ROOT/name/"PRODUCT.json")["product"]["commit"] for name in ("product_A","product_B","product_B2")}
    assert commits["product_A"]=="377e361f6f53bdee4d2bacd7945c8c2c16d6537c" and commits["product_B2"]==PRODUCT
    expanded={name:[] for name in commits}
    duplicate_count=0
    for line in (cleanup / "ACTUAL_DELETIONS.jsonl").read_bytes().splitlines():
        removal=json.loads(line)
        item,reason,source=removal["file"],removal["basis"],removal["recovery"]
        explained[reason]+=1
        folder=Path(item['relative']).parts[0]
        if reason=="byte_identical_to_retained_source":
            assert checked(source).is_file() and source["sha256"]==item["sha256"]
            duplicate_count+=1
        if reason=="git_reproducible_archive":
            assert source["commit"]==commits[folder] and source["git_archive_sha256"]==item["sha256"]
            assert sha(ROOT/source["manifest"]["relative"])==source["manifest"]["sha256"]
        if reason=="git_reproducible_expansion":
            assert source["commit"]==commits[folder]
            expanded[folder].append(dict(path=Path(item["relative"]).relative_to(folder+"/src").as_posix(),sha256=item["sha256"]))
    for k,files in expanded.items():
        if files:check_files_at_git(commits[k],files)
    assets=sum(1 for register in proof["registered_origins"] for item in register["kept"] if checked(item).is_file())
    return dict(**record,removal_reasons=dict(explained),duplicates_checked=duplicate_count,products=commits,
                expanded={k:len(files) for k,files in expanded.items()},external_inputs_held=assets)


if __name__=="__main__":
    record=audit()
    print(record)
    (HERE/"CUSTODY.json").write_text(json.dumps(record,indent=2,ensure_ascii=False)+"\n",encoding="utf8",newline="\n")
