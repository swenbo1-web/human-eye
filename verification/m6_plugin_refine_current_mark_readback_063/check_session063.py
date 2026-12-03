"""Replay the real active point arguments at the trusted service parser boundary."""

from pathlib import Path
import sys
from types import SimpleNamespace

from run063 import ROOT, need, pin, put, read


if __name__ == "__main__":
    candidate = ROOT / "candidate_B_002/src"
    live = ROOT / "ordinary/live_light_002/A"
    config = live / "LIVE_TRUSTED_DRAFT_063.json"
    settings = read(config)["local_refine"]
    saved = live / "CURRENT_MARK_POINTS.json"
    previous = ROOT.with_name("M6-PLUGIN-REFINE-PRESTROKE-TARGET-CHECK-062") / "ordinary/b_reject_002/A/FOREIGN_SESSION.json"
    sys.path.insert(0, str(candidate))
    from human_eye_plugin.blender_mcp_host import BlenderMCPHost
    from human_eye_plugin.local_refine import LocalRefinement

    host = BlenderMCPHost(candidate, **read(config)["blender"])
    reader = LocalRefinement(SimpleNamespace(production_mode=True, config_path=config, host=host), settings)
    exact = read(saved)["arguments"]
    bound = reader._request(exact, default_session=settings["session_id"])
    need(all(bound[key] == exact[key] for key in ("session_id", "scope_ref", "preview_ref", "measurement_detail")),
         "The unchanged real arguments did not select the actual active point read")
    old = read(previous)
    wrong = {**exact, "session_id": old["arguments"]["session_id"]}
    try:
        reader._request(wrong, default_session=settings["session_id"])
    except ValueError as error:
        need(str(error) == "local_refine_session_is_not_editable" and old["is_error"],
             "The original authorization gate changed")
        reason = str(error)
    else:
        raise AssertionError("A foreign session acquired an active mark read")
    put(ROOT / "audit/WRONG_SESSION_PARSER_001.json", {
        "status": "pass", "source": pin(Path(sys.modules[LocalRefinement.__module__].__file__)),
        "actual_063_current_point_request": pin(saved), "trusted_live_config": pin(config),
        "actual_062_foreign_session_control": pin(previous), "refused_request": wrong, "reason": reason,
        "scope": "same production request parser with actual trusted settings; no new Blender or model session",
    })
