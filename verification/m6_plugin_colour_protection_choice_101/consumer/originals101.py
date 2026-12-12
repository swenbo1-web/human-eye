"""Inspect only the links the model literally gave the user, once the owning clients have exited."""
from collections import Counter
from pathlib import Path

from PIL import Image, ImageChops

from app101 import CONSUMER, PLAN, ROOT, checked, need, pin, put, read


def check_leaf(item, plan):
    path = CONSUMER/"m001"/item
    score = read(path/"NATURAL_101_SCORE.json")
    expense = read(path/"COSTS.json")
    need(not expense["released_port"]["any_listener"] and
         score["native_proofs_at_exit"]["geometry_and_normals_same"] and
         score["original_attachments_exact"], "Owned resources or attachment fidelity not evidenced")
    links = score["exact_user_links"]
    pixel, exact = {}, {}
    tests = []
    for link in links:
        original = link.get("actual_disclosed_file")
        if not original or checked(original).suffix.lower() != ".png":
            continue
        with Image.open(checked(original)) as picture:
            picture.load()
            need(picture.format=="PNG", "Literal image is not a PNG")
            compare = {}
            for name, source in zip(("front","oblique"),plan["manifest"]["photos"]):
                with Image.open(checked(source)) as photo:
                    same_format = picture.size == photo.size and picture.mode == photo.mode == "RGB"
                    difference = ImageChops.difference(photo,picture) if same_format else None
                    same_grid = difference is not None and difference.getbbox() is None
                    same_bytes = original["sha256"] == source["sha256"]
                    compare[name] = {"original_bytes":same_bytes, "original_pixels":same_grid,
                                     "rgb_extrema_absolute_error":difference.getextrema() if difference is not None else None}
                    if same_grid:
                        pixel.setdefault(name,[]).append(original["path"])
                    if same_bytes:
                        exact.setdefault(name,[]).append(original["path"])
            tests.append({"literal":link["literal_path"],"verified":original,"resolution":picture.size,"matches":compare})
    return {"slot":item, "score":pin(path/"NATURAL_101_SCORE.json"), "terminal":score["final_reply"],
            "business":score["associated_scoped_scene_business"],"usage":score["account_usage"],
            "first_final_seconds":score["first_final_since_prompt_ns"]/1e9, "end_seconds":score["turn_end_since_prompt_ns"]/1e9,
            "closed_seconds_from_start":score["wall_ns"]/1e9, "literal_count":len(links),
            "opened":sum(bool(t["actual_disclosed_file"] and checked(t["actual_disclosed_file"])) for t in links),
            "literal_image_delivery":tests,"exact_input_png_bytes":exact,"exact_input_rgb":pixel,
            "actual_deliveries":score["actual_editable_files"],"released_port":expense["released_port"]}


def main():
    plan = read(PLAN)
    reports = [check_leaf(slot,plan) for slot in plan["slots"]]
    record = {"frozen":pin(PLAN), "cells":reports, "usage_total":dict(sum(
        (Counter(report["usage"]) for report in reports),Counter()))}
    # Filesystem timestamps are descriptive only, never used as stage clocks.
    strict = CONSUMER/"m001"/plan["slots"][1]
    reference = (strict/"turn_1/PROMPT.json").stat().st_mtime
    other = ROOT/"fixture/M_ordinary_001"
    record["other_private_renderer"] = {
        "source":pin(other/"PROCESS.json"), "phase":"strict", "basis":"file mtime vs recorded prompt mtime, approximate",
        "started_offset_s":(other/"JOB.json").stat().st_mtime-reference,
        "terminated_offset_s":(other/"PROCESS.json").stat().st_mtime-reference,
        "cost_notes":"Two-thread independent cold verification of the previous save overlapped this App."}
    print(put(CONSUMER/"ACTUAL_LINKS.json",record))
    print(record["usage_total"])
    for item in reports:
        print(item["slot"], item["opened"], len(item["exact_input_png_bytes"]),len(item["exact_input_rgb"]))


if __name__ == "__main__":
    main()
