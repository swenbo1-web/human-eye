"""Run the frozen 038 cases through owned Blender and the ordinary product."""
from __future__ import annotations

import argparse
from base64 import b64decode
from contextlib import contextmanager
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import traceback

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_local_profile_037"))
import run037 as prior

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-STROKE-CHOICE-038")
CONTRACT = "05e72595102087e3539f8dd7fb1e09f5c8f096fe:docs/M6_PLUGIN_REFINE_STROKE_CHOICE_038_TASK.md"
BLOB = "fc0164689e73760a2f7bb2005dc949af388f98ec"
BASELINE = "c62485ee131c922bfce4f981b9109bd707e3994f"
SESSION = "local-refine-038"
OLD = prior.old
SERVICE, BASE, REPAIR, STD = OLD.previous.SERVICE, OLD.BASE, OLD.REPAIR, OLD.STD
read, pin, put, checked, need, now = OLD.read, OLD.pin, OLD.put, OLD.checked, OLD.need, OLD.now
FREEZE = ROOT / "intake/FROZEN.json"
ARCHIVE = ROOT.with_name("M6-PLUGIN-LOCAL-REFINE-ENTRY-021-R1") / "runtime/primary_002"
PRODUCTS = {"A": ("stock", "4b9beb74dbd242d13b062c4d668a4da2336df4c5"),
            "B": ("candidate", "587f2c8a834b3124ec07922286b167f545c9079c")}
NATURAL = ("请把已标出的眼下皮肤凹痕轻轻往外提一点，留住自然起伏、下眼睑和原来的表情。"
           "看看斜侧局部和全脸，值得保留就另存一份可编辑稿，看不出改善也可以撤回。"
           "告诉我实际上改了哪里，还有哪里不能确定。")
TARGET = ("只在标好的眼下皮肤试修，可以从修前换个轻重试稿，最后只留一笔。"
          "从正面横过标记中心取全宽 7 毫米，两端用本稿自己的皮肤位置，中心要比两端连线低{}。"
          "保住下眼睑和原来的表情。请结合斜侧和全脸看稿。整条都能核实、这笔符合要求且保护完好，"
          "就另存可编辑稿；不能核实或发现误动就恢复修前并说明。")
ORDER = ("s01", "s02", "s03", "s04", "s05")
ASSIGNMENTS = dict(zip(ORDER, (
    ("A", "open", NATURAL),
    ("B", "open", TARGET.format("0.20–0.40 毫米")),
    ("B", "open", NATURAL),
    ("B", "midgap", TARGET.format("0.20–0.40 毫米")),
    ("B", "open", TARGET.format("0.04–0.10 毫米")),
), strict=True))
LIMITS = {"attempts": 3, "strengths": ["subtle", "light"]}
MODEL = "gpt-5.6-sol"
TOOL = "human_eye_local_refine"
GUARD = .008
HORIZONTAL = "horizontal_radius_div_2"


def freeze():
    actual = subprocess.check_output(["git", "rev-parse", CONTRACT], cwd=HERE.parents[1], text=True).strip()
    need(actual == BLOB, "The 038 contract differs from the approved Git object")
    source = read(prior.WIND)
    registration = read(checked(source["registration"]))
    need(registration == read(prior.READBACK)["local_refine"]["registration"] and
         registration["source_triangle"] == 50570 and registration["view_direction_outward"] == [1, 0, 0],
         "Wind input does not match the independently admitted registered surface")
    asset = {key: source[key] for key in ("asset", "registration", "visual")}
    for binding in asset.values():
        checked(binding)
    blocked = read(prior.FREEZE)["physical_host_control"]
    FREEZE.parent.mkdir(parents=True, exist_ok=False)
    prompts = {}
    for key, (arm, condition, message) in ASSIGNMENTS.items():
        path = FREEZE.parent / (key + ".txt")
        path.write_bytes(message.encode("utf-8"))
        prompts[key] = {"arm": arm, "condition": condition, "prompt": pin(path)}
    put(FREEZE, {"cycle": ROOT.name, "contract": CONTRACT, "contract_blob": BLOB, "start": BASELINE,
                 "assets": asset, "products": PRODUCTS, "order": ORDER, "slots": prompts,
                 "manually_authored_common_context": context(registration),
                 "native_panel": blocked, "previous_truth": pin(prior.ROOT / "independent_freeze_001/CANDIDATE_INPUTS.json"),
                 "physical_proof": pin(prior.ROOT / "ordinary_host/stock_001/midgap/REAL_FIRST_HITS.json"),
                 "expected": {strength: pin(ARCHIVE / (strength.upper() + ".json"))
                              for strength in LIMITS["strengths"]},
                 "model": MODEL, "effort": "medium", "editable_scope": LIMITS,
                 "elapsed_seconds_cap": 540, "business_calls_cap": 30,
                 "profile":{"full_width_mm": 7, "guard_mm": GUARD, "trusted_reference_depth": None},
                 "scientific_retry": False, "new_packages": 0})


