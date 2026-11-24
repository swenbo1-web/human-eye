"""Freeze 036 GUI reuse/asset eligibility; never starts Blender."""
from __future__ import annotations
import ast
import json
from pathlib import Path
import time

import gui


def main():
    output=gui.PRIVATE/'host_preparation'
    output.mkdir(parents=True,exist_ok=False)
    started,cpu=time.perf_counter_ns(),time.process_time_ns()
    support=gui.prepare()
    prior=gui.HERE.parent/'m6_scoped_batch_entry_035'
    prior_refs={name:gui.artifact(prior/name) for name in ('gui.py','gui_worker.py')}
    assert prior_refs['gui.py']['sha256']=='e8e60ad5177fdcd03f053220104498685cf4b5e1dd198d8c7bf65027d8e5975d'
    assert prior_refs['gui_worker.py']['sha256']=='d9863339662078a789f3abdedd0d6f631cae758b22fb2aa4b36ac8aac5704672'
    assert gui.artifact(gui.HERE/'gui_worker.py')['sha256']==prior_refs['gui_worker.py']['sha256']
    for name in ('gui.py','gui_worker.py'):
        ast.parse((gui.HERE/name).read_bytes(),filename=str(gui.HERE/name))
    sources={
        'D48':Path('C:/Users/Administrator/.codex/worktrees/m4-single-pass-acquisition/hefe/verification/scale_diag_001/fixtures/D48.blend'),
        'G60_D12':Path('C:/Users/Administrator/.codex/worktrees/m4-single-pass-acquisition/hefe/verification/scale_diag_001/fixtures/G60_D12.blend'),
        'Yanyite':Path('D:/he_m1_m2_source_region_scoped_measurement_001/slots/YB/native/input.blend'),
    }
    assets={name:gui.artifact(path) for name,path in sources.items()}
    assert {row['sha256']:name for name,row in assets.items()}==gui.ASSET_SHAS
    denied=output/'denied-must-not-exist'
    try:
        gui.Owned(denied,assets['D48'],support,{'cycle_id':gui.CYCLE,'status':'unavailable','token':'fixture'})
    except ValueError as error:
        assert str(error).endswith('explicit_exclusive_window_required')
    else:
        raise AssertionError('GUI launched without available exclusive window')
    assert not denied.exists()
    result={'status':'pass','cycle_id':gui.CYCLE,'raw_root':str(gui.PRIVATE),
        'source_reuse':prior_refs,'current_sources':{name:gui.artifact(gui.HERE/name) for name in ('gui.py','gui_worker.py')},
        'worker_exact035_bytes':True,'adaptation':['external raw root','036 exclusive-window cycle','three fixed asset SHA whitelist','asset label receipt'],
        'normal_addon_exact_bytes':support['addon']['sha256']==gui.ADDON_SHA,
        'support':support,'allowed_assets':assets,'window_guard_before_side_effect':True,
        'source':gui.artifact(__file__),'Blender_started':False,'business_queries':0,
        'actual_new_GUI_qualification':'pending coordinator exclusive window; prior035 actual GUI smoke remains separately referenced',
        'API':{'construct':'gui.Owned(folder, asset_descriptor, gui.prepare(), exclusive_window, deadline_ns=optional)',
            'fields':['pid','host','port','process','workspace','ready','native','config','start_proof'],
            'run':'run(code, timeout_s=30) -> receipt with original addon outer response',
            'close':'original addon execute_code schedules original unregister/stop then GUI quit; Popen/port/source proof'},
        'wall_ns':time.perf_counter_ns()-started,'CPU_ns':time.process_time_ns()-cpu}
    print(json.dumps(gui.save(output/'RESULT.json',result)))


if __name__=='__main__':main()
