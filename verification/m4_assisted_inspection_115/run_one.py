"""Run a single cold, post-registration test with the relocated read-only kit.

The study uses a private file drop to let the existing agent look at the
actual photograph. The operator sets every path and every case. Only the
photo and PROMPT.json are offered, and only one answer is read.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"m4_m6_current_point_113"))
from kit_acceptance import run, pin, check_kit
from joint_fixture import checked, put, need


def one_choice(folder, mode):
    def choose(menu, image):
        need(hashlib.sha256(image).hexdigest() == menu["image_sha256"], "unexpected_photo")
        folder.mkdir()
        with (folder/"FRONT.png").open("xb") as stream:
            stream.write(image)
        put(folder/"PROMPT.tmp", dict(menu=menu, intent=(
            "观察框内可辨的局部鼓起或凹陷，挑最能穿过它的一条水平短线。"
            "看不出明确局部目标或没有合适位置时跳过。")))
        if mode == "live":
            need(not (folder/"ANSWER.json").exists(), "premature_answer")
            (folder/"PROMPT.tmp").rename(folder/"PROMPT.json")
            stop = time.monotonic()+53
            while not (folder/"ANSWER.json").is_file():
                need(time.monotonic() < stop, "no_decision")
                time.sleep(.05)
            record = folder/"ANSWER.json"
            need(not record.is_symlink() and record.resolve() == record
                 and 0 < record.stat().st_size <= 4096, "answer_shape")
            import joint
            return joint._decode(record.read_bytes())
        (folder/"PROMPT.tmp").rename(folder/"PROMPT.json")
        pick = "skip" if mode == "decline" else menu["rows"][1][1]
        response = dict(menu_id=menu["menu_id"], choice=pick)
        put(folder/"ANSWER.json", response)
        return response
    return choose


def execute(args, *, assisted_policy="assisted_horizontal", chooser=None, read_region=None,
            before_open=None):
    bundle = args.bundle.resolve(strict=True)
    kit = bundle/"kit"
    package = json.loads((bundle/"PACKAGE.json").read_bytes())
    check_kit(kit, package["kit_sha256"])
    index = pin(args.cases)
    need(index["sha256"] == args.sha, "wrong_input_manifest")
    files = json.loads(checked(index))[args.name]
    source = json.loads(checked(files["source"]))
    install = json.loads((bundle/"INSTALL_PIN.json").read_bytes())
    spec = json.loads(checked(install))
    need(spec["kit_sha256"] == package["kit_sha256"], "wrong_kit")
    root = args.destination.resolve()
    root.mkdir()
    sys.path.insert(0, str(kit))
    import commission_current
    guided = args.mode not in ("v2", "v1")
    box = [0,0,32,32] if args.mode == "empty" else [144,144,496,496]
    focus = assisted_policy if guided else ("horizontal_center" if args.mode == "v2" else None)
    original = commission_current.commission(root/"method", source, capture=files["capture"],
        closed=files["closed"], installation=install, focus_policy=focus, region_xyxy_px=box if guided else None)
    plan = root/"ACCEPTANCE.json"
    put(plan, dict(binding=original, blender=json.loads(checked(files["closed"]))["binary"], region=box,
                   case=args.name, condition=args.mode, launcher=pin(Path(__file__)), input_index=index))
    readback = pin(plan)
    run(plan, readback["sha256"], kit, package["kit_sha256"], install, root/"cold", "profile",
        context=True, expect_empty=True if args.mode in ("empty", "decline") else None,
        choose=(chooser or one_choice(root/"interaction", args.mode)) if guided and before_open is None else None,
        numbers=args.numbers, read_region=read_region, before_open=before_open)


if __name__ == "__main__":
    need(sys.flags.isolated and sys.dont_write_bytecode, "use_python_-IB")
    cli = argparse.ArgumentParser(allow_abbrev=False)
    cli.add_argument("bundle", type=Path)
    cli.add_argument("cases", type=Path)
    cli.add_argument("sha")
    cli.add_argument("name")
    cli.add_argument("mode", choices=["v1", "v2", "live", "center", "decline", "empty"])
    cli.add_argument("destination", type=Path)
    cli.add_argument("--numbers", action="store_true")
    args = cli.parse_args()
    need((args.name == "smoke" or re.fullmatch("V[1-8]", args.name) and args.mode in ("v2", "live")),
         "uncleared_case")
    execute(args)
