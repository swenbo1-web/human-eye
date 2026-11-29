"""Experimental typed native scope selection ahead of the verified stock Blender worker."""
from hashlib import sha256
import importlib.util
import json
import os
from pathlib import Path
import sys
from time import perf_counter_ns


def checked_file(path, digest):
    blob = path.read_bytes()
    if sha256(blob).hexdigest() != digest:
        raise RuntimeError('fixture worker input drift')
    return blob


def emit(value):
    sys.stdout.write('HUMAN_EYE_RPC:' + json.dumps(value, ensure_ascii=True, allow_nan=False,
                                                  separators=(',', ':')) + '\n')
    sys.stdout.flush()


def private_scope_commands(original, scopes):
    import bpy

    def identify():
        return [bpy.context.scene.name, bpy.context.view_layer.name]

    if identify()!=scopes['a06']:
        raise RuntimeError('fixture did not open in a06')
    for line in original:
        try:
            packet = json.loads(line)
        except (ValueError, RecursionError):
            yield line
            continue
        if type(packet) is not dict or packet.get('command')!='harness_select_fixture_scope':
            yield line
            continue
        request_id = packet.get('id')
        try:
            params = packet.get('params')
            if type(request_id) is not int or type(params) is not dict or set(params)!={'scenario'}:
                raise ValueError('invalid private fixture scope selection')
            name = params['scenario']
            if type(name) is not str or name not in scopes:
                raise ValueError('unknown private fixture scope')
            scene_name, layer_name = scopes[name]
            window = bpy.context.window
            scene = bpy.data.scenes[scene_name]
            if len(scene.view_layers)!=1 or scene.view_layers[0].name!=layer_name or window is None:
                raise ValueError('native fixture scope drift')
            before=identify()
            start=perf_counter_ns()
            window.scene=scene
            bpy.context.view_layer.update()
            closed=perf_counter_ns()
            after=identify()
            if after!=scopes[name]:
                raise RuntimeError('native fixture scope switch did not take effect')
            emit({'id':request_id,'result':{'scenario':name,'before':before,'after':after,
                 'started_ns':start,'closed_ns':closed,'native_pid':os.getpid()}})
        except (ValueError, RuntimeError, KeyError) as exc:
            emit({'id':request_id,'error':{'type':type(exc).__name__,'message':str(exc),
                                         'mutation_uncertain':False}})


def main(argv):
    if len(argv)!=1:
        raise SystemExit('Expect exactly the installed product root')
    sys.dont_write_bytecode=True
    root=Path(argv[0]).resolve(strict=True)
    manifest=json.loads(checked_file(Path(os.environ['HE_ITERATIVE_CUSTODY']),
                                       os.environ['HE_ITERATIVE_CUSTODY_SHA256']))
    if root!=Path(manifest['installation']['path']).resolve(strict=True):
        raise RuntimeError('unexpected native product root')
    source=manifest['source_manifest']
    checks={row['path']:row['sha256'] for row in source}
    relative='human_eye_plugin/verified_source_loader.py'
    path=root/relative
    name='human_eye_fixture_worker_verified_loader'
    spec=importlib.util.spec_from_file_location(name,path)
    helper=importlib.util.module_from_spec(spec)
    exec(compile(checked_file(path,checks[relative]),str(path),'exec',dont_inherit=True),helper.__dict__)
    scopes=json.loads(checked_file(Path(os.environ['HE_ITERATIVE_SCOPES']),
                                     os.environ['HE_ITERATIVE_SCOPES_SHA256']))
    original=sys.stdin
    sys.stdin=private_scope_commands(original,scopes)
    try:
        stock_worker=root/'human_eye_plugin/blender_worker.py'
        program=helper.worker_expression(root,stock_worker,source)
        exec(compile(program,str(stock_worker),'exec',dont_inherit=True),{})
    finally:
        sys.stdin=original


if __name__=='__main__':
    main(sys.argv[sys.argv.index('--')+1:])
