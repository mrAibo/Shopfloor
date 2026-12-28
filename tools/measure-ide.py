#!/usr/bin/env python3
"""Замер окна IDE: задержка события до страницы и память сервера (docs/ide/protocol.md, «Замер»).

    python tools/measure-ide.py [--events N]

Настоящий сервер окна (`App`, `Hub`, `make_server`) в отдельном процессе на временном проекте, «страница» —
другой процесс: слушает поток событий и, как она, перечитывает снимок. Модели и программы агентов не вызываются.
"""
import argparse
import http.client
import json
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TICKETS = 10
STEP = 0.02                   # сек. между событиями ровного потока
REREAD = 0.25                 # так часто страница перечитывает снимок под потоком (`refreshSoon` в app.js)
LINE = "Правлю src/module/file.py: добавил проверку пустого ввода и тест на неё; дальше — вызов из main. " * 2


def memory():
    """Память этого процесса → (сейчас, наибольшая) в МБ; негде узнать — None."""
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("faults", wintypes.DWORD)] + [
                (name, ctypes.c_size_t) for name in ("peak", "now", "a", "b", "c", "d", "e", "f")]
        found = Counters(cb=ctypes.sizeof(Counters))
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.GetCurrentProcess.restype = wintypes.HANDLE
        ask = kernel.K32GetProcessMemoryInfo
        ask.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
        if not ask(kernel.GetCurrentProcess(), ctypes.byref(found), found.cb):
            raise ctypes.WinError(ctypes.get_last_error())
        return found.now / 2 ** 20, found.peak / 2 ** 20
    try:
        rows = dict(line.split(":", 1) for line in Path("/proc/self/status").read_text().splitlines() if ":" in line)
        return tuple(int(rows[key].split()[0]) / 1024 for key in ("VmRSS", "VmHWM"))
    except (OSError, KeyError):
        return None


def demo(project):
    """Проект с начатым прогоном: снимок окна читает настоящие файлы."""
    import run_core
    import run_life
    import run_moves
    base = project / ".shopfloor"
    base.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(project)], check=True)
    run_life.start_run(str(base), "demo", title="Замер", skill_dir=str(ROOT / "skills" / "shopfloor"))
    run = base / run_core.read(str(base))["dir"]
    numbers = range(1, TICKETS + 1)
    (run / "manifest.md").write_text("# Манифест\n\n| ID | Из брифа | Статус | Основание | Где |\n|---|---|---|---|---|\n" + "".join(
        "| R%02d | «нужно %d» | in-spec | — | spec §%d |\n" % (n, n, n) for n in numbers), encoding="utf-8")
    (run / "spec.md").write_text("# Спецификация\n\n" + "".join("## §%d. Часть\n\nтекст\n\n" % n for n in numbers), encoding="utf-8")
    (run / "interfaces.md").write_text("# Интерфейсы\n", encoding="utf-8")
    for n in numbers:
        (run / "tickets" / ("%02d-t.md" % n)).write_text(
            "# %02d — Таск %d\n\n**Требования:** R%02d\n**Зависит от:** —\n**Зона:** `src/t%d/`\n**Волна:** 1\n**Ревью:** нет\n"
            "**Модель:** обычная\n**Класс:** обычный\n**Причина класса:** замер\n\n## Критерии приёмки\n\n- [ ] файл есть\n"
            % (n, n, n, n), encoding="utf-8")
    run_moves.publish_plan(str(base))


def serve(top):
    """Дочерний процесс: сервер; команды — строками из stdin, ответы — JSON по строке."""
    for folder in (ROOT / "skills" / "shopfloor" / "tools", ROOT / "ide"):
        sys.path.insert(0, str(folder))
    import web
    from serve import App
    tell = lambda **data: print(json.dumps(data), flush=True)
    project = Path(top) / "project"
    demo(project)
    hub = web.Hub()
    server = web.make_server(hub, App(project, hub, find=lambda name: None), "measure")
    threading.Thread(target=server.serve_forever, daemon=True).start()
    tell(port=server.server_port, memory=memory())
    for line in sys.stdin:
        count, step = line.split()
        for _ in range(int(count)):
            hub.emit("feed", {"text": LINE})
            time.sleep(float(step))
        tell(seq=hub.seq, memory=memory())
    server.shutdown()


