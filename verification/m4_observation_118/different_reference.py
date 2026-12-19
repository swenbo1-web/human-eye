"""Same 117 development capture, independently designated alternatives for location only.

All locations use M4's original 25 centres. Historical permissions, scores,
priors and registration pins are never part of the downstream tool request.
"""
from argparse import Namespace
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"m4_prepared_intent_116"))
from run_case import execute, need, put, reference

DEVELOPMENT = "7eca66dad5e78e7c69e68a92583452a74b9e521d90e07918478f4ae8ad2df03f"
TARGET = "仅按指定登记稿确定复查位置。只量当前表面。"


def make(home, dev):
    from make_pairs import designate
    cases = dev/"CURRENT.json"
    need(sha256(cases.read_bytes()).hexdigest()==DEVELOPMENT,"only_117_development")
    vault = json.loads(cases.read_bytes())
    neutral = json.loads((dev/"DESIGNATIONS.json").read_bytes())["P02"]
    need(sha256((dev/"DESIGNATIONS.json").read_bytes()).hexdigest() ==
         "60f01fd2f88a9b244d7a39bb44e4d6224b7e651ec2e7c0f0713e408e35d6d76f", "wrong_designation")
    home.mkdir()
    refs = dict(neutral=neutral)
    for key,peer in [("first","P01"),("second","P03")]:
        path = home/("pair_"+key)
        path.mkdir()
        refs[key] = designate(path,vault,"P02",peer)
    put(home/"PAIRS.json",refs)


def test(bundle, dev, root, key):
    refs = json.loads((root/"PAIRS.json").read_bytes())
    work = root/key
    args = Namespace(bundle=bundle,cases=dev/"CURRENT.json",sha=DEVELOPMENT,name="P02",
                     mode="agent", destination=work,numbers=True)

    def before(*, owner_session, binding_pin, region_xyxy_px):
        from human_eye_plugin.observation_session import open_observation, Unproved
        from human_eye_plugin.prepared_review import prepare_review
        from human_eye_plugin.reference_brief import review_brief
        opts = dict(binding_pin=binding_pin,region_xyxy_px=region_xyxy_px,
                    intent=TARGET,designated=reference(refs[key]))
        pending = prepare_review(owner_session=owner_session,strategy="largest_registered_change",**opts)
        record = pending.receipt()
        comparison = record["comparison"]
        need(comparison["eligible"]==25 and comparison["rays"]==[25]*4 and
             not comparison["writes"] and not comparison["live_evidence"],"registration_test")
        need(not (work/"cold/READY.json").exists(),"waiting_in_scene")
        put(work/"PREPARED.json",record)

        def finish(*, owner_session, paired, include_numbers, **live):
            need(paired is None and include_numbers and live["include_profile"], "current_only")
            token = object()
            session = open_observation(pending, generation=lambda:token,
                                   intent=TARGET,designated=opts["designated"],**live)
            with session:
                brief = review_brief(**session.owner_args())
                facts = session.facts(check_line=True)
                summary = brief.summary()
                need(facts["focus"]["selected_by"] == "registered_comparison" and
                     facts["focus"]["choice"]==comparison["suggested"] and
                     facts["focus"]["comparison"]["for_location_only"] and
                     facts["verified_stations"]==(0 if comparison["suggested"]=="skip" else 5) and
                     summary["reference"] is None and summary["estimate"] is None and
                     summary["read_only"] and not summary["writes"], "unexpected_use")
                loaded = json.loads((live["workspace"]/"REGION.json").read_bytes())
                # A host accidentally reassigning the prior invalidates the
                # already cached result even if the owner token did not rotate.
                opts["designated"].update(reference(refs["second" if key=="first" else "first"]))
                try:
                    session.facts()
                except Unproved as exc:
                    reason = str(exc)
                    need(reason=="different_prepared_target", "wrong_rejection")
                else:
                    raise ValueError("accepted_target_switch")
                put(work/"CHECK.json",dict(facts=facts,rejection=reason))
                return loaded
        return finish

    execute(args,assisted_policy="assisted_grid",before_open=before)
    from check_kit_run import audit_kit
    result = audit_kit(work/"cold","profile")
    need(not result["writes"], "write")
    put(work/"AUDIT.json",result)


if __name__ == "__main__":
    need(sys.flags.isolated and sys.dont_write_bytecode,"isolation")
    bundle, dev, root = [Path(x).resolve() for x in sys.argv[1:4]]
    name = sys.argv[4]
    need(name in ("prepare","neutral","first","second"),"bad_case")
    if name == "prepare":
        make(root,dev)
    else:
        test(bundle,dev,root,name)
