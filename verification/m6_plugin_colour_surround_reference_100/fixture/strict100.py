"""Compare strict official box requests with readback images from the identical ordinary colour brush."""
from pathlib import Path
import sys
from time import perf_counter

import numpy as np

HERE=Path(__file__).resolve().parent
sys.dont_write_bytecode=True
sys.path.insert(0,str(HERE))
from freeze100 import exact,read,pin,rgb,save,ROOT
from score100 import region
from compare100 import exact_stats
from readback100 import evidence,masks


def verify(generation,slot,cold_run,out):
    start=perf_counter()
    base=ROOT/"engineering"/generation/"texture"
    result=read(base/"RESULT.json")
    assert result["status"]=="strict_pretrial_refusal"
    assert not list((base/"delivery").glob("*.blend"))
    cold_source=ROOT/"fixture"/cold_run/"COLD_CHECK.json"
    cold=read(cold_source)
    native=read(exact(cold["cold_geometry_and_pixel_proof"]))
    activation=read(exact(cold["actual_ordinary_result"]))
    assert activation["product"]==result["product"] and activation["asset"]==result["asset"]
    actual_native=read(base/"NATIVE_BEFORE.json")["response"]
    for record in ("NATIVE_AFTER_FORECAST","NATIVE_AFTER_REPEAT","STRICT_NO_TRIAL_NATIVE"):
        assert read(base/(record+".json"))["response"]==actual_native
    first,again=(read(base/(name+".json")) for name in ("FORECAST","FORECAST_REPEAT"))
    assert first["request"]==again["request"]
    source=read(ROOT/"fixture/release_001/PUBLIC.json")["prior_selections"][slot]["first"]
    original=source["request"]
    assert first["request"]["box"]==original["box"] and original["preserve_outside_photo_pixels"] is True
    assert first["request"]["preserve_outside_photo_pixels"] is True
    stats={}
    for which in ("FORECAST","FORECAST_REPEAT","OMITTED_STRICT_STILL_REFUSED","FALSE_STRICT_STILL_REFUSED"):
        item=base/(which+".json")
        value=read(item)["value"]
        assert value["reason"]=="original_light_pixels_changed_outside_box"
        assert not value["writes"] and not value["colour_edit_authorized"]
        stats[which]={"evidence":pin(item),"reason":value["reason"]}
    for which in ("OLD_TRIAL_REFUSED","UNAUTHORIZED_DIRECT_COMMIT","STRICT_OTHER_BOX_REFUSED",
                  "WRONG_SESSION_REFUSED","WRONG_REF_REFUSED"):
        item=base/(which+".json")
        value=read(item)["value"]
        assert not value.get("writes") and not value.get("colour_edit_authorized")
        stats[which]={"evidence":pin(item),"reason":value.get("reason",value.get("error"))}
    report=first["value"]["surround_reference"]
    repeated=again["value"]["surround_reference"]
    assert report["views"]==repeated["views"]
    assert not report.get("cache_hit") and repeated["cache_hit"] and not repeated["renders_completed"]
    footprint=first["value"]["footprint"]["proposed"]
    actual_props=read(exact(activation["assessment"]))["value"]["footprint"]["proposed"]
    assert actual_props==footprint
    coord_set={(x,1023-y) for x,y in native["physical_restoration"]["actually_restored_every_authorized_owner"]}
    assert coord_set==set(tuple(p["texel_top_left"]) for p in footprint)
    measurements={}
    for role in ("front","oblique"):
        actual={}
        files={}
        for name,key in (("source","off"),("candidate","on"),("registered_reference","registered_reference")):
            actual[name]=rgb(exact(native["original_photographs"][key][role]["file"]))
            target,stamp=evidence(report["originals_delivery"]["files"],role+"_"+name,base)
            assert np.array_equal(actual[name],target)
            files[name]=stamp
        data={}
        for label,mask in masks(actual["source"].shape[:2],original["box"],role=="front").items():
            measured,examples=region(actual["source"],actual["candidate"],actual["registered_reference"],mask)
            exact_stats(measured,report["views"][role]["regions"][label])
            data[label]={"independent":measured,"examples":examples}
        measurements[role]={"all_six_decoded_pixels_matched":True,"regions":data,"actual_files":files}
    changes=measurements["front"]["regions"]["outside_box"]["independent"]
    assert changes["changed_pixels"]>0
    save(out,{"ordinary_denied":pin(base/"RESULT.json"),"ordinary_unchanged":True,
          "old_099_actual_selection":source,"matched_box":original["box"],"ordinary_reasons":stats,
          "strict_no_trial_no_model_no_save":True,"independent_same_texels_same_scene_non_strict_qa_cold":pin(cold_source),
          "proposed_only_count":len(footprint),"measured_from_real_files":measurements,
          "same_views_after_read_again":True,"independent_wall_s":perf_counter()-start})
    print(pin(out),changes,flush=True)


if __name__=="__main__":
    generation,slot,cold,memo=sys.argv[1:]
    verify(generation,slot,cold,ROOT/"fixture"/memo)
