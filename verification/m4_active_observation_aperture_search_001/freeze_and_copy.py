"""Freeze same-asset product proof, ordinary rail, and physical recovery gates."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

def read(p):
    return json.loads(p.read_bytes())

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('root',type=Path)
p.add_argument('evidence',type=Path)
p.add_argument('--probe',default='real_entry_probe_final_final')
p.add_argument('--qualification',default='production_replay_qualification_final')
p.add_argument('--offline-a',default='OFFLINE_FULL_CASE_QUALIFICATION_A.json')
p.add_argument('--offline-b',default='OFFLINE_FULL_CASE_QUALIFICATION_AB.json')
args=p.parse_args()
root,repo=(x.resolve(strict=True) for x in (args.root,args.evidence))
here=repo/'verification/m4_active_observation_aperture_search_001'
pre=root/'preflight'
fixture=pre/'fixture'
earlier=root.parent/'M4-ACTIVE-OBSERVATION-TESSELLATED-OCCLUSION-001'
probe=pre/args.probe
qual=pre/args.qualification
builder_binding=read(fixture/'ASSET_BINDING.json')
rail=Path(builder_binding['ordinary_rail_asset']['path']).resolve(strict=True)
assert sha256(rail.read_bytes()).hexdigest()=='f5469ae84503fdad436f2d6dd86efaa6666f1af1fb80ef9b38af15cbc1ece8ce'
code=sorted(here.glob('*.py'))+[here/'INSTALL_AND_USE.md']
assert {'grade.py','aperture_oracle.py','real_mcp.py','report.py','seal.py','regression.py'}.issubset({x.name for x in code})
paths=[
      *(x for x in code if x.name!='freeze.py'),rail,
      *(fixture/k for k in ('ASSET_BINDING.json','main.blend','STOCK_CAPTURE_INDEX.json','SCENE_LAYERS.json',
                             'PAIR_GEOMETRY.json','TRUTH.json','REQUESTS.json','CURRENT_SOURCE.json','PRIOR_SOURCE_CUSTODY.json')),
      *sorted((fixture/'stock_capture').glob('*.json')),
      *(pre/x for x in ('installed_regression_baseline/RESULT.json','PRODUCER_CAPTURE_AB_PROOF.json',
                        'ARCHIVED_INSTALLED_AB_AUDIT_final02.json','aperture_calibration/CAPTURE.json','aperture_calibration/RESULT.json',
                        'aperture_calibration/ADMISSION.json','product_controls/VERIFY_ORIGINAL_CONTOUR.json',
                        'product_controls/TESSELLATION_BOUNDARIES.json','product_controls/ORIGINAL_INDEX_LIMITS.json',
                        'product_controls/PRODUCT_DEV_ACCOUNTING.json','product_controls/verify_original_contour.py',
                        'product_controls/check_original_index_limits.py','product_controls/independent_depth.py')),
      *(probe/x/y for x in 'AB' for y in ('AT_APPOINTMENT.json','WIRE_INDEX.json')),
      *(qual/x/y for x in 'AB' for y in ('RESULT.json','WIRE_INDEX.json','DISCOVERY_BINDINGS.json',
                                        'IMAGE_REOPEN.json','HOST_EXIT.json')),
      *(pre/'native_peer_bootstrap'/x/'RESULT.json' for x in 'AB'),
      *(earlier/'postflight/frozen_sources/verification/m4_active_observation_tessellated_occlusion_001'/n
           for n in ('grade.py','tessellation_oracle.py','regression.py')),
      *(root.parent/'M4-ACTIVE-OBSERVATION-DENSE-SCOPE-001'/
        'postflight/frozen_sources/verification/m4_active_observation_dense_scope_001'/n
           for n in ('grade.py','dense_scope_oracle.py','regression.py')),
      *(root.parent/'M4-ACTIVE-OBSERVATION-CROSS-PLANE-001'/
        'postflight/frozen_sources/verification/m4_active_observation_cross_plane_001'/n
           for n in ('grade.py','cross_plane_oracle.py','regression.py')),
      *(root.parent/'M4-NEAREST-FOCUS-OCCLUDER-EDGE-VIEW-001'/
        'postflight/frozen_sources/verification/m4_nearest_focus_occluder_edge_view_001'/n for n in ('regression.py',)),

]
archive_audit=read(pre/'ARCHIVED_INSTALLED_AB_AUDIT_final02.json')
assert archive_audit['passed']
gate=[pre/args.offline_a,pre/args.offline_b,
      *(probe/a/'RESULT.json' for a in 'AB'),pre/'installed_regression_final/RESULT.json',*paths]
for f in gate:
    assert f.is_file(), f
for arm in 'AB':
    entry=read(qual/arm/'RESULT.json')
    assert entry['passed'] and entry['replay_only'] and not entry['blender_started'] and entry['model']==0
    assert entry['actual_business_calls']==12 and entry['public_wire_calls']==16 and entry['originals_reopened']==6
    source=read(pre/'native_peer_bootstrap'/arm/'RESULT.json')
    assert source['passed'] and source.get('blender_background_started',0)==0
for state in ('rehearse','baseline'):
    subprocess.run([sys.executable,'-IB','-X','utf8',str(here/'freeze.py'),str(root),state,*map(str,gate)],check=True)
data=read(pre/'FROZEN_BASELINE.json')
directory=root/'postflight/frozen_sources'
directory.mkdir(parents=True)
index={}
for row in data['inputs']:
    f=Path(row['path']).resolve(strict=True)
    if f.suffix.lower() not in ('.py','.md'):
        continue
    raw=f.read_bytes()
    assert sha256(raw).hexdigest()==row['sha256']
    key=(f.relative_to(repo) if f.is_relative_to(repo) else f.relative_to(root) if f.is_relative_to(root)
         else Path('prior_dependencies')/f.relative_to(root.parent))
    target=directory/key
    target.parent.mkdir(exist_ok=True,parents=True)
    target.write_bytes(raw)
    index[key.as_posix()]=row
(directory/'INDEX.json').write_text(json.dumps(index,indent=2,sort_keys=True)+'\n',encoding='utf8')

