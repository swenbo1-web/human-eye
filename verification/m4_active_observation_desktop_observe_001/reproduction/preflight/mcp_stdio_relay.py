"""Record each real app transport without changing the installed MCP byte protocol."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import secrets
import socket
import struct
import subprocess
import sys
from threading import Event, Lock, Thread
from time import perf_counter_ns

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
BATCH='M4-ACTIVE-OBSERVATION-DESKTOP-OBSERVE-001'
FLAGS=getattr(subprocess,'CREATE_NO_WINDOW',0)
FIXED_LAUNCHER_SHA='6b0a86a0209b626e97d1664a62b626970808e1c3e24808c0859939067c8bd19b'
MAX_STREAMS=8


def need(value, reason):
    if not value:
        raise ValueError(reason)


def pin(path):
    p=Path(path)
    with p.open('rb') as f:
        sha,total=sha256(),0
        while raw:=f.read(1024*1024):
            sha.update(raw);total+=len(raw)
    return dict(path=str(p),bytes=total,sha256=sha.hexdigest())


def write(path, body):
    with path.open('x',encoding='utf8',newline='\n') as f:
        json.dump(body,f,ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False)
        f.write('\n')


def validate(spec_path):
    need(ROOT.name==BATCH and spec_path.is_absolute() and spec_path.resolve(strict=True)==spec_path
         and spec_path.is_relative_to(ROOT),'tap spec is outside the owned batch')
    spec=json.loads(spec_path.read_bytes())
    need(set(spec)=={'cwd','argv','launcher','connector','project_registration','batch','broker'} and spec['batch']==BATCH,
         'tap spec fields or batch mismatch')
    project=Path(spec['cwd'])
    need(project.resolve(strict=True)==project and project==spec_path.parent/'project',
         'tap requires its exact owned project')
    argv=spec['argv']
    need(type(argv) is list and len(argv)==7 and argv[1:3]==['-I','-B']
         and argv[4:6]==['serve','--config'] and Path(argv[0]).resolve(strict=True)==Path(sys.executable).resolve(),
         'tap command does not launch exact original Python and target role')
    for field, expected in (('launcher',Path(argv[3])),
                            ('connector',project/'.human-eye/live-connector.json'),
                            ('project_registration',project/'.codex/config.toml')):
        need(expected==Path(spec[field]['path']).resolve(strict=True) and pin(expected)==spec[field],
             'tap custody changed: '+field)
    installed=ROOT.parent/'M4-ACTIVE-OBSERVATION-DESKTOP-INTEGRATION-001'
    fixed=installed/'install/.human-eye/releases/9.7.2+m4activeobservationdesktopintegration001/admin/target_runtime_entry.py'
    need(Path(argv[3])==fixed and spec['launcher']['sha256']==FIXED_LAUNCHER_SHA
         and Path(argv[6])==project/'.human-eye/live-connector.json','tap launcher/connector not frozen')
    endpoint=spec['broker']
    need(set(endpoint)=={'host','port','authorization_sha256'} and endpoint['host']=='127.0.0.1'
         and type(endpoint['port']) is int and 0<endpoint['port']<65536,'unowned broker endpoint')
    return spec


def shutdown(connection,direction):
    try:
        connection.shutdown(direction)
    except OSError:
        pass


def read_exact(connection,length):
    chunks=bytearray()
    while len(chunks)<length:
        chunk=connection.recv(length-len(chunks))
        need(chunk,'incomplete local tap identity')
        chunks.extend(chunk)
    return bytes(chunks)


class RelayRegistry:
    """Own the exact installed product subprocess for each admitted app socket."""
    def __init__(self, run, registered):
        self.run=run
        self.dest=run/'relay'
        (self.dest/'connections').mkdir(parents=True)
        self.token_path=run/'RELAY_SECRET.bin'
        self.token=secrets.token_bytes(32)
        with self.token_path.open('xb') as f:
            f.write(self.token)
        self.listener=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
        self.listener.bind(('127.0.0.1',0))
        self.listener.listen(MAX_STREAMS)
        self.listener.settimeout(.15)
        self.stopping=Event()
        self.lock=Lock()
        self.streams=[]
        self.rejected=[]
        self.spec_path=run/'RELAY_SPEC.json'
        self.spec=dict(batch=BATCH,cwd=registered['cwd'],argv=registered['argv'],
            launcher=pin(registered['argv'][3]),connector=pin(registered['config']),
            project_registration=pin(registered['mcp_config']),
            broker=dict(host='127.0.0.1',port=self.listener.getsockname()[1],authorization_sha256=sha256(self.token).hexdigest()))
        write(self.spec_path,self.spec)
        validate(self.spec_path)
        self.acceptor=Thread(target=self._accept,daemon=True)
        self.acceptor.start()

    def _accept(self):
        while not self.stopping.is_set():
            try:
                conn,address=self.listener.accept()
            except TimeoutError:
                continue
            except OSError:
                if not self.stopping.is_set():
                    self.rejected.append('loopback_listener_error')
                return
            conn.settimeout(5)
            try:
                full=read_exact(conn,36)
                need(address[0]=='127.0.0.1' and secrets.compare_digest(full[:32],self.token),'unowned tap connection')
                relay_pid=struct.unpack('!I',full[32:])[0]
                with self.lock:
                    need(len(self.streams)<MAX_STREAMS,'bounded stream registry exhausted')
                    number=f'{len(self.streams)+1:03}'
                    folder=self.dest/'connections'/number
                    folder.mkdir()
                    entry=dict(stream=number,relay_pid=relay_pid,conn=conn,folder=folder,connected_ns=perf_counter_ns(),
                               owner_disconnect_ns=None,product=None)
                    thread=Thread(target=self._handle,args=(entry,),daemon=True)
                    entry['thread']=thread
                    self.streams.append(entry)
                conn.settimeout(None)
                thread.start()
            except BaseException as error:
                self.rejected.append(type(error).__name__+': '+str(error))
                conn.close()

    def _handle(self,entry):
        conn,folder=entry['conn'],entry['folder']
        started=perf_counter_ns()
        counters={}
        errors={}
        product=None
        def transfer(direction, read, send, close_target):
            read_bytes=forwarded=0
            ending='failed'
            try:
                with (folder/f'{direction}.bin').open('xb') as data, (folder/f'{direction}_INDEX.jsonl').open('x',encoding='utf8') as log:
                    while True:
                        try:
                            chunk=read()
                        except ConnectionResetError:
                            if direction!='TX':
                                raise
                            ending='client_socket_reset'
                            break
                        if not chunk:
                            ending=('producer_stdout_eof' if direction=='RX' else
                                'owner_socket_shutdown' if entry['owner_disconnect_ns'] is not None else 'client_socket_eof')
                            break
                        now=perf_counter_ns()
                        offset=read_bytes
                        data.write(chunk);data.flush()
                        read_bytes+=len(chunk)
                        send(chunk)
                        forwarded+=len(chunk)
                        log.write(json.dumps(dict(offset=offset,bytes=len(chunk),read_ns=now,
                                                   forwarded_ns=perf_counter_ns()),separators=(',',':'))+'\n')
                        log.flush()
            except BaseException as error:
                errors[direction]=type(error).__name__+': '+str(error)
            finally:
                close_target()
                counters[direction]=dict(read_bytes=read_bytes,forwarded_bytes=forwarded,
                    ending=ending,closed_ns=perf_counter_ns())

        forced=False
        exit_code=None
        try:
            with (folder/'PRODUCT_STDERR.bin').open('xb') as err:
                product=subprocess.Popen(self.spec['argv'],cwd=self.spec['cwd'],stdin=subprocess.PIPE,
                                         stdout=subprocess.PIPE,stderr=err,creationflags=FLAGS)
                entry['product']=product
                write(folder/'SPAWN.json',dict(stream=entry['stream'],relay_pid=entry['relay_pid'],pid=product.pid,
                    started_ns=started,connected_ns=entry['connected_ns'],argv=self.spec['argv'],
                    cwd=self.spec['cwd'],exact_registered_argv=True))
                def send_to_stdin(raw):
                    need(product.stdin.write(raw)==len(raw),'short production stdin write')
                    product.stdin.flush()
                def stdin_eof():
                    try:
                        product.stdin.close()
                    except BrokenPipeError:
                        pass
                tx=Thread(target=transfer,args=('TX',lambda:conn.recv(65536),send_to_stdin,stdin_eof),daemon=True)
                rx=Thread(target=transfer,args=('RX',lambda:product.stdout.read1(65536),conn.sendall,
                                             lambda:shutdown(conn,socket.SHUT_WR)),daemon=True)
                tx.start()
                rx.start()
                tx.join()
                try:
                    exit_code=product.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    forced=True
                    product.kill()
                    exit_code=product.wait(timeout=10)
                rx.join(timeout=5)
                need(not rx.is_alive(),'producer output reader did not close')
                product.stdout.close()
        except BaseException as error:
            errors['supervisor']=type(error).__name__+': '+str(error)
        finally:
            conn.close()
        complete=(not errors and not forced and exit_code==0 and set(counters)=={'TX','RX'}
                  and counters['TX']['ending'] in ('client_socket_eof','client_socket_reset','owner_socket_shutdown')
                  and counters['RX']['ending']=='producer_stdout_eof'
                  and all(v['read_bytes']==v['forwarded_bytes'] for v in counters.values()))
        record=dict(passed=complete,stream=entry['stream'],relay_pid=entry['relay_pid'],
             pid=product.pid if product else None,owner_disconnect_ns=entry['owner_disconnect_ns'],
             connected_ns=entry['connected_ns'],closed_ns=perf_counter_ns(),returncode=exit_code,
             forced_termination=forced,bytes=counters,faults=errors)
        for name in ('TX.bin','RX.bin','TX_INDEX.jsonl','RX_INDEX.jsonl','PRODUCT_STDERR.bin'):
            if (folder/name).is_file():
                record[name]=pin(folder/name)
        write(folder/'CLOSE.json',record)

    def finish(self,app_exit_ns):
        self.stopping.set()
        self.listener.close()
        self.acceptor.join(timeout=7)
        need(not self.acceptor.is_alive(),'local relay acceptor failed to close')
        for entry in self.streams:
            # Give real client death/EOF a short chance to finish before the
            # owner ends any remaining live socket after app-server has exited.
            entry['thread'].join(timeout=1.2)
            if entry['thread'].is_alive():
                entry['owner_disconnect_ns']=perf_counter_ns()
                shutdown(entry['conn'],socket.SHUT_RDWR)
                entry['thread'].join(timeout=17)
            if entry['thread'].is_alive() and entry['product'] is not None and entry['product'].poll() is None:
                with self.lock:
                    entry['product'].kill()
                    entry['cleanup_kill']=True
                entry['thread'].join(timeout=3)
        self.token_path.unlink()
        records=[]
        for entry in self.streams:
            path=entry['folder']/'CLOSE.json'
            row=json.loads(path.read_bytes()) if path.is_file() else dict(passed=False,stream=entry['stream'],closure_missing=True)
            if entry.get('cleanup_kill'):
                row={**row,'passed':False,'cleanup_kill':True}
            records.append(row)
        result=dict(passed=bool(records) and not self.rejected and all(x['passed'] for x in records),
                 closed_ns=perf_counter_ns(),after_app_exit_ns=app_exit_ns,streams=records,
                 maximum_streams=MAX_STREAMS,rejected=self.rejected,token_file_removed=True,
                 private_loopback_only=True,app_and_product_bytes_unmodified=True)
        write(self.dest/'CLOSE.json',result)
        return result


def shim(spec_path):
    spec=validate(spec_path)
    token=(spec_path.parent/'RELAY_SECRET.bin').read_bytes()
    need(len(token)==32 and sha256(token).hexdigest()==spec['broker']['authorization_sha256'],
         'tap capability file changed')
    conn=socket.create_connection((spec['broker']['host'],spec['broker']['port']),timeout=8)
    conn.settimeout(None)
    conn.sendall(token+struct.pack('!I',os.getpid()))
    stdin,stdout=sys.stdin.fileno(),sys.stdout.fileno()
    if os.name=='nt':
        import msvcrt
        msvcrt.setmode(stdin,os.O_BINARY)
        msvcrt.setmode(stdout,os.O_BINARY)
    def incoming():
        try:
            while raw:=os.read(stdin,65536):
                conn.sendall(raw)
        except (BrokenPipeError,ConnectionResetError):
            pass
        finally:
            shutdown(conn,socket.SHUT_WR)
    reader=Thread(target=incoming,daemon=True)
    reader.start()
    try:
        while out:=conn.recv(65536):
            view=memoryview(out)
            while view:
                view=view[os.write(stdout,view):]
    finally:
        shutdown(conn,socket.SHUT_RDWR)
        conn.close()
    return 0


if __name__=='__main__':
    sys.stderr.reconfigure(encoding='utf8',errors='backslashreplace')
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--spec',required=True,type=Path)
    args=cli.parse_args()
    raise SystemExit(shim(args.spec))
