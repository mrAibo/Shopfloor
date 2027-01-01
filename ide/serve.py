"""Окно IDE: `python ide/serve.py --project ПУТЬ [--port N] [--url]` (docs/ide/protocol.md)."""
import sys

if sys.version_info < (3, 11):
    sys.exit("нужен Python 3.11 или новее")

import argparse  # noqa: E402
import contextlib  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import re  # noqa: E402
import secrets  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402
import webbrowser  # noqa: E402
from pathlib import Path  # noqa: E402

IDE = Path(__file__).resolve().parent
for _folder in (str(IDE), str(IDE.parent / "skills" / "shopfloor" / "tools")):
    if _folder not in sys.path:
        sys.path.insert(0, _folder)

import brand  # noqa: E402
import claude_stream  # noqa: E402
import engine  # noqa: E402
import executors  # noqa: E402
import firstrun  # noqa: E402
import forecast  # noqa: E402
import home  # noqa: E402
import journal  # noqa: E402
import quota  # noqa: E402
import plan  # noqa: E402
import review  # noqa: E402
import run_core  # noqa: E402
import run_moves  # noqa: E402
import strings_ru as ui  # noqa: E402
import views  # noqa: E402
import web  # noqa: E402
import words  # noqa: E402

ACTIONS = ("check", "repo", "plan", "build", "stop", "return", "restore", "route", "open", "reserve", "agent-answers")
STOP_WAIT = 20                # сек.: вежливая остановка модели — до 5 с на итог и 10 с на выход


def _limits(value):
    """Пределы с кнопки запуска: все поля, числа больше нуля и не выше потолка, где нужно — целые. Долларов может не
    быть (вход по подписке); обязательны ли они, решает разрешение (`permits.grant`)."""
    keys = {key for key, *_ in engine.FIELDS}
    return (isinstance(value, dict) and set(value) in (keys, keys - {"usd"})
            and all(type(value[key]) in ((int,) if kind is int else (int, float)) and 0 < value[key] <= engine.CEILING[key]
                    for key, _, kind, _ in engine.FIELDS if key in value))


