"""Run the full 019 observation service with a per-session first-summary position."""
from __future__ import annotations

from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parents[1] / "m6_plugin_eye_first_reply_019/observe/service.py"
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-SUMMARY-ORDER-020")


def run():
    config_index = sys.argv.index("--config") + 1
    config_path = Path(sys.argv[config_index]).resolve(strict=True)
    if not config_path.is_relative_to(ROOT.resolve(strict=True)):
        raise ValueError("read_only_owned_blender_configuration_required")
    config = json.loads(config_path.read_bytes())
    arm = config["variant"]
    if arm not in ("A", "B"):
        raise ValueError("unregistered_arm")
    # Both arms use the exact 019 candidate, including the original catalog.
    common = config_path.with_name(f"COMMON_019_{os.getpid()}.json")
    with common.open("xb") as output:
        output.write(json.dumps({**config, "variant": "B"}, ensure_ascii=False).encode("utf8"))
    sys.argv[config_index] = str(common)
    spec = spec_from_file_location("eye020_full_019_service", SOURCE)
    previous = module_from_spec(spec)
    spec.loader.exec_module(previous)
    previous.ROOT, previous.HERE = ROOT, HERE

    if arm == "B":
        class FirstSummary(previous.Presenter):
            def __init__(self):
                super().__init__()
                self.seen_integrated = False

            def apply(self, body, images, arguments, state_key, camera):
                enhanced, attached = super().apply(body, images, arguments, state_key, camera)
                if self.seen_integrated or enhanced.get("status") != "organized_observation":
                    return enhanced, attached
                if tuple(enhanced)[:2] != ("status", "intent") or "decision_evidence" not in enhanced:
                    raise ValueError("unexpected_integrated_observation_presentation")
                summary = enhanced["decision_evidence"]
                reordered = {"status": enhanced["status"], "intent": enhanced["intent"], "decision_evidence": summary}
                reordered.update((key, value) for key, value in enhanced.items() if key not in reordered)
                self.seen_integrated = True
                return reordered, attached

        previous.Presenter = FirstSummary
    previous.run()


if __name__ == "__main__":
    run()
