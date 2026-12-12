"""Read-only checks of registered assets and both complete sampling sweeps."""
from pathlib import Path
import sys

import numpy as np
from PIL import Image

sys.dont_write_bytecode=True
import source104 as src

ROOT=src.RAW


def colour(pin):
    with Image.open(src.check(pin)) as img:
        assert img.format=="PNG" and img.mode=="RGB"
        return np.array(img)


def check_scene(first,entry,ref,name):
    for key in ("object_name","material_slot","uv_map","native_signatures","coarse_boxes",
                "writable_faces","protected_faces","frame","units_m"):
        assert first[key]==entry[key]
    assert entry["texel_interpolation"]=="Linear" and first["texel_interpolation"]=="Closest"
    for key in ("native","blend","studio"):
        old=src.check(first[key])
        new=src.check(entry[key])
        assert not new.samefile(old) and new.is_relative_to(ROOT)
    src.check(entry["source_gallery"])
    full=Path(entry['blend']['path']).parent
    readback=src.read(full/'READBACK.json')
    assert readback["blend"]==entry["blend"] and readback["source"]==first["blend"]
    assert readback["native"]==entry["native"] and readback["interpolation"]=="Linear"
    assert readback["bounces"]==2 and readback["samples"]==3 and readback["seed"]==1425
    cur=entry['colour_source']['current']
    ori=first['colour_source']['current']
    assert not src.check(cur['image']).samefile(src.check(ori['image']))
    assert cur['packed_sha256']==ori['packed_sha256']==readback["packed"]==cur["image"]["sha256"]
    old_ref=entry["colour_source"]["reference"]
    assert old_ref["image"]==ref["colour_source"]["current"]["image"]
    for k in ("native","blend","studio","views","native_signatures"):
        assert old_ref[k]==ref[k]
    with np.load(src.check(entry["native"]),allow_pickle=False) as current:
        with np.load(src.check(first["native"]),allow_pickle=False) as before:
            assert set(current.files)==set(before.files)|{'texel_interpolation'}
            assert current["texel_interpolation"].shape==() and current['texel_interpolation'].item()=="Linear"
            for k in before.files:
                assert np.array_equal(current[k],before[k])
    views={}
    for role,picture in entry['views'].items():
        initial=first['views'][role]
        assert all(picture[k]==initial[k] for k in ("world_camera","scale","crop","full_resolution"))
        previous=colour(initial['file'])
        now=colour(picture['file'])
        assert now.shape==previous.shape==(1440,1440,3)
        changed=int((now!=previous).any(2).sum())
        assert changed>0
        views[role]=dict(file=picture['file'],linear_rgb=src.sha(now.tobytes()),changed_from_closest=changed,
                         controls_have_additional_card=name in ('foreground','shared'),render_ns=picture["elapsed_ns"])
    return dict(frozen=first['blend'],actual=entry['blend'],input_data=entry['native'],packed=readback['packed'],
                permission=len(entry["writable_faces"]),hard_ring=len(entry["protected_faces"]),
                preserved_native=list(entry["native_signatures"]),photographs=views)


def control_checks(controls):
    def proof(case):
        return src.read(Path(controls["cases"][case]["blend"]["path"]).parent/'OWNER_CHECK.json')
    fg=proof("foreground")
    assert np.asarray(fg["projected_barycentric"]).min()>0
    top=np.asarray(fg['projected_top_left'])
    assert 1393+4096/2**20<top[:,1].min()<top[:,1].max()<1393.5
    layer=controls["cases"]["foreground"]["object_name"]
    for role,shots in fg["views"].items():
        assert shots["center"]["first"]==shots["centroid"]["first"]==layer
        assert shots["centroid"]["face"]==73246
        assert shots["offset"]["first"]==("Foreground card" if role=="front" else layer)
    shared=proof("shared")
    assert shared['material_shared'] and all(v['first']=="Independent UV user" for v in shared['views'])
    return dict(foreground=fg,shared=shared)


