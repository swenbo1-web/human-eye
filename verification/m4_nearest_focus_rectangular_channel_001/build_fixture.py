"""Save and reopen the three archived rectangular channel controls once."""
from collections import defaultdict
from fractions import Fraction
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import sys
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
PREVIOUS = HERE.parent/'m4_nearest_focus_straight_crease_001'/'build_fixture.py'
spec = importlib.util.spec_from_file_location('straight_crease_fixture_helpers',PREVIOUS)
prior = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prior)
aperture = prior.aperture
pin,save,require,read = prior.pin,prior.save,prior.require,prior.read
dot,sub,cross,edges = prior.dot,prior.sub,prior.cross,prior.edges
local_frame = prior.local_frame
math_prior = prior.math_prior

BATCH = 'M4-NEAREST-FOCUS-RECTANGULAR-CHANNEL-001'
RET = 'M4-NEAREST-FOCUS-STRAIGHT-CREASE-001'
PLAN = 'a3f13c5659bdb40b46b455b6fabd1a6a4a292dcfaac874a31ee0c69476fb89e5'
HOLDOUT_SHA = {
    'h13':'74c287b24acb91093c49d118739e712af2b6396807c354abec4e1f78e374528f',
    'v71':'4ac3eb10d5df33f9b7e7525ae0123ab478e5186ae8a588b114d1bb795d48b68b',
    'v72':'127444ca80e088076d24a6a4e487937ac72344addf562da54be984609448c190',
}
CHANNELS = tuple(HOLDOUT_SHA)
PLACEMENT = (('h13','',[-24,0,-24]),('v71',' v71',[0,0,0]),('v72',' v72',[24,0,24]))
CONTROL_SOURCE = '032dea839de7477a12fe906cf8b628fe2db40fb629f4f4431adf5b073b6bda12'
CONTROL_TRUTH = '8061f34f7220f2664b5956bad1b348c0b9e486cf5315606e0cc7c071f08bf848'


def prior_lineage(admin):
    references = {
        'h13_prior_B':('HOLDOUT_B.json','9c63c36e3aa50af05957304ddca2b8bac21ce26ecd072487d0a60a3df71dd5ee'),
        'v71_v72_prior_B':('critical_section/HOLDOUT_B.json','db02eb2ed5f7a5e34712f217327901c7cac444725c9fef0183b32aac5df3fd41'),
        'v71_v72_prior_geometry':('critical_section/GROUND_TRUTH.json','3f96ea4bd0f793b24b62b9c238fa887aed7e208b7803830e24b2587f143cc7bb'),
        'h13_prior_geometry':('CAMERA_CONES.json','9bbbb03509ca68366a21d0469e48ea1de005fb9518f4d06defc5f926f4a7da2b'),
    }
    result = {}
    for key,(path,sha) in references.items():
        info = pin(admin/path)
        require(info['sha256']==sha,'archived_case_evidence_changed/'+key)
        result[key] = info
    for name,folder,sha,pixels,guide in (
        ('h13','holdout_runs','361e0b45d2a99840b726834cb1364ad2882da6de033314caf0a0f9f78460aef0',34368,[1.53125,1.,-.8125]),
        ('v71','critical_section/holdout_runs','172d06a017663572853fd991cfc9fcbde9bc466d402c0fd786f69e3f6bc36cfa',33250,[1.53125,1.,-.8828125]),
    ):
        record = admin/folder/'CAL'/name/'CALIBRATION.json'
        result[name+'_prior_calibration']=pin(record)
        raw=read(record)
        frame=raw['frame']
        require(result[name+'_prior_calibration']['sha256']==sha and raw['sample']['selected_surface_pixels']==pixels
                and frame['pose']['target_to_eye_direction_rational']==guide,'historical_qualified_angle_changed/'+name)
        for key,field in (('image','png'),('arrays','npz')):
            resource=pin(Path(frame[key+'_path']))
            require(resource['sha256']==frame[key+'_sha256'],'historical_frame_resource_changed/'+name)
            result[name+'_prior_'+field]=resource
    return result


