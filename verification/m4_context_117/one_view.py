"""Adapter -> one asynchronous label -> one cold 113 read-only session -> text-only model facts."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent/"m4_prepared_intent_116"))
from measure import TOPICS, check_pixels, expanded
from run_case import FORMATS, checked, compact, execute, need, put, read_question, save_pages

INTENT = ("只看所示图像，在允许的位置中选一条水平短线，尽量让中点穿过你最想复查的局部凹凸。"
          "百分比相对所示图片。留意原本的雕塑、纹路和轮廓。"
          "没有明确的局部目标，或没有可用位置时，选择 skip。无需判断损伤或修复。")


def wait_for(path, limit):
    stop = time.monotonic() + limit
    while not path.is_file():
        need(time.monotonic() < stop, "transport_timeout")
        time.sleep(.1)
    need(not path.is_symlink() and path.resolve() == path and path.stat().st_size<=256, "envelope")


def text_packets(pending, original, reply, fmt):
    records = {}
    for name, topics in (("main", ()), ("line", ("stations",)), ("all", TOPICS)):
        value = pending.model_input(*topics, max_bytes=8192)
        need(len(value.messages)==len(value.content)==1 and value.output_schema is None
             and value.input_bytes==len(compact(value.messages)), "unbounded_text")
        data = value.content[0]
        need(set(data) in ({"type","text"}, {"text"}), "unexpected_blocks")
        result = json.loads(data["text"])
        need(all(result[k] == original[k] for k in ("status","reason","health","read_only",
            "trial_authorized","geometry_edit_authorized","writes","reference","estimate"))
            and result["focus"]==pending.summary()["focus"], "changed_evidence")
        if topics:
            need(expanded(result.get("current"))==original["current"], "changed_line")
        else:
            need(result["primary"]==reply["primary"], "changed_centre")
        records[name] = dict(wire_bytes=value.input_bytes,
            wire_sha256=sha256(compact(value.messages)).hexdigest(), text=data["text"])
    need(records["line"]==records["all"], "extra_unused_topics")
    del records["all"]
    return dict(format=fmt, **records)


def transport(folder, preview, index, preset):
    fmt = FORMATS[index % len(FORMATS)]
    structured = index % 2 == 0

    def before(*, owner_session, binding_pin, region_xyxy_px):
        from human_eye_plugin.prepared_review import prepare_review
        import joint
        folder.mkdir()

        def ask(q):
            page, png = read_question(q, fmt)
            src = joint._method(binding_pin, region_xyxy_px, assisted=True)[1]
            photo = src["views"]["front"]["file"]
            count = check_pixels(png, checked(photo), preview, region_xyxy_px)
            need(all(x not in str(page) for x in ("sha256","menu_id","world_m","session_id")),
                 "private_data")
            cost = len(compact(q.messages)) + (len(compact(page["schema"])) if page["schema"] else 0)
            need(cost == q.input_bytes, "question_cost")
            put(folder/"WIRE.json", dict(format=fmt, structured=structured, preview=preview, image=photo,
                wire_sha256=sha256(compact(q.messages)).hexdigest(), model_bytes=cost, pixels=count,
                png_sha256=sha256(png).hexdigest(), png_bytes=len(png)))
            answer = folder/"ANSWER.json"
            need(not answer.exists(), "early_answer")
            # Keep only the reproducible digest after the exact transport image has been read.
            scratch = folder/"PREVIEW.png"
            with scratch.open("xb") as f:
                f.write(png)
            put(folder/"QUESTION.tmp", page)
            (folder/"QUESTION.tmp").rename(folder/"QUESTION.json")
            if preset:
                put(answer, {"choice":preset} if structured else preset)
            wait_for(answer, 900)
            need(scratch.read_bytes()==png, "preview_changed")
            scratch.unlink()
            raw = answer.read_bytes()
            return q.answer(joint._decode(raw) if structured else json.loads(raw))

        pending = prepare_review(owner_session=owner_session, binding_pin=binding_pin,
            region_xyxy_px=region_xyxy_px, intent=INTENT, ask=ask, format=fmt, structured=structured,
            preview=preview, max_bytes=2_000_000)
        choice = pending.receipt()["choice"]
        need(not (folder.parent/"cold/READY.json").exists(), "host_already_open")
        put(folder/"DECIDED.json", dict(choice=choice, monotonic_ns=time.monotonic_ns()))
        if not preset:
            wait_for(folder/"TURN", 650)

        def finish(*, owner_session, paired, include_numbers, include_profile, **args):
            need(paired is None and include_numbers and include_profile, "current_only")
            brief = pending.review_brief(intent=INTENT, **args)
            result = save_pages(args["workspace"], brief)
            reports = text_packets(pending, result["numbers"], brief.summary(), fmt)
            put(folder/"TEXT.json", reports)
            return result
        return finish
    return before


if __name__ == "__main__":
    need(sys.flags.isolated and sys.dont_write_bytecode, "isolation")
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("cases", type=Path)
    parser.add_argument("sha")
    parser.add_argument("name")
    parser.add_argument("preview", choices=("full","region"))
    parser.add_argument("destination", type=Path)
    parser.add_argument("--development", choices=("C3","A2","skip"))
    args = parser.parse_args()
    need(not args.development or args.cases.parent.name=="dev", "development_control")
    args.mode, args.numbers = "agent", True
    select = transport(args.destination.resolve()/"interaction", args.preview,
                       int(args.name[1:]), args.development)
    execute(args, assisted_policy="assisted_grid", before_open=select)
