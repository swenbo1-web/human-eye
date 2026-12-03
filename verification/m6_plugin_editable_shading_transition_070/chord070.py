"""Replay both real 069 signed replies, then check numerical boundaries independently."""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from run070 import BASE, ROOT, need, pin, put, read


def main():
    target = ROOT / "chord"
    target.mkdir(exist_ok=False)
    product = Path(__file__).resolve().parents[2] / "human_eye_plugin/local_refine_shading_config.py"
    spec = spec_from_file_location("chord070_product", product)
    mod = module_from_spec(spec)
    spec.loader.exec_module(mod)
    incoming = read(BASE / "consumer/app_formal_001/MODEL_EVIDENCE.json")
    cases = {}
    for name, slot in incoming["slots"].items():
        reading, = slot["actual_model_input_two_native_measurements"]
        shape = reading["shape"]
        converted = mod.chord_reading(shape)
        need(all(shape[key] == converted[key] for key in shape) and
             converted["chord_comparison"]["direction"] == "outward" and
             converted["chord_comparison"]["magnitude_mm"] == -shape["center_recess_mm"],
             "An original signed value lost its meaning or its compatibility.")
        cases[name] = {"original_reply": shape, "new_reply": converted,
                       "old_final": pin(BASE/"consumer/app_formal_001"/name/"turn_1/FINAL.txt")}
    controls = {}
    points = [{"lateral_mm": x} for x in (-3.5, 0., 3.5)]
    for signed, expected in ((.015,"inward"),(-.015,"outward"),(.008,"within_resolution"),
                             (-.008,"within_resolution"),(0.,"within_resolution"),(None,"unknown")):
        status = "measured" if signed is not None else "unknown"
        data = {"status": status, "center_recess_mm": signed, "samples": points if signed is not None else points[:2]}
        result = mod.chord_reading(data)["chord_comparison"]
        need(result["direction"] == expected, "Numerical direction or measurement boundary changed.")
        controls[str(signed)] = result
    put(target/"REPLAY.json", {"target_source": pin(product), "original_model_record": pin(
        BASE/"consumer/app_formal_001/MODEL_EVIDENCE.json"), "real_069_replays": cases, "numerical_controls": controls})


if __name__ == "__main__":
    main()
