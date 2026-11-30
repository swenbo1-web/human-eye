"""Keep the 018 catalog and acquisition and change only B's presentation."""
from __future__ import annotations

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from presentation import Presenter

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-FIRST-REPLY-019")
SOURCE = HERE.parents[1] / "m6_plugin_eye_cause_018/observe/service.py"


def run():
    spec = spec_from_file_location("eye019_legacy_observe",SOURCE)
    legacy = module_from_spec(spec)
    spec.loader.exec_module(legacy)
    legacy.ROOT, legacy.HERE = ROOT,HERE
    parse = legacy.read
    config_path = Path(sys.argv[sys.argv.index("--config")+1]).resolve(strict=True)
    original = parse(config_path)
    if original["variant"] not in ("A","B"):
        raise ValueError("unregistered_arm")

    def common_config(path):
        value = parse(path)
        return {**value,"variant":"B"} if path.resolve()==config_path else value

    legacy.read = common_config
    base = legacy.Session

    class Candidate(base):
        def __init__(self, config):
            super().__init__(config)
            self.presentation = Presenter()

        def call(self,args,folder):
            body,images = super().call(args,folder)
            begin = perf_counter_ns()
            detail = body["status"] == "snapshot_detail"
            key = None if detail else parse(folder/"STATE_019.json")["key"]
            enhanced, sent = self.presentation.apply(body,images,args,key,self.config["registration"]["camera"])
            legacy.save(folder/"PRESENTATION_019.json",{"baseline_image_count":len(images),"actual_image_count":len(sent),
                        "native_state_key":key,"summary":enhanced.get("decision_evidence") is not None,
                        "snapshot":enhanced.get("observation_snapshot"),"wall_ns":perf_counter_ns()-begin})
            return enhanced,sent

    if original["variant"] == "B":
        legacy.Session = Candidate
    legacy.main()


if __name__=="__main__":
    run()
