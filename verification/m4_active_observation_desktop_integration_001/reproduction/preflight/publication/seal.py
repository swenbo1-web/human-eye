"""Seal a hash-approved set of closed batch artifacts. Read-only verification never extracts files."""
from argparse import ArgumentParser
from base64 import b64decode
from hashlib import sha256
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import time
import tomllib
import unicodedata
import uuid
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

BATCH = 'M4-ACTIVE-OBSERVATION-DESKTOP-INTEGRATION-001'
ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT/'sealed'
FORMAT = 'human-eye-desktop-batch-seal-v1'
CHUNK = 1024*1024
HEX = re.compile(r'[0-9a-f]{64}')
NAME = re.compile(r'[a-z][a-z0-9-]{0,49}')
DEVICE = re.compile(r'(?:con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\.|$)',re.I)
REL_ROOTS = ('preflight','slots','install','postflight')
FILE_SECRET = re.compile(r'(?:^|[._-])(?:secrets?|credentials?|apikeys?|api[_-]key|access[_-]token|passwords?|private[_-]key)(?:[._-]|$)')
CONTENT_SECRET = re.compile(
    rb'-----BEGIN (?:[A-Z ]{0,25} )?PRIVATE KEY-----'
    rb'|\b(?:sk-(?:proj-|live-|or-v1-)?[A-Za-z0-9_-]{24,}|gh[pousr]_[A-Za-z0-9]{30,}'
    rb'|github_pat_[a-zA-Z0-9_]{30,}|AKIA[A-Z0-9]{16}|xox[baprs]-[0-9A-Za-z-]{20,})\b'
    rb'|\bBearer[ \t]+[A-Za-z0-9._~+/-]{24,}'
    rb'|(?:"(?:api[_-]?key|access[_-]?token|password|client[_-]?secret)"\s*:\s*'
    rb'"[A-Za-z0-9._~+/-]{18,}")', re.I)
TEXT = {'.bin','.json','.jsonl','.log','.md','.py','.stderr','.stdout','.toml','.txt'}
REGISTERED = Path('D:/hefe/.human-eye/releases/9.7.2+k049ne002mm006/admin/target_runtime_entry.py')
PYTHON = Path('D:/hefe/.human-eye/releases/9.7.2+20261028.support.discovery.r1/.venv/Scripts/python.exe')
VERSION = '9.7.2+m4activeobservationdesktopintegration001'
CANDIDATE_ENTRY = ROOT/'install/.human-eye/releases'/VERSION/'admin/target_runtime_entry.py'
NATIVE_CLOSE = ('RESULT.json','HOST_CLOSED.json','HOST_EXIT.json','ordinary/CLOSED.json','dedicated/CLOSED.json')
OMIT_PREFIX = ('preflight/portable/python','preflight/product/preview','preflight/product/verified_preview',
               'preflight/publication/draft_controls')


def need(condition, reason):
    if not condition:
        raise ValueError(reason)


def strict_json(raw):
    def pairs(items):
        result = dict(items)
        need(len(result) == len(items), 'duplicate JSON field')
        return result
    return json.loads(raw,object_pairs_hook=pairs,parse_constant=lambda _: need(False,'nonfinite JSON'))


def encoded(value):
    return (json.dumps(value,ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False)+'\n').encode('utf8')


def slug(rel):
    need(type(rel) is str and len(rel) <= 1024 and unicodedata.normalize('NFC',rel)==rel
         and '\\' not in rel and ':' not in rel
         and not any(ord(ch)<32 or ch in '<>"|?*' for ch in rel), 'unsafe member spelling')
    path=PurePosixPath(rel)
    need(path.as_posix()==rel and not path.is_absolute()
         and (len(path.parts)>=2 or path.parts==('install',))
         and path.parts[0] in REL_ROOTS and all(part not in ('.','..') and not part.endswith(('.', ' '))
                                               and DEVICE.match(part) is None
                                               for part in path.parts), 'member outside approved batch scope')
    return path


def flags(current):
    bits=current.lstat()
    need(not stat.S_ISLNK(bits.st_mode) and not (getattr(bits,'st_file_attributes',0)&0x400),
         'link or reparse point refused')
    return bits


def owned(rel):
    logical=slug(rel)
    here=ROOT
    for part in logical.parts:
        here=here/part
        flags(here)
    need(str(here.resolve(strict=True))==str(here) and here.is_relative_to(ROOT),
         'noncanonical batch artifact')
    return here


