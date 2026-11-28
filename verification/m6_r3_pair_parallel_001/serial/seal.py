"""Seal this serial scope, retaining the final adapter proof and all raw receipts."""
import hashlib
import json
from pathlib import Path
from datetime import datetime,timezone

HERE=Path(__file__).resolve().parent
RAW=Path('D:/HumanEye/runs/M6-R3-PAIR-PARALLEL-001/serial')
def pin(p):
    p=Path(p).resolve(strict=True)
    with p.open('rb')as f:s=hashlib.file_digest(f,'sha256').hexdigest()
    return dict(path=str(p),bytes=p.stat().st_size,sha256=s)
def read(p):return json.loads(Path(p).read_bytes())
def save(p,x):
    with Path(p).open('x',encoding='utf8',newline='\n')as f:json.dump(x,f,indent=2,ensure_ascii=False);f.write('\n')
    return pin(p)
def main():
    plan=read(RAW/'PLAN_02.json');result=read(RAW/'attempt_001/RESULTS.json');release=read(RAW/'RELEASE.json')
    assert result['status']=='pass'and release['status']=='released'and not release['remaining_owned']
    for ref in plan['sources']:
        assert pin(ref['path'])==ref,ref['path']
    adapter=pin(HERE/'diagnostic_entry.py')
    for family in plan['order']:
        feed=read(RAW/'attempt_001'/family/'diagnostic/CORRELATED_PAIR_BUNDLE.json')
        assert feed['adapter']==adapter and not feed['errors']
    save(RAW/'FINAL_DIAGNOSTIC_ADAPTER.json',dict(schema='final-actual-diagnostic-adapter-binding-v1',original_build=pin(RAW/'DIAGNOSTIC_BUILD.json'),
        adapter=adapter,plan=pin(RAW/'PLAN_02.json'),actual_feeds_all_match=True,
        note='Final adapter supersedes only the earlier development adapter descriptor in initial build receipt. Copied145-source runtime/build SHA unchanged.'))
    (RAW/'README.md').write_bytes((HERE/'README.md').read_bytes())
    refs=[pin(p)for p in sorted(RAW.rglob('*'))if p.is_file()]
    stage=[pin(p)for p in sorted(HERE.iterdir())if p.is_file()]
    index=dict(schema='m6-r3-pair-parallel-serial-index-v1',status='sealed',utc=datetime.now(timezone.utc).isoformat(),raw=refs,stage=stage,
        self_excluded=True,summary=pin(RAW/'SUMMARY.json'),release=pin(RAW/'RELEASE.json'),no_parallel_workers=True,no_production_changes=True)
    print(save(RAW/'INDEX.json',index));print(save(HERE/'INDEX.json',index))
if __name__=='__main__':main()