def construct(root):
    retained = root.parent/RET
    admin = retained/'review/admin'
    paths = {'h13':admin/'holdout_inputs/h13.json',
             **{case:admin/'critical_section/holdout_inputs'/(case+'.json') for case in ('v71','v72')}}
    archive = {case:pin(path) for case,path in paths.items()}
    require(all(archive[case]['sha256']==sha for case,sha in HOLDOUT_SHA.items()),'archived_inputs_changed')
    archive.update(prior_lineage(admin))
    control_source=retained/'preflight/fixture/CURRENT_SOURCE.json'
    control_truth=retained/'preflight/fixture/TRUTH.json'
    require(pin(control_source)['sha256']==CONTROL_SOURCE and pin(control_truth)['sha256']==CONTROL_TRUTH,'control_source_drift')
    archive.update(control_source=pin(control_source),control_truth=pin(control_truth))
    controls=read(control_truth)['cases']
    control_objects={row['name']:row for row in read(control_source)['objects']}
    req=aperture.mirror.request
    meshes,cases,requests={},{},[]
    reference_source=read(paths['h13'])['capture']['meshes'][:2]
    for label,suffix,translation in PLACEMENT:
        source=read(paths[label])
        capture=source['capture']
        original=capture['meshes']
        signature=sha256(aperture.canonical(original)).hexdigest()
        require(signature==capture['host_identity']['document_epoch'] and original[:2]==reference_source
                and len(source['sections'])==15 and len(original[2]['vertices'])==78 and len(original[2]['faces'])==152
                and source['arguments']==req('Piece','Reference',image=True),'wrong_original_case/'+label)
        display={row['host_id']:row['visible_get'] for row in capture['display_snapshot']['objects']}
        require([row['name'] for row in original]==['Piece','Reference','Shell']
                and [display[row['object_id']] for row in original]==[True,False,True],
                'archived_display_scope_drift/'+label)
        names=[base+suffix for base in ('Piece','Reference','Shell')]
        for name,row in zip(names,original,strict=True):
            meshes[name]=aperture.bind_mesh(name,row['vertices'],row['faces'],display[row['object_id']],translation)
        target,reference,housing=names
        args=req(target,reference)
        requests.append({'label':label,'arguments':args})
        if label=='h13':
            requests.extend([{'label':'h13_WARM','arguments':args},
                             {'label':'h13_NO_IMAGE','arguments':req(target,reference,image=False)}])
        cases[label]={'target':target,'reference':reference,'housing':housing,'case':label,
                      'control':'no_any_point_slope' if label=='v72' else 'positive_channel',
                      'translation_m':translation,'expected_source_triangle_indices':[0],
                      'reference_triangle_index':0,'distance_m':.25,'distance_exact_m':'1/4',
                      'direction_world_target_to_reference':[-row[2] for row in source['rotation']],
                      'source_capture_sha256':signature,'nominal_section_descriptors':source['sections'],
                      'source_origin':source['origin'],'source_rotation':source['rotation'],
                      'sealed_source':archive[label],'independent_nominal_direction':source['clear_direction_world']}
    for label in ('VISIBLE','SEALED'):
        entry=controls[label]
        for name in (entry['target'],entry['reference'],*entry['panels']):
            row=control_objects[name]
            geom=row['evaluated']
            require(geom==row['native'] and row['visible'],'retained_control_geometry_changed')
            meshes[name]=aperture.bind_mesh(name,geom['vertices_world'],geom['triangles'],True,[0,0,0])
        cases[label]=dict(entry,retained_truth=archive['control_truth'],retained_source=archive['control_source'])
        requests.append({'label':label,'arguments':req(entry['target'],entry['reference'])})
    return meshes,cases,requests,archive


def constraints(ring,source):
    level=ring[0][2]
    entire,possible=[],[]
    for i in (0,1):
        bounds=[p[i] for p in ring]
        target=[p[i] for p in source]
        entire.append(((min(bounds)-min(target))/level,(max(bounds)-max(target))/level))
        possible.append(((min(bounds)-max(target))/level,(max(bounds)-min(target))/level))
    return entire,possible


def intersect_limits(rows):
    return [(max(r[i][0] for r in rows),min(r[i][1] for r in rows)) for i in (0,1)]


def encoded_limits(intervals):
    return [[str(lo),str(hi)] for lo,hi in intervals]


def wall_panels(vertices,faces,sections):
    bands=[]
    for lower,upper in zip(sections,sections[1:]):
        a,b=(part['vertex_indices'] for part in (lower,upper))
        band=[]
        for i in range(4):
            j=(i+1)%4
            corners=[a[i],a[j],b[j],b[i]]
            rows=[k for k,tri in enumerate(faces) if set(tri).issubset(corners)]
            require(len(rows)==2 and set(faces[rows[0]])|set(faces[rows[1]])==set(corners),
                    'unexpected_source_faces_in_wall_panel')
            p,q,r,s=[vertices[k] for k in corners]
            normal=cross(sub(q,p),sub(r,p))
            require(any(normal) and dot(normal,sub(s,p))==0,'actual_four_sided_wall_panel_twisted')
            band.append({'corner_vertex_indices':corners,'source_triangle_indices':rows})
        bands.append(band)
    require(len(bands)==14 and len({row for band in bands for panel in band for row in panel['source_triangle_indices']})==112,
            'actual_wall_triangle_inventory_drift')
    return bands


