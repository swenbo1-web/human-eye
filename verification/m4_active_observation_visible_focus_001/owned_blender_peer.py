"""Own a loopback BlenderMCP peer for a frozen asset with read-only stock commands."""
import ast
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import re
import socket
import sys
import time

# Source setup never changes Blender's global addon configuration.
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import capture_contract as source

READS={'capture','capture_directory','capture_active_observation','capture_evidence',
       'capture_task','native_observation_capabilities','capture_nearest_candidates'}
DELTA={'capture','capture_active_observation','capture_task','capture_nearest_candidates'}
MAX_REQUEST=1024*1024
MAX_RESPONSE=64*1024*1024


def exact_stock_request(code, template):
    tree=ast.parse(code)
    rows=[n for n in tree.body if isinstance(n,ast.Assign)
          and len(n.targets)==1 and isinstance(n.targets[0],ast.Name)
          and n.targets[0].id=='_request']
    source.require(len(rows)==1 and isinstance(rows[0].value,ast.Call)
                   and len(rows[0].value.args)==1,'unrecognized_stock_assignment')
    value=json.loads(ast.literal_eval(rows[0].value.args[0]))
    source.require(type(value) is dict and set(value)=={'id','command','params'} and
        type(value['id']) is str and re.fullmatch('[a-f0-9]{32}',value['id']) and
        value['command'] in READS and type(value['params']) is dict,'unregistered_stock_command')
    source.require(code in (template._observation_code(value['command'],value['params'],value['id']),
        template._code(value['command'],value['params'],value['id'])),'altered_stock_read_template')
    return value


def capture_request(connection):
    raw=bytearray()
    while len(raw)<MAX_REQUEST:
        part=connection.recv(min(65536,MAX_REQUEST-len(raw)))
        if not part:
            break
        raw.extend(part)
        try:
            obj=json.loads(raw)
        except (json.JSONDecodeError,UnicodeDecodeError):
            continue
        source.require(type(obj) is dict and set(obj)=={'type','params'} and obj['type']=='execute_code'
          and type(obj['params']) is dict and set(obj['params'])=={'code'} and
          type(obj['params']['code']) is str,'bad_blender_mcp_envelope')
        return bytes(raw),obj['params']['code']
    raise ValueError('incomplete_or_over_budget_blender_mcp_request')


def compact(value):
    return json.dumps(value,ensure_ascii=True,allow_nan=False,separators=(',',':')).encode('utf-8')


def checked_native_interfaces(custody):
    # The Blender peer needs only the stock transport and RNA source loader.
    # The normal Python MCP launcher imports its full installed package, but
    # Blender's embedded Python does not carry the GUI facade's Pillow.
    from importlib.machinery import ModuleSpec
    from types import ModuleType
    install=source.read(custody['path'])
    site=Path(install['installation']['path']).resolve(strict=True)
    source.require('human_eye_plugin' not in sys.modules,'native_peer_package_preexisting')
    stock=source.pinned_stock_host({'baseline_custody':custody})
    pkg=ModuleType('human_eye_plugin')
    pkg.__package__='human_eye_plugin'
    pkg.__path__=[str(site/'human_eye_plugin')]
    pkg.__spec__=ModuleSpec('human_eye_plugin',None,is_package=True)
    pkg.__spec__.submodule_search_locations=pkg.__path__
    sys.modules[pkg.__name__]=pkg
    sys.path.insert(0,str(site))
    from human_eye_plugin.blender_mcp_host import BlenderMCPHost, RPC_PREFIX
    return stock, BlenderMCPHost, RPC_PREFIX


