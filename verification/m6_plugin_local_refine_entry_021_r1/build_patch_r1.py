"""Export the incremental product patch and independently reproduce exact runtime bytes."""
from __future__ import annotations

from hashlib import file_digest
import json
import os
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-LOCAL-REFINE-ENTRY-021-R1").resolve()
SOURCE = ROOT / "candidate/src"
BASE = "a566bb5b3b023cc4cea5188fc498f74fb6e04258"
ARCHIVE = ROOT.parent / "M6-PLUGIN-LOCAL-REFINE-ENTRY-021/candidate/base.tar"
PARENT_PATCH = HERE.parent / "m6_plugin_local_refine_entry_021/PRODUCT.patch"
PATCH = HERE / "PRODUCT_R1.patch"
CHANGED = ["pyproject.toml", *[
    "human_eye_plugin/" + name for name in (
        "blender_mcp_host.py", "live_spatial_mcp.py", "local_refine.py", "local_refine_native.py",
        "local_refine_visual.py", "local_refine_delivery.py", "local_refine_reopen_worker.py",
        "local_refine_skill.md",
    )
]]


def digest(path):
    with path.open("rb") as f:
        return file_digest(f, "sha256").hexdigest()


def manifest(root):
    return {p.relative_to(root).as_posix(): digest(p) for p in sorted(root.rglob("*"))
            if p.is_file() and "__pycache__" not in p.parts}


def build():
    index = ROOT / "candidate/R1_DIFF.index"
    if index.exists() or PATCH.exists():
        raise ValueError("Exclusive product patch path already exists")
    repo = subprocess.check_output(["git", "rev-parse", "--absolute-git-dir"], cwd=HERE, text=True).strip()
    env = {**os.environ, "GIT_INDEX_FILE": str(index)}
    clean = ["git", "-c", "core.autocrlf=false", "-c", "core.whitespace=cr-at-eol"]
    git = [*clean, f"--git-dir={repo}", f"--work-tree={SOURCE}"]
    subprocess.run([*git, "read-tree", BASE], cwd=SOURCE, env=env, check=True)
    subprocess.run([*git, "apply", "--cached", "--whitespace=nowarn", str(PARENT_PATCH)], cwd=SOURCE, env=env, check=True)
    pre = subprocess.check_output([*git, "write-tree"], cwd=SOURCE, env=env, text=True).strip()
    subprocess.run([*git, "add", "-f", "--", *CHANGED], cwd=SOURCE, env=env, check=True)
    observed = subprocess.check_output([*git, "diff", "--cached", "--name-only", pre], cwd=SOURCE, env=env,
                                       text=True).splitlines()
    if set(observed) != set(CHANGED):
        raise ValueError("Candidate high-level changes differ from the frozen product boundary")
    patch = subprocess.check_output([*git, "diff", "--cached", "--binary", "--no-ext-diff", pre, "--", *CHANGED],
                                    cwd=SOURCE, env=env)
    with PATCH.open("xb") as target:
        target.write(patch)
    rebuilt = ROOT / "candidate/reproduced"
    rebuilt.mkdir()
    subprocess.run(["tar", "-xf", str(ARCHIVE), "-C", str(rebuilt)], check=True)
    for p in (PARENT_PATCH, PATCH):
        subprocess.run([*clean, "apply", "--check", "--whitespace=nowarn", str(p)], cwd=rebuilt, check=True)
        subprocess.run([*clean, "apply", "--whitespace=nowarn", str(p)], cwd=rebuilt, check=True)
    a, b = manifest(SOURCE), manifest(rebuilt)
    if a != b:
        raise ValueError(f"Patch did not recreate source bytes: {sorted(k for k in a.keys() | b.keys() if a.get(k)!=b.get(k))}")
    receipt = {"status":"pass", "base":BASE, "patched_021_tree":pre, "prior_patch_sha256":digest(PARENT_PATCH),
               "incremental_patch_sha256":digest(PATCH), "verified_file_count":len(a), "changed":observed,
               "candidate_manifest":a}
    with (ROOT/"candidate/PATCH_REPRODUCTION.json").open("x", encoding="utf8", newline="\n") as out:
        json.dump(receipt, out, indent=2)
        out.write("\n")
    print(len(a), observed, receipt["incremental_patch_sha256"])


if __name__ == "__main__":
    build()