class App:
    """Один проект в окне. Движок идёт в своём потоке: закрытая вкладка его не останавливает."""

    def __init__(self, project, hub, find=None, clock=time.time):
        self.project, self.hub, self.find, self.clock = os.path.realpath(project), hub, find, clock
        self.base = os.path.join(self.project, brand.FOLDER)
        self.boot = secrets.token_hex(8)         # страница отличает по нему черновики прошлого запуска
        self.lock = threading.Lock()
        self.engine = self.thread = self.last = self.checks = self.choices = self.billing = None
        self.routes = engine.Routes()            # смены модели из таблицы плана, ещё не записанные движком
        self.agreed = {}                         # согласия на сборку за жизнь окна
        self.running, self.spent = False, []
        self.agent_answers = False               # агент отвечает на обычные вопросы: включает только страница, в память
        self.agent_cursor = 0                    # номер события, до которого агенту рассказано (`agent_door.wait`)
        self.quit = threading.Event()            # агент просит закрыть Studio
        self.open_page = None                    # `() -> bool`: открыть окно ещё раз; ставит `main`

    def state(self):
        """Снимок для страницы; только чтение: пишет в прогон один движок."""
        run, problem = None, None
        try:
            run = run_core.status(self.base)
        except run_core.RunError as exc:
            problem = str(exc)
        except Exception as exc:
            problem = ui.RUN_UNREADABLE % type(exc).__name__
        phase = ("build" if problem and os.path.lexists(os.path.join(self.base, "state.js")) else
                 "task" if not run or run["run"]["finishedAt"] else
                 "planning" if plan.current(self.project, run["run"]) else "build")
        spent = lambda key: (None if self.spent and all(getattr(u, key) is None for u in self.spent)
                             else sum(getattr(u, key) or 0 for u in self.spent))       # нет данных — не ноль
        why, left = (self.engine.why, self.engine.left) if self.engine else ({}, None)
        waiting = (run or {}).get("waiting")
        rows = self._table(run) if run else []
        build = phase == "build" and bool(rows)                   # менять и запускать есть что только тогда
        choices = self._choices() if build else None
        billing = (self.engine and self.engine.billing) or self.billing       # None — вход ещё не спрашивали
        offered = review.defaults(run) if build else None
        if offered and billing == "subscription":
            del offered["usd"]
        return {
            "billing": billing, "rate": self._rate(), "reserve": quota.reserve(home.side(self.project)),
            "choices": choices, "limits": offered, "forecast": self._forecast(rows) if build else None,
            "landed": review.landed(self.project, run["run"]) if run else None,
            "boot": self.boot, "project": self.project, "problem": problem, "phase": phase,
            "checks": self.checks, "repo": firstrun.repo(self.project), "planners": list(plan.PLANNERS),
            "title": run and (run["run"]["title"] or run["run"]["slug"]),
            "running": self.running, "stopping": self.running and self.hub.stop.is_set(), "last": self.last,
            "tickets": [dict(tk, why=ui.plain(why.get(tk["id"], ""))) for tk in rows],
            "waiting": waiting and dict({k: waiting.get(k) for k in ("kind", "note", "since")},
                                        here=waiting.get("kind") == "plan" or review.opened(self.project, run["run"])),
            "aside": self._aside(),
            "agent": {"answers": self.agent_answers},
            "report": self._report(),
            "spend": {"runs": len(self.spent), "tokens": spent("tokens"), "usd": spent("usd"),
                      "no_data": sum(u.tokens is None for u in self.spent)},
            "left": left}

    def _table(self, run):
        """Строки таблицы плана. План не читается — строки без маршрута: прогон виден всё равно."""
        try:
            rows = views.plan_rows(self.project)
        except Exception:
            rows = [dict.fromkeys(views.COLUMNS, "") | {k: tk[k] for k in ("id", "title", "status")}
                    for tk in run["tickets"]]
        key = run_moves.run_id(run["run"])
        waiting = dict(self.routes.pending)                        # копия: движок в это время убирает записанные
        for row in rows:
            chosen = waiting.get((key, row["id"]))
            row["pending"] = chosen and {"model": chosen[0], "effort": chosen[1]}
        return rows

    def _report(self):
        """Отчёт по требованиям. Не читается — экран живёт без него."""
        try:
            return views.report(self.project)
        except Exception:
            return None

    def ticket(self, ident):
        """Что сделано в таске, для страницы; нет такого — None."""
        try:
            return views.ticket_detail(self.project, ident)
        except (views.ViewError, run_core.RunError, OSError) as exc:
            return {"ok": False, "error": str(exc)}

    def words(self, kind, ident, text):
        """Окно слов пользователя → {"ok", "error"?}."""
        return words.apply(self, kind, ident, text)

    def _choices(self):
        """Что можно выбрать в таблице — из `probe()` программы; спрашивается один раз."""
        if not self.choices:
            probe = executors.get("claude", self.find).probe(self.project)
            self.choices = {"models": list(probe.models), "efforts": list(probe.efforts)}
            self.billing = probe.billing if not probe.problem else None
        return self.choices

    def _forecast(self, rows):
        """Прогноз по истории для непосаженных тасков; журналы не читаются — экран живёт без него."""
        ahead = [(row["difficulty"], (row["pending"] or {}).get("model") or row["model"])
                 for row in rows if row["status"] != "done"]
        try:
            return forecast.build(ahead, *forecast.history()) if ahead else None
        except Exception:
            return None

    def _rate(self):
        """Последнее известное о лимите подписки: журнал и то, что пришло в идущем запуске."""
        rows = list(self.engine.rates) if self.engine else []
        with contextlib.suppress(OSError):
            rows += [r for r in journal.Journal(home.folder(self.project)).read() if r["event"] == "rate"]
        return quota.view(rows, self.clock())

    def _route(self, ticket, model, effort):
        """Смена модели у неначатого таска; зовётся под `self.lock`."""
        with self.routes.lock:                                     # после него движок таск уже взял или ещё нет
            state = run_core.read(self.base)
            tk = next((x for x in (state or {}).get("tickets") or [] if x["id"] == ticket), None)
            if state and plan.current(self.project, state):          # план ещё не готов
                return {"ok": False, "error": "bad-request"}
            if not tk or tk["status"] != "pending" or state.get("finishedAt"):
                return {"ok": False, "error": "started"}
            key = (run_moves.run_id(state), ticket)
            self.routes.pending[key] = (model, effort)
        if not self.running:
            error = self._flush()
            if error:
                self.routes.pending.pop(key, None)
                return {"ok": False, "error": error}
        return {"ok": True}

    def _flush(self):
        """Прогон стоит: записать отложенные смены через движок → "" или причина отказа."""
        if not self.routes.pending:
            return ""
        writer = self._engine()
        try:
            writer.write_routes()
        except (engine.Stop, *writer.refusals) as exc:
            return run_core.redact_secrets(str(exc))[0]
        return ""

    def _engine(self):
        built = words.Said(self.project, self.hub, self.find, self.clock, stop=self.hub.stop)
        built.routes, built.agreed = self.routes, self.agreed
        return built

    def _aside(self):
        try:
            return sorted(p.name for p in (home.folder(self.project) / "aside").iterdir() if p.is_dir())
        except OSError:
            return []

    def action(self, name, data):
        """Кнопка страницы → {"ok", "error"?}."""
        ticket, task, model = data.get("ticket"), data.get("task", ""), data.get("model", "sonnet")
        effort, limits = data.get("effort"), data.get("limits")
        if name not in ACTIONS or name in ("return", "restore", "route") and not (
                isinstance(ticket, str) and re.fullmatch(r"[A-Za-z0-9]{1,10}(\.[0-9]{1,3})?", ticket)) or not (
                isinstance(task, str) and isinstance(model, str)) or name == "plan" and model not in plan.PLANNERS or (
                name == "route" and not (model in self._choices()["models"] and effort in self._choices()["efforts"])) or (
                "limits" in data and not _limits(limits)) or name == "agent-answers" and type(data.get("on")) is not bool:
            return {"ok": False, "error": "bad-request"}
        if name == "agent-answers":                            # только страница: агентская дверь этого не открывает
            self.agent_answers = data["on"]
            self.hub.emit("say", {"text": ui.AGENT_ANSWERS_ON if self.agent_answers else ui.AGENT_ANSWERS_OFF})
            return {"ok": True}
        if name == "check":                                    # модель не вызывается, прогон не нужен
            self._check()
            return {"ok": True}
        if name == "open":                                     # и по ходу сборки: файл только читается
            try:
                views.open_file(self.project, data.get("path"))
            except (views.ViewError, OSError) as exc:
                return {"ok": False, "error": str(exc)}
            return {"ok": True}
        if name == "reserve":                                  # и по ходу сборки: читается перед каждым запуском
            value = data.get("reserve")
            if type(value) is not int or not 0 <= value <= 100:
                return {"ok": False, "error": "bad-request"}
            quota.set_reserve(home.side(self.project), value)
            return {"ok": True}
        with self.lock:
            if name == "stop":
                if not self.running:
                    return {"ok": False, "error": "idle"}
                self.hub.close()
                self.hub.emit("run", {"state": "stopping", "code": None, "reason": ""})
                return {"ok": True}
            if name == "route":                                # и по ходу сборки
                return self._route(ticket, model, effort)
            call = {"return": {"return_ticket": ticket}, "restore": {"restore": ticket}, "repo": {"repo": True},
                    "plan": {"plan": {"task": task, "model": model}}}.get(name, {})
            return self.launch(call, limits if name == "build" else None)

    def launch(self, call, limits=None):
        """Начать дело движка в его потоке; зовётся под `self.lock`."""
        if self.running:
            return {"ok": False, "error": "running"}
        self.running, self.last = True, None
        self.hub.open()
        self.hub.emit("run", {"state": "started", "code": None, "reason": ""})
        self.thread = threading.Thread(target=self._run, args=(call, limits), daemon=True)
        self.thread.start()
        return {"ok": True}

    def _check(self):
        self.checks = [{"name": n, "ok": ok, "todo": plan.button_words(todo)}
                       for n, ok, todo in firstrun.check(self.project, self.find)]

    def wake(self):
        """Сессию прервали вместе с IDE: сразу показать неотвеченную карточку. Модель — только по кнопке."""
        with contextlib.suppress(Exception):                   # способ входа нужен экрану; нет claude — не помеха
            self._choices()
        shown = self.state()
        if shown["phase"] == "planning":
            self.action("plan", {})
            return
        state = None if shown["problem"] else run_core.read(self.base)
        if review.opened(self.project, state) or review.cut(self.project, state):
            self.action("build", {})

    def _run(self, call, limits=None):
        code = 1
        try:
            self.engine = self._engine()
            self.engine.limits = limits
            self.engine.spent = self.spent                     # расход — за всё время окна
            self.engine.repo_made = self._check
            code = self.engine.run(**call)
        except Exception as exc:
            self.hub.say(ui.IDE_FAILED % (type(exc).__name__, exc))
        finally:
            with self.lock:                                    # причина остановки — последнее, что сказал движок
                reason = self.hub.last if code == 1 else ""
                for said in (ui.STOPPED_WORD, ui.STOP_PREFIX % ""):    # «Остановились: » уже на странице
                    reason = reason.removeprefix(said)
                self.last = {"code": code, "reason": reason}
                self.running = False
                try:                                           # смены, которые движок не успел записать
                    error = self._flush()
                except Exception as exc:
                    error = type(exc).__name__
                if error:
                    self.hub.say(ui.ROUTE_LATER % error)
                self.hub.emit("run", dict(self.last, state="finished"))

    def shutdown(self, wait=STOP_WAIT):
        """Остановить прогон и завершить процессы всех сессий модели: сначала вежливо, потом все, что остались."""
        self.hub.close()
        with contextlib.suppress(KeyboardInterrupt):           # второй Ctrl+C — не ждать
            self._join(wait)
        claude_stream.STOP.set()
        for child in list(claude_stream.LIVE):
            with contextlib.suppress(OSError):
                child.stop()
        self._join(10)
        if not (self.thread and self.thread.is_alive()):
            claude_stream.STOP.clear()                         # окна больше нет, а процесс (тесты) может жить дальше

    def _join(self, seconds):
        deadline = time.monotonic() + seconds
        while self.thread and self.thread.is_alive() and time.monotonic() < deadline:
            self.thread.join(0.2)                              # на Windows долгий join не слышит Ctrl+C


