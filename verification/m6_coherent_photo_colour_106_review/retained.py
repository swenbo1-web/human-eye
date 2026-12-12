"""Verify the 106 inventory, scoped cleanup, shuttered processes and delivery files."""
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
SOURCE_DIR = "verification/m6_plugin_coherent_photo_colour_106"

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-COHERENT-PHOTO-COLOUR-106")
PRODUCT = "99a6eac3de58e32eda8897adfa9a5ee0b6ef3341"
PIN = "dcba9c1f087585df5c54806f0739b0f0f3052d0e"
MANIFEST = "7f61b05c85db44de89d923e2100fd1e59d07e31fd7424261b4910a338c30a356"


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
    assert len(records) == inventory["entries"] == 3005
    assert sum(row["bytes"] for row in records.values()) == inventory["file_bytes"]

    def retained(item):
        path = (ROOT / item["relative"]).resolve()
        assert all(records[path][key] == item[key] for key in ("sha256", "bytes")), path
        return path

    cleanup = ROOT / "cleanup_106_receipts"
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
            assert path.suffix in {".json", ".npz", ".zip", ".exr", ".log", ".bin", ".jsonl", ".py", ".lock", ".html", ".txt"}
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
    cleanup = ROOT / "cleanup_106_receipts"
    proof = read(cleanup / "CLEANUP_RESULT.json")["post_cleanup_proof"]
    prior=Path("D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-REFERENCE-105")
    assert sha(prior/"RAW_INVENTORY.json")=="4bcff57709abda48dda2cf83c77b1489b81362f750f1b2cdf62d38f1f584bcd5"
    pinned={Path(r["path"]).resolve():r["sha256"] for r in read(prior/"RAW_INVENTORY.json")["files"]}
    prior_count=0
    reasons, expanded = Counter(), {"product_B":[], "product_B2":[]}
    commits = {"product_B":"6cd2c4b4c1293e74f7162202eea458ee6da88a3d", "product_B2":PRODUCT}
    for line in (cleanup / "ACTUAL_DELETIONS.jsonl").read_bytes().splitlines():
        removal = json.loads(line)
        item, reason, source = removal["file"], removal["basis"], removal["recovery"]
        reasons[reason] += 1
        if reason=="byte_identical_to_retained_source":
            original=checked(source).resolve()
            if not original.is_relative_to(ROOT):
                assert original.is_relative_to(prior) and pinned[original]==source["sha256"]
                prior_count+=1
            assert source["sha256"] == item["sha256"]
        if reason=="git_reproducible_expansion":
            folder=Path(item["relative"]).parts[0]
            assert source["commit"] == commits[folder]
            expanded[folder].append(dict(path=Path(item["relative"]).relative_to(folder+"/src").as_posix(), sha256=item["sha256"]))
    for branch, files in expanded.items():
        assert len(files)==252
        custody.check_files_at_git(commits[branch],files)
    assert proof["terminal_links"]==[] and len(proof["reopened"])==1339
    samplers=Counter()
    for registry in proof["registered_origins"]:
        for row in registry["kept"]:
            checked(row)
            samplers[registry["sampler"]]+=1
    assert set(samplers)=={"Linear"}
    capture=read(ROOT / "engineering/b_artec_002/texture/VERIFY.json")["value"]
    assert capture["verified"]
    links=capture["user_delivery"]["links"]
    assert len(links)==len(set(links.values()))==5
    for path in links.values():
        assert Path(path) in pictures_or_scenes(ROOT)
    assert prior_count==22
    return dict(**record,removal_reasons=dict(reasons), matches_in_105=prior_count, engineering_links=links, checked_sampler_files=dict(samplers))


def pictures_or_scenes(base):
    proof=read(base/"cleanup_106_receipts/CLEANUP_RESULT.json")["post_cleanup_proof"]
    return {Path(r["path"]) for r in proof["reopened"] if r["kind"] in {"decoded_png","cold_blender_reopen"}}


if __name__ == "__main__":
    summary=audit()
    (HERE/"CUSTODY.json").write_text(json.dumps(summary,indent=2,ensure_ascii=False)+"\n",encoding="utf8",newline="\n")
