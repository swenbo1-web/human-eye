"""Build and bind one private nearest-entry candidate from exact accepted 049 bytes."""
from __future__ import annotations

import argparse
import ast
import difflib
import hashlib
import json
from pathlib import Path, PurePosixPath
import subprocess
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
OUT = Path("D:/HumanEye/runs/M6-PLUGIN-NEAREST-ENTRY-002/candidate")
BASE = OUT.parents[1] / "M6-049-R3-FINAL-REPLACEMENT/candidate/PINS.json"
BASE_PINS_SHA = "d30196668038e72c1315c5f9a36825c2197b06a283006244e701594217622567"
BASE_SOURCE = "7075c79b8aff6821e3cb37882b7123be2728cbf38972f34b93e05ef8afa8e50c"
BASE_WHEEL = "308dd624cb4916b28bbe2decae87ac0a80d05dfad793da5afecebc65ac698964"
EDITION = "9.7.2+k049ne002"
TARGET = "human_eye_plugin/live_spatial_mcp.py"
BUILD = "verification/build_candidate_release.py"
SOURCE_COUNT = 145


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def pin(path):
    path = Path(path).resolve(strict=True)
    raw = path.read_bytes()
    return {"path": str(path), "bytes": len(raw), "sha256": sha(raw)}


def read(path):
    return json.loads(Path(path).read_bytes())


def verify(ref):
    path = Path(ref["path"]).resolve(strict=True)
    current = pin(path)
    if (current["bytes"], current["sha256"]) != (ref["bytes"], ref["sha256"]):
        raise ValueError("frozen bytes changed: " + str(path))
    return path


def write(path, raw):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(raw)


def save(path, value):
    write(path, (json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False)+"\n").encode("utf8"))
    return pin(path)


def replace(raw, old, new, count=1):
    if raw.count(old) != count:
        raise ValueError("unexpected source anchor: " + repr(old[:100]))
    return raw.replace(old, new)


def patch_source(source):
    old = b"\n\n\ndef _spatial_task_query(arguments):"
    new = (b"\n\n_SURFACE_NEAREST_TOOL_SCHEMA = next(\n"
           b"    tool for tool in SPATIAL_TASK_TOOLS_SCHEMA if tool['name'] == 'human_eye_surface_nearest')"
           + old)
    source = replace(source, old, new)
    source = replace(source,
        b"        if spatial_task != self.spatial_task_only:\n",
        b"        if name != _SURFACE_NEAREST_TOOL_SCHEMA['name'] and spatial_task != self.spatial_task_only:\n")
    source = replace(source,
        b"            tools = copy.deepcopy(SPATIAL_TASK_TOOLS_SCHEMA if self.spatial_task_only else LIVE_MCP_TOOLS_SCHEMA)\n",
        b"            schema = (SPATIAL_TASK_TOOLS_SCHEMA if self.spatial_task_only else\n"
        b"                      [*LIVE_MCP_TOOLS_SCHEMA, _SURFACE_NEAREST_TOOL_SCHEMA])\n"
        b"            tools = copy.deepcopy(schema)\n")
    ast.parse(source, filename=TARGET)
    return source


def baseline():
    baseline_ref = pin(BASE)
    data = read(BASE)
    if (baseline_ref["sha256"] != BASE_PINS_SHA or data["source_sha256"] != BASE_SOURCE
            or data["source_count"] != SOURCE_COUNT or data["wheel"]["sha256"] != BASE_WHEEL):
        raise ValueError("wrong previously accepted 049 release")
    wheel = verify(data["wheel"])
    stock_binding = read(verify(data["binding"]))
    if stock_binding["source_files"] != data["source_manifest"] or stock_binding["identity"] != data["identity"]:
        raise ValueError("stock binding manifest disagrees")
    live = Path(data["site"]).resolve(strict=True)
    files = {}
    with ZipFile(wheel) as package:
        for row in stock_binding["source_files"]:
            path = row["path"]
            original = package.read(path)
            if original != (live/path).read_bytes() or sha(original) != row["sha256"]:
                raise ValueError("stock wheel/installation source drift: " + path)
            files[path] = original
    return baseline_ref, data, stock_binding, files


def make_patch(before, after):
    return "".join(difflib.unified_diff(
        before.decode("utf8").splitlines(keepends=True), after.decode("utf8").splitlines(keepends=True),
        fromfile="a/"+TARGET, tofile="b/"+TARGET)).encode("utf8")


def extract_wheel(wheel, site, manifest):
    with ZipFile(wheel) as archive:
        members = archive.namelist()
        if len(members) != len(set(members)):
            raise ValueError("duplicate wheel names")
        for name in members:
            rel = PurePosixPath(name)
            if rel.is_absolute() or ".." in rel.parts or ":" in name or "\\" in name or name.endswith("/"):
                raise ValueError("wheel member is not a regular relative file")
            write(site / Path(*rel.parts), archive.read(name))
    if not all(pin(site/row["path"])["sha256"] == row["sha256"] for row in manifest):
        raise ValueError("installed manifest disagrees")


def process(argv, cwd, label, timeout):
    p = subprocess.run(argv, cwd=cwd, capture_output=True, timeout=timeout)
    write(OUT/(label+".stdout"), p.stdout)
    write(OUT/(label+".stderr"), p.stderr)
    p.check_returncode()
    if p.stderr:
        raise ValueError("unexpected " + label + " diagnostic")


