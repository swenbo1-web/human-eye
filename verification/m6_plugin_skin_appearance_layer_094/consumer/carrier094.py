"""Adapt the verified private App lifecycle to the dedicated colour editor."""
from threading import RLock
from time import perf_counter_ns
import traceback
from types import SimpleNamespace
from unittest.mock import patch

from relay094 import PREVIEW, relay089


def execute(common, leaf, slot, lane, phase, ready, plan, texture):
    leaf.mkdir(parents=True, exist_ok=False)
    started = perf_counter_ns()
    formal = phase == "formal"
    questions = (common.PROMPTS[0],) if formal else ()
    result = {"status": "failed", "slot": lane["slot"], "phase": phase, "arm": lane["arm"],
              "case": lane["case"], "specimen": lane["specimen"], "mode": relay089.EDITABLE,
              "turns": [], "count_actual_turns": 0, "candidate": lane["product"], "plan": plan}
    put, checked, read, pin, need = common.put, common.checked, common.read, common.pin, common.need
    owned = leaf / "OWNED_INPUT.json"
    put(owned, {"cases": {slot: lane}})
    old, production, relay, carrier = common.old, common.production, common.relay, common.carrier
    driver = SimpleNamespace(ROOT=common.ROOT, SESSION=lane["session"], configure=common.configure)
    actors = RLock()
    providers = {common.NATIVE}
    meter = carrier.meter078.SecondTurnObserver(leaf, lambda db, t, msg: relay.stock.app_observe(db, t, msg, providers))
    image = None

    def observe(ledger, stamp, event):
        with actors:
            meter(ledger, stamp, event)

    def route(work, config, python, server):
        return relay089.command(work, config, python, server, relay089.EDITABLE)

    try:
        with (patch.multiple(carrier, ROOT=common.ROOT, CASEBOOK=common.BRIDGE, CAP=18, WINDOW_NS=lane["window_ns"]),
              patch.object(old, "ROOT", common.ROOT), patch.object(old.host, "target", driver),
              patch.multiple(old.host, SLOTS={"s01": slot}, CAP=18), patch.object(common.MODE, "CAP", 18),
              patch.multiple(production, relay=relay.stock.m6, CAP=18),
              patch.multiple(relay.counter, CAP=18, observe=observe),
              patch.multiple(carrier.relay, command=route, initialize=relay.initialize),
              patch.object(common.MODE, "make_routes", carrier.make_routes),
              patch.object(common.MODE, "state_audit", carrier.relay.audit),
              patch.object(common.MODE.prior, "phase_scope", common.prior.scope),
              old.host.owned(leaf, "s01", checked(lane["product"]), owned) as (owner, source, actual, config, subject)):
            result["native_before"] = old.host.proof(owner, source, subject, leaf, "NATIVE_BEFORE_APP")
            result["texture_before"] = texture(leaf, owner, subject, "TEXTURE_BEFORE_APP")
            with common.MODE.ordinary(leaf, owner, source, actual["product"], config, lane, result,
                                      common.stage_m4, None, "preflight") as (ask, _, app, opened, catalog, ledger):
                schema = catalog[common.NATIVE][common.TOOL]["inputSchema"]["properties"]["op"]
                offered = set(schema.get("enum", [schema.get("const")]))
                need(set(catalog) == providers and PREVIEW in offered and "preview" not in offered,
                     "The real App must expose the dedicated colour editor without a geometric licence")
                if ready:
                    need(catalog == read(checked(ready["opened"]["catalog"])),
                         "Formal catalogue differs from its actual zero-model qualification")
                if formal:
                    image, photo = common.stage_front(leaf, lane)
                    result["front_attachment"] = put(leaf / "FRONT_ATTACHMENT.json", photo)
                    carrier.dispatch(leaf, app, opened, catalog, ledger, owner, result, questions, actors, meter, image)
                else:
                    result["preflight"] = common.qualify(leaf, lane, ask)
            result["native_after"] = old.host.proof(owner, source, subject, leaf, "NATIVE_AFTER_APP")
            result["texture_after"] = texture(leaf, owner, subject, "TEXTURE_AFTER_APP")
            need(result["native_before"] == result["native_after"],
                 "The colour-only App changed actual coordinates, keys, or normals")
            if not formal or not lane["positive"]:
                need(result["texture_before"] == result["texture_after"] and not list((leaf / "delivery").glob("*.blend")),
                     "The no-write App or exact reversible qualification left an actual colour/file change")
        result["status"] = ("client_preflight_pass" if not formal else "turns_completed"
                            if len(result["turns"]) == 1 and result["turns"][0]["status"] == "pass" else "incomplete")
    except Exception:
        result["failure"] = traceback.format_exc()
    finally:
        try:
            result["count_actual_turns"] = common.old_app.submitted(leaf, result, questions, image, None)
            if image and result["count_actual_turns"]:
                result["actual_model_user_front"] = common.MODE.actual_attachment(leaf, image)
        except Exception:
            result["submission_audit_failed"] = traceback.format_exc()
        if (leaf / "BUDGET.sqlite").is_file():
            try:
                nested = carrier.budget083.snapshot(leaf / "BUDGET.sqlite")
                nested["stock_wires"] = []
                result["native_business"] = put(leaf / "INTERNAL_M4_BUSINESS.json", nested)
            except Exception:
                result["native_business_audit_failed"] = traceback.format_exc()
        result["wall_ns"] = perf_counter_ns() - started
        put(leaf / "RESULT.json", result)
    print(lane["slot"], result["status"], result.get("failure", ""), flush=True)
    return result
