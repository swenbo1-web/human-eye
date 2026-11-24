"""One explicitly authorized 035 GUI smoke; no product comparison or geometry solve."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import time
import traceback

import gui


def main(window_path=None,tag='gui_smoke_01'):
    started,cpu=time.perf_counter_ns(),time.process_time_ns()
    window_path=Path(window_path) if window_path is not None else gui.PRIVATE/'WINDOW_gui_smoke_01.json'
    frozen_path=gui.PRIVATE/'inputs/FROZEN.json'
    window=json.loads(window_path.read_bytes());frozen=json.loads(frozen_path.read_bytes())
    assert tag and all(c.isalnum() or c in '_-' for c in tag)
    output=gui.PRIVATE/tag;output.mkdir(exist_ok=False)
    owned=None;errors=[];shutdown=None;qa=None;ping=None
    try:
        support=gui.prepare()
        owned=gui.Owned(output/'native',frozen['asset'],support,window)
        ping=owned.ping()
        assert ping['response']=={'status':'success','result':{'pong':True}}
        code=("import bpy,json,os,sys,hashlib,threading\n"
            "m=sys.modules['blender_mcp'];s=bpy.types.blendermcp_server\n"
            "print(json.dumps({'pid':os.getpid(),'background':bpy.app.background,"
            "'frame':bpy.context.scene.frame_current,'subframe':bpy.context.scene.frame_subframe,"
            "'scale_length':bpy.context.scene.unit_settings.scale_length,'filepath':bpy.data.filepath,"
            "'addon_file':m.__file__,'addon_sha':hashlib.sha256(open(m.__file__,'rb').read()).hexdigest(),"
            "'normal_start_file':s.start.__func__.__code__.co_filename,"
            "'normal_queue_file':s._drain_command_queue.__func__.__code__.co_filename,"
            "'normal_queue_registered':bpy.app.timers.is_registered(s._drain_command_queue),"
            "'server_running':s.running,'thread_ident':threading.get_ident(),"
            "'target_visible':bpy.data.objects['0135bbc4-c6c7-4003-a402-6f2e0283497d'].visible_get(view_layer=bpy.context.view_layer),"
            "'cube_visible':bpy.data.objects['Cube'].visible_get(view_layer=bpy.context.view_layer)}))\n")
        receipt=owned.run(code,timeout_s=30)
        gui.save(output/'READ_ONLY_RECEIPT.json',receipt)
        assert receipt['response']['status']=='success'
        qa=json.loads(receipt['response']['result']['result'])
        assert qa['pid']==owned.pid and qa['background'] is False
        assert qa['frame']==frozen['frame'] and qa['subframe']==frozen['subframe'] and qa['scale_length']==frozen['scale_length']
        assert Path(qa['filepath']).resolve()==Path(owned.config['asset_copy']).resolve()
        assert qa['addon_sha']==gui.ADDON_SHA
        assert Path(qa['addon_file']).resolve()==Path(support['addon']['path']).resolve()
        assert qa['normal_start_file']==qa['normal_queue_file']==qa['addon_file']
        assert qa['server_running']
        assert qa['thread_ident']==owned.ready['main_thread_ident']
        assert qa['target_visible'] is True and qa['cube_visible'] is False
        hidden=gui._hide_owned_windows(owned.pid)
        assert not any(row['visible_after'] for row in hidden)
        gui.save(output/'GUI_EXECUTION.json',{'status':'pass','actual':qa,'hidden_windows':hidden})
    except BaseException as error:
        errors.append({'type':type(error).__name__,'error':str(error),'traceback':traceback.format_exc()})
    finally:
        if owned is not None:
            try:shutdown=owned.close()
            except BaseException as error:
                errors.append({'stage':'close','error':str(error),'traceback':traceback.format_exc()})
                terminal=owned.workspace/'TERMINAL_OWNERSHIP.json'
                shutdown=json.loads(terminal.read_bytes()) if terminal.exists() else None
    result={'status':'pass' if not errors else 'fail','cycle_id':gui.CYCLE,'errors':errors,
        'scope':'actual_normal_GUI_addon_only_no_product_comparison','window':gui.artifact(window_path),
        'input':gui.artifact(frozen_path),'launcher':gui.artifact(gui.__file__),'smoke_script':gui.artifact(__file__),
        'ping':ping,'actual_read_only':qa,'shutdown':shutdown,'owned_PID':owned.pid if owned else None,
        'ordinary_RPCs':owned.sequence if owned else None,'new_Blender_processes':1,
        'wall_ns':time.perf_counter_ns()-started,'CPU_ns':time.process_time_ns()-cpu}
    reference=gui.save(output/'RESULT.json',result)
    print(json.dumps({'status':result['status'],'result':reference,'errors':errors}),flush=True)
    return int(bool(errors))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--window',type=Path)
    parser.add_argument('--tag',default='gui_smoke_01')
    args=parser.parse_args()
    raise SystemExit(main(args.window,args.tag))
