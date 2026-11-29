
"""Replay a real native capture through the installed loopback connector and public stdio."""
import argparse
import ast
from hashlib import sha256
import json
from pathlib import Path
import socket
import subprocess
import sys
import threading
import time


def load(path):
    return json.loads(path.read_bytes())


def write(path, obj):
    path.write_text(json.dumps(obj,sort_keys=True,ensure_ascii=False,indent=2)+'\n',encoding='utf8')


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def encode(obj):
    return json.dumps(obj,ensure_ascii=True,allow_nan=False,separators=(',',':')).encode('utf8')


def fixed_request(packet):
    assert packet['type']=='execute_code' and set(packet['params'])=={'code'}
    tree=ast.parse(packet['params']['code'])
    row,=(node for node in tree.body if isinstance(node,ast.Assign)
          and any(isinstance(t,ast.Name) and t.id=='_request' for t in node.targets))
    body=json.loads(ast.literal_eval(row.value.args[0]))
    assert body['command']=='capture' and body['params']=={}
    assert type(body['id']) is str and len(body['id'])==32
    return body


def worker(site, capture_path, output):
    sys.path.insert(0,str(site))
    from human_eye_plugin import blender_mcp_host as tcp
    from human_eye_plugin import active_observation_images
    from human_eye_plugin.live_service import LiveSpatialService
    from human_eye_plugin.live_spatial_mcp import run_stdio_mcp_server
    from human_eye_plugin.runtime_identity import runtime_identity

    identity=runtime_identity()
    capture=load(capture_path)
    records=[]
    faults=[]
    stop=threading.Event()
    sock=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
    sock.bind(('127.0.0.1',0))
    sock.listen(2)
    sock.settimeout(.2)

    def server():
        try:
            while not stop.is_set():
                try:
                    connection,_=sock.accept()
                except TimeoutError:
                    continue
                started=time.perf_counter_ns()
                with connection:
                    connection.settimeout(5)
                    data=bytearray()
                    boundary=tcp._JSONObjectBoundary()
                    while True:
                        chunk=connection.recv(16384)
                        if not chunk or len(data)+len(chunk)>512*1024:
                            raise ValueError('tcp_request_frame_incomplete')
                        data.extend(chunk)
                        if boundary.feed(chunk):
                            break
                    request=fixed_request(json.loads(data))
                    envelope=encode({'protocol_version':'1.0','id':request['id'],'result':capture})
                    response=encode({'status':'success','result':{'executed':True,
                            'result':tcp.RPC_PREFIX+envelope.decode('ascii')+'\n'}})
                    index=len(records)+1
                    wire=output/'TCP'/f'{index:03}'
                    wire.mkdir(exist_ok=False,parents=True)
                    (wire/'TX.bin').write_bytes(data)
                    (wire/'RX.bin').write_bytes(response)
                    # Real socket path must receive a complete outer object without waiting for EOF.
                    connection.sendall(response[:64])
                    connection.sendall(response[64:])
                    records.append({'command':'capture','id':request['id'],
                        'tx_sha256':digest(wire/'TX.bin'),'rx_sha256':digest(wire/'RX.bin'),
                        'tx_bytes':len(data),'rx_bytes':len(response),
                        'began_ns':started,'sent_ns':time.perf_counter_ns()})
        except BaseException as error:
            faults.append(type(error).__name__+': '+str(error))

    thread=threading.Thread(target=server,name='sealed-source-loopback',daemon=True)
    thread.start()
    host=tcp.BlenderMCPHost(site,host='127.0.0.1',port=sock.getsockname()[1],timeout_s=8)
    cfg=output/'CONFIG.json'
    write(cfg,{'schema_version':'1.0','enabled':True,'project_root':str(output),'state_file':'state.json',
               'audit_file':'audit.jsonl','request_budget_s':30,
               'expected_identity':{'source_sha256':identity['source_sha256']}})
    service=LiveSpatialService(cfg,host=host,production_mode=True)
    observe=service._observe_active_observation
    orig=active_observation_images.rasterize_attention
    producers=[]
    rasters=[]

    def checked_observe(*args,**kwargs):
        value=observe(*args,**kwargs)
        producers.append(value)
        return value

    def checked_render(*args,**kwargs):
        start=time.perf_counter_ns()
        value=orig(*args,**kwargs)
        rasters.append({'start_ns':start,'end_ns':time.perf_counter_ns()})
        return value

    service._observe_active_observation=checked_observe
    active_observation_images.rasterize_attention=checked_render
    try:
        run_stdio_mcp_server(service)
    finally:
        at_eof_closed=not host.is_alive
        host.close()
        stop.set()
        thread.join(timeout=6)
        sock.close()
        write(output/'TCP_RECEIPT.json',{'records':records,'faults':faults,'actual_raster_calls':rasters,
               'public_eof_closed_connector':at_eof_closed,'loopback_thread_stopped':not thread.is_alive(),
               'capture_sha256':digest(capture_path),'runtime_source_sha256':identity['source_sha256']})
        write(output/'PRODUCERS.json',producers)
    if faults or thread.is_alive() or not at_eof_closed:
        raise RuntimeError('loopback_host_replay_failed_to_close')


