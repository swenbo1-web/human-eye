"""Render fixed views from independently verified Blender files and compose without resampling."""
import argparse
from pathlib import Path
import sys
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_visible_support_041"))
from visual041 import independent_tools, pin, read, worker, write

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-BOUNDED-VISIBILITY-052")
ARCHIVE = ROOT.with_name("M6-PLUGIN-REFINE-VISIBLE-SUPPORT-041")
GEOMETRY = ROOT.with_name("M6-PLUGIN-REFINE-CENTER-NOSE-BALANCE-051")
OPTICS = ROOT / "intake/PRESENTATION_OPTICS.json"
ROLES = ("closeup", "target_angle", "portrait")


def freeze_optics():
    basis = ARCHIVE / "intake/SEAM_CAMERA.json"
    source = GEOMETRY / "ordinary/candidate_003/ORDINARY_BIND.json"
    settings = read(basis)["optics"]
    bound = read(source)["body"]
    # Center the registered skin, then include both ends of the 7 mm section
    # in the fixed 14 mm oblique field. No result-dependent recentering.
    settings["closeup"].update(target=bound["anchor_world"], scale=.014,
                                center_triangle=bound["source_triangle"], markers=[])
    OPTICS.parent.mkdir(parents=True, exist_ok=True)
    write(OPTICS, {"optics": settings, "original_camera": pin(basis), "registered_target": pin(source)})


def compose(pictures, title, path):
    from PIL import Image, ImageDraw, ImageFont

    decoded = []
    for row in pictures:
        source = Path(row["path"])
        identity = pin(source)
        if any(identity[field] != row[field] for field in ("sha256", "bytes")):
            raise ValueError("A bound source image changed")
        with Image.open(source) as image:
            decoded.append(image.convert("RGB"))
    width, height = decoded[0].size
    if any(image.size != (width, height) for image in decoded):
        raise ValueError("The fixed camera images have different dimensions")
    sheet = Image.new("RGB", (4*width, height+40), "#eceff2")
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 22)
    for index, (image, label) in enumerate(zip(decoded, title, strict=True)):
        sheet.paste(image, (index*width, 40))
        draw.text((index*width+16, 6), label, fill="#18252e", font=font)
    sheet.save(path)
    return pin(path)


def presentation(case, opened, destination):
    start = perf_counter_ns()
    receipt = read(case / "RESULT.json")
    if receipt["status"] != "saved_verified":
        raise ValueError("Presentation requires a verified delivery")
    saved = receipt["delivery"]["source"]
    native = read(opened)
    if pin(Path(saved["path"])) != saved or native["input"] != saved:
        raise ValueError("The delivered file does not match the verified copy")
    reg = read(case / "LIVE_BALANCE_051.json")["local_refine"]["registration"]
    optics = read(OPTICS)["optics"]
    archived = ARCHIVE / "independent/visual_001"
    presets = {}
    for label, folder in (("base", "before"), ("subtle", "candidate_subtle"), ("light", "candidate_light")):
        old = read(archived / folder / "RENDER.json")
        presets[label] = (old["source"], old["visible_geometry_sha256"])
    presets["balanced"] = (saved, native["evaluated_geometry_sha256"])
    tools = independent_tools()
    destination.mkdir(parents=True, exist_ok=False)
    frames, closures = {}, {}
    for name, (source, digest) in presets.items():
        leaf = destination / name
        leaf.mkdir()
        job = {"source": source, "registration": reg, "evaluated_file_geometry_sha256": digest, "optics": optics}
        process = tools._run_blender(tools.BLENDER, job, leaf, 150, worker=__file__, required_result="RENDER.json")
        receipt = read(leaf / "RENDER.json")
        if receipt["visible_geometry_sha256"] != digest or receipt["frame"] != reg["frame"]:
            raise ValueError("Rendered file shape or pose differs")
        frames[name] = receipt["images"]
        closures[name] = {"render": pin(leaf / "RENDER.json"), "closed": pin(leaf / "CLOSED.json"), **process}
    comparisons = {}
    titles = ("修前", "轻微档", "轻档", "本轮联合稿")
    for role in ROLES:
        pictures = [images[role] for images in frames.values()]
        camera = pictures[0]["camera"]
        if any(x["camera"] != camera for x in pictures):
            raise ValueError("Same-view camera requirement failed")
        comparisons[role] = {"unscaled_comparison": compose(pictures, titles, destination / (role + "_comparison.png")),
                             "individual_originals": dict(zip(presets, pictures, strict=True)), "camera": camera}
    write(destination / "RESULT.json", {"status": "pass", "images": comparisons, "workers": closures,
          "optics": pin(OPTICS), "verified_file": saved, "reopened_metadata": pin(opened),
          "complete_wall_ns": perf_counter_ns() - start})


if __name__ == "__main__":
    if "--" in sys.argv:
        worker(*map(Path, sys.argv[sys.argv.index("--")+1:]))
    else:
        cli = argparse.ArgumentParser(description=__doc__)
        modes = cli.add_subparsers(dest="mode", required=True)
        modes.add_parser("freeze")
        render = modes.add_parser("render")
        render.add_argument("case", type=Path)
        render.add_argument("opened", type=Path)
        render.add_argument("destination", type=Path)
        opts = cli.parse_args()
        if opts.mode == "freeze":
            freeze_optics()
        else:
            presentation(opts.case, opts.opened, opts.destination)