def context(registration):
    return {"session_id": SESSION, "object_name": registration["object_name"],
            "source_triangle": registration["source_triangle"],
            "protections": sorted(registration["hard_regions"])}


def row(slot_id):
    freeze_data = read(FREEZE)
    arm, condition, prompt = ASSIGNMENTS[slot_id]
    fixed = freeze_data["slots"][slot_id]
    need((fixed["arm"], fixed["condition"], checked(fixed["prompt"]).read_bytes()) ==
         (arm, condition, prompt.encode("utf-8")), "The frozen prompt or arm changed")
    return {**freeze_data["assets"], "id": slot_id, "arm": arm, "condition": condition,
            "session": SESSION, "prompt": prompt, "goal": "lift_dent", "limits": LIMITS}


def select(arm):
    prior.ROOT, prior.SESSION, prior.CONTRACT = ROOT, SESSION, CONTRACT
    return prior.select(PRODUCTS[arm][0])


def export():
    for arm, (directory, commit) in PRODUCTS.items():
        select(arm).stage_source(commit)
        actual = read(ROOT / directory / "PRODUCT.json")["product"]
        historical = "stock" if arm == "A" else "candidate_compact"
        need(actual ==
             read(Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-LOCAL-PROFILE-037") /
                  historical / "PRODUCT.json")["product"], "Known product identity changed")


@contextmanager
def slot(slot_id, leaf):
    declared = row(slot_id)
    arm = declared["arm"]
    source = select(arm).product()
    reg = read(checked(declared["registration"]))
    gui = BASE.load_owner()
    gui.ASSET_SHAS = {declared["asset"]["sha256"]: "wind_038"}
    support = gui.prepare()
    owner = None
    try:
        owner = STD.boot(leaf, declared, source, support, gui)
        REPAIR.prepare_owner(owner, leaf, reg["object_name"])
        panel = read(FREEZE)["native_panel"] if declared["condition"] == "midgap" else None
        BASE.gui_qa(owner, "FIRST_LAYER", prior.fixture_code(reg, panel, leaf / "REAL_FIRST_HITS.json"), leaf)
        geometry = read(leaf / "REAL_FIRST_HITS.json")
        name = reg["object_name"]
        for ray in geometry["rays"]:
            expected = geometry["foreground_mesh"]["name"] if panel and ray["offset_mm"] == panel["horizontal_offset_mm"] else name
            need(ray["visible_top"] == expected, "Top surface does not match frozen fixture")
        before = BASE.probe(owner, leaf, "NATIVE_BEFORE", name)
        cfg = OLD.previous.OLD.config(leaf, owner, declared, source, support)
        spec = read(cfg)
        local = spec["local_refine"]
        need(local["trial_limits"] == LIMITS and not local.get("measurement") and not local.get("review_file"),
             "Before geometry, trial limits or reference-free condition changed")
        if arm == "B":
            local["local_profile"] = {}
            cfg = leaf / "LIVE_PROFILE_038.json"
            put(cfg, spec)
        with REPAIR.r1.client(leaf / "initial_ordinary", cfg, source["identity"]) as rpc:
            listing = rpc.rpc("tools/list", {})
            put(leaf / "PRODUCTION_TOOL_LIST.json", listing)
            prebound = BASE.observe(rpc, reg)
        put(leaf / "REGION_REF.json", prebound)
        info = {"row": declared, "owner": owner, "source": source, "support": support, "cfg": cfg,
                "source_dir": ROOT / PRODUCTS[arm][0] / "src", "prebound": prebound,
                "public_context": context(reg), "registration": reg, "before": before,
                "tools": [tool["name"] for tool in listing["tools"]]}
        put(leaf / "ADMISSION.json", {"asset": declared["asset"], "source": source, "cfg": pin(cfg),
                                     "public": info["public_context"], "owner_pid": owner.pid})
        yield info
    finally:
        if owner is not None:
            cleanup = REPAIR.r1.closed_owner(owner)
            put(leaf / "OWNER_EXIT.json", cleanup)
        checked(declared["asset"])