def validate(group):
    plan=src.read(ROOT/"samples_001_inputs"/(group+"_PLAN.json"))
    records=src.read(ROOT/"sample_check_001"/(group+"_RESULTS.json"))
    intended={q["tag"]:q for q in plan["tests"]}
    edge=plan['edge']
    totals={}
    report={}
    seen=set()
    for row in records:
        key=(row['tag'],row['view'],row['mode'])
        assert key not in seen
        seen.add(key)
        spec=intended[row['tag']]
        axis=spec['axis']
        assert row['margin']==edge/2**20
        assert row['face']==spec['face'] and row['texel']==spec['texel']
        for pin in row['exr']:
            src.check(pin)
        if row["tag"]=="witness":
            assert row["face"]==73246 and row['center_floor']==[2300,1393]
            expected=[0.,0.,0.] if row['mode']=="Closest" else row["center_linear_expectation"]
            assert np.max(np.abs(np.subtract(row["center_delta"],expected)))<.1
            continue
        assert row['eligible_centers']==row['isolated_single_changed_tap']==row['first_layer_identical']
        assert row['inside']==row['inside_changed']>0 and row['outside']>0
        assert row['outside_changed']==row['max_outside_delta']==0
        assert row['inside']+row['outside']+row['uncertainty_band']==row['eligible_centers']
        for name in ('inside','inside_changed','outside','outside_changed','uncertainty_band','band_changed',
                     'eligible_centers','unqualified_other_pixels'):
            totals[name]=totals.get(name,0)+row[name]
        result=report.setdefault(row["mode"],{})
        excess=(row['farthest_changed']['distance']-1-row['pixel_uv_half_span'][axis])/row['margin']
        assert excess<=1
        for metric,value in dict(excess_after_pixel_half_span_in_margins=excess,
                                 raw_center_excess_in_margins=row['observed_outer_excess_in_margins'],
                                 max_effective_weight_error=row['maximum_observed_weight_error'],
                                 max_first_layer_probe_error_mm=row['max_ray_error_mm']).items():
            result[metric]=max(value,result.get(metric,-1.e20))
    assert len(seen)==4*len(intended)
    return dict(edge=edge,margin=edge/2**20,sites=list(intended),exrs=2*len(seen),totals=totals,extremes=report)


def run():
    old=src.read(src.OLD)
    data=src.read(ROOT/"PUBLIC.json")
    other=src.read(ROOT/"CONTROLS.json")
    assert data['box']==dict(x1=930,y1=500,x2=1080,y2=660)
    assert data['lee_box']==dict(x1=965,y1=570,x2=1065,y2=645)
    report=dict(original=src.pin(src.OLD),published=src.pin(ROOT/"PUBLIC.json"),controls=src.pin(ROOT/"CONTROLS.json"),
                native={},samples={},exits={},material_changes={},control_checks=control_checks(other))
    for group in ("cases","lee"):
        for tag,row in data[group].items():
            report["native"][group+"_"+tag]=check_scene(old[group][tag],row,data[group]["healthy"],tag)
        images=[colour(data[group][tag]['colour_source']['current']['image']) for tag in ('texture','healthy')]
        diff=(images[0]!=images[1]).any(2)
        assert int(diff.sum())==197
        report["material_changes"][group]=dict(source_texels_changed=197,shape=list(diff.shape),
                                               difference_sha=src.sha(diff.tobytes()))
        report["samples"][group]=validate(group)
    for tag,row in other['cases'].items():
        report["native"]["controls_"+tag]=check_scene(old['cases']['texture'],row,data['cases']['healthy'],tag)
    for label in ("primary_001","controls_001","samples_001","sample_check_001"):
        receipt=src.read(ROOT/label/"EXIT.json")
        assert receipt["exit"]==0
        report["exits"][label]=receipt
    return report


if __name__=="__main__":
    report=run()
    if sys.argv[1:]==['--issue']:
        print(src.dump(ROOT/"CHECKS.json",report))
    else:
        assert report==src.read(ROOT/"CHECKS.json")
        print(src.pin(ROOT/"CHECKS.json"))
