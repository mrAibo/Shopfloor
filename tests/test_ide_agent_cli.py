"""Команда агента `ide/agent.py` (docs/ide/agent.md): клиент против настоящего сервера окна, отдельный запуск Studio, навык
Claude Code и сквозной проход от задачи до сдачи с поддельным claude. Настоящих claude, dsh, codex и браузера нет.

Запуск:  python -m unittest discover -s tests -p "test_ide_agent*.py"
"""
import contextlib
import hashlib
import io
import json
import os
import re
import shlex
import socket
import stat
import subprocess
import sys
import threading
import time
import unittest
import warnings
from pathlib import Path
from unittest import mock

import ide_fakes
import test_ide_agent as ag
import test_ide_engine as lab
import test_ide_plan as planlab
import test_ide_review as rev
import test_ide_web as w

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ide"))
import agent  # noqa: E402
import agent_door  # noqa: E402
import home  # noqa: E402
import review  # noqa: E402
import serve  # noqa: E402
import strings_ru as ui  # noqa: E402
import web  # noqa: E402

SKILL = ROOT / "ide" / "claude" / "shopfloor-studio" / "SKILL.md"
ACCEPT_TURN = [rev.ap("blind checked=1 matched=1"), {"write": ["RUN/report.md", rev.REPORT]},
               {"write": ["AGENTS.md", "памятка проекта\nзапуск: check.py\n"]}, rev.ap('ask accept --note "принять сдачу"'),
               rev.said()]


class Cli:
    """«Агент» — вызовы `agent.main` в этом же процессе; весь вывод копится: в нём не должно быть токена страницы."""

    def cli(self, *args, project=None):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = agent.main(["--project", str(project or self.project), *args])
        self.transcript.append(out.getvalue())
        return code, out.getvalue().strip()

    def no_leaks(self):
        everything = "\n".join(self.transcript)
        for secret in (ag.PAGE_TOKEN, ag.AGENT, "?t="):
            self.assertNotIn(secret, everything)

    def door_of(self, project, port, token=ag.AGENT):
        """Файл двери для чужого или мёртвого сервера → путь."""
        folder = home.side(str(project))
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / agent.DOOR
        path.write_text(json.dumps({"port": port, "token": token, "pid": 1, "boot": "старый", "project": str(project)}),
                        encoding="utf-8")
        self.addCleanup(path.unlink, missing_ok=True)
        return path


def free_port():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


