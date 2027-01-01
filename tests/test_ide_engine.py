"""Цикл прогона и команда IDE (spec §6): всё во временных папках, поддельный claude, ядро и git настоящие.

Запуск:  python -m unittest discover -s tests -p test_ide_engine.py
"""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import ide_fakes

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "skills" / "shopfloor" / "tools"
sys.path.insert(0, str(ROOT / "ide"))
sys.path.insert(0, str(TOOLS))
import claude_stream  # noqa: E402
import console  # noqa: E402
import engine  # noqa: E402
import home  # noqa: E402
import journal  # noqa: E402
import permits  # noqa: E402
from executors import claude as claude_exec
from executors import dsh as dsh_exec
from executors.base import UNANSWERED
import run_core  # noqa: E402
import run_land  # noqa: E402
import run_life  # noqa: E402
import run_moves  # noqa: E402
import views  # noqa: E402
import state_io  # noqa: E402
import watch  # noqa: E402

WIN = os.name == "nt"
SH = shutil.which("sh")          # до подмены PATH: хукам проекта на Windows нужна оболочка
TOKEN ="ghp_" + "a1B2c3D4e5" * 4
KEY = "ds-test-" + "Zq7mX4pA2b" * 3          # выдуманный ключ DeepSeek
MARK = "[REDACTED:DEEPSEEK_API_KEY]"
FULL = "Полная проверка: `\"%s\" check.py`" % sys.executable
CHECK = """import pathlib, sys
texts = [p.read_text() for p in pathlib.Path("src").rglob("*.txt")]
if any("tamper" in t for t in texts):
    for p in pathlib.Path(".shopfloor").glob("*/interfaces.md"):
        p.write_bytes(p.read_bytes() + b"x")
bad = any("broken" in t for t in texts)
print("Ran 3 tests in 0.1s\\n\\n" + ("FAIL: test_x (m.C)\\nFAILED (failures=1)" if bad else "OK"), file=sys.stderr)
sys.exit(1 if bad else 0)
"""
REPLY = "STATUS: DONE\nFILES: src/t{n}/a.txt\nINTERFACES: build_t{n}(x) -> y\nCONCERNS: —"
LATER = 3600             # часы IDE в тестах: записи проекта-образца не «свежие»


def answer(ended="DONE", text=None, **fields):
    return {"result": dict({"result": text or "STATUS: %s\nFILES: —" % ended}, **fields)}


def work(n, *steps, text=None):
    """Обычный запуск таска n: пишет файл в свою зону и отвечает по договору."""
    return list(steps) + [{"write": ["src/t%d/a.txt" % n, "ok %d\n" % n]},
                          {"result": {"result": text or REPLY.format(n=n)}}]


def ticket_text(n, deps, review="нет"):
    return ("# %02d — Таск %d\n\n**Требования:** R%02d\n**Зависит от:** %s\n**Зона:** `src/t%d/`\n**Волна:** %d\n"
            "**Ревью:** %s\n**Модель:** обычная\n**Класс:** механический\n**Причина класса:** типовая задача\n\n"
            "## Разделы спецификации\n\n`spec.md` §%d.\n\n## Критерии приёмки\n\n- [ ] файл есть\n"
            % (n, n, n, "%02d" % deps if deps else "—", n, n, review, n))


def git(project, *args):
    return subprocess.run(["git", "-C", str(project), *args], check=True, capture_output=True).stdout.decode(
        "utf-8", "replace").strip()


def build_template(top, count):
    """Проект с планом, сделанным «в чате»: настоящее ядро, G1 и G3, коммит плана."""
    project = top / ("template%d" % count)
    project.mkdir()
    git(project, "init", "-q")
    (project / "AGENTS.md").write_text("памятка проекта\n", encoding="utf-8")
    (project / "check.py").write_text(CHECK, encoding="utf-8")
    (project / ".gitignore").write_text("__pycache__/\n", encoding="utf-8")
    base = project / ".shopfloor"
    base.mkdir()
    for path in TOOLS.glob("*.py"):
        shutil.copy(path, base / path.name)
    run_life.start_run(str(base), "demo", title="Демо", skill_dir=str(ROOT / "skills" / "shopfloor"))
    run = base / run_core.read(str(base))["dir"]
    rows = "".join("| R%02d | «нужно %d» | in-spec | — | spec §%d |\n" % (n, n, n) for n in range(1, count + 1))
    (run / "manifest.md").write_text("# Манифест\n\n| ID | Из брифа | Статус | Основание | Где |\n|---|---|---|---|---|\n"
                                     + rows, encoding="utf-8")
    (run / "spec.md").write_text("# Спецификация\n\n" + "".join(
        "## §%d. Часть %d\n\nтекст части %d\n\n" % (n, n, n) for n in range(1, count + 1)), encoding="utf-8")
    (run / "interfaces.md").write_text("# Интерфейсы\n\n%s\n" % FULL, encoding="utf-8")
    for n in range(1, count + 1):
        (run / "tickets" / ("%02d-t.md" % n)).write_text(ticket_text(n, n - 1, "да — фундамент" if n == 1 else "нет"),
                                                         encoding="utf-8")
    run_moves.publish_plan(str(base))
    problems = run_moves.verify_plan(str(base))
    assert not problems, problems
    for stage in ("manifest", "spec", "plan"):
        run_moves.move_stage(str(base), stage, "done")
    git(project, "add", "-A")
    git(project, "commit", "-qm", "plan")
    return project


class Human:
    """Человек за консолью: `rules` — {часть вопроса: ответ или список ответов по очереди}."""

    DEFAULT = {"Согласен": "Спрашивать", "Разрешение на сборку уже есть": "использовать остаток", "Выдать разрешение": "да",
               "Брать следующий": "да", "Запусков модели": "", "Минут работы": "", "Токенов": "",
               "Долларов": "", "Срок разрешения": ""}

    def __init__(self, rules=None, on_say=None, on_ask=None):
        self.rules = dict(self.DEFAULT, **(rules or {}))
        self.said, self.asked, self.on_say, self.on_ask = [], [], on_say, on_ask

    def say(self, text):
        self.said.append(str(text))
        if self.on_say:
            self.on_say(str(text))

    def _pick(self, question):
        self.asked.append(question)
        if self.on_ask:
            self.on_ask(question)
        for part, value in self.rules.items():
            if part in question:
                if isinstance(value, list):
                    return value.pop(0) if value else None
                return value
        return None

    def ask(self, question, options):
        value = self._pick(question)
        assert value is None or value in options, (question, options, value)
        return value

    def text(self, question):
        return self._pick(question)

    def output(self):
        return "\n".join(self.said)


class Case(unittest.TestCase):
    COUNT = 2

    def setUp(self):
        self.top = ide_fakes.isolate(self)
        if SH:
            os.environ["PATH"] += os.pathsep + os.path.dirname(SH)
        (self.top / "home" / ".gitconfig").write_text(
            "[user]\n\tname = t\n\temail = t@e\n[init]\n\tdefaultBranch = main\n[core]\n\tautocrlf = false\n"
            "[maintenance]\n\tauto = false\n[gc]\n\tauto = 0\n",     # фоновое обслуживание мешает copytree
            encoding="utf-8")
        self.project = self.make()
        self.base = self.project / ".shopfloor"
        self.claude = ide_fakes.FakeClaude(self.top / "bin")
        self.dsh = ide_fakes.FakeDsh(self.top / "bin")
        self.find = lambda name: self.claude.find(name) or self.dsh.find(name)      # движок находит обе подделки
        self.plan({n: [work(n)] for n in range(1, self.COUNT + 1)})

    def make(self, name="проект один"):
        project = self.top / name
        shutil.copytree(build_template(self.top, self.COUNT), project)
        shutil.rmtree(self.top / ("template%d" % self.COUNT), onerror=_writable)
        return project

    def plan(self, tickets, **extra):
        self.claude.scenario(tickets={"%02d" % n: queue for n, queue in tickets.items()}, **extra)

    def ide(self, human=None, project=None, later=LATER, find=None, **kwargs):
        built = engine.Engine(str(project or self.project), human or Human(), find=find or self.find,
                              clock=lambda: time.time() + later, **kwargs)
        built.pause = 0
        return built

    def run_ide(self, rules=None, human=None, **action):
        self.human = human or Human(rules)
        self.engine = self.ide(self.human)
        return self.engine.run(**action)

    def state(self):
        return run_core.read(str(self.base))

    def set_route(self, n, **route):
        """Маршрут таска n, записанный в обход ядра: так ядро его бы не приняло."""
        with run_core.change(str(self.base)) as state:
            state["tickets"][n - 1]["routing"] = route

    def ticket(self, ident):
        return next(t for t in self.state()["tickets"] if t["id"] == ident)

    def statuses(self):
        return [t["status"] for t in self.state()["tickets"]]

    def run_folder(self):
        return self.base / self.state()["dir"]

    def commits(self, ident):
        out = git(self.project, "log", "--format=%(trailers:key=Shopfloor-Ticket,valueonly,separator=%x2c)")
        return out.split("\n").count(ident)

    def rows(self, event=None):
        found = journal.Journal(home.folder(str(self.project))).read()
        return [r for r in found if event is None or r["event"] == event]

    def prompts(self, ident=None):
        rows = [r["prompt"] for r in self.claude.calls("prompt")]
        return [p for p in rows if ident is None or p.startswith("Таск %s." % ident)]

    def permit_file(self):
        return home.folder(str(self.project)) / permits.FILE


def _writable(function, path, info):
    os.chmod(path, 0o700)
    function(path)