def main(folder, spec_path):
    import bpy
    source.require(bpy.app.background,'owned_background_required')
    spec=source.read(spec_path)
    asset=source.pinned(folder/'input.blend',spec['asset']['sha256'])
    rail=source.pinned(folder/'ordinary_rail.blend',spec['rail_asset']['sha256'])
    custody=source.pinned(spec['installation']['path'],spec['installation']['sha256'])
    installed=source.read(custody['path'])
    site=Path(installed['installation']['path']).resolve(strict=True)
    source.require(Path(bpy.data.filepath).resolve()==Path(rail['path']),'owned_opened_other_asset')
    roster=source.read(spec['scope_file']['path'])
    index=source.read(spec['stock_file']['path'])
    source.pinned(spec['scope_file']['path'],spec['scope_file']['sha256'])
    source.pinned(spec['stock_file']['path'],spec['stock_file']['sha256'])

    # This guard loads only verified shipped host source. The executing live
    # host below is independently initialized by the stock connector itself.
    stock, BlenderMCPHost, RPC_PREFIX=checked_native_interfaces(custody)

    def new_template():
        return BlenderMCPHost(site,port=1)
    template=new_template()
    scenario='RAIL'
    def stock_snapshot(label,file):
        expected=index['scenarios'][label]
        raw=stock.capture_scene()
        source.require(source.geometry_digest(raw)==expected['capture_geometry_sha256']
                   and source.stock_order(raw)==expected['stock_order'],'actual_ordered_stock_source_changed/'+label)
        source.save(file,raw)
        return source.pin(file)

    host_wire=folder/'host_wire'
    host_wire.mkdir(exist_ok=False)
    control=folder/'control'; control.mkdir(exist_ok=False)
    events=[]
    controls=[]
    tcp_counts={'read':0,'rejected':0}
    initial=stock_snapshot(scenario,folder/'initial_capture.json')
    started=time.perf_counter_ns()
    listener=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
    if sys.platform=='win32':
        listener.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
    listener.bind(('127.0.0.1',0))
    listener.listen(2)
    listener.settimeout(.02)
    port=listener.getsockname()[1]
    source.require(port!=9876,'shared_port_is_forbidden')
    template=new_template()
    source.save(folder/'HOST_READY.json',{'pid':os.getpid(),'port':port,'asset':asset,'opened_ns':started,
       'initial_capture':initial,'initial_scope':scenario,'site':str(site),'rail_asset':rail,
       'frozen_stock_sha256':spec['stock_file']['sha256'],'normal_transport':'stock_BlenderMCPHost_loopback_TCP'})
    exit_error=None
    final=None
    try:
        limit=0
        while time.perf_counter_ns()<started+spec['host_budget_ns']:
            path=control/f'{limit+1:03d}_TX.json'
            if path.is_file():
                limit+=1
                ctl=source.read(path)
                op=ctl['operation']
                before=scenario
                event={'operation':op,'before':before,'started_ns':time.perf_counter_ns(),'pid':os.getpid()}
                if op in {'switch','finish'}:
                    wanted=ctl['scope']
                    source.require(wanted in roster and (op!='finish' or wanted=='RAIL'),'bad_scope_control')
                    event['before_capture']=stock_snapshot(scenario,control/f'{limit:03d}_BEFORE.json')
                    if (before=='RAIL')!=(wanted=='RAIL'):
                        opening=Path((rail if wanted=='RAIL' else asset)['path'])
                        filepath=str(opening)
                        source.require(bpy.ops.wm.open_mainfile(filepath=filepath,load_ui=True,use_scripts=False)=={'FINISHED'},
                                       'owned_fixture_open_failed')
                        source.require(Path(bpy.data.filepath).resolve()==opening,'opened_wrong_readonly_document')
                        event['document_switch']=source.pin(opening)
                    scene,layer=roster[wanted]
                    bpy.context.window.scene=bpy.data.scenes[scene]
                    bpy.context.window.view_layer=bpy.context.window.scene.view_layers[layer]
                    bpy.context.view_layer.update()
                    scenario=wanted
                    event['after_capture']=stock_snapshot(scenario,control/f'{limit:03d}_AFTER.json')
                elif op=='fresh_connector':
                    source.require(before=='EASY' and limit==2,'connector_switch_only_between_fixed_tool_itineraries')
                    template=new_template()
                else:
                    raise ValueError('unknown_private_host_control')
                event.update(after=scenario,closed_ns=time.perf_counter_ns(),request=source.pin(path))
                source.save(control/f'{limit:03d}_RX.json',event)
                controls.append(event)
                if op=='finish':
                    final=event['after_capture']
                    break
            try:
                connection,_=listener.accept()
            except socket.timeout:
                continue
            with connection:
                connection.settimeout(25)
                number=len(events)+1
                record=host_wire/f'{number:03d}'
                record.mkdir(exist_ok=False)
                raw,code=capture_request(connection)
                (record/'TX.bin').write_bytes(raw)
                begin=time.perf_counter_ns()
                req=exact_stock_request(code,template)
                verified=time.perf_counter_ns()
                buffer=io.StringIO()
                with redirect_stdout(buffer):
                    exec(compile(code,'<approved-stock-blender-mcp-read>','exec'),{'bpy':bpy})
                executed=time.perf_counter_ns()
                message=buffer.getvalue()
                source.require(message.startswith(RPC_PREFIX) and message.endswith('\n'),'stock_stdout_contract')
                reply=json.loads(message[len(RPC_PREFIX):])
                source.require(reply.get('id')==req['id'],'stock_request_id')
                payload=compact({'status':'success','result':{'executed':True,'result':message}})
                source.require(len(payload)<=MAX_RESPONSE,'stock_response_exceeds_boundary')
                (record/'RX.bin').write_bytes(payload)
                connection.sendall(payload)
                delivered=time.perf_counter_ns()
                if 'result' in reply:
                    template._resident_ready=True
                    if req['command'] in DELTA:
                        template._scene_decoder.apply(reply['result'])
                else:
                    tcp_counts['rejected']+=1
                tcp_counts['read']+=1
                current={'scenario':scenario,'command':req['command'],'command_id':req['id'],
                   'started_ns':begin,'template_checked_ns':verified,'stock_host_done_ns':executed,
                   'sent_ns':delivered,'guard_finished_ns':time.perf_counter_ns(),
                   'tx':source.pin(record/'TX.bin'),'rx':source.pin(record/'RX.bin'),
                   'stock_error':reply.get('error'),'product_host_provenance':'unmodified_installed_read_template'}
                source.save(record/'RECEIPT.json',current)
                events.append(current)
        source.require(final is not None,'owned_host_window_expired_without_close')
    except BaseException as error:
        exit_error=type(error).__name__+': '+str(error)
        raise
    finally:
        listener.close()
        asset_after=source.pin(folder/'input.blend')
        rail_after=source.pin(folder/'ordinary_rail.blend')
        source.save(folder/'HOST_CLOSED.json',{'pid':os.getpid(),'start_ns':started,'close_ns':time.perf_counter_ns(),
          'failure':exit_error,'initial':initial,'final':final,'asset_before':asset,'asset_after':asset_after,
          'rail_asset_before':rail,'rail_asset_after':rail_after,
          'raw_host_geometry_unchanged':asset_after==asset and rail_after==rail and final is not None and
              source.geometry_digest(source.read(initial['path']))==source.geometry_digest(source.read(final['path'])),
          'events':events,'scope_controls':controls,'counts':tcp_counts,'restored_scope':scenario})


if __name__=='__main__':
    at=sys.argv.index('--')
    main(Path(sys.argv[at+1]).resolve(strict=True),Path(sys.argv[at+2]).resolve(strict=True))