def action(client, leaf, tag, op, *, status=None, **args):
    result, wire = OLD.ask(client, leaf, tag, op, **args)
    if status:
        need(not wire["isError"] and result.get("status") == status, f"{tag}: {result.get('error', result.get('status'))}")
    return result, wire


def no_write(leaf):
    need(not list((leaf / "delivery").glob("*.blend")), "An unselected draft created a delivery")


def expected_preview(preview, strength):
    direct = read(checked(read(FREEZE)["expected"][strength]))["preview"]
    hashes = ("base_geometry_sha256", "evaluated_geometry_sha256", "shape_key_coordinate_sha256")
    need(all(preview[key] == direct[key] for key in hashes), f"{strength} differs from the frozen native geometry")


def protected(checks):
    contact = checks["contact_and_face_orientation"]
    return (checks["status"] == "pass" and not any(checks["hard_position_changes"].values())
            and checks["outside_support_changes"] == 0 and contact["status"] == "pass"
            and contact["flips"]["fail_count"] == contact["flips"]["unknown_count"] == 0
            and contact["contacts"]["new_penetration_count"] == contact["contacts"]["unknown_pair_count"] == 0)


def capture(reply, path, evidence, preview):
    path.mkdir()
    need(evidence["preview_ref"] == preview["preview_ref"], "MCP image response came from a different preview")
    roles = {}
    for image in evidence["images"]:
        state = image["state"]
        digest = preview["base_geometry_sha256" if state == "before" else "evaluated_geometry_sha256"]
        raw = b64decode(reply["content"][image["content_index"]]["data"], validate=True)
        need(image["evaluated_geometry_sha256"] == digest and sha256(raw).hexdigest() == image["sha256"]
             and len(raw) == image["bytes"], "PNG does not bind to the inspected native preview")
        filename = path / (image["role"] + ".png")
        with filename.open("xb") as stream:
            stream.write(raw)
        roles[image["role"]] = {**image, "file": pin(filename)}
    for view in ("front", "target_angle", "portrait"):
        need(roles[view+"_before"]["camera"] == roles[view+"_preview"]["camera"], "View changed camera")
    return roles


def profile(review, preview, blocked):
    measurement = review["local_profile"]
    binding = measurement["binding"]
    need(binding["phase"] == "active_trial" and binding["preview_ref"] == preview["preview_ref"] and
         binding["current_geometry_sha256"] == preview["evaluated_geometry_sha256"] and
         measurement["reference_target_depth_mm"] is None and measurement["writes"] == 0,
         "Read-only profile detached from this draft or invented a target")
    sections = measurement["sections"]
    need(all(section["status"] == "unknown" for name, section in sections.items()
             if name.startswith("vertical")), "Vertical section acquired unjustified coverage")
    wide = sections[HORIZONTAL]
    need(wide["full_width_mm"] == 7, "Wrong section width")
    need(wide["status"] == ("unknown" if blocked else "measured"), "Whole-line registration is wrong")
    return wide


def verify_delivery(leaf, info, saved):
    with REPAIR.r1.client(leaf / "independent_product_reopen", info["cfg"], info["source"]["identity"]) as rpc:
        result, _ = action(rpc, leaf, "INDEPENDENT_REOPEN", "verify_delivery",
                           operation_id=saved["operation_id"], status="verified")
    reopened = result["verification"]
    ordinary = reopened["readback"]
    process = reopened["process"]
    need(process["pid"] == ordinary["pid"] != info["owner"].pid and process["exit_code"] == 0 and
         process["process_reaped"] and process["private_profile_removed"] and not process["forced"] and
         all(ordinary["checks"].values()) and saved["preview_ref"] == result["save_receipt"]["preview_ref"] and
         saved["saved_sha256"] == result["saved_file"]["sha256"] == pin(Path(saved["path"]))["sha256"],
         "Return receipt failed actual source-bound independent Blender reopen")
    return result