def install_binding(data, stock_binding, manifest, runtime, release):
    source = runtime["source_sha256"]
    site = release / "site-packages"
    stock_entry = verify(data["launcher"]).read_bytes()
    stock_admin = verify(data["admin"]).read_bytes()
    if sha(stock_entry) != stock_binding["launcher_sha256"] or sha(stock_admin) != stock_binding["admin_sha256"]:
        raise ValueError("stock launcher/administration disagrees")
    entry = replace(stock_entry, data["version"].encode("ascii"), EDITION.encode("ascii"), 2)
    entry = replace(entry, BASE_SOURCE.encode("ascii"), source.encode("ascii"), 3)
    admin = replace(stock_admin, sha(stock_entry).encode("ascii"), sha(entry).encode("ascii"))
    dest_entry = release/"admin/target_runtime_entry.py"
    dest_admin = release/"admin/installed_release.py"
    write(dest_entry, entry)
    write(dest_admin, admin)
    identity = {key: runtime[key] for key in stock_binding["identity"] if key != "distribution_version"}
    identity["distribution_version"] = EDITION
    binding = save(release/"admin/RUNTIME_BINDING.json", dict(stock_binding, target_release=str(release),
        site_packages=str(site), identity=identity, source_files=manifest, launcher_sha256=sha(entry),
        admin_sha256=sha(admin)))
    return identity, pin(dest_entry), pin(dest_admin), binding


def main(prepare_only=False):
    base_pin, data, binding, files = baseline()
    original = files[TARGET]
    candidate = patch_source(original)
    patch = make_patch(original, candidate)
    if prepare_only:
        print(patch.decode("utf-8"), end="")
        return
    if patch != (HERE/"NEAREST_ENTRY.patch").read_bytes():
        raise ValueError("frozen patch does not match the minimal source transformation")
    if not patch or candidate == original:
        raise ValueError("missing candidate change")
    OUT.mkdir(parents=True, exist_ok=False)
    write(OUT/"NEAREST_ENTRY.patch", patch)
    source = OUT/"source"
    combined = {**files, TARGET:candidate}
    manifest = [{"path": key, "sha256": sha(value)} for key,value in sorted(combined.items())]
    extras = data["packaging_sources"]
    for rel, blob in combined.items():
        write(source/rel, blob)
    for rel, ref in extras.items():
        verified = verify(ref)
        if (Path(data["source"])/rel).read_bytes() != verified.read_bytes():
            raise ValueError("packaging input differs from 049: " + rel)
        write(source/rel, verified.read_bytes())
    dependency = verify(pin(data["dependency_python"]))
    build_dir = OUT/"build"
    process([str(dependency), "-I", "-B", str(source/BUILD), "--output", str(build_dir), "--version", EDITION],
            source, "BUILDER", 90)
    build = read(build_dir/"BUILD.json")
    runtime = build["runtime_identity"]
    if (runtime["source_files"] != manifest or runtime["source_sha256"] == BASE_SOURCE
            or not build["deterministic_rebuild"]):
        raise ValueError("candidate wheel did not identify the single new source generation")
    wheel_row, = [x for x in build["artifacts"] if x["file"].endswith(".whl")]
    wheel = build_dir / wheel_row["file"]
    wheel_ref = pin(wheel)
    if wheel_ref["sha256"] != wheel_row["sha256"]:
        raise ValueError("candidate wheel bytes changed")
    release = (OUT/".human-eye/releases"/EDITION).resolve()
    site = release/"site-packages"
    extract_wheel(wheel, site, manifest)
    identity, launcher, admin, bound = install_binding(data, binding, manifest, runtime, release)
    command = [str(dependency), "-I", "-B", launcher["path"]]
    process([*command, "identity"], OUT, "STARTUP", 40)
    startup = read(OUT/"STARTUP.stdout")
    if (any(startup["runtime_identity"][key] != value for key,value in identity.items())
            or startup["launcher"]["binding_sha256"] != bound["sha256"]
            or len(startup["runtime_identity"]["source_files"]) != SOURCE_COUNT):
        raise ValueError("readback did not identify the fixed candidate installation")
    if baseline()[3] != files:
        raise ValueError("baseline original changed during the candidate build")
    changed = [rel for rel, blob in combined.items() if files[rel] != blob]
    if changed != [TARGET]:
        raise ValueError("unexpected product diff")
    pins = dict(
        schema="m6-plugin-nearest-entry-002-candidate-v1", status="installed_identity_verified",
        source_sha256=identity["source_sha256"], source_count=SOURCE_COUNT, source_manifest=manifest,
        version=EDITION, identity=identity, site=str(site), release=str(release), source=str(source),
        dependency_python=str(dependency), binding=bound, launcher=launcher, admin=admin, wheel=wheel_ref,
        build=pin(build_dir/"BUILD.json"), startup=pin(OUT/"STARTUP.stdout"), patch=pin(OUT/"NEAREST_ENTRY.patch"),
        design=pin(HERE/"DESIGN.md"), builder=pin(__file__), baseline=base_pin,
        baseline_wheel=data["wheel"], baseline_source_sha256=BASE_SOURCE, packaging_sources=extras,
        changed_sources=changed,
        arm=dict(source_sha256=identity["source_sha256"], version=EDITION, source_file_count=SOURCE_COUNT,
                 site_packages=str(site), role="049 nearest-entry private candidate", command_prefix=command,
                 binding=bound),
    )
    print(json.dumps(save(OUT/"PINS.json", pins), ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--print-patch", action="store_true")
    main(parser.parse_args().print_patch)