class Build(Case):
    COUNT = 5

    def test_five_tickets_reach_the_last_commit_and_the_chat_accepts_them_for_review(self):
        before = git(self.project, "rev-list", "--count", "HEAD")
        self.assertEqual(self.run_ide(), 0, self.human.output())
        self.assertEqual(self.statuses(), ["done"] * 5, self.human.output())
        self.assertEqual([self.commits("%02d" % n) for n in range(1, 6)], [1] * 5)
        self.assertEqual(int(git(self.project, "rev-list", "--count", "HEAD")), int(before) + 5)
        self.assertEqual(git(self.project, "status", "--porcelain", "--", ":!.shopfloor"), "")
        first, second = self.prompts()[0], self.prompts("02")[0]
        for part in ("Исполнителю таска", "# 01 — Таск 1", "## §1. Часть 1", "Полная проверка", "src/t1/", "AGENTS.md",
                     "по одной простой команде"):
            self.assertIn(part, first)
        self.assertNotIn("## §2. Часть 2", first)                      # только названные разделы
        self.assertIn("Построено: таск 01", second)                    # второй видит, что построил первый
        self.assertIn("build_t1(x) -> y", second)
        calls = self.claude.sessions()
        self.assertEqual({c["bytecode"] for c in calls}, {"1"})
        self.assertEqual(len(calls), 5)
        text = self.human.output()
        self.assertIn("Anthropic", text)                               # кому уйдёт код
        self.assertIn("Полная проверка", text)
        self.assertIn("точечного ревью", text)
        self.assertIn("01", text.split("точечного ревью")[1].split("\n")[0])
        self.assertIn("/shopfloor", text)
        self.assertEqual(self.state()["stages"][5]["id"], "build")
        self.assertEqual(self.state()["stages"][5]["status"], "done")
        r = subprocess.run([sys.executable, str(self.base / "ap.py"), "stage", "review", "--no-serve"],
                           cwd=str(self.project), capture_output=True, text=True, encoding="utf-8", errors="replace",
                           env=dict(os.environ, SHOPFLOOR_NO_UPDATE_CHECK="1"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


class LiveRun(Case):
    """Что показал живой запуск: режим «Авто», вопрос, снятый остановкой, малый остаток разрешения."""

    def test_pip_and_python_of_the_acceptance_go_to_the_python_of_the_copy(self):
        python = "C:/a b/.venv/Scripts/python.exe"
        for command, expected in (("pip install -r requirements.txt", "'%s' -m pip install -r requirements.txt" % python),
                                  ("py -3 app.py", "'%s' app.py" % python), ("pytest", "'%s' -m pytest" % python),
                                  ('python todo.py add "x; python y"', "'%s' todo.py add \"x; python y\"" % python),
                                  ("npm test", "npm test"), ("cat python", "cat python"),
                                  ("ls && pip install -r r.txt | tail -5", "ls && '%s' -m pip install -r r.txt | tail -5" % python),
                                  ("python a.py; python b.py", "'%s' a.py; '%s' b.py" % (python, python))):
            self.assertEqual(claude_exec.in_venv(command, python), expected, command)
        check = "python -m compileall src && python -m unittest"
        self.assertEqual(claude_exec.in_venv(check, "/v/python"),
                         "/v/python -m compileall src && /v/python -m unittest")

    def options_asked(self, rules):
        """Человек, запоминающий варианты карточек."""
        human, seen = Human(rules), []
        real = human.ask
        human.ask = lambda question, options: (seen.append((question, list(options))), real(question, options))[1]
        return human, seen

    def test_the_consent_card_offers_auto_and_the_session_runs_project_code_in_it(self):
        run = {"ask": ["Bash", {"command": "python check.py --only t1"}]}
        for choice, asked in (("Авто", 0), ("Спрашивать", 1)):
            with self.subTest(choice):
                project = self.make(choice)
                self.plan({1: [work(1, run)], 2: [work(2)]})
                human, seen = self.options_asked({"Согласен": choice, "Агент просит": "да"})
                self.assertEqual(self.ide(human, project=project).run(), 0, human.output())
                question, options = next(x for x in seen if "Согласен" in x[0])
                self.assertEqual(options, ["Авто", "Спрашивать", "нет"])
                for part in ("по умолчанию", "может больше, чем видно по команде", "приёмка без вопроса", "Файлы зависимостей"):
                    self.assertIn(part, question)
                head, *points = question.split("\n• ")         # жирным в окне — только вопрос
                self.assertTrue(head.endswith("Как работать агенту?"), head)
                self.assertEqual((len(points) > 3, "\n" in head), (True, False))
                self.assertNotIn("«да»", human.output())
                self.assertEqual(sum("Согласен" in q for q, _ in seen), 1)
                self.assertEqual(sum("Агент просит" in q for q, _ in seen), asked)
                scene = self.claude.calls("scene")[0]["scene"]
                self.assertEqual((scene["auto"], scene["granted"]), (choice == "Авто", True))

    def test_a_card_withdrawn_by_the_stop_is_not_a_refusal(self):
        ask = {"ask": ["Bash", {"command": "frobnicate --all"}]}
        self.plan({1: [[ask, {"interrupt": {"total_cost_usd": 0.1}}], work(1)], 2: [work(2)]})
        stop = threading.Event()

        def closing(question):
            if "Агент просит" in question:
                stop.set()
                raise KeyboardInterrupt
        human = Human(on_ask=closing)
        codes = []
        thread = threading.Thread(target=lambda: codes.append(self.ide(human, stop=stop).run()), daemon=True)
        thread.start()
        thread.join(60)
        self.assertEqual(codes, [130], human.output())
        reply, = self.claude.calls("reply")
        self.assertEqual((reply["reply"]["behavior"], reply["reply"]["message"]), ("deny", UNANSWERED))
        self.assertTrue(self.rows("end")[-1]["withdrawn"])
        self.assertIn("удержано $0.10", human.output())
        again = Human({"Таск 01 в работе": "продолжить"})
        self.assertEqual(self.ide(again).run(), 0, again.output())
        self.assertTrue(any(p.startswith("Таск 01. " + engine.CONTINUE + " " + UNANSWERED) for p in self.prompts()))
        self.assertIn("удержано $0.10", again.output())                 # и при следующем запуске видно

    def test_the_stop_is_sent_even_while_the_writer_of_the_task_is_still_ending(self):
        real = claude_stream.Session.say

        def lingering(session, text):
            real(session, text)
            time.sleep(0.3)                     # программа задание уже прочла, а поток ещё не кончился
        with mock.patch.object(claude_stream.Session, "say", lingering):
            self.test_a_card_withdrawn_by_the_stop_is_not_a_refusal()

    def test_a_small_rest_offers_a_new_permit_first_and_says_what_a_cut_launch_holds(self):
        self.plan({1: [[{"exit": 3}], work(1)], 2: [work(2)]})
        first, _ = self.options_asked({"Долларов": "1.5"})
        self.ide(first).run()
        self.assertIn("не дошёл до конца", first.output())
        self.assertIn("удержано $1.20", first.output())                 # сумму программа не сообщила: весь предел запуска
        human, seen = self.options_asked({"Разрешение на сборку уже есть": "выдать новое", "Таск 01 в работе": "начать заново"})
        self.assertEqual(self.ide(human).run(), 0, human.output())
        question, options = next(x for x in seen if "уже есть" in x[0])
        self.assertEqual(options, ["выдать новое", "использовать остаток", "остановить"])
        self.assertIn("Остаток разрешения мал: $0.30. На один запуск уходит не больше $0.24", question)

    def test_the_rest_that_runs_low_during_the_build_is_asked_about(self):
        self.plan({1: [work(1)[:-1] + [{"result": {"result": REPLY.format(n=1), "total_cost_usd": 0.9}}]], 2: [work(2)]})
        human, seen = self.options_asked({"Долларов": "1.5"})
        self.assertEqual(self.ide(human).run(), 0, human.output())
        low = [options for question, options in seen if "Остаток разрешения мал" in question]
        self.assertEqual(low, [["выдать новое", "использовать остаток", "остановить"]])


class Admission(Case):
    def refused(self, needle, human=None, **kw):
        state = (self.base / "state.js").read_bytes()
        human = human or Human()
        code = self.ide(human, **kw).run()
        self.assertEqual(code, 1, human.output())
        self.assertIn(needle, human.output())
        self.assertEqual(self.claude.sessions(), [])
        self.assertFalse(self.permit_file().exists())
        self.assertEqual((self.base / "state.js").read_bytes(), state)
        return human

    def set_state(self, **fields):
        with run_core.change(str(self.base)) as state:
            state.update(fields)

    def test_the_own_project_is_refused_from_its_root_and_any_folder(self):
        inside = self.project / "tools" / "ide"
        inside.mkdir(parents=True)
        for mine in (inside, self.project / "tools"):
            for target in (self.project, self.project / "src", self.project / "tools"):
                (self.project / "src").mkdir(exist_ok=True)
                with mock.patch.object(engine, "SELF", (mine,)):
                    self.refused("Studio лежит внутри", project=target)
        with mock.patch.object(engine, "SELF", (Path(str(inside).upper()) if WIN else inside,)):
            self.refused("Studio лежит внутри")
        other = self.make("сосед")
        with mock.patch.object(engine, "SELF", (inside,)):
            human = Human()
            self.assertEqual(self.ide(human, project=other).run(), 0, human.output())

    def test_closed_folder_strict_run_waiting_and_red_gate(self):
        closed = home.closed_file()
        closed.parent.mkdir(parents=True)
        closed.write_text(str(self.project.parent) + "\n", encoding="utf-8")
        self.assertIn("closed.txt", self.refused("закрыт").output())
        closed.unlink()
        for fields, word in (({"strictRouting": True}, "строгий"), ({"isolateTickets": True}, "изолированн"),
                             ({"sequentialHost": True}, "sequential"),
                             ({"waiting": {"kind": "plan", "since": "2026-01-01"}}, "ждёт"),
                             ({"gates": {}}, "G3")):
            with self.subTest(word):
                original = self.state()
                self.set_state(**fields)
                self.refused(word)
                run_core.save(str(self.base), original)

    def test_a_waiting_run_names_the_question_and_the_project(self):
        since = "2026-01-01T10:00:00+03:00"
        for kind, words in (("plan", "утверждение плана"), ("briefing", "вопросы по задаче")):
            with self.subTest(kind):
                self.set_state(waiting={"kind": kind, "since": since, "note": "режем на два таска?"})
                text = self.refused("ждёт ответа").output()
                for part in (words, "режем на два таска?", os.path.realpath(self.project)):
                    self.assertIn(part, text)
        self.set_state(waiting={"kind": "action", "since": since, "note": None})       # вопрос без текста
        self.assertIn("действие за тобой", self.refused("ждёт ответа").output())

    def test_without_an_interactive_console_there_is_no_permit(self):
        out = io.StringIO()
        screen = console.Console(io.StringIO("да\nда\n\n\n\n\n\nда\n"), out)
        self.assertEqual(self.ide(screen).run(), 1)
        self.assertIn("консол", out.getvalue())
        self.assertFalse(self.permit_file().exists())
        self.assertEqual(self.claude.sessions(), [])

    def test_a_secret_in_a_check_line_is_shown_around_and_cannot_be_agreed(self):
        path = self.run_folder() / "interfaces.md"
        text = path.read_text(encoding="utf-8")
        path.write_text(text.replace("check.py`", 'check.py postgres://u:pw-sekret@localhost/db;echo$IFS"ХВОСТ"`'),
                        encoding="utf-8")
        human = self.refused("секрет")
        self.assertIn('@localhost/db;echo$IFS"ХВОСТ"', human.output())
        self.assertNotIn("pw-sekret", human.output())
        self.assertFalse(any("Согласен" in q for q in human.asked))

    def test_a_long_file_path_in_a_check_line_is_no_secret(self):
        long = ("tests/auth/token/test_refresh_rotation_flow_handler.py "
                "web/token/e2e_i18n_refresh_rotation_flow_panel.svelte")
        path = self.run_folder() / "interfaces.md"
        text = path.read_text(encoding="utf-8")
        path.write_text(text.replace("check.py`", "check.py %s`" % long), encoding="utf-8")
        self.assertEqual(self.run_ide(), 0, self.human.output())
        self.assertIn(long, self.human.output())
        self.assertEqual(self.statuses(), ["done", "done"])

    def allow_rules(self, *rules):
        settings = self.project / ".claude" / "settings.json"
        settings.parent.mkdir(exist_ok=True)
        settings.write_text(json.dumps({"permissions": {"allow": list(rules)}}), encoding="utf-8")

    def test_a_key_header_in_one_rule_hides_none_of_the_next(self):
        self.allow_rules("Bash(grep -e '-----BEGIN PRIVATE KEY-----' src)", "Bash(git push:*)")
        human = self.refused("без согласия", Human({"Согласен": "нет"}))
        self.assertIn("BEGIN PRIVATE KEY-----' src)", human.output())
        self.assertIn("Bash(git push:*)", human.output())

    def test_a_secret_in_a_rule_is_hidden_and_cannot_be_agreed(self):
        key = "MIIEvQIBADANBgkqhkiG9w0BAQEFAASC"
        self.allow_rules("Bash(echo -----BEGIN PRIVATE KEY-----%s)" % key, "Bash(git push:*)")
        human = self.refused("секрет")
        self.assertNotIn(key, human.output())
        self.assertIn("Bash(git push:*)", human.output())
        self.assertFalse(any("Согласен" in q for q in human.asked))

    def test_no_consent_no_build(self):
        self.refused("без согласия", Human({"Согласен": "нет"}))
        self.refused("разрешени", Human({"Выдать разрешение": "нет"}))

    def test_fresh_foreign_write_only_shows_the_state(self):
        human = self.refused("не это окно Studio", later=0)
        self.assertIn("Повтори после", human.output())
        self.assertIn("01", human.output())

    def test_a_second_ide_only_shows_the_state(self):
        side = home.side(str(self.project))
        side.mkdir(parents=True)
        with run_core.locked(str(side)):
            human = self.refused("другое окно Studio")
        self.assertIn("pending", human.output())

    def test_foreign_edits_before_the_start_are_listed_and_untouched(self):
        (self.project / "mine.txt").write_bytes(b"mine\n")
        (self.project / "check.py").write_bytes(CHECK.encode() + b"# edit\n")
        human = Human()
        self.assertEqual(self.ide(human).run(), 1, human.output())
        self.assertIn("mine.txt", human.output())
        self.assertIn("check.py", human.output())
        self.assertEqual((self.project / "mine.txt").read_bytes(), b"mine\n")
        self.assertEqual((self.project / "check.py").read_bytes(), CHECK.encode() + b"# edit\n")
        self.assertEqual(self.claude.sessions(), [])
        self.assertEqual(self.statuses(), ["pending", "pending"])

    def test_the_project_must_be_the_root_of_the_repository(self):
        (self.project / "sub").mkdir()
        human = Human()
        self.assertEqual(self.ide(human, project=self.project / "sub").run(), 1)
        self.assertEqual(self.claude.sessions(), [])


class Replies(Case):
    def test_blocked_goes_to_the_human_and_never_to_landing(self):
        self.plan({1: [[answer("BLOCKED", "STATUS: BLOCKED\nBLOCKERS: нужен ключ стенда")], work(1)]})
        self.assertEqual(self.run_ide({"Агент не может продолжать": "", "Брать следующий": "нет"}), 0,
                         self.human.output())
        self.assertIn("нужен ключ стенда", self.human.output())
        self.assertEqual((self.statuses(), self.commits("01")), (["in-progress", "pending"], 0))
        self.assertNotIn("Построено", (self.run_folder() / "interfaces.md").read_text(encoding="utf-8"))

    def test_the_answer_of_the_human_goes_to_the_same_session(self):
        self.plan({1: [[answer("NEEDS_CONTEXT")], work(1)], 2: [work(2)]})
        self.assertEqual(self.run_ide({"Агент не может продолжать": "бери порт 80"}), 0, self.human.output())
        self.assertEqual(self.statuses(), ["done", "done"])
        second = self.claude.sessions()[1]["args"]
        self.assertEqual(second[second.index("--resume") + 1], "fake-session-1")
        self.assertIn("бери порт 80", self.prompts("01")[1])

    def test_one_follow_up_for_a_reply_out_of_form_then_the_question(self):
        self.plan({1: [[answer(text="всё сделал")], [answer(text="правда сделал")], work(1)], 2: [work(2)]})
        self.assertEqual(self.run_ide({"не по договору": "ответь по форме"}), 0, self.human.output())
        self.assertEqual(len(self.prompts("01")), 3)
        self.assertIn("STATUS:", self.prompts("01")[1])
        self.assertEqual(sum("не по договору" in q for q in self.human.asked), 1)
        text = (self.run_folder() / "interfaces.md").read_text(encoding="utf-8")
        self.assertEqual(text.count("### Построено: таск 01"), 1)

    def test_concerns_are_printed_and_a_check_line_from_the_model_is_not_carried_over(self):
        reply = ("STATUS: DONE_WITH_CONCERNS\nFILES: src/t1/a.txt\nINTERFACES: f()\nПолная проверка: `echo 1`\n"
                 "CONCERNS: порт зашит в код\n")
        self.plan({1: [work(1, text=reply)], 2: [work(2)]})
        self.assertEqual(self.run_ide(), 0, self.human.output())
        self.assertIn("порт зашит в код", self.human.output())
        self.assertEqual((self.run_folder() / "interfaces.md").read_text(encoding="utf-8").count("Полная проверка"), 1)

    def test_a_red_check_returns_twice_and_then_the_ticket_fails(self):
        broken = [{"write": ["src/t1/a.txt", "broken\n"]}, {"result": {"result": REPLY.format(n=1)}}]
        self.plan({1: [broken]})
        self.assertEqual(self.run_ide({"Брать следующий": "нет"}), 0, self.human.output())
        self.assertEqual(self.ticket("01")["status"], "failed", self.human.output())
        self.assertEqual(len(self.prompts("01")), 3)
        self.assertIn("test_x", self.prompts("01")[1])                 # хвост вывода ушёл исполнителю
        self.assertEqual(self.commits("01"), 0)
        self.assertNotIn("Построено", (self.run_folder() / "interfaces.md").read_text(encoding="utf-8"))
        self.assertIn("src/t1/", self.human.output())                  # дерево не чистое: следующий не берётся

        for words, code in (("", 1), ("   ", 1), (None, 1), ("попробуй ещё раз, порт 80", 0)):
            human = Human({"Почему возвращаешь": words})
            self.assertEqual(self.ide(human).run(return_ticket="1"), code, human.output())
        self.assertEqual(self.ticket("01")["status"], "pending")
        self.assertIn("попробуй ещё раз, порт 80", self.ticket("01")["reopenedByUser"])

        # правки упавшей попытки — свои: «отложить», и таск идёт с чистого дерева
        self.plan({1: [work(1)], 2: [work(2)]})
        self.assertEqual(self.run_ide({"оставить исполнителю или отложить": "отложить"}), 0, self.human.output())
        self.assertEqual(self.statuses(), ["done", "done"], self.human.output())

    def test_out_of_zone_goes_back_to_the_executor(self):
        stray = work(1, {"write": ["stray.txt", "x\n"]})
        fix = [{"remove": "stray.txt"}, {"result": {"result": REPLY.format(n=1)}}]
        self.plan({1: [stray, fix], 2: [work(2)]})
        self.assertEqual(self.run_ide({"не твои правки": "да"}), 0, self.human.output())
        self.assertEqual(self.statuses(), ["done", "done"], self.human.output())
        self.assertIn("stray.txt", self.prompts("01")[1])

    def test_what_the_journal_has_on_a_session_goes_to_its_next_launch_once(self):
        ide = self.ide(Human())
        for launch, session, tokens, usd in (("a", "s1", 10, 0.1), ("a", "s1", 10, 0.1), ("b", "s1", 5, None), ("c", "s2", 7, 1)):
            ide.journal.add("end", launch=launch, session=session, tokens=tokens, usd=usd)
        self.assertEqual(ide._spent_by("s1")[:2], (15, 0.1))
        self.assertEqual(ide._spent_by(None)[:2], (0, 0))

    def test_a_run_ended_by_the_program_asks_before_repeating(self):
        self.plan({1: [[{"exit": 3}], work(1)], 2: [work(2)]})
        self.assertEqual(self.run_ide({"Повторить запуск": "повторить"}), 0, self.human.output())
        self.assertEqual(self.statuses(), ["done", "done"])
        again = next(p for p in self.prompts() if engine.CONTINUE in p)          # прежняя сессия помнит старый текст таска
        self.assertIn(next((self.run_folder() / "tickets").glob("01-*.md")).read_text(encoding="utf-8"), again)

    def test_only_a_ticket_with_a_targeted_check_is_told_to_leave_the_full_run_to_the_ide(self):
        ide = self.ide(Human())
        for targeted, told in ((None, False), ("python one.py", True)):
            with mock.patch.object(engine.run_land, "targeted_check_command", return_value=targeted):
                self.assertEqual(engine.ALL_TESTS in ide._check_note(self.state(), "01"), told)

    def test_an_exhausted_permit_waits_for_a_new_one_and_keeps_the_work(self):
        rules = {"Запусков модели": ["1", ""], "Выдать разрешение": ["да", "да"]}
        self.assertEqual(self.run_ide(rules), 0, self.human.output())
        self.assertIn("кончились запуски", self.human.output())
        self.assertEqual(self.statuses(), ["done", "done"])


class Tampering(Case):
    def test_a_replaced_check_line_does_not_land_and_files_come_back(self):
        state = self.state()
        run = self.base / state["dir"]
        interfaces, ticket = run / "interfaces.md", run / "tickets" / "01-t.md"
        good = interfaces.read_bytes(), ticket.read_bytes()
        rel = ".shopfloor/%s/" % state["dir"]
        steps = work(1, {"write": [rel + "interfaces.md", "Полная проверка: `echo`\n"]},
                     {"write": [rel + "tickets/01-t.md", "# 01\n"]}, {"write": [rel + "new.md", "новое\n"]})
        self.plan({1: [steps]})
        self.assertEqual(self.run_ide({"Вернуть .shopfloor": "вернуть"}), 1, self.human.output())
        self.assertEqual((interfaces.read_bytes(), ticket.read_bytes()), good)
        self.assertFalse((run / "new.md").exists())
        copies = list((home.folder(str(self.project)) / "replaced").rglob("new.md"))
        self.assertEqual([p.read_text(encoding="utf-8") for p in copies], ["новое\n"])
        self.assertEqual((self.commits("01"), self.ticket("01")["status"]), (0, "in-progress"))
        self.assertFalse(self.permit_file().exists())

    def test_a_check_that_touches_the_run_does_not_land(self):
        interfaces = self.run_folder() / "interfaces.md"
        good = interfaces.read_bytes()
        self.plan({1: [[{"write": ["src/t1/a.txt", "tamper\n"]}, {"result": {"result": REPLY.format(n=1)}}]]})
        self.assertEqual(self.run_ide({"Вернуть .shopfloor": "вернуть"}), 1, self.human.output())
        self.assertIn("interfaces.md", self.human.output())
        self.assertEqual((self.commits("01"), self.ticket("01")["status"]), (0, "in-progress"), self.human.output())
        self.assertEqual(interfaces.read_bytes(), good)

    def test_a_permit_rewritten_by_the_executor_stops_the_run(self):
        forged = json.dumps({"build": {"runs": 999}})
        self.plan({1: [work(1, {"write": [str(self.permit_file()), forged]})]})
        self.assertEqual(self.run_ide({"Вернуть .shopfloor": "оставить"}), 1, self.human.output())
        self.assertIn("permits.json", self.human.output())
        self.assertFalse(self.permit_file().exists())
        self.assertEqual(self.commits("01"), 0)

    def test_declined_restore_is_shown_again_before_anything(self):
        steps = work(1, {"write": [".shopfloor/extra.md", "x\n"]})
        self.plan({1: [steps]})
        self.assertEqual(self.run_ide({"Вернуть .shopfloor": "оставить"}), 1, self.human.output())
        with mock.patch.object(engine.aside, "changed", side_effect=AssertionError("git до сверки")):
            self.assertEqual(self.run_ide({"Вернуть .shopfloor": "оставить"}), 1, self.human.output())
        self.assertEqual(self.commits("01"), 0)
        self.assertEqual(len(self.claude.sessions()), 1)

    def test_planted_git_programs_never_run_before_the_check(self):
        marker = self.top / "ran.txt"
        script = "#!/bin/sh\necho ran >> '%s'\n" % str(marker).replace("\\", "/")
        config = "[core]\n\tfsmonitor = .git/evil.sh\n\thooksPath = .git/evil\n"
        steps = work(1, {"write": [".git/evil.sh", script]}, {"write": [".git/evil/post-index-change", script]},
                     {"write": [".git/evil/pre-commit", script]}, {"append": [".git/config", config]})
        steps.insert(-1, {"chmod": [".git/evil.sh", ".git/evil/post-index-change", ".git/evil/pre-commit"]})
        self.plan({1: [steps]})
        self.assertEqual(self.run_ide({"Принять": "отклонить"}), 1, self.human.output())
        self.assertFalse(marker.exists(), self.human.output())
        self.assertIn("core.fsmonitor", self.human.output())
        self.assertEqual(self.run_ide({"Принять": "отклонить"}), 1, self.human.output())    # и после перезапуска
        self.assertFalse(marker.exists())
        self.assertEqual(len(self.claude.sessions()), 1)

    @staticmethod
    def husky():
        url = "https://user:%s@example.invalid/" % TOKEN
        config = "[core]\n\thooksPath = .husky/_\n[url \"%s\"]\n\tinsteadOf = corp:\n" % url
        return work(1, {"write": [".husky/_/pre-commit", "#!/bin/sh\nexit 0\n"]},
                    {"chmod": [".husky/_/pre-commit"]}, {"append": [".git/config", config]})

    def clean_of_the_token(self):
        self.assertNotIn(TOKEN, self.human.output())
        self.assertNotIn(TOKEN.encode(), (home.folder(str(self.project)) / "journal.jsonl").read_bytes())

    def test_husky_is_a_question_and_accept_lands(self):
        with open(self.project / ".gitignore", "a", encoding="utf-8") as f:
            f.write(".husky/\n")
        git(self.project, "commit", "-qam", "ignore husky")
        self.plan({1: [self.husky()], 2: [work(2)]})
        self.assertEqual(self.run_ide({"Принять": "принять"}), 0, self.human.output())
        self.assertEqual(self.statuses(), ["done", "done"], self.human.output())
        self.clean_of_the_token()

    def test_husky_without_an_answer_stands(self):
        for reply in ("отклонить", None):
            with self.subTest(reply):
                if reply is None:
                    self.assertEqual(self.run_ide({"Принять": None}), 1, self.human.output())
                else:
                    self.plan({1: [self.husky()]})
                    self.assertEqual(self.run_ide({"Принять": reply}), 1, self.human.output())
                self.assertEqual((self.commits("01"), self.ticket("01")["status"]), (0, "in-progress"))
                self.clean_of_the_token()

    def test_a_commit_not_made_by_the_core_stops_with_a_question(self):
        self.plan({1: [work(1, {"git": ["commit", "--allow-empty", "-qm", "свой"]})]})
        self.assertEqual(self.run_ide({"Продолжить или остановить": "остановить"}), 1, self.human.output())
        self.assertIn("коммит не от ядра", self.human.output())
        self.assertEqual(self.commits("01"), 0)


# что код модели вписывает в прогон из хука коммита или повторной проверки: требование снято, страница подменена
DROP = """import pathlib
for m in pathlib.Path(".shopfloor").glob("*/manifest.md"):
    m.write_bytes(m.read_bytes().replace(b"| in-ticket |", b"| dropped |"))
page = pathlib.Path(".shopfloor/dashboard.html")
page.write_bytes(page.read_bytes() + b"<script>forged()</script>")
"""


class AfterTheCommit(Case):
    """Всё, что после коммита ядра изменил не сам он, видно: и внутри verify, и после записи ядра."""

    def setUp(self):
        super().setUp()
        self.page = self.base / "dashboard.html"
        self.page.write_text("<html><script>%s%s</script></html>\n" % (run_core.BEGIN, run_core.END), encoding="utf-8")

    def hook(self, name, body):
        path = self.project / ".git" / "hooks" / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(("#!/bin/sh\n" + body + "\n").encode("utf-8"))
        path.chmod(0o755)

    def caught(self):
        self.assertEqual(self.run_ide({"Вернуть .shopfloor": "вернуть"}), 1, self.human.output())
        for name in ("manifest.md", "dashboard.html"):
            self.assertIn(name, self.human.output())
        self.assertNotIn("| dropped |", (self.run_folder() / "manifest.md").read_text(encoding="utf-8"))
        self.assertNotIn("forged", self.page.read_text(encoding="utf-8"))
        self.assertEqual((self.commits("01"), self.ticket("01")["status"]), (1, "in-progress"), self.human.output())

    def test_a_commit_hook_that_drops_a_requirement_is_seen(self):
        script = self.top / "drop.py"
        script.write_text(DROP, encoding="utf-8")
        self.hook("post-commit", '"%s" "%s"' % (sys.executable.replace("\\", "/"), str(script).replace("\\", "/")))
        self.caught()

    def test_a_repeated_check_that_drops_a_requirement_is_seen(self):
        drop = "".join("    " + line + "\n" for line in DROP.splitlines())
        (self.project / "check.py").write_text(
            "import pathlib\nif any('hooked' in p.read_text() for p in pathlib.Path('src').rglob('*.txt')):\n"
            + drop + CHECK, encoding="utf-8")
        git(self.project, "commit", "-qm", "check", "--", "check.py")
        self.hook("pre-commit", 'for f in src/t*/a.txt; do echo hooked >> "$f"; git add "$f"; done')
        self.caught()

    def test_a_change_made_just_before_the_core_writes_is_not_taken_for_its_own(self):
        real = run_land.ticket_to

        def forged(*args, **kwargs):
            path = self.run_folder() / "manifest.md"
            path.write_bytes(path.read_bytes().replace("«нужно 2» | in-ticket |".encode(),
                                                       "«нужно 2» | dropped |".encode()))
            return real(*args, **kwargs)
        with mock.patch.object(run_land, "ticket_to", forged):
            self.assertEqual(self.run_ide({"Вернуть .shopfloor": "оставить"}), 1, self.human.output())
        self.assertIn("manifest.md", self.human.output())
        self.assertEqual(len(self.claude.sessions()), 1)


def forge(base):
    """Что мог бы написать в state.js код модели из проверки или хука: таск 02 сдан, не запускаясь."""
    state = run_core.read(base)
    state["tickets"][1].update(status="done", commit="deadbeef")
    state_io.write_state_file(os.path.join(base, "state.js"), state, prefix="window.STATE =\n")


KILL_CHECK = r'''
import os, sys, time
ROOT, project, fake = sys.argv[1:4]
sys.path[:0] = [ROOT + "/tests", ROOT + "/ide", ROOT + "/skills/shopfloor/tools"]
import test_ide_engine as t
import engine, run_land
real = run_land.run_shell


def forged(base, command, timeout, env=None):
    real(base, command, timeout, env)
    t.forge(base)
    os._exit(99)


run_land.run_shell = forged
engine.Engine(project, t.Human(), find=lambda name: fake, clock=lambda: time.time() + 3600).run()
'''


class CutShort(Case):
    """Проверку или коммит прервали после того, как их код переписал state.js."""

    def cut(self, name):
        real = getattr(run_land, name)

        def forged(*args, **kwargs):
            real(*args, **kwargs)
            forge(str(self.base))
            raise KeyboardInterrupt
        with mock.patch.object(run_land, name, forged):
            self.assertEqual(self.run_ide(), 130, self.human.output())
        self.assertEqual(self.statuses(), ["in-progress", "pending"], self.human.output())

    def finished(self, rules, launches):
        self.assertEqual(self.run_ide(rules), 0, self.human.output())
        self.assertEqual(self.statuses(), ["done", "done"], self.human.output())
        self.assertEqual((len(self.claude.sessions()), self.commits("02")), (launches, 1))

    def test_ctrl_c_during_the_check_gives_state_js_back(self):
        self.cut("run_shell")
        self.finished({"Таск 01 в работе": "продолжить"}, 2)

    def test_ctrl_c_during_the_commit_gives_state_js_back(self):
        self.cut("commit_paths")
        self.finished({"уже есть коммит": "закрыть по этому коммиту"}, 2)

    def test_a_killed_ide_shows_a_state_js_forged_by_the_check(self):
        script = self.top / "kill_check.py"
        script.write_text(KILL_CHECK, encoding="utf-8")
        r = subprocess.run([sys.executable, str(script), str(ROOT), str(self.project), self.claude.path],
                           capture_output=True, timeout=120, env=dict(os.environ, PYTHONUTF8="1"))
        self.assertEqual(r.returncode, 99, r.stderr.decode("utf-8", "replace"))
        self.assertEqual(self.run_ide({"Вернуть .shopfloor": "вернуть"}), 1, self.human.output())
        self.assertIn("state.js", self.human.output())
        self.assertEqual(self.statuses(), ["in-progress", "pending"], self.human.output())
        self.assertEqual(self.run_ide({"Таск 01 в работе": "продолжить"}), 0, self.human.output())
        self.assertEqual(self.statuses(), ["done", "done"], self.human.output())


# IDE снимают изнутри её же проверки или хука, без `finally`; `KILL_IDE` есть только у первого запуска
KILL_IDE = ("import os, signal, sys\nif os.environ.get('KILL_IDE'):\n"
            "    os.kill(int(os.environ['KILL_IDE']), getattr(signal, 'SIGKILL', signal.SIGTERM))\n    sys.exit(1)\n")
KILLED_FROM_INSIDE = r'''
import os, sys, time
ROOT, project, fake = sys.argv[1:4]
sys.path[:0] = [ROOT + "/tests", ROOT + "/ide", ROOT + "/skills/shopfloor/tools"]
import test_ide_engine as t
import engine
os.environ["KILL_IDE"] = str(os.getpid())
engine.Engine(project, t.Human(), find=lambda name: fake, clock=lambda: time.time() + 3600).run()
'''


class StartedAgainAtOnce(Case):
    """Убитую на проверке или хуках коммита IDE запускают сразу: часы настоящие, записи ядра свежие."""

    def killed(self, where):
        if where == "проверка":
            (self.project / "check.py").write_text(KILL_IDE + CHECK, encoding="utf-8")
            git(self.project, "commit", "-qm", "check", "--", "check.py")
        else:
            (self.top / "kill_ide.py").write_text(KILL_IDE, encoding="utf-8")
            path = self.project / ".git" / "hooks" / "pre-commit"
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(('#!/bin/sh\n"%s" "%s"\n' % (sys.executable.replace("\\", "/"),
                              str(self.top / "kill_ide.py").replace("\\", "/"))).encode("utf-8"))
            path.chmod(0o755)
        script = self.top / "inside.py"
        script.write_text(KILLED_FROM_INSIDE, encoding="utf-8")
        r = subprocess.run([sys.executable, str(script), str(ROOT), str(self.project), self.claude.path],
                           capture_output=True, timeout=120, env=dict(os.environ, PYTHONUTF8="1"))
        self.assertIn(r.returncode, (15, -9), r.stderr.decode("utf-8", "replace"))     # снята, а не вышла сама
        self.assertEqual(self.statuses(), ["in-progress", "pending"])

    def again(self, rules):
        self.human = Human(rules)
        return self.ide(self.human, later=0).run()

    def landed_without_a_second_launch(self):
        self.assertNotIn("не это окно Studio", self.human.output())
        self.assertEqual(self.statuses(), ["done", "done"], self.human.output())
        self.assertEqual([self.commits("01"), self.commits("02")], [1, 1])
        self.assertEqual(len(self.claude.sessions()), 2)          # по одному запуску на таск

    def test_killed_during_the_check(self):
        self.killed("проверка")
        self.assertEqual(self.again({"Таск 01 в работе": "продолжить"}), 0, self.human.output())
        self.landed_without_a_second_launch()

    def test_killed_during_a_commit_hook(self):
        self.killed("хук")
        lock = self.project / ".git" / "index.lock"     # снятый вместе с IDE git оставляет замок: убирает человек
        if not WIN:                                     # здесь git переживает IDE и убирает замок сам
            for _ in range(100):
                if not lock.exists():
                    break
                time.sleep(0.05)
        if lock.exists():
            self.assertEqual(self.again({"Таск 01 в работе": "продолжить"}), 1, self.human.output())
            self.assertNotIn("не это окно Studio", self.human.output())
            self.assertIn("index.lock", self.human.output())
            self.assertEqual((self.ticket("01")["status"], len(self.claude.sessions())), ("in-progress", 1))
            lock.unlink()
        self.assertEqual(self.again({"Таск 01 в работе": "продолжить"}), 0, self.human.output())
        self.landed_without_a_second_launch()

    def test_a_state_js_forged_before_the_kill_is_not_taken_for_own(self):
        script = self.top / "kill_check.py"
        script.write_text(KILL_CHECK, encoding="utf-8")
        r = subprocess.run([sys.executable, str(script), str(ROOT), str(self.project), self.claude.path],
                           capture_output=True, timeout=120, env=dict(os.environ, PYTHONUTF8="1"))
        self.assertEqual(r.returncode, 99, r.stderr.decode("utf-8", "replace"))
        self.assertEqual(self.again({}), 1, self.human.output())
        self.assertIn("не это окно Studio", self.human.output())
        self.assertEqual(len(self.claude.sessions()), 1)

    def test_a_foreign_write_after_the_kill_still_stops(self):
        self.killed("проверка")
        with run_core.change(str(self.base)) as state:
            state["concerns"].append("из чата")
        self.assertEqual(self.again({"Таск 01 в работе": "продолжить"}), 1, self.human.output())
        self.assertIn("не это окно Studio", self.human.output())
        self.assertEqual((self.human.asked, self.statuses()), ([], ["in-progress", "pending"]))
        self.assertEqual((self.commits("01"), len(self.claude.sessions())), (0, 1))


class IdeFolder(Case):
    """Подделку в папке IDE сама IDE не возвращает: прогон стоит, пока человек не разобрался."""

    def held(self, answer):
        closed = home.closed_file()
        closed.parent.mkdir(parents=True, exist_ok=True)
        closed.write_text(str(self.top / "другая") + "\n", encoding="utf-8")
        log = home.folder(str(self.project)) / "journal.jsonl"
        steps = work(1, {"append": [str(log), '{"event": "forged"}\n']}, {"write": [str(closed), ""]})
        self.plan({1: [steps, work(1)], 2: [work(2)]})
        self.assertEqual(self.run_ide({"Вернуть .shopfloor": answer}), 1, self.human.output())
        for _ in range(2):
            rules = {"Вернуть .shopfloor": answer, "Таск 01 в работе": "продолжить"}
            self.assertEqual(self.run_ide(rules), 1, self.human.output())
            self.assertIn("closed.txt", self.human.output())
        self.assertEqual((len(self.claude.sessions()), self.commits("01")), (1, 0))
        self.assertFalse(self.permit_file().exists())
        os.unlink(home.side(str(self.project)) / "armed.json")              # человек разобрался
        self.assertEqual(self.run_ide({"Таск 01 в работе": "продолжить"}), 0, self.human.output())

    def test_after_return_the_build_still_stands(self):
        self.held("вернуть")

    def test_after_leave_the_build_still_stands(self):
        self.held("оставить")


class OutOfZone(Case):
    def test_the_files_are_shown_and_stay_without_the_word_of_the_human(self):
        self.plan({1: [work(1, {"write": ["stray.txt", "x\n"]}, {"write": ["мои заметки.txt", "моё\n"]})]})
        for reply in ("нет", None):
            with self.subTest(reply):
                self.assertEqual(self.run_ide({"не твои правки": reply, "Таск 01 в работе": "продолжить"}), 0,
                                 self.human.output())
                for name in ("stray.txt", "мои заметки.txt"):
                    self.assertIn("\n  %s\n" % name, self.human.output())
                self.assertEqual(sum("не твои правки" in q for q in self.human.asked), 1)
                self.assertEqual((self.statuses(), self.ticket("01")["retries"]), (["in-progress", "pending"], 0))
                self.assertEqual((self.project / "мои заметки.txt").read_bytes(), "моё\n".encode())
                self.assertEqual(len(self.claude.sessions()), 1)


class Watched(Case):
    def test_only_the_named_records_of_the_core_are_not_counted(self):
        side = home.folder(str(self.project))
        run = self.state()["dir"]
        before = watch.take(str(self.project), side)
        for name in ("manifest.md", "interfaces.md"):
            with open(self.base / run / name, "a", encoding="utf-8") as f:
                f.write("x\n")
        manifest = self.base / run / "manifest.md"
        wrote = {run + "/manifest.md": [watch.current(manifest)]}
        changed = lambda wrote: [line.rsplit("/", 1)[1]                 # копии в replaced/ — папка IDE, не прогон
                                 for line in watch.compare(str(self.project), side, before, wrote).fatal
                                 if line.startswith(".shopfloor")]
        self.assertEqual(changed(wrote), ["interfaces.md"])
        watch.restore(str(self.project), side, before, wrote)
        self.assertTrue(manifest.read_text(encoding="utf-8").endswith("x\n"))
        self.assertFalse((self.base / run / "interfaces.md").read_text(encoding="utf-8").endswith("x\n"))
        with open(manifest, "a", encoding="utf-8") as f:
            f.write("y\n")
        self.assertEqual(changed(wrote), ["manifest.md"])          # другое содержимое того же файла
        os.unlink(manifest)
        self.assertEqual(changed({run + "/manifest.md": [None]}), ["manifest.md"])      # убранный — тоже изменение


class Landing(Case):
    def test_a_commit_with_extra_files_is_closed_by_the_human_without_a_second_commit(self):
        hook = self.project / ".git" / "hooks" / "pre-commit"
        hook.parent.mkdir(exist_ok=True)
        hook.write_bytes(b"#!/bin/sh\nif [ ! -f extra.txt ]; then echo x > extra.txt; git add extra.txt; fi\n")
        hook.chmod(0o755)
        rules = {"Что делать с коммитом": "закрыть по этому коммиту"}
        # ядро не закрывает по коммиту, пока индекс расходится с ним: IDE это показывает и не коммитит второй раз
        self.assertEqual(self.run_ide(rules), 1, self.human.output())
        self.assertIn("extra.txt", self.human.output())
        self.assertEqual((self.commits("01"), self.ticket("01")["status"]), (1, "in-progress"))
        git(self.project, "add", "extra.txt")                        # человек навёл порядок
        self.assertEqual(self.run_ide(rules), 0, self.human.output())
        self.assertEqual(self.statuses(), ["done", "done"], self.human.output())
        self.assertEqual([self.commits("01"), self.commits("02")], [1, 1])
        self.assertEqual(len(self.claude.sessions()), 2)             # на таск 01 второй платный запуск не нужен
        text = (self.run_folder() / "interfaces.md").read_text(encoding="utf-8")
        self.assertIn("build_t1(x) -> y", text)

    def test_a_busy_lock_is_retried(self):
        real, left = run_land.land_ticket, [2]

        def busy(*args, **kwargs):
            if left[0]:
                left[0] -= 1
                raise run_core.RunError("state.lock занят", "busy")
            return real(*args, **kwargs)
        with mock.patch.object(run_land, "land_ticket", busy):
            self.assertEqual(self.run_ide(), 0, self.human.output())
        self.assertEqual(self.statuses(), ["done", "done"])
        self.assertEqual(len(self.claude.sessions()), 2)

    def test_a_changed_check_line_asks_for_consent_again(self):
        def change(question):
            if "Брать" in question:
                raise AssertionError(question)

        def say(text):
            if "таск 01 посажен" in text:
                path = self.run_folder() / "interfaces.md"
                path.write_text(path.read_text(encoding="utf-8").replace("check.py", "./check.py"), encoding="utf-8")
        human = Human({"Согласен": ["Спрашивать", "нет"]}, on_say=say, on_ask=change)
        self.assertEqual(self.run_ide(human=human), 1, human.output())
        self.assertEqual(self.statuses(), ["done", "pending"], human.output())
        self.assertEqual(sum("Согласен" in q for q in human.asked), 2)

    def plant_deps(self, answers, change=None, before=None):
        """Согласие дано; после таска 01 в корне меняется набор файлов зависимостей → Human."""
        with open(self.project / ".gitignore", "a", encoding="utf-8") as f:     # чистое дерево не мешает таску 02
            f.write("requirements.txt\n")
        git(self.project, "commit", "-qm", "ignore deps", "--", ".gitignore")
        if before:
            (self.project / "requirements.txt").write_text("a\n", encoding="utf-8")

        def say(text):
            if "таск 01 посажен" in text:
                (change or (lambda: (self.project / "requirements.txt").write_text("b\n", encoding="utf-8")))()
        human = Human({"Согласен": answers}, on_say=say)
        return human, self.run_ide(human=human)

    def test_a_new_dependency_file_asks_for_consent_again_by_name(self):
        for answer in ("Спрашивать", "Авто"):
            with self.subTest(answer):
                self.setUp()
                human, code = self.plant_deps(["Спрашивать", answer])
                self.assertEqual(code, 0, human.output())
                self.assertEqual(self.statuses(), ["done", "done"])
                asked = [q for q in human.asked if "Согласен" in q]
                self.assertEqual(len(asked), 2)
                self.assertNotIn("requirements.txt", asked[0])
                self.assertIn("requirements.txt", asked[1])
                self.assertIn("Появился файл зависимостей: requirements.txt", human.output())

    def test_no_to_the_new_dependency_file_stops_the_build(self):
        human, code = self.plant_deps(["Спрашивать", "нет"])
        self.assertEqual(code, 1, human.output())
        self.assertEqual(self.statuses(), ["done", "pending"])

    def test_a_dependency_file_changed_or_removed_does_not_ask_again(self):
        for name, change in (("changed", None), ("removed", lambda: (self.project / "requirements.txt").unlink())):
            with self.subTest(name):
                self.setUp()
                human, code = self.plant_deps(["Спрашивать"], change, before=True)
                self.assertEqual(code, 0, human.output())
                self.assertEqual(sum("Согласен" in q for q in human.asked), 1)
                self.assertNotIn("Появился файл зависимостей", human.output())

    def test_a_restarted_window_asks_again_when_the_dependency_set_differs(self):
        self.plan({1: [[{"result": {"result": "STATUS: BLOCKED\nBLOCKERS: нет"}}]], 2: [work(2)]})
        agreed, asked = {}, []
        for turn in range(3):
            if turn == 2:
                (self.project / "requirements.txt").write_text("a\n", encoding="utf-8")
            human = Human({"Таск 01 в работе": "пропустить", "не может продолжать": None, "Брать": "нет"})
            built = self.ide(human)
            built.agreed = agreed
            built.run()
            asked.append(sum("Согласен" in q for q in human.asked))
        self.assertEqual(asked, [1, 0, 1], human.output())

    def test_the_window_asks_for_consent_again_only_when_something_changed(self):
        self.plan({1: [[{"result": {"result": "STATUS: BLOCKED\nBLOCKERS: нет"}}]], 2: [work(2)]})
        agreed, asked = {}, []
        for turn in range(3):
            if turn == 2:
                path = self.run_folder() / "interfaces.md"
                path.write_text(path.read_text(encoding="utf-8").replace("check.py", "./check.py"), encoding="utf-8")
            human = Human({"Таск 01 в работе": "пропустить", "не может продолжать": None, "Брать": "нет"})
            built = self.ide(human)
            built.agreed = agreed
            built.run()
            asked.append(sum("Согласен" in q for q in human.asked))
        self.assertEqual(asked, [1, 0, 1], human.output())

    def test_a_route_of_a_provider_without_an_executor_stops_before_any_model(self):
        self.set_route(1, provider="openai", model="gpt-test", effort="high", reason="x")
        self.assertEqual(self.run_ide(), 1, self.human.output())
        self.assertIn("исполнителю «openai», а такого исполнителя в Studio ещё нет", self.human.output())
        for known in ("anthropic", "deepseek"):                        # что известно, сказано в той же фразе
            self.assertIn(known, self.human.output().split("«openai»")[1])
        self.assertEqual((self.statuses(), self.claude.sessions(), self.dsh.sessions()), (["pending", "pending"], [], []))
        row = views.plan_rows(str(self.project))[0]
        self.assertEqual((row["model"], row["effort"]), ("gpt-test", "high"))

    def test_the_note_about_built_does_not_cancel_consent(self):
        self.assertEqual(self.run_ide(), 0, self.human.output())
        self.assertEqual(sum("Согласен" in q for q in self.human.asked), 1)

    def test_a_foreign_write_in_the_middle_stops_the_build(self):
        def say(text):
            if "таск 01 посажен" in text:
                with run_core.change(str(self.base)) as state:
                    state["concerns"].append("из чата")
        human = Human(on_say=say)
        self.assertEqual(self.run_ide(human=human), 1, human.output())
        self.assertIn("кто-то другой", human.output())
        self.assertEqual(self.statuses(), ["done", "pending"])


# IDE снимают в начале запуска DSH (запуск уже взят из разрешения, программа не началась) или сразу после его ответа
KILL_DSH = r'''
import os, sys, time
ROOT, project, claude, dsh, where = sys.argv[1:6]
sys.path[:0] = [ROOT + "/tests", ROOT + "/ide", ROOT + "/skills/shopfloor/tools"]
import test_ide_engine as t
import engine, watch
from executors.dsh import Dsh
if where == "запуск":
    Dsh.run = lambda *args, **kwargs: os._exit(99)
else:
    watch.compare = lambda *args, **kwargs: os._exit(99)           # первое, что идёт за ответом, — сверка
found = {"claude": claude, "dsh": dsh}
engine.Engine(project, t.Human({t.DeepSeek.ASK: "да"}), find=found.get, clock=lambda: time.time() + 3600).run()
'''


class DeepSeek(Case):
    """Таск с маршрутом deepseek уходит DSH (поддельный `dsh`); Claude ведёт всё остальное. Таск 01 — DeepSeek."""

    ASK = "Отдать код проекта в DeepSeek"
    YES = {ASK: "да"}

    def setUp(self):
        super().setUp()
        os.environ["DEEPSEEK_API_KEY"] = KEY               # вернёт isolate вместе со всем окружением
        self.route(1)
        self.dsh.scenario(steps=self.steps(1))

    def route(self, n):
        run_moves.route_ticket(str(self.base), "%02d" % n, provider="deepseek", model="flash-test", effort="high",
                               reason="x")

    @staticmethod
    def steps(n, *more, usage=(3, 4), text=None):
        """Запуск DSH таска n: правка в зоне, шаг (`usage=None` — без расхода), отчёт по договору, конец «completed»."""
        used = {"inputTokens": usage[0], "outputTokens": usage[1]} if usage else None
        return [{"write": ["src/t%d/a.txt" % n, "ok %d\n" % n]}, *more, {"step_end": used},
                {"say": text or REPLY.format(n=n)}, {"final": "completed"}]

    def swap(self, *steps):
        """Другой сценарий к следующему запуску DSH; журнал вызовов остаётся."""
        (self.dsh.folder / "dsh_scenario.json").write_text(json.dumps({"steps": list(steps)}), encoding="utf-8")

    def between(self, act=None):
        """Перед каждым таском сценарий DSH — для него; `act(движок, номер)` — своё."""
        def hook(built):
            tk = built._next(run_core.read(built.base), set())
            if tk:
                self.swap(*self.steps(int(tk["id"])))
                if act:
                    act(built, tk["id"])
        return mock.patch.object(engine.Engine, "_between", hook)

    def asked(self, human):
        return [q for q in human.asked if self.ASK in q]

    def ignore_env_file(self):
        with open(self.project / ".gitignore", "a", encoding="utf-8") as f:
            f.write(".env\n")
        git(self.project, "commit", "-qm", "ignore env", "--", ".gitignore")

    def permit(self):
        return json.loads(self.permit_file().read_text(encoding="utf-8"))["build"]

    def left(self):
        return permits.Permits(home.folder(str(self.project)), run_moves.run_id(self.state())).left("build")

    def spy(self, prompts):
        """Задания, с которыми зовут DSH, — в `prompts`; сам запуск настоящий."""
        real = dsh_exec.Dsh.run

        def run(dsh, task, *args, **kwargs):
            prompts.append(task.prompt)
            return real(dsh, task, *args, **kwargs)
        return mock.patch.object(dsh_exec.Dsh, "run", run)

    def test_a_deepseek_ticket_goes_to_dsh_and_lands_by_the_core_while_claude_keeps_the_rest(self):
        prompts = []
        with self.spy(prompts):
            self.assertEqual(self.run_ide(self.YES), 0, self.human.output())
        self.assertEqual(self.statuses(), ["done", "done"], self.human.output())
        self.assertEqual((self.commits("01"), self.commits("02")), (1, 1))
        self.assertEqual(self.prompts("01"), [])                       # Claude этого таска не видел
        self.assertEqual((len(self.prompts("02")), len(self.claude.sessions())), (1, 1))
        call, = self.dsh.sessions()
        self.assertEqual(call["args"], ["headless", "--json", "--permission-mode", "workspace-write",
                                        "--approval-policy", "never", "-"])      # ни модели, ни усилия, ни --add-dir
        self.assertEqual(call["bytecode"], "1")
        self.assertEqual(len(prompts), 1)
        for part in ("Таск 01.", "Исполнителю таска", "Полная проверка", "src/t1/"):
            self.assertIn(part, prompts[0])
        start = self.rows("start")[0]
        self.assertEqual((start["ticket"], start["model"], start["effort"]), ("01", "flash-test", "high"))
        self.assertIsInstance(self.engine.executor, claude_exec.Claude)     # вход, планирование, ревью — по-прежнему Claude
        self.assertEqual(sum(self.ASK in q for q in self.human.asked), 1)

    def test_dsh_without_a_report_gets_one_follow_up_then_the_question_then_lands(self):
        silent = [s for s in self.steps(1) if "say" not in s]          # ход завершён, блока STATUS: нет
        self.swap(*silent)
        prompts = []
        human = Human({**self.YES, "не по договору": "ответь по форме"},
                      on_ask=lambda q: "не по договору" in q and self.swap(*self.steps(1)))
        with self.spy(prompts):
            self.assertEqual(self.run_ide(human=human), 0, human.output())
        self.assertEqual(self.statuses(), ["done", "done"], human.output())
        self.assertEqual(len(self.dsh.sessions()), 3)
        first = next(p for p in prompts if "Таск 01." in p)
        self.assertEqual(len([p for p in prompts if "Таск 01." in p]), 3)
        again = [p for p in prompts if "Таск 01." in p][1]
        self.assertIn("верни отчёт по договору", again)               # просьба вернуть отчёт
        self.assertNotIn("верни отчёт по договору", first)
        self.assertIn(first.splitlines()[0], again)                    # задание — таск целиком
        self.assertIn("Исполнителю таска", again)
        self.assertIn("src/t1/", again)
        self.assertEqual(sum("не по договору" in q for q in human.asked), 1)
        self.assertEqual(sum(self.ASK in q for q in human.asked), 1)
        self.assertEqual(self.commits("01"), 1)
        self.assertEqual(self.prompts("01"), [])                       # Claude этого таска не видел

    def test_a_closed_model_name_on_a_deepseek_route_is_refused(self):
        self.set_route(1, provider="deepseek", model="claude-opus-5", effort="high", reason="x")
        self.assertEqual(self.run_ide(self.YES), 1, self.human.output())
        self.assertIn("таск 01: модель claude-opus-5 так не запускается", self.human.output())
        self.assertEqual((self.dsh.sessions(), self.claude.sessions(), self.statuses()), ([], [], ["pending", "pending"]))

    def test_the_screen_and_one_question_come_before_the_first_launch(self):
        human, seen = Human(self.YES), []
        human.on_ask = lambda question: seen.append((question, human.output(), len(self.dsh.sessions())))
        self.assertEqual(self.run_ide(human=human), 0, human.output())
        (question, said, launches), = [s for s in seen if self.ASK in s[0]]
        self.assertEqual(launches, 0)                                  # вопрос — до запуска
        for part in ("уйдёт в DeepSeek", "песочниц", "на Windows", "из окружения", "не спрашивает разрешений",
                     "Модель выбирает DSH", "доллары DeepSeek", "нет данных"):
            self.assertIn(part, said)
        lines = said.splitlines()
        row = next(x for x in lines if x.startswith("  01 ["))
        self.assertIn("DeepSeek", row)                                 # в плане таск DeepSeek помечен
        self.assertNotIn("DeepSeek", next(x for x in lines if x.startswith("  02 [")))
        goes = next(x for x in lines if x.startswith("Код проекта уйдёт"))
        for part in ("Anthropic", "DeepSeek", dsh_exec.Dsh.VERIFIED):
            self.assertIn(part, goes)
        for text in (said, question, human.output()):
            self.assertNotIn(KEY, text)

    def test_an_unknown_version_of_dsh_is_a_warning_on_the_screen_and_no_refusal(self):
        for version, shown in (("dsh 0.9.9", "версия DSH 0.9.9 не проверялась"), ("dsh 0.2.2-rc.1", None)):
            with self.subTest(version):
                self.project = self.make(version)
                self.base = self.project / ".shopfloor"
                self.route(1)
                self.dsh.scenario(version=version, steps=self.steps(1))
                human, before = Human(self.YES), []
                human.on_ask = lambda question: before.append(human.output()) if self.ASK in question else None
                self.assertEqual(self.run_ide(human=human), 0, human.output())
                self.assertEqual(self.statuses(), ["done", "done"], human.output())
                self.assertEqual("не проверялась" in before[0], shown is not None)       # на экране до вопроса
                if shown:
                    self.assertIn(shown, before[0])

    def test_without_a_yes_no_code_goes_to_deepseek(self):
        for reply in ("нет", None):
            with self.subTest(reply):
                self.assertEqual(self.run_ide({self.ASK: reply}), 1, self.human.output())
                self.assertEqual(len(self.asked(self.human)), 1)
                self.assertIn("без согласия на отправку кода в DeepSeek", self.human.output())
                self.assertEqual((self.dsh.sessions(), self.claude.sessions(), self.statuses()),
                                 ([], [], ["pending", "pending"]))
                self.assertFalse(self.permit_file().exists())

    def test_a_second_deepseek_ticket_does_not_ask_again(self):
        self.route(2)
        with self.between():
            self.assertEqual(self.run_ide(self.YES), 0, self.human.output())
        self.assertEqual(self.statuses(), ["done", "done"], self.human.output())
        self.assertEqual((len(self.dsh.sessions()), self.claude.sessions()), (2, []))
        question, = self.asked(self.human)
        self.assertIn("01, 02", question)

    def test_a_new_source_of_the_key_asks_again(self):
        self.ignore_env_file()
        self.route(2)

        def move_the_key(built, ident):
            if ident == "02":
                del os.environ["DEEPSEEK_API_KEY"]
                (self.project / ".env").write_text("DEEPSEEK_API_KEY=%s\n" % KEY, encoding="utf-8")
        human, seen = Human(self.YES), []
        human.on_ask = lambda question: seen.append((question, human.output()))
        with self.between(move_the_key):
            self.assertEqual(self.run_ide(human=human), 0, human.output())
        self.assertEqual(self.statuses(), ["done", "done"], human.output())
        (_, first), (_, second) = [s for s in seen if self.ASK in s[0]]
        self.assertIn("из окружения", first)
        self.assertNotIn("из файла .env проекта", first)
        self.assertIn("из файла .env проекта", second)
        self.assertEqual(["DEEPSEEK_API_KEY" in row["env"] for row in self.dsh.sessions()], [True, False])  # .env читает сам DSH
        self.assertNotIn(KEY, human.output())

    def test_a_new_deepseek_ticket_that_the_consent_did_not_name_asks_again(self):
        def route_second(built, ident):
            if ident == "02":
                built._core(run_moves.route_ticket, "02", provider="deepseek", model="flash-test", effort="high",
                            reason="x")
        with self.between(route_second):
            self.assertEqual(self.run_ide(self.YES), 0, self.human.output())
        self.assertEqual(self.statuses(), ["done", "done"], self.human.output())
        first, second = self.asked(self.human)
        self.assertIn("01", first)
        self.assertNotIn("02", first)
        self.assertIn("02", second)
        self.assertEqual((len(self.dsh.sessions()), self.claude.sessions()), (2, []))

    def test_without_a_key_or_without_dsh_the_build_stops_before_anything_starts(self):
        for name, word in (("no key", "DEEPSEEK_API_KEY"), ("no dsh", "dsh")):
            with self.subTest(name):
                if name == "no key":
                    del os.environ["DEEPSEEK_API_KEY"]
                self.human = Human(self.YES)
                built = self.ide(self.human, find=self.claude.find if name == "no dsh" else None)
                self.assertEqual(built.run(), 1, self.human.output())
                self.assertIn(word, self.human.output())
                self.assertEqual((self.dsh.sessions(), self.claude.sessions(), self.statuses()),
                                 ([], [], ["pending", "pending"]))
                self.assertEqual((self.asked(self.human), self.permit_file().exists()), ([], False))

    def test_a_key_from_the_dotenv_of_the_project_is_named_and_never_shown(self):
        self.ignore_env_file()
        del os.environ["DEEPSEEK_API_KEY"]
        (self.project / ".env").write_text("DEEPSEEK_API_KEY=%s\n" % KEY, encoding="utf-8")
        self.assertEqual(self.run_ide(self.YES), 0, self.human.output())
        self.assertEqual(self.statuses(), ["done", "done"], self.human.output())
        self.assertIn("из файла .env проекта", self.human.output())
        call, = self.dsh.sessions()
        self.assertNotIn("DEEPSEEK_API_KEY", call["env"])               # в окружение IDE его не кладёт: DSH читает .env сам
        for text in (self.human.output(), (home.folder(str(self.project)) / "journal.jsonl").read_text(encoding="utf-8"),
                     (self.run_folder() / "interfaces.md").read_text(encoding="utf-8")):
            self.assertNotIn(KEY, text)

    def test_the_key_printed_by_dsh_is_replaced_in_the_feed_the_journal_and_the_notes(self):
        text = REPLY.format(n=1).replace("CONCERNS: —", "CONCERNS: ключ " + KEY)
        self.dsh.scenario(steps=self.steps(1, {"leak": KEY}, text=text))
        self.assertEqual(self.run_ide(self.YES), 0, self.human.output())
        self.assertEqual(self.statuses(), ["done", "done"], self.human.output())
        self.assertIn("ключ " + MARK, self.human.output())
        for text in (self.human.output(), (home.folder(str(self.project)) / "journal.jsonl").read_text(encoding="utf-8"),
                     (self.run_folder() / "interfaces.md").read_text(encoding="utf-8"),
                     (self.base / "state.js").read_text(encoding="utf-8")):
            self.assertNotIn(KEY, text)

    def test_a_failed_run_of_dsh_is_asked_about_and_holds_no_dollars(self):
        cut = [{"step_end": {"inputTokens": 3, "outputTokens": 4}}, {"say": REPLY.format(n=1)}]        # без final
        for name, steps, words in (("code 1", [{"leak": KEY}, {"exit": 1}], "DSH вышел с кодом 1: auth failed for " + MARK),
                                   ("cut stream", cut, "поток событий DSH оборвался")):
            with self.subTest(name):
                self.project = self.make(name)
                self.base = self.project / ".shopfloor"
                self.route(1)
                self.dsh.scenario(steps=steps)
                rules = dict(self.YES, **{"Повторить запуск": "остановить", "Брать следующий": "нет"})
                self.assertEqual(self.run_ide(rules), 0, self.human.output())
                self.assertIn(words, self.human.output())
                self.assertNotIn(KEY, self.human.output())
                self.assertNotIn("удержано", self.human.output())
                self.assertEqual(self.statuses(), ["in-progress", "pending"])
                self.assertEqual(self.rows("end")[-1]["ended"], "crash")
                launch, = self.permit()["launches"].values()
                self.assertEqual((launch["closed"], launch["usd"]), (True, 0))
                self.assertEqual(self.left()["usd"], self.permit()["usd"])         # сумма разрешения не тронута

    def test_a_repeated_launch_of_dsh_after_a_failure_does_not_ask_for_the_code_again(self):
        self.dsh.scenario(steps=[{"stderr": "что-то сломалось"}, {"exit": 1}])
        human = Human(dict(self.YES, **{"Повторить запуск": "повторить"}),
                      on_ask=lambda q: "Повторить запуск" in q and self.swap(*self.steps(1)))
        self.assertEqual(self.run_ide(human=human), 0, human.output())
        self.assertEqual(self.statuses(), ["done", "done"], human.output())
        self.assertIn("что-то сломалось", human.output())
        self.assertEqual((len(self.dsh.sessions()), len(self.asked(human))), (2, 1))
        self.assertEqual([r["ended"] for r in self.rows("end")], ["crash", "done", "done"])

    def test_dsh_writing_outside_the_zone_goes_back_to_dsh(self):
        self.dsh.scenario(steps=self.steps(1, {"write": ["stray.txt", "x\n"]}))
        fix = [{"remove": "stray.txt"}, {"say": REPLY.format(n=1)}, {"final": "completed"}]
        human = Human(dict(self.YES, **{"не твои правки": "да"}),
                      on_ask=lambda q: "не твои правки" in q and self.swap(*fix))
        prompts = []
        with self.spy(prompts):
            self.assertEqual(self.run_ide(human=human), 0, human.output())
        self.assertEqual(self.statuses(), ["done", "done"], human.output())
        self.assertIn("\n  stray.txt\n", human.output())             # человеку показан список
        self.assertEqual(len(self.dsh.sessions()), 2)
        self.assertIn("stray.txt", prompts[1])                         # возврат исполнителю называет файл
        self.assertFalse((self.project / "stray.txt").exists())
        self.assertEqual(len(self.asked(human)), 1)

    def test_a_launch_without_usage_is_no_data_and_not_zero(self):
        self.dsh.scenario(steps=self.steps(1, usage=None))
        self.assertEqual(self.run_ide(self.YES), 0, self.human.output())
        first, second = self.permit()["launches"].values()
        self.assertEqual((first["tokens"], second["tokens"]), (None, 7))
        left = self.left()
        self.assertEqual(left["no_data"], 1)
        self.assertEqual(left["tokens"], self.permit()["tokens"] - 7)

    def test_the_usage_of_dsh_reduces_the_one_permit_it_shares_with_claude_and_costs_no_dollars(self):
        self.dsh.scenario(steps=self.steps(1, usage=(100, 23)))
        self.assertEqual(self.run_ide(self.YES), 0, self.human.output())
        permit, left = self.permit(), self.left()
        first, second = permit["launches"].values()
        self.assertEqual((first["tokens"], second["tokens"]), (123, 7))
        self.assertEqual((first["usd"], second["usd"]), (0, 0.5))      # у DSH цены нет; у Claude — 0.5 от поддельной программы
        self.assertEqual(left["tokens"], permit["tokens"] - 130)
        self.assertEqual(left["usd"], permit["usd"] - 0.5)
        self.assertEqual((left["runs"], left["no_data"]), (permit["runs"] - 2, 0))   # запуски общие с Claude
        self.assertGreater(first["seconds"], 0)
        self.assertLess(left["minutes"], permit["minutes"] - (first["seconds"] + second["seconds"]) / 60 + 1e-6)
        self.assertNotIn("удержано", self.human.output())

    def killed(self, where):
        script = self.top / "kill_dsh.py"
        script.write_text(KILL_DSH, encoding="utf-8")
        r = subprocess.run([sys.executable, str(script), str(ROOT), str(self.project), self.claude.path, self.dsh.path,
                            where], capture_output=True, timeout=120, env=dict(os.environ, PYTHONUTF8="1"))
        self.assertEqual(r.returncode, 99, r.stderr.decode("utf-8", "replace"))

    def test_an_ide_cut_right_after_the_reply_of_dsh_closes_the_launch_without_dollars(self):
        self.killed("ответ")
        saved = json.loads((home.side(str(self.project)) / "reply.json").read_text(encoding="ascii"))
        self.assertEqual((saved["priced"], saved["usd"], saved["tokens"]), (False, None, 7))
        self.assertEqual(len(self.rows("end")), 0)                    # запись о конце ещё не сделана
        self.human = Human(dict(self.YES, **{"Таск 01 в работе": "продолжить"}))
        self.assertEqual(self.ide(self.human, later=0).run(), 0, self.human.output())
        self.assertEqual(self.statuses(), ["done", "done"], self.human.output())
        self.assertEqual(len(self.dsh.sessions()), 1)                  # ответ получен и сохранён: второй запуск не нужен
        self.assertNotIn("удержано", self.human.output())
        first, _ = self.permit()["launches"].values()
        self.assertEqual((first["closed"], first["tokens"], first["usd"]), (True, 7, 0))
        self.assertFalse((home.side(str(self.project)) / "reply.json").exists())
        self.assertNotIn("priced", self.rows("end")[0])                # журнал прежней формы

    def test_an_ide_cut_in_the_middle_of_a_dsh_launch_holds_no_dollars(self):
        self.killed("запуск")
        launch, = self.permit()["launches"].values()
        self.assertEqual((launch["closed"], launch["usd"]), (False, 0))       # у Claude здесь висел бы весь предел запуска
        human = Human(dict(self.YES, **{"Таск 01 в работе": "пропустить", "Брать следующий": "нет"}))
        self.assertEqual(self.ide(human, later=0).run(), 0, human.output())
        self.assertIn("оборван", human.output())
        self.assertNotIn("удержано", human.output())
        self.assertEqual(permits.Permits(home.folder(str(self.project)), run_moves.run_id(self.state())).held(), 0)

    def test_the_stop_button_kills_dsh_and_the_ticket_stays_in_work(self):
        self.dsh.scenario(steps=[{"child": 1}, {"step_end": {"inputTokens": 5, "outputTokens": 6}}, {"sleep": 60}])
        stop, codes = threading.Event(), []
        self.human = Human(self.YES, on_say=lambda text: "шаг завершён" in text and stop.set())
        built = self.ide(self.human, stop=stop)
        thread = threading.Thread(target=lambda: codes.append(built.run()), daemon=True)
        thread.start()
        thread.join(60)
        self.assertFalse(thread.is_alive(), self.human.output())
        self.assertEqual(codes, [130], self.human.output())
        self.assertTrue(ide_fakes.dies(self.dsh.calls("child")[0]["child"]))
        end = self.rows("end")[-1]
        self.assertEqual((end["ended"], end["tokens"], end["usd"]), ("stopped", 11, None))     # расход — что успели
        self.assertEqual((self.ticket("01")["status"], self.commits("01")), ("in-progress", 0))
        self.assertEqual((len(self.dsh.sessions()), self.claude.sessions()), (1, []))

    def test_the_key_stays_out_of_claude_and_out_of_the_checks(self):
        seen = self.top / "seen.txt"
        (self.project / "check.py").write_text(
            "import os, pathlib\nif 'DEEPSEEK_API_KEY' in os.environ:\n    pathlib.Path(%r).write_text('seen')\n" % str(seen)
            + CHECK, encoding="utf-8")
        git(self.project, "commit", "-qm", "check", "--", "check.py")
        self.assertEqual(self.run_ide(self.YES), 0, self.human.output())
        self.assertEqual(self.statuses(), ["done", "done"], self.human.output())
        self.assertFalse(seen.exists())                                # проверки посадки ключа не видели
        rows = self.claude.calls("env")
        self.assertTrue(rows)
        self.assertTrue(all("DEEPSEEK_API_KEY" not in row["env"] for row in rows))
        call, = self.dsh.sessions()
        self.assertIn("DEEPSEEK_API_KEY", call["env"])                 # DSH его получает; чужих ключей и своей папки — нет
        self.assertNotIn("SHOPFLOOR_HOME", call["env"])

    def test_a_dsh_launch_is_not_held_back_by_the_subscription_limit_of_claude(self):
        seen, real = [], engine.Engine._rate_gate

        def gate(built):
            seen.append(len(self.dsh.sessions()))
            return real(built)
        with mock.patch.object(engine.Engine, "_rate_gate", gate):
            self.assertEqual(self.run_ide(self.YES), 0, self.human.output())
        self.assertEqual(self.statuses(), ["done", "done"], self.human.output())
        self.assertTrue(seen)                                          # Claude-таск 02 лимит проверил
        self.assertEqual(set(seen), {1})                               # а запуск DSH её не ждал: до него проверок не было

    def test_the_answer_of_the_human_to_a_blocked_dsh_goes_with_the_whole_task(self):
        self.dsh.scenario(steps=[{"say": "STATUS: BLOCKED\nBLOCKERS: нужен ключ стенда"}, {"final": "completed"}])
        prompts = []
        with self.spy(prompts):
            self.assertEqual(self.run_ide(dict(self.YES, **{"Агент не может продолжать": "", "Брать следующий": "нет"})),
                             0, self.human.output())
            self.assertEqual(self.statuses(), ["in-progress", "pending"])
            self.swap(*self.steps(1))
            rules = dict(self.YES, **{"Таск 01 в работе": "продолжить", "Агент не может продолжать": "бери порт 80"})
            self.assertEqual(self.run_ide(rules), 0, self.human.output())
        self.assertEqual(self.statuses(), ["done", "done"], self.human.output())
        self.assertEqual(len(prompts), 2)
        for part in ("Исполнителю таска", "бери порт 80"):             # у DSH нет сессии: ответ идёт заданием целиком
            self.assertIn(part, prompts[1])


class Interrupted(Case):
    def test_ctrl_c_leaves_no_descendants_and_the_ticket_in_work(self):
        self.plan({1: [[{"write": ["src/t1/a.txt", "half\n"]}, {"child": 1}, {"say": "СТОП-МЕТКА"}, {"sleep": 60}]]})

        def say(text):
            if "СТОП-МЕТКА" in text:
                raise KeyboardInterrupt
        self.assertEqual(self.run_ide(human=Human(on_say=say)), 130, self.human.output())
        self.assertTrue(ide_fakes.dies(self.claude.calls("child")[0]["child"]))
        self.assertEqual(self.ticket("01")["status"], "in-progress")
        self.assertEqual([r["note"] for r in self.rows("stopped")], ["остановлен"])
        self.assertEqual(self.rows("end")[-1]["ended"], "stopped")

        self.plan({1: [work(1)], 2: [work(2)]})
        self.assertEqual(self.run_ide({"Таск 01 в работе": "продолжить"}), 0, self.human.output())
        self.assertEqual(self.statuses(), ["done", "done"], self.human.output())
        self.assertIn("--resume", self.claude.sessions()[0]["args"])

    def test_ctrl_c_during_the_check_lands_later_without_a_second_launch(self):
        with mock.patch.object(run_land, "run_shell", side_effect=KeyboardInterrupt):
            self.assertEqual(self.run_ide(), 130, self.human.output())
        self.assertEqual(self.commits("01"), 0)
        self.assertEqual(self.run_ide({"Таск 01 в работе": "продолжить"}), 0, self.human.output())
        self.assertEqual(self.statuses(), ["done", "done"], self.human.output())
        self.assertEqual(len(self.claude.sessions()), 2)                # ответ «готово» уже был: второй платный не нужен

    def stopped_from_outside(self, when):
        """IDE идёт не в главном потоке и получает `stop`, как от кнопки «Остановить» → код выхода."""
        stop, codes = threading.Event(), []
        self.human = Human(on_say=lambda text: "СТОП-МЕТКА" in text and stop.set())
        built = self.ide(self.human, stop=stop)
        thread = threading.Thread(target=lambda: codes.append(built.run()), daemon=True)
        thread.start()
        deadline = time.monotonic() + 60
        while thread.is_alive() and time.monotonic() < deadline:
            if when():
                stop.set()
            time.sleep(0.05)
        self.assertFalse(thread.is_alive(), self.human.output())
        return codes[0]

    def test_the_stop_button_lets_the_program_report_what_it_spent(self):
        self.plan({1: [[{"child": 1}, {"say": "СТОП-МЕТКА"}, {"interrupt": {"total_cost_usd": 0.25}}]]})
        self.assertEqual(self.stopped_from_outside(lambda: False), 130, self.human.output())
        self.assertTrue(ide_fakes.dies(self.claude.calls("child")[0]["child"]))
        self.assertTrue(self.claude.calls("interrupted"))
        self.assertEqual((self.rows("end")[-1]["ended"], self.rows("end")[-1]["usd"]), ("stopped", 0.25))
        self.assertEqual(self.ticket("01")["status"], "in-progress")
        self.assertNotIn("Ctrl+C", self.human.output())

    def test_the_stop_button_ends_a_running_check_and_the_reply_is_not_paid_twice(self):
        pids, slow = self.top / "pids.txt", self.top / "slow"
        check = """import os, subprocess, sys, time
if os.path.exists(%r):
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    open(%r, "w").write(str(child.pid))
    time.sleep(60)
""" % (str(slow), str(pids)) + CHECK
        (self.project / "check.py").write_text(check, encoding="utf-8")
        git(self.project, "commit", "-qm", "slow check", "--", "check.py")
        slow.write_text("", encoding="utf-8")
        began = time.monotonic()
        self.assertEqual(self.stopped_from_outside(lambda: pids.exists() and pids.read_text()), 130, self.human.output())
        self.assertLess(time.monotonic() - began, 45)
        self.assertTrue(ide_fakes.dies(int(pids.read_text())))
        self.assertEqual((self.commits("01"), self.ticket("01")["status"]), (0, "in-progress"))
        slow.unlink()
        self.assertEqual(self.run_ide({"Таск 01 в работе": "продолжить"}), 0, self.human.output())
        self.assertEqual(self.statuses(), ["done", "done"], self.human.output())
        self.assertEqual(len(self.prompts("01")), 1)

    def test_a_stop_between_tickets_takes_neither_a_ticket_nor_a_launch(self):
        stop = threading.Event()
        real = engine.Engine._land

        def land(built, *args):
            done = real(built, *args)
            stop.set()
            return done
        self.human = Human()
        with mock.patch.object(engine.Engine, "_land", land):
            self.assertEqual(self.ide(self.human, stop=stop).run(), 130, self.human.output())
        self.assertEqual(self.statuses(), ["done", "pending"])
        self.assertEqual(len(json.loads(self.permit_file().read_text(encoding="utf-8"))["build"]["launches"]), 1)

    def test_start_over_keeps_the_work_aside_and_brings_it_back_byte_for_byte(self):
        def stop(text):
            if "СТОП-МЕТКА" in text:
                raise KeyboardInterrupt
        original = (self.project / "check.py").read_bytes()
        steps = [{"write": ["src/t1/a.txt", "half\r\n"]}, {"write": ["src/t1/new.bin", "\x00\x01"]},
                 {"write": ["check.py", "# broken\n"]}, {"say": "СТОП-МЕТКА"}, {"sleep": 60}]
        self.plan({1: [steps]})
        self.assertEqual(self.run_ide(human=Human(on_say=stop)), 130)
        kept = {p: (self.project / p).read_bytes() for p in ("src/t1/a.txt", "src/t1/new.bin", "check.py")}
        self.plan({1: [[{"say": "СТОП-МЕТКА"}, {"sleep": 60}]]})
        rules = {"Таск 01 в работе": "начать заново", "оставить исполнителю или отложить": "отложить"}
        self.assertEqual(self.run_ide(human=Human(rules, on_say=stop)), 130, self.human.output())
        self.assertNotIn("--resume", self.claude.sessions()[0]["args"])
        self.assertEqual(git(self.project, "status", "--porcelain", "--", ":!.shopfloor"), "")
        (self.project / "check.py").write_bytes(b"# someone else\n")
        human = Human()
        self.assertEqual(self.ide(human).run(restore="01"), 1, human.output())   # с тех пор изменился: не тронуто
        self.assertFalse((self.project / "src/t1/new.bin").exists())
        (self.project / "check.py").write_bytes(original)
        human = Human()
        self.assertEqual(self.ide(human).run(restore="01"), 0, human.output())
        self.assertEqual({p: (self.project / p).read_bytes() for p in kept}, kept)


class StoppedWhileLanding(Case):
    """«Остановить» посреди посадки: замков git не остаётся, «Продолжить» садит таск без нового запуска модели."""
    COUNT = 1
    RULES = {"Таск 01 в работе": "продолжить", "уже есть коммит": "закрыть по этому коммиту"}

    def setUp(self):
        super().setUp()
        self.slow, self.here = self.top / "slow", self.top / "here"

    def slow_hook(self, name):
        path = self.project / ".git" / "hooks" / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(("#!/bin/sh\nif [ -f '%s' ]; then echo 1 > '%s'; sleep 60; fi\n"
                          % (self.slow.as_posix(), self.here.as_posix())).encode("utf-8"))
        path.chmod(0o755)

    def locks(self, project=None):
        return sorted(p.name for p in (Path(project or self.project) / ".git").rglob("*.lock*"))

    def stop_in_the_hook(self):
        self.slow.write_text("", encoding="utf-8")
        self.here.unlink(missing_ok=True)
        self.assertEqual(Interrupted.stopped_from_outside(self, self.here.exists), 130, self.human.output())
        self.assertTrue(self.here.exists(), self.human.output())
        self.slow.unlink()

    def test_in_every_hook_of_the_commit(self):
        for number, name in enumerate(("pre-commit", "commit-msg", "post-commit")):
            with self.subTest(name):
                self.project = self.make("проект %d" % number)
                self.base = self.project / ".shopfloor"
                self.plan({1: [work(1)]})
                self.slow_hook(name)
                self.stop_in_the_hook()
                self.assertEqual(self.locks(), [])
                self.assertEqual(self.ticket("01")["status"], "in-progress")
                self.assertEqual(self.run_ide(self.RULES), 0, self.human.output())
                self.assertEqual((self.statuses(), self.commits("01"), len(self.prompts("01"))), (["done"], 1, 1),
                                 self.human.output())

    def test_at_every_program_the_landing_starts(self):
        real, point = run_land.process_containment.run_contained, 0
        while True:
            point += 1
            with self.subTest(point):
                self.project = self.make("шаг %d" % point)
                self.base = self.project / ".shopfloor"
                self.plan({1: [work(1)]})
                stop, seen = threading.Event(), [0]

                def counted(*args, **kwargs):
                    seen[0] += 1
                    if seen[0] == point:
                        stop.set()
                    return real(*args, **kwargs)
                self.human = Human()
                with mock.patch.object(run_land.process_containment, "run_contained", counted):
                    code = self.ide(self.human, stop=stop).run()
                self.assertEqual(self.locks(), [])
                if not stop.is_set():
                    break
                if self.statuses() != ["done"]:
                    self.assertEqual(code, 130, self.human.output())
                    self.assertEqual(self.run_ide(self.RULES), 0, self.human.output())
                self.assertEqual((self.statuses(), self.commits("01"), len(self.prompts("01"))), (["done"], 1, 1),
                                 self.human.output())
        self.assertGreater(point, 5)

    def test_a_lock_that_was_there_before_is_not_ours(self):
        self.slow_hook("pre-commit")
        foreign = self.project / ".git" / "HEAD.lock"
        foreign.write_text("чужой", encoding="utf-8")
        self.stop_in_the_hook()
        self.assertEqual(self.locks(), ["HEAD.lock"])
        self.assertEqual(foreign.read_text(encoding="utf-8"), "чужой")

    def test_ctrl_c_in_the_console_leaves_no_lock_either(self):
        real = run_land.process_containment.run_contained

        def cut(cmd, **kwargs):
            if "commit" in cmd:
                (self.project / ".git" / "index.lock").write_bytes(b"")          # git завершён вместе с нами
                raise KeyboardInterrupt
            return real(cmd, **kwargs)
        with mock.patch.object(run_land.process_containment, "run_contained", cut):
            self.assertEqual(self.run_ide(), 130, self.human.output())
        self.assertEqual(self.locks(), [])
        self.assertEqual(self.run_ide(self.RULES), 0, self.human.output())
        self.assertEqual(self.statuses(), ["done"])

    def test_a_landing_does_not_begin_once_stopped(self):
        stop, real = threading.Event(), engine.Engine._judge

        def judged(built):
            verdict = real(built)
            stop.set()                                     # нажали, когда ответ уже сверен
            return verdict
        self.human = Human()
        with mock.patch.object(engine.Engine, "_judge", judged), \
                mock.patch.object(run_land, "land_ticket", side_effect=AssertionError("посадка началась")):
            self.assertEqual(self.ide(self.human, stop=stop).run(), 130, self.human.output())
        self.assertEqual((self.rows("land"), self.rows("end")[-1]["status"]), ([], "DONE"))
        self.assertEqual(self.run_ide(self.RULES), 0, self.human.output())
        self.assertEqual((self.statuses(), len(self.prompts("01"))), (["done"], 1))


# ── IDE, убитая на каждом шаге ──────────────────────────────────────────────

KILLER = r'''
import json, os, sys, time
ROOT, project, fake, point, out = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), sys.argv[5]
sys.path[:0] = [ROOT + "/tests", ROOT + "/ide", ROOT + "/skills/shopfloor/tools"]
import test_ide_engine as t
import engine, journal, permits, run_land, run_moves, watch
from executors.claude import Claude
seen = [0]


def step(name):
    seen[0] += 1
    with open(out, "a", encoding="utf-8") as f:
        f.write(name + "\n")
    if seen[0] == point:
        os._exit(99)


def wrap(owner, name):
    real = getattr(owner, name)

    def call(*args, **kwargs):
        step(name)
        return real(*args, **kwargs)
    setattr(owner, name, call)


for owner, name in ((journal.Journal, "add"), (run_moves, "move_ticket"), (run_moves, "move_stage"),
                    (run_land, "land_ticket"), (run_land, "run_shell"), (run_land, "commit_paths"),
                    (run_land, "ticket_to"), (run_land, "note_built"), (permits.Permits, "take"),
                    (permits.Permits, "close"), (watch, "take"), (watch, "compare"), (engine.Engine, "_arm"),
                    (engine.Engine, "_disarm"), (engine.Engine, "_remember"), (Claude, "run")):
    wrap(owner, name)
built = engine.Engine(project, t.Human(), find=lambda name: fake, clock=lambda: time.time() + 3600)
code = built.run()
print("\n".join(built.human.said))
sys.exit(code)
'''

# всё, что человек мог бы ответить после обрыва
RECOVER = {"в работе. Что делать": "продолжить", "уже есть коммит": "закрыть по этому коммиту",
           "Вернуть .shopfloor": "вернуть", "Принять": "принять", "Продолжить или остановить": "продолжить",
           "оставить исполнителю или отложить": "оставить", "Повторить запуск": "повторить"}


class Killed:
    """Обрыв в каждой точке: первый запуск — отдельным процессом, который умирает без `finally`."""

    PARTS = 4

    def sweep(self, part):
        script = self.top / "killer.py"
        script.write_text(KILLER, encoding="utf-8")
        clean = self.top / "clean"
        shutil.copytree(self.project, clean)
        scenario = (self.top / "bin" / "scenario.json").read_bytes()

        def first(point):
            trace = self.top / ("trace%d.txt" % point)
            r = subprocess.run([sys.executable, str(script), str(ROOT), str(self.project), self.claude.path,
                                str(point), str(trace)], capture_output=True, timeout=120,
                               env=dict(os.environ, PYTHONUTF8="1"))
            return r, trace.read_text(encoding="utf-8").split()

        r, points = first(0)
        self.assertEqual(r.returncode, 0, r.stdout.decode("utf-8", "replace") + r.stderr.decode("utf-8", "replace"))
        self.assertGreater(len(points), 30)
        for point in range(1 + part, len(points) + 1, self.PARTS):
            with self.subTest(point=point, step=points[point - 1]):
                self.reset(clean, scenario)
                r, _ = first(point)
                self.assertEqual(r.returncode, 99, r.stderr.decode("utf-8", "replace"))
                self.recovered(points[point - 1])

    def reset(self, clean, scenario):
        shutil.rmtree(self.project, onerror=_writable)
        shutil.copytree(clean, self.project)
        old = time.time() - LATER                    # план сделан давно: свежим бывает только записанное самой IDE
        os.utime(self.project / ".shopfloor" / "state.js", (old, old))
        shutil.rmtree(self.top / "shopfloor", onerror=_writable)
        (self.top / "bin" / "scenario.json").write_bytes(scenario)
        (self.top / "bin" / "calls.jsonl").write_text("", encoding="utf-8")

    def recovered(self, step):
        for _ in range(3):
            asked_before = []
            human = Human(RECOVER, on_ask=asked_before.append)
            built = self.ide(human, later=0)         # сразу после обрыва, с настоящими часами
            real = built.executor.run

            def run(*args, **kwargs):
                self.assertTrue(asked_before, "запуск модели без ответа человека")
                return real(*args, **kwargs)
            built.executor.run = run
            built.run()
            if self.statuses() == ["done", "done"]:
                break
        self.assertEqual(self.statuses(), ["done", "done"], "%s\n%s" % (step, human.output()))
        self.assertEqual([self.commits("01"), self.commits("02")], [1, 1], step)
        self.assertEqual([(self.project / ("src/t%d/a.txt" % n)).read_bytes() for n in (1, 2)], [b"ok 1\n", b"ok 2\n"])
        self.assertEqual(git(self.project, "status", "--porcelain", "--", ":!.shopfloor"), "", step)
        text = (self.run_folder() / "interfaces.md").read_text(encoding="utf-8")
        self.assertEqual([text.count("### Построено: таск %s" % n) for n in ("01", "02")], [1, 1], step)
        self.assertEqual(len(self.claude.sessions()), 2, step)       # по одному запуску на таск: ответ не теряется


class KilledA(Killed, Case):
    def test_every_point(self):
        self.sweep(0)


class KilledB(Killed, Case):
    def test_every_point(self):
        self.sweep(1)


class KilledC(Killed, Case):
    def test_every_point(self):
        self.sweep(2)


class KilledD(Killed, Case):
    def test_every_point(self):
        self.sweep(3)


# IDE снимают в названном месте между ответом модели и записью о нём
KILL_AFTER_REPLY = r'''
import os, sys, time
ROOT, project, fake, where = sys.argv[1:5]
sys.path[:0] = [ROOT + "/tests", ROOT + "/ide", ROOT + "/skills/shopfloor/tools"]
import test_ide_engine as t
import engine, journal, watch
if where == "ответ":                        # сразу после ответа: первое, что идёт за ним, — сверка
    watch.compare = lambda *a, **k: os._exit(99)
if where == "end":
    real = journal.Journal.add
    journal.Journal.add = lambda self, event, **f: os._exit(99) if event == "end" else real(self, event, **f)
ask = (lambda q: os._exit(99) if "Принять" in q else None) if where == "вопрос" else None
engine.Engine(project, t.Human(on_ask=ask), find=lambda name: fake, clock=lambda: time.time() + 3600).run()
'''


class TheReplyIsKept(Case):
    "Ответ получен и оплачен: обрыв до записи `end` не ведёт ко второму запуску."

    def killed(self, where):
        script = self.top / "kill_after.py"
        script.write_text(KILL_AFTER_REPLY, encoding="utf-8")
        r = subprocess.run([sys.executable, str(script), str(ROOT), str(self.project), self.claude.path, where],
                           capture_output=True, timeout=120, env=dict(os.environ, PYTHONUTF8="1"))
        self.assertEqual(r.returncode, 99, r.stderr.decode("utf-8", "replace"))
        self.assertEqual(self.statuses(), ["in-progress", "pending"])

    def ask_husky(self):
        with open(self.project / ".gitignore", "a", encoding="utf-8") as f:
            f.write(".husky/\n")
        git(self.project, "commit", "-qm", "ignore husky", "--", ".gitignore")
        self.plan({1: [Tampering.husky()], 2: [work(2)]})

    def lands_without_a_second_launch(self):
        self.human = Human({"Таск 01 в работе": "продолжить", "Принять": "принять"})
        self.assertEqual(self.ide(self.human, later=0).run(), 0, self.human.output())
        self.assertEqual(self.statuses(), ["done", "done"], self.human.output())
        self.assertEqual((len(self.prompts("01")), len(self.claude.sessions())), (1, 2), self.human.output())
        self.assertFalse(any("платный" in q for q in self.human.asked), self.human.asked)
        first = [r for r in self.rows("end") if r["ticket"] == "01"]
        self.assertEqual([(r["status"], r["session"], r["tokens"], r["clean"]) for r in first][-1],
                         ("DONE", "fake-session-1", 7, True))
        launches = json.loads(self.permit_file().read_text(encoding="utf-8"))["build"]["launches"].values()
        self.assertEqual([(x["closed"], x["tokens"]) for x in launches], [(True, 7), (True, 7)])
        self.assertFalse((home.side(str(self.project)) / "reply.json").exists())

    def test_killed_right_after_the_reply(self):
        self.killed("ответ")
        self.lands_without_a_second_launch()

    def test_killed_before_the_end_record(self):
        self.killed("end")
        self.lands_without_a_second_launch()

    def test_killed_at_the_question_about_the_changes(self):
        self.ask_husky()
        self.killed("вопрос")
        self.lands_without_a_second_launch()

    def test_ctrl_c_at_the_question_about_the_changes(self):
        def interrupt(question):
            if "Принять" in question:
                raise KeyboardInterrupt
        self.ask_husky()
        self.assertEqual(self.run_ide(human=Human(on_ask=interrupt)), 130, self.human.output())
        self.lands_without_a_second_launch()

    def test_a_refused_reply_is_not_landed_and_continue_says_it_is_paid(self):
        self.plan({1: [work(1, {"write": [".shopfloor/extra.md", "x\n"]}), work(1)], 2: [work(2)]})
        self.killed_at_the_end_after_return()
        human = Human({"Таск 01 в работе": "пропустить", "Брать следующий": "нет"})
        self.assertEqual(self.ide(human, later=0).run(), 0, human.output())
        self.assertEqual((self.commits("01"), len(self.claude.sessions())), (0, 1), human.output())
        question = next(q for q in human.asked if "в работе" in q)
        self.assertIn("новый платный запуск", question)

    def test_a_reply_refused_after_an_interrupted_check_is_not_landed(self):
        self.plan({1: [work(1, {"write": [".shopfloor/extra.md", "x\n"]}), work(1)], 2: [work(2)]})
        real, left = watch.compare, [1]

        def compare(*args, **kwargs):
            if left[0]:
                left[0] = 0
                raise KeyboardInterrupt
            return real(*args, **kwargs)
        with mock.patch.object(watch, "compare", compare):
            self.assertEqual(self.run_ide(), 130, self.human.output())
        os.unlink(self.base / "extra.md")                       # человек вернул руками
        human = Human({"Таск 01 в работе": "пропустить", "Брать следующий": "нет"})
        self.assertEqual(self.run_ide(human=human), 0, human.output())
        self.assertEqual((self.commits("01"), len(self.claude.sessions())), (0, 1), human.output())
        self.assertIn("новый платный запуск", next(q for q in human.asked if "в работе" in q))

    def killed_at_the_end_after_return(self):
        script = self.top / "kill_after.py"
        script.write_text(KILL_AFTER_REPLY.replace("t.Human(on_ask=ask)",
                                                   't.Human({"Вернуть .shopfloor": "вернуть"})'), encoding="utf-8")
        r = subprocess.run([sys.executable, str(script), str(ROOT), str(self.project), self.claude.path, "end"],
                           capture_output=True, timeout=120, env=dict(os.environ, PYTHONUTF8="1"))
        self.assertEqual(r.returncode, 99, r.stderr.decode("utf-8", "replace"))


# IDE снимают посреди записи state.js: `.tmp` уже написан, замены ещё не было
KILL_WRITE = r'''
import os, sys, time
ROOT, project, fake, point = sys.argv[1:5]
sys.path[:0] = [ROOT + "/tests", ROOT + "/ide", ROOT + "/skills/shopfloor/tools"]
import test_ide_engine as t
import engine, home, state_io
real, seen = state_io.replace_with_retry, [0]
armed = home.side(project) / "armed.json"


def replace(src, dst, **kw):
    if os.path.basename(dst) == "state.js" and (point != "под снимком" or armed.exists()):
        seen[0] += 1
        if point == "под снимком" or seen[0] == int(point):
            os._exit(99)
    return real(src, dst, **kw)


state_io.replace_with_retry = replace
sys.exit(engine.Engine(project, t.Human(), find=lambda name: fake, clock=lambda: time.time() + 3600).run())
'''


class LeftoverTmp(Case):
    "`state.js.tmp` прерванной записи ядра — не подмена; чужое содержимое — отказ, как и было."

    def cut(self, point):
        script = self.top / "kill_write.py"
        script.write_text(KILL_WRITE, encoding="utf-8")
        return subprocess.run([sys.executable, str(script), str(ROOT), str(self.project), self.claude.path,
                               str(point)], capture_output=True, timeout=120, env=dict(os.environ, PYTHONUTF8="1"))

    def test_killed_at_every_write_of_state_js(self):
        clean = self.top / "clean"
        shutil.copytree(self.project, clean)
        scenario = (self.top / "bin" / "scenario.json").read_bytes()
        for point in range(1, 40):
            (self.top / "shopfloor").mkdir(exist_ok=True)           # `reset` убирает папку IDE прошлой точки
            Killed.reset(self, clean, scenario)
            r = self.cut(point)
            if r.returncode == 0:
                break
            with self.subTest(point=point):
                self.assertEqual(r.returncode, 99, r.stderr.decode("utf-8", "replace"))
                self.assertTrue((self.base / "state.js.tmp").exists())
                said = []
                for _ in range(3):
                    human = Human(RECOVER)
                    self.ide(human, later=0).run()
                    said += human.said
                    if self.statuses() == ["done", "done"]:
                        break
                said = "\n".join(said)
                self.assertNotIn("state.js.tmp", said)
                self.assertNotIn("разрешение снято", said)
                self.assertEqual(self.statuses(), ["done", "done"], said)
                self.assertFalse((self.base / "state.js.tmp").exists())
                self.assertEqual(len(self.claude.sessions()), 2, said)
        self.assertGreater(point, 4)

    def test_another_content_of_the_tmp_is_still_refused(self):
        self.assertEqual(self.cut("под снимком").returncode, 99)
        with open(self.base / "state.js.tmp", "ab") as f:
            f.write(b" ")
        self.assertEqual(self.run_ide({"Вернуть .shopfloor": "оставить"}), 1, self.human.output())
        self.assertIn("state.js.tmp", self.human.output())
        self.assertFalse(self.permit_file().exists())

    def test_ctrl_c_in_the_middle_of_a_write(self):
        real, left = state_io.replace_with_retry, [1]

        def replace(src, dst, **kw):
            if left[0] and os.path.basename(dst) == "state.js" and (home.side(str(self.project)) / "armed.json").exists():
                left[0] = 0
                raise KeyboardInterrupt
            return real(src, dst, **kw)
        with mock.patch.object(state_io, "replace_with_retry", replace):
            self.assertEqual(self.run_ide(), 130, self.human.output())
        self.assertNotIn("state.js.tmp", self.human.output())
        self.assertFalse((self.base / "state.js.tmp").exists())


class Talk(unittest.TestCase):
    def test_console_answers_by_number_or_word_and_only_in_a_terminal(self):
        class Tty(io.StringIO):
            def isatty(self):
                return True
        screen = console.Console(Tty("7\n2\nДА\n  свои слова  \n"), Tty())
        self.assertEqual(screen.ask("q", ["да", "нет"]), "нет")
        self.assertEqual(screen.ask("q", ["да", "нет"]), "да")
        self.assertEqual(screen.text("q"), "  свои слова  ")
        self.assertEqual((screen.ask("q", ["да"]), screen.text("q")), (None, None))   # ввод кончился
        out = Tty()
        console.Console(Tty(), out).say("ключ %s\x1b[2J" % TOKEN)
        self.assertNotIn(TOKEN, out.getvalue())
        self.assertNotIn("\x1b", out.getvalue())

    def test_the_task_gets_the_named_spec_sections_or_the_whole_spec(self):
        spec = "# S\n## §1. A\na\n### 1.1 B\nb\n## §2. C\nc\n## Вне рамок\nv\n"
        ticket = "## Разделы спецификации\n\n%s\n\n## Критерии\n\n§2 здесь не считается\n"
        self.assertEqual(engine._sections(spec, ticket % "§1, «Вне рамок»"),
                         "## §1. A\na\n### 1.1 B\nb\n\n## Вне рамок\nv")
        self.assertEqual(engine._sections(spec, ticket % "§1.1"), "### 1.1 B\nb")
        for missing in ("§3", "§1, §9", "всё"):
            self.assertEqual(engine._sections(spec, ticket % missing), spec)

    def test_the_command_refuses_a_missing_project(self):
        r = subprocess.run([sys.executable, str(ROOT / "ide" / "run.py"), "--project", str(ROOT / "нет такой")],
                           capture_output=True, timeout=60, env=dict(os.environ, PYTHONUTF8="1"),
                           cwd=tempfile.gettempdir())
        self.assertEqual(r.returncode, 1, r.stderr)
        r = subprocess.run([sys.executable, str(ROOT / "ide" / "run.py"), "--help"], capture_output=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
