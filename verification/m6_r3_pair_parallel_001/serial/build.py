"""Make one private diagnostic copy; never edit the 049 installed release."""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
import shutil

HERE=Path(__file__).resolve().parent
RAW=Path('D:/HumanEye/runs/M6-R3-PAIR-PARALLEL-001/serial')
PINS=Path('D:/HumanEye/runs/M6-049-R3-FINAL-REPLACEMENT/candidate/PINS.json')

def pin(p):
    p=Path(p).resolve(strict=True)
    return dict(path=str(p),bytes=p.stat().st_size,sha256=hashlib.sha256(p.read_bytes()).hexdigest())

def save(p,x):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf8',newline='\n')as f:json.dump(x,f,indent=2,ensure_ascii=False);f.write('\n')
    return pin(p)

def main():
    p=json.loads(PINS.read_bytes());assert pin(PINS)['sha256']=='d30196668038e72c1315c5f9a36825c2197b06a283006244e701594217622567'
    old=Path(p['release']);dst=RAW/'diagnostic_release/.human-eye/releases'/old.name
    assert not dst.exists();shutil.copytree(old,dst,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
    changed=[]
    for rel in ('human_eye_plugin/surface_proximity.py','human_eye_plugin/_surface_proximity_032.py'):
        path=dst/'site-packages'/rel;text=path.read_text(encoding='utf8')
        needle='    if witness_pair is not None and best_pair is not None:\n        witness_pair[:] = best_pair\n    return best'
        assert text.count(needle)==1
        addition=('    _diag = getattr(__import__("builtins"), "_M6_PAIR_NATIVE_RETURN", None)\n'
                  '    if _diag is not None:\n'
                  '        _diag(__name__, best_pair, best)\n')
        after=text.replace(needle,needle.replace('    return best',addition+'    return best'))
        with path.open('w',encoding='utf8',newline='\n')as f:f.write(after)
        changed.append(dict(relative_path=rel,original=pin(old/'site-packages'/rel),diagnostic=pin(path),
            purpose='One callback at terminal tree return; read actual best_pair without per-leaf observation or changed Work/algorithm arguments'))
    binding=json.loads((old/'admin/RUNTIME_BINDING.json').read_bytes())
    manifest=[dict(path=r['path'],sha256=pin(dst/'site-packages'/r['path'])['sha256'])for r in binding['source_files']]
    oldsha=p['source_sha256'];identity=dict(binding['identity'])
    sha=hashlib.sha256(json.dumps(dict(base_version=identity['base_version'],implementation_revision=identity['implementation_revision'],files=manifest),sort_keys=True,separators=(',',':'),ensure_ascii=True).encode()).hexdigest()
    identity.update(source_sha256=sha,build_id='sha256:'+sha)
    entry=dst/'admin/target_runtime_entry.py';text=entry.read_text(encoding='utf8');assert oldsha in text
    with entry.open('w',encoding='utf8',newline='\n')as f:f.write(text.replace(oldsha,sha))
    binding.update(target_release=str(dst),site_packages=str(dst/'site-packages'),identity=identity,source_files=manifest,
                   launcher_sha256=pin(entry)['sha256'])
    with (dst/'admin/RUNTIME_BINDING.json').open('w',encoding='utf8',newline='\n')as f:json.dump(binding,f,indent=2);f.write('\n')
    arm=dict(source_sha256=sha,version=p['version'],source_file_count=145,role='diagnostic copy with terminal native-pair callback and boundary timers',
        site_packages=str(dst/'site-packages'),command_prefix=[p['dependency_python'],'-I','-B',str(HERE/'diagnostic_entry.py'),str(entry)],
        binding=pin(dst/'admin/RUNTIME_BINDING.json'))
    print(save(RAW/'DIAGNOSTIC_BUILD.json',dict(schema='pair-parallel-diagnostic-copy-v1',original_pins=pin(PINS),original_wheel=p['wheel'],
        original_source=oldsha,diagnostic_source=sha,source_count=145,arm=arm,changed_runtime_files=changed,
        source_manifest=manifest,entry=pin(entry),adapter=pin(HERE/'diagnostic_entry.py'),builder=pin(__file__),
        interpretation='Only diagnostic copy; not the official wheel or production identity. Original wheel/runtime left unchanged. Metadata version reused solely to load copied distribution.')))

if __name__=='__main__':main()
