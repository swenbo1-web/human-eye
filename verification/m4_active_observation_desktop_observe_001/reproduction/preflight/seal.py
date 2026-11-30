"""Seal this run's closed local proof without including review or shared settings."""
from hashlib import file_digest, sha256
import json
from pathlib import Path, PurePosixPath
import os
import re
import stat
import sys
from time import perf_counter_ns
from zipfile import ZIP_DEFLATED, ZipFile
from shutil import copyfileobj

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from custody import BATCH, ROOT, need, pin, read, write, selected_paths

TEXT={'.bin','.json','.jsonl','.log','.md','.py','.toml','.txt'}
DROP={'.git','.ssh','.aws','__pycache__','auth.json','credentials.json','node_modules','site-packages','isolated_codex_state'}
SENSITIVE=re.compile(rb'-----BEGIN (?:RSA |OPENSSH |EC )?PRIVATE KEY-----|gh[pousr]_[A-Za-z0-9]{30,}|sk-proj-[A-Za-z0-9_-]{24,}|AKIA[A-Z0-9]{16}')
REPARSE=0x400


def safe(path):
    v=path.lstat()
    return path.resolve().is_relative_to(ROOT) and not (path.is_symlink() or getattr(v,'st_file_attributes',0)&REPARSE)


def collect():
    roots=[ROOT/'preflight',ROOT/'slots',ROOT/'postflight']
    seen={}
    for root in roots:
        if not root.exists():
            continue
        need(root.is_dir() and safe(root),'invalid proof root')
        for base, dirs, files in os.walk(root,followlinks=False):
            folder=Path(base)
            dirs[:]=sorted(d for d in dirs if d.casefold() not in DROP and safe(folder/d))
            for leaf in sorted(files):
                path=folder/leaf
                if (leaf.casefold() in DROP or leaf.startswith('.env') or path.suffix.lower() in {'.pyc','.lock','.pem','.key','.pfx'}
                        or not safe(path) or not path.is_file()):
                    continue
                relative=path.relative_to(ROOT).as_posix()
                # Keep only the two verified files from a batch-local registered project.
                if '.codex/' in relative and leaf not in {'config.toml','hooks.json'}:
                    continue
                need(relative.casefold() not in seen and PurePosixPath(relative).as_posix()==relative,
                     'case-ambiguous evidence member')
                st=path.stat()
                seen[relative.casefold()]=(relative,st.st_size,st.st_mtime_ns)
    return sorted(seen.values())


def seal(closure):
    status=read(closure)
    need(ROOT.name==BATCH and status['batch']==BATCH and status['status'] in ('READY','BLOCKED'),
         'close record belongs to another trial')
    expected=read(ROOT/'preflight/install_custody/RESULT.json')['protected_desktop_before']
    need(selected_paths()==expected,'protected desktop or shared user configuration changed')
    before=collect()
    need(len(before)>5,'evidence is empty')
    sealed=ROOT/'sealed'
    sealed.mkdir(exist_ok=False)
    zip_path=sealed/'ORIGINAL_RUNTIME.zip'
    started=perf_counter_ns()
    records={}
    try:
        with ZipFile(zip_path,'x',compression=ZIP_DEFLATED,compresslevel=5) as archive:
            for relative,size,stamp in before:
                path=ROOT/relative
                data=path.read_bytes()
                need(len(data)==size and path.stat().st_mtime_ns==stamp,'raw proof changed during archive')
                if path.suffix.lower() in TEXT:
                    need(SENSITIVE.search(data) is None,'suspected credential in local proof')
                records[relative]={'bytes':size,'sha256':sha256(data).hexdigest()}
                archive.writestr(relative,data)
        with ZipFile(zip_path,'r') as archive:
            need(set(archive.namelist())==set(records) and len(archive.namelist())==len(records),
                 'private archive inventory differs')
            for relative,row in records.items():
                data=archive.read(relative)
                need(len(data)==row['bytes'] and sha256(data).hexdigest()==row['sha256']
                     and data==(ROOT/relative).read_bytes(),'private archive does not exactly reread')
        need(before==collect() and selected_paths()==expected,'batch files or shared settings changed during seal')
        z=pin(zip_path)
        path=sealed/'RAW_INDEX.json'
        index={'batch':BATCH,'status':status['status'],'closed':pin(closure),'archive':z,'member_count':len(records),
               'counts':{'verified':len(records),'paths':len(before)},'members':records}
        write(path,index)
        proof={'batch':BATCH,'archive':z,'index':pin(path),'members_verified':len(records),
               'elapsed_ns':perf_counter_ns()-started,
               'all_source_rereads_passed':True,'protected_inputs_unchanged':True}
        write(sealed/'SEAL.json',proof)
        print(json.dumps({key:proof[key] for key in ('archive','index','members_verified','elapsed_ns')}))
    except BaseException as error:
        write(sealed/'FAILED.json',{'phase':'seal','type':type(error).__name__,'message':str(error)})
        raise


if __name__=='__main__':
    expected=ROOT/'postflight/TERMINAL.json'
    seal(expected.resolve(strict=True))