def shell_proof(snapshot,cases):
    objects={item['name']:item for item in snapshot['objects']}
    reports={}
    for label in CHANNELS:
        case=cases[label]
        target,reference,shell=(objects[case[key]]['evaluated'] for key in ('target','reference','housing'))
        source=[local_frame(case,p) for p in math_prior.prove_gap(target,reference,case)]
        require(all(p[2]==0 for p in source),'nearest_source_face_not_at_axial_origin')
        vertices,faces=shell['vertices_world'],shell['triangles']
        points=[tuple(map(Fraction,p)) for p in vertices]
        case['housing_topology']=math_prior.prior.prior.shell_topology(vertices,faces)
        incident=defaultdict(list)
        for i,triangle in enumerate(faces):
            for a,b in edges(triangle):
                incident[tuple(sorted((a,b)))].append(i)
        sections,rings=[],[]
        for descriptor in case['nominal_section_descriptors']:
            corners,norm,offset,record=math_prior.bind_ring(case,descriptor,vertices,incident)
            ring=[local_frame(case,p) for p in corners]
            level=ring[0][2]
            require(level>0 and len(ring)==4 and all(p[2]==level for p in ring)
                    and all(dot(norm,p)==offset for p in corners)
                    and all(a[0]==b[0] or a[1]==b[1] for a,b in edges(ring)),
                    'actual_rim_is_not_an_axis_aligned_planar_quad')
            x,y,_=zip(*ring)
            require(min(x)<max(x) and min(y)<max(y)
                    and {q[:2] for q in ring}=={(u,v) for u in (min(x),max(x)) for v in (min(y),max(y))},
                    'actual_rim_is_not_strict_rectangle')
            record['depth_local_m_exact']=str(level)
            record['corners_local_m_exact']=[[str(v) for v in p] for p in ring]
            sections.append(record)
            rings.append(ring)
        height=[row[0][2] for row in rings]
        linear_heights={local_frame(case,p)[2] for p in points}
        require(len(height)==15 and all(b>a for a,b in zip(height,height[1:]))
                and {h for h in linear_heights if height[0]<h<height[-1]}==set(height[1:-1]),
                'actual_layer_order_or_internal_vertex_heights_changed')
        walls=wall_panels(points,faces,sections)
        per_level=[constraints(ring,source) for ring in rings]
        full=intersect_limits([a for a,_ in per_level])
        necessary=intersect_limits([b for _,b in per_level])
        guide=case['independent_nominal_direction']
        if guide is not None:
            projected=local_frame(case,guide,vector=True)
            require(all(lo<projected[i]/projected[2]<hi for i,(lo,hi) in enumerate(full)),
                    'old_guide_is_outside_current_complete_triangle_direction_cone')
        else:
            require(any(lo>hi for lo,hi in necessary),'negative_case_has_no_direction_contradiction')
        case.update(sections=sections,physical_rim_heights_m=list(map(float,height)),
                    raw_distinct_internal_height_levels_m=list(map(float,height[1:-1])),
                    rectangular_wall_source_triangles=walls,full_target_slope_local_exact=encoded_limits(full),
                    necessary_slope_for_any_target_point_local_exact=encoded_limits(necessary))
        case['no_mouth_to_mouth_ray_certificate']=None if guide is not None else {
             'axis':'local_x','necessary_lower':str(necessary[0][0]),'necessary_upper':str(necessary[0][1]),
             'separation_margin':str(necessary[0][0]-necessary[0][1])}
        reports[label]={'all_physical_layer_depths_m_exact':[str(x) for x in height],
                        'wall_panel_count':sum(len(b) for b in walls),'wall_face_count':112,
                        'full_target_slope_local_exact':encoded_limits(full),
                        'necessary_slope_for_any_target_point_local_exact':encoded_limits(necessary),
                        'all_source_constraints':[{'full':encoded_limits(a),'any':encoded_limits(b)} for a,b in per_level]}
    require(reports['v71']['full_target_slope_local_exact'][0]==['1389/1600','57/64']
            and reports['v72']['necessary_slope_for_any_target_point_local_exact'][0]==['843/800','61/64'],
            'critical_middle_aperture_proof_changed')
    for label in ('v71','v72'):
        changed=[i for i,(a,b) in enumerate(zip(cases['h13']['sections'],cases[label]['sections'],strict=True))
                 if a['corners_local_m_exact']!=b['corners_local_m_exact']]
        require(changed==[7],'more_than_prescribed_aperture_changed/'+label)
        reports[label]['changed_section_vs_h13']=changed[0]
    return reports


