"""Pin the 049 anatomical registration and original file for live 050 reads."""

import json
from pathlib import Path

from human_eye_plugin.local_refine_opposite_eye_registration import live_settings
from verification.m6_plugin_refine_opposite_eye_entry_049.freeze_reference049 import pin, read, require, write


HERE = Path(__file__).resolve().parent
RUNS = Path("D:/HumanEye/runs")
PREVIOUS = HERE.parent / "m6_plugin_refine_opposite_eye_entry_049/EVIDENCE.json"
INPUTS = RUNS / "M6-PLUGIN-REFINE-OPPOSITE-EYE-048/INPUTS.json"
OUTPUT = RUNS / "M6-PLUGIN-REFINE-LIVE-OPPOSITE-EYE-050/registration"


def main():
    known = read(PREVIOUS)["primary_evidence"]
    archived = known["registration/DOSSIER.json"]
    custody = known["registration/DOSSIER_SOURCE.json"]
    require(archived == pin(archived["path"]) and custody == pin(custody["path"]), "049 registration evidence changed")
    sealed_sources = read(Path(custody["path"]))["raw_geometry_sources"]
    require(sealed_sources["INPUTS.json"] == pin(INPUTS), "Original target registration changed")
    original = read(INPUTS)
    base = original["inputs"]["base"]
    previous = read(Path(archived["path"]))
    baseline = previous["stages"]["base"]
    require(baseline["input_sha256"] == base["sha256"] and pin(base["path"]) == base, "Original file changed")
    dossier = {**previous, "schema": 2, "stages": {"base": baseline}}
    OUTPUT.mkdir(parents=True, exist_ok=False)
    path = OUTPUT / "DOSSIER.json"
    write(path, dossier)
    sealed = pin(path)
    context = live_settings({"dossier_path": sealed["path"], "dossier_sha256": sealed["sha256"]},
                            OUTPUT, Path(base["path"]), OUTPUT / "delivery", original["registration"], base["sha256"])
    require(context["stage"] == "base" and list(context["stages"]) == ["base"], "Dossier contains a trial identity")
    write(OUTPUT / "DOSSIER_SOURCE.json", {"saved_registration": archived, "saved_registration_custody": custody,
          "original_inputs": pin(INPUTS), "original_file": base, "dossier": sealed})
    print(json.dumps(sealed))


if __name__ == "__main__":
    main()
