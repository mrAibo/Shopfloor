"""Окно IDE: `python ide/serve.py --project ПУТЬ [--port N] [--url]` (docs/ide/protocol.md)."""
import sys

if sys.version_info < (3, 11):
    sys.exit("нужен Python 3.11 или новее")

import argparse  # noqa: E402
import contextlib  # noqa: E402
import os  # noqa: E402
import re  # noqa: E402
import secrets  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402
import webbrowser  # noqa: E402
from pathlib import Path  # noqa: E402

IDE = Path(__file__).resolve().parent
if str(IDE) not in sys.path:
    sys.path.insert(0, str(IDE))

import brand  # noqa: E402
import claude_stream  # noqa: E402
import engine  # noqa: E402
import run_core  # noqa: E402
import web  # noqa: E402

ACTIONS = ("build", "stop", "return", "restore")
STOP_WAIT = 20                # сек.: вежливая остановка модели — до 5 с на итог и 10 с на выход


class App:
    """Один проект в окне. Движок идёт в своём потоке: закрытая вкладка его не останавливает."""

    def __init__(self, project, hub, find=None, clock=time.time):
        self.project, self.hub, self.find, self.clock = os.path.realpath(project), hub, find, clock
        self.base = os.path.join(self.project, brand.FOLDER)
        self.boot = secrets.token_hex(8)         # страница отличает по нему черновики прошлого запуска
        self.lock = threading.Lock()
        self.engine = self.thread = self.last = None
        self.running, self.spent = False, []

    def state(self):
        """Снимок для страницы; только чтение: пишет в прогон один движок."""
        run, problem = None, None
        try:
            run = run_core.status(self.base)
        except run_core.RunError as exc:
            problem = str(exc)
        except Exception as exc:
            problem = "прогон не читается (%s)" % type(exc).__name__
        why, left = (self.engine.why, self.engine.left) if self.engine else ({}, None)
        waiting = (run or {}).get("waiting")
        return {
            "boot": self.boot, "project": self.project, "problem": problem,
            "title": run and (run["run"]["title"] or run["run"]["slug"]),
            "running": self.running, "stopping": self.running and self.hub.stop.is_set(), "last": self.last,
            "tickets": [{"id": tk["id"], "title": tk["title"], "status": tk["status"], "why": why.get(tk["id"], "")}
                        for tk in run["tickets"]] if run else [],
            "waiting": waiting and {k: waiting.get(k) for k in ("kind", "note", "since")},
            "aside": self._aside(),
            "spend": {"runs": len(self.spent), "tokens": sum(u.tokens or 0 for u in self.spent),
                      "usd": sum(u.usd or 0 for u in self.spent), "no_data": sum(u.tokens is None for u in self.spent)},
            "left": left}

    def _aside(self):
        try:
            return sorted(p.name for p in (engine.home.folder(self.project) / "aside").iterdir() if p.is_dir())
        except OSError:
            return []

    def action(self, name, data):
        """Кнопка страницы → {"ok", "error"?}."""
        ticket = data.get("ticket")
        if name not in ACTIONS or name in ("return", "restore") and not (
                isinstance(ticket, str) and re.fullmatch(r"[A-Za-z0-9]{1,10}(\.[0-9]{1,3})?", ticket)):
            return {"ok": False, "error": "bad-request"}
        with self.lock:
            if name == "stop":
                if not self.running:
                    return {"ok": False, "error": "idle"}
                self.hub.close()
                self.hub.emit("run", {"state": "stopping", "code": None, "reason": ""})
                return {"ok": True}
            if self.running:
                return {"ok": False, "error": "running"}
            self.running, self.last = True, None
            self.hub.open()
            self.hub.emit("run", {"state": "started", "code": None, "reason": ""})
            call = {"return": {"return_ticket": ticket}, "restore": {"restore": ticket}}.get(name, {})
            self.thread = threading.Thread(target=self._run, args=(call,), daemon=True)
            self.thread.start()
            return {"ok": True}

    def _run(self, call):
        code = 1
        try:
            self.engine = engine.Engine(self.project, self.hub, self.find, self.clock, stop=self.hub.stop)
            self.engine.spent = self.spent                     # расход — за всё время окна
            code = self.engine.run(**call)
        except Exception as exc:
            self.hub.say("стоп: сбой IDE (%s: %s)" % (type(exc).__name__, exc))
        finally:
            with self.lock:                                    # причина остановки — последнее, что сказал движок
                self.last = {"code": code, "reason": self.hub.last if code == 1 else ""}
                self.running = False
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


def main(argv=None, browser=webbrowser.open):
    for stream in (sys.stdout, sys.stderr):
        with contextlib.suppress(AttributeError, ValueError):
            stream.reconfigure(errors="replace")
    parser = argparse.ArgumentParser(prog="ide/serve.py", description="Окно IDE: сборка Shopfloor в браузере.")
    parser.add_argument("--project", required=True, help="папка проекта — корень репозитория git")
    parser.add_argument("--port", type=int, default=0, help="порт на 127.0.0.1; без ключа — любой свободный")
    parser.add_argument("--url", action="store_true", help="напечатать адрес вместе с токеном (не вставляй его в чат)")
    args = parser.parse_args(argv)
    project = os.path.abspath(args.project)
    if not os.path.isdir(project):
        print("папки проекта нет: %s" % project)
        return 1
    os.chdir(IDE)                       # программы и модули из папки проекта не подхватываются
    hub, token = web.Hub(), secrets.token_urlsafe(32)
    app = App(project, hub)
    try:
        server = web.make_server(hub, app, token, args.port)
    except (OSError, OverflowError) as exc:
        print("порт %d не открылся (%s): возьми другой или запусти без --port" % (args.port, type(exc).__name__))
        return 1
    threading.Thread(target=server.serve_forever, daemon=True).start()
    address = "http://127.0.0.1:%d/" % server.server_port
    link = address + "?t=" + token
    try:
        print("Окно IDE: %s" % (link if args.url else address), flush=True)
        try:
            opened = browser(link)
        except Exception:                                      # чужое сообщение могло бы назвать адрес
            opened = False
        if not opened:
            print("Браузер не открылся: " + ("открой этот адрес сам" if args.url else
                                             "останови и запусти с --url — адрес напечатается с токеном"), flush=True)
        print("Закрытая вкладка сборку не останавливает. Остановить всё: Ctrl+C", flush=True)
        while True:
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("Останавливаю…", flush=True)
    finally:
        app.shutdown()
        server.shutdown()
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
