"""DeepSeek Harness (`dsh headless`) как исполнитель: запуск и события — как в пробе «а» (`ide/probe.py`, `check_a`).

DSH разрешений у IDE не спрашивает: права держит его песочница, а дерево и зону после запуска сверяет движок. Модель
и усилие маршрута ему не передаются, расход — из событий `step_end`, долларов у запуска нет. Ключ идёт только в окружение
самого DSH, а любое его вхождение в то, что выходит наружу, заменяется меткой.
"""
import os
import queue
import re
import sys
import threading
import time
from pathlib import Path

IDE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDE))
sys.path.insert(0, str(IDE.parent / "skills" / "shopfloor" / "tools"))

import claude_stream  # noqa: E402
import permits  # noqa: E402
from executors.base import Executor, ExecutorError, Outcome, Probe, Usage, brief, parse_reply, planted  # noqa: E402
from run_core import redact_secrets  # noqa: E402

KEY_NAME = "DEEPSEEK_API_KEY"
MARK = "[REDACTED:%s]" % KEY_NAME
COMMAND = ("headless", "--json", "--permission-mode", "workspace-write", "--approval-policy", "never", "-")
TIME_LIMIT = 30 * 60                 # сек. работы на запуск
CLOSE_WAIT = 10                      # сек. на выход программы после конца потока
POLL = 0.1
ENV_LIMIT = 1 << 20                  # `.env` крупнее этого за файл настроек не считается
VERSION = re.compile(r"\b\d+\.\d+\.\d+(?:-[0-9A-Za-z][0-9A-Za-z.-]*)?")
ENV_LINE = re.compile(r"^\s*(?:export\s+)?" + KEY_NAME + r"\s*=\s*(.*?)\s*$")
FROM = {"env": "из окружения", "dotenv": "из файла .env проекта"}
NO_KEY = ("нет ключа DeepSeek: задай переменную окружения %s или строку %s=… в файле .env в корне проекта "
          "(обычный файл, не ссылка); пустое значение ключом не считается" % (KEY_NAME, KEY_NAME))


def _unquote(raw):
    if raw and raw[0] in "\"'":
        end = raw.find(raw[0], 1)
        return raw[1:end] if end > 0 else raw[1:]
    return re.split(r"\s+#", raw, maxsplit=1)[0].strip()


def _dotenv(root):
    """Значение `DEEPSEEK_API_KEY` из `.env` корня проекта (обычный файл, не ссылка); последняя строка побеждает."""
    if not root:
        return ""
    path = os.path.join(str(root), ".env")
    try:
        if os.path.islink(path) or not os.path.isfile(path) or os.path.getsize(path) > ENV_LIMIT:
            return ""
        with open(path, encoding="utf-8-sig", errors="replace") as f:
            lines = f.read().splitlines()
    except OSError:
        return ""
    value = ""
    for line in lines:
        found = ENV_LINE.match(line)
        if found:
            value = _unquote(found[1])
    return value.strip()


def _key(root, environ=None):
    """→ (источник, значения). Значения нужны только для замены в тексте и наружу не идут."""
    environ = os.environ if environ is None else environ
    from_env, from_file = str(environ.get(KEY_NAME) or "").strip(), _dotenv(root)
    source = "env" if from_env else "dotenv" if from_file else None
    return source, tuple(sorted({v for v in (from_env, from_file) if v}, key=len, reverse=True))


def key_source(root, environ=None):
    """Откуда взят ключ: "env" — окружение IDE, "dotenv" — файл `.env` корня, None — нет. Значение не отдаётся."""
    return _key(root, environ)[0]


def _is_step_end(event):
    return event.get("type") == "status" and event.get("phase") == "step_end"


def _tokens(event):
    """`inputTokens + outputTokens` шага; нет `usage` или он неполный — None: неполную сумму числом не выдают."""
    usage = event.get("usage")
    parts = [usage.get(k) for k in ("inputTokens", "outputTokens")] if isinstance(usage, dict) else [None]
    return sum(parts) if all(type(p) is int and p >= 0 for p in parts) else None


def _strings(value):
    """Строки события в порядке документа, на любой глубине."""
    stack = [value]
    while stack:
        item = stack.pop()
        if isinstance(item, str):
            yield item
        elif isinstance(item, dict):
            stack.extend(reversed(list(item.values())))
        elif isinstance(item, list):
            stack.extend(reversed(item))


def _read_out(pipe, lines):
    try:
        for line in pipe:
            lines.put(line.decode("utf-8", "replace"))
    except (OSError, ValueError):
        pass
    lines.put(None)


