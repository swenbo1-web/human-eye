"""Read the frozen Hook and 044 artifacts without invoking a Hook or host."""
from __future__ import annotations

import argparse
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import subprocess
from time import perf_counter_ns


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
RUNS = Path("D:/HumanEye/runs")
REFINE = RUNS / "M6-PLUGIN-REFINE-EXPLICIT-STRENGTH-044"
CANDIDATE = "cd05c01ebf05628861e4f1c78097bf121c51d232"


def read(path):
    return json.loads(path.read_bytes())


def pin(path):
    data = path.read_bytes()
    return {"path": str(path), "sha256": sha256(data).hexdigest(), "bytes": len(data)}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def loaded_source(relative, name, expected):
    path = REFINE / "candidate/src" / relative
    recorded = pin(path)
    data = subprocess.check_output(["git", "show", f"{CANDIDATE}:{relative}"], cwd=REPO)
    require(sha256(data).hexdigest() == recorded["sha256"] == expected[relative], "Frozen source changed")
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module, recorded


def verify(output):
    began = perf_counter_ns()
    product_path = REFINE / "candidate/PRODUCT.json"
    product = read(product_path)
    require(product["commit"] == CANDIDATE, "Wrong actual 044 product")
    source_digests = {row["path"]: row["sha256"] for row in product["product"]["identity"]["source_files"]}
    hook, hook_file = loaded_source("human_eye_hook.py", "he045_frozen_light_hook", source_digests)
    classifier, intent_file = loaded_source("human_eye_plugin/task_intent.py", "he045_frozen_intent", source_digests)

    actual_paths, decisions, ordinary_wire = {}, {}, {}
    for slot in ("s02", "s05"):
        leaf = REFINE / "runtime/formal_001" / slot
        prompt_path = leaf / "turn_1/PROMPT.json"
        prompt = read(prompt_path)["input"]
        require(len(prompt) == 1 and prompt[0]["type"] == "text", "Original slot input changed")
        raw = prompt[0]["text"]
        # Only extract locally. This is a constructed event, not a receipt
        # from a Hook fired by the historical ordinary App thread.
        text, metadata = hook.host_prompt({"hook_event_name": "UserPromptSubmit", "prompt": raw})
        require(text == raw and metadata["scope"] == "current_hook_event_prompt_only_no_history",
                "Unexpected mutation of original question bytes")
        actual_paths[slot] = pin(prompt_path)
        decisions[slot] = {"current_prompt_receipt_replayed_offline": metadata,
                           "task_intent": classifier.classify_task_intent(text),
                           "contains_explicit_outward_phrase": "向外提拉" in text}
        command_path = leaf / "app_protocol/COMMAND.json"
        command = read(command_path)
        catalog_path = leaf / "VISIBLE_CATALOG.json"
        catalog = read(catalog_path)
        require("features.hooks=false" in command and set(catalog) == {"human_eye"}
                and set(catalog["human_eye"]) == {"human_eye_local_refine", "human_eye_scene_observe"},
                "Original App launcher or actual catalog changed")
        ordinary_wire[slot] = {"historical_hooks_flag": "features.hooks=false", "command": pin(command_path),
                               "catalog": pin(catalog_path), "namespace": "human_eye"}
    require(decisions["s02"]["contains_explicit_outward_phrase"]
            and not decisions["s05"]["contains_explicit_outward_phrase"], "Frozen direction contrast changed")

    scenes = {"missing": {}, "only_strength": {"prompt": "先试轻微档。"},
              "negated": {"prompt": "不要向外提拉。查看当前三维场景。"},
              "quotation": {"prompt": "有人说「向外提拉」，请解释这句话。"},
              "question": {"prompt": "眼下这块皮肤能向外提拉吗？先只看，不做试笔。"},
              "diagnostic_only": {"prompt": "当前场景只查眼下凹深，禁止提拉、试笔和另存。"},
              "change_mind": {"prompt": "撤销刚才说的向外提拉，当前只测量模型接触面的距离。"}}
    negative = {}
    for name, supplied in scenes.items():
        extracted, meta = hook.host_prompt({"hook_event_name": "UserPromptSubmit", **supplied})
        negative[name] = {"prompt_metadata": meta, "classifier": classifier.classify_task_intent(extracted)}
    require(classifier.classify_task_intent("", task_kind="spatial_3d")["kind"] == "spatial_3d",
            "Expected read-routing metadata behavior changed")

    local_refine_tools = ("mcp__human_eye__human_eye_local_refine",
                          "mcp__human_eye_live__human_eye_local_refine")
    pre = {}
    for name in local_refine_tools:
        event = {"hook_event_name": "PreToolUse", "tool_name": name, "session_id": "offline-045-fixture"}
        require(name not in hook.SPATIAL_WRITE_TOOLS and name not in hook.SUPPORTED_TOOLS,
                "The old Hook started matching local refine")
        try:
            hook._parse_event(json.dumps(event).encode(), "PreToolUse")
        except ValueError:
            pre[name] = {"declared_event_parser_rejects_unsupported_tool": True}
        else:
            raise ValueError("Unexpected ordinary refine pre-action hook support")

    earlier = RUNS / "M6-049-PRODUCTION-ACTIVATION"
    later = RUNS / "M6-PLUGIN-006-DESKTOP-ACTIVATION" / "runtime"
    known = {"049_manifest": earlier / "INDEPENDENT_PROJECT_HOOK_DISCOVERY.json",
             "049_manual": earlier / "HOOK_MANUAL_REQUALIFIED.json",
             "049_trust": earlier / "HOOK_TRUST.json",
             "006_manual": later / "formal_001/HOOK_MANUAL_REQUALIFIED.json",
             "006_trust": later / "hooks_001/HOOK_TRUST_REQUALIFIED.json"}
    manual49 = read(known["049_manual"])
    manual06 = read(known["006_manual"])
    require(manual49["status"] == manual06["status"] == "pass"
            and manual49["desktop_automatic_dispatch_verified"] is False
            and manual06["automatic_dispatch_verified"] is False, "Archived boundary changed")
    trust49, trust06 = read(known["049_trust"]), read(known["006_trust"])
    require(trust49["status"] == "requires_user_review" and len(trust49["project_entries"]) == 5
            and trust06["status"] == "native_inventory_verified" and len(trust06["project_entries"]) == 5
            and trust06["automatic_dispatch_verified"] is False, "Original Hook trust evidence changed")

    result = {"status": "direction_authority_unavailable_from_existing_hook_route",
              "models": 0, "new_blender_launches": 0, "new_hook_launches": 0,
              "product": pin(product_path), "source": {"hook": hook_file, "task_intent": intent_file},
              "earlier_desktop_raw": {name: pin(path) for name, path in known.items()},
              "earlier_desktop": {"049_manual_command_observed": True, "006_manual_command_observed": True,
                                  "automatic_dispatch_verified": False, "each_registered_definition_count": 5},
              "044_actual_ordinary": ordinary_wire, "044_original_question_files": actual_paths,
              "044_prompts_replayed_as_synthetic_submit_argv": decisions,
              "explicit_metadata_is_observation_class_only": True,
              "synthetic_intent_controls": negative,
              "offline_unsupported_refine_hook_controls": pre,
              "controller": pin(Path(__file__)), "wall_ns": perf_counter_ns() - began}
    with output.open("x", encoding="utf8", newline="\n") as out:
        json.dump(result, out, ensure_ascii=False, indent=2, allow_nan=False)
        out.write("\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    verify(parser.parse_args().output)
