
"""Check previously verified straight-edge variants on the installed public MCP."""
import argparse
import base64
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import time

import numpy as np

BATCH='M4-NEAREST-FOCUS-PLANAR-FAN-001'
OLD='M4-NEAREST-FOCUS-COPLANAR-SECTION-001'
INPUTS={'d25':'47ef8543eaaa82c82a343db3c0d85592bcd70dddf5bfe14bb8a26e684619594d',
        'd26':'4c5cc2143a24cbec3eec2fa9ee2fc1e2d2f7d8ac2f4b4ddb3b1fb1c5198bd63e'}
AUDIT='65db8d9bdee75f0989ab535f49e3e6dee78bbddabc96b2261c0b0c6bda7c5534'


def read(path):
    return json.loads(path.read_bytes())


def write(path,data):
    with path.open('x',encoding='utf8',newline='\n') as file:
        json.dump(data,file,indent=2,sort_keys=True,ensure_ascii=False)
        file.write('\n')


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def run(root):
    assert root.name==BATCH
    old=root.parent/OLD/'review/admin/edge_diagnostic'
    audit_path=old/'HOLDOUT_B.json'
    assert digest(audit_path)==AUDIT
    audit=read(audit_path)
    custody=read(root/'preflight/INSTALL_CUSTODY.json')
    entry=Path(__file__).resolve().with_name('prior_control.py')
    output=root/'preflight/edge_controls'
    output.mkdir(exist_ok=False)
    cases={}
    for label,expected in INPUTS.items():
        source=old/'holdout_inputs'/f'{label}.json'
        assert digest(source)==expected
        item=read(source)
        recorded=old/'holdout_runs/B'/label
        original=read(recorded/'REQUEST.json')
        assert original['method']=='tools/call' and original['params']['arguments']==item['arguments']
        old_producer=read(recorded/'PRODUCER.json')
        old_response=read(recorded/'RESPONSE.json')
        assert old_response['id']==original['id'] and not old_response['result']['isError']
        folder=output/label
        capture=folder/'retained'
        capture.mkdir(exist_ok=False,parents=True)
        write(capture/'CAPTURE.json',item['capture'])
        handshake={'jsonrpc':'2.0','id':1,'method':'initialize','params':{'protocolVersion':'2025-03-26',
                    'capabilities':{},'clientInfo':{'name':'frozen-straight-edge-control','version':'1'}}}
        raw=b''.join(json.dumps(x,separators=(',',':'),allow_nan=False).encode()+bytes((10,))
                     for x in (handshake,dict(original,id=2)))
        assert len(raw.splitlines())==2
        (folder/'TX.bin').write_bytes(raw)
        args=[sys.executable,'-IB','-X','utf8',str(entry),'worker',custody['installation']['path'],
              str(capture),str(folder)]
        started=time.perf_counter_ns()
        proc=subprocess.run(args,cwd=folder,input=raw,capture_output=True,timeout=60,
                            creationflags=subprocess.CREATE_NO_WINDOW)
        ended=time.perf_counter_ns()
        (folder/'RX.bin').write_bytes(proc.stdout)
        (folder/'STDERR.bin').write_bytes(proc.stderr)
        write(folder/'PROCESS.json',{'started_ns':started,'ended_ns':ended,'exit':proc.returncode,'argv':args})
        assert proc.returncode==0 and read(folder/'CLOSED.json')==['public_stdio_eof_closed_replay_host']
        a,b=[json.loads(line) for line in proc.stdout.splitlines()]
        assert [a['id'],b['id']]==[1,2] and not b['result']['isError']
        assert a['result']['_meta']['human_eye']['source_sha256']==custody['source_sha256']
        reply=json.loads(b['result']['content'][0]['text'])
        pixels=reply['facts']['focus']['sample']['selected_surface_pixels']
        assert reply['status']=='complete' and pixels==audit[label]['source_pixels'][1]==34545
        producer,=read(folder/'PRODUCERS.json')
        frames=producer['constructed_frames']
        assert producer['work']['raster_attempts']==len(frames)==2
        for row,old_row,truth in zip(frames,old_producer['constructed_frames'],audit[label]['frames'],strict=True):
            assert row['view_name']==old_row['view_name'] and row['pose']==old_row['pose']
            next_png,next_npz=[Path(row[p]).resolve(strict=True) for p in ('image_path','arrays_path')]
            old_png,old_npz=[Path(old_row[p]).resolve(strict=True) for p in ('image_path','arrays_path')]
            assert next_png.is_relative_to(folder) and next_npz.is_relative_to(folder)
            assert digest(old_png)==truth['png_sha256'] and digest(old_npz)==truth['npz_sha256']
            assert next_png.read_bytes()==old_png.read_bytes()
            with np.load(next_npz,allow_pickle=False) as x,np.load(old_npz,allow_pickle=False) as y:
                assert all(x[k].tobytes()==y[k].tobytes() for k in ('color','depth','owners','triangle_ids','face_patch_offsets'))
        image,=(base64.b64decode(o['data'],validate=True) for o in b['result']['content'] if o['type']=='image')
        assert sha256(image).hexdigest()==audit[label]['frames'][1]['png_sha256']
        assert reply['facts']['focus']['nearest_surface']==old_producer['facts']['focus']['nearest_surface']
        throat=producer['stages']['focus_view_direction_selection']['channel_throat']
        assert throat['section_planes']==2
        cases[label]={'pixels':pixels,'same_original_png_and_arrays':True,'retained_stations':2,
                      'actual_rasters':2,'exit':0,'raw_rx_sha256':digest(folder/'RX.bin'),'capture_input_sha256':expected}
    write(output/'RESULT.json',{'passed':True,'raster_count':4,'formal_Blender':0,'models':0,
              'runtime_source_sha256':custody['source_sha256'],'prior_audit_sha256':AUDIT,'cases':cases})


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=lambda p:Path(p).resolve(strict=True))
    run(parser.parse_args().root)
