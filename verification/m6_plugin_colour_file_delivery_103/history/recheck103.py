"""Re-open all historical references after scratch cleanup. Default is a read-only check."""
import ctypes
import sys
from pathlib import Path
from time import perf_counter_ns

sys.dont_write_bytecode = True
import history103 as h

BATCH = h.RAW/"history_002"


def peak_memory():
    class Info(ctypes.Structure):
        _fields_ = [("size",ctypes.c_uint32),("faults",ctypes.c_uint32)] + [
            (tag,ctypes.c_size_t) for tag in ("peak","current","n","p","nn","pp","q","qq")]
    data = Info()
    data.size = ctypes.sizeof(data)
    ok = ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(-1),ctypes.byref(data),data.size)
    return data.peak if ok else None


def check():
    start = perf_counter_ns()
    assert not list(BATCH.glob("once-*"))
    cases = h.read(BATCH/"SUMMARY.json")["cases"]
    items, clean = [], []
    for slot, entry in zip(h.SLOTS,cases,strict=True):
        expected = h.read(h.checked(entry['raw_receipt']))
        temp = h.read(h.checked(entry['simulation_receipt']))
        assert temp["temporary_directory_absent"]
        assert temp["removed"] == entry["scratch_discard"]
        clean.append(temp["removed"])
        for item in expected["sources"]:
            h.checked(item)
        actual, packets = h.run(slot)
        actual.pop("history_read_ns")
        expected.pop("history_read_ns")
        assert actual == expected
        assert actual["verification"]["cold_checks"]["checks"]["independent_blender_process"]
        # Distinguish a receipt for an earlier actual cold open from this byte-level check.
        blend = h.checked(actual["verification"]["file"])
        with blend.open("rb") as file:
            signature = file.read(16).hex()
        gt = actual["offered"]
        names = [gt[k]["path"] for k in gt]
        assert all(Path(p).is_relative_to(slot/"delivery") for p in names)
        steps = {}
        for frame in actual["latest_six"]:
            steps[frame["status"]] = dict(backend_request=frame["request"]["bytes"],
                                           backend_response=frame["response"]["bytes"],
                                           scene_png_payload=frame["image_bytes"],
                                           input_after_post_s=frame["received"]["arrived_ns"]/1e9,
                                           model_event_bytes=sum(x['bytes'] for x in frame["received"]["frames"]),
                                           sent_chars=frame["text_chars"],
                                           received_chars=frame["text_delivery"]["model_body_chars"])
        items.append(dict(slot=slot.name,history_same=True,old_product=actual["historical_product"],
                          actual_photos=len(gt),opened_png_links=sum(x["role"]!="saved" for x in actual["links"]),
                          required_5_actual=actual["required_links_open"],missing=actual["missing"],
                          raw_blend_signature=signature,verified_existing_delivery=actual["verification"]["file"],
                          steps=steps,grouped_model_receipt_bytes=sum(v['model_event_bytes'] for v in steps.values()),
                          before_review_received=steps["preview_view"]["input_after_post_s"] <
                            actual["latest_six"][4]["received"]["issued_ns"]/1e9,
                          usage=actual["app"]["account"],currency_visible=actual["app"]["cost_visible"],
                          final_s=actual["app"]["total_ns"]/1e9,slot_wall_s=actual["app"]["slot_wall_ns"]/1e9))
    old, explicit = (h.read(BATCH/(slot.name+".json")) for slot in h.SLOTS[1:])
    samefiles = [k for k in h.ROLES if Path(old["offered"][k]["path"]).samefile(explicit["offered"][k]["path"])]
    assert samefiles==list(h.VIEWS)
    return dict(history_summary=h.pin(BATCH/"SUMMARY.json"),cases=items,lee_shared_across_sessions=samefiles,
                aliases_removed={k:sum(x[k] for x in clean) for k in clean[0]},
                fresh_model_runs=0, fresh_blender_runs=0, original_asset_writes=0,
                offline_reader_peak_working_set=peak_memory(),elapsed_ns=perf_counter_ns()-start)


if __name__=="__main__":
    receipt = check()
    if sys.argv[1:]==["--issue"]:
        h.dump(h.RAW/"REOPEN.json",receipt)
    else:
        expected = h.read(h.RAW/"REOPEN.json")
        for data in (receipt,expected):
            data.pop("offline_reader_peak_working_set")
            data.pop("elapsed_ns")
        assert receipt==expected
    print(receipt["history_summary"],receipt["aliases_removed"])
