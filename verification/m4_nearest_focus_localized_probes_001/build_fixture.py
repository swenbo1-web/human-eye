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

BATCH = 'M4-NEAREST-FOCUS-LOCALIZED-PROBES-001'
RET = 'M4-NEAREST-FOCUS-PARTIAL-SOURCE-001'
PLAN = 'b7af401719a3f6ef2c865e0f1d1c4f121df81ce3194a5ecbf19515bc784bb674'
HOLDOUT_SHA = {
    'p33':'3cb27e25533c114ae926ab78a3db861524893a7f87890ee2ed3221b02be09963',
    'p34':'50227e37a5e254c58c175c140d306627fe58395dc9c99da3a49ecedbba4a9961',
    'p37':'3b79d7980477cb2e21d3fb15c80ac5c86343c0f995e38dd096d8edaf3799fdfe',
    'CENTER_STRIP':'267c47f9497e863c7b0c6ab9dfeb80cc70fc835219d8581d0d19429391ed2e09',
    'OPAQUE':'c9e82d5692f05f161edbc19d3fc86872db0c6b7f12a84d94609ca79bf71b87f0',
}
CHANNELS = tuple(HOLDOUT_SHA)
PLACEMENT = (('p33','',[0,0,0]),('p34',' p34',[32,32,0]),('p37',' p37',[-32,-24,0]),
             ('CENTER_STRIP',' Center Strip',[32,-32,0]),('OPAQUE',' Opaque',[64,0,32]))
POSITIVE = ('p33','p34','CENTER_STRIP')
SCREENS={'CENTER_STRIP':'visible_narrow_strip','OPAQUE':'visible_screen'}
STATIONS={'p33':16,'p34':19,'p37':17,'CENTER_STRIP':19,'OPAQUE':19}
CONTROL_SOURCE = '8ea17a57b12def2ce5155a0bc96c63167bda53e4d874a88ca6db3032b07ca9e3'
CONTROL_TRUTH = '73be81f26a0e0fea090b3ebe897347e060c6720f61c405e663b3ec971b2d490c'


def prior_lineage(admin,paths):
    references={
        'prior_bn':'B_HOLDOUT.json',
        'prior_exact':'EXACT_WINDOWS.json',
        'prior_probes':'BOUNDED_PATCH_PROBES.json',
        'prior_same_count':'SAME_COUNT_LOCALIZED_GRID.json',
    }
    digests=('8e1de2ec94873adc0d9a4deb82e735c49777a3f174be0f97a88249b454a64e22',
             'e16c79940631b4be5e6d138f59d09254c9b462fa711f1e09edcb4099ee7d9049',
             '7ec75cbd394bc9de7c891417630878f34e1d7976c9388817d6c0152919d92975',
             '0d5c0fdb4fc66864fff4aceae74eba9b67b8a9c73ea850175f640fb7a994fded')
    result={}
    for (key,path),sha in zip(references.items(),digests,strict=True):
        info=pin(admin/path)
        require(info['sha256']==sha,'archived_case_evidence_changed/'+key)
        result[key]=info
    prior_pixels=read(admin/'BOUNDED_PATCH_PROBES.json')
    pose_pins={
        'p33':'cb80a32d52fb9df0b1192dd2468b8c62280f114ddd0f6603935469a30b712f70',
        'p34':'d33cb916f6ca697fd098a3d5501f9e110dcda5ed2fca9e51f928d9496212efc6',
        'p37':'cd1102d55c191894585fea26f83b555b78414451e19179fb170e103e2861d5f1',
        'CENTER_STRIP':'47563e1083682bae6ccc76afec7d52f7ebb30c18d7645527d95a2c2a8538f1f5',
        'OPAQUE':'63f9f7a6a01af82859c03917212bbd678de8f4a42e73864eef8d4c1f081b6f47',
    }
    for name in CHANNELS:
        key=SCREENS.get(name,name)
        folder=admin/('single_ray_controls' if name in SCREENS else 'calibration')/key
        record=folder/'FRAME.json'
        result[name+'_prior_calibration']=pin(record)
        frame=read(record)
        reported=prior_pixels[key]['image_source_pixels']
        require(result[name+'_prior_calibration']['sha256']==pose_pins[name]
                and frame['pose']['target_to_eye_direction_rational']==read(paths[name])['clear_direction_world']
                and reported=={'p33':30,'p34':869,'p37':3,'CENTER_STRIP':784,'OPAQUE':0}[name],
                'historical_qualified_angle_or_owners_changed/'+name)
        for store,local in (('image','png'),('arrays','npz')):
            resource=pin(Path(frame[store+'_path']))
            require(resource['sha256']==frame[store+'_sha256'],'historical_frame_resource_changed/'+name)
            result[name+'_prior_'+local]=resource
    return result


