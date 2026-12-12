"""094 ordinary App carrier, allowing an independently verified real save during 101 preflight."""
from threading import RLock
from time import perf_counter_ns, sleep
import traceback
from types import SimpleNamespace
from unittest.mock import patch

from relay094 import PREVIEW, relay089


def same_geometry(result):
    # local_refine_shading_native.signature.static includes polygon material assignments
    # and slot names; those legitimately change when isolating the 094 colour layer.
    keys = ("points_sha256","shape_key_sha256","raw_sha256","base_raw_sha256","normals_sha256")
    return (all(result["native_before"][k] == result["native_after"][k] for k in keys) and
            result["texture_before"]["geometry_and_normals"] == result["texture_after"]["geometry_and_normals"])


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
    cleanup = production.host.prior.earlier.APP
    original_close = cleanup.clean_relay

    def confirm_exit(root, app_close):
        # Only after App termination. Re-check existing handles, never kill unrelated processes.
        begin = perf_counter_ns()
        while True:
            try:
                return original_close(root, app_close)
            except RuntimeError as exc:
                if "is still present" not in str(exc) or perf_counter_ns() - begin >= 3_000_000_000:
                    raise
                result.setdefault("delayed_exit_checks", []).append({"at_ns":perf_counter_ns(),"issue":str(exc)})
                sleep(.1)

    def observe(ledger, stamp, event):
        with actors:
            meter(ledger, stamp, event)

    def route(work, config, python, server):
        return relay089.command(work, config, python, server, relay089.EDITABLE)

    try:
        with (patch.object(cleanup, "clean_relay", confirm_exit),
              patch.multiple(carrier, ROOT=common.ROOT, CASEBOOK=common.BRIDGE, CAP=18, WINDOW_NS=lane["window_ns"]),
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
            need(same_geometry(result),
                 "The colour-only App changed actual coordinates, keys, or normals")
            if not formal and lane["preflight_step"] == "retain":
                path = checked(result["preflight"]["ordinary_draft_lifecycle"]["save"])
                need(list((leaf / "delivery").glob("*.blend")) == [path] and
                     result["texture_after"] == result["preflight"]["ordinary_draft_lifecycle"]["active_native"],
                     "The actual App did not keep only the verified trial")
            elif not formal:
                need(result["native_before"] == result["native_after"] and
                     result["texture_before"] == result["texture_after"] and not list((leaf / "delivery").glob("*.blend")),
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
