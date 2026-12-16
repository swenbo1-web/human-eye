"""Commission a current-only private launcher from pins held by the registrar."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import shutil
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from reader import check, need, pin, put

FIELDS = ("object_name", "source", "native", "frame", "units_m", "geometry_sha256",
          "appearance_sha256", "rendered_meshes", "skin_material_slots")


def current_from_registration(pair):
    # Only the current object and two registered views enter the manifest.
    # The reader is independent of the original pair and any historical file.
    raw = json.loads(check(pair))["cases"]["registered"]["sources"]["current"]
    return dict({k: raw[k] for k in FIELDS}, views={k: raw["views"][k] for k in ("front", "oblique")})


def commission(directory, source, *, capture, closed, installation):
    check(installation)
    cap = json.loads(check(capture))
    end = json.loads(check(closed))
    need(cap["pid"] == end["pid"] and end["returncode"] == 0 and
         b"Blender quit" in check(end["log"]), "capture_not_closed")
    need(set(source) == set(FIELDS) | {"views"} and set(source["views"]) == {"front", "oblique"},
         "unexpected_source")
    for key in ("source", "native"):
        need(check(source[key]) == check(cap[key]), "source_changed")
    files = dict(source=cap["source"], native=cap["native"],
                 views={k: v["file"] for k, v in source["views"].items()})
    for view in files["views"].values():
        check(view)
    directory.mkdir(exist_ok=False)
    entry = directory/"reader.py"
    shutil.copyfile(HERE/"reader.py", entry)
    manifest = put(directory/"CURRENT.json", dict(schema="m4.current_registration.v1",
                   current=deepcopy(source), files=files, capture=capture, closed=closed))
    return put(directory/"BINDING.json", dict(schema="m4.current_focus_owner.v1", reader=pin(entry),
               installation=installation, registration=manifest, source_sha256=source["source"]["sha256"]))


def run(plan, out):
    source = current_from_registration(plan["pair"])
    need(source["source"]["sha256"] == plan["expected_source_sha256"] and
         source["native"]["sha256"] == plan["expected_native_sha256"], "unexpected_current")
    binding = commission(out/"owner", source, capture=plan["capture"], closed=plan["closed"],
                         installation=plan["installation"])
    # The live test uses its own disposable copy. The immutable originals stay in place.
    copy = out/"work.blend"
    with copy.open("xb") as stream:
        stream.write(check(source["source"]))
    old = HERE.parent/"m4_m6_registered_strip_live_112"
    work = pin(copy)
    config = dict(site=json.loads(check(plan["installation"]))["installation"],
                  binding=binding, blender=json.loads(check(plan["closed"]))["binary"],
                  commands=["capture_registered_strip_state"], fixture=pin(old/"isolated_host.py"),
                  controls=["reopen", "foreground", "camera", "mesh", "finish"],
                  current=work, other=work, region=plan["region"])
    result = put(out/"PLAN.json", config)
    print(json.dumps(dict(binding=binding, plan=result)))


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("plan", type=Path)
    cli.add_argument("out", type=Path)
    args = cli.parse_args()
    run(json.loads(args.plan.read_bytes()), args.out.resolve())