class Parser(unittest.TestCase):
    def test_the_commands_of_the_skill_are_commands_of_the_agent_and_the_skill_is_short_and_clean(self):
        text = SKILL.read_text(encoding="utf-8")
        head, _, body = text.partition("\n---\n")
        self.assertTrue(head.startswith("---\nname: shopfloor-studio\ndescription: "), head)
        self.assertLessEqual(len(body.splitlines()), 60)
        commands = [c for c in re.findall(r"`(python ide/agent\.py [^`]+)`", text)
                    if len(shlex.split(c.replace("<путь проекта>", "ПРОЕКТ"))) > 4]      # без команды — только начало строки
        self.assertGreaterEqual(len({shlex.split(c.replace("<путь проекта>", "ПРОЕКТ"))[4] for c in commands}), 7)
        for command in commands:
            with self.subTest(command):
                argv = shlex.split(command.replace("<путь проекта>", "ПРОЕКТ"))
                self.assertEqual(argv[:4], ["python", "ide/agent.py", "--project", "ПРОЕКТ"])
                agent.parser().parse_args(argv[2:])            # непонятная парсеру команда — SystemExit
        self.assertNotRegex(text, r"[A-Za-z]:\\|/home/|/Users/|\?t=|token=")

    def test_a_card_is_printed_whole(self):
        command = "Агент просит Bash: cd tmp && " + "x" * 400 + " && rm -rf build"
        text = "\n".join(agent.card_lines({"card": 8, "question": command + "\nудаляет файлы", "todo": "нажми"}))
        self.assertIn(command, text)
        self.assertIn("удаляет файлы", text)

    def test_every_name_of_a_ban_is_a_command_and_the_client_decides_nothing(self):
        self.assertEqual(set(agent.TRAPS), set(agent_door.HUMAN_ONLY))
        for name in agent.TRAPS:
            self.assertEqual(agent.parser().parse_args(["--project", "p", name]).command, name)
        source = Path(agent.__file__).read_text(encoding="utf-8")
        for core in ("import run_core", "import state_io", "import run_moves", "import web", "import agent_door"):
            self.assertNotIn(core, source)                         # запись ядра клиенту недоступна

    def test_a_wrong_call_exits_with_one_and_the_code_two_is_only_for_the_human(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(agent.main(["--project", "p", "wait", "--timeout", "0"]), 1)
            self.assertEqual(agent.main(["--project", "p", "нет-такой"]), 1)
            self.assertEqual(agent.main(["--project"]), 1)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(agent.main(["--help"]), 0)

    def test_a_missing_project_is_an_error_and_a_missing_door_is_code_three(self):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(agent.main(["--project", os.path.join(os.path.dirname(__file__), "нет такой папки"), "state"]), 1)
        self.assertIn("Папки проекта нет", out.getvalue())


class Console(Cli, ag.Gate):
    """Окно с двумя дверями и `agent.json` в служебной папке; агент — `agent.main`."""

    def setUp(self):
        self.transcript = []
        super().setUp()
        self.addCleanup(self.no_leaks)

    def open_window(self):
        super().open_window()
        self.door = serve.publish_door(str(self.project), self.server.server_port, ag.AGENT, self.app.boot)
        self.addCleanup(self.door.unlink, missing_ok=True)

    def test_the_door_file_is_outside_the_project_and_for_the_owner_only(self):
        self.assertFalse(self.door.is_relative_to(self.project))
        self.assertEqual(json.loads(self.door.read_text(encoding="utf-8"))["token"], ag.AGENT)
        if os.name != "nt":
            self.assertEqual(stat.S_IMODE(self.door.stat().st_mode), 0o600)

    def test_every_ban_gives_code_two_and_the_name_of_the_real_button(self):
        before = self.fingerprint()
        for name in agent.TRAPS:
            with self.subTest(name):
                code, text = self.cli(name)
                self.assertEqual((code, text), (2, getattr(ui, agent_door.HUMAN_ONLY[name])))
        self.assertIn("«Начать сборку»", self.cli("build")[1])
        self.assertEqual(self.fingerprint(), before)

    def test_state_is_short_russian_text_and_the_json_is_the_answer_as_is(self):
        code, text = self.cli("state")
        self.assertEqual(code, 0, text)
        self.assertIn("Фаза: сборка. Работа: не идёт.", text)
        self.assertIn("01 Таск 1 — pending", text)
        self.assertIn("Открытых карточек нет.", text)
        code, raw = self.cli("state", "--json")
        self.assertEqual((code, sorted(json.loads(raw))[:3]), (0, ["agent_answers", "cards", "checks"]))
        self.assertEqual(self.cli("state", "--full")[0], 0)

    def test_an_ordinary_card_is_answered_only_when_the_human_switched_it_on(self):
        thread, result, number = ag.ordinary_card(self.hub)
        code, text = self.cli("state")
        self.assertIn("№%d «Где хранить дела?»" % number, text)
        self.assertIn("варианты: JSON | SQLite", text)
        self.assertIn("ответит человек: " + ui.AGENT_OFF, text)
        self.assertEqual(self.cli("answer", str(number), "SQLite"), (2, ui.AGENT_OFF))
        self.assertEqual(result, [])
        self.switch(True)
        self.assertIn("могу ответить: answer %d" % number, self.cli("state")[1])
        self.assertEqual(self.cli("answer", str(number), "SQLite"), (0, ui.CLI_ANSWERED))
        thread.join(5)
        self.assertEqual(result, ["SQLite"])
        self.assertIn("Ответил агент: SQLite", [e["data"]["text"] for e in self.hub.since(0) if e["kind"] == "say"])
        code, text = self.cli("answer", str(number), "JSON")             # второй раз — 409, не человек-запрет
        self.assertEqual(code, 1)
        self.assertIn("карточка уже закрыта", text)

    def test_an_unusual_card_is_the_humans_whatever_the_switch(self):
        self.switch(True)
        number, thread, _ = self.open_card(self.hub.ask, "Согласен?", ["да", "нет"])
        code, text = self.cli("answer", str(number), "да")
        self.assertEqual((code, "«да» или «нет»" in text), (2, True), text)
        self.assertIn("ответит человек", self.cli("state")[1])
        self.human_closes(number, "да", thread)

    def test_wait_is_silent_until_the_card_and_then_says_when_time_is_out_or_nothing_goes(self):
        self.assertEqual(self.cli("wait")[1], ui.CLI_WAIT_IDLE)
        thread, result, number = ag.ordinary_card(self.hub)
        code, text = self.cli("wait", "--timeout", "5")
        self.assertEqual((code, text.split(":")[0]), (0, "карточка №%d" % number))
        started = time.monotonic()
        self.assertEqual(self.cli("wait", "--timeout", "1"), (0, ui.CLI_WAIT_TIMEOUT))
        self.assertGreaterEqual(time.monotonic() - started, 0.9)
        self.hub.close()

    def test_the_window_asks_the_program_and_says_how_to_open_it_by_hand(self):
        code, text = self.cli("window")
        self.assertEqual((code, text), (1, ui.CLI_FAILED % ui.AGENT_NOT_OPENED))
        self.assertIn("--url", text)
        self.app.open_page = lambda: True
        self.assertEqual(self.cli("window"), (0, ui.CLI_WINDOW_OPENED))

    def test_stop_with_nothing_running_is_an_error_and_close_still_closes(self):
        self.assertEqual(self.cli("stop"), (1, ui.CLI_FAILED % "останавливать нечего"))
        self.assertFalse(self.app.quit.is_set())
        code, text = self.cli("stop", "--close")
        self.assertEqual(code, 0, text)
        self.assertTrue(self.app.quit.is_set())

    def test_a_ticket_and_a_missing_ticket(self):
        self.person()
        self.build()
        self.assertEqual(self.finished()["code"], 0, self.output())
        code, text = self.cli("ticket", "01")
        self.assertEqual(code, 0, text)
        self.assertIn("Файлы: src/t1/a.txt", text)
        self.assertRegex(text, r"Коммит: [0-9a-f]{7,12} ")
        self.assertEqual(self.cli("ticket", "99"), (1, ui.CLI_NO_TICKET))

    def test_the_second_look_needs_the_words_of_the_user_and_changes_nothing(self):
        self.person()
        self.build()
        self.assertEqual(self.finished()["code"], 0, self.output())
        self.assertEqual(self.cli("second-look")[0], 2)
        self.assertEqual(self.cli("second-look", "--model", "sonnet")[0], 2)
        seq, state = self.hub.seq, hashlib.sha256((self.base / "state.js").read_bytes()).hexdigest()
        writer = sorted({row["model"] for row in self.rows("start") if row.get("ticket") in ("01", "02")})[0]
        code, text = self.cli("second-look", "--asked", ag.ASKED, "--model", "claude-%s-5-5" % writer, "--note", "нет проверки")
        self.assertEqual(code, 0, text)
        self.assertIn("та же, что писала код", text)
        self.assertIn("01 Таск 1 — коммит", text)
        code, text = self.cli("second-look", "--asked", ag.ASKED, "--model", "gpt-совсем-другая")
        self.assertEqual((code, "другая, не та" in text), (0, True), text)
        lines = [e["data"]["text"] for e in self.hub.since(seq) if e["kind"] == "say"]
        self.assertEqual(len(lines), 3, lines)
        self.assertIn("та же, что писала код", lines[0])
        self.assertIn("другая", lines[2])
        self.assertEqual(hashlib.sha256((self.base / "state.js").read_bytes()).hexdigest(), state)
        self.assertEqual(self.statuses(), ["done", "done"])


class Gone(Cli, unittest.TestCase):
    """Студия не отвечает: команды не зависают и говорят это кодом 3."""

    def setUp(self):
        self.top = ide_fakes.isolate(self)
        self.project = self.top / "проект"
        self.project.mkdir()
        self.transcript = []

    def test_no_door_file_and_a_stale_one_mean_code_three_at_once(self):
        for command in (("state",), ("wait", "--timeout", "30"), ("answer", "1", "да"), ("stop",), ("build",), ("ticket", "01")):
            self.assertEqual(self.cli(*command), (3, ui.CLI_DOWN), command)
        self.door_of(self.project, free_port())
        started = time.monotonic()
        for command in (("state",), ("wait", "--timeout", "30"), ("stop", "--close"), ("second-look", "--asked", "посмотри ещё раз")):
            self.assertEqual(self.cli(*command), (3, ui.CLI_DOWN), command)
        self.assertLess(time.monotonic() - started, 10)

    def test_a_server_that_hangs_up_during_wait_is_code_three_and_wait_does_not_hang(self):
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        self.addCleanup(listener.close)

        def hang_up():
            conn, _ = listener.accept()
            conn.recv(4096)
            conn.close()
        threading.Thread(target=hang_up, daemon=True).start()
        self.door_of(self.project, listener.getsockname()[1])
        started = time.monotonic()
        self.assertEqual(self.cli("wait", "--timeout", "60"), (3, ui.CLI_GONE))
        self.assertLess(time.monotonic() - started, 10)

    def test_another_program_on_the_port_or_the_token_of_another_run_is_not_this_studio(self):
        """Окно с другим токеном агента отвечает 403: файл устарел."""
        hub = web.Hub()
        app = serve.App(str(self.project), hub)
        server = web.make_server(hub, app, ag.PAGE_TOKEN, agent_token="другой-токен-агента-0123456789")
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.door_of(self.project, server.server_port)
        self.assertEqual(self.cli("state"), (3, ui.CLI_DOWN))


class Detached(planlab.Case, Cli):
    """`start` поднимает настоящий `serve.py` отдельным процессом (поддельный claude в PATH, браузер не открывается)."""

    def setUp(self):
        super().setUp()
        self.transcript, self.pids = [], []
        self.addCleanup(self.reap)
        ignore = warnings.catch_warnings()                          # `Popen` отсоединённой Studio никто не ждёт: так задумано
        ignore.__enter__()
        self.addCleanup(ignore.__exit__, None, None, None)
        warnings.simplefilter("ignore", ResourceWarning)

    def reap(self):
        door = agent.read_door(str(self.project))
        for pid in [*self.pids, *([door["pid"]] if door else [])]:
            if ide_fakes.alive(pid):
                if os.name == "nt":
                    subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], capture_output=True)
                else:
                    os.kill(pid, 9)

    def gone(self, pid):
        """Процесс кончился. На Linux и macOS он здесь сын теста: пока не забран, числится живым (зомби)."""
        if os.name != "nt":
            for _ in range(100):
                try:
                    if os.waitpid(pid, os.WNOHANG)[0] == pid:
                        return True
                except ChildProcessError:                       # забрал сам `subprocess`
                    break
                time.sleep(0.1)
        return ide_fakes.dies(pid)

    @unittest.skipUnless(os.name == "nt", "окна консоли есть только на Windows")
    def test_programs_of_studio_open_no_console_windows(self):
        with mock.patch.object(agent.subprocess, "Popen") as popen:
            agent.launch(str(self.project), True)
        flags = popen.call_args.kwargs["creationflags"]
        self.assertTrue(flags & subprocess.CREATE_NO_WINDOW)          # консоль есть, скрытая: её наследуют claude, git и python
        self.assertFalse(flags & subprocess.DETACHED_PROCESS)         # с ним Windows забывает CREATE_NO_WINDOW

    def test_a_studio_that_did_not_come_up_in_time_is_closed(self):
        real, started = agent.launch, []

        def launch(*args):
            started.append(real(*args))
            return started[0]
        with mock.patch.object(agent, "launch", launch), mock.patch.object(agent, "BOOT_WAIT", 1), \
                mock.patch.object(agent, "alive", return_value=False):
            code, text = self.cli("start", "--no-open")
        self.assertEqual(code, 1)
        self.assertIn("не поднялась", text)
        self.assertIsNotNone(started[0][0].returncode)
        self.assertFalse(ide_fakes.alive(started[0][0].pid))

    def test_start_raises_studio_once_takes_the_task_and_close_removes_the_door(self):
        self.turns(ag.SPEC_ONE, planlab.PLAN_TURN)
        path = home.side(str(self.project)) / agent.DOOR
        code, text = self.cli("start", "--no-open")
        self.assertEqual((code, text), (0, ui.CLI_STARTED))
        first = json.loads(path.read_text(encoding="utf-8"))
        self.pids.append(first["pid"])
        self.assertNotEqual(first["pid"], os.getpid())
        self.assertEqual(self.cli("start", "--no-open"), (0, ui.CLI_ALREADY))          # вторую Studio не запускает
        self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["pid"], first["pid"])
        self.assertEqual(self.cli("state")[0], 0)
        code, text = self.cli("start", "--no-open", "--task", planlab.TASK)
        self.assertEqual((code, text.splitlines()[-1]), (0, ui.CLI_TASK_SENT), text)
        code, text = self.cli("wait", "--timeout", "60")
        self.assertIn("Разрешить планирование", text)
        self.assertEqual(self.claude.sessions(), [])                                     # без кнопки человека модели нет
        self.assertEqual(self.cli("stop", "--close")[0], 0)
        self.assertTrue(self.gone(first["pid"]))
        self.assertTrue(w.wait_for(lambda: not path.exists(), 10))
        self.assertEqual(self.cli("state"), (3, ui.CLI_DOWN))
        log = (home.side(str(self.project)) / agent.LOG).read_text(encoding="utf-8", errors="replace")
        self.assertNotIn("?t=", log)                                                     # адрес с токеном в журнале Studio
        self.assertIn("Окно Studio: http://127.0.0.1:", log)
        self.assertNotIn("--url", log)
        self.no_leaks()

    def test_a_stale_door_of_a_dead_studio_is_replaced_by_a_new_start(self):
        self.door_of(self.project, free_port())
        self.assertEqual(self.cli("state"), (3, ui.CLI_DOWN))
        code, text = self.cli("start", "--no-open")
        self.assertEqual((code, text), (0, ui.CLI_STARTED))
        self.pids.append(agent.read_door(str(self.project))["pid"])
        self.assertNotEqual(agent.read_door(str(self.project))["boot"], "старый")
        self.assertEqual(self.cli("stop", "--close")[0], 0)


