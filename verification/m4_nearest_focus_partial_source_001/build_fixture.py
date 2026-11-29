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

BATCH = 'M4-NEAREST-FOCUS-PARTIAL-SOURCE-001'
RET = 'M4-NEAREST-FOCUS-RECTANGULAR-CHANNEL-001'
PLAN = '740677d9045fef908b0822da11be918fd859fda4bb3a87cba4112ef6e5897e40'
HOLDOUT_SHA = {
    'r17':'a24a1bb5e8969573deec3f30831716f6a77e80ef97a1deed1be558ba281aff2b',
    'r20':'43c6eaeab567f14b0e9e2400e75921057603720beb7b067eb745a09aab144d8a',
    'r18':'7751836ca75e69e0cdfff01d40be6700c55ca9723a93a19a5cdc3469ef35e30d',
    'r19':'97f99437e605dcf63ade54c5400828dbb5d57a7c679a9d99ec46522bfdd5ffd7',
}
CHANNELS = tuple(HOLDOUT_SHA)
PLACEMENT = (('r17','',[0,0,0]),('r20',' r20',[0,32,0]),
             ('r18',' r18',[-32,0,0]),('r19',' r19',[0,-32,0]))
POSITIVE = ('r17','r20')
CONTROL_SOURCE = '3e14808cf6b2825e140bc90d282bbe363bc0cdf7df76f4b4482ca48011e652e5'
CONTROL_TRUTH = '458c9ca44ef4645def3607bddb15f261991f8e8e3cfdab9978f3b47c821071ee'


def prior_lineage(admin):
    references = {
        'prior_product_B':('HOLDOUT_B.json','89a1eea3c771fabb813d90d5b026ce0497d5330b2156c3b369ba65fb63a5286c'),
        'prior_ray_windows':('EXACT_RAY_WINDOWS.json','e89895087287cd9a99616f886d2ecdf016ecd404a78022194f21cc4e91727f06'),
        'prior_mesh_only_rays':('MESH_ONLY_RAYS.json','db1c50a1a01fee1bb5f374a91a2912606a88a981ae0b670617093afe9cfc06a1'),
    }
    result = {}
    for key,(path,sha) in references.items():
        info = pin(admin/path)
        require(info['sha256']==sha,'archived_case_evidence_changed/'+key)
        result[key] = info
    history=read(admin/'HOLDOUT_B.json')
    require(all(history[label]['source_pixels']==[0,0] for label in CHANNELS),'archived_negative_baseline_changed')
    for name,sha,pixels in (
        ('r17','4e12c55ddbecf6f494c8bdece5c83db524629a81d3ab8e82831e4728a6ad5c6c',1174),
        ('r20','73b58ad552822157b9539be2b0968cff9c9ee9fee58729b29e5b98b7f074568d',1066),
    ):
        record=admin/'holdout_runs/CAL'/name/'CALIBRATION.json'
        result[name+'_prior_calibration']=pin(record)
        raw=read(record)
        frame=raw['frame']
        source=read(admin/'holdout_inputs'/(name+'.json'))
        require(result[name+'_prior_calibration']['sha256']==sha and raw['sample']['selected_surface_pixels']==pixels
                and frame['pose']['target_to_eye_direction_rational']==source['clear_direction_world'],
                'historical_qualified_angle_changed/'+name)
        for key,field in (('image','png'),('arrays','npz')):
            resource=pin(Path(frame[key+'_path']))
            require(resource['sha256']==frame[key+'_sha256'],'historical_frame_resource_changed/'+name)
            result[name+'_prior_'+field]=resource
    return result


def construct(root):
    retained = root.parent/RET
    admin = retained/'review/admin'
    paths={case:admin/'holdout_inputs'/(case+'.json') for case in CHANNELS}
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
    for label,suffix,translation in PLACEMENT:
        source=read(paths[label])
        capture=source['capture']
        original=capture['meshes']
        signature=sha256(aperture.canonical(original)).hexdigest()
        require(signature==capture['host_identity']['document_epoch']
                and (len(source['sections']),len(original[2]['vertices']),len(original[2]['faces']))
                    ==((17,86,168) if label=='r20' else (15,78,152))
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
        if label=='r17':
            requests.extend([{'label':'r17_WARM','arguments':args},
                             {'label':'r17_NO_IMAGE','arguments':req(target,reference,image=False)}])
        cases[label]={'target':target,'reference':reference,'housing':housing,'case':label,
                      'control':'partial_positive' if label in POSITIVE else 'negative_partial',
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
        require(len(height)==(17 if label=='r20' else 15) and all(b>a for a,b in zip(height,height[1:]))
                and {h for h in linear_heights if height[0]<h<height[-1]}==set(height[1:-1]),
                'actual_layer_order_or_internal_vertex_heights_changed')
        walls=wall_panels(points,faces,sections)
        source=[project(p) for p in source]
        per_level=[constraints(ring,source) for ring in rings]
        full=intersect_limits([a for a,_ in per_level])
        necessary=intersect_limits([b for _,b in per_level])
        windows,patch,allowed,fixed=partial_patch(rings,source,case,project)
        expected={'r17':Fraction(1,8),'r20':Fraction(2209,24576),'r18':0,'r19':0}
        require(allowed==expected[label] and any(a>=b for a,b in full),
                'as_built_source_patch_area_disagrees/'+label)
        if label=='r18':
            require(all(window is not None and window[0]<window[1] for window in windows),
                    'incompatible_source_case_lost_individual_slope_windows')
        if label=='r19':
            require(any(window is None for window in windows),'closed_axis_case_has_individual_slope_window')
        branch={'r17':'partial_face','r20':'partial_face','r18':'disjoint_source_rectangle_and_triangle',
                'r19':'closed_individual_axis'}[label]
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
                        'actual_qualified_direction_source_area_fraction':None if fixed is None else str(fixed),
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
    geometry=pre/'PARTIAL_SOURCE_GEOMETRY.json'
    save(geometry,equivalence)
    save(pre/'CURRENT_SOURCE.json',reopened)
    save(pre/'TRUTH.json',{'asset_sha256':asset['sha256'],'default_view_directions':aperture.exact_direction_map(),'cases':cases})
    save(pre/'REQUESTS.json',requests)
    save(pre/'ASSET_BINDING.json',{'schema':'m4-nearest-focus-partial-source-fixture-v1','asset':asset,'plan':plan,
        'builder':pin(Path(__file__)),'builder_dependency':pin(PREVIOUS),'source':pin(pre/'CURRENT_SOURCE.json'),
        'truth':pin(pre/'TRUTH.json'),'requests':pin(pre/'REQUESTS.json'),'holdout_archive':archive,
        'blender':bpy.app.version_string,'save_count':1,'rasters':0,'objects':len(meshes),
        'triangles':sum(len(row['faces']) for row in meshes.values()),'elapsed_ns':perf_counter_ns()-started,
        'reopened_source_exact':True,'partial_source_geometry':pin(geometry)})
    print(json.dumps({'passed':True,'asset':asset,'ordered_requests':[row['label'] for row in requests],
                      'sections':{label:len(cases[label]['sections']) for label in CHANNELS}}))


if __name__=='__main__':
    main(Path(sys.argv[sys.argv.index('--')+1]).resolve(strict=True))
