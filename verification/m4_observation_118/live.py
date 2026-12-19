"""Fixed labels, isolated installed kit, new owned Blender every time.

Use --planner only for a compatibility check against the optional existing
read-only consumer in a known local Git object. No modified consumer sources.
"""
import argparse
import contextlib
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"m4_prepared_intent_116"))
from run_case import compact, execute, need, put, read_question

CONSUMER = "35ffc83c037f88850d6af1bcec0a74698720f4cc"
INTENT = "按所选位置检查当前表面。"
TOPICS = [
    dict(v=1, ask="measure", where="primary", metric="depth_mm", on_missing="hold"),
    dict(v=1, ask="measure", where="profile", metric="depth_mm", on_missing="ask"),
    dict(v=1, ask="measure", where="primary", metric="chord_mm", on_missing="hold"),
    dict(v=1, ask="estimate", where="region", goal="restore", reference="history",
         accept="partial_ok", protect=[], limits={}, on_missing="hold")
]


@contextlib.contextmanager
def consumer(enabled, parent):
    if not enabled:
        yield
        return
    names = ("human_eye_explain","human_eye_refinement")
    raw = subprocess.check_output(["git","archive","--format=zip",CONSUMER,"--",*names],
                                  cwd=HERE.parents[1])
    with TemporaryDirectory(dir=parent, prefix="isolated_consumer_") as tmp:
        with ZipFile(BytesIO(raw)) as bundle:
            for filename in bundle.namelist():
                if filename.endswith(".py"):
                    parts = Path(filename).parts
                    need(parts[0] in names and ".." not in parts, "wrong_source_package")
                    out = Path(tmp).joinpath(*parts)
                    out.parent.mkdir(parents=True, exist_ok=True)
                    out.write_bytes(bundle.read(filename))
        sys.path.append(tmp)
        try:
            yield
        finally:
            sys.path.remove(tmp)


def refused(cb, kind):
    try:
        cb()
    except kind as exc:
        return str(exc)
    raise ValueError("unexpected_success")


def question(ch, topic):
    cb, delivery = ch.issue()
    return cb.explain(compact(topic.fields(0)), delivery=delivery, syntax="fields")


def ask_planner(obs, root, note):
    from human_eye_explain import Invalid, Planner, Topic
    topics = [Topic(x) for x in TOPICS]
    host = Planner(generation=obs.generation)
    channels = host.surface(topics, **obs.owner_args())
    cb, key = channels[0].issue()
    cb.prompt()
    bad_question = refused(lambda:cb.explain(b"{}",delivery=key), Invalid)
    before = list(root.parent.glob("[0-9][0-9]/SENT.json"))
    need(not before and not (root/"INTENT.json").exists(), "early_scene_read")
    first = question(channels[0], topics[0])
    calls = len(list(root.parent.glob("[0-9][0-9]/SENT.json")))
    summaries = []
    for i,(channel, topic) in enumerate(zip(channels,topics)):
        plan = first if i == 0 else question(channel, topic)
        sm = plan.summary()
        n = json.loads((root/"REGION.json").read_bytes())["numbers"]
        cur = n["current"]
        need(sm["read_only"] and not sm["writes"] and sm["health"] == "unknown" and
             not sm["trial_authorized"] and not sm["geometry_edit_authorized"], "unexpected_permission")
        if i < 3 and cur:
            stations = cur["stations"] if i == 1 else cur["stations"][2:3]
            metric = "minus_chord_mm" if i == 2 else "depth_mm"
            need(sm["state"] == "measured" and sm["readings"] ==
                 [dict(index=p["index"],value=p[metric]) for p in stations], "different_readings")
        else:
            need(sm["state"] == "unknown" and sm.get("readings") is None, "unknown_upgraded")
        for part in ("basis", "scope", "checks"):
            need(plan.detail(part) == plan.detail(part), "unstable_details")
        summaries.append(sm)
    note.update(planner=CONSUMER, bad_question=bad_question, first_host_calls=calls, summaries=summaries)

    def reject_stale():
        note["expired_consumer"] = refused(lambda:question(channels[0], topics[0]), Invalid)
        host.close()
    return reject_stale


