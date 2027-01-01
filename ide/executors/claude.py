"""Claude Code как исполнитель (spec §5): `claude -p` по взятому из разрешения запуску, права — `rights.decide`."""
import json
import os
import re
import shlex
import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path

IDE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDE))
sys.path.insert(0, str(IDE.parent / "skills" / "shopfloor" / "tools"))

import claude_stream  # noqa: E402
import land_guard  # noqa: E402
import quota  # noqa: E402
import permits  # noqa: E402
import rights  # noqa: E402
import shell  # noqa: E402
import strings_ru as ui  # noqa: E402
from executors.base import (ALWAYS, NO, UNANSWERED, YES, Executor, ExecutorError, Outcome, Probe, Usage,  # noqa: E402
                            brief, parse_reply, planted as _planted, visible)
from model_router import is_allowed_subagent_model, is_opus_model  # noqa: E402
from run_core import mask_secrets, redact_secrets  # noqa: E402

VERIFIED = (2, 1, 330)               # обмен проверен живьём на этой версии (пункты г, д, ж пробы)
MODELS = ("haiku", "sonnet")         # Opus — только по подтверждению пользователя (Task.opus)
EFFORTS = ("low", "medium", "high", "xhigh", "max")
TIME_LIMIT = 30 * 60                 # сек. работы модели на запуск, без ожидания человека
BASH_DEFAULT = 10 * 60               # сек. на команду без `timeout`; просить можно до TIME_LIMIT
SHELL_WAIT = 10 * 60                 # сек. после конца хода на фоновую команду: дольше — это сервер, он не кончится
GRACE = 5                            # сек. после interrupt: успеть получить итог с расходом
CLOSE_WAIT = 10
POLL = 0.1
SUBSCRIPTION = ("CLAUDE_CODE_OAUTH_TOKEN",)          # вход по подписке долгоживущим токеном
BY_PLAN = ("claude.ai", "oauth_token")               # `authMethod` входа по подписке; остальное считается ключом
BY_KEY = "ключ ANTHROPIC_API_KEY из окружения (входа по подписке нет)"
LOGIN = "выполни `claude auth login`"
# настройки проекта, которые переносят счёт или трафик мимо проверенного входа
BILLING_SETTINGS = ("apiKeyHelper", "fallbackModel", "modelOverrides", "advisorModel")
BILLING_ENV = ("ANTHROPIC_", "CLAUDE_CODE_USE_", "CLAUDE_CODE_SUBAGENT_MODEL", "CLAUDE_CODE_OAUTH",
               "CLAUDE_CODE_DISABLE_ADVISOR")                # `env` проекта перебил бы наш выключатель
TOKEN_FIELDS = ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
MODEL_FIELDS = ("inputTokens", "outputTokens", "cacheCreationInputTokens", "cacheReadInputTokens")


def _detail(data):
    for key in ("command", "file_path", "notebook_path"):
        if isinstance(data.get(key), str):
            return data[key]
    return json.dumps(data, ensure_ascii=False)


def _check_project(root):
    """Настройки проекта грузятся в сессию: они не должны выключать хук и менять, чем и через что платить."""
    try:
        if rights.project_rules(root).hooks_off:
            raise ExecutorError("в .claude/settings.json проекта стоит disableAllHooks: хук прав не сработает — убери")
        path = Path(root) / ".claude" / "settings.json"
        data = json.loads(path.read_text(encoding="utf-8-sig")) if path.is_file() else {}
    except ValueError as exc:
        raise ExecutorError(str(exc)) from exc
    env = data.get("env") if isinstance(data.get("env"), dict) else {}
    found = [k for k in BILLING_SETTINGS if data.get(k)] + [
        "env." + k for k in env
        if k.upper().startswith(BILLING_ENV) or k.upper().endswith(land_guard.KEY_SUFFIXES + ("_PROXY",))]
    if found:
        raise ExecutorError("настройки проекта (.claude/settings.json) меняют, чем и через что платить: %s — убери"
                            % ", ".join(found))