def registration_scope(path):
    parts=path.parts
    project=(parts[:2]==('preflight','desktop') and len(parts)>=5) or (
        parts[:1]==('slots',) and parts[1] in ('A','B') and len(parts)>=4)
    if not project or parts[-2]!='.codex' or parts[-1] not in ('config.toml','hooks.json'):
        return None
    sub=parts.index('.codex')  # first and only registration directory
    before=parts[:sub]
    if len(before)>=4 and before[-1]=='files' and before[-3]=='setup-backups' and before[-4]=='.human-eye':
        need(re.fullmatch(r'[0-9a-f]{32}',before[-2]) is not None, 'invalid backup generation')
        before=before[:-4]
    return ROOT.joinpath(*before)


def policy(rel):
    path=slug(rel)
    lower=tuple(part.lower() for part in path.parts)
    name=lower[-1]
    if any(part in ('review','.git','.ssh','.aws','__pycache__','site-packages','node_modules') for part in lower):
        return 'excluded_tree'
    if any(rel==prefix or rel.startswith(prefix+'/') for prefix in OMIT_PREFIX):
        return 'excluded_copy'
    if len(lower)>3 and lower[:2]==('preflight','portable') and lower[3] in ('home','tmp','source'):
        return 'excluded_copy'
    if (any(FILE_SECRET.search(part) or part=='auth.json' or part.startswith('.env') for part in lower)
            or path.suffix.lower() in ('.pfx','.p12','.pem','.key','.lock','.pyc')):
        return 'excluded_sensitive'
    if '.codex' in lower:
        return 'isolated_registration' if registration_scope(path) else 'excluded_sensitive'
    if name in ('live-connector.json','config.json','config.toml','hooks.json') or name.startswith('live-connector.'):
        return 'config_hash_only'
    if path.suffix.lower()=='.zip' and path.parts[0]!='install':
        return 'excluded_copy'
    return 'archive'


def signature(bits):
    return (bits.st_dev,bits.st_ino,bits.st_size,bits.st_mtime_ns,bits.st_ctime_ns)


def scan_stream(stream, *, expected=None, sink=None, scan=False):
    digest=sha256()
    size=0
    tail=b''
    if expected is not None:
        opened=signature(os.fstat(stream.fileno()))
        # Windows path and descriptor APIs can report different ctime
        # semantics. Check it within each API and compare their shared fields.
        need(opened[:4]==expected[:4], 'opened artifact changed before read')
    while chunk:=stream.read(CHUNK):
        if scan:
            combined=tail+chunk
            need(CONTENT_SECRET.search(combined) is None, 'secret-like payload refused')
            tail=combined[-512:]
        digest.update(chunk)
        size+=len(chunk)
        if sink is not None:
            sink.write(chunk)
    if expected is not None:
        need(signature(os.fstat(stream.fileno()))==opened and size==expected[2], 'artifact changed during read')
    return {'bytes':size,'sha256':digest.hexdigest()}


def file_pin(path, *, scan=False, expected=None):
    bits=flags(path)
    need(stat.S_ISREG(bits.st_mode), 'file must be regular')
    stable=signature(bits) if expected is None else expected
    with path.open('rb') as stream:
        result=scan_stream(stream,expected=stable,scan=scan)
    need(signature(flags(path))==stable, 'artifact replaced during read')
    return result


def read_small(path):
    before=signature(flags(path))
    need(before[2]<=1024*1024, 'oversized approval, closure or registration record')
    data=path.read_bytes()
    need(signature(flags(path))==before and len(data)==before[2], 'approval or receipt changed during read')
    return data


