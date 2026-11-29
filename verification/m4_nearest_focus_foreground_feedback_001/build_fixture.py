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

BATCH = 'M4-NEAREST-FOCUS-FOREGROUND-FEEDBACK-001'
RET = 'M4-NEAREST-FOCUS-LOCALIZED-PROBES-001'
PLAN = 'b3bb2820da6eb64222d17e8237665c14ae134b58843a4af763838c4e4d03dbb3'
HOLDOUT_SHA = {
    's82':'30acdcf41a02340794da605b17aa96fc911d6d06c07132bdfa405b194f0a14c5',
    's83':'b945dc8e1cc892ea748cffebee6d0beb4010e8f6c9aa945a30f0bf883ef21d56',
    's84':'1f0009de8b458f8ff9ac31ec8028477fa1e79ad26573f87fd8374b43156c28de',
    's81':'70c31d2abd5df69c06568facecaf3ad982d74a998c58c2fc97c4ccb1b4c8bcd6',
}
CHANNELS = tuple(HOLDOUT_SHA)
PLACEMENT = (('s82','',[0,0,0]),('s83',' s83',[72,0,0]),('s84',' s84',[-32,0,0]),('s81',' s81',[0,36,0]))
CONTROL_SOURCE = '9daae144e7e65404eff572e3c878b7c2cdf0802c9be143a11926e046e1e08e00'
CONTROL_TRUTH = 'af57740e0802a9c7d73b210c9e7a387f1611b5c3092df75eaad93795fd0323b8'


def prior_lineage(threshold,paths):
    references={
        'prior_index':('holdout_inputs/INDEX.json','5358e9d218480c7b45e3d34dec5fd69ebb7f57e2be4d2d44fb1391157d30efdb'),
        'prior_truth':('TRUTH.json','b669eb4349ff5dd7eb6da73268a00147541a7c69e6917f6aba2ac52ae3679502'),
        'prior_baseline_B':('B_REVIEW.json','0f5836249ffd266ece4a60b1227b2239a9dafae50462dda0d98c132d88981038'),
        'prior_probe_verification_B':('B_PROBE_VERIFICATION.json','1b659e7aa20955c404e462d45ccef5c4f0bfb08e38d80c71db50b7775b8723dd'),
    }
    archive={}
    for name,(path,sha) in references.items():
        archive[name]=pin(threshold/path)
        require(archive[name]['sha256']==sha,'archived_threshold_evidence_drift/'+name)
    truth=read(threshold/'TRUTH.json')
    records={
        's82':('69fe8e4210c1850a23084e8be77530bd9cac6c6395a4898e907a6a0ed030c568','e1e4e65b6bfd3df5c88f2e0bb4545d8e6487f1bd84ea8bc18c260761278fc65c',16),
        's83':('a57cbca20128e363accb633c2b3f1500c6a712327a21ab269143e98dc68b44a0','5bb738d4288960d6cb6fd8dd277c8d18745238c29c6ee9976fc13c9f9676c5df',20),
        's84':('515d7a52ab5f6e7aa437c456cc48a2c5e779c2d162e2929b5dc6715daa4242dd','e399df703b7126b4e0b6502baf8c514b5eeeb743ee4470eb327419acd73de05b',18),
        's81':('0e10764185d80136b06ff3fe8a3999ed904a8762221c90e8594a8f5b39ebc7c0','4bd48e252269cf476e24880e89651055d26be2b72f5ac879f15664cf0972259a',15),
    }
    for name,(frame_sha,sample_sha,count) in records.items():
        folder=threshold/'holdout_runs/CAL'/name
        frame_record=folder/'FRAME.json'
        sample_record=folder/'SAMPLE.json'
        frame,sample=read(frame_record),read(sample_record)
        archive[name+'_prior_calibration']=pin(frame_record)
        archive[name+'_prior_calibration_sample']=pin(sample_record)
        require(archive[name+'_prior_calibration']['sha256']==frame_sha
                and archive[name+'_prior_calibration_sample']['sha256']==sample_sha
                and frame['pose']['target_to_eye_direction_rational']==read(paths[name])['clear_direction_world']
                and count==truth[name]['original_camera_pixel_count']==sample['selected_surface_pixels'],
                'archived_threshold_guide_or_mask_mismatch/'+name)
        for key,suffix in (('image','png'),('arrays','npz')):
            info=pin(Path(frame[key+'_path']))
            require(info['sha256']==frame[key+'_sha256'],'historical_threshold_array_changed/'+name)
            archive[name+'_prior_'+suffix]=info
    return archive,truth


