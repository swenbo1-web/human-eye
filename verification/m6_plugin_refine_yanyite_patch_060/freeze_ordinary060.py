"""Freeze source-only intake and ordinary editing evidence before 060 outcomes."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess


ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-YANYITE-PATCH-060")
REPO = Path(__file__).resolve().parents[2]
CONTRACT = "aef670ccdf3279d4768683b866a38e7fad61f6c8:docs/M6_PLUGIN_REFINE_YANYITE_PATCH_060_TASK.md"
PRODUCT = "1e0ecce5604be8af1b61c3426a8c66f1be8a370a"
INCIDENT = ROOT.with_name("M6-PLUGIN-EYE-CAUSE-018") / "fixtures" / "yanyite" / "public" / "SKIN_ANCHOR_001.json"


def pin(path):
    path = Path(path).resolve(strict=True)
    return {"path": str(path), "size": path.stat().st_size, "sha256": sha256(path.read_bytes()).hexdigest()}


def source(path):
    versioned = f"{PRODUCT}:{path}"
    content = subprocess.check_output(["git", "show", versioned], cwd=REPO)
    return {"git_object": versioned, "size": len(content), "sha256": sha256(content).hexdigest()}


def freeze(path):
    protocol = {
        "cycle": "M6-PLUGIN-REFINE-YANYITE-PATCH-060",
        "contract": CONTRACT,
        "product": PRODUCT,
        "ordinary_route_source": {Path(name).name: source(f"human_eye_plugin/{name}") for name in (
            "local_refine.py", "local_refine_native.py", "local_refine_sparse.py", "local_refine_transition_guide.py",
            "local_refine_occlusion.py", "local_refine_visual.py")},
        "public_archive_anchor_only": pin(INCIDENT),
        "ordinary_046_method": pin(REPO / "verification/m6_plugin_refine_transition_guide_046/ORDINARY.md"),
        "pretrial_requirements": {
            "same_environment": "Real production-style tools/list and calls in a private ordinary GUI, same product, fresh isolated current start per arm, A then B, exact source bytes, operator's same predeclared outward full stroke, no Pro or user-direction UI.",
            "source_identity": ["Real reopen receipts for 018 geometry state p043ea1f0bbf2 and recognized reference; role, file hash, scene, view layer, frame, meters per unit, full object world matrix, source object and native/evaluated mesh mapping. Record any private no-shape-change preparation with source byte and native-array comparison.",
                                "Single-user, local mesh in Object Mode with no modifiers, supported relative shape key/root mix; named prior repair key absent, old key state fixed. No bypass of original evaluated-to-native triangle and loop mapping.",
                                "Use a freshly issued exact region_ref from real current evaluation. Current original triangle, polygon, ordered corners and loops, same barycentric position, nearest actual scene first-hit and matching matrix. The historical anchor authorizes only the recognized cheek surface after local current identity is recomputed."],
            "public_authority": ["Freeze public pose/units/cameras, three authorized two-view original-pixel marks with registered native triangle/interior barycentric identifiers and operator's allowed direction, licensed writable native support, explicit lower-lid and other-eye hard masks, plus semantic keep-original continuation line. Retain the original photo annotation and time.",
                                 "Every guide segment is a genuine native mesh edge (not only a tessellation diagonal), carries source triangle and both incident source face status; every endpoint is in nonzero effective brush support and outside all marker corners/protection. Audit topology and main-skin identity, including marker material separate from guide and target polygon. Do not call the line a permission boundary.",
                                 "The two input cameras are geometry qualified and both actual foreground-first rays reach the same native material point. Retain original-coordinate crops and cameras unchanged. Existing target code expects 1/8-pixel quantization, ±.5 pixel, ≥5° between view axes, ≥2 px/mm one usable direction, ≤.21 mm combined width, outward lower bound >.105 mm when movement is indicated. No tolerance or camera inferred from a draft.",
                                 "Raw service config projection and actual permissions are audited for both arms. Both lanes know the same public annotation; only B config passes transition_guide. Private targets, health arrays, deformation recipe, mask, errors and score are absent from runtime inputs. Record scorer attestation by digest/boolean before any result, keeping it private."],
            "first_missing": "Record the first witnessed reason with stale/unknown/insufficient separated from refusal and successful bind. Do not broaden support, override visible layer, replace native IDs via score correspondence, change sample or force an alternative stroke.",
        },
        "actual_trial_and_disclosure": {
            "ordinary_chain": ["Capture before native state and estimate, first real ordinary preview, active target readback and protection review, exact same-draft original/current view, commit operation if qualified, readback, cold reopen. Bind session/scope_ref/preview_ref/review_ref, source shape/key digest, tool wire request and result IDs in order.",
                               "Independently check two-view actual moved-face and guide/marker support visibility before and after. Original A repair_sparse does not take the stricter entire deformed-face check, which B's real guided mode does; do not claim equivalent visibility from A's ordinary success or a single center/vertex ray.",
                               "Pin full per-domain native coordinate array, base positions, polygons/edges/loops and triangulation, world matrix, materials, visible/protected layers, original keys and authored shading unchanged. Distinguish authored-normal edits from derived neighbors and visible RGB effects under fixed camera/light. Record vertices, native faces, unsupported known/unknown area and source samples; stage and actual rollback if refusal.",
                               "Check explicit whole genuine footprint against authorized native skin, two hard regions and outside; every unexpected motion, new proper intersection, new orientation reversal, or required proof unknown blocks a save. Independent collision accounting names pre-existing versus new hits and current capture work limits. Unproved normals or photos are reported with their scope."],
            "two_arm_equivalence": "Same fresh start and public geometry inputs, outward complete original stroke on same strength and original limits. Fixture-control lighting/foreground and other differences each scoped outside the positive pair. Evaluate actual world displacements with the frozen unit, not summed desired offsets. Compare actual peak, total, per-target samples and line. Same-dose only if difference <=.006 mm, B peak <= A, and required target/guard conditions pass.",
            "no_write_controls": ["Actual same-source normal and lighting-only controls: own legitimate reference input, prove visible illumination changes for light control and exact same native geometry and key state. Same-render alone cannot distinguish shape.",
                                  "Actual current Yanyite foreground control probes the stage and affected native geometry independently, with parent bind unaffected if refusal is deliberately later. A catchall host/script failure cannot prove a protection guard. Note planted front/back source point and whether actually writes transiently or restores before refusal.",
                                  "Existing 046 wrong material, mark/line overlap, external state, stale preview, missing line and revert may be reused explicitly as historical, unless true Yanyite-specific identity failure is the first gate. A new state must be verified from real native receipts; no generic `isError` alone counts."],
            "actual_delivery": "Only legally reviewed previews get one real stored file associated with chosen operation and digest. New independent Blender PID reopens each actual file, checks source object, pose and layer, exact shape with owned key at one, exact starting shape at zero, then exact selected state at one again. Capture non-owned layers and allowed native topology before/all stages. Distinguish unavailable files, legitimate refusal and bad write. Use real source-bound same-camera images at original sizes, and pin/release all owned process/port/temp resources."},
        "limits": {"ordinary_calls_and_captures": "Count actual business, pending/failed responses, real bytes and wall windows. Record preflight and old reused controls separately.",
                   "timing": "Annotator, production prepare, host/provider, measure/solver/check, HQ, write, cold reopen, cleanup and full wall, avoid overlap double counts. Preserve inconclusive gates and unmeasured cost.",
                   "privacy": "No access to private healthy arrays, damage recipe, region labels or independent score in this audit. A separately signed scorer owns validity and fixed area/3D aggregate and says when outcome interpretation is permitted.",
                   "scope_of_conclusion": "Area scoring uses real cold readback. Both fixed-area quality measures and guard conditions must improve past proven error to claim a benefit. Acceptance of a file and photometric differences do not by themselves grade aesthetics."},
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as output:
        json.dump(protocol, output, ensure_ascii=False, indent=2)
        output.write("\n")
    return pin(path)


if __name__ == "__main__":
    print(freeze(ROOT / "audit" / "FROZEN_ORDINARY_060.json"))
