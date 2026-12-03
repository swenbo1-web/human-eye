"""Score the selected stored stroke after its normal route has ended."""
from argparse import ArgumentParser
from pathlib import Path

from PIL import Image, ImageChops

from run_shading073 import ROOT,need,pin,put,read


def same_picture(first,second):
    with Image.open(first) as a, Image.open(second) as b:
        size = list(a.size)
        need(a.size==b.size and size==[1440,1440],"Expected original camera raster")
        difference = ImageChops.difference(a.convert("RGB"),b.convert("RGB"))
        return {"requested_png":pin(first),"independent_png":pin(second),"size":size,
                "max_rgb_delta_dn":max(upper for lower,upper in difference.getextrema())}


def score(frozen_negative=None):
    cases = ROOT/"ordinary/ordinary_001"
    face = read(cases/"face/RESULT.json")
    approved = read(ROOT/"intake_001/INPUTS.json")["cases"]["face"]
    reopened = read(ROOT/"reopen_001/READBACK.json")
    arm = face["discovery"]["corner_evidence"]["nominations"]
    true_corners = reopened["measured_allowed_loops"]
    need(face["status"]=="saved_verified" and reopened["all_gates_passed"] and approved["broad_vertices"]>len(true_corners)
         and set(arm[0]["proposed_readonly_corners"])==set(true_corners)==set(face["save"]["shading_delivery"]["loops"])
         and all(not row["proposed_readonly_corners"] for row in arm[1:])
         and face["owned_close"]["exit_code"]==0 and face["owned_close"]["source_unchanged"],
         "Runtime proposal, truth and saved rows disagree")
    after = ROOT/"reopen_001"
    picture = {}
    for state,reopened_state in (("before","disabled"),("preview","enabled")):
        for current,independent in (("front","front"),("target_angle","oblique")):
            name = current+"_"+state
            picture[name] = same_picture(cases/"face/chosen"/(name+".png"),after/reopened_state/(independent+".png"))
    need(all(pic["max_rgb_delta_dn"]==0 for pic in picture.values()),"Reopened render differs from normal presentation")
    controls = {}
    for name in ("healthy","light"):
        case = read(cases/name/"RESULT.json")
        need(case["status"]=="verified_no_write" and case["owned_close"]["exit_code"]==0 and not case.get("preview"),
             "Control must keep original")
        controls[name] = {"receipt":pin(cases/name/"RESULT.json"),"wall_ns":case["wall_ns"],
                          "no_correlated_corners":all(not row["proposed_readonly_corners"]
                                                      for row in case["discovery"]["corner_evidence"]["nominations"])}
    scores = {"actual_positive":pin(cases/"face/RESULT.json"),"observed_same_18_as_older_private_truth":len(true_corners),
              "broad_preapproved_skin_vertices":approved["broad_vertices"],"pictures_reopened_independently":picture,
              "draft_toggle":pin(after/"READBACK.json"),"asset":face["delivery"],"controls":controls,
              "first_wind_refusal":pin(cases/"wind/RESULT.json")}
    if frozen_negative:
        replay = ROOT/"ordinary"/frozen_negative
        wind_path = replay/"wind/RESULT.json"
        wind = read(wind_path)
        need(wind["status"]=="verified_no_write" and not wind.get("preview")
             and all(row["status"]=="angle_transform_unverified" for row in wind["discovery"]["corner_evidence"]["nominations"]),
             "Wind must report unknown and retain its visible source receipts")
        scores["corrected_wind_protection_readback"] = pin(wind_path)
        positive_path = replay/"face/RESULT.json"
        second = read(positive_path)
        need(second["status"]=="verified_read_only_parity" and not second.get("preview")
             and second["discovery"]["corner_evidence"]["nominations"]==arm
             and second["assessed"]["base_sha256"]==face["assessed"]["base_sha256"],
             "Latest frozen variant changed the actual qualified result or repeated its draft")
        scores["replay_face_read_selection_exact"] = pin(positive_path)
    return scores


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--wind-generation")
    cli.add_argument("--output",default="ORDINARY_AUDIT.json")
    args = cli.parse_args()
    print(put(ROOT/Path(args.output).name,score(args.wind_generation)))
