"""Read a real native dialog choice through the frozen ordinary plugin."""
from pathlib import Path
import sys
from time import sleep
import traceback

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_user_direction_readback_047"))
import panel047 as panel
import run047 as run

GENERATION = "human_008"
COMMIT = "ddad16a285f65f2af081fd311d04ee3e56d3ffa4"
SECOND = 10**9


def left(folder):
    return not (folder/"DIALOG_NATIVE_RESULT.json").exists()


def native_start(info, folder, scope, until):
    source = (HERE/"native_dialog047.py").read_text(encoding="utf8")
    run.put(folder/"DIALOG_ADAPTER_SOURCE.json", run.pin(HERE/"native_dialog047.py"))
    return panel.qa(info, "NATIVE_DIALOG_START", (
        "assert record['event'] is None\n"
        f"code = {source!r}\n"
        "adapter = {'__name__': 'human_eye047_native_dialog'}\n"
        "exec(compile(code, 'native_dialog047.py', 'exec'), adapter)\n"
        f"adapter['arm']({str(folder)!r}, {scope!r}, {until})\n"
        "print('EVIDENCE_047='+json.dumps({'scope': record['binding'], 'version': record['version'],"
        " 'at_ns':perf_counter_ns(), 'status':'dialog_thread_started'}))"
    ))


def main():
    folder = run.valid_generation(GENERATION)
    started = run.now()
    result = {"status": "fail", "models": 0, "trial_attempts": 0, "human_action_verified": False}
    try:
        with run.slot(folder, "B", COMMIT, configure_local=run.configure_candidate) as info:
            with run.ordinary(info) as (client, _):
                region = run.observe(client, info, "OBSERVE_ACTUAL")
                run.measure(client, region, "MEASURE_ACTUAL")
                bound = run.bind(client, info, region)
                before = run.bound_invariant(info, bound)
                scope = bound["scope_ref"]
                first = run.direction(client, scope, "NO_CHOICE_BEFORE", state="undecided")
                run.need(first["event"] is None, "Choice before the new native dialog")
                until = run.now() + 420*SECOND
                arm = native_start(info, folder, scope, until)
                admission = run.now() + 10*SECOND
                shown = folder/"WINDOW_SHOWN.json"
                while not shown.is_file() and run.now() < admission and left(folder):
                    sleep(.15)
                run.need(shown.is_file(), "Owned native dialog did not present")
                window = run.read(shown)
                run.need(window["pid"] == info["owner"].pid
                         and set(window["button_options"]) == {"1000", "1001"},
                         "The native dialog or its configured options differ from the owned scope")
                ready = run.direction(client, scope, "ORDINARY_READY_FOR_SELECTION", state="undecided")
                run.need(ready["binding"] == arm["scope"] == first["binding"] and ready["event"] is None,
                         "Dialog and ordinary service do not bind the same scope")
                run.put(folder/"READY_FOR_USER.json", {
                    "window": window, "ordinary_ready": ready, "accept_until_ns": until,
                    "source": "native_windows_task_dialog_in_private_blender", "read_only": True,
                })
                print(f"NATIVE_DIALOG_AWAITING_PIXEL_REVIEW {folder}", flush=True)
                tick = 0
                selected = None
                while run.now() < until or not left(folder):
                    sleep(1)
                    tick += 1
                    readback = run.direction(client, scope, f"READ_USER_POLL_{tick:03d}")
                    if readback["event"] is not None:
                        native = run.read(folder/"DIALOG_NATIVE_RESULT.json")
                        event = readback["event"]
                        review = run.read(folder/"OPERATOR_VERIFIED_VISIBLE.json")
                        run.need(event == native["click"] and event["source"] == "blender_native_dialog_input"
                                 and event["dialog_hwnd"] == window["hwnd"]
                                 and native["button"] == event["dialog_button_id"]
                                 and str(native["button"]) in window["button_options"]
                                 and arm["version"] == event["version"]
                                 and window["shown_ns"] <= review["at_ns"] <= event["at_ns"] <= readback["read_at_ns"],
                                 "Unpaired native choice or choice before visible validation")
                        during = run.snapshot(info, "during_user_choice")
                        run.assert_same(before, during)
                        repeats = [
                            run.direction(client, scope, "REUSE_"+strength.upper(), state=readback["state"],
                                          strength=strength) for strength in ("subtle", "light")
                        ]
                        run.need(all(reply["event"] == event and reply["binding"] == ready["binding"]
                                     for reply in repeats), "The ordinary read did not preserve the selected input")
                        run.measure(client, region, "MEASURE_STILL_AVAILABLE")
                        result.update(status="dialog_event_readback_awaiting_external_user_correlation",
                                      first_selection=readback, reuse=repeats, during=during, native_dialog=native)
                        selected = readback
                        break
                    if not left(folder) or readback["state"] == "invalidated":
                        break
                if selected is None:
                    result.update(status="no_actual_choice", selected=None)
                # Preserve the OS close receipt even at the idle deadline.
                for _ in range(15):
                    if not left(folder):
                        break
                    sleep(.15)
                result["native_dialog"] = run.read(folder/"DIALOG_NATIVE_RESULT.json")
                after = run.snapshot(info, "user_or_protocol_final")
                run.assert_same(before, after)
                result.update(before=before, after=after, full_native_scene_unchanged=True)
            result["wire"] = run.ordinary_wire(folder)
    except Exception:
        result.update(status="fail", traceback=traceback.format_exc())
        print(result["traceback"], flush=True)
    finally:
        result["wall_ns"] = run.now()-started
        folder.mkdir(parents=True, exist_ok=True)
        if (folder/"OWNER_EXIT.json").is_file():
            result["owner_exit"] = run.pin(folder/"OWNER_EXIT.json")
        run.put(folder/"RESULT.json", result)
        print(result["status"], flush=True)


if __name__ == "__main__":
    main()
