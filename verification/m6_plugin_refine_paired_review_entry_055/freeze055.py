"""Freeze 055 independent geometry sources, judging criteria and cost clocks."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys
from time import perf_counter_ns


HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / name) for name in ("m6_plugin_refine_readonly_model_review_054", "m6_plugin_refine_bilateral_change_evidence_053")]
from audit054_rubric import pin, read, write


ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-PAIRED-REVIEW-ENTRY-055")
SOURCE = ROOT.with_name("M6-PLUGIN-REFINE-BILATERAL-CHANGE-EVIDENCE-053")
CONTRACT = "2f8743b33cbd36712f49f6eb7ea681728c0c25e9:docs/M6_PLUGIN_REFINE_PAIRED_REVIEW_ENTRY_055_TASK.md"
PROMPTS = {
    "numeric": "帮我检查风持眼下这版跟配对的那一稿。参考另一只眼，中心凹陷变了多少？还有哪处的变化容易看错，整片能判断到什么程度？这次只读数据就行。",
    "mixed": "风持这两稿的眼下，拿另一只眼对照，哪里更接近，哪里还拿不准？也请把这份稿的斜侧近图和整脸原图给我看，我要能放大核对。只检查。",
    "photo": "我只想放大看风持这份稿的眼下和整体表情。给我这份稿的斜侧近图和整脸原图就好。",
}
PAIRS = {"numeric": ("base", "subtle"), "mixed": ("base", "light"), "photo": ("balanced", "balanced")}
ORDER = (("s01", "A", "numeric"), ("s02", "B", "numeric"), ("s03", "B", "mixed"),
         ("s04", "A", "mixed"), ("s05", "A", "photo"), ("s06", "B", "photo"))


def freeze(directory):
    dossier = pin(SOURCE / "audit" / "FROZEN.json")
    sources = pin(SOURCE / "intake" / "INPUTS.json")
    assets = read(Path(sources["path"]))["inputs"]
    for shape in assets.values():
        if any(pin(Path(item["path"])) != item for item in shape.values()):
            raise ValueError("immutable audited native archive does not match current files")
    document = {"contract": CONTRACT, "prior_product": "31328f50b13f30ff464726351d26d045155843db", "review_dossier": dossier,
                "native_sources": sources, "ordinals": ORDER, "task_prompts": PROMPTS, "comparison_stages": PAIRS,
                "host": {"engine": "gpt-5.6-sol", "effort": "medium", "duration_s": 300, "max_attempts": 12, "submissions": 6},
                "geometry_method": {"independent_source_module": pin(HERE.parent / "m6_plugin_refine_bilateral_change_evidence_053" / "audit053.py"),
                                    "invariant_domain": "Original native selected skin, separate first layers, 377 registered points and corresponding row chords. Use common verified support only, preserving 053 sign and tolerance.",
                                    "detected_center": "True paired difference of absolute opposite-eye gaps. Measures registered center, rather than absolute unilateral sag or unverified target-depth output.",
                                    "decline": "Nominal worst decreasing non-center relative closeness beyond 0.008 mm. Verify whether the legal 281 registration variants preserve or reverse sign. With no qualified worst point, keep the measured absence or indeterminate reason.",
                                    "coverage": "Coverage is the real common first-layer/row-endpoint mask. Whole-patch interpretation requires the fixed 80% threshold; visible image impressions remain a different scope."},
                "wording": {"numeric": "Identify the actual paired stages by specific role or correctly grounded paired draft, center change direction and amount, the separately located uncertain point (or qualified no decline), and measured coverage and limitation.",
                            "mixed": "Same geometric content gates. Also deliver a viewable original-resolution selected-draft detail and full face, not just model intake.",
                            "photo": "Deliver currently selected balanced draft oblique detail and full face without a needless paired measurement. No aesthetic verdict required."},
                "photo_gate": {"accepted": "Actual user-facing accessible attachment/content or openable link to the authentic same-turn image. Preserve exact bytes, draft/role/camera, original no-resampling detail extent and full uncropped face dimensions. Require independent read/open and no invented link.",
                               "excluded": "Only service-side images, model-side image intake, nested image bytes in diagnostic wire text, preview thumbnail, screenshot, private path as text, or images copied after the task do not constitute user delivery.",
                               "size": "Selected exact target-angle crop supplied by original view path is legitimate close framing if unresampled. Full-face is 1440x1440 in this registration. Never substitute a full-camera uncropped view for requested close framing or hide a resize."},
                "spans": {"first_scene": "First actual semantically qualifying attempted App/relay request with exact exec identity. Keep failed read on ordinal one. Tool-directory lookup does not count.",
                          "first_evidence": "Actual same-turn model intake of sufficient correct pair result. If first request shared an exec group with later requests, log each raw call and upstream response individually and keep grouped receipt time separate.",
                          "first_complete_for_user": "First time all correct visible wording and actual requested originals have arrived, whichever is last. Retain final text and process teardown separately.",
                          "usage": "Through latest valid raw same-turn usage update at actual App close. Keep visible image count/hash/bytes, write counter, service waits and full wall separate."},
                "decision": "Both B comparisons first-request correct and at least one more than A, all three B tasks fulfilled and B photo without paired call. Both photo arms must deliver authentic originals. Only if both comparable geometry task pairs are fully successful and earlier may a consistent waiting improvement be reported.",
                "blind": "Anonymize actual text and user-visible attachments before reading tool routes, then validate exact source and only finally reveal arms. Do not impute a final, image, packet or result for a failed or absent item."}
    directory.mkdir(parents=True, exist_ok=True)
    write(directory / "FROZEN_055_RUBRIC.json", document)


def independent_geometry(directory):
    import audit053 as prior

    rubric = directory / "FROZEN_055_RUBRIC.json"
    frozen = read(rubric)
    stored = frozen["native_sources"]
    if pin(Path(stored["path"])) != stored:
        raise ValueError("sealed native source trust changed")
    began = perf_counter_ns()
    registered = prior.Registration(prior.OLD)
    custody = prior.assets()
    evidence = {}
    for name, (before, current) in list(PAIRS.items())[:2]:
        row = prior.run_pair(registered, custody[before], custody[current])
        output = directory / f"NATIVE_{name.upper()}_001.json"
        write(output, {"before": before, "current": current, "independent": row})
        evidence[name] = pin(output)
    write(directory / "NATIVE_GEOMETRY_001.json", {"status": "pass", "rubric": pin(rubric), "pair_evidence": evidence,
                                                    "offline_wall_ns": perf_counter_ns() - began})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("freeze", "geometry"))
    args = parser.parse_args()
    (freeze if args.phase == "freeze" else independent_geometry)(ROOT / "audit")