def _answer(ask, question, options):
    if ask is None:
        return None
    try:
        return ask(question, options)
    except Exception:                                        # нет консоли (EOFError, OSError) — не «да»
        return None


def _shown(text):
    return visible(mask_secrets(str(text)))


def _questions(data, ask, choose, survey):
    """Вопросы агента человеку: `survey(вопросы)` — все сразу, `choose(вопрос)` — карточка целиком (несколько вариантов,
    свой ответ); без них — `ask`."""
    questions, answers = data.get("questions") or [], {}
    together = _answer(lambda asked, _: survey(asked), questions, None) or [None] * len(questions) if survey else None
    for number, question in enumerate(questions):
        text = question.get("question", "")
        if survey:
            answer = together[number]
        elif choose:
            answer = _answer(lambda asked, _: choose(asked), question, None)
        else:
            labels = {_shown(o.get("label", "")): o.get("label", "") for o in question.get("options") or []}
            answer = _answer(ask, _shown(text), list(labels))
            answer = labels.get(answer, answer)
        if not answer:
            return "deny", "спросить некого: обойдись без ответа"
        answers[text] = answer
    return "allow", {"questions": data.get("questions"), "answers": answers}


def _decide(scene, tool, data, ask, feed, approved, choose=None, survey=None):
    """Запрос разрешения: «нельзя» — без вопроса, «спросить» — человеку, «да, до конца сборки» — в `approved`."""
    decision = rights.decide(scene, tool, data)
    if decision.verdict == "deny":
        feed(brief("отклонено: %s — %s" % (tool, decision.reason)))
        return "deny", decision.reason
    if tool == "AskUserQuestion":
        return _questions(data, ask, choose, survey)
    if decision.verdict == "allow":
        return "allow", data
    key = (tool, json.dumps({k: v for k, v in data.items() if k not in ("description", "timeout")}, sort_keys=True))
    if key not in approved:
        # у чужого инструмента поле `command` — не весь запрос
        detail = json.dumps(data, ensure_ascii=False) if tool.startswith("mcp__") else _detail(data)
        question = "Агент просит %s: %s\n%s" % (tool, visible(detail), decision.reason)
        shown = mask_secrets(question)
        if shown != question:                               # человек видит не всё — «да» принять не на что
            _answer(ask, shown + "\n«Да» здесь не принимается: в запросе секрет, на экране он скрыт.", [NO])
            return "deny", "в запросе секрет: передай значение переменной окружения или обойдись без него"
        answer = _answer(ask, question, [YES, ALWAYS, NO])
        if answer == ALWAYS:
            approved.add(key)
        elif answer != YES:
            return "deny", "человек не разрешил это действие" if ask else "спросить некого: обойдись без этого действия"
    return "allow", data


HEADS = {"pip": " -m pip", "pip3": " -m pip", "pytest": " -m pytest"}


def in_venv(command, python):
    """Голова каждого звена команды приёмки → Python окружения копии: `pip` и `python` на машине бывают разными
    установками. Аргументы программы и текст в кавычках не трогаются."""
    quoted = shlex.quote(python.replace("\\", "/"))
    pieces = shell.pieces(command)
    pieces[::2] = [re.sub(r"^(\s*)(py -3|python3?|pip3?|pytest)(?=\s|$)", lambda m: m[1] + quoted + HEADS.get(m[2], ""), p)
                   for p in pieces[::2]]
    return "".join(pieces)


def _write_scene(scene, folder):
    (folder / "scene.json").write_text(json.dumps(scene._asdict()), encoding="utf-8")


def session_files(task, folder):
    """Обстановка для хука и настройки сессии — вне проекта, на время запуска."""
    root = os.path.realpath(task.root)
    scene = rights.Scene(root, root, task.role, tuple(task.checks), tuple(task.words), task.opus, tuple(task.answers),
                         (*task.readable, *([task.add_dir] if task.add_dir else [])), task.scratch, task.round,
                         task.auto, task.granted)
    _write_scene(scene, folder)
    settings = rights.session_settings(task.role, sys.executable)
    settings["hooks"]["PreToolUse"][0]["hooks"][0].update(       # без оболочки: пробелы в путях и Windows
        args=["-I", str(IDE / "hook.py"), str(folder / "scene.json")], onFailure="block")
    (folder / "settings.json").write_text(json.dumps(settings), encoding="utf-8")
    return scene, folder / "settings.json"


