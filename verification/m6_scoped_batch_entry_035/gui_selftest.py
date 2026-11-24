"""Pure local TCP launcher-receipt tests. Never imports bpy or starts a process."""
from __future__ import annotations
import hashlib
import json
import os
from pathlib import Path
import socket
import threading
import time
import types

import gui


def fixture(folder, response, *, fragmented=True):
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.bind(('127.0.0.1',0)); listener.listen(1)
    owner = gui.Owned.__new__(gui.Owned)
    owner.workspace = folder; folder.mkdir()
    owner.host,owner.port = listener.getsockname()
    owner.pid = os.getpid()
    owner.process = types.SimpleNamespace(poll=lambda:None)
    owner.deadline_ns = time.perf_counter_ns()+10**10
    owner.closed = False; owner.sequence = 0; owner.request_lock=threading.Lock()
    captured = []
    def server():
        with listener:
            conn,_=listener.accept()
            with conn:
                data=bytearray()
                while True:
                    data.extend(conn.recv(65536))
                    try: json.loads(data)
                    except (json.JSONDecodeError,UnicodeDecodeError):continue
                    captured.append(bytes(data));break
                # Split inside a multibyte codepoint, then at the final brace.
                cut=response.find('观'.encode())+1
                if cut<=0:cut=max(1,len(response)//2)
                blocks=(response[:cut],response[cut:-1],response[-1:]) if fragmented else (response,)
                for block in blocks:
                    if block:conn.sendall(block)
                    time.sleep(.01)
    thread=threading.Thread(target=server,daemon=True);thread.start()
    return owner,captured,thread


def main():
    output=gui.PRIVATE/'gui_preflight'
    output.mkdir(parents=True,exist_ok=False)
    start,cpu=time.perf_counter_ns(),time.process_time_ns()
    support=gui.prepare()
    expected={'status':'success','result':{'executed':True,'result':'观察\n'}}
    raw=json.dumps(expected,ensure_ascii=False).encode()
    owner,captured,thread=fixture(output/'fragmented',raw)
    result=owner.run("print('观察')")
    thread.join(2);assert not thread.is_alive()
    assert result['response']==expected
    assert Path(result['rx']['path']).read_bytes()==raw
    assert Path(result['tx']['path']).read_bytes()==captured[0]
    assert json.loads(captured[0])=={'type':'execute_code','params':{'code':"print('观察')"}}
    owner2,captured2,thread2=fixture(output/'limit',raw,fragmented=False)
    try:owner2.request({'type':'ping'},max_response_bytes=3)
    except ValueError as error:assert str(error)=='gui035_QA_response_bytes'
    else:raise AssertionError('response cap did not reject')
    thread2.join(2)
    owner.deadline_ns=time.perf_counter_ns()-1
    before=owner.sequence
    try:owner.ping()
    except ValueError as error:assert str(error)=='gui035_original_owned_deadline_expired'
    else:raise AssertionError('expired original deadline admitted a connection')
    assert owner.sequence==before
    try:gui.Owned(output/'not_started',{},support,{'status':'unavailable','cycle_id':gui.CYCLE,'token':'fixture'})
    except ValueError as error:assert str(error)=='gui035_explicit_exclusive_window_required'
    else:raise AssertionError('no exclusive window gate')
    assert not (output/'not_started').exists()
    receipt={'status':'pass','scope':'pure_local_TCP_transport_not_Blender_or_original_addon_execution',
        'checks':['fragmented_UTF8_JSON','ordinary_execute_code_envelope','exact_TX_RX_bytes','response_cap',
                  'original_deadline_before_connection','explicit_window_gate_before_side_effect'],
        'Blender_started':False,'processes_started':0,'support':support,'self_test':gui.artifact(__file__),
        'fixture_receipts':[gui.artifact(output/'fragmented/qa_wire/001.json'),gui.artifact(output/'limit/qa_wire/001.json')],
        'wall_ns':time.perf_counter_ns()-start,'CPU_ns':time.process_time_ns()-cpu}
    print(json.dumps(gui.save(output/'RESULT.json',receipt)))


if __name__=='__main__':main()
