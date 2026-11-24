"""035 GUI startup only; the pinned add-on serves every business command itself."""
from __future__ import annotations

import ctypes
from ctypes import wintypes
import hashlib
import json
import os
from pathlib import Path
import sys
import threading
import time
import traceback
import types


def save(path, value):
    with Path(path).open('x', encoding='utf8', newline='\n') as stream:
        json.dump(value, stream, ensure_ascii=False, allow_nan=False, indent=2)
        stream.write('\n')


def hide_windows():
    """Hide only windows of this expressly owned Blender PID."""
    user = ctypes.WinDLL('user32', use_last_error=True)
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user.EnumWindows.argtypes = [callback_type, wintypes.LPARAM]
    user.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user.IsWindowVisible.argtypes = [wintypes.HWND]
    rows = []
    @callback_type
    def inspect(hwnd, _):
        process = wintypes.DWORD()
        user.GetWindowThreadProcessId(hwnd, ctypes.byref(process))
        if process.value == os.getpid():
            before = bool(user.IsWindowVisible(hwnd))
            user.ShowWindow(hwnd, 0)
            rows.append({'hwnd': int(hwnd), 'visible_before': before,
                         'visible_after': bool(user.IsWindowVisible(hwnd))})
        return True
    user.EnumWindows(inspect, 0)
    return rows


def main(config_path):
    import bpy
    config = json.loads(Path(config_path).read_bytes())
    workspace = Path(config['workspace'])
    try:
        if bpy.app.background:
            raise RuntimeError('035 requires the actual GUI event loop')
        if time.perf_counter_ns() >= config['deadline_ns']:
            raise RuntimeError('035 original owned deadline expired before startup')
        if Path(bpy.data.filepath).resolve() != Path(config['asset_copy']).resolve():
            raise RuntimeError('035 GUI opened an unexpected file')
        for name in ('asset', 'asset_copy'):
            if hashlib.sha256(Path(config[name]).read_bytes()).hexdigest() != config['asset_sha256']:
                raise RuntimeError('035 asset bytes changed before startup')
        addon = Path(config['addon']['path'])
        raw = addon.read_bytes()
        if hashlib.sha256(raw).hexdigest() != config['addon']['sha256']:
            raise RuntimeError('035 copied add-on source changed')
        hidden = hide_windows()
        # Compile the exact verified bytes; registration and all server methods
        # below remain the installed standard add-on's unmodified implementation.
        module = types.ModuleType('blender_mcp')
        module.__file__ = str(addon)
        module.__package__ = ''
        sys.modules[module.__name__] = module
        exec(compile(raw, str(addon), 'exec'), module.__dict__)
        module.register()
        scene = bpy.context.scene
        scene.blendermcp_auto_start_server = False
        scene.blendermcp_port = config['port']
        bpy.types.blendermcp_server = module.BlenderMCPServer(host='127.0.0.1', port=config['port'])
        outcome = bpy.ops.blendermcp.start_server()
        server = bpy.types.blendermcp_server
        if (outcome != {'FINISHED'} or not server.running or server.socket is None
                or server.socket.getsockname() != ('127.0.0.1', config['port'])):
            raise RuntimeError('035 ordinary add-on did not start its real listener')
        save(workspace/'READY.json', {'schema': '035-owned-gui-addon-v1', 'pid': os.getpid(),
            'host': '127.0.0.1', 'port': config['port'], 'background': bool(bpy.app.background),
            'asset_copy': bpy.data.filepath, 'frame': scene.frame_current, 'subframe': scene.frame_subframe,
            'scale_length': scene.unit_settings.scale_length, 'deadline_ns': config['deadline_ns'],
            'main_thread_ident': threading.get_ident(), 'server_thread_ident': server.server_thread.ident,
            'addon_source': config['addon'], 'compiled_exact_source_sha256': hashlib.sha256(raw).hexdigest(),
            'addon_protocol_version': module.ADDON_PROTOCOL_VERSION,
            'normal_start_operator': 'bpy.ops.blendermcp.start_server',
            'normal_queue_type': type(server.command_queue).__module__+'.'+type(server.command_queue).__name__,
            # Blender looks up the newly-created bound method object here. Its
            # false result does not establish that the method registered inside
            # the original start() is absent. The external queued ping and
            # execute_code main-thread receipt establish actual service.
            'normal_queue_new_bound_method_lookup': bool(bpy.app.timers.is_registered(server._drain_command_queue)),
            'ordinary_queue_roundtrip_required': True, 'hidden_windows': hidden,
            'ready_ns': time.perf_counter_ns()})
        # A thread never touches bpy. A hung or abandoned auxiliary process may
        # not survive its original maximum window; this is terminal failure.
        def deadline_watchdog():
            while True:
                remaining = (config['deadline_ns']-time.perf_counter_ns())/1e9
                if remaining <= 0:
                    os._exit(124)
                time.sleep(min(.2, remaining))
        threading.Thread(target=deadline_watchdog, daemon=True, name='035-owned-deadline').start()
        def hide_after_event_loop():
            save(workspace/'GUI_HIDDEN.json', {'pid': os.getpid(), 'at_ns': time.perf_counter_ns(),
                                             'windows': hide_windows()})
            return None
        bpy.app.timers.register(hide_after_event_loop, first_interval=.05)
    except BaseException as error:
        save(workspace/'START_FAILURE.json', {'type': type(error).__name__, 'error': str(error),
            'traceback': traceback.format_exc(), 'pid': os.getpid(), 'at_ns': time.perf_counter_ns()})
        raise


if __name__ == '__main__':
    args = sys.argv[sys.argv.index('--')+1:]
    if len(args) != 1:
        raise ValueError('035 startup expects one private config path')
    main(args[0])
