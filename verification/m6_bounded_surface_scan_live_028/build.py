"""Rebuild 028 source checkouts from fixed Git objects and the original 027 patch.

No algorithm transform, install, Blender launch or timing benchmark is performed.
The archive helpers are byte copies; their old controllers are reference only.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import tarfile
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PRIVATE = HERE / "private"
BASE = "ba79e2f1ca79f4651a3acaef90988fef9a1a9fc6"
PATCH_COMMIT = "ff4b928fc36b3f999977e64be2871fc73e7e3d6f"
PATCH_PATH = "verification/m6_bounded_surface_scan_027/patches/B.patch"
PATCH_SHA = "84b85546968b3b88617cfcb0658422c9ce6bc120fd623a391f661218b43fae21"
PATCH_BLOB = "ee2985b69d24b60f064fa48c23c2b9dc8381e4b5"
ARCHIVE = "6ab4e53409e539c71a377f48708f2f8725db6dde"
CONTRACT = "60e898b764a14a922ca00ec7c245b9d309fa2842:docs/M6_BOUNDED_SURFACE_SCAN_LIVE_028_TASK.md"
CHANGED_SHA = {
    "human_eye_plugin/surface_proximity.py": "95a3cd270628cea6e7cdf17c63c20106ded163d8ae4b8e8bbbb9d1c26445c03f",
    "human_eye_plugin/task_query.py": "3a23ebc85c256cd738df6d40c02d0159676dbf08f05124ab40d44e35a216546e",
    "human_eye_plugin/scene_cache.py": "bda693934f94b902f227bff99dff26c10a0ce9f18c0700acb48e7920e7b2bc26",
    "human_eye_plugin/surface_scan.py": "8fe05d18cf06de8e42d9fee8b32bffde58747ce511ceeea140efcf2cf9506ccd",
}
SOURCE_SPECS = {
    "asset": ("96fce78b98cb749885792112e039a406744d282b", "verification/m4_surface_scan_001/qualification/assembly.blend", "assembly.blend"),
    "pose_native_metered": (ARCHIVE, "verification/m4_surface_scan_001_opt1/engineering/pose_native_metered.py", "pose_native_metered.py"),
    "wire_meter": (ARCHIVE, "verification/m4_surface_scan_001_opt1/engineering/wire_meter.py", "wire_meter.py"),
    "pose_patch": (ARCHIVE, "verification/m4_surface_scan_001/worker/POSE_PATCH.json", "POSE_PATCH.json"),
    "export_snapshot": (ARCHIVE, "verification/m4_surface_scan_001/qualification/export_snapshot.py", "export_snapshot.py"),
    "base_snapshot": (ARCHIVE, "verification/m4_surface_scan_compact_facts_001/engineering/run_01/base_ACTUAL_SNAPSHOT.json", "BASE_SNAPSHOT.json"),
    "edit_snapshot": (ARCHIVE, "verification/m4_surface_scan_compact_facts_001/engineering/run_01/edit_ACTUAL_SNAPSHOT.json", "EDIT_SNAPSHOT.json"),
    "run_candidate": (ARCHIVE, "verification/m4_surface_scan_compact_facts_001/engineering/run_candidate.py", "run_candidate.py"),
    "original_patch": (PATCH_COMMIT, PATCH_PATH, "B.patch"),
}


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def blob_sha(raw):
    return hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()


def artifact(path):
    path = Path(path).resolve(strict=True)
    raw = path.read_bytes()
    return {"path": str(path), "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def write_once(path, raw):
    path = Path(path).resolve()
    if not path.is_relative_to(HERE):
        raise ValueError("028 build output escaped owned directory")
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_bytes() != raw:
            raise ValueError("existing frozen output differs: " + str(path))
    else:
        with path.open("xb") as stream:
            stream.write(raw)
    return artifact(path)


def fresh_json(path, value):
    return write_once(path, json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False).encode("utf8") + b"\n")


def checked(ref):
    current = artifact(ref["path"])
    if any(current[k] != ref[k] for k in ("bytes", "sha256")):
        raise ValueError("bound source changed: " + ref["path"])
    return Path(current["path"])


def sources():
    manifest = PRIVATE / "source/SOURCE.json"
    if manifest.exists():
        doc = json.loads(manifest.read_bytes())
        for ref in doc["files"].values():
            checked(ref)
        return doc
    started = time.perf_counter()
    files = {}
    for alias, (commit, relative, name) in SOURCE_SPECS.items():
        reference = commit + ":" + relative
        blob = git("rev-parse", reference).decode().strip()
        raw = git("cat-file", "blob", blob)
        if blob_sha(raw) != blob:
            raise ValueError("Git source blob verification failed: " + reference)
        if alias == "asset" and (len(raw) != 711300 or hashlib.sha256(raw).hexdigest() != "7f6452d1d706a9f2db31126eb3aa7d08622e37a28abb9610992006bad5f5ad66"):
            raise ValueError("contract asset identity differs")
        if alias == "pose_native_metered" and blob != "51665ddfc0c0e16ed1ea62f83f89c4c288edbd3a":
            raise ValueError("contract metered helper blob differs")
        if alias == "original_patch" and (blob != PATCH_BLOB or hashlib.sha256(raw).hexdigest() != PATCH_SHA):
            raise ValueError("original 027 patch identity differs")
        files[alias] = {**write_once(PRIVATE / "source" / name, raw), "blob": blob, "source": reference}
    patch = json.loads(Path(files["pose_patch"]["path"]).read_bytes())
    if patch != {"object_name": "Obj_008", "location_z_delta_m": -.00075}:
        raise ValueError("archived controlled edit differs")
    result = {"schema": "m6-028-fixed-source-v1", "contract": CONTRACT, "files": files,
        "interpretation": "Git byte copies. run_candidate is archival reference only; current launch uses source-only isolated production_server.main. No installation or live validation implied.",
        "wall_s": time.perf_counter() - started, "Blender_started": False, "Git_mutations": 0}
    fresh_json(manifest, result)
    return result


def source_roots():
    names = git("ls-tree", "--name-only", BASE).decode().splitlines()
    return ["human_eye_plugin", "human_eye_module1_operators", *[n for n in names if n.endswith(".py") or n in ("pyproject.toml", "README.md")]]


def _apply_one(original, patch_lines):
    original = original.splitlines(keepends=True)
    result, position, at = [], 0, 0
    while at < len(patch_lines):
        header = patch_lines[at]
        if not header.startswith("@@ "):
            at += 1
            continue
        match = re.match(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", header)
        if match is None:
            raise ValueError("bad original patch hunk")
        target = int(match.group(1)) - 1
        if target < position:
            raise ValueError("overlapping original patch hunks")
        result.extend(original[position:target])
        position, at = target, at + 1
        while at < len(patch_lines) and not patch_lines[at].startswith("@@ "):
            row = patch_lines[at]
            if row[:1] in (" ", "-"):
                if position >= len(original) or original[position] != row[1:]:
                    raise ValueError("original patch context mismatch")
                if row.startswith(" "):
                    result.append(original[position])
                position += 1
            elif row.startswith("+"):
                result.append(row[1:])
            elif row.startswith("\\"):
                raise ValueError("unsupported no-newline original patch")
            else:
                raise ValueError("invalid original patch line")
            at += 1
    result.extend(original[position:])
    return ''.join(result).encode("utf8")


def patched_sources():
    doc = sources()
    raw = checked(doc["files"]["original_patch"]).read_bytes()
    if hashlib.sha256(raw).hexdigest() != PATCH_SHA:
        raise ValueError("027 patch changed")
    lines, groups, current = raw.decode("utf8").splitlines(keepends=True), {}, None
    index = 0
    while index < len(lines):
        row = lines[index]
        if row.startswith("--- a/"):
            relative = row[len("--- a/"):].rstrip("\r\n")
            index += 1
            if index >= len(lines) or lines[index] != "+++ b/" + relative + "\n" or relative not in CHANGED_SHA or relative in groups:
                raise ValueError("original patch path differs")
            current = relative
            groups[current] = []
        elif current is not None:
            groups[current].append(row)
        else:
            raise ValueError("unexpected original patch prefix")
        index += 1
    if set(groups) != set(CHANGED_SHA):
        raise ValueError("original patch must change the same four modules")
    result = {}
    for relative, group in groups.items():
        raw = _apply_one(git("show", BASE + ":" + relative).decode("utf8"), group)
        if hashlib.sha256(raw).hexdigest() != CHANGED_SHA[relative]:
            raise ValueError("rebuilt B differs from 027 original: " + relative)
        ast.parse(raw)
        result[relative] = raw
    return result


def build(arm):
    if arm not in ("A", "B"):
        raise ValueError("A/B required")
    directory = PRIVATE / "runtime" / arm
    repo = directory / "repo"
    marker = directory / "BUILD.json"
    if marker.exists():
        result = json.loads(marker.read_bytes())
        for row in result["files"]:
            checked(row)
        return result
    if repo.exists():
        raise ValueError("incomplete prior build retained; inspect instead of overwriting")
    started = time.perf_counter()
    roots = source_roots()
    repo.mkdir(parents=True, exist_ok=False)
    archive = git("archive", "--format=tar", BASE, "--", *roots)
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:") as bundle:
        for member in bundle:
            name = PurePosixPath(member.name)
            target = repo.joinpath(*name.parts).resolve()
            if (name.is_absolute() or ".." in name.parts or member.issym() or member.islnk()
                    or not target.is_relative_to(repo.resolve())):
                raise ValueError("unsafe runtime archive member")
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
            elif member.isfile():
                write_once(target, bundle.extractfile(member).read())
    baseline = []
    for row in git("ls-tree", "-r", "-z", BASE, "--", *roots).split(b"\0"):
        if not row:
            continue
        header, name = row.split(b"\t", 1)
        mode, kind, blob = header.decode().split()
        if kind != "blob":
            continue
        relative = name.decode("utf8")
        ref = artifact(repo / relative)
        if blob_sha((repo / relative).read_bytes()) != blob:
            raise ValueError("baseline runtime Git blob mismatch")
        baseline.append({**ref, "relative_path": relative, "blob": blob})
    extraction = {"arm": arm, "baseline": BASE, "repo": str(repo.resolve()), "source_roots": roots, "files": baseline}
    fresh_json(directory / "EXTRACTION.json", extraction)
    patched = patched_sources() if arm == "B" else {}
    for relative, raw in patched.items():
        (repo / relative).write_bytes(raw)
    actual, changed = [], []
    for row in baseline:
        relative = row["relative_path"]
        ref = artifact(repo / relative)
        derived_blob = blob_sha((repo / relative).read_bytes())
        actual.append({**ref, "relative_path": relative, "baseline_blob": row["blob"], "actual_blob": derived_blob})
        if derived_blob != row["blob"]:
            changed.append(relative)
    if set(changed) != (set(CHANGED_SHA) if arm == "B" else set()):
        raise ValueError("runtime differential scope differs")
    result = {"schema": "m6-028-isolated-source-runtime-v1", "status": "built", "arm": arm,
        "baseline_commit": BASE, "repo": str(repo.resolve()), "files": actual, "changed_modules": changed,
        "extraction": artifact(directory / "EXTRACTION.json"),
        "original_027_patch": sources()["files"]["original_patch"] if arm == "B" else None,
        "build_script": artifact(__file__), "contract": CONTRACT, "built_at_UTC": time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        "installation": "source-only isolated checkout; no wheel/venv installation performed",
        "launcher_contract": "same runtime_entry.py invokes unchanged production_server.main",
        "wall_s": time.perf_counter() - started, "Blender_started": False, "Git_mutations": 0}
    fresh_json(marker, result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("sources", "build"))
    parser.add_argument("--arms", nargs="+", choices=("A", "B"), default=["A", "B"])
    args = parser.parse_args()
    if args.stage == "sources":
        result = sources()
        print(json.dumps({"status": "extracted", "manifest": str(PRIVATE / "source/SOURCE.json"), "files": list(result["files"])}))
    else:
        for arm in args.arms:
            result = build(arm)
            print(json.dumps({"arm": arm, "status": result["status"], "repo": result["repo"], "files": len(result["files"])}), flush=True)
