"""Replay stock reopened captures over the real connector for zero-Blender qualification."""
from copy import deepcopy
import contextlib
from pathlib import Path
import json
import os
import socket
import sys
import time

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import capture_contract as source
import owned_blender_peer as peer


def main(folder, spec_path):
    spec=source.read(spec_path)
    inst=source.read(spec['installation']['path'])
    site=Path(inst['installation']['path']).resolve(strict=True)
    sys.path.insert(0,str(site))
    from human_eye_plugin.blender_mcp_host import BlenderMCPHost, RPC_PREFIX
    from human_eye_plugin.blender_host import _bounds_midpoint, _digest
    index=source.read(spec['stock_file']['path'])['scenarios']
    cases={k:source.read(x['raw']['path']) for k,x in index.items()}
    control=folder/'control'; control.mkdir()
    wire=folder/'host_wire'; wire.mkdir()

    def directory(capture):
        rows=[]
        for m in capture['meshes']:
            vertices=list(zip(*m['vertices']))
            low=[min(values) for values in vertices]
            high=[max(values) for values in vertices]
            rows.append(dict(object_id=m['object_id'],name=m['name'],bbox_min=low,bbox_max=high,
                             center=[_bounds_midpoint(a,b) for a,b in zip(low,high)]))
        ident=deepcopy(capture['host_identity'])
        ident['capture_scope']='scene_directory'
        host_sha=next(row['sha256'] for row in inst['source_manifest'] if row['path']=='human_eye_plugin/blender_host.py')
        packet=dict(schema='human-eye-directory-v1',result_kind='scene_directory',status='complete',unit='m',
            coordinate_frame='world',objects=rows,coverage=dict(status='complete',mesh_objects=len(rows),
            measured_objects=len(rows)),binding=dict(host_source_sha256=host_sha,host_identity=ident,
            frame=1,subframe=0.,scale_length=1.),execution_authority=False)
        digest=source.digest(packet)
        return dict(packet,directory_sha256=digest,capture_state=None,cache_hit=False)

    def selected_task(capture, selectors):
        # This is an offline host projection from admitted full stock rows.
        # Geometry, names, original object instances and order stay unchanged.
        ordered=capture['meshes']
        field=lambda selector: 'object_id' if 'id' in selector else 'name'
        bindings=[]
        for selector in selectors:
            matches=[m for m in ordered if m[field(selector)]==next(iter(selector.values()))]
            source.require(len(matches)==1,'replay_selected_task_operand_not_unique')
            bindings.append({k:matches[0][k] for k in ('object_id','name')})
        ids={row['object_id'] for row in bindings}
        selection=dict(selectors=selectors,bindings=bindings,pair_reason=None,candidate_count=len(ordered))
        if len(bindings)==2 and len(ids)==1:
            selection['pair_reason']='pair_selectors_resolve_to_same_object'
        identity=deepcopy(capture['host_identity'])
        identity.update(capture_scope='selected_objects',
                        object_instances={k:v for k,v in identity['object_instances'].items() if k in ids})
        scene=dict(unit=capture['unit'],coordinate_frame=capture['coordinate_frame'],source=capture['source'],
                   meshes=[deepcopy(m) for m in ordered if m['object_id'] in ids],
                   capture_scope='selected_objects',task_selection=selection,host_identity=identity)
        scene['revision']='blender:'+_digest(dict(scene=scene,scale_length=1.0))
        return scene

    scenario='RAIL'
    template=BlenderMCPHost(site,port=1)
    with socket.socket() as listener:
        listener.bind(('127.0.0.1',0))
        listener.listen(2)
        listener.settimeout(.05)
        source.save(folder/'HOST_READY.json',{'pid':os.getpid(),'port':listener.getsockname()[1],'asset':spec['asset'],
                    'initial_scope':scenario,'read_only_replay':True,'rail_asset':spec['rail_asset']})
        events=[]
        controls=[]
        close=False
        try:
            end=time.perf_counter_ns()+spec['host_budget_ns']
            while time.perf_counter_ns()<end:
                idx=len(controls)+1
                in_path=control/f'{idx:03d}_TX.json'
                if in_path.is_file():
                    req=source.read(in_path)
                    before=scenario
                    if req['operation']=='fresh_connector':
                        template=BlenderMCPHost(site,port=1)
                    elif req['operation'] in {'switch','finish'}:
                        scenario=req['scope']
                        source.require(scenario in cases,'unregistered_replay_scope')
                    else:
                        raise ValueError('unregistered_replay_transition')
                    c={'operation':req['operation'],'before':before,'after':scenario,'replay':True}
                    source.save(control/f'{idx:03d}_RX.json',c)
                    controls.append(c)
                    if req['operation']=='finish':
                        close=True
                        break
                try:
                    connection,_=listener.accept()
                except socket.timeout:
                    continue
                with connection:
                    connection.settimeout(20)
                    folder_trace=wire/f'{len(events)+1:03d}'
                    folder_trace.mkdir()
                    raw, code=peer.capture_request(connection)
                    (folder_trace/'TX.bin').write_bytes(raw)
                    quest=peer.exact_stock_request(code,template)
                    capture=cases[scenario]
                    op=quest['command']
                    error=None
                    if op in {'capture','capture_active_observation'}:
                        result=deepcopy(capture)
                    elif op=='capture_task':
                        result=selected_task(capture,quest['params']['selectors'])
                    elif op=='capture_directory':
                        result=directory(capture)
                    elif op=='capture_nearest_candidates':
                        error={'type':'BlenderHostError','message':'exact_native_specialized_capture_requires_live_Blender',
                               'mutation_uncertain':False}
                    elif op=='native_observation_capabilities':
                        result={'supported':False}
                    else:
                        raise ValueError('missing_current_read_replay/'+op)
                    envelope={'protocol_version':'1.0','id':quest['id']}
                    envelope.update({'error':error} if error else {'result':result})
                    message=RPC_PREFIX+peer.compact(envelope).decode()+'\n'
                    data=peer.compact({'status':'success','result':{'executed':True,'result':message}})
                    (folder_trace/'RX.bin').write_bytes(data)
                    connection.sendall(data)
                    if not error:
                        template._resident_ready=True
                        if op in peer.DELTA:
                            template._scene_decoder.apply(result)
                    events.append({'scenario':scenario,'command':op,'tx':source.pin(folder_trace/'TX.bin'),
                                   'rx':source.pin(folder_trace/'RX.bin'),'replay':True})
        finally:
            source.save(folder/'HOST_CLOSED.json',{'read_only_replay':True,'closure_requested':close,'scenario':scenario,
                'raw_host_geometry_unchanged':close and scenario=='RAIL','events':events,'controls':controls})


if __name__=='__main__':
    main(Path(sys.argv[1]).resolve(strict=True),Path(sys.argv[2]).resolve(strict=True))

