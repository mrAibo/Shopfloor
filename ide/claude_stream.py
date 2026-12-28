"""Обмен с Claude Code — один модуль для пробы и исполнителя (spec §5.4), перенесён из probe.py.

`claude -p` с потоком stream-json в обе стороны (протокол Agent SDK). Разрешения на запуск здесь не проверяются:
это делает `executors/claude.py`, а проба — отдельная команда, которую начинает только пользователь.
"""
import contextlib
import json
import os
import queue
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "shopfloor" / "tools"))

import land_guard  # noqa: E402
import process_containment  # noqa: E402
from model_router import is_opus_model, is_premium_model  # noqa: E402
from run_core import redact_secrets  # noqa: E402

LIVE = set()                      # запущенные деревья процессов: по Ctrl+C проба гасит все
STOP = threading.Event()          # взводит только проба
KEY_EDGE = re.compile(r"-----(BEGIN|END) [A-Z ]*PRIVATE KEY-----")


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
    # маска — до разбивки и среза: обрезок секрета она уже не узнаёт
    lines = [x.strip() for x in redact_secrets(text)[0].splitlines() if x.strip()]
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
           "--strict-mcp-config", "--forward-subagent-text", "--model", model]
    for flag, value in (("--max-budget-usd", budget), ("--effort", effort), ("--add-dir", add_dir),
                        ("--settings", settings), ("--resume", resume)):
        if value:
            cmd += [flag, str(value)]
    return cmd


def blocks(event):
    """Блоки сообщения; текст строкой и чужая форма — пусто."""
    message = event.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    return [b for b in content if isinstance(b, dict)] if isinstance(content, list) else []


def _models(*names):
    """Названные модели; служебное `<synthetic>` — не модель."""
    return [str(n) for n in names if n and not re.fullmatch(r"<\w+>", str(n))]


def _refused(models, opus):
    """Первая неразрешённая модель или None: без подтверждения — только haiku и sonnet, Fable — никогда."""
    return next((m for m in models if not (opus and is_opus_model(m))
                 and (is_premium_model(m) or not re.search("haiku|sonnet", m, re.I))), None)


