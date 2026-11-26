"""Write a compact manifest-facing view of the already frozen039 proof map."""
from __future__ import annotations
import hashlib,json
from pathlib import Path
HERE=Path(__file__).resolve().parent
FOLDER=Path('D:/HumanEye/runs/M6-039-INDEPENDENT-PAIR-DUAL-SPAWN/witness/attempt_001')
def ref(p):
    p=Path(p).resolve();b=p.read_bytes();return dict(path=str(p),bytes=len(b),sha256=hashlib.sha256(b).hexdigest())
def main():
    source=FOLDER/'CANONICAL_MAP.json';bound=ref(source);assert bound['sha256']=='f285476184a1884c88b2fe44d9cf0c9f71ece40b7df949bad60009ea34e4f67a'
    full=json.loads(source.read_bytes());assert full['status']=='pass'and full['task_count']==47
    rows=[{k:r[k]for k in ('index','task_id','left','right','left_name','right_name','options',
        'canonical_native_triangle_rows','canonical_native_polygon_ids','exact_rank_key','point_pair_binary64_hex',
        'actual_payload_sha256','cache_key')}for r in full['tasks']]
    notes=FOLDER/'witness_notes.md'
    with notes.open('xb')as f:f.write((HERE/'witness_notes.md').read_bytes())
    value=dict(schema='m6-039-compact-native-witness-index-v1',status='pass',full_proof=bound,notes=ref(notes),source=ref(__file__),tasks=rows,
        global_independent_oracle=full['global037_independent_canonical_match'],no_new_calls=True)
    out=FOLDER/'CANONICAL_INDEX.json'
    with out.open('x',encoding='utf8',newline='\n')as f:json.dump(value,f,indent=2,allow_nan=False);f.write('\n')
    print(json.dumps(ref(out)))
if __name__=='__main__':main()