def construct(root):
    retained = root.parent/RET
    admin = retained/'review/admin'
    paths={case:admin/'holdout_inputs'/(case+'.json') for case in CHANNELS}
    paths.update({case:admin/'single_ray_controls'/folder/'INPUT.json' for case,folder in SCREENS.items()})
    archive = {case:pin(path) for case,path in paths.items()}
    require(all(archive[case]['sha256']==sha for case,sha in HOLDOUT_SHA.items()),'archived_inputs_changed')
    archive.update(prior_lineage(admin,paths))
    control_source=retained/'preflight/fixture/CURRENT_SOURCE.json'
    control_truth=retained/'preflight/fixture/TRUTH.json'
    require(pin(control_source)['sha256']==CONTROL_SOURCE and pin(control_truth)['sha256']==CONTROL_TRUTH,'control_source_drift')
    archive.update(control_source=pin(control_source),control_truth=pin(control_truth))
    controls=read(control_truth)['cases']
    control_objects={row['name']:row for row in read(control_source)['objects']}
    req=aperture.mirror.request
    meshes,cases,requests={},{},[]
    for label,suffix,translation in PLACEMENT:
        source=read(paths[label])
        capture=source['capture']
        original=capture['meshes']
        signature=sha256(aperture.canonical(original)).hexdigest()
        require(signature==capture['host_identity']['document_epoch']
                and (len(source['sections']),len(original[2]['vertices']),len(original[2]['faces']))
                    ==(STATIONS[label],4*STATIONS[label]+18,8*STATIONS[label]+32)
                and source['arguments']==req('Piece','Reference',image=True),'wrong_original_case/'+label)
        display={row['host_id']:row['visible_get'] for row in capture['display_snapshot']['objects']}
        bases=['Piece','Reference','Shell']+(['Screen'] if label in SCREENS else [])
        visible=[True,False]+[True]*(len(bases)-2)
        require([row['name'] for row in original]==bases
                and [display[row['object_id']] for row in original]==visible,'archived_display_scope_drift/'+label)
        if label in SCREENS:
            counterpart=read(paths['p34'])['capture']['meshes']
            require(original[:3]==counterpart and len(original[3]['vertices'])==4 and len(original[3]['faces'])==2,
                    'screen_control_does_not_retain_original_p34_shell')
        names=[base+suffix for base in bases]
        for name,row in zip(names,original,strict=True):
            meshes[name]=aperture.bind_mesh(name,row['vertices'],row['faces'],display[row['object_id']],translation)
        target,reference,housing=names[:3]
        args=req(target,reference)
        requests.append({'label':label,'arguments':args})
        if label=='p33':
            requests.extend([{'label':'p33_WARM','arguments':args},
                             {'label':'p33_NO_IMAGE','arguments':req(target,reference,image=False)}])
        cases[label]={'target':target,'reference':reference,'housing':housing,'case':label,
                      'control':'partial_positive' if label in POSITIVE else 'visibility_threshold_control',
                      'translation_m':translation,'expected_source_triangle_indices':[0],
                      'reference_triangle_index':0,'distance_m':.25,'distance_exact_m':'1/4',
                      'direction_world_target_to_reference':[-row[2] for row in source['rotation']],
                      'source_capture_sha256':signature,'nominal_section_descriptors':source['sections'],
                      'source_origin':source['origin'],'source_rotation':source['rotation'],
                      'sealed_source':archive[label],'independent_nominal_direction':source['clear_direction_world']}
        if label in SCREENS:
            cases[label]['screen']=names[3]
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
    require(len(bands)==len(sections)-1
            and len({row for band in bands for panel in band for row in panel['source_triangle_indices']})==8*len(bands),
            'actual_wall_triangle_inventory_drift')
    return bands