def validate_reg(rel, raw):
    project=registration_scope(slug(rel))
    need(project is not None and CONTENT_SECRET.search(raw) is None,'invalid registration')
    def fixed_command(command, entry, connector):
        path=Path(connector)
        return (Path(command)==PYTHON and Path(entry) in (REGISTERED,CANDIDATE_ENTRY)
                and str(path.resolve())==str(path) and path.is_relative_to(project)
                and path==project/'.human-eye/live-connector.json')
    if rel.endswith('/config.toml'):
        doc=tomllib.loads(raw.decode('utf-8-sig'))
        need(set(doc)=={'mcp_servers'} and set(doc['mcp_servers'])=={'human_eye_live'},'foreign registration section')
        tool=doc['mcp_servers']['human_eye_live']
        need(set(tool)=={'args','command','cwd','enabled','startup_timeout_sec','tool_timeout_sec'}
             and tool['enabled'] is True and Path(tool['cwd'])==project,'foreign registration options')
        a=tool['args']
        need(type(a) is list and all(type(x) is str for x in a) and len(a)==6 and a[:2]==['-I','-B']
             and a[3:5]==['serve','--config'] and fixed_command(tool['command'],a[2],a[5]),'non-isolated server command')
        return
    hooks=strict_json(raw)
    need(set(hooks)=={'hooks'} and set(hooks['hooks'])=={'UserPromptSubmit','PreToolUse','PostToolUse'},'foreign hooks')
    for event, rows in hooks['hooks'].items():
        for row in rows:
            need(set(row)==({'hooks'} if event=='UserPromptSubmit' else {'hooks','matcher'}),'unexpected hook guard')
            if event!='UserPromptSubmit':
                need(row['matcher'] in (r'^mcp__human_eye_live__human_eye_transform$',
                                        r'^mcp__human_eye_live__human_eye_clearance_segment$'),'unexpected hook matcher')
            for hook in row['hooks']:
                need(set(hook)=={'command','timeout','type'} and hook['type']=='command','unexpected hook payload')
                wrap=re.fullmatch(r'([^ ]+\\powershell\.exe) -NoProfile -NonInteractive -EncodedCommand ([A-Za-z0-9+/=]+)',
                                  hook['command'],re.I)
                need(wrap is not None and Path(wrap[1])==Path('C:/Windows/System32/WindowsPowerShell/v1.0/powershell.exe').resolve(),
                     'unexpected hook interpreter')
                command=b64decode(wrap[2],validate=True).decode('utf-16-le')
                parsed=re.fullmatch(r"& '([^']+)' '-I' '-B' '([^']+)' 'hook' '--agent' 'codex' '--event' "
                                    r"'([A-Za-z]+)' '--config' '([^']+)'; exit \$LASTEXITCODE",command)
                need(parsed is not None and parsed[3]==event and fixed_command(parsed[1],parsed[2],parsed[4]),
                     'non-isolated encoded hook command')


def pin_check(check):
    need(set(check)=={'path','sha256','equals'} and HEX.fullmatch(check['sha256']) is not None,
         'invalid closure record')
    doc_bytes=read_small(owned(check['path']))
    need(sha256(doc_bytes).hexdigest()==check['sha256'],'approved closure bytes changed')
    d=strict_json(doc_bytes)
    need(type(check['equals']) is dict and bool(check['equals']),'closure must assert terminal fields')
    for key,expected in check['equals'].items():
        value=d
        for part in key.split('.'):
            value=value[part]
        need(type(value) is type(expected) and value==expected,'closure field mismatch')
    return d


def collect(approval):
    selected={}
    excluded={}
    hash_only={}
    isolated=approval['isolated_registrations']
    need(type(isolated) is dict and all(policy(path)=='isolated_registration' and HEX.fullmatch(sha) is not None
                                     for path,sha in isolated.items()),'invalid isolated registration allowance')
    marked=set()

    def register(path, group, *, direct=False):
        rel=path.relative_to(ROOT).as_posix()
        rule=policy(rel)
        if rule.startswith('excluded_'):
            need(not direct,'explicit selector names an exclusion')
            excluded[rule]=excluded.get(rule,0)+1
            return
        need(rel.casefold() not in marked,'duplicate or case-aliased archive member')
        marked.add(rel.casefold())
        if rule=='config_hash_only' or rule=='isolated_registration' and rel not in isolated:
            hash_only[rel]=file_pin(owned(rel),scan=True)
            return
        if rule=='isolated_registration':
            data=read_small(owned(rel))
            need(sha256(data).hexdigest()==isolated[rel],'isolated registration changed')
            validate_reg(rel,data)
        selected[rel]=(group,signature(flags(owned(rel))))

    names=set()
    roots=set()
    for group in approval['groups']:
        need(set(group)=={'name','root','kind','checks'} and NAME.fullmatch(group['name']) is not None,
             'invalid artifact selector')
        name, rel, kind=group['name'],group['root'],group['kind']
        need(name not in names and rel.casefold() not in roots,'duplicate archive group')
        names.add(name)
        roots.add(rel.casefold())
        root=owned(rel)
        need(group['checks'] and all(type(row) is dict for row in group['checks']),'closed selector needs pins')
        for check in group['checks']:
            pin_check(check)
        if kind=='file':
            need(root.is_file(),'listed file missing')
            register(root,name,direct=True)
            continue
        need(kind=='tree' and root.is_dir() and not policy(rel).startswith('excluded_'),'invalid tree selector')
        pinned={check['path'] for check in group['checks']}
        need(any(path.startswith(rel+'/') for path in pinned),'tree closure must be inside its own scope')
        if rel in ('slots/A','slots/B'):
            need({rel+'/'+p for p in NATIVE_CLOSE}<=pinned,'native tree lacks owned process closure records')
            need(all((root/name).is_file() for name in ('WIRE_INDEX.json','IMAGE_REOPEN.json','AUDIT_PINS.json')),
                 'native evidence not flushed')
        elif rel.startswith('slots/'):
            raise ValueError('native slot must be selected at whole A or B root')
        for dir_name,dirs,files in os.walk(root,followlinks=False):
            parent=Path(dir_name)
            kept=[]
            for leaf in sorted(dirs):
                child=parent/leaf
                rule=policy(child.relative_to(ROOT).as_posix())
                # .codex is traversed only in a batch-owned isolated project to
                # allow exact registered files and their backup hashes.
                if leaf=='.codex' and (rel.startswith('preflight/desktop/') or rel in ('preflight/desktop','slots/A','slots/B')):
                    flags(child)
                    kept.append(leaf)
                elif rule.startswith('excluded_'):
                    excluded[rule]=excluded.get(rule,0)+1
                else:
                    flags(child)
                    kept.append(leaf)
            dirs[:]=kept
            for leaf in sorted(files):
                child=parent/leaf
                flags(child)
                register(child,name)
    need(selected and set(isolated)<=set(selected),'empty inventory or unselected isolated registration')
    for name in ('A','B'):
        rel='slots/'+name
        if (ROOT/rel).exists():
            need(rel.casefold() in roots,'started native slot omitted from approved inventory')
    return selected,hash_only,excluded


