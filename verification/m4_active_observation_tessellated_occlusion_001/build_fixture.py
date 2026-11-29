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

PRIOR = 'M4-ACTIVE-OBSERVATION-DENSE-SCOPE-001'

BATCH = 'M4-ACTIVE-OBSERVATION-TESSELLATED-OCCLUSION-001'

PLAN = '23a2867a26275a5f2b5b19399c0ebab407068cf45566a6189474730fd742c6a6'

PRIMARY=('coarse','within','over','v04')
DERIVED=('hole_open','hole_filled','hidden_panel','closed_self')
SCOPES=('EASY',*PRIMARY,*DERIVED)
RAW={'coarse':'e7a77f864bd5feb206f7b94263768a90cbeadd61f62285f75b228c948dedb73e',
     'within':'0a651fb34eaa721b40b50b8da34ff65cb9c4d649bf8d204f4d36cae03fa10d4a',
     'over':'c053bd73013033adbd8ddd7eab99a1ab3ff9669e34aa4ea5b8281ec0541a88ec',
     'v04':'94c1f3dd1f61c3a1656ad6d1aafbfbc1dc5a58b246818c6c651677435ee1399e'}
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



def opening_board(case,fill):
    # All local cut and outer edges use dyadic coordinates. That makes
    # distinct tessellation rows exact on one native affine plane.
    y=(-5/16,-1/16,3/32,5/16)
    z=(-9/32,1/64,5/64,7/32)
    v=[]
    rows=[]
    points={}
    def vertex(i,j):
        key=(i,j)
        if key not in points:
            points[key]=len(v)
            v.append([case['front_edge'],i,j])
        return points[key]
    def mesh_tile(i,j):
        for a in range(8):
            for b in range(4):
                ys=[y[i]+(y[i+1]-y[i])*k/8 for k in (a,a+1)]
                zs=[z[j]+(z[j+1]-z[j])*k/4 for k in (b,b+1)]
                ll,lr,ur,ul=[vertex(ys[k],zs[l]) for k,l in ((0,0),(1,0),(1,1),(0,1))]
                rows.extend(([ll,lr,ur],[ll,ur,ul]))
    for i in range(3):
        for j in range(3):
            if (i,j)!=(1,1):
                mesh_tile(i,j)
    ring_count=len(rows)
    if fill:
        mesh_tile(1,1)
    return v,rows,{'ring_source_faces':ring_count,'fill_source_rows':[ring_count,len(rows)],
                   'outer_yz_m':[list(p) for p in zip(y[0::3],z[0::3])],
                   'hole_yz_m':[[y[1],z[1]],[y[2],z[2]]],'authored_front_x_m':case['front_edge']}


def scope_variant(case,capture,label):
    if label not in DERIVED:
        return
    R,o=case['rotation'],case['origin']
    exact=[row+[offset] for row,offset in zip(R,o,strict=True)]+[identity()[3]]
    target=next(m for m in capture['meshes'] if m['name']==case['target'])
    background=next(m for m in capture['meshes'] if m['name']=='Display 902')
    info={'base':'v04','selected_target_source0_preserved':True}
    if label=='hidden_panel':
        state=next(obj for obj in capture['display_snapshot']['objects'] if obj['host_id']==background['object_id'])
        state['visible_get']=False
        info['hidden_object']=background['name']
    else:
        local,faces,design=opening_board(case,fill=label!='hole_open')
        info.update(design,actual_blocker_sealed=label!='hole_open')
        plate={'name':'Perforated panel','object_id':'complementary_opening_control','vertices':dot_world(local,exact),'faces':faces}
        if label=='closed_self':
            vshift=len(target['vertices'])
            first=len(target['faces'])
            target['vertices'].extend(plate['vertices'])
            target['faces'].extend([[j+vshift for j in row] for row in plate['faces']])
            info['self_owned_board_target_source_rows']=[first,len(target['faces'])]
        else:
            capture['meshes'].append(plate)
            capture['display_snapshot']['objects'].append({'host_id':plate['object_id'],'visible_get':True})
    case['derived_variant']=info
    if info.get('actual_blocker_sealed'):
        case.update(closed=True,shape='closed_by_exact_front_board')


