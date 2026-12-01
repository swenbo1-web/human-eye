"""Verify the sealed 023 inventory and both Git and runtime source identities."""
from __future__ import annotations

import argparse
from hashlib import file_digest, sha1, sha256
import json
from pathlib import Path
import subprocess
import tarfile


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def hash_file(path):
    with path.open("rb") as source:
        return file_digest(source, "sha256").hexdigest()


def git(repo, *args):
    return subprocess.check_output(["git", "-C", str(repo), *args])


def blob_id(data):
    return sha1(f"blob {len(data)}\0".encode("ascii") + data).hexdigest()


def trees(repo, commit):
    records = git(repo, "ls-tree", "-r", "-z", commit)
    out = {}
    for record in records.split(b"\0"):
        if record:
            header, name = record.split(b"\t", 1)
            out[name.decode()] = header.split()[2].decode()
    return out


def verify(raw, repo):
    handoff = read(repo / "verification/m6_plugin_dent_measure_and_view_023/HANDOFF.json")
    product = handoff["product"]
    delivery = "89a3039ac8b3eb1c799a4912c270fb06ecdc1b85"
    assert git(repo, "rev-parse", delivery + "^").decode().strip() == product
    inventory = raw / "RAW_INVENTORY.json"
    assert hash_file(inventory) == "807a716dd472d8b5c5425c6275cae97605ee0b40069bc7e1769077a0800100a3"
    declared = read(inventory)
    seen = set()
    size = 0
    for entry in declared["files"]:
        p = (raw / entry["relative"]).resolve(strict=True)
        assert p.is_relative_to(raw) and p == Path(entry["path"]).resolve(strict=True) and p not in seen, p
        seen.add(p)
        assert p.stat().st_size == entry["bytes"] and hash_file(p) == entry["sha256"], p
        size += entry["bytes"]
    assert size == declared["file_bytes"] and len(seen) == declared["entries"]
    for pin in handoff["artifacts"].values():
        p = Path(pin["path"]).resolve(strict=True)
        assert p in seen and p.stat().st_size == pin["bytes"] and hash_file(p) == pin["sha256"]
    pins = read(raw / "candidate_005/PRODUCT.json")
    tracked = trees(repo, product)
    assert product == pins["commit"] == pins["product"]["commit"]
    identity = pins["product"]["identity"]
    with tarfile.open(pins["archive"]["path"]) as archive:
        for pin in identity["source_files"]:
            path = pin["path"]
            data = archive.extractfile(path).read()
            assert sha256(data).hexdigest() == pin["sha256"]
            assert blob_id(data) == tracked[path]
            assert (raw / "candidate_005/src" / path).read_bytes() == data
    delivered = git(repo, "diff", "--name-only", "-z", product, delivery).decode().split("\0")
    evidence = trees(repo, delivery)
    files = [p for p in delivered if p]
    for p in files:
        assert p.startswith("verification/m6_plugin_dent_measure_and_view_023/")
        assert blob_id((repo / p).read_bytes()) == evidence[p]
    return dict(inventory_sha256=hash_file(inventory), inventory_entries=len(seen), inventory_bytes=size,
                handoff_items=len(handoff["artifacts"]), product_commit=product,
                git_archive_extracted_runtime_sources=len(identity["source_files"]),
                runtime_source_identity=identity["source_sha256"], delivery_commit=delivery,
                delivery_files=len(files))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("raw", type=Path)
    parser.add_argument("repo", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    result = json.dumps(verify(args.raw.resolve(), args.repo), ensure_ascii=False, indent=2) + "\n"
    if args.out:
        args.out.write_text(result, encoding="utf-8", newline="\n")
    else:
        print(result, end="")