def zip_verify(zip_path,index):
    rows=index['members']
    with ZipFile(zip_path,'r') as archive:
        entries=archive.infolist()
        need([node.filename for node in entries]==[r['path'] for r in rows],'archive member list changed')
        seen=set()
        for entry,row in zip(entries,rows,strict=True):
            slug(entry.filename)
            need(policy(entry.filename) in ('archive','isolated_registration'),'excluded archive member')
            need(entry.filename.casefold() not in seen and not entry.is_dir()
                 and (entry.external_attr>>16)&0o170000==0o100000 and entry.file_size==row['bytes'],
                 'unsupported or duplicate archive member')
            seen.add(entry.filename.casefold())
            with archive.open(entry) as member:
                result=scan_stream(member)
            need(result=={'bytes':row['bytes'],'sha256':row['sha256']},'archive member readback changed')
    return {'members_verified':len(rows),'all_member_hashes_match':True}


def public_summary(approval,index,verify_result):
    scope=strict_json(owned('preflight/product/PRODUCT_SCOPE.json').read_bytes())
    ids={}
    for key in ('candidate_commit','parent','main_commit'):
        item=scope[key]
        need(re.fullmatch(r'[0-9a-f]{40}',item) is not None,'invalid public commit identity')
        ids[key]=item
    for key in ('source_sha256','wheel_sha256'):
        item=scope[key]
        need(HEX.fullmatch(item) is not None,'invalid public package identity')
        ids[key]=item
    counts={group['name']:0 for group in approval['groups']}
    for member in index['members']:
        counts[member['group']]+=1
    return dict(schema=FORMAT,batch=BATCH,candidate_version=VERSION,**ids,
                private_zip_members=verify_result['members_verified'],groups=counts,
                protected_batch_registration_records=len(index['protected_hash_only']),
                raw_archive_publication=False)


def load_approval(rel, expected):
    need(rel.startswith('preflight/publication/') and HEX.fullmatch(expected) is not None,
         'approval must be an explicitly SHA-pinned batch-local file')
    path=owned(rel)
    raw=read_small(path)
    need(sha256(raw).hexdigest()==expected,'approval digest changed')
    approval=strict_json(raw)
    need(set(approval)=={'schema','batch','status','groups','isolated_registrations'}
         and approval['schema']==FORMAT and approval['batch']==BATCH
         and approval['status']=='closed_artifacts_approved'
         and type(approval['groups']) is list and bool(approval['groups']), 'approval does not authorize sealed artifacts')
    return approval


