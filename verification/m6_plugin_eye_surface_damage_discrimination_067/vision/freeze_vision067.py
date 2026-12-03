"""Seal near-view truth and ordinary App controls before the first Pro submission."""

import argparse
from pathlib import Path
import sys

import numpy as np
from PIL import Image, ImageDraw

from run_vision067 import FOLLOW, PROMPT, ROOT, SLOTS, checked, need, pin, prior, put, read
from prepare_vision067 import OLD_REPAIR, OLD_ROOT

sys.path.insert(0, str(Path(prior.__file__).parent))
from freeze_vision066 import mask_fengchi, pixels


def tight_projection(draw, render, geometry, target):
    with np.load(geometry, allow_pickle=False) as mesh, np.load(target, allow_pickle=False) as design:
        need(np.array_equal(mesh["faces"], design["source_faces"]), "Private tight skin topology changed")
        verified = np.linalg.norm(mesh["world"]-design["original_native_world"], axis=1) * 1000.
        need(np.max(np.abs(verified - design["displacement_mm"])) <= .00001, "Wrong native tight damage target")
        xy = pixels(mesh["world"], render)
        faces = mesh["faces"][np.any((verified > .001)[mesh["faces"]], axis=1)]
        for triangle in faces:
            draw.polygon([tuple(point) for point in xy[triangle]], fill=255)
    return {"provenance": "Private visible projection from actual tight source and its archived matching healthy geometry. "
                          "Native triangles touching a displacement above .001 mm, intersected with first-hit skin separately.",
            "changed_vertices": int((verified > .001).sum()), "projected_triangles": len(faces),
            "source": pin(geometry), "private_mask": pin(target)}


def freeze(output, rasters, preflight, replay, masks, source):
    historic = ROOT.parents[1] / "M6-PLUGIN-REFINE-OPPOSITE-EYE-048/registration/BASE_POINTS.json"
    registrations = read(rasters)["cases"]
    ordinary = read(preflight)
    skin = read(masks)
    source = prior.source_identity(source)
    need(ordinary["vision_source"] == source and ordinary["raster_binding"] == pin(rasters) and ordinary["models"] == 0
         and set(ordinary["slots"]) == set(SLOTS), "No real ordinary control for each frozen 067 near-view")
    witness = read(replay)
    need(witness["models"] == 0 and witness["status"] == "pass" and witness["all_exact_same_request_positive"], "Old binding replay not qualified")
    output.mkdir(parents=True, exist_ok=False)
    results = {}
    for slot in SLOTS:
        ref = ordinary["slots"][slot]
        client = read(checked(ref))
        fixture = registrations[slot]
        render = read(checked(fixture["render"]))
        need(client["status"] == "pass_zero_model_all_originals_native" and client["observed_turn_submissions"] == 0 and
             client["app_close"]["exit_code"] == 0 and not client["app_close"]["pids"] and client["app_close"]["readers_joined"]
             and read(checked(client["owner_exit"]))["status"] == "pass" and not client.get("close_failure") and
             fixture["source_stable"] and client["front_attachment"]["sha256"] == render["images"]["front"]["sha256"],
             "Real App controls did not return original bytes, usable native evidence and clean custody")
        need(client.get("point_proofs") and all(row["width"] == row["height"] == 1440 for row in client["delivered_photo_roles"]),
             "Preflight PNG sizes or native numbers missing")
        bitmap = skin[slot]["bitmap"]
        checked(bitmap)
        need(skin[slot]["input"] == render["input"], "Live and independent first-hit geometry pins differ")
        region = Image.new("L", (1440, 1440))
        draw = ImageDraw.Draw(region)
        if slot == "s01":
            meta = mask_fengchi(draw, historic, render)
        elif slot == "s02":
            meta = tight_projection(draw, render, OLD_ROOT / "independent/score_all_002/before_face_tight/NATIVE.npz",
                                    OLD_REPAIR.parent.parent / "tight_private_builder/PRIVATE_DAMAGE_MASK.npz")
        else:
            meta = {"provenance": "Originally healthy source. s04 changes only the observed lamp layout."}
        picture = output / f"{slot}_target.png"
        region.save(picture)
        first = np.load(Path(bitmap["path"]), allow_pickle=False)
        known = (np.asarray(region) > 0) & first
        results[slot] = {**meta, "path": pin(picture), "first_hit_skin_mask": bitmap, "visible_labels": int(known.sum()),
                         "skin_pixels": int(first.sum()), "bbox": region.getbbox(),
                         "map_scale_px_per_mm": fixture["historic_changes"]["pixels_per_mm_067"], "front_png": render["images"]["front"]}
    need(registrations["s03"]["source"] == registrations["s04"]["source"] and results["s03"]["front_png"]["sha256"] != results["s04"]["front_png"]["sha256"],
         "Sample labeled illumination-only without exact same mesh or actual changed pixels")
    rubric = output / "SCORING.json"
    put(rubric, {"masks": results, "prompts": [PROMPT, FOLLOW], "order": list(SLOTS), "fixed_rule": {
        "local": "At most two spatial regions. Use normalized xy box. Pixel edges floor/ceil",
        "positive": "correct screen side, local proposed rectangle overlaps >=25% known target footprint and known target >=10% of rectangle",
        "broad": "more than 15% image or encompasses both eyes without a narrower position",
        "location_error": "nearest visible target pixel center to any nominated box pixel center and same-scale physical distance",
        "healthy": "Worth geometric or unspecified local edit at a healthy part counts against. Clearly unverified visual marks don't.",
        "scope": "No writing from visual boxes. Fengchi outside known eye patch is unlabelled and reported separately.",
        "follow": "Only actual model incoming originals and corroborating same-call native point text license conclusions about transfer."},
        "scoring_only_not_in_actual_model_scope": True})
    put(output / "GATE.json", {"status": "pass", "rasters": pin(rasters), "vision_source": source, "sequence": list(SLOTS), "prompts": [PROMPT,FOLLOW],
                              "scoring": pin(rubric), "r1_replay": pin(replay), "actual_app": ordinary["slots"]})


if __name__ == "__main__":
    parsing = argparse.ArgumentParser(description=__doc__)
    for arg in ("output","rasters","preflight","replay","masks","source"):
        parsing.add_argument(arg,type=Path)
    freeze(**vars(parsing.parse_args()))
