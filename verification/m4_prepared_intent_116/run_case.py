"""One fresh registered owner. No live session while waiting for a visual decision."""
import argparse
import json
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"m4_grounded_choice_116"))
from inspect_one import read_question, compact, read_once, save_pages, FORMATS, INTENT
from run_one import execute, pin, checked, put, need


def reference(choice):
    if choice is None:
        return None
    from human_eye_plugin.surface_reference import ReferenceIntent
    return dict(registration=choice["registration"],
                intent=ReferenceIntent(choice["provenance"], choice["semantic_target"],
                                       "same_index_from_owned_copy"))


def selection_before_open(directory, mode, designated, number, queue=False):
    def before(*, owner_session, binding_pin, region_xyxy_px):
        from human_eye_plugin.prepared_review import prepare_review
        import joint
        directory.mkdir()
        fmt = FORMATS[number % len(FORMATS)]
        structured = number % 2 == 0

        def ask(q):
            page, photo = read_question(q, fmt)
            current = joint._method(binding_pin, region_xyxy_px, assisted=True)[1]
            photo_pin = current["views"]["front"]["file"]
            need(photo == checked(photo_pin), "unbound_photo")
            need("menu_id" not in str(page) and "sha256" not in str(page), "private_data")
            put(directory/"WIRE.json", dict(format=fmt, structured=structured,
                image=photo_pin, wire_sha256=joint._sha(compact(q.messages)),
                prompt_bytes=len(compact(page)), message_bytes=len(compact(q.messages))))
            answer = directory/"ANSWER.json"
            need(not answer.exists(), "premature_answer")
            put(directory/"QUESTION.tmp", page)
            (directory/"QUESTION.tmp").rename(directory/"QUESTION.json")
            if mode == "agent":
                stop = time.monotonic() + 720
                while not answer.exists():
                    need(time.monotonic() < stop, "transport_timeout")
                    time.sleep(.10)
            else:
                label = {"center":"C3", "edge":"D5", "skip":"skip", "override":"C3"}[mode]
                put(answer, dict(choice=label) if structured else label)
            need(not answer.is_symlink() and answer.resolve(strict=True) == answer
                 and 0 < answer.stat().st_size <= 256, "answer_shape")
            raw = answer.read_bytes()
            value = joint._decode(raw) if structured else json.loads(raw)
            return q.answer(value)

        strategy = (dict(strategy="largest_registered_change") if mode == "designated"
                    else dict(ask=ask, format=fmt, structured=structured))
        ref = reference(designated)
        task = INTENT if ref is None else "在指定参照的同源同面位置上，复查框内轴向绝对变化最大的一处。"
        target = dict(designated=ref, intent=task)
        prepared = prepare_review(owner_session=owner_session, binding_pin=binding_pin,
                                  region_xyxy_px=region_xyxy_px, **target, **strategy)
        intent = prepared.receipt()
        need(not (directory.parent/"cold"/"READY.json").exists() and
             not (directory.parent/"cold"/"workspace"/"m4_actual").exists(), "premature_host")
        put(directory/"DECIDED.json", dict(choice=intent["choice"], monotonic_ns=time.monotonic_ns()))
        if queue:
            # Keep concurrent questions out of live Blender. The coordinator
            # releases only a slot, never a case, label, coordinate or ticket.
            stop = time.monotonic()+100
            while not (directory/"TURN").is_file():
                need(time.monotonic()<stop, "not_released")
                time.sleep(.05)

        def finish(*, owner_session, paired, include_numbers, include_profile, **args):
            need(paired is None and include_numbers is True and include_profile is True, "current_only")
            brief = prepared.review_brief(**args, **target)
            value = save_pages(args["workspace"], brief)
            readback = json.loads((args["workspace"]/"REVIEWED.json").read_bytes())
            need(readback["choice"] == intent["choice"] and readback["calls"] == value["calls"],
                 "different_review")
            return value

        return finish
    return before


if __name__ == "__main__":
    need(sys.flags.isolated and sys.dont_write_bytecode, "isolated_python_required")
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("cases", type=Path)
    parser.add_argument("sha")
    parser.add_argument("name")
    parser.add_argument("mode", choices=["v2", "designated", "agent", "center", "edge", "skip", "override"])
    parser.add_argument("destination", type=Path)
    parser.add_argument("--designations", type=Path)
    parser.add_argument("--digest")
    parser.add_argument("--queue", action="store_true")
    args = parser.parse_args()
    need(not args.queue or args.mode == "agent", "wrong_queue_mode")
    args.numbers = True
    if args.mode == "v2":
        need(args.designations is args.digest is None, "no_reference_for_centre")
        execute(args, read_region=read_once)
    else:
        designation = None
        if args.mode in ("designated","override"):
            evidence = pin(args.designations)
            need(evidence["sha256"] == args.digest, "unsealed_designation")
            designation = json.loads(checked(evidence))[args.name]
        else:
            need(args.designations is args.digest is None, "unexpected_reference")
        make = selection_before_open(args.destination.resolve()/"interaction", args.mode,
                                     designation, int(args.name[1:]), queue=args.queue)
        execute(args, assisted_policy="assisted_grid", before_open=make)