def seal(rel,digest):
    need(ROOT.name==BATCH and ROOT.resolve()==ROOT and not OUTPUT.exists(),'invalid batch root or sealed output already exists')
    approval=load_approval(rel,digest)
    inventory,hash_only,excluded=collect(approval)
    started=time.perf_counter_ns()
    stage=ROOT/('seal.partial-'+uuid.uuid4().hex)
    need(stage.parent==OUTPUT.parent==ROOT and stage.resolve()==stage,'unsafe staged seal path')
    stage.mkdir()
    try:
        zip_path=stage/'ORIGINAL_RUNTIME.zip'
        members=[]
        with ZipFile(zip_path,'x',compression=ZIP_DEFLATED,allowZip64=True,compresslevel=6) as archive:
            for name,(group,expected) in sorted(inventory.items()):
                path=owned(name)
                need(signature(flags(path))==expected,'source changed before archive read')
                entry=ZipInfo(name,(2026,11,1,0,0,0))
                entry.compress_type=ZIP_DEFLATED
                entry.create_system=3
                entry.external_attr=0o100644<<16
                entry.file_size=expected[2]
                with path.open('rb') as src,archive.open(entry,'w',force_zip64=True) as dst:
                    pin=scan_stream(src,expected=expected,sink=dst,scan=path.suffix.lower() in TEXT)
                need(signature(flags(path))==expected,'source changed after archiving')
                members.append({'path':name,'group':group,**pin})
        index=dict(schema=FORMAT,batch=BATCH,approval_sha256=digest,members=members,protected_hash_only=hash_only,
                   selected_groups=[g['name'] for g in approval['groups']],exclusions=excluded)
        (stage/'RAW_INDEX.json').write_bytes(encoded(index))
        proof=zip_verify(zip_path,index)
        need(load_approval(rel,digest)==approval,'approval changed during seal')
        # Re-enumeration and unchanged terminal pins catch growing or renamed
        # files that would otherwise leave an internally consistent partial ZIP.
        need(collect(approval)==(inventory,hash_only,excluded),'artifact set or terminal status changed before seal')
        for row in members:
            path=owned(row['path'])
            current=file_pin(path,expected=inventory[row['path']][1])
            need(current=={'bytes':row['bytes'],'sha256':row['sha256']},'source bytes changed after archive readback')
        public=public_summary(approval,index,proof)
        (stage/'PUBLIC_SUMMARY.json').write_bytes(encoded(public))
        custody=dict(schema=FORMAT,batch=BATCH,**proof,archive=file_pin(zip_path),index=file_pin(stage/'RAW_INDEX.json'),
                     public=file_pin(stage/'PUBLIC_SUMMARY.json'),approval_sha256=digest,
                     elapsed_ns=time.perf_counter_ns()-started)
        (stage/'SEAL_CUSTODY.json').write_bytes(encoded(custody))
        need(not OUTPUT.exists() and stage.resolve()==stage,'seal destination changed')
        os.rename(stage,OUTPUT)
        return custody
    except BaseException as error:
        (stage/'FAILED.json').write_bytes(encoded({'schema':FORMAT,'failure_type':type(error).__name__}))
        raise


def verify():
    need(ROOT.name==BATCH and str(OUTPUT.resolve(strict=True))==str(OUTPUT),'incorrect or missing seal root')
    flags(OUTPUT)
    index_path=OUTPUT/'RAW_INDEX.json'
    archive_path=OUTPUT/'ORIGINAL_RUNTIME.zip'
    public_path=OUTPUT/'PUBLIC_SUMMARY.json'
    custody=strict_json(read_small(OUTPUT/'SEAL_CUSTODY.json'))
    for path in (index_path,archive_path,public_path):
        need(stat.S_ISREG(flags(path).st_mode),'seal member must be regular')
    index=strict_json(index_path.read_bytes())
    proof=zip_verify(archive_path,index)
    need(index['schema']==custody['schema']==FORMAT and index['batch']==custody['batch']==BATCH
         and custody['approval_sha256']==index['approval_sha256']
         and custody['archive']==file_pin(archive_path) and custody['index']==file_pin(index_path)
         and custody['public']==file_pin(public_path) and all(custody[k]==v for k,v in proof.items()),
         'seal custody does not match')
    return custody


def main():
    parser=ArgumentParser(description=__doc__)
    actions=parser.add_subparsers(dest='action',required=True)
    selected=actions.add_parser('seal')
    selected.add_argument('--approval',required=True)
    selected.add_argument('--approval-sha256',required=True)
    actions.add_parser('verify')
    args=parser.parse_args()
    proof=seal(args.approval,args.approval_sha256) if args.action=='seal' else verify()
    print(encoded(proof).decode('utf8'),end='')


if __name__=='__main__':
    main()