DOOR = "agent.json"


def publish_door(project, port, token, boot):
    """Файл двери агента — в служебной папке (`home.side`), не в проекте: порт, токен агента, `pid`, номер запуска, проект.
    Читать его может только владелец. Токена страницы здесь нет и быть не должно → путь файла."""
    folder = home.side(project)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / DOOR
    row = {"port": port, "token": token, "pid": os.getpid(), "boot": boot, "project": os.path.realpath(project)}
    path.unlink(missing_ok=True)                            # новый файл — с правами владельца, а не прежними
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(row, f)
    return path


def main(argv=None, browser=webbrowser.open):
    for stream in (sys.stdout, sys.stderr):
        with contextlib.suppress(AttributeError, ValueError):
            stream.reconfigure(errors="replace")
    parser = argparse.ArgumentParser(prog="ide/serve.py", description="Окно Shopfloor Studio: сборка в браузере.")
    parser.add_argument("--project", required=True, help="папка проекта — корень репозитория git")
    parser.add_argument("--port", type=int, default=0, help="порт на 127.0.0.1; без ключа — любой свободный")
    parser.add_argument("--url", action="store_true", help="напечатать адрес вместе с токеном (не вставляй его в чат)")
    parser.add_argument("--no-browser", action="store_true", help="браузер не открывать (так Studio запускает агент)")
    args = parser.parse_args(argv)
    if args.url and args.no_browser:                      # журнал запуска агента токена страницы не получает
        parser.error("--url и --no-browser вместе нельзя: адрес с токеном печатает только запуск человеком, без --no-browser")
    project = os.path.abspath(args.project)
    if not os.path.isdir(project):
        print("Studio: папки проекта нет: %s" % project)
        return 1
    os.chdir(IDE)                       # программы и модули из папки проекта не подхватываются
    hub, token, door = web.Hub(), secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    app = App(project, hub)
    try:
        server = web.make_server(hub, app, token, args.port, agent_token=door)
    except (OSError, OverflowError) as exc:
        print("порт %d не открылся (%s): возьми другой или запусти без --port" % (args.port, type(exc).__name__))
        return 1
    threading.Thread(target=server.serve_forever, daemon=True).start()
    app.wake()
    address = "http://127.0.0.1:%d/" % server.server_port
    link = address + "?t=" + token

    def open_page():
        """Открыть окно ещё раз (`window` агента): ссылка с токеном страницы уходит только браузеру."""
        try:
            return bool(browser(link))
        except Exception:                                      # чужое сообщение могло бы назвать адрес
            return False
    app.open_page = open_page
    path = None
    try:
        try:
            path = publish_door(project, server.server_port, door, app.boot)
        except OSError as exc:                                 # окно работает и без двери: агент к нему не подключится
            print("Файл двери агента не записан (%s): агент к этому окну не подключится" % type(exc).__name__, flush=True)
        print("Окно Studio: %s" % (link if args.url else address), flush=True)
        if not args.no_browser and not open_page():
            print("Браузер не открылся: " + ("открой этот адрес сам" if args.url else
                                             "останови и запусти с --url — адрес напечатается с токеном"), flush=True)
        print("Закрытая вкладка сборку не останавливает. Остановить всё: Ctrl+C", flush=True)
        while not app.quit.is_set():                           # Ctrl+C или «закрыть» от агента — один и тот же выход
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("Останавливаю…", flush=True)
    finally:
        if path:
            path.unlink(missing_ok=True)                       # убитая Studio файл не уберёт: его проверяют по ответу сервера
        app.shutdown()
        server.shutdown()
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