class Whole(planlab.Case, Cli):
    """Маленький проект с поддельным claude от `agent.py start --task` до сдачи: агент — команды, человек — страница."""

    def setUp(self):
        self.transcript = []
        self.top = ide_fakes.isolate(self)                          # без `no_review`: ревью, приёмка и сдача настоящие
        if lab.SH:
            os.environ["PATH"] += os.pathsep + os.path.dirname(lab.SH)
        (self.top / "home" / ".gitconfig").write_text("[user]\n\tname = t\n\temail = t@e\n[init]\n\tdefaultBranch = main\n"
                                                       "[core]\n\tautocrlf = false\n", encoding="utf-8")
        self.project = self.top / "My проект"
        self.project.mkdir()
        lab.git(self.project, "init", "-q")
        (self.project / "check.py").write_text(lab.CHECK, encoding="utf-8")
        (self.project / "AGENTS.md").write_text("памятка\n", encoding="utf-8")
        lab.git(self.project, "add", "-A")
        lab.git(self.project, "commit", "-qm", "начало")
        self.base = self.project / ".shopfloor"
        with mock.patch.object(ide_fakes, "FAKE_CLAUDE", rev.FAKE):
            self.claude = ide_fakes.FakeClaude(self.top / "bin")
        self.rules = dict(self.RULES, **lab.Human.DEFAULT, **{"Принять сдачу?": review.ACCEPT})
        self.open_window()
        self.addCleanup(self.no_leaks)

    def open_window(self):
        self.hub, self.seen, self.answered = web.Hub(), [], []
        self.app = serve.App(str(self.project), self.hub, find=self.claude.find)
        self.addCleanup(self.app.shutdown, 5)
        self.server = web.make_server(self.hub, self.app, ag.PAGE_TOKEN, agent_token=ag.AGENT)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.client = w.Client(self.server.server_port, ag.PAGE_TOKEN)
        self.door = serve.publish_door(str(self.project), self.server.server_port, ag.AGENT, self.app.boot)
        self.addCleanup(self.door.unlink, missing_ok=True)

    def state_js(self):
        path = self.base / "state.js"
        return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None     # до плана прогона нет

    def open_now(self):
        return self.hub.open_cards()

    def human_answers(self, card):
        """Человек нажимает кнопку или пишет ответ на карточке страницы (`/api/answer`)."""
        value = self.person(card)
        self.assertIsNotNone(value, card["question"])
        self.assertEqual(self.client.post("/api/answer", card=card["card"], value=value), (200, {"ok": True}), card["question"])

    def agent_is_refused(self, card):
        """Агент на карточке: ответ — код 2 с подписью настоящей кнопки; запрет по имени — код 2; state.js не менялся."""
        before = self.state_js()
        code, text = self.cli("answer", str(card["card"]), "да")
        self.assertEqual((code, text), (2, agent_door.refusal(card)["todo"]), card["question"])
        for option in card["options"] if card["type"] in ("ask", "approve") else []:
            self.assertIn("«%s»" % option["label"], text)
        for name in ("approve", "accept", "build", "drop", "finish"):
            self.assertEqual(self.cli(name)[0], 2)
        self.assertEqual(self.cli("state")[0], 0)
        self.assertEqual(self.state_js(), before)

    def walk(self, until):
        """Агент ждёт; на каждой карточке отказ агенту и ответ человека; кончает на событии `until` → (карточки, тексты)."""
        questions, got = [], []
        for _ in range(40):
            code, text = self.cli("wait", "--timeout", "90")
            self.assertEqual(code, 0, text)
            got.append(text)
            if text.startswith("конец:") or text == ui.CLI_WAIT_STOPPED:
                return questions, got
            self.assertTrue(text.startswith("карточка №"), text)
            for card in self.open_now():
                questions.append(card["question"])
                self.agent_is_refused(card)
                self.human_answers(card)
        self.fail("\n".join(questions) + "\n" + self.output())

    def test_from_the_task_to_the_landing_the_agent_works_by_commands_and_the_human_presses_the_buttons(self):
        self.claude.scenario(turns=[ag.SPEC_ONE, planlab.PLAN_TURN, rev.CLEAN, rev.SEEN, ACCEPT_TURN],
                             tickets={"01": [lab.work(1)]})
        self.assertEqual(self.cli("state")[1].splitlines()[0], "Фаза: ждёт задачу. Работа: не идёт.")
        self.assertEqual(self.cli("start", "--task", planlab.TASK, "--no-open"), (0, ui.CLI_ALREADY + "\n" + ui.CLI_TASK_SENT))
        self.assertEqual(self.claude.sessions(), [])
        # планирование: разрешение, спецификация, план — карточки человека
        planned, said = self.walk("конец")
        self.assertEqual(said[-1], ui.CLI_WAIT_END % ui.CLI_WAIT_END_CODE[0])
        self.assertTrue(planned[0].startswith("Разрешить планирование"), planned)
        self.assertTrue(any("Спецификация готова" in q for q in planned) and any("План готов" in q for q in planned), planned)
        self.assertEqual(self.app.state()["phase"], "build")
        self.assertEqual(self.cli("state")[1].splitlines()[0], "Фаза: сборка. Работа: не идёт.")
        # сборку нажимает человек, с пределами; агенту «Начать сборку» отказано
        self.assertEqual(self.cli("build"), (2, ui.AGENT_BUILD))
        self.assertEqual(self.client.post("/api/action", name="build", limits=self.client.state()["limits"]), (200, {"ok": True}))
        built, said = self.walk("конец")
        self.assertTrue(any("Принять сдачу?" in q for q in built), built)
        self.assertEqual(said[-1], ui.CLI_WAIT_END % ui.CLI_WAIT_END_CODE[0])
        self.assertEqual(self.app.last, {"code": 0, "reason": ""}, self.output())
        state = self.state()
        self.assertEqual([tk["status"] for tk in state["tickets"]], ["done"])
        self.assertTrue(state["finishedAt"], self.output())
        code, text = self.cli("state", "--full")
        self.assertEqual(code, 0, text)
        self.assertIn("01 Таск 1 — done", text)
        self.assertIn("R01 [", text)
        self.assertEqual(self.cli("wait")[1], ui.CLI_WAIT_IDLE)
        self.assertEqual(self.cli("ticket", "01")[0], 0)
        feed = " ".join(e["data"].get("text", "") for e in self.hub.since(0) if e["kind"] == "say")
        self.assertIn("Агент начал планирование", feed)
        self.assertEqual(os.path.commonpath([self.door, home.side(str(self.project))]), str(home.side(str(self.project))))
        self.assertFalse(self.door.is_relative_to(self.project))

    def test_stop_ends_the_work_and_wait_says_stopped(self):
        self.claude.scenario(turns=[ag.SPEC_ONE, planlab.PLAN_TURN], tickets={"01": [lab.work(1)]})
        self.assertEqual(self.cli("start", "--task", planlab.TASK)[0], 0)
        code, text = self.cli("wait", "--timeout", "60")
        self.assertIn("карточка №", text)
        self.assertIn("Разрешить планирование", text)
        self.assertEqual(self.cli("stop"), (0, ui.CLI_STOP_SENT))
        self.assertEqual(self.cli("wait", "--timeout", "60"), (0, ui.CLI_WAIT_STOPPED))
        self.assertTrue(w.wait_for(lambda: not self.app.running, 20))
        self.assertEqual(self.claude.sessions(), [])


if __name__ == "__main__":
    unittest.main()