def verified_panel_faces(rectangles):
    xs=sorted({-48,560,*(x for q in rectangles for x in (q[0],q[2]))})
    ys=sorted({-48,560,*(y for q in rectangles for y in (q[1],q[3]))})
    rows=[]
    for j,(top,bottom) in enumerate(zip(ys,ys[1:])):
        for i,(left,right) in enumerate(zip(xs,xs[1:])):
            if any(a<=left<right<=c and b<=top<bottom<=d for a,b,c,d in rectangles):
                continue
            a=j*len(xs)+i
            b,c,d=a+1,a+1+len(xs),a+len(xs)
            rows.extend([[a,b,c],[a,c,d]])
    return len(xs)*len(ys),rows


def construct(root):
    retained = root.parent/RET
    threshold=retained/'review/admin/threshold'
    paths={case:threshold/'holdout_inputs'/(case+'.json') for case in CHANNELS}
    archive = {case:pin(path) for case,path in paths.items()}
    require(all(archive[case]['sha256']==sha for case,sha in HOLDOUT_SHA.items()),'archived_inputs_changed')
    history,threshold_truth=prior_lineage(threshold,paths)
    archive.update(history)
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
                    ==(17,86,168)
                and source['arguments']==req('Piece','Reference',image=True),'wrong_original_case/'+label)
        display={row['host_id']:row['visible_get'] for row in capture['display_snapshot']['objects']}
        bases=['Piece','Reference','Shell','Panel']
        require([row['name'] for row in original]==bases
                and [display[row['object_id']] for row in original]==[True,False,True,True],
                'archived_actual_foreground_display_changed/'+label)
        source_panel=original[3]
        panel_vertices,faces=verified_panel_faces(threshold_truth[label]['rectangles_xy'])
        require(panel_vertices==len(source_panel['vertices']) and faces==source_panel['faces'],
                'forefront_tiled_hole_source_order_changed/'+label)
        names=[base+suffix for base in bases]
        for name,row in zip(names,original,strict=True):
            meshes[name]=aperture.bind_mesh(name,row['vertices'],row['faces'],display[row['object_id']],translation)
        target,reference,housing=names[:3]
        args=req(target,reference)
        requests.append({'label':label,'arguments':args})
        if label=='s82':
            requests.extend([{'label':'s82_WARM','arguments':args},
                             {'label':'s82_NO_IMAGE','arguments':req(target,reference,image=False)}])
        cases[label]={'target':target,'reference':reference,'housing':housing,'case':label,
                      'control':'visibility_threshold_control' if label=='s81' else 'partial_positive',
                      'translation_m':translation,'expected_source_triangle_indices':[0],
                      'reference_triangle_index':0,'distance_m':.25,'distance_exact_m':'1/4',
                      'direction_world_target_to_reference':[-row[2] for row in source['rotation']],
                      'source_capture_sha256':signature,'nominal_section_descriptors':source['sections'],
                      'source_origin':source['origin'],'source_rotation':source['rotation'],
                      'sealed_source':archive[label],'independent_nominal_direction':source['clear_direction_world'],
                      'archived_aperture_truth':threshold_truth[label],'screen':names[3]}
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
        require(len(height)==17 and all(b>a for a,b in zip(height,height[1:]))
                and {h for h in linear_heights if height[0]<h<height[-1]}==set(height[1:-1]),
                'actual_layer_order_or_internal_vertex_heights_changed')
        walls=wall_panels(points,faces,sections)
        source=[project(p) for p in source]
        per_level=[constraints(ring,source) for ring in rings]
        full=intersect_limits([a for a,_ in per_level])
        necessary=intersect_limits([b for _,b in per_level])
        windows,patch,allowed,fixed=partial_patch(rings,source,case,project)
        require(allowed==Fraction(49,1024) and any(a>=b for a,b in full),
                'closed_original_shell_partial_window_disagrees/'+label)
        branch='subthreshold_aperture' if label=='s81' else 'foreground_aperture'
        row=objects[case['screen']]
        panel=[local_frame(case,p) for p in row['evaluated']['vertices_world']]
        require(row['visible'] and all(p[2]==Fraction(1,1024) for p in panel),
                'panel_not_exactly_in_front_of_current_target')
        case['screen_source_triangles']=row['evaluated']['triangles']
        case['screen_corners_local_m_exact']=[[str(v) for v in p] for p in panel]
        case['screen_axial_gap_m_exact']='1/1024'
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
                        'source_class':branch,
                        'foreground_local_coordinates_exact':case['screen_corners_local_m_exact'],
                        'foreground_source_rows':case['screen_source_triangles'],
                        'foreground_axial_gap_m_exact':case['screen_axial_gap_m_exact'],
                        'axis_coordinates_after_native_storage':case['panel_native_storage_error']}
    return reports


