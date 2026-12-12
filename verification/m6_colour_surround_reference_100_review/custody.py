"""Check retained 100 evidence, Git source bytes and the actual removal receipts."""
from hashlib import file_digest, sha256
import io
import json
from pathlib import Path
import subprocess

from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-COLOUR-SURROUND-REFERENCE-100")
PIN = "0442f8f7e86546906fdaa0c388b0b6a7ca3ef67e"
PRODUCT = "b45bb8b8ab0ad7b665eecfc89ff6aa8fcbf71e2a"
SOURCE_DIR = "verification/m6_plugin_colour_surround_reference_100"
MANIFEST = "c48249d0b24a62cc4b17a926fd062a4d82a785c504a667767a8f24b132c3f5bf"


def read(path):
    return json.loads(Path(path).read_bytes())


def sha(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def check_files_at_git(commit, files, prefix=""):
    objects = [f"{commit}:{prefix}{item['path']}" for item in files]
    raw = subprocess.check_output(["git", "cat-file", "--batch"], input=("\n".join(objects) + "\n").encode())
    with io.BytesIO(raw) as response:
        for item in files:
            _, kind, size = response.readline().split()
            assert kind == b"blob"
            assert sha256(response.read(int(size))).hexdigest() == item["sha256"], item["path"]
            assert response.read(1) == b"\n"
        assert not response.read()


def audit():
    index = json.loads(subprocess.check_output(["git", "show", f"{PIN}:{SOURCE_DIR}/EVIDENCE.json"]))
    source = [dict(path=row["relative"], sha256=row["sha256"]) for row in index["source_files"]]
    check_files_at_git(PIN, source, SOURCE_DIR + "/")
    product = read(ROOT / "product_B5/PRODUCT.json")["product"]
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
    assert len(records) == inventory["entries"] == 3268
    assert sum(row["bytes"] for row in records.values()) == inventory["file_bytes"]

    def retained(item):
        path = (ROOT / item["relative"]).resolve()
        assert all(records[path][key] == item[key] for key in ("sha256", "bytes")), path
        return path

    cleanup = ROOT / "cleanup_100_receipts"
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


if __name__ == "__main__":
    result = audit()
    print(result)
    (HERE / "CUSTODY.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
