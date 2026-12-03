"""Assemble a private platform bundle and bind its ordinary installed MCP entry."""
import argparse
import json
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE.parent))
from run_bvh_live_051 import check, installed, save, sha


def assemble(root, baseline):
    version = '9.7.2+native062'
    release = root/'install'/'.human-eye'/'releases'/version
    admin, site = release/'admin', release/'site-packages'
    entry, old = installed(baseline)
    python = old['dependency_python']
    binary = root/'binary'/'_human_eye_kernels.pyd'
    pin = runpy.run_path(str(REPO/'human_eye_plugin/_native_kernels.py'))['NATIVE_SHA256']
    check(sha(binary)==pin, 'native binary does not match the source pin')
    build = root/'install'/'build'
    subprocess.run([python,'-I','-B',str(REPO/'verification/build_candidate_release.py'),
                    '--output',str(build),'--version',version],check=True)
    record = json.loads((build/'BUILD.json').read_bytes())
    pkg = next(v for v in record['artifacts'] if v['file'].endswith('.whl'))
    wheel = build/pkg['file']
    helpers = runpy.run_path(str(REPO/'verification/build_candidate_release.py'))
    check(sha(wheel)==pkg['sha256'] and helpers['verify_wheel'](wheel.read_bytes())==record['wheel'],'wheel')
    site.mkdir(parents=True)
    with ZipFile(wheel) as archive:
        archive.extractall(site)
    manifest = record['runtime_identity']['source_files']
    old_files = {r['path']:r['sha256'] for r in old['source_files']}
    new_files = {r['path']:r['sha256'] for r in manifest}
    check({p for p in old_files.keys()|new_files.keys() if old_files.get(p)!=new_files.get(p)} ==
          {'human_eye_plugin/'+s+'.py' for s in ('_native_kernels','_surface_proximity_032','surface_proximity','attention_raster')},
          'unexpected runtime source difference')
    check(all(sha(site/p)==h==sha(REPO/p) for p,h in new_files.items()), 'installed sources')
    native = release/'native'/binary.name
    native.parent.mkdir()
    shutil.copyfile(binary,native)
    source = record['runtime_identity']['source_sha256']
    identity = dict(old['identity'],source_sha256=source,build_id='sha256:'+source,distribution_version=version)
    launcher = entry.read_bytes()
    for a,b in [(old['identity']['source_sha256'],source),(old['identity']['distribution_version'],version),
                ('len(manifest) != 147','len(manifest) != 148'),('fixed 147-file','fixed 148-file')]:
        check(a.encode() in launcher,'launcher template')
        launcher = launcher.replace(a.encode(),b.encode())
    admin.mkdir()
    (admin/entry.name).write_bytes(launcher)
    shutil.copyfile(entry.with_name('installed_release.py'),admin/'installed_release.py')
    binding = dict(old,target_release=str(release),site_packages=str(site),identity=identity,
                   launcher_sha256=sha(admin/entry.name),source_files=manifest)
    save(admin/'RUNTIME_BINDING.json',binding)
    proof=json.loads(subprocess.check_output([python,'-I','-B',str(admin/entry.name),'identity']))
    check(proof['runtime_identity']['source_sha256']==source,'controlled launch')
    info=dict(platform='cp312-win_amd64',python_wheel=pkg,native_sha256=pin,native_bytes=native.stat().st_size,
              source_sha256=source,entry_sha256=sha(admin/entry.name),release=str(release))
    bundle=root/'human_eye_native062_cp312_win_amd64.zip'
    bundle.write_bytes(helpers['archive_bytes']({'wheel/'+wheel.name:wheel.read_bytes(),'native/'+binary.name:binary.read_bytes(),
                       'CONTENTS.json':json.dumps({k:v for k,v in info.items() if k!='release'},indent=2).encode()}))
    save(root/'INSTALL.json',dict(info,bundle_sha256=sha(bundle),bundle=str(bundle)))


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('root',type=Path)
    ap.add_argument('baseline',type=Path)
    args=ap.parse_args()
    assemble(args.root.resolve(),args.baseline.resolve())
