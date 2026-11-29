"""Author one dense Blender copy from two disclosed exact dyadic substitutions."""
from pathlib import Path
import sys
import time

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import capture_contract as stock
from exact_tessellation import expected, verified, VARIANTS
from owned_blender_peer import checked_native_interfaces


def main(root):
    import bpy
    start=time.perf_counter_ns()
    pins,original,combined,args,witness=expected(root)
    root_pre=root/'preflight'
    out=root_pre/'fixture'
    out.mkdir(exist_ok=False)
    final=out/'main.blend'
    assert bpy.app.background and Path(bpy.data.filepath).resolve(strict=True)==verified(pins['asset'])
    provider,host_class,_=checked_native_interfaces(pins['baseline'])
    before=provider.capture_scene()
    assert stock.projection(before)==stock.projection(original)
    old=out/'AUTHORING_ORIGINAL_CAPTURE.json'
    stock.save(old,before)
    expected_by_name={m['name']:m for m in combined['meshes']}
    details={}
    for name in VARIANTS:
        obj=bpy.data.objects[name]
        data=obj.data
        assert obj.type=='MESH' and data.users==1 and not obj.modifiers and obj.mode=='OBJECT'
        m=obj.matrix_world
        assert all(m[i][j]==int(i==j) for i in range(4) for j in range(4))
        assert bpy.context.scene.unit_settings.scale_length==1
        current=expected_by_name[name]
        before_mats=[material.name if material is not None else None for material in data.materials]
        assert not data.polygons or {f.material_index for f in data.polygons}=={0}
        data.clear_geometry()
        data.from_pydata(current['vertices'], [], current['faces'])
        data.update(calc_edges=True)
        assert not data.validate(verbose=False,clean_customdata=False)
        assert [material.name if material is not None else None for material in data.materials]==before_mats
        details[name]={'same_original_mesh_datablock':data.name,
                       'ordered_rows':len(data.polygons),'material_slots':before_mats,
                       'world_transform':'exact identity', 'source_coordinate_roundoff_m':0}
    bpy.context.view_layer.update()
    amended=provider.capture_scene()
    assert stock.projection(amended)==stock.projection(combined)
    before_save=out/'DENSE_BEFORE_SAVE.json'
    stock.save(before_save,amended)
    save_began=time.perf_counter_ns()
    assert bpy.ops.wm.save_as_mainfile(filepath=str(final),check_existing=False,compress=False)=={'FINISHED'}
    asset=stock.pin(final)
    assert bpy.ops.wm.open_mainfile(filepath=str(final),load_ui=True,use_scripts=False)=={'FINISHED'}
    assert Path(bpy.data.filepath).resolve(strict=True)==final
    reopened=provider.capture_scene()
    assert stock.projection(reopened)==stock.projection(combined)
    assert stock.stock_order(reopened)==stock.stock_order(original)
    assert stock.pin(final)==asset and stock.pin(pins['asset']['path'])==pins['asset']
    final.chmod(0o444)
    cap=out/'DENSE_REOPENED.json'
    stock.save(cap,reopened)
    ptime=time.perf_counter_ns()
    proof=out/'EXACT_TESSELLATION.json'
    stock.save(proof,{'passed':True,'proof_kind':'exact dyadic side, oriented area and pairwise interior separation',
        'world_geometry_and_display_unchanged_outside_two_geometrically_equal_subdivisions':True,
        'blender_reopened_evaluated_geometry_exact':True,'proof':witness,'reopened_capture':stock.pin(cap),
        'source':pins['original_capture'],'source_disclosed':pins['disclosed']})
    author=out/'AUTHORING.json'
    stock.save(author,{'passed':True,'authoring_Blender_processes':1,'authoring_saves':1,'same_process_reopens':1,
        'actual_rasters':0,'native_slots':0,'model':0,'asset_original':pins['asset'],'asset_derived':asset,
        'original_capture_same_process':stock.pin(old),'dense_before_save':stock.pin(before_save),
        'dense_reopened':stock.pin(cap),'changed_objects':details,
        'elapsed_ns':time.perf_counter_ns()-start,'save_reopen_verify_ns':ptime-save_began,
        'builder':stock.pin(__file__),'proof_source':stock.pin(HERE/'exact_tessellation.py')})
    print(stock.pin(author))


if __name__=='__main__':
    main(Path(sys.argv[sys.argv.index('--')+1]).resolve(strict=True))
