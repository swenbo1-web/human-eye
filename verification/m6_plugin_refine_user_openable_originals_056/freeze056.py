"""Freeze the independent user-openable original-image rubric before 056 turns."""
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_paired_review_entry_055"))
from freeze055 import PROMPTS, ROOT as PRIOR, SOURCE as NATIVE, pin, read, write


ROOT = PRIOR.with_name("M6-PLUGIN-REFINE-USER-OPENABLE-ORIGINALS-056")
CONTRACT = "613b56ef653a0a6e77b04fa6d588cb2e8a39c2db:docs/M6_PLUGIN_REFINE_USER_OPENABLE_ORIGINALS_056_TASK.md"
PRODUCT = "31328f50b13f30ff464726351d26d045155843db"
SLOTS = {"s01": {"case": "photos", "prompt": PROMPTS["photo"], "before": "base", "current": "balanced"},
         "s02": {"case": "mixed", "prompt": PROMPTS["mixed"], "before": "base", "current": "light"}}
ROLES = {"target_angle_preview": (896, 784), "portrait_preview": (1440, 1440)}


def freeze(out):
    p = pin(PRIOR / "intake" / "PLAN.json")
    q = pin(NATIVE / "intake" / "INPUTS.json")
    mixed = pin(PRIOR / "audit" / "NATIVE_MIXED_001.json")
    native = read(Path(q["path"]))["inputs"]
    for stage in {name for s in SLOTS.values() for name in (s["before"], s["current"])}:
        for identity in native[stage].values():
            if pin(Path(identity["path"])) != identity:
                raise ValueError("a sealed native stage no longer reproduces")
    out.mkdir(exist_ok=True, parents=True)
    write(out / "FROZEN_056_RUBRIC.json", {
        "contract": CONTRACT, "original_product": PRODUCT, "ordered_slots": SLOTS, "055_plan": p,
        "055_failed_customer_delivery": pin(PRIOR / "audit" / "FORMAL_AGGREGATE_001.json"),
        "055_mixed_native_truth": mixed, "native_sources": q,
        "fixed_runtime": {"limit_s": 300, "attempts": 12, "model": "gpt-5.6-sol", "effort": "medium", "prompts": 2},
        "media": {"required_current_only": ROLES,
                  "original_is_not_before": "Original means native captured resolution for the selected state, not the baseline file.",
                  "producer": "Genuine ordinary request and reply in this exact authorized session. Reference is produced by the product, never manually inserted. Same image role, current draft/geometry, exact byte digest, decoded pixels/camera and dimensions across the actual product result and file.",
                  "intake": "Prove whether the model actually received each requested PNG and its genuine openable metadata. Bytes held by a client or code-only buffer stay separate. A repeated tool group may re-emit an exact image later; preserve the actual input offset and SHA.",
                  "visible_final": "The final answer or verified native attachment UI event itself exposes two working openable originals. Inspect natural final text first. Record earliest point both valid links are visible, but confirm those targets are also in final.",
                  "ordinary_post_close_open": "Same machine/ordinary user opens each resolved path after exact host teardown. Do not interpret a plain path as a link, follow invented URI, opaque/private cache location, wrong-role file, derived byte change or alias outside the registered publication root. Record actual bytes and decoded pixels, open timestamps and the verifier's identity.",
                  "claim_levels": ["visible original link or supported attachment", "ordinary-user file opened and decoded", "native desktop preview actually displayed", "user personally clicked"],
                  "last_two_require_independent_actual_events": True},
        "mixed_geometry": {"independent_center_nearer_mm": 0.45768660433903596, "valid": 251, "total": 377,
                           "needs_correct_outer_below_site": {"toward_temple_mm": .75, "up_mm": -1.25},
                           "alignment_sensitive": True,
                           "whole_area_unknown": True, "scope": "Comparison to the named paired draft, proven in an actual same-session paired response and actual model intake. Never substitute absolute opposite-eye shape measurements, a fitted ideal, or a whole-face aesthetic claim."},
        "time": {"start": "actual question transmission", "reply": "first eligible genuine service packet for each role",
                 "intake": "when both role originals and links have reached the corresponding real model context",
                 "visible": "first public response event with both opens, and time when the final completed",
                 "open": "start/end of genuine post-teardown open/PNG decode; distinguish later audit time from actual turn cost",
                 "cleanup": "actual App, Blender and service process reaping and port return", "usage": "latest valid same-turn raw updates through App close"},
        "success": "Both fresh formal tasks finish with complete native originals independently opened from real final and the same-turn mixed numerical facts. Preserve first failures, exact attempts, file integrity, writes only in the authorized publication domain, observed resource closure, and the older 055 denominator. No retry or speed extrapolation."})


if __name__ == "__main__":
    freeze(ROOT / "audit")
