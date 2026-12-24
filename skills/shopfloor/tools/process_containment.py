#!/usr/bin/env python3
"""Fail-closed ownership of a Windows Job Object for a gated child tree.

Windows: CreateJobObject with KILL_ON_JOB_CLOSE; gate stays inert until the
supervisor assigns it to the job and sends START. The job handle is owned
solely by the supervisor. A parent crash closes it in the kernel.
Non-Windows: the child must be started with start_new_session=True; terminate()
then kills its whole process group (killpg). Parent death containment is NOT
claimed there. No silent Windows fallback.

run_contained() is the one-call form for host-run commands: it starts the child
in its own session / Job and kills every descendant when it is done with it.
"""
import contextlib
import ctypes
import os
import queue
import signal
import subprocess
import threading
import time


class ContainmentError(OSError):
    pass


class Stopped(ContainmentError):
    """`stop` взведён: программа и все потомки завершены."""


POLL = 0.05                # сек.: как часто run_contained смотрит на программу, `stop` и новые строки
DRAIN = 5                  # сек.: сколько дочитывать вывод, если его держит ушедший из группы потомок


if os.name == "nt":
    from ctypes import wintypes

    class IO_COUNTERS(ctypes.Structure):
        _fields_ = [(k, ctypes.c_ulonglong) for k in (
            "ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
            "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]

    class BASIC_LIMITS(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", ctypes.c_int64),
            ("PerJobUserTimeLimit", ctypes.c_int64),
            ("LimitFlags", wintypes.DWORD),
            ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t),
            ("ActiveProcessLimit", wintypes.DWORD),
            ("Affinity", ctypes.c_size_t),
            ("PriorityClass", wintypes.DWORD),
            ("SchedulingClass", wintypes.DWORD),
        ]

    class EXTENDED_LIMITS(ctypes.Structure):
        _fields_ = [
            ("BasicLimitInformation", BASIC_LIMITS),
            ("IoInfo", IO_COUNTERS),
            ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t),
            ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    kernel.CreateJobObjectW.restype = wintypes.HANDLE
    kernel.SetInformationJobObject.argtypes = [
        wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    kernel.SetInformationJobObject.restype = wintypes.BOOL
    kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    kernel.AssignProcessToJobObject.restype = wintypes.BOOL
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.CloseHandle.restype = wintypes.BOOL
    kernel.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
    kernel.TerminateJobObject.restype = wintypes.BOOL

    JOB_OBJECT_EXTENDED_LIMIT_INFORMATION = 9
    JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000
    PROCESS_SET_QUOTA = 0x0100
    PROCESS_TERMINATE = 0x0001


class OwnedJob:
    """Close is irrevocable: only its owner may assign/kill/close this job."""

    def __init__(self):
        self.handle = None
        self.pid = None            # POSIX: leader of the group terminate() kills
        if os.name == "nt":
            handle = kernel.CreateJobObjectW(None, None)
            if not handle:
                raise ContainmentError(ctypes.get_last_error(), "CreateJobObjectW failed")
            self.handle = handle
            info = EXTENDED_LIMITS()
            info.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            if not kernel.SetInformationJobObject(
                    handle, JOB_OBJECT_EXTENDED_LIMIT_INFORMATION,
                    ctypes.byref(info), ctypes.sizeof(info)):
                error = ctypes.get_last_error()
                self.close()
                raise ContainmentError(error, "SetInformationJobObject failed")

    @property
    def mode(self):
        return "windows-kill-on-job-close" if os.name == "nt" else "posix-session-only"

    def assign(self, process):
        if os.name != "nt":
            self.pid = process.pid
            return
        if self.handle is None:
            raise ContainmentError("Job Object is closed")
        handle = kernel.OpenProcess(PROCESS_SET_QUOTA | PROCESS_TERMINATE,
                                    False, process.pid)
        if not handle:
            raise ContainmentError(ctypes.get_last_error(), "OpenProcess failed")
        try:
            if not kernel.AssignProcessToJobObject(self.handle, handle):
                raise ContainmentError(ctypes.get_last_error(),
                                       "AssignProcessToJobObject denied; NO execution")
        finally:
            kernel.CloseHandle(handle)

    def terminate(self):
        if os.name != "nt":
            # Only a session leader of its own (not our) group is safe to killpg.
            if self.pid is None or self.pid == os.getpgrp():
                return
            try:
                if os.getpgid(self.pid) != self.pid:
                    return
            except ProcessLookupError:
                pass    # лидер уже убран, а группа жива, пока в ней кто-то есть: её номер никому другому не выдаётся
            try:
                os.killpg(self.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):      # macOS: в группе остались одни зомби
                pass
        elif self.handle is not None:
            if not kernel.TerminateJobObject(self.handle, 23):
                raise ContainmentError(ctypes.get_last_error(), "TerminateJobObject failed")

    def close(self):
        if self.handle is not None:
            kernel.CloseHandle(self.handle)
            self.handle = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()


def _pump(stream, kept, lines):
    for line in stream:
        kept.append(line)
        if lines is not None:
            lines.put(line)


def _feed(stream, text):
    for step in (lambda: stream.write(text), stream.close):    # программа может выйти, не дочитав вход
        with contextlib.suppress(OSError, ValueError):
            step()


def _drain(readers):
    for thread, stream in readers:
        thread.join(DRAIN)
        if not thread.is_alive():                              # закрывать поток, который ещё читают, нельзя: зависнет
            stream.close()


def run_contained(cmd, *, timeout, env=None, cwd=None, text=None, on_line=None, stop=None):
    """subprocess.run for host commands that must not leave descendants behind.

    Captures text output (utf-8, errors replaced). `text` goes to stdin. `on_line` gets each stdout line (no newline)
    while the program runs, in the caller's thread. `stop` is a threading.Event: set it and the tree is killed, then
    Stopped is raised. Returns when the program itself ends, even if a descendant still holds its output. The whole
    process group (POSIX) or Job Object (Windows) is killed every time: after success, on stop and on timeout
    (then TimeoutExpired is raised).
    shortcut: on Windows the child is assigned to the Job right after start, so a
    grandchild spawned in that first instant escapes; upgrade by starting suspended.
    shortcut: a Microsoft Store app (Store Python) started by cmd or sh leaves the Job and survives; no upgrade found,
    run the check with a program that is not from the Store.
    """
    if stop is not None and stop.is_set():
        raise Stopped("остановлено до запуска")
    deadline = None if timeout is None else time.monotonic() + timeout
    lines = None if on_line is None else queue.SimpleQueue()
    out, err = [], []

    def due():
        return (stop is not None and stop.is_set()) or (deadline is not None and time.monotonic() >= deadline)

    def flush(enough=lambda: False):          # только уже пришедшее: при непрерывном выводе очередь не пустеет
        for _ in range(0 if lines is None else lines.qsize()):
            if enough():
                return
            on_line(lines.get().rstrip("\n"))

    with OwnedJob() as job:
        proc = subprocess.Popen(
            cmd, cwd=cwd, env=env, stdin=None if text is None else subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
            start_new_session=(os.name != "nt"))
        readers = [(threading.Thread(target=_pump, args=(stream, kept, queued), daemon=True), stream)
                   for stream, kept, queued in ((proc.stdout, out, lines), (proc.stderr, err, None))]
        try:
            job.assign(proc)
            for thread, _ in readers:
                thread.start()
            if text is not None:
                threading.Thread(target=_feed, args=(proc.stdin, text), daemon=True).start()
            while proc.poll() is None:
                flush(due)
                if stop is not None and stop.is_set():
                    raise Stopped("остановлено")
                if deadline is not None and time.monotonic() >= deadline:
                    raise subprocess.TimeoutExpired(cmd, timeout)
                with contextlib.suppress(subprocess.TimeoutExpired):
                    proc.wait(POLL)
            job.terminate()                                    # потомки не переживают и успех
            _drain(readers)
            flush()
        except BaseException as exc:
            try:
                job.terminate()
            finally:  # a failed terminate must not leave the child running
                proc.kill()
            with contextlib.suppress(subprocess.TimeoutExpired):
                proc.wait(DRAIN)
            _drain([r for r in readers if r[0].ident is not None])
            if isinstance(exc, subprocess.TimeoutExpired):
                raise subprocess.TimeoutExpired(cmd, timeout, output="".join(out), stderr="".join(err)) from None
            raise
    return subprocess.CompletedProcess(cmd, proc.returncode, "".join(out), "".join(err))