def clip(polygon,a,b,c):
    if not polygon:
        return []
    result=[]
    left=polygon[-1]
    residual=c-a*left[0]-b*left[1]
    for right in polygon:
        next_residual=c-a*right[0]-b*right[1]
        if (residual<0)!=(next_residual<0):
            t=residual/(residual-next_residual)
            result.append(tuple(p+t*(q-p) for p,q in zip(left,right,strict=True)))
        if next_residual>=0:
            result.append(right)
        left,residual=right,next_residual
    return list(dict.fromkeys(result))


def allowable_source_interval(rings,axis,source):
    start,end=min(p[axis] for p in source),max(p[axis] for p in source)
    z=rings[0][0][2]
    d0=(min(p[axis] for p in rings[0])-end)/z
    d1=(max(p[axis] for p in rings[0])-start)/z
    polygon=[(start,d0),(end,d0),(end,d1),(start,d1)]
    for ring in rings:
        z=ring[0][2]
        low,high=min(p[axis] for p in ring),max(p[axis] for p in ring)
        polygon=clip(clip(polygon,1,z,high),-1,-z,-low)
    return (min(p[0] for p in polygon),max(p[0] for p in polygon)) if polygon else None


def twice_area(polygon):
    return abs(sum(a[0]*b[1]-a[1]*b[0] for a,b in edges(polygon))) if polygon else 0


