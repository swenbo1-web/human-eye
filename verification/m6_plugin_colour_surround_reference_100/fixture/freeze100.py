"""Freeze the real 099 originals and scoring-only inputs for 100."""
from argparse import ArgumentParser
from hashlib import file_digest
import json
from pathlib import Path
import time

import numpy as np
from PIL import Image

BASE = Path("D:/HumanEye/runs")
OLD = BASE / "M6-PLUGIN-SELECTED-COLOUR-FOOTPRINT-099"
ROOT = BASE / "M6-PLUGIN-COLOUR-SURROUND-REFERENCE-100"
ART = OLD / "fixture"
FOOTPRINT =  {
    "full": ("b_final_full_revert_004/texture", ART/"reused_001/PUBLIC.json", "texture", 195),
    "half": ("b_final_half_004/texture", ART/"reused_001/PUBLIC.json", "texture", 72),
    "holdout": ("b_final_saved_holdout_004/holdout", ART/"holdout_001_corrected/PUBLIC.json", "holdout", 54),
}
KEEP_CONTROLS = ("healthy", "light", "normals", "geometry", "foreground", "wrong_layer", "shared")
RGB_CLASSIFICATION_CASES = [
    {"case":"closer","before":[112,106,90],"proposal":[106,103,95],"reference":[100,100,100],"expected":"closer"},
    {"case":"farther","before":[112,106,90],"proposal":[116,108,79],"reference":[100,100,100],"expected":"farther"},
    {"case":"mixed","before":[111,106,90],"proposal":[106,107,94],"reference":[100,100,100],"expected":"mixed"},
    {"case":"equal","before":[117,106,90],"proposal":[83,106,90],"reference":[100,100,100],"expected":"equal"},
    {"case":"newly_wrong","before":[100,100,100],"proposal":[100,101,100],"reference":[100,100,100],
     "expected":"farther","previously_correct":True},
    {"case":"unchanged","before":[104,106,90],"proposal":[104,106,90],"reference":[100,100,100],"expected":"unchanged"},
]


def pin(path):
    path=path.resolve(strict=True)
    with path.open("rb") as stream:
        return {"bytes":path.stat().st_size,"sha256":file_digest(stream,"sha256").hexdigest(),"path":str(path)}


def exact(row):
    file=Path(row["path"])
    real={**row,"path":str(file.resolve(strict=True))}
    assert pin(file)==real
    return file


def read(path):
    return json.loads(path.read_bytes())


def save(path, value):
    with path.open("x",encoding="utf8",newline="\n") as out:
        json.dump(value,out,indent=2,ensure_ascii=False,allow_nan=False)
        out.write("\n")


def rgb(path):
    with Image.open(path) as file:
        return np.asarray(file.convert("RGB"))


def verify_subject(spec):
    checks={role:pin(exact(spec[role])) for role in ("blend","native","studio")}
    checks["actual_colour_image"]=pin(exact(spec["colour_source"]["current"]["image"]))
    checks["pinned_same_source_colour"]=pin(exact(spec["colour_source"]["reference"]["image"]))
    checks["photos"]={key:pin(exact(view["file"])) for key,view in spec["views"].items()}
    assert all(rgb(Path(row["path"])).shape==(1440,1440,3) for row in checks["photos"].values())
    checks["registered_native_positions_uv_normals_material_light_identity"]=spec["native_signatures"]
    checks["registered_source_pose"]=spec["frame"]
    checks["same_side_scene_units_m"]=spec["units_m"]
    return checks


