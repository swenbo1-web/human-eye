"""Use the real installed prepared review and existing private two-command fixture."""
from argparse import Namespace
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from run_case import execute, save_pages, need, put, read_question, checked


def ready(choice):
    def before(*,owner_session,binding_pin,region_xyxy_px):
        from human_eye_plugin.prepared_review import prepare_review
        import joint

        def answer(question):
            _,png=read_question(question,"mcp")
            current=joint._method(binding_pin,region_xyxy_px,assisted=True)[1]
            need(png==checked(current["views"]["front"]["file"]),"different_photo")
            return question.answer(dict(choice=choice))

        query=dict(binding_pin=binding_pin,region_xyxy_px=region_xyxy_px,
                   intent="Inspect the middle line or decline the review.")
        pending=prepare_review(owner_session=owner_session,ask=answer,format="mcp",**query)

        def finish(*,owner_session,paired,include_profile,include_numbers,**live):
            need(paired is None and include_profile and include_numbers,"unsupported_plan")
            result=pending.review_brief(intent=query["intent"],**live)
            body=save_pages(live["workspace"],result)
            rich=pending.summary()
            need(rich==dict(result.summary(),focus=rich["focus"]),"changed_owner_fields")
            put(live["workspace"]/"ASSISTANT.json",rich)
            item=pending.summary()
            item["focus"]["choice"]=None
            need(pending.summary()==rich,"mutable_summary")
            return body
        return finish
    return before


if __name__=="__main__":
    root=Path(sys.argv[1]).resolve(strict=True)
    name=sys.argv[2]
    need(name in ("clear","blocked","decline") and sys.flags.isolated and sys.dont_write_bytecode,
         "wrong_inputs")
    # Do not use the old special empty-image fixture for an unconfirmed line.
    args=Namespace(bundle=root/"package",mode="prepared",name="blocked" if name=="blocked" else "clear",
                   destination=root/("micro_"+name),cases=root/"between/CASES.json",
                   sha=sys.argv[3],numbers=True)
    execute(args,assisted_policy="assisted_grid",before_open=ready("skip" if name=="decline" else "C3"))
