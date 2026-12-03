"""Read geometry and measured luminance across the privately sampled Wind patch."""

import numpy as np

from analyze_wind071 import CONDITIONS, PROBES, load_arrays, png
from run_wind071 import ROOT, pin, put, read


def main():
    baseline = ROOT/"controls_001"/"baseline"
    baseline_read = read(baseline/"ACTUAL.json")
    evidence = ROOT/"witnesses_001"/"witness"/"ACTUAL.json"
    records = read(evidence)["records"]
    output = {}
    for view in ("front","oblique"):
        capture = baseline_read["rays"][view]["visible_band"]
        rays = load_arrays(capture["capture"]["path"])
        x0,y0,x1,y1 = capture["box"]
        matrix = np.asarray(baseline_read["camera"][view]["world_camera"])
        camera_direction = matrix[:3,2]
        fields = [(variant,ROOT/CONDITIONS[variant]/variant/f"{view}.png")
                  for variant in ("baseline",*PROBES)]
        luminance = {variant:png(path)[y0:y1,x0:x1] @ [.2126,.7152,.0722] for variant,path in fields}
        series = []
        for record in records:
            center = record["views"][view]["image_edge_coordinates"]
            x,y = map(int,center)
            row = []
            assert x0 <= x < x1 and y0 <= y < y1
            for screen_y in range(max(y0,y-4),min(y1,y+11)):
                pixel = (screen_y-y0,x-x0)
                p = rays["point"][pixel]
                gap = rays["gap_mm"][pixel]
                row.append({"pixel":[x,screen_y], "first_polygon":int(rays["polygon"][pixel]),
                            "first_material":int(rays["material"][pixel]),
                            "first_view_axis_mm":float(1000*(matrix[:3,3]-p)@camera_direction) if np.all(np.isfinite(p)) else None,
                            "behind_polygon":int(rays["behind_polygon"][pixel]),
                            "behind_material":int(rays["behind_material"][pixel]),
                            "first_to_behind_mm":float(gap) if np.isfinite(gap) else None,
                            "display_luma_dn":{condition:float(luma[pixel]) for condition,luma in luminance.items()}})
            series.append({"native_point":record["point"]["triangle"], "pixels_along_column":row})
        output[view] = {"first_surface_captured":capture["capture"],
                        "images":{variant:pin(path) for variant,path in fields},"series":series}
    put(ROOT/"evidence_001"/"PATCH_LAYERS.json",{"native_witness":pin(evidence),
        "interpretation":"Local unmarked actual PNG values and geometrical first/second hits. No alpha, ideal target or write inference.",
        "columns":output})


if __name__ == "__main__":
    main()