class ModelGuard:
    """Фактические модели сессии по её событиям (docs/adr/0046). `opus_main` — Opus подтверждён главной сессии,
    `opus_sub` — субагентам; одно другого не даёт."""

    def __init__(self, opus_main=False, opus_sub=False):
        self.opus_main, self.opus_sub = opus_main, opus_sub
        self.calls, self.worked, self.named = set(), set(), set()    # вызовы Agent: все, со следом работы, с моделью

    def check(self, event):
        """Причина остановить сессию словами или None. Зовётся на каждое событие по порядку."""
        kind, parent = event.get("type"), event.get("parent_tool_use_id")
        if kind == "system":
            if event.get("subtype") == "init":
                return self._judge("главная сессия", _models(event.get("model")), self.opus_main)
            if str(event.get("subtype")).startswith("task_"):
                self.worked.add(event.get("tool_use_id"))
        elif kind == "assistant":
            self.calls.update(b.get("id") for b in blocks(event)
                              if b.get("type") == "tool_use" and b.get("name") in ("Agent", "Task"))
            models = _models((event.get("message") or {}).get("model"))
            if not parent:
                return self._judge("главная сессия", models, self.opus_main)
            self.worked.add(parent)
            if models:
                self.named.add(parent)
            return self._judge("субагент", models, self.opus_sub)
        elif kind == "user":
            if parent:
                self.worked.add(parent)
            return self._answer(event)
        elif kind == "result":
            usage = event.get("modelUsage")
            models = _models(*usage) if isinstance(usage, dict) else []
            # ответа субагента не было (сессию оборвал предел): итог называет модели, но не говорит, чья какая
            unnamed = (self.calls & self.worked) - self.named and (not models or _refused(models, self.opus_sub))
            return self._judge("сессия", models, self.opus_main or self.opus_sub) or (self._nameless() if unnamed else None)
        return None

    def _answer(self, event):
        answer = event.get("tool_use_result")
        answer = answer if isinstance(answer, dict) else {}        # у отказа здесь строка
        if answer.get("status") == "remote_launched":
            return "субагент ушёл в облако (remote): остановить его и посчитать расход отсюда нельзя"
        used = answer.get("modelsUsed")
        models = _models(answer.get("resolvedModel"), *(used if isinstance(used, list) else [used]))
        why = self._judge("субагент", models, self.opus_sub)
        for block in blocks(event):
            ident = block.get("tool_use_id")
            if why or block.get("type") != "tool_result" or ident not in self.calls:
                continue
            if models:
                self.named.add(ident)
            # ошибка без следов работы — вызов отклонён или не запустился: модели у него нет законно
            elif ident not in self.named and (ident in self.worked or answer.get("agentId") or not block.get("is_error")):
                return self._nameless()
        return why

    @staticmethod
    def _nameless():
        return "субагент отработал, а его модель не назвало ни одно событие: проверить нечем"

    @staticmethod
    def _judge(who, models, opus):
        bad = _refused(models, opus)
        return bad and ("%s работает на модели %s: разрешены haiku и sonnet; Opus — только там, где его подтвердил "
                        "пользователь, Fable — никогда" % (who, bad))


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
        # `shell_wait` > 0 — ждать фоновые команды и не принимать чужой result за свой; задаёт исполнитель
        self.shell_wait, self.shells, self.held_at = 0, set(), 0
        self.resumed, self.known, self.stale, self.spoke = "--resume" in cmd, set(), False, False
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
        in_key = False
        try:
            with self._log(".err") as log:
                for line in self.child.proc.stderr:
                    if log:
                        log.write(line)
                    text = line.decode("utf-8", "replace")
                    edges = KEY_EDGE.findall(text)
                    if in_key and not edges:
                        continue                              # тело ключа не хранится: без строки BEGIN маска его не узнала бы
                    in_key = bool(edges) and edges[-1] == "BEGIN"
                    self.errors = (self.errors + [text])[-20:]
        except (OSError, ValueError):
            pass

    def send(self, message):
        try:
            self.child.proc.stdin.write((json.dumps(message, ensure_ascii=False) + "\n").encode("utf-8"))
            self.child.proc.stdin.flush()
        except (OSError, ValueError):
            pass                                              # программа уже закрылась: это увидит чтение

    def say(self, text):
        self.held, self.spoke = None, False
        self.send({"type": "user", "message": {"role": "user", "content": text}, "parent_tool_use_id": None,
                   "session_id": ""})

    def say_later(self, text):
        """`say` своим потоком: большое задание программе, которая не читает, не должно останавливать часы."""
        self.writer = threading.Thread(target=self.say, args=(text,), daemon=True)
        self.writer.start()

    def writing(self):
        return bool(self.writer and self.writer.is_alive())

    def written(self, wait=1):
        """Дописано ли задание. Поток под нагрузкой кончается позже, чем программа его прочла и успела спросить."""
        if self.writer:
            self.writer.join(wait)
        return not self.writing()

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
                now = time.monotonic()                        # фоновую команду ждём дольше: она может и не кончиться
                waited = now - self.held_at >= self.shell_wait if self.shells else now - self.heard >= self.quiet
                if not (self.held and not self.pending and waited):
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
            self.known.add(event.get("task_id"))
            if event.get("task_type") in ("local_agent", "local_workflow"):
                self.pending.add(event.get("task_id"))
            elif event.get("task_type") == "local_bash" and self.shell_wait:     # может не кончиться: ждём с пределом
                self.shells.add(event.get("task_id"))
        elif kind == "system" and event.get("subtype") in ("task_notification", "task_updated"):
            status = (event if event["subtype"] == "task_notification" else event.get("patch") or {}).get("status")
            if event["subtype"] == "task_notification" or status in ("completed", "failed", "stopped", "killed"):
                # задача прошлого процесса: после `--resume` о ней идёт свой ход со своим result
                self.stale = self.stale or self.resumed and event.get("task_id") not in self.known
                self.shells.discard(event.get("task_id"))
                if event.get("task_id") in self.pending:
                    self.pending.discard(event.get("task_id"))
                    self.ended[event.get("task_id")] = status
        elif kind == "result":
            self.results += 1
            if self.pending:
                event["subagents"] = True             # их расход в числа этого result ещё не вошёл
            usage = event.get("modelUsage") or {"": event.get("usage")}
            spent = any(v for row in usage.values() if isinstance(row, dict)
                        for k, v in row.items() if "token" in k.lower() and type(v) is int)
            alien = self.shell_wait and self.resumed and (self.stale or not (self.spoke or spent))
            self.stale = False
            self.held = event if self.pending or self.shells or alien else None
            self.held_at = time.monotonic()
        elif kind == "user":
            content = (event.get("message") or {}).get("content")
            self.returned.update(b.get("tool_use_id") for b in (content if isinstance(content, list) else [])
                                 if isinstance(b, dict) and b.get("type") == "tool_result")
        elif kind == "assistant":
            if not event.get("parent_tool_use_id"):           # начался новый ход
                self.held = None
                if (event.get("message") or {}).get("model") != "<synthetic>":
                    self.spoke = True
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
        """Конец работы: result, который не придержан (живые фоновые задачи или чужой ход), или result с ошибкой."""
        return event.get("type") == "result" and (event.get("subtype") != "success"
                                                  or not self.pending and event is not self.held)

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
