"""Build a single read-only multi-scope fixture through the installed stock host."""
import importlib.util
import json
from hashlib import sha256
from pathlib import Path
from struct import pack, unpack
import sys
from time import perf_counter_ns

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
PREV_BUILDER = HERE/'capture_contract.py'
PRIOR = 'M4-ACTIVE-OBSERVATION-CROSS-PLANE-001'
BATCH = 'M4-ACTIVE-OBSERVATION-DENSE-SCOPE-001'
PLAN = '187300aafc4a66c0fc6202f6a81c6e787d501577f14de302c6ecedf168e928d9'
PRIMARY=('coarse','boundary512','boundary513','dense','hidden_dense')
DERIVED=('dense_same_mesh','dense_blocked','dense_self_blocked')
SCOPES=('EASY',*PRIMARY,*DERIVED)
RAW = {'coarse':'fa0ac40f01156c51a95b63857ee1067e9b0ac440d3be4d7a85a59363269114c7',
       'boundary512':'92bfd57045bd8e0769cac9d52688587746e818ca4b8368d650a9a57b121842a6',
       'boundary513':'791b13c492c7001bedf2e7a32df28e2e6235566d09cd58a9b13a689d13871113',
       'dense':'8b4831cc24dbcd67cbf3167285a731642c521e145a5c9454617ddd8ffa929a31',
       'hidden_dense':'6e0f3a67a6458b8b225675de5983e152257709461dd62b9e46bc789926e12132'}
RAIL_ASSET_SHA='f5469ae84503fdad436f2d6dd86efaa6666f1af1fb80ef9b38af15cbc1ece8ce'
RAIL_PRIOR_SHA='e25186f04ac8aa65d286eb959419b8080575fe14960ec7edac5570d3e26afdcb'