def verify_saved(snapshot,meshes,cases):
    by_name={row['name']:row for row in snapshot['objects']}
    require(snapshot['scale_length']==1 and snapshot['frame']==1 and snapshot['subframe']==0
            and len(by_name)==len(snapshot['objects'])==len(meshes) and set(by_name)==set(meshes),
            'saved_scene_frame_units_membership_changed')
    for name,object in by_name.items():
        actual=object['evaluated']
        wanted=meshes[name]
        require(actual==object['native'] and actual['vertices_local_m']==wanted['vertices_local_m']==wanted['vertices_original']
                and actual['vertices_world']==aperture.shifted_world(wanted['vertices_local_m'],wanted['translation_m'])
                and actual['triangles']==wanted['faces'] and object['visible']==wanted['visible'] and not object['hidden_render']
                and [object['matrix_world'][k][3] for k in range(3)]==wanted['translation_m'],
                'saved_source_native_or_display_changed/'+name)
    for label in CHANNELS:
        cases[label]['max_storage_rounding_euclidean_m']=0.0
    return shell_proof(snapshot,cases)


def main(root):
    plan=pin(root/'preflight/ADMIN_PLAN.md')
    require(root.name==BATCH and plan['sha256']==PLAN,'wrong_fixed_batch')
    started=perf_counter_ns()
    meshes,cases,requests,archive=construct(root)
    pre=root/'preflight/fixture'
    pre.mkdir(exist_ok=False)
    import bpy
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene=bpy.context.scene
    scene.unit_settings.system='METRIC'
    scene.unit_settings.scale_length=1
    scene.frame_set(1,subframe=0)
    for name,row in meshes.items():
        mesh=bpy.data.meshes.new(name+' Mesh')
        mesh.from_pydata(row['vertices_local_m'],[],row['faces'])
        mesh.update()
        obj=bpy.data.objects.new(name,mesh)
        obj.location=row['translation_m']
        scene.collection.objects.link(obj)
        obj.hide_set(not row['visible'])
    bpy.context.view_layer.update()
    before=aperture.capture_saved(bpy)
    verify_saved(before,meshes,cases)
    blend=pre/'main.blend'
    bpy.context.preferences.filepaths.save_version=0
    require(bpy.ops.wm.save_as_mainfile(filepath=str(blend),check_existing=False)=={'FINISHED'},'save_failed')
    asset=pin(blend)
    bpy.ops.wm.open_mainfile(filepath=str(blend),load_ui=False,use_scripts=False)
    reopened=aperture.capture_saved(bpy)
    require(before==reopened and pin(blend)==asset,'reopened_scene_changed')
    equivalence=verify_saved(reopened,meshes,cases)
    sealed=pre/'sealed_holdout'
    sealed.mkdir()
    for label,sha in HOLDOUT_SHA.items():
        file=sealed/(label+'.json')
        file.write_bytes(Path(archive[label]['path']).read_bytes())
        cases[label]['sealed_source_local_copy']=pin(file)
        require(pin(file)['sha256']==sha,'sealed_local_source_drift/'+label)
    geometry=pre/'RECTANGULAR_CHANNEL_EQUIVALENCE.json'
    save(geometry,equivalence)
    save(pre/'CURRENT_SOURCE.json',reopened)
    save(pre/'TRUTH.json',{'asset_sha256':asset['sha256'],'default_view_directions':aperture.exact_direction_map(),'cases':cases})
    save(pre/'REQUESTS.json',requests)
    save(pre/'ASSET_BINDING.json',{'schema':'m4-nearest-focus-rectangular-channel-fixture-v1','asset':asset,'plan':plan,
        'builder':pin(Path(__file__)),'builder_dependency':pin(PREVIOUS),'source':pin(pre/'CURRENT_SOURCE.json'),
        'truth':pin(pre/'TRUTH.json'),'requests':pin(pre/'REQUESTS.json'),'holdout_archive':archive,
        'blender':bpy.app.version_string,'save_count':1,'rasters':0,'objects':len(meshes),
        'triangles':sum(len(row['faces']) for row in meshes.values()),'elapsed_ns':perf_counter_ns()-started,
        'reopened_source_exact':True,'rectangular_channel_equivalence':pin(geometry)})
    print(json.dumps({'passed':True,'asset':asset,'ordered_requests':[row['label'] for row in requests],
                      'sections':{label:len(cases[label]['sections']) for label in CHANNELS}}))


if __name__=='__main__':
    main(Path(sys.argv[sys.argv.index('--')+1]).resolve(strict=True))