def partial_patch(rings,source,case,project):
    full_face=[p[:2] for p in source]
    patch=full_face
    windows=[allowable_source_interval(rings,axis,source) for axis in (0,1)]
    for axis,span in enumerate(windows):
        if span is None:
            patch=[]
            break
        lo,hi=span
        a,b=int(axis==0),int(axis==1)
        patch=clip(clip(patch,a,b,hi),-a,-b,-lo)
    area=twice_area(full_face)
    allowed=Fraction(twice_area(patch),area)
    fixed_guide=case['independent_nominal_direction']
    fixed=None
    if fixed_guide is not None:
        ray=project(local_frame(case,fixed_guide,vector=True))
        require(ray[2]>0,'archived_calibration_ray_points_behind_source')
        local_ray=[v/ray[2] for v in ray]
        accepted=full_face
        for ring in rings:
            for axis in (0,1):
                a,b=int(axis==0),int(axis==1)
                z=ring[0][2]
                lo,hi=min(p[axis] for p in ring),max(p[axis] for p in ring)
                accepted=clip(clip(accepted,a,b,hi-z*local_ray[axis]),-a,-b,z*local_ray[axis]-lo)
        fixed=Fraction(twice_area(accepted),area)
        require(0<fixed<=allowed<1,'calibration_view_does_not_hit_actual_positive_partial_area')
    return windows,patch,allowed,fixed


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
        project=None
        basis=[]
        for descriptor in case['nominal_section_descriptors']:
            corners,norm,offset,record=math_prior.bind_ring(case,descriptor,vertices,incident)
            local_ring=[local_frame(case,p) for p in corners]
            if project is None:
                basis=[sub(local_ring[i][:2],local_ring[0][:2]) for i in (1,3)]
                require(all(any(axis) for axis in basis) and dot(*basis)==0,
                        'actual_near_rim_transverse_axes_are_not_orthogonal')
                def project(point):
                    return (*[dot(axis,point[:2]) for axis in basis],point[2])
            ring=[project(p) for p in local_ring]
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
            record['corners_local_m_exact']=[[str(v) for v in p] for p in local_ring]
            sections.append(record)
            rings.append(ring)
        height=[row[0][2] for row in rings]
        linear_heights={local_frame(case,p)[2] for p in points}
        require(len(height)==STATIONS[label] and all(b>a for a,b in zip(height,height[1:]))
                and {h for h in linear_heights if height[0]<h<height[-1]}==set(height[1:-1]),
                'actual_layer_order_or_internal_vertex_heights_changed')
        walls=wall_panels(points,faces,sections)
        source=[project(p) for p in source]
        per_level=[constraints(ring,source) for ring in rings]
        full=intersect_limits([a for a,_ in per_level])
        necessary=intersect_limits([b for _,b in per_level])
        windows,patch,allowed,fixed=partial_patch(rings,source,case,project)
        expected={'p33':Fraction(1,128),'p34':Fraction(1,16),'p37':Fraction(1,2048),
                  'CENTER_STRIP':Fraction(1,16),'OPAQUE':Fraction(1,16)}
        require(allowed==expected[label] and any(a>=b for a,b in full),
                'as_built_source_patch_area_disagrees/'+label)
        branch={'p33':'partial_face','p34':'partial_face','p37':'small_partial_face',
                'CENTER_STRIP':'visible_center_strip','OPAQUE':'visible_opaque_screen'}[label]
        if label in SCREENS:
            row=objects[case['screen']]
            screen=[local_frame(case,p) for p in row['evaluated']['vertices_world']]
            require(row['visible'] and len({p[2] for p in screen})==1 and screen[0][2]==height[0],
                    'obstruction_not_current_visible_at_first_mouth')
            case['screen_source_triangles']=row['evaluated']['triangles']
            case['screen_corners_local_m_exact']=[[str(v) for v in p] for p in screen]
        case.update(sections=sections,physical_rim_heights_m=list(map(float,height)),
                    raw_distinct_internal_height_levels_m=list(map(float,height[1:-1])),
                    rectangular_wall_source_triangles=walls,full_target_slope_local_exact=encoded_limits(full),
                    necessary_slope_for_any_target_point_local_exact=encoded_limits(necessary),
                    partial_source_class=branch)
        reports[label]={'all_physical_layer_depths_m_exact':[str(x) for x in height],
                        'wall_panel_count':sum(len(b) for b in walls),'wall_face_count':8*len(walls),
                        'transverse_covectors_local_exact':[[str(v) for v in row] for row in basis],
                        'full_target_slope_local_exact':encoded_limits(full),
                        'necessary_slope_for_any_target_point_local_exact':encoded_limits(necessary),
                        'local_projected_source_intervals':[None if w is None else [str(x) for x in w] for w in windows],
                        'possible_source_patch_exact':[[str(v) for v in p] for p in patch],
                        'feasible_source_area_fraction':str(allowed),
                        'qualified_direction_source_area_fraction_before_outer_screen':None if fixed is None else str(fixed),
                        'source_class':branch}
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
    geometry=pre/'LOCALIZED_PROBE_GEOMETRY.json'
    save(geometry,equivalence)
    save(pre/'CURRENT_SOURCE.json',reopened)
    save(pre/'TRUTH.json',{'asset_sha256':asset['sha256'],'default_view_directions':aperture.exact_direction_map(),'cases':cases})
    save(pre/'REQUESTS.json',requests)
    save(pre/'ASSET_BINDING.json',{'schema':'m4-nearest-focus-localized-probes-fixture-v1','asset':asset,'plan':plan,
        'builder':pin(Path(__file__)),'builder_dependency':pin(PREVIOUS),'source':pin(pre/'CURRENT_SOURCE.json'),
        'truth':pin(pre/'TRUTH.json'),'requests':pin(pre/'REQUESTS.json'),'holdout_archive':archive,
        'blender':bpy.app.version_string,'save_count':1,'rasters':0,'objects':len(meshes),
        'triangles':sum(len(row['faces']) for row in meshes.values()),'elapsed_ns':perf_counter_ns()-started,
        'reopened_source_exact':True,'localized_probe_geometry':pin(geometry)})
    print(json.dumps({'passed':True,'asset':asset,'ordered_requests':[row['label'] for row in requests],
                      'sections':{label:len(cases[label]['sections']) for label in CHANNELS}}))


if __name__=='__main__':
    main(Path(sys.argv[sys.argv.index('--')+1]).resolve(strict=True))