def import_file(name,path):
    spec = importlib.util.spec_from_file_location(name,path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module
old = contract = import_file('usability_capture_contract', PREV_BUILDER)
read, save, pin, pinned, need = old.read, old.save, old.pin, old.pinned, old.require
dot_world = old.world_points

def f32(value):
    return unpack('f',pack('f',value))[0]

def identity():
    return [[float(i==j) for j in range(4)] for i in range(4)]

def seal_box(case):
    # Touch the original aperture plane exactly in authored local coordinates.
    # Extend slightly past the rail walls and the floor/canopy to make a
    # fully independent optical control, then keep the same 12 source rows.
    x=case['front_edge']
    w=case['half_width']+1/64
    b=case['bottom']-1/64
    h=case['height']+3/32+1/64
    r=1/32
    v=[[i,j,k] for i in (x,x+r) for j in (-w,w) for k in (b,h)]
    f=[[0,2,3],[0,3,1],[4,5,7],[4,7,6],[0,1,5],[0,5,4],
       [2,6,7],[2,7,3],[0,4,6],[0,6,2],[1,3,7],[1,7,5]]
    return v,f


def scope_variant(case,source,label):
    if label not in DERIVED:
        return
    R,o=case['rotation'],case['origin']
    exact=[row+[offset] for row,offset in zip(R,o,strict=True)]+[identity()[3]]
    target=next(m for m in source['meshes'] if m['name']==case['target'])
    far=next(m for m in source['meshes'] if m['name']=='Ancillary plate')
    def join(a,b):
        offset=len(a['vertices'])
        start=len(a['faces'])
        a['vertices'].extend(b['vertices'])
        a['faces'].extend([[i+offset for i in f] for f in b['faces']])
        return [start,len(a['faces'])]
    derivation={'base':'dense','selected_target_source0_preserved':True}
    if label in ('dense_same_mesh','dense_self_blocked'):
        derivation['ancillary_target_source_row_interval']=join(target,far)
        source['meshes'].remove(far)
        source['display_snapshot']['objects']=[m for m in source['display_snapshot']['objects'] if m['host_id']!=far['object_id']]
    if label in ('dense_blocked','dense_self_blocked'):
        local,faces=seal_box(case)
        plate={'name':'Front closure','object_id':'front_close_control','vertices':dot_world(local,exact),'faces':faces}
        derivation['local_seal_vertices']=local
        derivation['local_seal_triangles']=faces
        derivation['sealed_aperture_x_m']=case['front_edge']
        derivation['exact_control_should_stay_unknown']=True
        if label=='dense_self_blocked':
            derivation['blocker_target_source_row_interval']=join(target,plate)
        else:
            source['meshes'].append(plate)
            source['display_snapshot']['objects'].append({'host_id':plate['object_id'],'visible_get':True})
    case['derived_variant']=derivation


def design(root):
    prior = root.parent/PRIOR
    archive = prior/'review/admin/density_boundary'
    visible_base=root.parent/'M4-NEAREST-FOCUS-CONNECTED-OCCLUDER-PATCH-001'
    pins = {k:pinned(archive/'holdout_inputs'/(k+'.json'),q) for k,q in RAW.items()}
    pins['base_custody'] = pinned(prior/'preflight/INSTALL_CUSTODY.json','176064754e20cab0cfcee9d9b8abe6c3ccc2e7d9c0712a2f35455dc771815293')
    pins['prior_truth'] = pinned(archive/'TRUTH.json','41d4674306a6d708b9494da915c66ba2449863b87a616fc7ada9ab8bba03a988')
    pins['prior_diagnostics'] = pinned(archive/'RESULT.json','e67f121664b55d9d08854b890938a8ce09ed0b7793828cbef8a2fe7fbee1e795')
    pins['visible'] = pinned(visible_base/'preflight/fixture/stock_capture/VISIBLE.json','d58a80a802d1d46247d73fcb202b6477b25941a9ade153f6663ae24801551fc8')
    pins['visible_truth'] = pinned(visible_base/'preflight/fixture/TRUTH.json','78a395e0b484d4d2e2305a5d4031300a9066d83aa5dcecfa74bbdec93b2558b3')
    pins['rail_asset']=pinned(root.parent/'archive/he_m4_cross_scale_live_task_001/fixture/main.blend',RAIL_ASSET_SHA)
    pins['rail_prior']=pinned(root.parent/'archive/he_m4_rail_source_region_product_native_001/preflight/score_replay/slots/P1/CAPTURE_01.json',RAIL_PRIOR_SHA)
    pins['rail_truth']=pinned(root.parent/'archive/he_m4_rail_source_region_product_native_001/preflight/RAIL_TRUTH_VERIFIED.json',
                              '4e38ae0264600ba48b1c5e870609c4927e2301a82251912a3acafb78793b59f4')
    t = read(pins['prior_truth']['path'])
    truths, models, preview = {}, {}, {}
    for index,label in enumerate(SCOPES,1):
        k = 'visible' if label=='EASY' else 'dense' if label in DERIVED else label
        original = read(pins[k]['path'])
        case = dict(read(pins['visible_truth']['path'])['cases']['VISIBLE'] if label == 'EASY' else t[k])
        source = original if label == 'EASY' else original['capture']
        scope_variant(case,source,label)
        display = {row['host_id']:row['visible_get'] for row in source['display_snapshot']['objects']}
        rows, aliases, world_rows, displayed, object_instances = [], [], [], [], {}
        establish = label!='EASY'
        baseline_matrix, actual = identity(), identity()
        if establish:
            origin, rotation = case['origin'], case['rotation']
            baseline_matrix = [list(r)+[o] for r,o in zip(rotation,origin,strict=True)]+[identity()[3]]
            actual = [[f32(x) for x in row] for row in baseline_matrix]
        for i,mesh in enumerate(source['meshes']):
            name, object_id = (mesh['name'],mesh['object_id']) if label == 'EASY' else old.unique_stock_position(mesh['name'],index,i,len(source['meshes']))
            vertices = mesh['vertices']
            matrix = actual if mesh['name']!='Ancillary plate' else identity()
            if establish and mesh['name']!='Ancillary plate':
                remote_indices=set()
                if mesh['name']==case['target']:
                    interval=case.get('derived_variant',{}).get('ancillary_target_source_row_interval')
                    if interval is not None:
                        remote_indices={v for row in mesh['faces'][interval[0]:interval[1]] for v in row}
                local=[]
                for vertex_index,point in enumerate(vertices):
                    inverse=[sum(rotation[r][c]*(point[r]-origin[r]) for r in range(3)) for c in range(3)]
                    local.append(inverse if vertex_index in remote_indices else [round(v,12) for v in inverse])
                recovered=dot_world(local,baseline_matrix)
                inv_error=max(abs(a-b) for p,q in zip(recovered,vertices,strict=True) for a,b in zip(p,q,strict=True))
                need(inv_error<=2e-15,'old_local_rigid_rebuild/'+label+'/'+mesh['name'])
            else:
                local = vertices
            local = [[f32(v) for v in row] for row in local]
            world = dot_world(local,matrix)
            wanted=vertices
            error = max(abs(a-b) for p,q in zip(world,wanted,strict=True) for a,b in zip(p,q,strict=True))
            limit=4e-7 if label in ('dense_same_mesh','dense_self_blocked') and mesh['name']==case['target'] else 8e-8
            need(error<=limit,'source_roundtrip_exceeds_bound/'+label+'/'+mesh['name'])
            if mesh['name']=='Ancillary plate':
                need(world==vertices,'ancillary_native_exact_dyadic_world_rows')
            alias = dict(archived_name=mesh['name'],archived_id=mesh['object_id'],current_name=name,
                         current_id=object_id,old_row=i,max_source_delta_m=error)
            visible = display[mesh['object_id']]
            color = mesh.get('color_rgb',[255,255,255])
            faces = mesh['faces']
            rows.append(dict(name=name,local=local,matrix=matrix,faces=faces,color=color,visible=visible))
            aliases.append(alias)
            edges = sorted({tuple(sorted((f[j],f[(j+1)%3]))) for f in faces for j in range(3)})
            world_rows.append(dict(name=name,object_id=object_id,mark_label=f'#B{i+1:04d}',vertices=world,
                faces=faces,edges=[list(e) for e in edges],local_axes=old.rotation_axes(matrix),
                pivot_world=[matrix[r][3] for r in range(3)],axes_source='host',axes_confidence='explicit',
                axes_reason='blender_world_rotation',is_focal_target=False,color_rgb=color))
            displayed.append(dict(host_id=object_id,instance_id=str(i+1),visible_get=visible,
                                   hide_get=not visible,hide_render=False,hide_viewport=False))
            object_instances[object_id]=str(i+1)
        name_map = {row['archived_name']:row['current_name'] for row in aliases}
        case.update(case=label,scene_name='Fixture '+label,view_layer_name='Scope '+label,target=name_map[case['target']],
                    display_face_count=sum(len(m['faces']) for m in source['meshes'] if display[m['object_id']]),
                    reference=name_map[case['reference']],role_mapping=aliases,archive=pins[k],anchored_local_basis=establish,
                    authored_matrix=baseline_matrix,concatenated_native_world_matrix=actual,accepted_measured_source_rows=[0,0])
        truths[label] = case
        models[label] = rows
        if label=='EASY':
            copy=json.loads(json.dumps(source))
            layer=copy['display_snapshot']
            layer['view_layer']['name']=case['view_layer_name']
            layer['sha256']=old.digest({k:v for k,v in layer.items() if k!='sha256'})
            preview[label]=copy
        else:
            need(world_rows==sorted(world_rows,key=lambda a:a['object_id']),'host_ordinal_drift')
            visible_core=dict(schema='blender-viewport-display-v1',scope='active_view_layer',status='captured',
                              view_layer={'name':case['view_layer_name'],'instance_id':'preview-'+label},
                              objects=sorted(displayed,key=lambda a:a['host_id']))
            key=old.digest(world_rows)
            preview[label]=dict(unit='m',coordinate_frame='world',source='blender',revision='preview:'+key,
               capture_state={'instance_id':key[:32],'epoch':1,'revision':1,'selection_key':'scene'},
               host_identity={'schema_version':'1.0','document_epoch':key,'capture_scope':'complete_scene_meshes',
                              'object_instances':object_instances},
               meshes=world_rows,display_snapshot=dict(visible_core,sha256=old.digest(visible_core)))
    rail=read(pins['rail_prior']['path'])
    meshes=rail['meshes']
    need(len(meshes)==21 and sum(len(x['vertices']) for x in meshes)==148
         and sum(len(x['faces']) for x in meshes)==184,'prior_rail_scope_shape')
    rail_target=next(x for x in meshes if x['name']=='M21')
    rail_ref=next(x for x in meshes if x['name']=='M13')
    truths['RAIL']=dict(case='RAIL',target=rail_target['name'],reference=rail_ref['name'],
        current_target_id=rail_target['object_id'],current_ref_id=rail_ref['object_id'],
        archive=pins['rail_asset'],archived_capture=pins['rail_prior'],
        private_role_truth_only=True,asset_class='prior_synthetic_rail_from_real_blender',source_preservation='original_blend_sha256')
    preview['RAIL']=rail
    return pins, truths, models, preview

def pair_geometry(captures,truths):
    rows={}
    def mesh_for(label,archived):
        r=next(x['current_name'] for x in truths[label]['role_mapping'] if x['archived_name']==archived)
        return next(x for x in captures[label]['meshes'] if x['name']==r)
    def display_count(label):
        cap=captures[label]
        display={x['host_id']:x['visible_get'] for x in cap['display_snapshot']['objects']}
        return sum(len(m['faces']) for m in cap['meshes'] if display[m['object_id']])
    baseline=truths['dense']
    selected_role=baseline['role_map']['Component A']
    ancillary='Ancillary plate'
    for label in (*PRIMARY,*DERIVED):
        count=display_count(label)
        need(count==truths[label]['display_face_count'],'not_the_frozen_display_density/'+label)
        rows[label]={'displayed_faces':count,'all_faces':sum(len(m['faces']) for m in captures[label]['meshes'])}
        if label in PRIMARY:
            for role in [x['archived_name'] for x in baseline['role_mapping'] if x['archived_name']!=ancillary]:
                m,n=mesh_for('dense',role),mesh_for(label,role)
                need(m['vertices']==n['vertices'] and m['faces']==n['faces'],'base_shape_drift/'+role)
            m=mesh_for(label,ancillary)
            widths=[(min(col),max(col)) for col in zip(*m['vertices'])]
            need(widths==[(2.25,2.75),(.75,1.),(-1.5,-1.5)],'ancillary_support_box_differs')
            rows[label].update(ancillary_box=widths,ancillary_faces=len(m['faces']),
                              unchanged_occupied_ancillary_plane_z_m=-1.5, all_other_mesh_rows_exact=True)
        elif 'ancillary_target_source_row_interval' in truths[label]['derived_variant']:
            variant=truths[label]['derived_variant']
            original=mesh_for('dense',selected_role)
            altered=mesh_for(label,selected_role)
            need(original['vertices']==altered['vertices'][:len(original['vertices'])]
                 and original['faces']==altered['faces'][:len(original['faces'])],'original_selected_target_changed')
            far=mesh_for('dense',ancillary)
            start,end=variant['ancillary_target_source_row_interval']
            q=[c for f in altered['faces'][start:end] for c in (tuple(altered['vertices'][i]) for i in f)]
            p=[c for f in far['faces'] for c in (tuple(far['vertices'][i]) for i in f)]
            err=max(abs(a-b) for va,vb in zip(p,q,strict=True) for a,b in zip(va,vb,strict=True))
            need(err<=4e-7,'fused_ancillary_corners_outside_rounding')
            rows[label].update(ancillary_ownership_target=True,max_fused_ancillary_world_corner_delta_m=err,
                               original_target_source0_and_corners_exact=True,derived_variant=variant)
    outside=old.corner_sequence([mesh_for('dense_blocked','Front closure')])[0]
    item=mesh_for('dense_self_blocked',selected_role)
    start,end=truths['dense_self_blocked']['derived_variant']['blocker_target_source_row_interval']
    self_owned=[[item['vertices'][i] for i in face] for face in item['faces'][start:end]]
    need(outside==self_owned,'distinct_and_same_object_blocker_world_corners_not_exact')
    rows['dense_blocked'].update(exact_same_world_blocker_faces_in_self_control=True,distinct_blocker_triangles=12)
    rows['dense_self_blocked'].update(exact_same_world_blocker_faces_in_external_control=True,same_mesh_blocker_triangles=12)
    need({k:rows[k]['displayed_faces'] for k in PRIMARY}==dict(coarse=159,boundary512=512,boundary513=513,
                                                            dense=1181,hidden_dense=157),'disclosed_densities_changed')
    return rows

def author(root):
    import bpy
    from mathutils import Matrix
    pins, truths, models, preview = design(root)
    gate=read(root/'preflight/PRESAVE_BASELINE.json')
    need(gate['passed'] and pin(root/'preflight/presave_ready/CAPTURE.json')['sha256']==gate['capture_sha256'],
         'p05_baseline_did_not_reproduce_in_presave_product')
    begin=perf_counter_ns()
    # Read the exact original rail in this one preparation process. The
    # subsequent native test opens it as its own unmodified .blend as well.
    host=old.pinned_stock_host({'baseline_custody':pins['base_custody']})
    original_rail=Path(pins['rail_asset']['path'])
    bpy.ops.wm.open_mainfile(filepath=str(original_rail),load_ui=True,use_scripts=False)
    raw_rail=host.capture_scene()
    rail_source=old.current_source(bpy)
    need(contract.stock_order(raw_rail)==contract.stock_order(preview['RAIL']),'archived_rail_object_order_mismatch')
    for a,b in zip(raw_rail['meshes'],preview['RAIL']['meshes'],strict=True):
        need(a['vertices']==b['vertices'] and a['faces']==b['faces'],'archived_rail_world_topology_mismatch/'+a['name'])
    need(pin(original_rail)==pins['rail_asset'],'archived_rail_modified')
    rail_source.update(view_layer=bpy.context.view_layer.name,stock_order=contract.stock_order(raw_rail),
                       stock_normalized_geometry_sha256=contract.geometry_digest(raw_rail))
    truths['RAIL'].update(scene_name=rail_source['scene'],view_layer_name=rail_source['view_layer'])
    bpy.ops.wm.read_factory_settings(use_empty=True)
    initial=bpy.context.scene
    for label in SCOPES:
        t=truths[label]
        scene=initial if label=='EASY' else bpy.data.scenes.new(t['scene_name'])
        scene.name=t['scene_name']
        scene.view_layers[0].name=t['view_layer_name']
        scene.unit_settings.system='METRIC'
        scene.unit_settings.scale_length=1.
        scene.frame_set(1,subframe=0)
        bpy.context.window.scene=scene
        parent=None
        if t['anchored_local_basis']:
            parent=bpy.data.objects.new('Rigid Placement '+label,None)
            scene.collection.objects.link(parent)
        for row in models[label]:
            mesh=bpy.data.meshes.new(row['name']+' Mesh')
            mesh.from_pydata(row['local'],[],row['faces'])
            mesh.update()
            obj=bpy.data.objects.new(row['name'],mesh)
            scene.collection.objects.link(obj)
            obj.color=tuple(v/255 for v in row['color'])+(1.,)
            if parent is not None and row['matrix']!=identity():
                obj.parent=parent
                obj.matrix_parent_inverse=Matrix(row['matrix'])
            obj.hide_set(not row['visible'])
        bpy.context.view_layer.update()
    def collect():
        source, capture = {}, {}
        for k in SCOPES:
            bpy.context.window.scene=bpy.data.scenes[truths[k]['scene_name']]
            capture[k]=stock=host.capture_scene()
            need(contract.projection(stock)==contract.projection(preview[k]),'actual_stock_projection_changed/'+k)
            source[k]=old.current_source(bpy)
            source[k].update(view_layer=bpy.context.view_layer.name,stock_order=contract.stock_order(stock),
                            stock_normalized_geometry_sha256=contract.geometry_digest(stock))
        bpy.context.window.scene=bpy.data.scenes[truths['EASY']['scene_name']]
        return source,capture
    first,before=collect()
    fixture=root/'preflight/fixture'
    fixture.mkdir(exist_ok=False)
    main=fixture/'main.blend'
    bpy.context.preferences.filepaths.save_version=0
    need(bpy.ops.wm.save_as_mainfile(filepath=str(main),check_existing=False)=={'FINISHED'},'author_save')
    asset=pin(main)
    bpy.ops.wm.open_mainfile(filepath=str(main),load_ui=True,use_scripts=False)
    source,captures=collect()
    need(first==source and pin(main)==asset,'reopen_binary_or_source_changed')
    pair=pair_geometry(captures,truths)
    source={'RAIL':rail_source,**source}
    captures={'RAIL':raw_rail,**captures}
    stored=fixture/'stock_capture';stored.mkdir()
    indexed={}
    for k,row in captures.items():
        path=stored/(k+'.json')
        save(path,row)
        indexed[k]={'raw':pin(path),'stock_order':contract.stock_order(row),
                    'capture_geometry_sha256':contract.geometry_digest(row),'mesh_count':len(row['meshes']),
                    'triangle_count':sum(len(m['faces']) for m in row['meshes'])}
    save(fixture/'STOCK_CAPTURE_INDEX.json',{'scenarios':indexed,'default_scenario':'RAIL','archives':pins})
    save(fixture/'CURRENT_SOURCE.json',{'default_scenario':'RAIL','scenarios':source})
    save(fixture/'PAIR_GEOMETRY.json',pair)
    save(fixture/'TRUTH.json',{'asset_sha256':asset['sha256'],'cases':truths})
    save(fixture/'SCENE_LAYERS.json',{k:[truths[k]['scene_name'],truths[k]['view_layer_name']] for k in ('RAIL',*SCOPES)})
    facts={k:pin(fixture/v) for k,v in {'stock':'STOCK_CAPTURE_INDEX.json','source':'CURRENT_SOURCE.json',
                                       'truth':'TRUTH.json','pair':'PAIR_GEOMETRY.json','scopes':'SCENE_LAYERS.json'}.items()}
    save(fixture/'ASSET_BINDING.json',dict(builder=pin(__file__),builder_dependency=pin(PREV_BUILDER),plan=pinned(root/'review/PLAN.md',PLAN),
        asset=asset,ordinary_rail_asset=pins['rail_asset'],archives=pins,reopened_source_exact=True,save_count=1,rasters=0,model_consumers=0,
        blender=bpy.app.version_string,elapsed_ns=perf_counter_ns()-begin,**facts))
    print(json.dumps({'passed':True,'asset':asset,'mesh_triangles':{k:(v['mesh_count'],v['triangle_count']) for k,v in indexed.items()}}))

if __name__=='__main__':
    if '--model' in sys.argv:
        root=Path(sys.argv[sys.argv.index('--model')+1]).resolve(strict=True)
        pins,truth,_,preview=design(root)
        folder=root/'preflight/presave_ready'
        folder.mkdir(exist_ok=False)
        save(folder/'CAPTURE.json',{'default_scenario':'RAIL','scenarios':preview})
        save(folder/'TRUTH.json',{'cases':truth})
        save(folder/'PAIR_GEOMETRY.json',pair_geometry(preview,truth))
    else:
        root=Path(sys.argv[sys.argv.index('--')+1]).resolve(strict=True)
        need(root.name==BATCH,'wrong_batch_root')
        author(root)