class Page:
    """Клиент на месте вкладки: поток событий и повторное чтение снимка."""

    def __init__(self, port):
        self.port, self.delays, self.reads, self.seen, self.error = port, [], [], 0, None
        self.changed, self.done = threading.Condition(), threading.Event()
        self.stream = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
        self.stream.request("GET", "/api/events?t=measure")
        self.answer = self.stream.getresponse()
        self.threads = [threading.Thread(target=work, daemon=True) for work in (self.listen, self.reread)]
        for thread in self.threads:
            thread.start()

    def listen(self):
        try:
            for line in self.answer:
                if line.startswith(b"data: "):
                    now, event = time.time(), json.loads(line[6:])
                    with self.changed:
                        self.delays.append((now - event["at"]) * 1000)
                        self.seen = event["seq"]
                        self.changed.notify_all()
        except (OSError, ValueError, AttributeError) as exc:       # сервер закрыли в конце замера
            self.error = exc

    def reread(self):
        while not self.done.wait(REREAD):
            begun = time.perf_counter()
            conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
            conn.request("GET", "/api/state?t=measure")
            answer = conn.getresponse()
            answer.read()
            conn.close()
            if answer.status != 200:
                raise RuntimeError("снимок не отдан: %d" % answer.status)
            self.reads.append((time.perf_counter() - begun) * 1000)

    def reach(self, seq):
        with self.changed:
            if not self.changed.wait_for(lambda: self.seen >= seq, 60):
                raise RuntimeError("события не дошли (%s)" % self.error)


def spread(values):
    values = sorted(values)
    return "медиана %.1f мс, 95%% — до %.1f мс, наибольшая %.1f мс" % (
        statistics.median(values), values[min(len(values) - 1, int(len(values) * 0.95))], values[-1])


def measure(top, events):
    home = Path(top) / "home"
    home.mkdir()
    env = dict(os.environ, HOME=str(home), USERPROFILE=str(home), SHOPFLOOR_HOME=str(home / "shopfloor"),
               GIT_CONFIG_GLOBAL=str(home / ".gitconfig"), PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
    child = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--serve", str(top)], env=env,
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8")

    def told():
        line = child.stdout.readline()
        if not line:
            raise RuntimeError("сервер замера остановился (код %s)" % child.wait(10))
        return json.loads(line)

    def order(count, step):
        child.stdin.write("%d %s\n" % (count, step))
        child.stdin.flush()
        answer = told()
        page.reach(answer["seq"])
        return answer["memory"]
    page = None
    try:
        first = told()
        page = Page(first["port"])
        after = order(events, STEP)
        delays, reads = list(page.delays), list(page.reads)
        full = order(2000, 0)                                  # столько событий программа помнит (`KEPT`)
        page.done.set()
        page.threads[1].join(60)
        print("Python %s, %s; тасков в прогоне %d" % (sys.version.split()[0], sys.platform, TICKETS))
        print("Задержка от события в программе до страницы, событий %d: %s" % (events, spread(delays)))
        if reads:
            print("Снимок /api/state, чтений %d: %s" % (len(reads), spread(reads)))
        if first["memory"]:
            print("Память сервера: после запуска %.0f МБ, после потока %.0f МБ, с 2000 событий %.0f МБ, наибольшая %.0f МБ"
                  % (first["memory"][0], after[0], *full))
        else:
            print("Память сервера: на этой системе МБ узнать негде")
    finally:
        if page:
            page.done.set()
        child.stdin.close()
        try:
            child.wait(10)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()
        child.stdout.close()


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Замер задержки событий и памяти окна IDE; модели не вызываются.")
    parser.add_argument("--events", type=int, default=1000, help="сколько событий в ровном потоке (по умолчанию 1000)")
    parser.add_argument("--serve", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.serve:
        serve(args.serve)
        return 0
    if args.events < 1:
        parser.error("--events: нужно число больше нуля")
    top = tempfile.mkdtemp(prefix="measure-ide-")
    try:
        measure(top, args.events)
    except RuntimeError as exc:
        print("замер не вышел: %s" % exc)
        return 1
    finally:
        shutil.rmtree(top, ignore_errors=True)
        if os.path.exists(top):
            print("временная папка осталась: %s" % top)
    return 0


if __name__ == "__main__":
    sys.exit(main())
