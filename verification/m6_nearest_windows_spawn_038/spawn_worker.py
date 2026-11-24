"""Request-owned synchronous Windows spawn and immutable nearest-pair transport."""
from __future__ import annotations

import hashlib
import json
import multiprocessing as mp
import os
from pathlib import Path
import struct
import sys
import time
from types import SimpleNamespace

from evidence import SOURCE, SITE, add_product_path, digest, encode


HEADER_LIMIT = 1 << 16
MESSAGE_LIMIT = 16 << 20
PREFIX = struct.Struct("<I")


class ParentDeadline(Exception):
    def __init__(self,stage):
        super().__init__(stage)
        self.stage=stage


class WorkerRejected(ValueError):
    pass


def blob(meta, parts=()):
    header=encode(meta)
    assert len(header)<=HEADER_LIMIT
    result=b"".join((PREFIX.pack(len(header)),header,*parts))
    assert len(result)<=MESSAGE_LIMIT
    return result


def parse(payload):
    if len(payload)<PREFIX.size or len(payload)>MESSAGE_LIMIT:
        raise WorkerRejected("invalid_worker_message_size")
    n,=PREFIX.unpack_from(payload)
    if n>HEADER_LIMIT or len(payload)<PREFIX.size+n:
        raise WorkerRejected("invalid_worker_header")
    data=json.loads(payload[PREFIX.size:PREFIX.size+n])
    return data,memoryview(payload)[PREFIX.size+n:]


def point_arrays(np, left, right):
    parts=[]
    rows=[]
    for mesh in (left,right):
        for x,dtype in ((mesh.vertices,"<f8"),(mesh.faces,"<i8")):
            value=np.ascontiguousarray(x,dtype=dtype)
            assert value.ndim==2 and value.shape[1]==3
            payload=value.tobytes(order="C")
            rows.append({"shape":list(value.shape),"dtype":value.dtype.str,"bytes":len(payload)})
            parts.append(payload)
    return rows,parts


def thaw(np,directory,data):
    assert len(directory)==4 and len(data)==sum(row["bytes"] for row in directory)
    now=0
    arrays=[]
    for i,row in enumerate(directory):
        dtype=("<f8","<i8")[i%2]
        assert row["dtype"]==dtype and row["shape"][1:]==[3]
        n=row["bytes"]
        assert 0<n and n==row["shape"][0]*24
        a=np.frombuffer(data[now:now+n],dtype=dtype).reshape(row["shape"])
        assert not a.flags.writeable
        arrays.append(a)
        now+=n
    return SimpleNamespace(vertices=arrays[0],faces=arrays[1]),SimpleNamespace(vertices=arrays[2],faces=arrays[3])


def clocks():
    return {name:{"implementation":time.get_clock_info(name).implementation,
                  "monotonic":time.get_clock_info(name).monotonic,
                  "adjustable":time.get_clock_info(name).adjustable,
                  "resolution":time.get_clock_info(name).resolution}
            for name in ("monotonic","perf_counter")}