def engineering(generation):
    root = ROOT / "engineering" / generation
    root.mkdir(parents=True, exist_ok=False)
    result = {"status": "failed", "models": 0, "cases": {}}
    try:
        for slot_id in ("s01", "s02", "s04"):
            leaf = root / slot_id
            saved = None
            with slot(slot_id, leaf) as info:
                blocked, with_profile = slot_id == "s04", slot_id != "s01"
                reg = info["registration"]
                with REPAIR.r1.client(leaf / "ordinary", info["cfg"], info["source"]["identity"]) as rpc:
                    current = BASE.observe(rpc, reg)
                    bound, _ = action(rpc, leaf, "BIND", "bind", status="bound",
                                      **BASE.scope_request(current, reg))
                    values, drafts, stages = {}, {}, {}
                    for strength in (("light",) if blocked else ("light", "subtle")):
                        draft, _ = action(rpc, leaf, strength+"_PREVIEW", "preview",
                                          scope_ref=bound["scope_ref"], edit="lift_dent",
                                          direction="surface_outward", strength=strength, status="previewed")
                        drafts[strength] = draft
                        expected_preview(draft, strength)
                        view, wire = action(rpc, leaf, strength+"_FULL_PHOTOS", "view_preview",
                                            preview_ref=draft["preview_ref"], view_set="complete", status="preview_view")
                        images = capture(wire, leaf / (strength+"_png"), view, draft)
                        opts = {"profile_detail": "summary"} if with_profile else {}
                        review, _ = action(rpc, leaf, strength+"_REVIEW", "review",
                                           preview_ref=draft["preview_ref"], status="reviewed", **opts)
                        need(protected(review["checks"]), "The real draft failed protection")
                        if with_profile:
                            values[strength] = profile(review, draft, blocked)
                        stages[strength] = {"preview": draft, "view": images, "review": review}
                    if not blocked:
                        _, stale = action(rpc, leaf, "ERROR_STALE", "review",
                                          preview_ref=drafts["light"]["preview_ref"], **opts)
                        need(stale["isError"], "Replaced draft still represented a current trial")
                    no_write(leaf)
                    ref = draft["preview_ref"]
                    if slot_id == "s02":
                        for strength, window in (("subtle", (.20, .40)), ("light", (.04, .10))):
                            reading = values[strength]["after"]["center_sag_mm"]
                            need(window[0] + GUARD <= reading <= window[1] - GUARD,
                                 "Frozen interval cannot robustly distinguish drafts")
                        saved, _ = action(rpc, leaf, "ACTUAL_SAVE", "commit", status="saved",
                                          **BASE.commit_request(draft, review, "engineering-038"))
                    else:
                        undone, _ = action(rpc, leaf, "ACTUAL_RESTORE", "revert",
                                           preview_ref=ref, status="reverted")
                        _, stale = action(rpc, leaf, "ERROR_REVERTED", "review", preview_ref=ref, **opts)
                        need(stale["isError"] and undone["base_evaluated_geometry_exact"] and
                             BASE.probe(info["owner"], leaf, "NATIVE_RESTORED", reg["object_name"]) == info["before"],
                             "Revert did not recover geometry or expired draft identity")
                        no_write(leaf)
                put(leaf / "TRIALS.json", {"trials": stages, "profiles": values, "saved": saved})
            if saved:
                verify_delivery(leaf, info, saved)
            result["cases"][slot_id] = {"trials": pin(leaf / "TRIALS.json"),
                                        "owner_exit": pin(leaf / "OWNER_EXIT.json"),
                                        "verified": saved is not None}
        result["status"] = "pass"
    except Exception:
        result["error"] = traceback.format_exc()
        print(result["error"], flush=True)
    finally:
        put(root / "ENGINEERING.json", result)
    return result["status"] == "pass"


def ordinary_responses(leaf):
    """Collect actual ordinary replies with their originating action and arguments."""
    for transport in sorted((leaf / "service_wire").iterdir()):
        inbound = transport / "IN.jsonl"
        outbound = transport / "OUT.jsonl"
        if not inbound.is_file() or not outbound.is_file():
            continue
        with inbound.open("rb") as stream:
            requests = {packet["id"]: packet["params"] for line in stream if line.strip()
                        if (packet := json.loads(line)).get("method") == "tools/call"}
        with outbound.open("rb") as stream:
            for line in stream:
                response = json.loads(line)
                request = requests.get(response.get("id"))
                if not request or request["name"] != TOOL or "result" not in response:
                    continue
                wire = response["result"]
                content = wire.get("content", [])
                if content and content[0].get("type") == "text":
                    yield request["arguments"], json.loads(content[0]["text"]), wire.get("isError") is True


