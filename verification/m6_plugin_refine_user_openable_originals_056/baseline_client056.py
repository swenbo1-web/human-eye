"""Bind 055 final messages, model inputs, service images and post-exit Windows opens."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_paired_review_entry_055"))
from audit055_images import audit_app_media, pin, read, require

RUNS = Path("D:/HumanEye/runs")
BASELINE = RUNS / "M6-PLUGIN-REFINE-PAIRED-REVIEW-ENTRY-055" / "formal/formal_001"
OUT = RUNS / "M6-PLUGIN-REFINE-USER-OPENABLE-ORIGINALS-056" / "client"
ROLES = {"target_angle_preview": [896, 784], "portrait_preview": [1440, 1440]}
LINK_TOKEN = re.compile(r"""\]\s*\(|data:image/|https?://|file://|sandbox:|[A-Za-z]:[/\\]|(?:^|\s)attachment:""",
                        re.I)


def native_open(path):
    run = subprocess.run(
        ["pwsh", "-NoLogo", "-NoProfile", "-NonInteractive", "-File",
         str(HERE / "Open-Png056.ps1"), "-Path", str(path)],
        capture_output=True, text=True, timeout=15, check=True, encoding="utf-8",
    )
    receipt = json.loads(run.stdout)
    require(receipt["administrator_token"] is False and receipt["windows_session"] == 1,
            "PNG was not independently reopened under the ordinary console token")
    return receipt


def verify_slot(slot):
    leaf = BASELINE / slot
    formal = read(leaf / "RESULT.json")
    owner_path = Path(formal["owner_exit"]["path"])
    require(pin(owner_path) == formal["owner_exit"], "Blender owner exit receipt changed")
    owner = read(owner_path)
    require(owner["process_reaped"] and owner["exit_code"] == 0 and
            not owner["released_port"]["any_listener"],
            "ordinary Blender was not released")
    require(formal["app_close"]["exit_code"] == 0 and formal["app_close"]["readers_joined"]
            and formal["relay_shutdown"]
            and all(row["pids_absent"] for row in formal["relay_shutdown"].values()),
            "App or service closure unverified")
    after = audit_app_media(leaf)
    final_path = leaf / "turn_1/FINAL.txt"
    final_messages = [row for row in after["public_message_blocks"] if row["phase"] == "final_answer"]
    require(final_messages and final_messages[-1]["text"] == final_path.read_text(encoding="utf-8"),
            "raw App final answer does not match the saved transcript")
    require(not any(kind in {"resource", "resource_link", "resourceLink"}
                    for call in after["app_mcp_completions"] for kind in call["outer_content_types"]),
            "historical baseline already has a typed client resource")
    require(not any(LINK_TOKEN.search(row["text"] or "") for row in after["public_message_blocks"]),
            "historical assistant supplied a possible accessible file target")
    deliveries = {}
    for call in after["app_mcp_completions"]:
        for row in call["returned_roles"]:
            role = row["role"]
            digest = row["pixels"]["sha256"]
            if role not in ROLES or digest not in after["model_typed_input_pngs"] or role in deliveries:
                continue
            require(not row["product_exposes_path"], "baseline ordinary response exposed a path")
            source = next(pin for pin in formal["private_render_artifacts"] if pin["sha256"] == digest)
            opened = native_open(Path(source["path"]))
            require(opened["sha256"] == digest and opened["bytes"] == row["pixels"]["bytes"]
                    and [opened["width"], opened["height"]] == ROLES[role]
                    and opened["rgb_sha256"] == row["pixels"]["decoded_rgb_sha256"],
                    "post-exit PNG bytes or decoded native pixels differ from service output")
            deliveries[role] = {"source_artifact": source, "service_trace": call["provider_trace"],
                                "service_execution": call["execution"], "saved_state": row["saved_state"],
                                "service_png": row["pixels"], "model_png_instances": after["model_typed_input_pngs"][digest],
                                "open_from_private_archive_index": opened}
    require(set(deliveries) == set(ROLES), f"both previously proved images were not bound: {slot}")
    return {"slot": slot, "app_receive": after["app_raw"], "actual_final": pin(final_path),
            "public_candidate_link_count": 0, "typed_visible_media": after["top_level_typed_mcp_media"],
            "owner_exit": formal["owner_exit"], "app_exit": formal["app_close"],
            "service_exit": formal["relay_shutdown"], "preserved_private_originals": deliveries}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=OUT / "BASELINE_POST_EXIT_001.json")
    args = parser.parse_args()
    items = [verify_slot(slot) for slot in ("s03", "s04", "s05", "s06")]
    result = {"status": "baseline_no_recipient_route", "scope": "055 existing archived evidence",
              "windows_post_exit_opens": sum(len(row["preserved_private_originals"]) for row in items),
              "recipient_open_from_assistant_reply": 0, "actual_desktop_preview_observed": False,
              "actual_user_click_observed": False, "new_inferences": 0, "slots": items}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


if __name__ == "__main__":
    main()
