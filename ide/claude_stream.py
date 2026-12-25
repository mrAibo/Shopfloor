"""Обмен с Claude Code — один модуль для пробы и исполнителя (spec §5.4), перенесён из probe.py.

`claude -p` с потоком stream-json в обе стороны (протокол Agent SDK). Разрешения на запуск здесь не проверяются:
это делает `executors/claude.py`, а проба — отдельная команда, которую начинает только пользователь.
"""
import contextlib
import json
import os
import queue
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "shopfloor" / "tools"))

import land_guard  # noqa: E402
import process_containment  # noqa: E402

LIVE = set()                      # запущенные деревья процессов: по Ctrl+C проба гасит все
STOP = threading.Event()          # взводит только проба


class StreamError(Exception):
    pass


def child_env(keep=()):
    """Окружение программы: без ключей (как у проверки, и `SHOPFLOOR_HOME`) и без переменных самого Claude Code —
    IDE могли запустить из его сессии. `keep` — ключ своего провайдера."""
    env, _ = land_guard.clean_env(keep)
    for name in list(env):
        up = name.upper()
        if (up.startswith("CLAUDE_CODE_") or up == "CLAUDECODE") and up not in ("CLAUDE_CODE_GIT_BASH_PATH", *keep):
            del env[name]
    env["CLAUDE_CODE_DISABLE_ADVISOR_TOOL"] = "1"            # advisor — вторая, дорогая модель мимо разрешения
    return env


class Child:
    """Программа вместе с потомками."""

    def __init__(self, cmd, cwd, env):
        if STOP.is_set():
            raise StreamError("прервано")
        self.job = process_containment.OwnedJob()
        self.proc = subprocess.Popen(cmd, cwd=str(cwd), env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE, start_new_session=os.name != "nt")
        try:
            self.job.assign(self.proc)
        except BaseException:
            self.proc.kill()
            raise
        LIVE.add(self)

    def stop(self):
        try:
            self.job.terminate()
        except OSError:
            pass
        finally:
            self.proc.kill()
            try:
                self.proc.wait(5)
            except subprocess.TimeoutExpired:
                pass
            self.job.close()
            LIVE.discard(self)


def run_cli(cmd, cwd, env, text="", timeout=60):
    """→ (код, stdout, stderr); код None — вышло время, дерево процессов убито."""
    child = Child(cmd, cwd, env)
    try:
        try:
            out, err = child.proc.communicate(text.encode("utf-8"), timeout=timeout)
            code = child.proc.returncode
        except subprocess.TimeoutExpired:
            child.stop()
            code = None
            try:
                out, err = child.proc.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                out, err = b"", b""
    finally:
        child.stop()
    return code, out.decode("utf-8", "replace"), err.decode("utf-8", "replace")


def last_line(text):
    lines = [x.strip() for x in text.splitlines() if x.strip()]
    return lines[-1][:200] if lines else ""


def json_line(line):
    try:
        value = json.loads(line)
    except ValueError:
        return None
    return value if isinstance(value, dict) else None


def command(path, model, budget, effort=None, add_dir=None, settings=None, resume=None):
    """Строка запуска сессии: ручной режим, без личных настроек и MCP."""
    cmd = [path, "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
           "--permission-prompt-tool", "stdio", "--permission-mode", "manual", "--setting-sources", "project",
           "--strict-mcp-config", "--model", model]
    for flag, value in (("--max-budget-usd", budget), ("--effort", effort), ("--add-dir", add_dir),
                        ("--settings", settings), ("--resume", resume)):
        if value:
            cmd += [flag, str(value)]
    return cmd