def worker(conn):
    entry=time.perf_counter_ns()
    before_cpu=time.process_time_ns()
    control_count=0
    try:
        add_product_path()
        import numpy as np
        from human_eye_plugin import surface_proximity as original
        from human_eye_plugin.runtime_identity import runtime_identity
        identity=runtime_identity(mode="live")
        assert identity["source_sha256"]==SOURCE and len(identity["source_files"])==143
        assert identity["distribution_version"]=="9.7.2+b32g"
        assert Path(original.__file__).resolve()==(SITE/"human_eye_plugin/surface_proximity.py").resolve()
        ready=time.perf_counter_ns()
        conn.send_bytes(blob({"kind":"ready","pid":os.getpid(),"parent_pid":os.getppid(),
            "child_parent_pid":mp.parent_process().pid,"spawn_method":mp.get_start_method(),
            "python":sys.executable,"version":identity["distribution_version"],"source":identity["source_sha256"],
            "source_count":len(identity["source_files"]),"kernel_module":original.__file__,"clock":clocks(),
            "entry_ns":entry,"import_ns":ready-entry,"import_cpu_ns":time.process_time_ns()-before_cpu,
            "monotonic_ns":time.monotonic_ns()}))
        while True:
            incoming=conn.recv_bytes(MESSAGE_LIMIT)
            begin=time.perf_counter_ns()
            msg,data=parse(incoming)
            if msg["kind"]=="stop":
                assert not data
                conn.send_bytes(blob({"kind":"stopped","pid":os.getpid(),"jobs_entered":control_count,
                                      "cpu_since_entry_ns":time.process_time_ns()-before_cpu}))
                return
            binding=msg["binding"]
            assert msg["kind"]=="job" and binding["source_sha256"]==SOURCE
            assert digest(data)==binding["geometry_sha256"]
            deadline=float.fromhex(binding["absolute_monotonic_deadline_hex"])
            options=msg["options"]
            assert set(options)<={"retain_exact_rank","retain_witness_triangles"}
            assert all(type(v) is bool for v in options.values())
            control=msg.get("control")
            left,right=thaw(np,msg["array_directory"],data)
            opened=time.perf_counter_ns()
            conn.send_bytes(blob({"kind":"started","binding":binding,"pid":os.getpid(),
                                  "decode_ns":opened-begin,"started_ns":opened}))
            control_count+=1
            cpu=time.process_time_ns()
            def checkpoint(stage):
                if time.monotonic()>=deadline:
                    raise ParentDeadline(stage)
                if control=="kernel_failure" and stage=="surface_proximity_admission":
                    raise ValueError("038_injected_worker_kernel_failure")
                if control=="kernel_expiry" and stage=="surface_proximity_admission":
                    time.sleep(max(0,deadline-time.monotonic())+.010)
                    raise ParentDeadline(stage)
            try:
                facts=original.measure_surface_proximity(left,right,checkpoint,**options)
                status="ok"
                reason=None
            except ParentDeadline as exc:
                facts=None
                status="expired"
                reason=exc.stage
            except Exception as exc:
                facts=None
                status="failed"
                reason=type(exc).__name__+":"+str(exc)
            ended=time.perf_counter_ns()
            cpu=time.process_time_ns()-cpu
            if control=="late_delivery":
                time.sleep(max(0,deadline-time.monotonic())+.025)
            if control=="bad_binding":
                binding={**binding,"capture_sha256":"0"*64}
            payload=encode(facts)
            meta={"kind":"finished","binding":binding,"status":status,"reason":reason,"pid":os.getpid(),
                  "finished_ns":ended,"kernel_ns":ended-opened,"kernel_cpu_ns":cpu,
                  "returned_work":facts is not None,
                  "result_sha256":digest(payload),"encoded_at_ns":time.perf_counter_ns()}
            conn.send_bytes(blob(meta,(payload,)))
    except EOFError:
        return
    finally:
        conn.close()


def enough_transport_reserve(deadline, started):
    return isinstance(deadline,float) and deadline-time.monotonic() >= (1.0 if started else 2.0)


