"""Результат и слова пользователя в окне: таск из git, отчёт, открытие файла, окно слов; весь путь от задачи до отчёта.

Запуск:  python -m unittest discover -s tests -p test_ide_result.py
"""
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import ide_fakes
import test_ide_engine as lab
import test_ide_plan as planning
import test_ide_review as reviewing
import test_ide_web as window

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ide"))
import plan  # noqa: E402
import review  # noqa: E402
import run_core  # noqa: E402
import run_moves  # noqa: E402
import views  # noqa: E402
import web  # noqa: E402

BAIT = window.BAIT
WORDS = "второй файл | мне больше не нужен"
END = "# Готово\n\n**Запустить:**\n    python check.py\n\n## Что не вошло\n\nPDF.\n"
setUpModule = reviewing.setUpModule


def serve_window(case):
    """Сервер к открытому окну: страница ходит только через него."""
    server = web.make_server(case.hub, case.app, window.TOKEN)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    case.addCleanup(server.server_close)
    case.addCleanup(server.shutdown)
    case.client = window.Client(server.server_port)


class Way(planning.Case):
    """Маленький проект от задачи до отчёта одними запросами страницы."""

    def setUp(self):
        with mock.patch.object(ide_fakes, "no_review"), mock.patch.object(planning, "FAKE", reviewing.FAKE):
            super().setUp()

    def open_window(self):
        super().open_window()
        serve_window(self)

    def press(self, **action):
        self.assertEqual(self.client.post("/api/action", **action), (200, {"ok": True}))
        deadline = time.monotonic() + 120
        while self.client.state()["running"] and time.monotonic() < deadline:
            for card in self.cards():
                if card["card"] not in self.answered and card["card"] in self.hub.cards:
                    value = self.person(card)
                    self.assertIsNotNone(value, card["question"])
                    self.answered.append(card["card"])
                    self.assertEqual(self.client.post("/api/answer", card=card["card"], value=value)[0], 200)
            time.sleep(0.05)
        self.assertEqual(self.client.state()["last"], {"code": 0, "reason": ""}, self.output())

    def test_from_the_task_to_the_report(self):
        land = [reviewing.ap("blind checked=1 matched=1"), {"write": ["RUN/report.md", END]},
                {"write": [".env.example", "SMTP_HOST=\nPORT=80\n"]}, reviewing.ap('ask accept --note "принять сдачу"'), reviewing.said()]
        brief = {"write": ["RUN/2026-01-01-brief.md", planning.TASK]}
        self.turns([planning.ask_user(planning.QUESTION), brief, *planning.SPEC_TURN], planning.PLAN_TURN, reviewing.CLEAN, reviewing.SEEN,
                   land, tickets={"01": [lab.work(1)]})
        self.rules.update(lab.Human.DEFAULT, **{"Где хранить": "JSON", "Принять сдачу": review.ACCEPT})
        self.assertEqual(self.client.state()["report"], None)
        self.assertEqual(self.client.post("/api/action", name="check"), (200, {"ok": True}))
        self.press(name="plan", task=planning.TASK, model="sonnet")
        limits = {"runs": 9, "minutes": 60, "tokens": 900000, "usd": 5, "hours": 2}
        self.press(name="build", limits=limits)
        state = self.client.state()
        self.assertEqual((state["phase"], state["landed"]["result"], state["landed"]["caveats"]), ("task", "Готово", []))
        report = state["report"]
        self.assertEqual([(r["id"], r["status"]) for r in report["requirements"]], [("R01", "done"), ("R02", "deferred")])
        self.assertIn("Экспорт в PDF пока не трогай", report["requirements"][1]["why"])
        self.assertEqual((report["empty"], report["start"], report["by_user"]), (["SMTP_HOST"], "    python check.py", ""))
        found = json.loads(self.client.call("GET", "/api/ticket", token=window.TOKEN + "&ticket=01")[1])
        self.assertEqual(found["files"], [{"path": "src/t1/a.txt", "change": "added"}])
        self.assertEqual(lab.git(self.project, "status", "--porcelain"), "")