def design(root):

    prior = root.parent/PRIOR

    archive = prior/'review/admin/coplanar_comparison'

    visible_base=root.parent/'M4-NEAREST-FOCUS-CONNECTED-OCCLUDER-PATCH-001'

    pins = {k:pinned((archive if k!='v04' else archive.parent)/'holdout_inputs'/(k+'.json'),q) for k,q in RAW.items()}
    pins['v04_truth']=pinned(archive.parent/'TRUTH.json','b8f6c2663da5bb9e40990f0da2807d2c68cb1680639abb18314119f2cf32e200')

    pins['base_custody'] = pinned(prior/'preflight/INSTALL_CUSTODY.json','b7732474573f5e5ed943ac4f5060b98eebe586363765374db0867fc0055b8a5f')

    pins['prior_truth'] = pinned(archive/'TRUTH.json','9c44998658786e99ad4dff515cdddbdc8f413984c881f67f8c8d37107e69a93c')

    pins['prior_diagnostics'] = pinned(archive/'RESULT.json','f7c8f595333951848191ff57c7d4a422b15ad229a68f10ebe1b835acbe4e724e')

    pins['visible'] = pinned(visible_base/'preflight/fixture/stock_capture/VISIBLE.json','d58a80a802d1d46247d73fcb202b6477b25941a9ade153f6663ae24801551fc8')

    pins['visible_truth'] = pinned(visible_base/'preflight/fixture/TRUTH.json','78a395e0b484d4d2e2305a5d4031300a9066d83aa5dcecfa74bbdec93b2558b3')

    pins['rail_asset']=pinned(root.parent/'archive/he_m4_cross_scale_live_task_001/fixture/main.blend',RAIL_ASSET_SHA)

    pins['rail_prior']=pinned(root.parent/'archive/he_m4_rail_source_region_product_native_001/preflight/score_replay/slots/P1/CAPTURE_01.json',RAIL_PRIOR_SHA)

    pins['rail_truth']=pinned(root.parent/'archive/he_m4_rail_source_region_product_native_001/preflight/RAIL_TRUTH_VERIFIED.json',

                              '4e38ae0264600ba48b1c5e870609c4927e2301a82251912a3acafb78793b59f4')

    t = read(pins['prior_truth']['path'])
    t['v04']=read(pins['v04_truth']['path'])['v04']

    truths, models, preview = {}, {}, {}

    for index,label in enumerate(SCOPES,1):

        k = 'visible' if label=='EASY' else 'v04' if label in DERIVED else label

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

            matrix = actual if mesh['name']!='Display 902' else identity()

            if establish and mesh['name']!='Display 902':
                local=[[round(sum(rotation[r][c]*(point[r]-origin[r]) for r in range(3)),12)
                        for c in range(3)] for point in vertices]
                recovered=dot_world(local,baseline_matrix)
                inv_error=max(abs(a-b) for p,q in zip(recovered,vertices,strict=True) for a,b in zip(p,q,strict=True))
                need(inv_error<=2e-15,'old_local_rigid_rebuild/'+label+'/'+mesh['name'])
            else:
                local=vertices
            local=[[f32(v) for v in row] for row in local]
            world=dot_world(local,matrix)
            error=max(abs(a-b) for p,q in zip(world,vertices,strict=True) for a,b in zip(p,q,strict=True))
            need(error<=8e-8,'source_roundtrip_exceeds_bound/'+label+'/'+mesh['name'])
            if mesh['name']=='Display 902':
                need(world==vertices,'same_exact_panel_world_rows')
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
    def mesh(label,archived):
        r=next(x['current_name'] for x in truths[label]['role_mapping'] if x['archived_name']==archived)
        return next(x for x in captures[label]['meshes'] if x['name']==r)
    original_target=truths['v04']['role_map']['Component A']
    for label in (*PRIMARY,*DERIVED):
        cap=captures[label]
        visible={o['host_id']:o['visible_get'] for o in cap['display_snapshot']['objects']}
        depicted=sum(len(m['faces']) for m in cap['meshes'] if visible[m['object_id']])
        require=need
        require(depicted==truths[label]['display_face_count'],'not_the_frozen_visible_triangle_rows')
        panel=mesh(label,'Display 902')
        low=[min(c) for c in zip(*panel['vertices'])]
        high=[max(c) for c in zip(*panel['vertices'])]
        require(low==[2.75,.5,2.5] and high==[3.25,.75,2.5],'original_plate_bounds_changed')
        for role in ('Item 251','Item 368','Item 329','Item 212','Item 290','Item 407'):
            first=mesh('v04',role)
            other=mesh(label,role)
            require(first['vertices']==other['vertices'][:len(first['vertices'])]
                    and first['faces']==other['faces'][:len(first['faces'])],'unchanged_native_previous_source_rows')
        rows[label]={'displayed_faces':depicted,'all_faces':sum(len(m['faces']) for m in cap['meshes']),
                     'exact_ancillary_planar_bounds_world_m':[low,high],'ancillary_face_count':len(panel['faces']),
                     'ancillary_participates_in_display':visible[panel['object_id']],
                     'source0_and_all_original_body_rows_preserved':True}
    a,b=(mesh(label,'Perforated panel') for label in ('hole_open','hole_filled'))
    ring=truths['hole_open']['derived_variant']['ring_source_faces']
    require(len(a['faces'])==ring and a['vertices']==b['vertices'][:len(a['vertices'])] and a['faces']==b['faces'][:ring],
            'open_fill_original_ring_world_faces_changed')
    c=mesh('closed_self',original_target)
    start,end=truths['closed_self']['derived_variant']['self_owned_board_target_source_rows']
    corners=lambda m,f:[[[*m['vertices'][v]] for v in face] for face in f]
    require(corners(b,b['faces'])==corners(c,c['faces'][start:end]),'external_and_self_board_world_source_disagree')
    rows['hole_open']['opening_control']=truths['hole_open']['derived_variant']
    rows['hole_filled']['fill_control']=truths['hole_filled']['derived_variant']
    rows['closed_self']['ownership_control']=truths['closed_self']['derived_variant']
    rows['hole_filled']['same_exact_world_ring_as_open']=True
    rows['closed_self']['same_exact_world_plate_as_filled']=True
    require({k:rows[k]['ancillary_face_count'] for k in PRIMARY}==dict(coarse=2,within=375,over=376,v04=800),
            'primary_tessellation_faces_wrong')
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



