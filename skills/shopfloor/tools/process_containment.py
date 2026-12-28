#!/usr/bin/env python3
"""Fail-closed ownership of a Windows Job Object for a gated child tree.

Windows: CreateJobObject with KILL_ON_JOB_CLOSE; gate stays inert until the
supervisor assigns it to the job and sends START. The job handle is owned
solely by the supervisor. A parent crash closes it in the kernel.
A program from a Windows package (the `python`/`py` aliases of the Store and
PythonManager) and its children are created OUTSIDE the job: those are found
by their parent chain and terminated too (_Descendants).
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
WATCH = 0.01               # сек.: как часто на Windows запоминаются новые потомки программы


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

    class BASIC_INFORMATION(ctypes.Structure):
        _fields_ = [(k, ctypes.c_size_t) for k in (
            "ExitStatus", "PebBaseAddress", "AffinityMask", "BasePriority", "UniqueProcessId",
            "InheritedFromUniqueProcessId")]

    ntdll = ctypes.WinDLL("ntdll")
    ntdll.NtQueryInformationProcess.argtypes = [
        wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.ULONG, ctypes.c_void_p]
    kernel.K32EnumProcesses.argtypes = [ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
    kernel.K32EnumProcesses.restype = wintypes.BOOL
    kernel.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(ctypes.c_uint64)] * 4
    kernel.GetProcessTimes.restype = wintypes.BOOL
    kernel.IsProcessInJob.argtypes = [wintypes.HANDLE, wintypes.HANDLE, ctypes.POINTER(wintypes.BOOL)]
    kernel.IsProcessInJob.restype = wintypes.BOOL
    kernel.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    kernel.QueryFullProcessImageNameW.restype = wintypes.BOOL
    kernel.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
    kernel.TerminateProcess.restype = wintypes.BOOL
    kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel.WaitForSingleObject.restype = wintypes.DWORD

    JOB_OBJECT_EXTENDED_LIMIT_INFORMATION = 9
    JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000
    PROCESS_SET_QUOTA = 0x0100
    PROCESS_TERMINATE = 0x0001
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    SYNCHRONIZE = 0x00100000
    WAIT_TIMEOUT = 0x102


    def _pids():
        size = 4096
        while True:
            found, used = (wintypes.DWORD * size)(), wintypes.DWORD()
            if not kernel.K32EnumProcesses(found, ctypes.sizeof(found), ctypes.byref(used)):
                raise ContainmentError(ctypes.get_last_error(), "K32EnumProcesses failed")
            if used.value < ctypes.sizeof(found):
                return set(found[:used.value // ctypes.sizeof(wintypes.DWORD)])
            size *= 2


    def _look(pid):
        """→ (дескриптор без права завершать, номер родителя, время создания); не открывается — None."""
        handle = kernel.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION | SYNCHRONIZE, False, pid)
        if not handle:
            return None
        info, times = BASIC_INFORMATION(), [ctypes.c_uint64() for _ in range(4)]
        if (ntdll.NtQueryInformationProcess(handle, 0, ctypes.byref(info), ctypes.sizeof(info), None)
                or not kernel.GetProcessTimes(handle, *map(ctypes.byref, times))):
            kernel.CloseHandle(handle)
            return None
        return handle, info.InheritedFromUniqueProcessId, times[0].value


    class _Descendants:
        """Потомки программы по цепочке родителей — то, чего не держит Job.

        Программу из пакета Windows (псевдонимы `python`, `py` из Store и PythonManager) и её детей Windows создаёт вне
        Job родителя, и добавить их туда потом нельзя (отказ доступа). Родитель у них при этом настоящий: поток раз в
        WATCH запоминает новых потомков, `kill` завершает всех. Дескриптор держится до `close`, поэтому номер
        вышедшего родителя не достанется другому процессу.
        shortcut: потомок процесса, который появился и вышел между двумя опросами, не найден; надёжнее только
        отладчик (DEBUG_PROCESS).
        """

        def __init__(self, job, pid):
            self.job, self.seen, self.outside, self.killed = job, set(), set(), False
            root = _look(pid)
            self.found = {} if root is None else {pid: (root[0], root[2])}
            self.done = threading.Event()
            self.thread = threading.Thread(target=self._watch, daemon=True)
            self.thread.start()

        def _watch(self):
            while not self.done.is_set():
                pids = _pids()
                self._add(pids - self.seen)
                self.seen = pids
                time.sleep(WATCH)

        def _add(self, pids):
            rest = {pid: row for pid in pids - self.found.keys() for row in [_look(pid)] if row}
            while True:                                    # ребёнок может стоять в списке раньше родителя
                mine = [pid for pid, (_, parent, born) in rest.items()
                        if parent in self.found and born >= self.found[parent][1]]
                if not mine:
                    break
                for pid in mine:
                    handle, _, born = rest.pop(pid)
                    self.found[pid] = handle, born
                    self._note(handle)
            for handle, _, _ in rest.values():
                kernel.CloseHandle(handle)

        def _note(self, handle):
            inside = wintypes.BOOL()
            if not kernel.IsProcessInJob(handle, self.job, ctypes.byref(inside)) or inside.value:
                return
            path, size = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
            known = kernel.QueryFullProcessImageNameW(handle, 0, path, ctypes.byref(size))
            name = os.path.basename(path.value) if known else "?"
            if name.lower() != "conhost.exe":             # окно консоли Windows создаёт сама
                self.outside.add(name)

        def _stop(self):
            self.done.set()
            self.thread.join()

        def kill(self):
            """Завершает всех найденных, пока находятся новые. Уцелел хоть один — ContainmentError."""
            self._stop()
            deadline = time.monotonic() + DRAIN
            while True:
                before = len(self.found)
                self._add(_pids())
                alive = {pid: h for pid, (h, _) in self.found.items() if kernel.WaitForSingleObject(h, 0) == WAIT_TIMEOUT}
                for pid in alive:                          # номер занят нашим дескриптором: это тот же процесс
                    victim = kernel.OpenProcess(PROCESS_TERMINATE, False, pid)
                    if victim:
                        kernel.TerminateProcess(victim, 23)
                        kernel.CloseHandle(victim)
                left = [h for h in alive.values()
                        if kernel.WaitForSingleObject(h, int(1000 * max(0, deadline - time.monotonic()))) == WAIT_TIMEOUT]
                if left:
                    raise ContainmentError("не удалось завершить процессы проверки (%d) — они ещё работают" % len(left))
                if len(self.found) == before:
                    self.killed = True
                    return

        def close(self):
            self._stop()
            for handle, _ in self.found.values():
                kernel.CloseHandle(handle)
            self.found = {}


class OwnedJob:
    """Close is irrevocable: only its owner may assign/kill/close this job."""

    def __init__(self):
        self.handle = None
        self.pid = None            # POSIX: leader of the group terminate() kills
        self.tree = None           # Windows: потомки, в том числе вне Job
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
        self.tree = _Descendants(self.handle, process.pid)

    @property
    def escaped(self):
        """Имена программ из дерева, которые Job не держал (пакет Windows); их завершает `terminate`."""
        return sorted(self.tree.outside) if self.tree else []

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
            if self.tree:
                self.tree.kill()

    def close(self):
        if self.handle is None:
            return
        try:
            if self.tree:
                if not self.tree.killed:       # не звали terminate: вне Job закрытие описателя никого не завершит
                    with contextlib.suppress(ContainmentError):
                        self.tree.kill()
                self.tree.close()
        finally:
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
    """→ весь вывод дочитан; False — его ещё держит процесс, которого завершить не смогли."""
    ended = True
    for thread, stream in readers:
        thread.join(DRAIN)
        if thread.is_alive():                                  # закрывать поток, который ещё читают, нельзя: зависнет
            ended = False
        else:
            stream.close()
    return ended


HELD = "вывод программы всё ещё держит процесс, вышедший из-под защиты, — он работает; найди и заверши его сам"


def run_contained(cmd, *, timeout, env=None, cwd=None, text=None, on_line=None, stop=None):
    """subprocess.run for host commands that must not leave descendants behind.

    Captures text output (utf-8, errors replaced). `text` goes to stdin. `on_line` gets each stdout line (no newline)
    while the program runs, in the caller's thread. `stop` is a threading.Event: set it and the tree is killed, then
    Stopped is raised. Returns when the program itself ends, even if a descendant still holds its output. The whole
    process group (POSIX) or Job Object (Windows) is killed every time: after success, on stop and on timeout
    (then TimeoutExpired is raised). On Windows the descendants that are not in the Job (packaged apps, see
    _Descendants) are killed by their parent chain; `.escaped` of the result names them. If something survived and
    still holds the output — ContainmentError: it is never reported as killed.
    shortcut: a descendant outside the Job survives when its parent lived shorter than WATCH, or when the caller
    itself is killed; run the check with a program that is not a Windows package.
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
            if not _drain(readers):
                raise ContainmentError(HELD)
            flush()
            escaped = job.escaped
        except BaseException as exc:
            try:
                job.terminate()
            finally:  # a failed terminate must not leave the child running
                proc.kill()
            with contextlib.suppress(subprocess.TimeoutExpired):
                proc.wait(DRAIN)
            ended = _drain([r for r in readers if r[0].ident is not None])
            if not ended and isinstance(exc, (subprocess.TimeoutExpired, Stopped)):
                raise ContainmentError(HELD) from exc
            if isinstance(exc, subprocess.TimeoutExpired):
                raise subprocess.TimeoutExpired(cmd, timeout, output="".join(out), stderr="".join(err)) from None
            raise
    done = subprocess.CompletedProcess(cmd, proc.returncode, "".join(out), "".join(err))
    done.escaped = escaped
    return done
