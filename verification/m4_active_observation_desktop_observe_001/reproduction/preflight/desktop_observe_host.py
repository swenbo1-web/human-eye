"""Own one genuine Blender child, or one explicitly offline TCP source replay."""
from pathlib import Path
import json
import shutil
import subprocess
import sys
from time import perf_counter_ns, sleep

HERE = Path(__file__).resolve().parent
PEER = HERE / 'native_peer'
sys.path.insert(0, str(PEER))
import capture_contract as source

BATCH = 'M4-ACTIVE-OBSERVATION-DESKTOP-OBSERVE-001'
FORMAL_LOCATION = 'slots/main/native'
REPLAY_LOCATION = 'preflight/client_qualification/native'
RECOVERY_LOCATION = 'preflight/client_qualification_recovery/native'
FINAL_REPLAY_LOCATION = 'preflight/client_qualification_final/native'
RUNTIME_REPLAY_LOCATION = 'preflight/client_qualification_runtime/native'
SCOPES = ('RAIL', 'h13', 'h14')
WINDOW_NS = 220_000_000_000
NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
RUNNER_SOURCES = (Path(__file__).resolve(), HERE / 'bind_desktop_fixture.py', PEER / 'capture_contract.py',
                  PEER / 'owned_blender_peer.py', PEER / 'replay_peer.py')


def checked(row):
    actual = source.pin(row['path'])
    source.require(actual == row, 'frozen_file_changed/' + actual['path'])
    return Path(actual['path'])


def wait_file(path, process, deadline):
    while perf_counter_ns() < deadline:
        if path.is_file():
            try:
                return source.read(path)
            except (OSError, json.JSONDecodeError):
                pass
        if process.poll() is not None:
            raise RuntimeError('owned_host_exited_before_receipt/' + path.name)
        sleep(.02)
    raise TimeoutError('owned_host_receipt_deadline/' + path.name)


