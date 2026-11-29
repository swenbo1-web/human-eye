"""Scope actual Windows CPU time to the owned application job and Blender GUI."""
from __future__ import annotations

import ctypes as C
from ctypes import wintypes as W
from time import perf_counter_ns, process_time_ns


def gui_times(process):
    get_times = C.WinDLL("kernel32", use_last_error=True).GetProcessTimes
    get_times.restype = W.BOOL
    get_times.argtypes = [W.HANDLE, *([C.POINTER(W.FILETIME)] * 4)]
    times = [W.FILETIME() for _ in range(4)]
    if not get_times(int(process._handle), *(C.byref(t) for t in times)):
        raise C.WinError(C.get_last_error())
    _, _, kernel, user = (100 * ((t.dwHighDateTime << 32) | t.dwLowDateTime) for t in times)
    return {"pid": process.pid, "exit_code": process.poll(), "user_cpu_ns": user,
            "kernel_cpu_ns": kernel, "cpu_ns": user + kernel}


def install(core, ctl, client, save):
    original_app, close_gui, attempt = ctl.r1.App, client.close_owned, core.attempt

    class AccountedApp(original_app):
        def close(self):
            if self.job is None:
                return super().close()
            old_close = self.job.close

            def close_with_accounting():
                begin = perf_counter_ns()
                try:
                    counts = self.job.accounting()
                    record = {"scope": "application_windows_job_and_inherited_children",
                              "jobs_are_already_reaped": counts["active_processes"] == 0, **counts}
                except OSError as error:
                    record = {"scope": "application_windows_job_and_inherited_children", "error": str(error)}
                finally:
                    old_close()
                save(self.folder / "APP_CPU.json", {**record, "sample_and_close_ns": perf_counter_ns() - begin})

            self.job.close = close_with_accounting
            return super().close()

    def accounted_gui_close(owner, mode):
        try:
            return close_gui(owner, mode)
        finally:
            begin = perf_counter_ns()
            try:
                record = gui_times(owner.process)
            except OSError as error:
                record = {"pid": owner.pid, "error": str(error)}
            save(owner.workspace / "GUI_CPU.json", {"scope": "blender_gui_process_only",
                 **record, "os_time_read_ns": perf_counter_ns() - begin})

    def accounted_attempt(folder, *args):
        began, cpu0 = perf_counter_ns(), process_time_ns()
        try:
            return attempt(folder, *args)
        finally:
            if folder.is_dir():
                save(folder / "CONTROLLER_CPU.json", {"scope": "local_controller_process_during_attempt",
                     "cpu_ns": process_time_ns() - cpu0, "wall_ns": perf_counter_ns() - began,
                     "exclusions": ["remote_model", "children_outside_application_job",
                                    "between_slot_runtime_and_later_scoring"]})

    ctl.r1.App = AccountedApp
    client.close_owned = accounted_gui_close
    core.attempt = accounted_attempt