class Case(reviewing.Case):
    COUNT = 2

    def open_window(self):
        super().open_window()
        serve_window(self)

    def words(self, kind, ident, text):
        return self.client.post("/api/words", kind=kind, ident=ident, text=text)

    def say(self, kind, ident, text):
        self.assertEqual(self.words(kind, ident, text), (200, {"ok": True}))
        return self.go()

    def rows_of(self):
        return {r["id"]: r for r in views.report(self.project)["requirements"]}

    def dropping(self, words=WORDS, extra=None):
        """Ход сессии: строка R02 снята словами `words`, а с `extra` ещё и R01 — этими; `past` — человек сказал «да» на карточку с этой командой."""
        path = next(self.run_folder().glob("manifest.md"))
        lines = path.read_text(encoding="utf-8").splitlines()
        why = "пользователь: «%s»" % words.replace("|", "\\|")
        text = "\n".join("| R02 | «нужно 2» | dropped | %s | — |" % why if x.startswith("| R02 ") else
                         "| R01 | «нужно 1» | dropped | пользователь: «%s» | — |" % extra if extra and x.startswith("| R01 ") else x
                         for x in lines) + "\n"
        return [{"write": ["RUN/manifest.md", text]}, reviewing.ap("check-plan"), reviewing.past("coverage found=0 fixed=0 deferred=0"),
                reviewing.said("снято")]