class DesktopHost:
    @classmethod
    def create(cls, root, folder, stage, freeze_sha256=None):
        root = Path(root).resolve(strict=True)
        folder = Path(folder).resolve()
        source.require(root.name == BATCH and root / 'preflight' == HERE, 'wrong_desktop_observe_root')
        locations = {'formal': (FORMAL_LOCATION,), 'qualify': (REPLAY_LOCATION, RECOVERY_LOCATION, FINAL_REPLAY_LOCATION, RUNTIME_REPLAY_LOCATION)}
        source.require(stage in locations and folder in {root / path for path in locations[stage]},
                       'wrong_owned_slot_or_stage')
        if folder == root / RECOVERY_LOCATION:
            original = source.read(HERE / 'client_qualification/RESULT.json')
            source.require(original['stage'] == 'qualify' and original['passed'] is False
                           and original['actual_blender_requested'] is False and original['business_scopes'] == [],
                           'recovery_needs_original_prebusiness_qualification_failure')
        if folder == root / FINAL_REPLAY_LOCATION:
            early = source.read(HERE / 'client_qualification_recovery/RESULT.json')
            transport = source.read(HERE / 'relay_startup_diagnosis/RESULT.json')
            source.require(early['stage'] == 'qualify' and early['passed'] is False
                           and early['actual_blender_requested'] is False and early['business_scopes'] == []
                           and early['failure']['message'] == 'real app catalog does not have six fixed tools'
                           and transport['exit'] == transport['host_launches'] == transport['model_calls'] == 0
                           and checked(transport['stdout']).stat().st_size > 0,
                           'final_replay_needs_original_async_catalog_failure_and_relay_startup_proof')
        if folder == root / RUNTIME_REPLAY_LOCATION:
            previous = HERE / 'client_qualification_final'
            early = source.read(previous / 'RESULT.json')
            replay_close = source.read(previous / 'native/HOST_CLOSED.json')
            collision = source.read(HERE / 'relay_startup_diagnosis/repeat_control/RESULT.json')
            stream_control = source.read(HERE / 'relay_stream_registry_control/RESULT.json')
            source.require(early['stage'] == 'qualify' and early['passed'] is False
                           and early['actual_blender_requested'] is False and early['business_scopes'] == []
                           and replay_close['read_only_replay'] is True and replay_close['events'] == []
                           and collision['first_real_installed_handshake_success'] is True
                           and collision['second_same_owned_spec_exit'] != 0 and collision['second_rx_bytes'] == 0
                           and collision['product_starts_in_repeat'] == collision['host_starts'] == collision['model_calls'] == 0
                           and stream_control['passed'] is True
                           and stream_control['host_starts'] == stream_control['model_calls'] == 0,
                           'stream_replay_needs_closed_predispatch_failure_and_multi_connection_proof')
        source.require(sys.flags.isolated and sys.dont_write_bytecode, 'isolated_launcher_python_required')
        binding_path = HERE / 'fixture/ASSET_BINDING.json'
        binding_pin = source.pin(binding_path)
        binding = source.read(binding_path)
        source.require(binding['passed'] is True and binding['save_count'] == binding['authoring_Blender_starts'] == 0,
                       'old_native_asset_reuse_required')
        main_keys = ('asset', 'ordinary_rail_asset', 'stock', 'scopes', 'proof', 'prior_installation', 'plan',
                     'binder', 'task_arguments', 'replay_python')
        main_inputs = {checked(binding[key]) for key in main_keys}
        pinned_readbacks = {checked(item) for item in binding['prior_fixed_evidence'].values()}
        pinned_readbacks.update(checked(item) for item in binding['raw_captures'].values())
        install = source.read(binding['prior_installation']['path'])
        site = Path(install['installation']['path']).resolve(strict=True)
        source.require(len(install['source_manifest']) == install['runtime_sources'] == 147,
                       'wrong_installed_runtime_source_manifest')
        for entry in install['source_manifest']:
            source.pinned(site / entry['path'], entry['sha256'])
        blender = checked(install['blender'])
        dependency = HERE / 'install_custody/RESULT.json'
        source.require(source.read(dependency)['passed'] is True, 'new_installed_ordinary_identity_custody_required')
        freeze = None
        if stage == 'formal':
            source.require(isinstance(freeze_sha256, str) and len(freeze_sha256) == 64,
                           'formal_needs_explicit_freeze_sha256')
            freeze = source.pinned(HERE / 'FROZEN_FORMAL.json', freeze_sha256)
            decision = source.read(freeze['path'])
            source.require(decision['batch'] == BATCH, 'wrong_frozen_batch')
            pinned = {checked(item) for item in decision['inputs']}
            minimum = set(RUNNER_SOURCES) | main_inputs | pinned_readbacks | {binding_path, dependency}
            source.require(minimum <= pinned, 'missing_owned_host_freeze_inputs')
        else:
            source.require(freeze_sha256 is None and not (root / FORMAL_LOCATION).exists(),
                           'offline_qualification_does_not_touch_formal_slot')
        return cls(folder, stage, binding, binding_pin, installation=install, blender=blender, freeze=freeze)

    def __init__(self, folder, stage, binding, binding_pin, *, installation, blender, freeze):
        self.folder, self.stage = folder, stage
        self.binding, self.binding_pin = binding, binding_pin
        self.installation, self.blender, self.freeze = installation, blender, freeze
        self.process = None
        self.log = None
        self.ready = None
        self.closed = None
        self.scope = SCOPES[0]
        self.controls = []
        self.started = False

    @property
    def pid(self):
        return self.process.pid if self.process is not None else None

    @property
    def port(self):
        return self.ready['port'] if self.ready is not None else None

    def start(self):
        source.require(not self.started, 'owned_host_single_start_only')
        self.started = True
        live = self.stage == 'formal'
        self.folder.mkdir(exist_ok=False)
        self.begin = perf_counter_ns()
        self.deadline = self.begin + WINDOW_NS
        source.save(self.folder / 'HOST_REGISTERED.json', {
            'stage': self.stage, 'binding': self.binding_pin, 'freeze': self.freeze,
            'blender_reservation': live, 'models': 0, 'allowed_scopes': list(SCOPES)})
        try:
            spec = self.folder / 'HOST_SPEC.json'
            source.save(spec, {'asset': self.binding['asset'], 'rail_asset': self.binding['ordinary_rail_asset'],
                              'installation': self.binding['prior_installation'], 'scope_file': self.binding['scopes'],
                              'stock_file': self.binding['stock'], 'host_budget_ns': WINDOW_NS})
            if live:
                for key, name in (('asset', 'input.blend'), ('ordinary_rail_asset', 'ordinary_rail.blend')):
                    actual = self.binding[key]
                    dest = self.folder / name
                    with Path(actual['path']).open('rb') as src, dest.open('xb') as out:
                        shutil.copyfileobj(src, out)
                    dest.chmod(0o444)
                    source.pinned(dest, actual['sha256'])
                argv = [str(self.blender), '--background', '--factory-startup', '--disable-autoexec',
                        str(self.folder / 'ordinary_rail.blend'), '--python-exit-code', '1', '--python',
                        str(PEER / 'owned_blender_peer.py'), '--', str(self.folder), str(spec)]
            else:
                python = checked(self.binding['replay_python'])
                argv = [str(python), '-IB', '-X', 'utf8', str(PEER / 'replay_peer.py'),
                        str(self.folder), str(spec)]
            self.log = (self.folder / ('BLENDER_LOG.bin' if live else 'REPLAY_LOG.bin')).open('xb')
            self.process = subprocess.Popen(argv, cwd=self.folder, stdin=subprocess.DEVNULL,
                                            stdout=self.log, stderr=subprocess.STDOUT, creationflags=NO_WINDOW)
            source.save(self.folder / ('BLENDER_SPAWN.json' if live else 'REPLAY_SPAWN.json'), {
                'pid': self.pid, 'argv': argv, 'started_ns': perf_counter_ns(), 'stage': self.stage})
            self.ready = wait_file(self.folder / 'HOST_READY.json', self.process,
                                   min(self.deadline, perf_counter_ns() + 45_000_000_000))
            actor = self.ready['pid']
            source.require(type(actor) is int and actor > 0 and (not live or actor == self.pid)
                           and self.process.poll() is None and self.ready['initial_scope'] == self.scope
                           and (self.ready.get('read_only_replay') is True) == (not live)
                           and self.ready['asset']['sha256'] == self.binding['asset']['sha256']
                           and self.ready['rail_asset']['sha256'] == self.binding['ordinary_rail_asset']['sha256']
                           and type(self.port) is int and 0 < self.port < 65536 and self.port != 9876,
                           'owned_host_readiness_not_bound_to_child_or_fixture')
            return self.port
        except BaseException as error:
            self._finalize(start_error=type(error).__name__ + ': ' + str(error))
            raise

    def _control(self, operation, scope):
        source.require(self.ready is not None and self.process.poll() is None, 'owned_host_not_running')
        base = self.folder / 'control'
        number = len(self.controls) + 1
        staging = base / f'{number:03d}_TEMP.json'
        request = base / f'{number:03d}_TX.json'
        source.save(staging, {'operation': operation, 'scope': scope})
        staging.replace(request)
        reply = wait_file(base / f'{number:03d}_RX.json', self.process,
                          min(self.deadline, perf_counter_ns() + 25_000_000_000))
        source.require(reply['operation'] == operation and reply['before'] == self.scope and reply['after'] == scope,
                       'owned_host_scope_receipt_mismatch')
        if self.stage == 'formal':
            source.require(reply.get('pid') == self.pid, 'scope_receipt_wrong_blender_process')
            checked(reply['before_capture'])
            checked(reply['after_capture'])
        self.scope = scope
        self.controls.append(reply)
        return reply

    def switch(self, scope):
        current = SCOPES.index(self.scope)
        source.require(current < len(SCOPES) - 1 and scope == SCOPES[current + 1],
                       'owned_host_scope_outside_frozen_itinerary')
        return self._control('switch', scope)

    set_scope = switch

    def _finalize(self, start_error=None):
        if self.closed is not None:
            return self.closed
        if not self.started or not self.folder.is_dir():
            raise RuntimeError('owned_host_was_never_registered')
        began = perf_counter_ns()
        live = self.stage == 'formal'
        error = start_error
        forced = False
        host_close = None
        try:
            if self.process is not None:
                if self.ready is not None and self.process.poll() is None and error is None:
                    self._control('finish', SCOPES[0])
                if error is not None and self.process.poll() is None:
                    self.process.kill()
                    forced = True
                self.process.wait(timeout=25)
                path = self.folder / 'HOST_CLOSED.json'
                if path.is_file():
                    host_close = source.pin(path)
                    body = source.read(path)
                    if live:
                        source.require(body['pid'] == self.pid and body['restored_scope'] == SCOPES[0]
                                       and body['raw_host_geometry_unchanged'] is True and body['failure'] is None
                                       and self.scope == SCOPES[0], 'real_blender_close_not_bound_or_source_changed')
                    else:
                        source.require(body['read_only_replay'] is True and body['closure_requested'] is True
                                       and body['scenario'] == SCOPES[0],
                                       'offline_peer_missing_real_close_or_rail_restore')
                source.require(self.process.returncode == 0 and host_close is not None,
                               'owned_host_close_missing_or_nonzero')
        except BaseException as failure:
            error = error or type(failure).__name__ + ': ' + str(failure)
            if self.process is not None and self.process.poll() is None:
                self.process.kill()
                self.process.wait(timeout=5)
                forced = True
        finally:
            if self.log is not None:
                self.log.close()
        self.closed = {'passed': error is None and host_close is not None, 'stage': self.stage, 'pid': self.pid,
                       'ready_actor_pid': self.ready['pid'] if self.ready else None,
                       'returncode': self.process.returncode if self.process is not None else None,
                       'read_only_close': host_close, 'close_started_ns': began, 'closed_ns': perf_counter_ns(),
                       'host_window_ns': perf_counter_ns() - self.begin, 'forced': forced, 'failure': error,
                       'scope_controls': [row['after'] for row in self.controls],
                       'completed_three_scenario_itinerary': [row['after'] for row in self.controls] ==
                                                              ['h13', 'h14', 'RAIL'],
                       'blender_starts': int(live and self.process is not None), 'model_starts': 0}
        source.save(self.folder / 'HOST_EXIT.json', self.closed)
        return self.closed

    def close(self):
        receipt = self._finalize()
        source.require(receipt['passed'], 'owned_host_failure/' + str(receipt['failure']))
        return receipt

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, kind, value, trace):
        if kind is None:
            self.close()
        else:
            self._finalize()
        return False