def _read_err(pipe, errors):
    """Последние строки stderr; тело закрытого ключа не хранится: без строки BEGIN маска его не узнала бы."""
    in_key = False
    try:
        for line in pipe:
            text = line.decode("utf-8", "replace")
            edges = claude_stream.KEY_EDGE.findall(text)
            if in_key and not edges:
                continue
            in_key = bool(edges) and edges[-1] == "BEGIN"
            errors[:] = (errors + [text])[-20:]
    except (OSError, ValueError):
        pass


def _send(stdin, data):
    """Задание — своим потоком и вход закрыть: большое задание не должно останавливать часы."""
    try:
        stdin.write(data)
        stdin.flush()
    except (OSError, ValueError):
        pass                                                  # программа уже закрылась: это увидит чтение
    finally:
        try:
            stdin.close()
        except (OSError, ValueError):
            pass


def _close(child, readers, writer):
    child.stop()                                              # дерево процессов целиком
    for thread, pipe in zip(readers, (child.proc.stdout, child.proc.stderr)):
        thread.join(5)
        if not thread.is_alive():
            pipe.close()
    if writer:
        writer.join(5)


class Dsh(Executor):
    name = "dsh"
    priced = False
    VERIFIED = "0.2.2-rc.1"

    def __init__(self, find=None):
        super().__init__(find)
        self._secrets = ()                                    # значения ключа: только чтобы заменить их в тексте

    def _clean(self, text):
        text = str(text)
        for value in self._secrets:
            text = text.replace(value, MARK)                  # сначала сам ключ: общая маска назвала бы его иначе
        return redact_secrets(text)[0]

    def probe(self, root=None):
        """Путь, ключ, версия. Модель не вызывается; имён моделей и усилий нет: узнать их без платного запуска нечем."""
        info = Probe(None, None, None, (), (), (), None)
        found = self.find("dsh")
        if not found:
            return info._replace(problem="программы dsh нет: поставь DeepSeek Harness, чтобы `dsh` был в PATH")
        path = os.path.abspath(found)
        info = info._replace(path=path)
        if planted(path, root):
            return info._replace(problem="dsh найден внутри проекта или текущей папки (%s): чужой файл не запускаю — "
                                         "убери его из PATH" % path)
        source, self._secrets = _key(root)
        if not source:
            return info._replace(problem=NO_KEY)
        info = info._replace(auth="ключ %s %s" % (KEY_NAME, FROM[source]))
        try:                                                  # без ключа: версия узнаётся и так
            code, out, _ = claude_stream.run_cli([path, "--version"], Path.home(), claude_stream.child_env(), timeout=60)
        except (OSError, claude_stream.StreamError):
            code, out = None, ""
        found = VERSION.search(out) if code == 0 else None
        version = found[0] if found else None
        if version != self.VERIFIED:
            return info._replace(version=version, warnings=(
                "версия DSH %s не проверялась с IDE (проверена %s); DSH пока предварительная версия"
                % (version or "не определена", self.VERIFIED),))
        return info._replace(version=version)

    def command(self, task, launch=None, path=None):
        """Строка запуска, как в пробе «а»: без `--add-dir`, модели и усилия — коммит делает посадка, модель выбирает DSH."""
        return [path or self.find("dsh") or "dsh", *COMMAND]

    def run(self, task, launch, ask=None, feed=None, stop=None, choose=None, survey=None, opened=None, on_rate=None):
        """Один запуск → Outcome. Договор тот же, что у Claude; вопросов человеку у DSH нет (`ask`, `choose`, `survey`,
        `opened`, `on_rate` не используются). PermitError и ExecutorError — отказ до старта, программа не запускалась."""
        feed = feed or (lambda line: None)
        stop = stop or threading.Event()
        if not isinstance(launch, permits.Launch) or launch.used:
            raise permits.PermitError("запуск не взят из разрешения или уже использован")
        if launch.kind != "build":
            raise permits.PermitError("разрешение другого вида такой запуск не даёт")
        if task.role != "executor":
            raise ExecutorError("DSH берёт только таски сборки: роль «%s» ему не отдаётся" % task.role)
        if stop.is_set():
            return Outcome("stopped", None, Usage(), None, "")
        info = self.probe(task.root)
        if info.problem:
            raise ExecutorError(self._clean(info.problem))
        launch.use()
        for line in (*info.warnings, "DSH %s; %s; модель выбирает сам DSH" % (info.version or "?", info.auth)):
            feed(brief(self._clean(line)))
        return self._converse(task, launch, info, feed, stop)

    def _converse(self, task, launch, info, feed, stop):
        began, limit = time.monotonic(), min(TIME_LIMIT, launch.seconds)
        env = claude_stream.child_env((KEY_NAME,))
        if not str(env.get(KEY_NAME) or "").strip():
            env.pop(KEY_NAME, None)                           # пустая переменная не должна заслонить `.env` для самого DSH
        env["PYTHONDONTWRITEBYTECODE"] = "1"                  # байт-код рядом с ap.py сверка сочла бы подменой
        env["CI"] = "1"
        events, errors, lines = [], [], queue.Queue()
        ended, problem, code, child, readers, writer = None, "", None, None, [], None
        try:
            child = claude_stream.Child(self.command(task, launch, info.path), task.root, env)
            readers = [threading.Thread(target=_read_out, args=(child.proc.stdout, lines), daemon=True),
                       threading.Thread(target=_read_err, args=(child.proc.stderr, errors), daemon=True)]
            writer = threading.Thread(target=_send, args=(child.proc.stdin, task.prompt.encode("utf-8")), daemon=True)
            for thread in (*readers, writer):
                thread.start()
            eof_at = None
            while True:
                if stop.is_set():
                    ended = "stopped"
                elif time.monotonic() - began >= limit:
                    ended = "timeout"
                elif eof_at is not None:                      # поток кончился: ждём выход программы
                    code = child.proc.poll()
                    if code is None and time.monotonic() - eof_at >= CLOSE_WAIT:
                        ended, problem = "crash", "DSH не вышел через %d с после конца потока событий" % CLOSE_WAIT
                    elif code is None:
                        time.sleep(POLL)
                        continue
                else:
                    try:
                        line = lines.get(timeout=POLL)
                    except queue.Empty:
                        continue
                    if line is None:
                        eof_at = time.monotonic()
                    else:
                        event = claude_stream.json_line(line)
                        if event:
                            events.append(event)
                            if _is_step_end(event):
                                tokens = _tokens(event)
                                feed("шаг завершён, токенов %s" % ("нет данных" if tokens is None else tokens))
                    continue
                break
        except KeyboardInterrupt:
            ended = "stopped"
        except Exception as exc:                              # запуск уже начат: итог нужен и при сбое
            ended, problem = "crash", "%s: %s" % (type(exc).__name__, exc)
        finally:
            if child:
                _close(child, readers, writer)
        words = claude_stream.last_line(self._clean("".join(errors)))
        outcome = self.outcome(events, code, words)
        if ended == "crash":
            outcome = outcome._replace(ended="crash", reply=None, text=self._clean(problem))
        elif ended:
            outcome = outcome._replace(ended=ended, reply=None, text="остановлено" if ended == "stopped"
                                       else "вышло время запуска")
        elif outcome.ended != "done" and stop.is_set():
            outcome = outcome._replace(ended="stopped", reply=None)      # Ctrl+C дошёл до программы раньше, чем до нас
        seconds = max(time.monotonic() - began, 0.001)
        return outcome._replace(usage=outcome.usage._replace(seconds=seconds))

    def usage(self, event):
        """Расход шага из события `step_end`; остальные события расхода не несут."""
        return Usage(_tokens(event)) if _is_step_end(event) else None

    def outcome(self, events, code=0, words=""):
        """Итог по событиям и коду выхода (None — программа ещё не вышла); `words` — последние слова stderr."""
        steps = [_tokens(e) for e in events if _is_step_end(e)]
        usage = Usage(sum(steps) if steps and None not in steps else None)
        final = next((e for e in reversed(events) if e.get("type") == "final"), None)
        reason = final.get("reason") if final else None
        kind = reason.get("kind") if isinstance(reason, dict) else None
        if code not in (0, None):
            text = "DSH вышел с кодом %s%s" % (code, ": " + words if words else "")
        elif not final:
            text = "поток событий DSH оборвался: нет события final"
        elif kind != "completed":
            text = "DSH закончил не так: причина конца «%s»" % brief(self._clean("нет" if kind is None else kind))
        else:
            found = ""
            for event in events:                              # последняя строка с блоком `STATUS:`, где бы она ни лежала
                for string in _strings(event):
                    if "STATUS" in string and parse_reply(string) is not None:
                        found = string
            text = self._clean(found)
            return Outcome("done", None, usage, parse_reply(text), text)
        return Outcome("crash", None, usage, None, self._clean(text))
