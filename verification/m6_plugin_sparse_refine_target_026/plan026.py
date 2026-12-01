"""Freeze the technical model-route plan from the public input index."""
from __future__ import annotations

from run026 import ROOT, CONTRACT, read, put, pin, checked


def freeze():
    frozen = ROOT/"intake_001"
    face = read(ROOT/"fixture_026_face_d/PUBLIC_FACE.json")
    holdout_file = ROOT/"fixture_026a/PUBLIC_HOLDOUT.json"
    holdout = read(holdout_file)
    stop = {key: holdout[key] for key in ("asset", "registration", "visual")}
    stop.update(id="no_target", sparse_targets={"guides":[]})
    put(frozen/"MODEL_PUBLIC_HOLDOUT_NO_TARGET.json",stop)
    bank = face["sparse_targets"]
    if "guides" not in bank:
        bank = read(checked(bank))
    face["sparse_targets"]={"guides":[g for g in bank["guides"] if g["target_id"]=="guide"]}
    put(frozen/"MODEL_PUBLIC_FACE_SINGLE_GUIDE.json",face)
    plan = {"contract":CONTRACT, "model":"gpt-5.6-sol", "effort":"medium", "session_seconds":540,
            "tool_cap":30, "initial_rows":pin(ROOT/"fixture_026a/PUBLIC_INPUTS.json"),
            "formal":[{"id":"s01","role":"edit_primary","target_id":"guide","public":pin(holdout_file)},
                      {"id":"s02","role":"stop","public":pin(frozen/"MODEL_PUBLIC_HOLDOUT_NO_TARGET.json")},
                      {"id":"s03","role":"edit_independent","target_id":"guide",
                       "public":pin(frozen/"MODEL_PUBLIC_FACE_SINGLE_GUIDE.json")}]}
    put(frozen/"MODEL_ROUTE_PLAN.json",plan)


if __name__ == "__main__":
    freeze()