def panel_storage(mesh):
    original=mesh['vertices_original']
    rounded=mesh['vertices_local_m']
    errors=[max(abs(a[i]-b[i]) for a,b in zip(original,rounded,strict=True)) for i in range(3)]
    require(errors[0]<1.2e-7 and errors[1]<1.2e-7 and errors[2]==0,'authored_panel_native_drift')
    def twice_area(p,q,r):
        a,b,c=([Fraction(x) for x in item] for item in (p,q,r))
        return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
    for tri in mesh['faces']:
        a=twice_area(*(original[v] for v in tri))
        b=twice_area(*(rounded[v] for v in tri))
        require(a*b>0,'panel_triangle_changed_winding_or_degenerated_in_native_storage')
    return {'max_axis_error_m':errors,'max_euclidean_error_m':max(sum((a-b)**2 for a,b in zip(p,q))**.5
                         for p,q in zip(original,rounded,strict=True)),
            'non_dyadic_panel_converts_to_binary32_once':True,'panel_winding_preserved':True}


def verify_saved(snapshot,meshes,cases):
    by_name={row['name']:row for row in snapshot['objects']}
    require(snapshot['scale_length']==1 and snapshot['frame']==1 and snapshot['subframe']==0
            and len(by_name)==len(snapshot['objects'])==len(meshes) and set(by_name)==set(meshes),
            'saved_scene_frame_units_membership_changed')
    panels={cases[key]['screen']:key for key in CHANNELS}
    for name,obj in by_name.items():
        actual=obj['evaluated']
        wanted=meshes[name]
        require(actual==obj['native'] and actual['vertices_local_m']==wanted['vertices_local_m']
                and actual['vertices_world']==aperture.shifted_world(wanted['vertices_local_m'],wanted['translation_m'])
                and actual['triangles']==wanted['faces'] and obj['visible']==wanted['visible'] and not obj['hidden_render']
                and [obj['matrix_world'][k][3] for k in range(3)]==wanted['translation_m'],
                'saved_pose_native_or_display_changed/'+name)
        if name in panels:
            result=panel_storage(wanted)
            case=cases[panels[name]]
            case['panel_native_storage_error']=result
            case['max_storage_rounding_euclidean_m']=result['max_euclidean_error_m']
        else:
            require(actual['vertices_local_m']==wanted['vertices_original'],
                    'dyadic_shell_or_other_source_has_unexpected_rounding/'+name)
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
    geometry=pre/'FOREGROUND_FEEDBACK_GEOMETRY.json'
    save(geometry,equivalence)
    save(pre/'CURRENT_SOURCE.json',reopened)
    save(pre/'TRUTH.json',{'asset_sha256':asset['sha256'],'default_view_directions':aperture.exact_direction_map(),'cases':cases})
    save(pre/'REQUESTS.json',requests)
    save(pre/'ASSET_BINDING.json',{'schema':'m4-nearest-focus-foreground-feedback-fixture-v1','asset':asset,'plan':plan,
        'builder':pin(Path(__file__)),'builder_dependency':pin(PREVIOUS),'source':pin(pre/'CURRENT_SOURCE.json'),
        'truth':pin(pre/'TRUTH.json'),'requests':pin(pre/'REQUESTS.json'),'holdout_archive':archive,
        'blender':bpy.app.version_string,'save_count':1,'rasters':0,'objects':len(meshes),
        'triangles':sum(len(row['faces']) for row in meshes.values()),'elapsed_ns':perf_counter_ns()-started,
        'reopened_source_exact':True,'foreground_feedback_geometry':pin(geometry)})
    print(json.dumps({'passed':True,'asset':asset,'ordered_requests':[row['label'] for row in requests],
                      'sections':{label:len(cases[label]['sections']) for label in CHANNELS}}))


if __name__=='__main__':
    main(Path(sys.argv[sys.argv.index('--')+1]).resolve(strict=True))