class Ticket(Case):
    def setUp(self):
        super().setUp()
        self.built()

    def commit(self, **files):
        for name, text in files.items():
            path = self.project / name.replace("__", "/")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")

    def test_files_changes_tests_and_the_commit_come_from_git(self):
        found = views.ticket_detail(self.project, "01")
        self.assertEqual(found["files"], [{"path": "src/t1/a.txt", "change": "added"}])
        self.assertIn("+ok", found["diff"][0]["text"])
        self.assertEqual((found["tests"]["passed"], found["tests"]["failed"]), (3, 0))
        self.assertEqual(found["commit"]["subject"], "T01: таск")
        self.assertEqual(found["commit"]["at"], int(lab.git(self.project, "log", "-1", "--format=%ct", found["commit"]["sha"])))
        self.assertIsNone(views.ticket_detail(self.project, "99"))

    def test_secrets_stay_hidden_and_the_settings_of_the_project_run_nothing(self):
        (self.project / "src/t1/a.txt").write_text("ключ %s\nрядом\n" % BAIT, encoding="utf-8")
        (self.project / "src/t2/a.txt").unlink()
        (self.project / ".env").write_text("NAME=простое-значение\n", encoding="utf-8")
        lab.git(self.project, "add", "-A", "-f")
        lab.git(self.project, "commit", "-qm", "T02: правка")
        mark = self.top / "запущено.txt"
        run = '"%s" -c "open(r\'%s\', \'w\')"' % (sys.executable.replace("\\", "/"), mark.as_posix())
        for name in ("diff.external", "core.fsmonitor", "diff.x.textconv", "core.pager", "gpg.program"):
            lab.git(self.project, "config", name, run)
        lab.git(self.project, "config", "log.showSignature", "true")
        (self.project / ".git" / "info" / "attributes").write_text("* diff=x\n", encoding="utf-8")
        head = subprocess.run(["git", "-C", str(self.project), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        with run_core.change(str(self.base)) as state:
            state["tickets"][1]["commit"] = head
        status, text, _ = self.client.call("GET", "/api/ticket", token=window.TOKEN + "&ticket=02")
        found = json.loads(text)
        self.assertEqual(status, 200)
        self.assertEqual({f["path"]: f["change"] for f in found["files"] if not f["path"].startswith(".shopfloor")},
                         {".env": "added", "src/t1/a.txt": "changed", "src/t2/a.txt": "deleted"})
        self.assertNotIn(BAIT, text)
        self.assertNotIn("простое-значение", text)
        self.assertIn("+рядом", next(d["text"] for d in found["diff"] if d["title"] == "src/t1/a.txt"))
        self.assertFalse(mark.exists())

    def test_a_forged_commit_is_an_error_and_not_an_option_of_git(self):
        for value, files in (("--output=x", []), ("f" * 40, None)):
            with run_core.change(str(self.base)) as state:
                state["tickets"][0]["commit"] = value
            if files is None:
                with self.assertRaises(views.ViewError):
                    views.ticket_detail(self.project, "01")
                self.assertEqual(self.client.call("GET", "/api/ticket", token=window.TOKEN + "&ticket=01")[0], 409)
            else:
                self.assertEqual(views.ticket_detail(self.project, "01")["files"], files)

    def test_the_page_can_only_look(self):
        call = self.client.call
        self.assertEqual(call("GET", "/api/ticket", token=None)[0], 403)
        self.assertEqual(call("GET", "/api/ticket")[0], 404)
        for method, path in (("POST", "/api/ticket"), ("POST", "/api/state"), ("PUT", "/api/ticket")):
            self.assertIn(call(method, path, {"ticket": "01"})[0], (404, 501))

    def test_every_row_has_a_status_and_a_reason(self):
        with run_core.change(str(self.base)) as state:
            state["tickets"][1]["status"] = "failed"
        path = self.run_folder() / "manifest.md"
        path.write_text(path.read_text(encoding="utf-8").replace("| R02 | «нужно 2» | done |", "| R02 | «нужно 2» | in-ticket |")
                        + "| R03 | «цена» | placeholder | цену пришлёт | — |\n", encoding="utf-8")
        (self.project / ".env.example").write_text("A=\nexport B=\"\" # нужна\nC=1\nD=\n", encoding="utf-8")
        (self.project / ".env").write_text("D=%s\n" % BAIT, encoding="utf-8")
        found = views.report(self.project)
        self.assertEqual([(r["id"], r["status"], r["why"]) for r in found["requirements"]],
                         [("R01", "done", ""), ("R02", "in-ticket", "таск 02 провален"), ("R03", "placeholder", "цену пришлёт")])
        self.assertEqual((found["empty"], found["start"]), (["A", "B"], ""))
        self.assertNotIn(BAIT, json.dumps(found))
        self.assertEqual(found["deepseek"], [])
        with run_core.change(str(self.base)) as state:                 # в списке — только посаженные
            for tk in state["tickets"]:
                tk["routing"] = {"provider": "deepseek"}
        self.assertEqual(views.report(self.project)["deepseek"], ["01"])


class Open(unittest.TestCase):
    """Файл проекта открывает редактор; настоящих программ нет ни в одном тесте."""

    def setUp(self):
        self.top = ide_fakes.isolate(self)
        self.project = self.top / "проект"
        self.project.mkdir()
        self.mark = self.top / "запущен.txt"
        (self.project / "a.py").write_text("open(r'%s', 'w')\n" % self.mark, encoding="utf-8")
        (self.project / "b & c.bat").write_text('echo x > "%s"\n' % self.mark, encoding="utf-8")

    def test_the_editor_gets_the_file_and_the_file_is_not_run(self):
        seen = self.top / "seen.txt"
        fake = self.top / "editor.py"
        fake.write_text("import os, sys\nopen(%r, 'a', encoding='utf-8').write(sys.argv[1] + str(os.environ.get("
                        "'ELECTRON_RUN_AS_NODE')) + '\\n')\n" % str(seen), encoding="utf-8")
        names = ("a.py", "b & c.bat")
        with mock.patch.object(views, "_editor", lambda root, path: [sys.executable, str(fake)]), \
                mock.patch.dict(os.environ, {"ELECTRON_RUN_AS_NODE": "1"}):
            for count, name in enumerate(names, 1):           # по очереди: на Windows две дозаписи разом теряют строку
                views.open_file(self.project, name)
                window.wait_for(lambda: seen.exists() and len(seen.read_text(encoding="utf-8").splitlines()) == count, 30)
        self.assertEqual(sorted(seen.read_text(encoding="utf-8").splitlines()),
                         sorted("%sNone" % (self.project / name) for name in names))
        self.assertFalse(self.mark.exists())

    def opened(self, name="a.py"):
        with mock.patch.object(views.subprocess, "Popen") as run:
            views.open_file(self.project, name)
        return run.call_args[0][0]

    @unittest.skipUnless(lab.WIN, "Windows")
    def test_windows_takes_code_exe_past_cmd_and_never_a_planted_one(self):
        notepad = os.path.join(os.environ["SystemRoot"], "System32", "notepad.exe")
        for home, wanted in ((self.top / "vs code", None), (self.project / "tools", notepad)):
            (home / "bin").mkdir(parents=True)
            (home / "Code.exe").write_bytes(b"")
            (home / "bin" / "code.cmd").write_text("exit 1\n")
            with mock.patch.dict(os.environ, {"PATH": str(home / "bin")}):
                self.assertEqual(self.opened(), [wanted or str(home / "Code.exe"), str(self.project / "a.py")])
        self.assertEqual(self.opened(), [notepad, str(self.project / "a.py")])

    def test_linux_opens_any_file_in_a_text_editor_or_not_at_all(self):
        """Программу по типу файла не ищем: report.html открыл бы браузер и выполнил его скрипт."""
        for there, wanted in (({"kate", "xdg-open"}, ["/usr/bin/kate"]), ({"xdg-open"}, None)):
            with mock.patch.object(views.os, "name", "posix"), mock.patch.object(views.sys, "platform", "linux"), \
                    mock.patch.object(views, "_program", lambda root, name: "/usr/bin/" + name if name in there else None):
                for name in ("a.py", "report.html", "x.svg", "x.desktop"):
                    if wanted:
                        self.assertEqual(views._editor(str(self.project), str(self.project / name)), wanted)
                    else:
                        with self.assertRaises(views.ViewError):
                            views._editor(str(self.project), str(self.project / name))

    def test_nothing_outside_the_project_is_opened(self):
        (self.top / "чужой.txt").write_text("x")
        wrong = ["", None, 5, "../чужой.txt", "a/../../чужой.txt", "..\\чужой.txt", str(self.top / "чужой.txt"), "/etc/passwd",
                 "//server/share/x", "\\\\server\\share\\x", "C:чужой.txt", "нет.txt", ".", "a.py\n"]
        if lab.WIN:
            wrong.append("a.py:поток")
        else:
            (self.project / "link").symlink_to(self.top / "чужой.txt")
            wrong.append("link")
        with mock.patch.object(views.subprocess, "Popen") as run:
            for path in wrong:
                with self.subTest(path), self.assertRaises(views.ViewError):
                    views.open_file(self.project, path)
        run.assert_not_called()


class Refused(Case):
    def test_only_typed_words_pass_and_only_through_the_window(self):
        before = (self.base / "state.js").read_bytes()
        for kind, ident in (("drop", "R02"), ("reset", "01"), ("finish", "")):
            for text in ("", "  \n\t", "\u200b", "…!"):
                self.assertEqual(self.words(kind, ident, text), (409, {"ok": False, "error": "empty"}), (kind, text))
            for name in (kind, "words"):
                self.assertEqual(self.client.post("/api/action", name=name, ticket="01", ident=ident, text="сдавай так"),
                                 (409, {"ok": False, "error": "bad-request"}))
        self.assertEqual(self.words("drop", "R02", "снять")[1]["error"], "few-words")
        for wrong in ({}, {"kind": "drop"}, {"kind": ["drop"], "ident": "R02", "text": "не нужно"}, {"kind": "drop", "ident": "D01", "text": "а б"},
                      {"kind": "finish", "ident": "x", "text": "а б"}, {"kind": "reset", "ident": "--x", "text": "а б"},
                      {"kind": "reset", "ident": "01", "text": 5}, {"kind": "opus", "ident": "", "text": "а б"}):
            self.assertEqual(self.client.post("/api/words", **wrong)[1], {"ok": False, "error": "bad-request"}, wrong)
        body = {"kind": "finish", "ident": "", "text": "сдавай как есть"}
        for sent in ({"token": None}, {"token": "чужой".encode().hex()}, {"Origin": None}, {"Origin": "http://evil.example"},
                     {"Content_Type": "text/plain"}):
            self.assertEqual(self.client.call("POST", "/api/words", body, **sent)[0], 403, sent)
        self.assertEqual(((self.base / "state.js").read_bytes(), self.app.running, self.claude.sessions()), (before, False, []))

    def test_a_running_engine_takes_no_words(self):
        self.rules["Согласен"] = None
        self.work("build")
        self.assertEqual(self.words("finish", "", "сдавай как есть")[1]["error"], "running")


class Returned(Case):
    def test_a_failed_ticket_comes_back_with_the_very_words(self):
        run_moves.move_ticket(str(self.base), ["01"], "start")
        run_moves.move_ticket(str(self.base), ["01"], "fail", note="красная")
        text = "Починил сервер —  «пробуй» ещё"
        self.done(self.say("reset", "01", text))
        ticket = self.state()["tickets"][0]
        self.assertEqual((ticket["status"], ticket["reopenedByUser"], self.cards()), ("pending", [text], []))
        self.assertIn("не провален", self.say("reset", "02", text)["reason"])


class AsIs(Case):
    TEXT = "Сдавай так, второй файл сделаю сам"

    def landed(self):
        state = self.state()
        self.assertEqual((bool(state["finishedAt"]), state["landedWith"]["byUser"]), (True, self.TEXT))
        self.assertEqual(lab.git(self.project, "log", "-1", "--format=%s"), review.LANDED)
        self.assertEqual((self.record(), self.claude.sessions()), (None, []))
        shown = self.client.state()
        self.assertEqual(shown["report"]["by_user"], self.TEXT)
        self.assertNotIn("Проверено той же моделью", self.output())
        return "\n".join(shown["landed"]["caveats"])

    def test_an_unfinished_run_lands_with_the_words_and_every_caveat(self):
        self.done(self.say("finish", "", self.TEXT))
        text = self.landed()
        for part in ("незавершённые таски: 01, 02", "G4", "R01, R02"):
            self.assertIn(part, text)

    def test_after_targeted_landings_the_whole_check_runs_first(self):
        with run_core.change(str(self.base)) as state:
            state["targetedLands"] = ["01"]
        broken = self.project / "src" / "broken.txt"
        broken.parent.mkdir(exist_ok=True)
        broken.write_text("broken", encoding="utf-8")
        self.stopped(self.say("finish", "", self.TEXT), "полная проверка не прошла, сдачи не было")
        self.assertEqual((self.state().get("finishedAt"), self.record(), self.state()["targetedLands"]), (None, None, ["01"]))
        broken.unlink()
        self.done(self.say("finish", "", self.TEXT))
        self.landed()
        self.assertFalse(self.state().get("targetedLands"))

    def test_an_open_blocker_is_not_lifted_by_words(self):
        self.ap("blocker", "open", "--note", reviewing.NOTE)
        last = self.say("finish", "", self.TEXT)
        self.stopped(last, "B01")
        self.assertEqual((self.state().get("finishedAt"), self.record()), (None, None))

    def test_killed_around_the_landing(self):
        """Сняли до сдачи — слова надо набрать снова; между сдачей и коммитом — коммит доделывается."""
        with mock.patch.object(review.run_life, "finish_run", side_effect=KeyboardInterrupt):
            self.assertEqual(self.say("finish", "", self.TEXT)["code"], 130)
        self.assertFalse(review.opened(self.project, self.state()))
        with mock.patch.object(plan.Planning, "_commit_own", side_effect=KeyboardInterrupt):
            self.assertEqual(self.say("finish", "", self.TEXT)["code"], 130)
        self.open_window()
        self.app.wake()
        self.go()
        self.landed()


class Dropped(Case):
    def gates(self):
        return {name: gate["ok"] for name, gate in self.state()["gates"].items()}

    def test_the_review_session_edits_the_row_and_the_words_reach_it_verbatim(self):
        self.turns(self.dropping())
        self.done(self.say("drop", "R02", "  второй файл |\nмне больше не нужен "))
        prompt, = self.said_to()
        self.assertIn("\n<<<\n%s\n>>>" % WORDS, prompt)
        self.assertIn("ты ревью этого прогона", prompt)
        self.assertEqual(self.rows_of()["R02"], {"id": "R02", "quote": "«нужно 2»", "status": "dropped", "why": "пользователь: «%s»" % WORDS})
        self.assertEqual((self.cards("Требование"), self.record(), self.gates()), ([], None, {"G1": True, "G2": True, "G3": True, "G4": False}))
        self.assertIn("R02 снято твоими словами", self.output())
        brief, = self.run_folder().glob("*-brief.md")           # в бриф слова дописала IDE, утверждение плана в силе
        self.assertEqual(brief.read_text(encoding="utf-8"), reviewing.BRIEF + "\nО требовании «нужно 2»: %s\n" % WORDS)
        self.assertTrue(plan.approved(self.project))
        self.assertIn("файл брифа не трогай", prompt)
        self.assertIn("уже снято", self.say("drop", "R02", WORDS)["reason"])
        self.assertIn("не найдено", self.say("drop", "R77", WORDS)["reason"])
        self.assertEqual(len(self.claude.sessions()), 1)

    def test_the_words_lift_no_other_row(self):
        self.turns(self.dropping(extra="мне больше не нужен"))
        self.rules["Требование изменено"] = "вернуть как было"
        self.done(self.say("drop", "R02", WORDS))
        self.assertEqual([c["question"].count("R01: строка снята без твоих слов") for c in self.cards("Требование изменено")], [1])
        self.assertEqual([self.rows_of()[i]["status"] for i in ("R01", "R02")], ["in-ticket", "dropped"])

    def test_a_piece_of_the_words_is_not_enough(self):
        self.turns(self.dropping("мне больше не нужен"))
        self.rules["Требование изменено"] = "вернуть как было"
        self.done(self.say("drop", "R02", WORDS))
        self.assertEqual((len(self.cards("Требование изменено")), self.rows_of()["R02"]["status"]), (1, "in-ticket"))

    def test_other_words_in_the_row_are_not_accepted(self):
        self.turns(self.dropping("второй файл никому не нужен"))
        self.rules["Требование изменено"] = "вернуть как было"
        self.done(self.say("drop", "R02", WORDS))
        self.assertIn("R02: строка снята без твоих слов", self.cards("Требование изменено")[0]["question"])
        self.assertNotEqual(self.rows_of()["R02"]["status"], "dropped")
        self.assertIn("R02 не снято", self.output())

    def test_a_ticket_taken_out_of_the_plan_needs_a_new_approval(self):
        path = (self.run_folder() / "tickets" / "02-t.md").relative_to(self.project).as_posix()
        steps = self.dropping()
        self.turns([steps[0], {"remove": path}, reviewing.ap("tickets"), *steps[1:]])
        self.rules["План готов"] = None
        self.assertIn("План готов", self.say("drop", "R02", WORDS))       # сразу карточка нового плана, а не отказ
        self.assertNotIn("Правка не твоя", self.output())
        self.rules["План готов"] = plan.APPROVE["plan"]
        self.done(self.go())
        self.assertEqual((plan.approved(self.project), [t["id"] for t in self.state()["tickets"]]), (True, ["01"]))
        self.assertEqual((self.record(), len(self.claude.sessions())), (None, 1))        # снятие второй раз не оплачено

    def test_the_next_drop_shows_the_changed_plan_first(self):
        name = next((self.run_folder() / "tickets").glob("02-*.md"))
        name.write_text(name.read_text(encoding="utf-8") + "\nправка из чата\n", encoding="utf-8")
        self.ap("tickets")
        self.ap("check-plan")
        self.turns(self.dropping())
        self.rules["План готов"] = None
        self.assertIn("План готов", self.say("drop", "R02", WORDS))
        self.rules["План готов"] = plan.APPROVE["plan"]
        self.done(self.go())
        self.assertEqual(self.rows_of()["R02"]["status"], "dropped")

    def test_a_drop_not_begun_is_forgotten_and_the_manifest_stays_as_it_is(self):
        path = self.run_folder() / "manifest.md"
        was = path.read_bytes()
        for now in (was, was.replace("| R02 | «нужно 2» | in-ticket | — |".encode(), "| R02 | «нужно 2» | dropped | решили в чате |".encode())):
            path.write_bytes(was)
            self.rules["Согласен"] = "нет"
            self.assertEqual(self.say("drop", "R02", WORDS)["code"], 1)
            self.assertEqual((self.record()["at"], path.read_bytes()), ("drop", was))
            path.write_bytes(now)                              # пока снятие стояло, строку поправил чат
            self.rules.update({"Продолжить ": "не снимать R02", "Согласен": None})
            self.assertIn("Согласен", self.work("build"))      # сборка пошла дальше, к своему согласию
            self.assertEqual((self.record(), self.claude.sessions(), path.read_bytes()), (None, [], now))
            self.app.action("stop", {})
            self.assertTrue(window.wait_for(lambda: not self.app.running))
        self.assertNotEqual(now, was)

    def test_a_program_that_did_not_start_leaves_the_way_back(self):
        with mock.patch.object(plan.Planning, "_session", side_effect=plan.executors.ExecutorError("не запустилась")):
            self.assertEqual(self.say("drop", "R02", WORDS)["code"], 1)
        self.rules["Продолжить "] = None
        self.work("build")
        self.assertIn("не снимать R02", [o["label"] for o in self.cards("Продолжить ")[-1]["options"]])

    def test_a_permit_refused_before_the_start_leaves_the_way_back(self):
        with mock.patch.object(plan.executors.Claude, "run", side_effect=plan.permits.PermitError("отказ")):
            self.assertEqual(self.say("drop", "R02", WORDS)["code"], 1)
        self.assertEqual((self.record()["step"], self.record()["before"] is None), ("ready", False))

    def test_a_permit_failing_after_the_turn_offers_no_way_back(self):
        self.turns(self.dropping())
        with mock.patch.object(plan.permits.Permits, "close", side_effect=plan.permits.PermitError("занят")):
            self.assertEqual(self.say("drop", "R02", WORDS)["code"], 1)
        self.assertEqual(self.rows_of()["R02"]["status"], "dropped")
        self.assertEqual((self.record()["step"], self.record()["before"]), ("replied", None))

    def test_a_drop_once_begun_offers_no_way_back(self):
        self.turns([*self.dropping()[:2], {"say": "смотрю"}, {"interrupt": {}}])
        threading.Thread(target=lambda: (window.wait_for(lambda: "смотрю" in self.output()), time.sleep(0.3),
                                         self.app.action("stop", {})), daemon=True).start()
        self.assertEqual(self.say("drop", "R02", WORDS)["code"], 130)
        self.assertEqual(self.rows_of()["R02"]["status"], "dropped")
        self.rules["Продолжить "] = None
        self.assertIn("Продолжить ту же сессию ревью", self.work("build"))
        self.assertEqual([o["label"] for o in self.cards("Продолжить ")[-1]["options"]], ["продолжить", "остановить"])

    def test_an_open_session_gets_the_words_and_accepts_again(self):
        """Снято на карточке приёмки сдачи: прежняя приёмка не считается, идёт новая."""
        with run_core.change(str(self.base)) as state:
            state["mode"] = "manual"
        self.built()
        with run_core.change(str(self.base)) as state:
            state["mode"] = "manual"
        self.turns(reviewing.CLEAN, reviewing.SEEN, reviewing.ASKED)
        self.assertIn("Принять сдачу?", self.work("build"))
        self.killed()
        self.turns(self.dropping(), reviewing.SEEN, reviewing.ASKED)
        before = self.state()["blind"], self.state()["waiting"], self.record()["text"]
        self.rules["Продолжить "] = "не снимать R02"           # передумал до хода: всё как было, карточка сдачи ждёт
        self.done(self.say("drop", "R02", WORDS))
        self.assertEqual((self.state()["blind"], self.state()["waiting"], self.record()["text"], self.claude.sessions()), (*before, []))
        self.rules["Продолжить "] = "продолжить"
        self.done(self.say("drop", "R02", WORDS))
        self.assertEqual((self.resumed(), len(self.cards("ту же сессию ревью"))), (["fake-session-1"], 2))
        state = self.state()
        self.assertEqual((state["blindRounds"], state["blind"], "G4" in state["gates"]), (0, None, False))
        self.rules["Принять сдачу"] = review.ACCEPT
        self.done(self.work("build"))
        self.assertEqual((bool(self.state()["finishedAt"]), self.state().get("landedWith")), (True, None))
        self.assertEqual(len(self.said_to("Приёмка.")), 1)

    def test_a_kill_in_the_middle_goes_on_with_the_same_words(self):
        self.turns([{"say": "смотрю"}, {"interrupt": {}}], self.dropping())
        threading.Thread(target=lambda: (window.wait_for(lambda: "смотрю" in self.output()), time.sleep(0.3),
                                         self.app.action("stop", {})), daemon=True).start()
        self.assertEqual(self.say("drop", "R02", WORDS)["code"], 130)
        self.open_window()
        self.rules["План готов"] = None
        self.claude.scenario(turns=[self.dropping(), reviewing.CLEAN, reviewing.CLEAN, reviewing.SEEN, reviewing.LAND],
                             tickets={"01": [lab.work(1)], "02": [lab.work(2)]})
        self.done(self.work("build"))
        self.assertIn(WORDS, self.said_to()[0])
        self.assertEqual((self.rows_of()["R02"]["status"], bool(self.state()["finishedAt"])), ("dropped", True))
        blind, = self.said_to("Приёмка.")
        self.assertEqual((blind.count(WORDS), blind.count("## Дополнения")), (1, 1))


class Planned(planning.Case):
    def setUp(self):
        with mock.patch.object(planning, "FAKE", reviewing.FAKE):
            super().setUp()

    def test_a_drop_after_the_plan_of_the_window_shows_the_new_plan(self):
        """Снятие до сборки меняет таск: карточка нового плана, его можно и вернуть с замечанием."""
        words = "экспорт мне больше не нужен"
        self.done(self.begin(planning.SPEC_TURN, planning.PLAN_TURN))
        title = planning.write_plan("Без экспорта")[1]
        row = planning.MANIFEST % ("dropped", "пользователь: «%s»" % words)
        self.turns([{"write": ["RUN/manifest.md", row]}, title, reviewing.ap("tickets"), reviewing.ap("check-plan"),
                    reviewing.past("coverage found=0 fixed=0 deferred=0"), reviewing.said("снято")],
                   [reviewing.ap("check-plan"), planning.wait("plan"), planning.end()])
        self.rules.update(lab.Human.DEFAULT, **{"План готов": None})
        self.assertEqual(self.app.words("drop", "R02", words), {"ok": True})
        self.assertIn("План готов", self.go())
        self.assertEqual(self.cards("План готов")[-1]["type"], "approve")
        self.assertNotIn("в чате", self.output())
        self.rules["План готов"] = ["назови таск понятнее", plan.APPROVE["plan"]]
        self.done(self.go())
        self.assertIn("назови таск понятнее", self.prompts()[-1])
        self.assertEqual((plan.approved(self.project), self.record()), (True, None))

    def test_the_planner_gets_the_words_while_it_plans(self):
        words = "PDF мне совсем не нужен"
        self.turns(planning.SPEC_TURN, [*planning.write_spec(status="dropped", why="пользователь: «%s»" % words),
                                        planning.wait("spec"), planning.end()], planning.PLAN_TURN)
        self.rules["Спецификация готова"] = None
        self.assertIn("Спецификация готова", self.begin())
        self.assertEqual(self.app.words("drop", "R02", words), {"ok": False, "error": "running"})
        self.app.action("stop", {})
        self.assertTrue(window.wait_for(lambda: not self.app.running))
        self.rules["Продолжить "] = "не снимать R02"
        self.assertEqual(self.app.words("drop", "R02", words), {"ok": True})
        self.assertIn("Спецификация готова", self.go())        # передумал — та же карточка, запуска не было
        self.assertEqual(len(self.claude.sessions()), 1)
        self.app.action("stop", {})
        self.assertTrue(window.wait_for(lambda: not self.app.running))
        self.rules["Продолжить "] = "продолжить"
        self.assertEqual(self.app.words("drop", "R02", words), {"ok": True})
        self.rules["Спецификация готова"] = plan.APPROVE["spec"]
        self.done(self.go())
        self.assertIn("\n<<<\n%s\n>>>" % words, self.prompts()[1])
        self.assertEqual(self.resumed(), [None, "fake-session-1", "fake-session-1"])
        self.assertEqual(self.cards("Требование изменено"), [])
        self.assertTrue(plan.approved(self.project))


PAGE = window.DOM.replace("  const out = {}, past", """  Node.prototype.showModal = function () { this.shown = true; };
  Node.prototype.close = function () { this.shown = false; };
  const out = {}, past""", 1).replace("""  console.log(JSON.stringify(out));""", """
  const press = async (box, text) => { await box.querySelectorAll("button").find((b) => b.textContent === text).on.click(); await wait(); };
  const report = {requirements: [{id: "R01", quote: "<b>раз</b>", status: "done", why: ""}, {id: "R02", quote: "два", status: "placeholder", why: "цена"},
    {id: "R03", quote: "три", status: "in-ticket", why: ""}, {id: "R04", quote: "четыре", status: "dropped", why: "не надо"}], empty: ["SMTP"], start: "py x", by_user: "", deepseek: []};
  tab = await open([], {running: false, tickets: [{...row, status: "failed"}], limits: {runs: 9, minutes: 60, tokens: 100, usd: 5, hours: 24}, report});
  out.report = tab.get("report").textContent + tab.get("report-title").textContent + tab.get("report-body").textContent;
  out.drops = tab.get("report-body").querySelectorAll("button").length;
  const box = tab.get("words"), text = () => box.querySelector("textarea");
  await press(tab.get("tickets"), "Вернуть в очередь");
  out.words = {shown: box.shown, empty: text().value, off: box.querySelectorAll("button")[0].disabled};
  const before = posts.length;
  text().value = "  "; text().on.input();
  await box.querySelector("form").requestSubmit();
  out.words.blank = posts.length - before;
  text().value = " чинил сам "; text().on.input();
  await box.querySelector("form").requestSubmit(); await wait();
  out.words.sent = posts.at(-1); out.words.closed = !box.shown;
  await press(tab.get("report-body"), "Снять");
  out.words.again = text().value;
  await tab.get("as-is").on.click();
  text().value = "сдавай так"; text().on.input();
  await box.querySelector("form").requestSubmit(); await wait();
  out.words.finish = posts.at(-1);
  tab.state.running = true;
  await tab.again();
  out.busy = [tab.get("as-is").hidden, tab.get("report-body").querySelectorAll("button").every((b) => b.disabled)];
  console.log(JSON.stringify(out));""")


@unittest.skipUnless(window.NODE, "node is not installed")
class Page(unittest.TestCase):
    def test_the_words_window_is_empty_and_the_report_names_every_row(self):
        with tempfile.TemporaryDirectory() as folder:
            script = Path(folder) / "page.js"
            script.write_text(PAGE, encoding="utf-8")
            r = subprocess.run([window.NODE, str(script), str(window.PAGE)], capture_output=True, encoding="utf-8", timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        seen = json.loads(r.stdout)
        for part in ("сделано 1 из 4", "R01 — сделано<b>раз</b>", "R02 — заглушкадвацена", "R03 — в работетрипричина не названа",
                     "R04 — сняточетырене надо", "SMTP", "py x"):
            self.assertIn(part, seen["report"])
        self.assertEqual((seen["drops"], seen["busy"]), (3, [True, True]))
        self.assertEqual(seen["words"], {
            "shown": True, "empty": "", "off": True, "blank": 0, "closed": True, "again": "",
            "sent": {"kind": "reset", "ident": "02", "text": " чинил сам "}, "finish": {"kind": "finish", "ident": "", "text": "сдавай так"}})


class Measure(unittest.TestCase):
    def test_the_measurement_runs_without_a_model(self):
        r = subprocess.run([sys.executable, "-B", str(lab.ROOT / "tools" / "measure-ide.py"), "--events", "20"], capture_output=True,
                           env=dict(os.environ, PYTHONUTF8="1"), timeout=120)
        out = r.stdout.decode("utf-8", "replace")
        self.assertEqual(r.returncode, 0, out + r.stderr.decode("utf-8", "replace"))
        for part in ("медиана", "МБ", "событий 20"):
            self.assertIn(part, out)


if __name__ == "__main__":
    unittest.main()