class OneWorker:
    def __init__(self, sampler=None):
        self.sampler=sampler
        self.process=None
        self.recv=None
        self.events=[]
        self.job_number=0
        self.counts={k:0 for k in ("dispatched","started","completed","accepted","discarded")}
        self.close_receipt=None

    def receive(self,deadline,stage):
        remaining=deadline-time.monotonic()
        if remaining<=0 or not self.recv.poll(remaining):
            raise ParentDeadline(stage)
        packet=self.recv.recv_bytes(MESSAGE_LIMIT)
        event,data=parse(packet)
        return event,data,len(packet)

    def start(self,deadline):
        assert self.process is None
        ctx=mp.get_context("spawn")
        self.recv,child=ctx.Pipe(duplex=True)
        self.process=ctx.Process(target=worker,args=(child,),name="038-ordinary-one-worker")
        before=time.monotonic_ns()
        begin=time.perf_counter_ns()
        try:
            self.process.start()
        finally:
            child.close()
        if self.sampler:
            self.sampler.set(worker=self.process.pid,change_worker=True)
        handshake,data,n=self.receive(deadline,"worker_ready")
        after=time.monotonic_ns()
        assert not data and handshake["kind"]=="ready"
        assert handshake["pid"]==self.process.pid and handshake["pid"]!=os.getpid()
        assert handshake["child_parent_pid"]==os.getpid() and handshake["spawn_method"]=="spawn"
        assert handshake["source"]==SOURCE and handshake["source_count"]==143
        assert handshake["clock"]==clocks()
        assert before<=handshake["monotonic_ns"]<=after,"not the same Windows monotonic clock epoch"
        self.events.append({"event":"ready","handshake":handshake,"wire_bytes":n,
                            "clock_bracket_ns":[before,after],"spawn_to_ready_ns":time.perf_counter_ns()-begin})

    def solve(self,np,left,right,binding,deadline,options,control=None):
        if self.process is None:
            self.start(deadline)
        assert self.counts["dispatched"]==self.counts["accepted"]+self.counts["discarded"]
        assert time.monotonic()<deadline
        self.job_number+=1
        t0=time.perf_counter_ns()
        directory,parts=point_arrays(np,left,right)
        geo=hashlib.sha256()
        for payload in parts:geo.update(payload)
        binding={**binding,"source_sha256":SOURCE,"ordinal":self.job_number,
                 "absolute_monotonic_deadline_hex":deadline.hex(),"geometry_sha256":geo.hexdigest()}
        packet=blob({"kind":"job","binding":binding,"array_directory":directory,"options":options,
                     "control":control},parts)
        t1=time.perf_counter_ns()
        if time.monotonic()>=deadline:
            raise ParentDeadline("worker_before_dispatch")
        send_done=None
        self.counts["dispatched"]+=1
        event={"event":"pair","binding":binding,"encode_ns":t1-t0,"tx_bytes":len(packet)}
        self.events.append(event)
        try:
            self.recv.send_bytes(packet)
            send_done=time.perf_counter_ns()
            start,empty,n0=self.receive(deadline,"worker_before_start_receipt")
            if empty or start.get("kind")!="started" or start.get("binding")!=binding:
                raise WorkerRejected("worker_start_source_mismatch")
            self.counts["started"]+=1
            event["started"]=start
            ended,data,n1=self.receive(deadline,"worker_before_finish_receipt")
            arrive=time.perf_counter_ns()
            self.counts["completed"]+=int(ended.get("kind")=="finished")
            event.update(finished=ended,rx_bytes=n0+n1,send_ns=send_done-t1,wait_to_result_ns=arrive-send_done)
            if ended.get("kind")!="finished" or ended.get("binding")!=binding:
                raise WorkerRejected("worker_finish_source_mismatch")
            if digest(data)!=ended["result_sha256"]:
                raise WorkerRejected("worker_result_sha256_mismatch")
            if time.monotonic()>=deadline:
                raise ParentDeadline("worker_before_accept")
            if ended["status"]=="expired":
                raise ParentDeadline(ended["reason"])
            if ended["status"]!="ok":
                raise WorkerRejected(ended["reason"])
            body=json.loads(data.tobytes())
            if time.monotonic()>=deadline:
                raise ParentDeadline("worker_after_decode")
            event["receive_validate_decode_ns"]=time.perf_counter_ns()-arrive
            self.counts["accepted"]+=1
            event["terminal"]="accepted"
            return body
        except (ParentDeadline,WorkerRejected,EOFError,OSError) as exc:
            self.counts["discarded"]+=1
            event.update(terminal="discarded",error=type(exc).__name__+":"+str(exc))
            raise

    def close(self):
        if self.process is None:
            if self.recv is not None:self.recv.close()
            return None
        from resources import cpu_from_handle
        begin=time.perf_counter_ns()
        pid=self.process.pid
        stop_ack=None
        drained=[]
        forced=False
        try:
            if pid is not None and self.process.is_alive():
                try:
                    self.recv.send_bytes(blob({"kind":"stop"}))
                    wait=time.monotonic()+2.0
                    while time.monotonic()<wait:
                        result,_,size=self.receive(wait,"cleanup_stop_ack")
                        if result["kind"]=="stopped":
                            stop_ack=result
                            break
                        drained.append({"message":result,"bytes":size,"accepted":False})
                        if result.get("kind")=="finished":
                            self.counts["completed"]+=1
                        elif result.get("kind")=="started":
                            self.counts["started"]+=1
                except (ParentDeadline,EOFError,OSError):
                    pass
                self.process.join(max(0,wait-time.monotonic()) if "wait" in locals() else 1)
                if self.process.is_alive():
                    self.process.terminate()
                    self.process.join(2)
                    forced=True
            if pid is not None:
                assert not self.process.is_alive()
                self.process.join()
                exact_cpu=cpu_from_handle(self.process.sentinel)
                exit_code=self.process.exitcode
            else:
                exact_cpu=None
                exit_code=None
        finally:
            self.recv.close()
            if self.sampler:
                self.sampler.set(worker=None,change_worker=True)
        self.process.close()
        self.close_receipt={"pid":pid,"stop_ack":stop_ack,"force_terminated_owned_only":forced,"exit_code":exit_code,
            "finished_after_discard_unaccepted":drained,"cpu_full_process_ns":exact_cpu,"ipc_closed":self.recv.closed,
            "joined":True,"process_handle_closed":True,"cleanup_ns":time.perf_counter_ns()-begin}
        return self.close_receipt