def run(root):
    assert root.name=='M4-NEAREST-FOCUS-COPLANAR-SECTION-001'
    bank=root/'preflight/tcp_preflight'
    bank.mkdir(exist_ok=False)
    capture=root/'slots/A/initial_capture.json'
    corpus={row['label']:row['arguments'] for row in load(root/'preflight/fixture/REQUESTS.json')}
    labels=('j7','j4')
    result={}
    for arm,filename in [('A','BASELINE_INSTALL_CUSTODY.json'),('B','INSTALL_CUSTODY.json')]:
        install=load(root/'preflight'/filename)
        folder=bank/arm
        folder.mkdir()
        requests=[{'jsonrpc':'2.0','id':1,'method':'initialize','params':{'protocolVersion':'2025-03-26',
                   'capabilities':{},'clientInfo':{'name':'sealed-native-over-real-tcp','version':'1'}}}]
        requests.extend({'jsonrpc':'2.0','id':i,'method':'tools/call',
            'params':{'name':'human_eye_scene_observe','arguments':corpus[label]}}
            for i,label in enumerate(labels,start=2))
        raw=b''.join(encode(row)+bytes((10,)) for row in requests)
        assert len(raw.splitlines())==3
        (folder/'TX.bin').write_bytes(raw)
        command=[sys.executable,'-IB','-X','utf8',str(Path(__file__).resolve()),'worker',
                 install['installation']['path'],str(capture),str(folder)]
        started=time.perf_counter_ns()
        child=subprocess.run(command,input=raw,capture_output=True,cwd=folder,timeout=80,
                             creationflags=subprocess.CREATE_NO_WINDOW)
        closed=time.perf_counter_ns()
        (folder/'RX.bin').write_bytes(child.stdout)
        (folder/'STDERR.bin').write_bytes(child.stderr)
        write(folder/'PROCESS.json',{'argv':command,'exit':child.returncode,'started_ns':started,'closed_ns':closed})
        assert child.returncode==0
        replies=[json.loads(line) for line in child.stdout.splitlines()]
        receipt=load(folder/'TCP_RECEIPT.json')
        producers=load(folder/'PRODUCERS.json')
        assert [r['id'] for r in replies]==[1,2,3] and len(producers)==2
        assert receipt['runtime_source_sha256']==install['source_sha256']
        assert receipt['public_eof_closed_connector'] and receipt['loopback_thread_stopped'] and not receipt['faults']
        assert len(receipt['records'])==2 and len(receipt['actual_raster_calls'])==4
        assert receipt['capture_sha256']==digest(capture)
        measured={}
        for label,reply,producer,wire in zip(labels,replies[1:],producers,receipt['records'],strict=True):
            assert not reply['result']['isError']
            focus=json.loads(reply['result']['content'][0]['text'])
            sample=focus['facts']['focus']['sample']
            frames=producer['constructed_frames']
            assert len(frames)==2
            assert focus['status']==('unknown' if arm=='A' and label=='j7' else 'complete')
            assert (sample['selected_surface_pixels']==0 if focus['status']=='unknown'
                    else sample['selected_surface_pixels']>=16)
            measured[label]={'status':focus['status'],'target_pixels':sample['selected_surface_pixels'],
                             'actual_rasters':2,'wire':wire,'public_response_sha256':sha256(encode(reply)).hexdigest()}
        result[arm]={'passed':True,'runtime_source_sha256':receipt['runtime_source_sha256'],
                     'tcp_requests':measured,'raw_public_RX_sha256':digest(folder/'RX.bin'),'real_process_exit':0}
    assert result['A']['tcp_requests']['j4']['target_pixels']==result['B']['tcp_requests']['j4']['target_pixels']
    write(bank/'RESULT.json',{'passed':True,'formal_Blender':0,'models':0,'raster_count':8,
              'role':'test loopback peer returns fixed actual A native capture, installed connector and production public stdio',
              'source_capture_sha256':digest(capture),'arms':result})


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('mode',choices=('run','worker'))
    cli.add_argument('paths',nargs='+',type=lambda p:Path(p).resolve(strict=True))
    args=cli.parse_args()
    (run if args.mode=='run' else worker)(*args.paths)