class Session:
    """Открытая сессия. `permit(инструмент, данные)` решает запросы разрешения: ("allow", данные), ("deny", причина)
    или None — оставить без ответа. `log` — начало имён файлов сырого потока; без него поток не сохраняется."""

    turn_timeout, quiet, poll = 300, 120, 0.5
    # quiet: сек. тишины после result, чья фоновая задача закрылась позже него; меньше нельзя: первый блок нового
    # хода после субагента генерируется и дольше 30 с

    def __init__(self, cmd, cwd, env, permit, log=None):
        self.permit, self.log, self.writer = permit, log, None
        self.init, self.eof, self.tools = None, False, []
        self.pending, self.ended, self.results = set(), {}, 0     # субагенты: живые и чем кончились; число result
        self.returned, self.held, self.heard = set(), None, 0     # tool_result; промежуточный result и когда слышали
        self.lines, self.errors = queue.Queue(), []
        self.child = Child(cmd, cwd, env)
        self.readers = [threading.Thread(target=t, daemon=True) for t in (self._read_out, self._read_err)]
        for thread in self.readers:                           # stderr — своим потоком, иначе полный буфер остановит программу
            thread.start()

    def initialize(self):
        """Первое сообщение протокола; ответ на него — `control_response`."""
        self.send({"type": "control_request", "request_id": "init", "request": {"subtype": "initialize", "hooks": None}})

    def _log(self, suffix):
        return open(str(self.log) + suffix, "ab") if self.log else contextlib.nullcontext()

    def _read_out(self):
        try:
            with self._log(".jsonl") as log:
                for line in self.child.proc.stdout:
                    if log:
                        log.write(line)
                    self.lines.put(line.decode("utf-8", "replace"))
        except (OSError, ValueError):
            pass
        self.lines.put(None)

    def _read_err(self):
        try:
            with self._log(".err") as log:
                for line in self.child.proc.stderr:
                    if log:
                        log.write(line)
                    self.errors = (self.errors + [line.decode("utf-8", "replace")])[-20:]
        except (OSError, ValueError):
            pass

    def send(self, message):
        try:
            self.child.proc.stdin.write((json.dumps(message, ensure_ascii=False) + "\n").encode("utf-8"))
            self.child.proc.stdin.flush()
        except (OSError, ValueError):
            pass                                              # программа уже закрылась: это увидит чтение

    def say(self, text):
        self.held = None
        self.send({"type": "user", "message": {"role": "user", "content": text}, "parent_tool_use_id": None,
                   "session_id": ""})

    def say_later(self, text):
        """`say` своим потоком: большое задание программе, которая не читает, не должно останавливать часы."""
        self.writer = threading.Thread(target=self.say, args=(text,), daemon=True)
        self.writer.start()

    def writing(self):
        return bool(self.writer and self.writer.is_alive())

    def interrupt(self):
        self.send({"type": "control_request", "request_id": "stop-%d" % time.monotonic_ns(),
                   "request": {"subtype": "interrupt"}})

    def read(self, timeout):
        """Следующее событие; None — тихо; {"type": "eof"} — программа закрыла вывод. Запросы к нам обслуживаются тут."""
        if STOP.is_set():
            raise StreamError("прервано")
        if not self.eof:
            try:
                line = self.lines.get(timeout=max(timeout, 0.01))
            except queue.Empty:
                if not (self.held and not self.pending and time.monotonic() - self.heard >= self.quiet):
                    return None
                held, self.held = self.held, None             # нового хода нет: этот result и был последним
                return held
            self.heard = time.monotonic()
            if line is not None:
                event = json_line(line)
                if event:
                    self._handle(event)
                return event
            self.eof = True
        return {"type": "eof"}

    def _handle(self, event):
        kind = event.get("type")
        if kind == "system" and event.get("subtype") == "init":
            self.init = event
        elif kind == "system" and event.get("subtype") == "task_started":
            if event.get("task_type") in ("local_agent", "local_workflow"):     # фоновая оболочка может не кончиться
                self.pending.add(event.get("task_id"))
        elif kind == "system" and event.get("subtype") in ("task_notification", "task_updated"):
            status = (event if event["subtype"] == "task_notification" else event.get("patch") or {}).get("status")
            if event["subtype"] == "task_notification" or status in ("completed", "failed", "stopped", "killed"):
                if event.get("task_id") in self.pending:
                    self.pending.discard(event.get("task_id"))
                    self.ended[event.get("task_id")] = status
        elif kind == "result":
            self.results += 1
            self.held = event if self.pending else None
        elif kind == "user":
            content = (event.get("message") or {}).get("content")
            self.returned.update(b.get("tool_use_id") for b in (content if isinstance(content, list) else [])
                                 if isinstance(b, dict) and b.get("type") == "tool_result")
        elif kind == "assistant":
            if not event.get("parent_tool_use_id"):           # начался новый ход
                self.held = None
            for block in (event.get("message") or {}).get("content") or []:
                if isinstance(block, dict) and block.get("type") == "tool_use":
                    self.tools.append(block)
        elif kind == "control_request":
            self._answer(event.get("request_id"), event.get("request") or {})

    def _answer(self, request_id, request):
        def reply(**body):
            self.send({"type": "control_response", "response": dict(body, request_id=request_id)})
        if request.get("subtype") != "can_use_tool":
            return reply(subtype="error", error="такой запрос не поддерживается")
        verdict = self.permit(request.get("tool_name"), request.get("input") or {})
        if verdict is None:
            return None                                       # вопрос намеренно оставлен без ответа
        behavior, value = verdict
        key = "updatedInput" if behavior == "allow" else "message"
        reply(subtype="success", response={"behavior": behavior, key: value})

    def closed_why(self):
        try:
            self.child.proc.wait(5)
        except subprocess.TimeoutExpired:
            pass
        return "программа закрылась (код %s) %s" % (self.child.proc.poll(), last_line("".join(self.errors)))

    def until(self, wanted, timeout, what):
        deadline = time.monotonic() + timeout
        while True:
            left = deadline - time.monotonic()
            if left <= 0:
                raise StreamError("вышло время: ждали %s" % what)
            event = self.read(min(left, self.poll))
            if event and wanted(event):
                return event
            if event and event.get("type") == "eof":
                raise StreamError(self.closed_why())

    def done(self, event):
        """Конец работы: result без живых фоновых задач (с ними он промежуточный) или result с ошибкой."""
        return event.get("type") == "result" and (event.get("subtype") != "success" or not self.pending)

    def turn(self):
        result = self.until(lambda e: e.get("type") == "result", self.turn_timeout, "конец хода")
        if result.get("subtype") != "success":
            raise StreamError("ход кончился ошибкой %s" % result.get("subtype"))
        return result

    def alive(self):
        return self.child.proc.poll() is None

    def close(self, wait=10):
        if not self.writing():                                # иначе закрытие входа ждало бы того же писателя
            try:
                self.child.proc.stdin.close()
                self.child.proc.wait(wait)
            except (OSError, ValueError, subprocess.TimeoutExpired):
                pass
        self.kill()

    def kill(self):
        self.child.stop()
        for thread, pipe in zip(self.readers, (self.child.proc.stdout, self.child.proc.stderr)):
            thread.join(5)
            if not thread.is_alive():
                pipe.close()
        if self.writer:
            self.writer.join(5)
        if not self.writing():
            try:
                self.child.proc.stdin.close()
            except (OSError, ValueError):
                pass                                          # остаток в буфере некому отдать
