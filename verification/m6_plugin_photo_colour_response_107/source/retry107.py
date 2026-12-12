"""Restore helper path resolution on 107 without modifying frozen material or any code pin."""
import sys
sys.dont_write_bytecode=True
import source107 as release

stage=release.publish106
registry=release.read(release.VAULT/'FREEZE.json')
actual,=[r for r in registry['files'] if release.Path(r['path']).name=='base106.py']
verified=release.check(actual)
assert verified==release.PREV/'base106.py'
prior=stage.pin

def lookup(path):
    if path==release.SCRIPT.parent/'base106.py': return prior(verified)
    return prior(path)

assert not (release.VAULT/'new_001'/'SPAWN.json').exists()
release.put(release.VAULT/'new_001'/'FIRST_ERROR.json',dict(
    fault="FileNotFoundError before Blender spawn, the 106 instrumentation looked for base106.py beside the new render wrapper.",
    frozen_base=actual,release_only_patch=prior(release.Path(__file__)),input=prior(release.VAULT/'new_001'/'TASK.json'),
    scope="Delegate this one helper path to the identical 106 source in the freeze. Same prepared texture, geometry, cameras, probes, selection and evaluation."))
stage.pin=lookup
release.stage('new_002')
a,b=[release.read(release.VAULT/tag/'TASK.json') for tag in ('new_001','new_002')]
assert a['current']==b['current'] and a['texture']['sha256']==b['texture']['sha256']==registry['prepared']['sha256']
release.check_issued('new_002')