def _tokens(rows, fields):
    """Сумма полей; какого-то поля нет (Claude Code его переименовал) — None: «нет данных» вместо заниженного числа."""
    found = [0 if k in row and row[k] is None else row.get(k) for row in rows if isinstance(row, dict) for k in fields]
    return sum(found) if found and all(type(n) is int for n in found) else None


def _keep(event, events, feed, done):
    """Что нужно для итога — в `events`, что сделал агент — в ленту. `done` — `Session.done`."""
    kind = event.get("type")
    if kind == "result":
        if not done(event):
            event["interim"] = True              # ход не кончен; с субагентами числа такого `result` — не итог
        elif not event.get("subagents"):
            event.pop("interim", None)           # придержанный из-за команды и оказавшийся последним
    if kind in ("assistant", "result") or (kind == "system" and event.get("subtype") == "init"):
        events.append(event)
    if kind != "assistant":
        return
    for block in (event.get("message") or {}).get("content") or []:
        if not isinstance(block, dict):
            continue
        if block.get("type") == "text" and str(block.get("text") or "").strip():
            feed("агент: " + brief(redact_secrets(str(block["text"]))[0].strip().splitlines()[0]))
        elif block.get("type") == "tool_use":
            feed(brief("%s: %s" % (block.get("name"), _detail(block.get("input") or {}))))