def freeze(output):
    start=time.perf_counter()
    output.mkdir()
    suite={}
    private_jobs={}
    for label,(sub,man,case,count) in FOOTPRINT.items():
        native=OLD/"engineering"/sub
        normal=read(native/"RESULT.json")
        raw=read(native/"SELECTION.json")
        initial=read(man)["cases"][case]
        assert normal["asset"]["sha256"]==initial["blend"]["sha256"]
        box=raw["request"]["box"]
        active=raw["value"]["footprint"]["proposed"]
        assert len(active)==count and len({tuple(r["texel_top_left"]) for r in active})==count
        assert set(f for row in active for f in row["native_faces"]) <= set(initial["writable_faces"])-set(initial["protected_faces"])
        same_source=initial["colour_source"]["reference"]
        packed=rgb(exact(initial["colour_source"]["current"]["image"]))
        proper=rgb(exact(same_source["image"]))
        opposite=packed.copy()
        ids=tuple(np.array([r["texel_top_left"] for r in active]).T[::-1])
        opposite[ids]=np.clip(2*packed[ids].astype(np.int16)-proper[ids].astype(np.int16),0,255).astype(np.uint8)
        assert np.count_nonzero(np.any(opposite!=packed,axis=2))==count
        holder=output/label
        holder.mkdir()
        opposing=holder/"adverse_atlas_scoring_only.png"
        Image.fromarray(opposite).save(opposing)
        suite[label]={"source_registration":pin(man),"case":case,"prior_authenticated_assessment":pin(native/"SELECTION.json"),
                      "prior_ordinary_result":pin(native/"RESULT.json"),"source_pose_native":verify_subject(initial),
                      "registered_selected_front_box":box,
                      "native_allowed_faces":initial["writable_faces"],"registered_hard_protection":initial["protected_faces"]}
        private_jobs[label]={"trial_atlas_original_raw":pin(exact(initial["colour_source"]["current"]["image"])),
                     "pure_registered_same_side_source_colour_readable":pin(exact(same_source["image"])),
                     "held_out_score_only_healthy_actual_photos":{role:pin(exact(row["file"])) for role,row in same_source["views"].items()},
                     "actual_reversed_only_original_candidate_atlas":pin(opposing),
                     "reversed_rule":"In the exact same previously ordinary-approved texels only, clip twice current minus trusted same-side source RGB to [0,255].",
                     "original_actual_selected_texels_and_complete_owners":active,
                     "natural_authority":False}
    register=read(ART/"reused_001/PUBLIC.json")
    controls={role:verify_subject(register["cases"][role]) for role in KEEP_CONTROLS}
    formal={}
    for role in ("s01","s02"):
        base=OLD/"consumer/formal004"/role
        evidence=read(base/"FORMAL_EVIDENCE.json")
        selected=evidence["actual_model_selections_and_causal_evidence"][0]
        formal[role]={"raw_actual_evidence":pin(base/"FORMAL_EVIDENCE.json"),"first_tool_arguments":selected["request"],
                      "actual_first_model_selection_id":selected["execution_id"],
                      "old_visible_answer_kept_at":pin(base/"turn_1/FINAL.txt")}
    wrong=register["cases"]["light"]
    save(output/"FROZEN.json",{"source_sha":"39b0bf7175af30f7be5191077efa88edf26398ca",
                             "causal_and_visual_controls":controls,"material_trial_source_cases":suite,
                             "old_natural_selection_and_literal_strict_flag":formal,
                             "isolated_private_scoring":"Controls classified after exact native input checks. Private scoring pins and adverse bitmaps never enter product or model.", "freeze_wall_s":time.perf_counter()-start,
                             "frozen_ns":time.time_ns()})
    save(output/"PRIVATE_SCORE_PLAN.json",{"no_engineering_as_formal_model_trial":True,
        "true_wrong_light_actual_photographs_for_null_comparison":
             {role:pin(exact(row["file"])) for role,row in wrong["views"].items()},
        "frozen_rgb_cases_as_8bit_observed_channels":RGB_CLASSIFICATION_CASES,
        "render_recipe":"Same original scene with exact actual valid texture plan; evaluate declared channels signed against re-render of registered full clean source. Only after render check hidden healthy photo.",
        "frozen_inputs":pin(output/"FROZEN.json"),"reversed_cases":private_jobs})
    print(pin(output/"FROZEN.json"))
    print(pin(output/"PRIVATE_SCORE_PLAN.json"))


if __name__=="__main__":
    cli=ArgumentParser()
    cli.add_argument("output",type=Path)
    args=cli.parse_args()
    assert args.output.resolve().parent==(ROOT/"fixture").resolve()
    freeze(args.output)