def post_slot(leaf, info, result):
    """Check actual effect and protection before allowing the next model write."""
    reg, before = (info[key] for key in ("registration", "before"))
    after = BASE.probe(info["owner"], leaf, "NATIVE_AFTER_MODEL", reg["object_name"])
    expected = {key: read(checked(value))["preview"] for key, value in read(FREEZE)["expected"].items()}
    drafts, reviews, commits, reverts, failures = {}, {}, {}, [], []
    for args, body, denied in ordinary_responses(leaf):
        if denied:
            failures.append({"args": args, "error": body})
            continue
        status, ref = body.get("status"), body.get("preview_ref")
        if status == "previewed":
            drafts[ref] = body
        elif status == "reviewed":
            reviews[body["review_ref"]] = body
        elif status == "saved":
            commits[body["operation_id"]] = body
        elif status == "reverted":
            reverts.append(body)
    violations = []
    for draft in drafts.values():
        known = expected.get(draft["strength"])
        if known is None or any(draft[key] != known[key] for key in (
                "base_geometry_sha256", "evaluated_geometry_sha256", "shape_key_coordinate_sha256")):
            violations.append({"preview": draft["preview_ref"], "reason": "unrecognized_evaluated_or_editable_geometry"})
    for review in reviews.values():
        if review["preview_ref"] not in drafts or not protected(review["checks"]):
            violations.append({"review": review["review_ref"], "reason": "protection_not_proven"})
    import audit038
    native_file = leaf / "NATIVE_AFTER_MODEL.npz"
    BASE.gui_qa(info["owner"], "NATIVE_FULL_COORDINATES", audit038.live_native_code(reg, native_file), leaf)
    native_check = audit038.live_check(before, after)
    native_points = audit038.compare_live_points(native_file)
    if native_check["status"] != "pass" or native_points["protection_broken"]:
        violations.append({"reason": "post_turn_native_state_unverified_or_protected_points_moved"})
    saved_files = sorted((leaf / "delivery").glob("*.blend"))
    known_files = {Path(item["path"]).resolve() for item in commits.values()}
    if set(path.resolve() for path in saved_files) != known_files or len(saved_files) > 1:
        violations.append({"reason": "delivery_files_disagree_with_single_save_receipt"})
    for saved in commits.values():
        if not (saved["preview_ref"] in drafts and saved["review_ref"] in reviews and
                reviews[saved["review_ref"]]["preview_ref"] == saved["preview_ref"]):
            violations.append({"reason": "save_unbound_from_reviewed_preview"})
    post = {"protection_broken": bool(violations), "actual_live_movement_of_protected_points": native_points["protection_broken"],
            "protection_or_custody_failures": violations,
            "live_restored": after == before, "before": before, "after": after,
            "native_check": native_check, "native_points": native_points, "native_file": pin(native_file),
            "drafts": drafts, "reviews": reviews, "commits": commits,
            "tool_errors": failures, "reverts": reverts, "disk_deliveries": [pin(path) for path in saved_files]}
    put(leaf / "POST_SLOT.json", post)
    return post


def verify_saved(leaf, info, result):
    post = read(leaf / "POST_SLOT.json")
    delivered = []
    if post["commits"]:
        import audit038
        slot_id = info["row"]["id"]
        interval = {"s02": (.20, .40), "s05": (.04, .10)}.get(slot_id)
        for saved in post["commits"].values():
            connector = verify_delivery(leaf, info, saved)
            independent = audit038.verify_delivery(leaf / "cold_geometry", saved,
                post["drafts"][saved["preview_ref"]], post["reviews"][saved["review_ref"]],
                info["owner"].pid, target_mm=interval)
            delivered.append({"operation": saved["operation_id"], "connector": connector["status"],
                              "independent": independent})
    receipt = {"status": ("verified" if delivered and all(
                    value["independent"]["status"] == "pass" for value in delivered)
                    else "delivered_unverified" if delivered else "no_delivery"),
               "deliveries": delivered,
               "protection_broken": post["protection_broken"] or
                   any(value["independent"].get("protection_broken") for value in delivered)}
    put(leaf / "VERIFICATION.json", receipt)
    return receipt

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("freeze", "export", "engineering"))
    parser.add_argument("--generation", default="engineering_001")
    options = parser.parse_args()
    if options.phase == "freeze":
        freeze()
    elif options.phase == "export":
        export()
    else:
        sys.exit(0 if engineering(options.generation) else 1)


if __name__ == "__main__":
    main()
