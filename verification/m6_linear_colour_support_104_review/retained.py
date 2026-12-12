"""Verify the 104 inventory, scoped cleanup, shuttered processes and delivery files."""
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
SOURCE_DIR = "verification/m6_plugin_linear_colour_support_104"

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104")
PRODUCT = "709826eadde712f6d6e927b5d9ac8aee2675c096"
PIN = "338b996f25e94cfd07004e2ebdf17560a78f5453"
MANIFEST = "0e3ac1e712996953f5500cea6c676377ce8e257353d67eaa49714d6aa1754256"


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
    assert len(records) == inventory["entries"] == 2705
    assert sum(row["bytes"] for row in records.values()) == inventory["file_bytes"]

    def retained(item):
        path = (ROOT / item["relative"]).resolve()
        assert all(records[path][key] == item[key] for key in ("sha256", "bytes")), path
        return path

    cleanup = ROOT / "cleanup_104_receipts"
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
            assert path.suffix in {".json", ".npz", ".log", ".exr", ".partial", ".txt"}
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
    cleanup = ROOT / "cleanup_104_receipts"
    proof = read(cleanup / "CLEANUP_RESULT.json")["post_cleanup_proof"]
    reasons, expanded = Counter(), {"product_A":[], "product_B":[]}
    commits = {"product_A":"44c9035ea0961526dd1de1f2012d684bcf97afce", "product_B":PRODUCT}
    for line in (cleanup / "ACTUAL_DELETIONS.jsonl").read_bytes().splitlines():
        removal = json.loads(line)
        item, reason, source = removal["file"], removal["basis"], removal["recovery"]
        reasons[reason] += 1
        if reason=="byte_identical_to_retained_source":
            assert checked(source).resolve().is_relative_to(ROOT)
            assert source["sha256"] == item["sha256"]
        if reason=="git_reproducible_expansion":
            folder=Path(item["relative"]).parts[0]
            assert source["commit"] == commits[folder]
            expanded[folder].append(dict(path=Path(item["relative"]).relative_to(folder+"/src").as_posix(), sha256=item["sha256"]))
    for branch, files in expanded.items():
        assert len(files)==250
        custody.check_files_at_git(commits[branch],files)
    opened = 0
    for row in proof["terminal_links"]:
        for delivered in row["markdown_links"]:
            path = (ROOT / delivered["retained"]["relative"]).resolve()
            assert path == Path(delivered["literal"]) and delivered["opened_file"]
            assert sha(path)==delivered["retained"]["sha256"]
            opened += 1
    for row in proof["sources"]:
        checked(row["stamp"])
    pidcheck=read(cleanup/"PID_LINK_CHECK.json")
    assert pidcheck["reopened_and_rechecked"]["sha256"]==sha(cleanup/"CLEANUP_RESULT.json")
    assert pidcheck["final_receipts"]==[5,5] and opened==10
    assert len(proof["reopened"])==sum(pidcheck["opened_kinds"].values())==1123
    assert pidcheck["host_port_count"]==19
    samplers=Counter()
    for registry in proof["registered_sources_both_samplers"]:
        for row in registry["kept"]:
            checked(row)
            samplers[registry["sampler"]]+=1
    assert set(samplers)=={"Closest","Linear"}
    return dict(**record,removal_reasons=dict(reasons), reopened_links=opened, source_photos=len(proof["sources"]),
                checked_sampler_files=dict(samplers), confirmed_ports=pidcheck["host_port_count"])


if __name__ == "__main__":
    summary=audit()
    (HERE/"CUSTODY.json").write_text(json.dumps(summary,indent=2,ensure_ascii=False)+"\n",encoding="utf8",newline="\n")