class Claude(Executor):
    name = "claude"

    def probe(self, root=None):
        """Путь, версия, откуда вход. Модель не вызывается: только `--version` и `auth status`."""
        info = Probe(None, None, None, MODELS, EFFORTS, (), None)
        found = self.find("claude")
        if not found:
            return info._replace(problem="программы claude нет: поставь Claude Code "
                                         "(`npm install -g @anthropic-ai/claude-code`) и " + LOGIN)
        path = os.path.abspath(found)
        info = info._replace(path=path)
        if _planted(path, root):
            return info._replace(problem="claude найден внутри проекта или текущей папки (%s): чужой файл не "
                                         "запускаю — убери его из PATH" % path)
        env = claude_stream.child_env(SUBSCRIPTION)
        try:
            version_text, status_text = (claude_stream.run_cli([path, *args], Path.home(), env, timeout=60)[1]
                                         for args in (("--version",), ("auth", "status")))
        except (OSError, claude_stream.StreamError) as exc:
            return info._replace(problem="claude не запускается (%s): переустанови Claude Code" % type(exc).__name__)
        import ap                                            # разбор и минимум версии — те же, что у навыка
        version, warnings = ap.parse_claude_version(version_text), []
        if version:
            info = info._replace(version=".".join(map(str, version)))
            level, lines = ap.claude_version_report(version)
            if level == "refuse":                            # там хук в exec-форме молча не сработал бы
                return info._replace(problem="; ".join(lines) + ": `claude update`")
            warnings += lines if level == "warn" else []
        if not version or version[:2] != VERIFIED[:2]:
            warnings.append("версия Claude Code %s не проверялась со Studio (проверена %s)"
                            % (info.version or "не определена", ".".join(map(str, VERIFIED))))
        info = info._replace(warnings=tuple(warnings))
        try:
            status = json.loads(status_text)
            logged = status.get("loggedIn")
        except (ValueError, AttributeError):
            logged = None
        if logged is True:
            method = status.get("authMethod")
            return info._replace(auth="вход Claude Code (%s)" % brief(method or "способ не назван"),
                                 billing="subscription" if method in BY_PLAN else "key")
        if logged is False and os.environ.get("ANTHROPIC_API_KEY"):
            return info._replace(auth=BY_KEY)
        if logged is False:
            return info._replace(problem="нет входа в Claude Code: " + LOGIN)
        return info._replace(problem="не понять, есть ли вход (`claude auth status`): " + LOGIN)

    def command(self, task, launch=None, settings=None, path=None):
        """Строка запуска; недопустимые модель, усилие и номер сессии — ExecutorError."""
        if not is_allowed_subagent_model(task.model, premium_ok=task.opus):
            raise ExecutorError("модель «%s» так не запускается: haiku и sonnet; Opus — только по подтверждению "
                                "пользователя, Fable — никогда" % task.model)
        if task.effort not in EFFORTS:
            raise ExecutorError("неизвестное усилие «%s»; есть: %s" % (task.effort, ", ".join(EFFORTS)))
        if task.session and not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", task.session):
            raise ExecutorError("странный номер сессии — начни заново")
        budget = None if not launch or launch.usd is None else "%.2f" % launch.usd
        return claude_stream.command(path or self.find("claude") or "claude", task.model, budget,
                                     effort=task.effort, add_dir=task.add_dir,
                                     settings=settings, resume=task.session)

    def run(self, task, launch, ask=None, feed=None, stop=None, choose=None, survey=None, opened=None, on_rate=None):
        """Один запуск → Outcome. `ask(вопрос, варианты)` — человек, None — спросить некого; `feed(строка)` — ход
        работы; `stop` — threading.Event; `choose(вопрос)` — карточка вопроса агента в форме `AskUserQuestion`,
        `survey(вопросы) -> ответы` — все вопросы одного вызова вместе; `opened(номер)` — сессия открылась;
        `on_rate(строка) -> прервать ли` — событие лимита подписки, по строке на окно (`quota.rows`).
        PermitError и ExecutorError — отказ до старта, модель не запускалась."""
        feed = feed or (lambda line: None)
        stop = stop or threading.Event()
        if not isinstance(launch, permits.Launch) or launch.used:
            raise permits.PermitError("запуск не взят из разрешения или уже использован")
        if launch.kind != ("plan" if task.role == "planner" else "build"):
            raise permits.PermitError("разрешение другого вида такой запуск не даёт")
        if is_opus_model(task.model) and task.role == "planner" and not launch.opus:      # остальным — подпись в прогоне
            raise permits.PermitError("Opus для планирования кнопкой не разрешён")
        if stop.is_set():
            return Outcome("stopped", task.session, Usage(), None, "")
        if task.role not in rights.ROLES:
            raise ExecutorError("неизвестная роль «%s»" % task.role)
        info = self.probe(task.root)
        if info.problem:
            raise ExecutorError(info.problem)
        _check_project(task.root)
        if info.billing != "subscription" and launch.usd is None:
            raise permits.PermitError("вход по ключу API или не определён, а в разрешении нет предела в долларах")
        self.command(task, launch, path=info.path)           # модель и прочее — до того, как запуск начат
        launch.use()
        for line in (*info.warnings, "Claude Code %s, модель %s (%s); %s"
                     % (info.version or "?", task.model, task.effort, info.auth)):
            feed(brief(line))
        return self._converse(task, launch, info, ask, feed, stop, choose, survey, opened, on_rate)

    def _converse(self, task, launch, info, ask, feed, stop, choose, survey, opened, on_rate):
        began, waited, events, rates = time.monotonic(), [0.0], [], {}

        def rated(event):
            """Событие лимита подписки: запомнить по окнам и отдать `on_rate` → прервать ли ход."""
            stop = False
            for row in quota.rows(event):
                rates[row.get("rateLimitType", "")] = row
                stop = bool(on_rate and on_rate(row)) or stop
            return stop
        ended, problem, ready, session, final = None, "", False, None, False
        guard = claude_stream.ModelGuard(opus_main=task.opus)
        limit = min(TIME_LIMIT, launch.seconds)
        approved = task.approved if task.approved is not None else set()
        closing = threading.Event()
        folder = Path(tempfile.mkdtemp(prefix="sf-ide-"))
        try:
            scene, settings = session_files(task, folder)

            def permit(tool, data):
                nonlocal scene
                if closing.is_set() or stop.is_set():
                    return "deny", "запуск остановлен"
                asked = time.monotonic()
                wait = rights.waiting(scene.root) if tool == "AskUserQuestion" else None      # до вопроса: ответ — на него
                try:
                    verdict = _decide(scene, tool, data, ask, feed, approved, choose, survey)
                    if stop.is_set() and verdict[0] == "deny":       # вопрос сняла остановка, а не человек
                        verdict = "deny", UNANSWERED
                    if task.python and tool == "Bash" and verdict[0] == "allow":
                        command = in_venv(str(verdict[1].get("command") or ""), task.python)
                        verdict = "allow", dict(verdict[1], command=command)
                    if wait and wait[0] == "briefing" and verdict[0] == "allow" and verdict[1]["answers"]:
                        scene = scene._replace(answers=(*scene.answers, wait))
                        _write_scene(scene, folder)          # хук — отдельный процесс, он читает файл
                    return verdict
                finally:
                    waited[0] += time.monotonic() - asked    # ожидание человека в предел времени не входит

            env = claude_stream.child_env(SUBSCRIPTION + (("ANTHROPIC_API_KEY",) if info.auth == BY_KEY else ()))
            env["CLAUDE_CODE_DISABLE_CLAUDE_MDS"] = "1"
            env["PYTHONDONTWRITEBYTECODE"] = "1"             # байт-код рядом с ap.py сверка сочла бы подменой
            env["BASH_DEFAULT_TIMEOUT_MS"] = str(BASH_DEFAULT * 1000)
            env["BASH_MAX_TIMEOUT_MS"] = str(TIME_LIMIT * 1000)
            if task.python:                                  # и то, что программа запускает сама
                env["VIRTUAL_ENV"] = os.path.dirname(os.path.dirname(task.python))
                env["PATH"] = os.path.dirname(task.python) + os.pathsep + env.get("PATH", "")
            if task.role in ("planner", "review"):
                env["CI"] = "1"                              # ap.py не поднимает дашборд: тот пережил бы и сессию, и окно
            spend = None if info.billing == "subscription" else launch      # по подписке без --max-budget-usd
            session = claude_stream.Session(self.command(task, spend, settings, info.path), task.root, env, permit)
            session.shell_wait = SHELL_WAIT
            told = False                                     # строка про ожидание — один раз на ожидание
            session.initialize()
            while not ended:
                if stop.is_set():
                    ended = "stopped"
                elif time.monotonic() - began - waited[0] >= limit:
                    if session.held and session.shells and not (session.pending or session.held.get("subagents")):
                        session.held.pop("interim", None)    # ход кончен, висит только фоновая команда
                        final = True
                        break
                    ended = "timeout"
                else:
                    waiting = bool(session.held and session.shells and not (session.pending or session.held.get("subagents")))
                    if waiting and not told:
                        feed(ui.SHELL_WAITING % -(-SHELL_WAIT // 60))
                    told = waiting
                    event = session.read(POLL)
                    if not event:
                        continue
                    if event.get("type") == "eof":
                        problem = session.closed_why()
                        break
                    if event.get("type") == "rate_limit_event":
                        if rated(event):
                            ended = "overage"
                        continue
                    if not ready:
                        if event.get("type") == "control_response":
                            ready = True
                            session.say_later(task.prompt)
                        continue
                    _keep(event, events, feed, session.done)
                    if opened and event.get("subtype") == "init" and event.get("session_id"):
                        opened(str(event["session_id"]))     # до ответа: убитая IDE продолжит эту же сессию
                    problem = guard.check(event)
                    if problem:
                        ended = "crash"
                        session.kill()                       # без вежливостей: каждая секунда стоит денег
                    elif session.done(event):
                        final = True
                        break
            if ended in ("stopped", "timeout", "overage") and ready and session.written():
                closing.set()
                session.interrupt()
                deadline = time.monotonic() + GRACE
                while time.monotonic() < deadline:
                    event = session.read(POLL)
                    if event:
                        if event.get("type") == "rate_limit_event":
                            rated(event)
                            continue
                        _keep(event, events, feed, session.done)
                        final = session.done(event)
                        problem = guard.check(event)
                        if problem:
                            session.kill()
                        if problem or final or event.get("type") == "eof":
                            break
        except KeyboardInterrupt:
            ended = "stopped"
        except Exception as exc:                             # запуск уже начат: итог нужен и при сбое
            ended, problem = "crash", "%s: %s" % (type(exc).__name__, exc)
        finally:
            closing.set()
            if session:
                session.close(CLOSE_WAIT) if ready else session.kill()
            shutil.rmtree(folder, ignore_errors=True)
        # разговор оборван (выход, время, стоп): промежуточный `result` не говорит, что работа кончена
        outcome = self.outcome(events if final else [e for e in events if not e.get("interim")], task.before)
        if not ended and outcome.ended == "crash" and stop.is_set():
            ended = "stopped"                                # Ctrl+C дошёл до программы раньше, чем до нас
        if ended:
            outcome = outcome._replace(ended=ended)
        elif outcome.ended != "done" and any(quota.exhausted(row) for row in rates.values()):
            outcome = outcome._replace(ended="rate")
        if problem:
            outcome = outcome._replace(text=redact_secrets(problem)[0], reply=None)
        seconds = max(time.monotonic() - began - waited[0], 0.001)
        return outcome._replace(session=outcome.session or task.session,
                                usage=outcome.usage._replace(seconds=seconds))

    def usage(self, event):
        """Расход из события: итог сессии — по всем моделям (`modelUsage`), сообщение — только токены, промежуточный
        `result` (`interim`) — нет данных."""
        if event.get("type") == "result":
            if event.get("interim"):
                return Usage()
            models = event.get("modelUsage")
            rows, fields = ((list(models.values()), MODEL_FIELDS) if isinstance(models, dict) and models
                            else ([event.get("usage")], TOKEN_FIELDS))
            cost = event.get("total_cost_usd")
            return Usage(_tokens(rows, fields), cost if type(cost) in (int, float) else None)
        if event.get("type") == "assistant":
            return Usage(_tokens([(event.get("message") or {}).get("usage")], TOKEN_FIELDS))
        return None

    def outcome(self, events, before=Usage()):
        """Итог по событиям: чем кончилось, номер сессии, расход, ответ. `before` — записанное по этой сессии раньше:
        с Claude Code 2.1.277 итог продолженной сессии включает прежние запуски."""
        init = next((e for e in events if e.get("subtype") == "init"), {})
        last = next((e for e in reversed(events) if e.get("type") == "result"), None)
        usage = self.usage(last) if last else Usage()
        seen = {(e.get("message") or {}).get("id"): self.usage(e).tokens for e in events if e.get("type") == "assistant"}
        known = [t for t in seen.values() if t is not None]
        total = last and not last.get("interim") and last.get("modelUsage")
        if usage.tokens is None:                             # итога нет (остановка): что программа успела сообщить
            usage = usage._replace(tokens=sum(known) if known and not total else None)      # итог непонятен — нет данных
        elif total and known and usage.tokens - (before.tokens or 0) >= sum(known):
            # меньше увиденного за этот запуск остаться не может: тогда прежнего в итоге нет, и вычитать нечего
            usage = Usage(usage.tokens - (before.tokens or 0),
                          None if usage.usd is None else max(usage.usd - (before.usd or 0), 0.0))
        ended, text = "crash", ""
        if last:
            subtype = last.get("subtype")
            if subtype == "error_max_budget_usd":
                ended = "limit"
            elif subtype == "success" and not last.get("is_error"):
                ended = "done"
            text = str(last.get("result") or "") or ("" if ended == "done"
                                                     else "программа кончила ход ошибкой: %s" % subtype)
        session = (last or {}).get("session_id") or init.get("session_id")
        return Outcome(ended, session, usage, parse_reply(text) if ended == "done" else None, text)
