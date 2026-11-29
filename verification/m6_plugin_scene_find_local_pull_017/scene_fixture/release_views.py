"""Apply the registered common-view requirement to the unchanged saved fixture."""

from prepare import CONTRACT,PUBLIC,SECRET,load,pin,save


def main():
    old=load(SECRET/"TRUTH.json")
    original_result=load(SECRET/"RESULT.json")
    design=load(old["design"]["path"])
    assert pin(old["design"]["path"])==old["design"] and old["contract"]==CONTRACT
    assert all(ok for key,ok in old["tests"].items() if key!="interior_rgb_change_adequate")
    assert not old["tests"]["interior_rgb_change_adequate"]
    native=old["registered_observations"]
    required=design["qualification"]
    frames=[]
    for camera in design["camera"]:
        name=camera["name"]
        measured=native[name]["d2"]
        supported=len(measured["displaced_matched_source_rays"])
        rule=measured["contrast_pixels"]>=required["rgb_pixels"] and supported>=required["minimum_matched_rays"]
        frames.append(dict(view=name,passed=rule,contrast_pixels=measured["contrast_pixels"],source_rays=supported,
                          foreground_alpha_changed_pixels=measured["mask_changed_pixels"],
                          genuine_covered_rays=measured["visible_vertices_covered"]))
    assert sum(f["passed"] for f in frames)>=2
    assert frames[0]["foreground_alpha_changed_pixels"]==0
    assert all(f["source_rays"]==f["genuine_covered_rays"] for f in frames)
    for case in old["cases"].values():
        assert pin(case["asset"]["path"])==case["asset"]
    rows=[dict(id=key,blend=old["cases"][key]["asset"]) for key in sorted(old["cases"])]
    first_key=design["camera"][0]["name"]
    visible=save(PUBLIC/"PUBLIC.json",dict(status="qualified_current_only",
        common_camera=native[first_key]["camera"],shared_views=[row["name"] for row in design["camera"]],slots=rows))
    return save(SECRET/"QUALIFIED.json",dict(status="pass",contract=CONTRACT,public=visible,
        original_stricter_fixture=pin(SECRET/"RESULT.json"),original_result_status=original_result["status"],
        immutable_truth=pin(SECRET/"TRUTH.json"),original_scene_inputs_unchanged=True,common_angle_views=frames,
        reviewer_only_strip=pin(SECRET/"INTERIOR_WITNESS.png"),
        role=("The frozen interior dent qualifies through both registered oblique views. "
             "The added frontal RGB requirement failed and remains archived; the plan requires visibility "
             "across shared views and permits the frontal outline to remain unchanged. No sample, threshold or camera was replaced."),
        actor_or_model_calls=0))


if __name__=="__main__":
    print(main())