def transport(folder, preset, planner):
    def before(*, owner_session, binding_pin, region_xyxy_px):
        from human_eye_plugin.observation_session import open_observation
        from human_eye_plugin.prepared_review import prepare_review
        from human_eye_plugin.reference_brief import review_brief
        from human_eye_plugin._strip_geometry import Unproved
        note = {"preset":preset}
        labels = {"decline":"skip", "center":"C3", "offset":"A2", "empty":"C3"}

        def ask(q):
            page, image = read_question(q, "mcp")
            need(not any(k in str(page) for k in ("sha256","menu_id","world_m")), "leaked_identity")
            note.update(front_pixels=q.image_pixels, preview_bytes=q.input_bytes,
                        preview_sha256=sha256(image).hexdigest())
            return q.answer(dict(choice=labels[preset]))

        prepared = prepare_review(owner_session=owner_session, binding_pin=binding_pin,
            region_xyxy_px=region_xyxy_px, intent=INTENT, ask=ask, format="mcp",
            preview="region", max_bytes=800_000)
        need(not (folder/"cold/READY.json").exists(), "not_before_host")
        put(folder/"BEFORE_HOST.json", dict(**note, choice=prepared.receipt()["choice"]))

        def finish(*, owner_session, paired, include_numbers, **args):
            need(include_numbers and args["include_profile"] and paired is None, "current_only")
            token = [object()]
            root = args["workspace"]
            def count():
                return len(list(root.parent.glob("[0-9][0-9]/SENT.json")))
            with open_observation(prepared, generation=lambda:token[0], intent=INTENT, **args) as obs:
                note["before"] = count()
                note["early"] = refused(obs.facts, Unproved)
                if planner:
                    reject_stale = ask_planner(obs,root,note)
                else:
                    review_brief(**obs.owner_args())
                note["after"] = count()
                need(note["before"] == 0 and note.get("first_host_calls", note["after"]) == note["after"]
                     and note["after"] in (4,15), "unexpected_calls")
                result = json.loads((root/"REGION.json").read_bytes())
                note["tiny"] = obs.facts()
                need(not (root/"M4_LINE.json").exists(), "premature_line_read")
                note["default_bytes"] = obs.model_input().input_bytes
                start = time.perf_counter()
                full = obs.model_input(check_line=True, format="mcp", max_bytes=1024)
                note["line_seconds"] = time.perf_counter()-start
                note["full_bytes"] = full.input_bytes
                note["expanded"] = json.loads(full.content[0]["text"])
                need(full.input_bytes==len(compact(full.messages)) and full.image_pixels==0 and
                     full.messages == obs.model_input(check_line=True).messages and
                     note["expanded"] == obs.facts(check_line=True) and
                     note["tiny"] == obs.facts(), "unstable")
                note["reused"] = refused(obs.owner_args, Unproved)
                token[0] = object()
                note["stale"] = refused(obs.facts, Unproved)
                if planner:
                    reject_stale()
                note["total"] = count()
                need(note["total"] == note["after"], "extra_host_request")
                put(folder/"OBSERVED.json", note)
                return result
        return finish
    return before


if __name__ == "__main__":
    need(sys.flags.isolated and sys.dont_write_bytecode, "isolation")
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("cases", type=Path)
    parser.add_argument("sha")
    parser.add_argument("name", choices=("clear","front","near","behind"))
    parser.add_argument("mode", choices=("center","offset","empty","decline"))
    parser.add_argument("destination", type=Path)
    parser.add_argument("--planner", action="store_true")
    args = parser.parse_args()
    args.numbers = True
    args.destination = args.destination.resolve()
    with consumer(args.planner, args.destination.parent):
        execute(args, assisted_policy="assisted_grid",
                before_open=transport(args.destination, args.mode, args.planner))
