"""run_core: ядро без печати, выхода и глобальных путей; `ap.py status` — тот же словарь в JSON."""
import ast
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TOOLS = Path(__file__).resolve().parents[1] / "skills" / "shopfloor" / "tools"
sys.path[:0] = [str(TOOLS), str(Path(__file__).resolve().parent)]
import migrate  # noqa: E402
import run_core  # noqa: E402
import run_land  # noqa: E402
import run_life  # noqa: E402
import run_moves  # noqa: E402
import state_io  # noqa: E402
import test_ap  # noqa: E402

RUN = "2026-12-23-demo--wip"
MANIFEST = "| ID | Q | S | W | T |\n|---|---|---|---|---|\n| R01 | «один» | done | — | T01 |\n| R02 | «два» | %s | — | — |\n"


def project(root, status="open", **state):
    base = Path(root) / ".shopfloor"
    (base / RUN / "tickets").mkdir(parents=True)
    (base / RUN / "manifest.md").write_text(MANIFEST % status, encoding="utf-8")
    state_io.write_state_file(str(base / "state.js"), dict({"slug": "demo", "dir": RUN}, **state))
    return str(base)


class Core(unittest.TestCase):
    def test_core_neither_prints_nor_exits_nor_knows_its_folder(self):
        for name, extra in (("run_core.py", {"subprocess"}), ("run_moves.py", set()), ("run_life.py", set()),
                            ("run_land.py", set()), ("land_guard.py", set())):  # все, кроме run_core, зовут git
            tree = ast.parse((TOOLS / name).read_text(encoding="utf-8"))
            names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
            self.assertFalse(names & ({"print", "sys", "input", "__file__", "ap"} | extra), name)

    def test_two_projects_in_one_process_do_not_mix(self):
        with tempfile.TemporaryDirectory() as one, tempfile.TemporaryDirectory() as two:
            a, b = project(one, "done"), project(two, "open")
            self.assertEqual([run_core.status(x)["requirements"]["counts"]["done"] for x in (a, b, a)], [2, 1, 2])

    def test_status_reads_only_and_keeps_open_blockers(self):
        blockers = [{"id": "B01", "status": "open"}, {"id": "B02", "status": "resolved"}]
        with tempfile.TemporaryDirectory() as root:
            base = project(root, blockingFindings=blockers, tickets=[{"id": "01", "status": "done", "routing": {"x": 1}}])
            before = (Path(base) / "state.js").read_bytes()
            got = run_core.status(base)
            self.assertEqual((Path(base) / "state.js").read_bytes(), before)
        self.assertEqual([x["id"] for x in got["blockers"]], ["B01"])
        self.assertEqual((got["tickets"][0]["status"], got["tickets"][0]["title"]), ("done", None))
        self.assertNotIn("routing", got["tickets"][0])       # только поля договора

    def test_refusals_are_exceptions(self):
        with tempfile.TemporaryDirectory() as root:
            with self.assertRaises(run_core.RunError):
                run_core.status(root)                        # прогона нет
            for state in ({"dir": "../x"}, {"dir": None}, {"schemaVersion": 99}):
                with self.subTest(state=state), tempfile.TemporaryDirectory() as other:
                    with self.assertRaises(run_core.RunError):
                        run_core.status(project(other, **state))

    def test_answer_closes_the_wait_and_hides_secrets(self):
        wait = {"kind": "briefing", "since": "t1", "note": None}
        key = "sk-" + "a1" * 12
        with tempfile.TemporaryDirectory() as root:
            base = project(root, waiting=wait, updatedAt="t1")
            run_core.answer(base, "briefing", "t1", "ключ " + key)
            state = state_io.read_state_file(str(Path(base) / "state.js"))
            saved = (Path(base) / run_core.ANSWER_FILE).read_text(encoding="utf-8")
        self.assertEqual((state["waiting"], state["waits"][0]["kind"], state["rev"]), (None, "briefing", 1))
        self.assertIn("REDACTED", saved)
        self.assertNotIn(key, saved + json.dumps(state))

    def test_answer_refuses_by_code_and_changes_nothing(self):
        with tempfile.TemporaryDirectory() as root:
            base = project(root, waiting={"kind": "plan", "since": "t1"})
            before = (Path(base) / "state.js").read_bytes()

            def code(*args, where=base, **kw):
                with self.assertRaises(run_core.RunError) as got:
                    run_core.answer(where, *args, **kw)
                return got.exception.code
            self.assertEqual([code("plan", None), code("stop", "t1"), code("briefing", "t1", " "),
                              code("briefing", "t1", "а" * 2001), code("spec", "t1"), code("plan", "t0")],
                             ["bad-request", "forbidden", "bad-request", "too-large", "other-kind", "stale"])
            with run_core.locked(base):
                self.assertEqual(code("plan", "t1", timeout=0), "busy")
            self.assertEqual(code("plan", "t1", where=root), "no-wait")
            self.assertEqual(os.listdir(root), [".shopfloor"])        # в папке без прогона state.lock не появился
            self.assertEqual((Path(base) / "state.js").read_bytes(), before)


class Moves(unittest.TestCase):
    """`run_moves` и команды `ap.py` ведут прогон одинаково; отказ ничего не пишет."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def make(self, name, **state):
        root = Path(self.tmp.name) / name
        root.mkdir()
        tickets = [{"id": "01", "status": "pending", "requirements": ["R02"], "blockedBy": []},
                   {"id": "02", "status": "pending", "requirements": ["R02"], "blockedBy": ["01"]}]
        base = project(root, "in-ticket", **dict({"tickets": tickets, "stages": [{"id": "build", "status": "pending"}]}, **state))
        for args in (["init", "-q"], ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "i"]):
            subprocess.run(["git", "-C", str(root)] + args, check=True)
        self.sha = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        return base

    @staticmethod
    def shape(base):
        """Прогон без времени и коммитов: у двух репозиториев они разные."""
        got = run_core.status(base)
        for row in got["stages"] + got["tickets"]:
            for key in ("startedAt", "finishedAt", "commit"):
                if key in row:
                    row[key] = bool(row[key])
        return got["stages"], got["tickets"], got["requirements"], got["tests"], got["waiting"]

    def refused(self, call, *args, **kw):
        with self.assertRaises(run_core.RunError) as got:
            call(*args, **kw)
        return got.exception

    def test_the_same_steps_by_command_and_by_core_give_the_same_run(self):
        wait = {"kind": "plan", "since": "t1"}
        cli, core = self.make("cli", waiting=wait), self.make("core", waiting=wait)
        sha = {}
        for base in (cli, core):
            sha[base] = subprocess.run(["git", "-C", os.path.dirname(base), "rev-parse", "HEAD"],
                                       capture_output=True, text=True).stdout.strip()
        for tool in TOOLS.glob("*.py"):
            shutil.copy(tool, cli)
        for args in (["stage", "build"], ["ticket", "01", "start"], ["ticket", "01", "review"],
                     ["ticket", "01", "done", "--tests", "3/0", "--commit", sha[cli]], ["ticket", "02", "start"],
                     ["ticket", "02", "fail", "--note", "стоп"], ["ticket", "02", "reset", "--by-user", "давай ещё"]):
            r = subprocess.run([sys.executable, str(Path(cli) / "ap.py"), *args, "--no-serve"], capture_output=True,
                               text=True, encoding="utf-8", env=dict(os.environ, SHOPFLOOR_HOME=self.tmp.name))
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        run_moves.move_stage(core, "build")
        self.assertIsNone(run_core.status(core)["waiting"])              # работа пошла дальше — ожидание закрыто
        run_moves.move_ticket(core, "01", "start")
        run_moves.move_ticket(core, ["01"], "review")
        run_moves.move_ticket(core, ["01"], "done", tests="3/0", commit=sha[core])
        run_moves.move_ticket(core, ["02"], "start")
        run_moves.move_ticket(core, ["02"], "fail", note="стоп")
        run_moves.move_ticket(core, ["02"], "reset", by_user="давай ещё")
        self.assertEqual(self.shape(core), self.shape(cli))

    def test_refusals_write_nothing(self):
        base = self.make("one", targetedLands=["01"])
        run_moves.move_ticket(base, ["01"], "start")
        before = (Path(base) / "state.js").read_bytes()
        self.refused(run_moves.move_ticket, base, ["01"], "done", tests="3/0", commit="0" * 40)      # коммита нет в HEAD
        self.refused(run_moves.move_ticket, base, ["01"], "done", tests="3/1", commit=self.sha)      # упавший тест
        self.refused(run_moves.move_ticket, base, ["01", "02"], "fail", tests="много")
        self.refused(run_moves.move_ticket, base, ["02"], "start")                                   # ждёт 01
        self.refused(run_moves.move_ticket, base, ["01"], "route")
        self.refused(run_moves.move_stage, base, "build", "skip")                                    # нет причины
        self.assertEqual(self.refused(run_moves.move_stage, base, "review").code, "needs-check")
        self.assertEqual((Path(base) / "state.js").read_bytes(), before)
        run_moves.move_ticket(base, ["01"], "fail")
        self.refused(run_moves.move_ticket, base, ["01"], "reset")                                   # упавший — словами пользователя
        with run_core.locked(base):
            self.assertEqual(self.refused(run_moves.move_stage, base, "build", timeout=0).code, "busy")
        self.assertEqual(self.refused(run_moves.move_stage, self.tmp.name, "build").code, "no-run")
        self.assertFalse(os.path.exists(os.path.join(self.tmp.name, "state.lock")))


class Harness(unittest.TestCase):
    """Проект с настоящим `ap.py` и сравнение двух прогонов."""

    def harness(self):
        h = test_ap.Run("test_skip_needs_a_reason")
        h.setUp()
        self.addCleanup(h.tearDown)
        return h

    def refused(self, call, *args, **kw):
        with self.assertRaises(run_core.RunError) as got:
            call(*args, **kw)
        return got.exception

    @staticmethod
    def shape(base):
        """state.js без времени и счётчиков дашборда, плюс строка реестра."""
        state = state_io.read_state_file(os.path.join(base, "state.js"))
        for key in ("startedAt", "updatedAt", "finishedAt"):
            state[key] = bool(state[key])
        for row in state["stages"]:
            for key in ("startedAt", "finishedAt", "segments"):
                row[key] = bool(row.get(key))
        for gate in state["gates"].values():
            gate.pop("at", None)
        keep = ("slug dir title mode depth kind skillDir skillVersion strictRouting gateSigned startedAt finishedAt stages result "
                "landedWith requirements gates blind tests").split()
        return ({k: state.get(k) for k in keep}, [x["k"] for x in state["log"]],
                (Path(base) / "README.md").read_text(encoding="utf-8"))


class Life(Harness):
    """Начало, сдача и второй бриф: `run_life` и команды `ap.py` дают один и тот же прогон."""

    def test_start_by_command_and_by_core(self):
        cli, core = self.harness(), self.harness()
        cli.init()
        run_life.start_run(core.a, "repair-bot", title="Бот", skill_dir=test_ap.SKILL)
        self.assertEqual(self.shape(core.a), self.shape(cli.a))
        self.assertIn(".shopfloor/state.lock", (Path(core.root) / ".gitignore").read_text(encoding="utf-8"))
        before = (Path(core.a) / "state.js").read_bytes()
        self.refused(run_life.start_run, core.a, "second")                        # идёт прогон
        self.refused(run_life.start_run, core.a, "../x", force=True)
        self.refused(run_life.start_run, core.a, "second", force=True, by="кто-то")
        self.assertEqual(self.refused(run_life.start_run, core.root + "-нет", "x").code, "no-folder")
        self.assertEqual((Path(core.a) / "state.js").read_bytes(), before)

    def test_finish_and_reopen_by_command_and_by_core(self):
        h = self.harness()
        h.ready_to_finish()
        other = tempfile.mkdtemp(prefix="ap-core-")
        self.addCleanup(shutil.rmtree, other, True)
        shutil.copytree(h.root, other, dirs_exist_ok=True)
        core = os.path.join(other, ".shopfloor")
        code, out = h.ap("finish", "--result", "готово")
        self.assertEqual(code, 0, out)
        run_life.finish_run(core, "готово")
        self.assertEqual(self.shape(core), self.shape(h.a))
        self.assertFalse(run_core.status(core)["run"]["dir"].endswith("--wip"))
        report = h.ap("report-run")[1]
        for sid in ("spec", "final"):                                              # этапы сданной сборки закончены
            self.assertRegex(report, r"\| %s \| \S+ \| \S+T\S+ \| done \| \d+ \|" % sid)
        self.assertEqual(h.ap("reopen")[0], 0)
        run_life.reopen_run(core)
        self.assertEqual(self.shape(core), self.shape(h.a))

    def test_finish_needs_the_words_of_the_user_and_the_full_check(self):
        h = self.harness()
        h.ready_to_finish()
        with run_core.change(h.a) as state:
            state["targetedLands"] = ["01"]
        self.assertEqual(self.refused(run_life.finish_run, h.a, "итог").code, "needs-check")
        with run_core.change(h.a) as state:
            state.update(targetedLands=[], tests=None)
        before = (Path(h.a) / "state.js").read_bytes()
        for words in (None, "  "):
            self.assertIn("нет успешного полного прогона", str(self.refused(run_life.finish_run, h.a, "итог", words)))
        with mock.patch.object(run_life, "check_plan", return_value=["план разошёлся"]):       # это слова не снимают
            self.refused(run_life.finish_run, h.a, "итог", "сдавай как есть")
        self.assertEqual((Path(h.a) / "state.js").read_bytes(), before)
        run_life.finish_run(h.a, "итог", "сдавай как есть")
        self.assertEqual(state_io.read_state_file(os.path.join(h.a, "state.js"))["landedWith"]["byUser"], "сдавай как есть")


class PlanAndLand(Harness):
    """План и посадка: `publish_plan`, `verify_plan`, `land_ticket` и команды `ap.py` дают один и тот же прогон."""

    CHECK = "import sys\nprint('Ran 3 tests in 0.1s\\n\\nOK', file=sys.stderr)\n"
    RED = "import sys\nprint('FAIL: test_x (m.C)\\nRan 3 tests in 0.1s\\n\\nFAILED (failures=1)', file=sys.stderr)\nsys.exit(1)\n"

    def project(self):
        h = self.harness()
        h.plan()
        h.write("interfaces.md", "Полная проверка: `\"%s\" .shopfloor/chk.py`\n" % sys.executable)
        self.check(h, self.CHECK)
        for key, value in (("user.name", "t"), ("user.email", "t@t")):
            h.git("config", key, value)
        h.git("add", "-A")
        h.git("commit", "-qm", "plan")
        return h

    def check(self, h, text):
        (Path(h.a) / "chk.py").write_text(text, encoding="utf-8")

    def code(self, h, text="x = 1\n"):
        path = Path(h.root) / "src" / "core" / "a.py"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def tickets(self, h):
        keep = ("id", "status", "tests", "requirements", "blockedBy", "zone")
        return [{k: t.get(k) for k in keep} for t in h.state()["tickets"]]

    def test_plan_and_land_by_command_and_by_core(self):
        cli, core = self.project(), self.project()
        for args in (["tickets"], ["check-plan"], ["ticket", "01", "start"]):
            code, out = cli.ap(*args)
            self.assertEqual(code, 0, out)
        run_moves.publish_plan(core.a)
        self.assertEqual(run_moves.verify_plan(core.a), [])
        run_moves.move_ticket(core.a, "01", "start")
        self.code(cli)
        self.code(core)
        code, out = cli.ap("ticket", "01", "land", "--message", "T01: каркас")
        self.assertEqual(code, 0, out)
        notes = run_land.land_ticket(core.a, "01", "T01: каркас")
        self.assertIn("таск 01 посажен", notes[0])
        self.assertEqual(self.tickets(core), self.tickets(cli))
        self.assertEqual(self.shape(core.a), self.shape(cli.a))
        self.assertEqual(core.manifest().replace(core.state()["tickets"][0]["commit"], "SHA"),
                         cli.manifest().replace(cli.state()["tickets"][0]["commit"], "SHA"))
        for h in (cli, core):
            self.assertEqual(h.git("log", "-1", "--format=%s", "--name-only").stdout.split(), ["T01:", "каркас", "src/core/a.py"])
            self.assertIn("Shopfloor-Ticket: 01", h.git("log", "-1", "--format=%B").stdout)

    def test_leftovers_of_the_old_folder_do_not_stop_a_land(self):
        """Остатки `.autopilot/` после `git pull` скрыты строкой, которую пишет `migrate` (docs/adr/0037)."""
        h = self.project()
        migrate.hide_leftovers(Path(h.root))
        h.git("add", ".gitignore")
        h.git("commit", "-qm", "перенос")
        (Path(h.root) / ".autopilot").mkdir()
        (Path(h.root) / ".autopilot" / "serve.token").write_text("x", encoding="utf-8")
        for args in (["tickets"], ["check-plan"], ["ticket", "01", "start"]):
            code, out = h.ap(*args)
            self.assertEqual(code, 0, out)
        self.code(h)
        code, out = h.ap("ticket", "01", "land", "--message", "T01: каркас")
        self.assertEqual(code, 0, out)

    def test_a_bad_plan_is_recorded_and_a_red_land_commits_nothing(self):
        h = self.project()
        h.write("tickets/03-x.md", test_ap.ticket("03", "Ничей", "", "—", [], 1))
        run_moves.publish_plan(h.a)
        self.assertTrue(run_moves.verify_plan(h.a))
        self.assertFalse(h.state()["gates"]["G3"]["ok"])                   # отказ плана записан, как у команды
        run_moves.move_ticket(h.a, "01", "start")
        head = h.git("rev-parse", "HEAD").stdout
        self.code(h)
        self.check(h, self.RED)
        red = self.refused(run_land.land_ticket, h.a, "01", "T01: x")
        self.assertEqual(red.code, "refused")
        self.assertIn("FAIL: test_x (m.C)", str(red))
        self.assertIn("test_x", h.state()["tickets"][0]["lastCheck"])
        (Path(h.root) / "чужой.txt").write_text("x", encoding="utf-8")
        self.assertIn("вне зоны", str(self.refused(run_land.land_ticket, h.a, "01", "T01: x")))
        self.refused(run_land.land_ticket, h.a, "01", "T01: x", force=True)
        self.assertEqual((h.git("rev-parse", "HEAD").stdout, h.state()["tickets"][0]["status"]), (head, "in-progress"))

    def test_the_lock_is_free_during_the_check_and_a_late_commit_is_named(self):
        h = self.project()
        run_moves.publish_plan(h.a)
        run_moves.move_ticket(h.a, "01", "start")
        self.code(h)

        def check(*_):
            run_moves.move_ticket(h.a, "02", "fail", note="пока шла проверка")      # блокировка свободна
            return 0, "Ran 3 tests in 0.1s\n\nOK"
        with mock.patch.object(run_land, "run_shell", check), \
                mock.patch.object(run_land, "ticket_to", side_effect=run_core.RunError("нет", "attestation")):
            late = self.refused(run_land.land_ticket, h.a, "01", "T01: x")
        self.assertEqual(late.code, "committed")
        self.assertIn(h.git("rev-parse", "--short", "HEAD").stdout.strip(), str(late))
        self.assertEqual([t["status"] for t in h.state()["tickets"]], ["in-progress", "failed"])


    def test_the_full_check_opens_review(self):
        h = self.project()
        run_moves.publish_plan(h.a)
        with run_core.change(h.a) as state:
            state["targetedLands"] = ["01"]
        self.assertEqual(self.refused(run_moves.move_stage, h.a, "review").code, "needs-check")
        self.check(h, self.RED)
        red = self.refused(run_land.check_run, h.a)
        self.assertEqual((red.code, "FAIL: test_x (m.C)" in str(red)), ("refused", True))
        self.assertEqual(h.state()["targetedLands"], ["01"])
        h.write("interfaces.md", "")
        self.assertIn("Полная проверка", str(self.refused(run_land.check_run, h.a)))      # не тупик молча, а что вписать
        h.write("interfaces.md", "Полная проверка: `\"%s\" .shopfloor/chk.py`\n" % sys.executable)
        self.check(h, self.CHECK)
        self.assertIn("3 тестов", run_land.check_run(h.a)[0])
        self.assertEqual((h.state()["targetedLands"], h.state()["tests"]), ([], {"passed": 3, "failed": 0}))
        self.assertEqual(run_land.check_run(h.a), [])
        run_moves.move_stage(h.a, "review")

    def test_a_planned_ticket_takes_a_route_only_before_its_start(self):
        h = self.project()
        run_moves.publish_plan(h.a)
        fields = {"model": "sonnet", "effort": "high", "reason": "выбрано", "planned": True}
        run_moves.route_ticket(h.a, "01", **fields)
        self.assertEqual(h.state()["tickets"][0]["routing"],
                         {"provider": "anthropic", "model": "sonnet", "effort": "high", "reason": "выбрано"})
        for model in ("opus", "fable"):
            self.refused(run_moves.route_ticket, h.a, "01", **dict(fields, model=model))
        run_moves.move_ticket(h.a, "01", "start")
        self.assertIn("не начат", str(self.refused(run_moves.route_ticket, h.a, "01", **fields)))
        run_moves.move_ticket(h.a, "02", "fail", note="нет")
        self.refused(run_moves.route_ticket, h.a, "02", **fields)
        with run_core.change(h.a) as state:
            state["tickets"][0]["status"] = "done"
        self.refused(run_moves.route_ticket, h.a, "01", **fields)
        with run_core.change(h.a) as state:
            state["tickets"][0]["status"], state["strictRouting"] = "pending", True
        self.assertIn("строг", str(self.refused(run_moves.route_ticket, h.a, "01", **fields)))

    def test_route_is_checked_and_seen_in_status(self):
        h = self.project()
        h.write("tickets/F1-fix.md", test_ap.ticket("F1", "Ремонт", "R01", "—", ["src/core/"], 1))
        run_moves.publish_plan(h.a)
        fields = {"effort": "high", "reason": "ремонт"}
        for model in ("fable", "opus"):
            self.refused(run_moves.route_ticket, h.a, "F1", model=model, **fields)
        self.refused(run_moves.route_ticket, h.a, "01", model="sonnet", **fields)          # нужен provider
        run_moves.route_ticket(h.a, "F1", model="sonnet", **fields)
        routes = {t["id"]: t["route"] for t in run_core.status(h.a)["tickets"]}
        self.assertEqual((routes["01"], routes["F1"]),
                         (None, {"model": "sonnet", "effort": "high", "agentType": None, "provider": "anthropic"}))
        self.assertEqual(run_core.API_VERSION, 1)

    EXTERNAL = {"provider": "deepseek", "model": "flash-test", "effort": "high", "reason": "выбрано"}

    def test_an_external_provider_route_is_written_without_a_profile(self):
        h = self.project()
        h.write("tickets/F1-fix.md", test_ap.ticket("F1", "Ремонт", "R01", "—", ["src/core/"], 1))
        run_moves.publish_plan(h.a)
        run_moves.route_ticket(h.a, "01", **self.EXTERNAL)
        run_moves.route_ticket(h.a, "F1", **self.EXTERNAL)
        self.assertEqual(h.state()["tickets"][0]["routing"], {k: self.EXTERNAL[k] for k in self.EXTERNAL})
        route = {t["id"]: t["route"] for t in run_core.status(h.a)["tickets"]}["01"]
        self.assertEqual((route["provider"], route["model"], route["agentType"]), ("deepseek", "flash-test", None))
        with run_core.change(h.a) as state:
            state["tickets"][0]["plannedRouting"] = {"model": "sonnet"}
        run_moves.route_ticket(h.a, "01", **dict(self.EXTERNAL, model="pro-test"))
        self.assertNotIn("plannedRouting", h.state()["tickets"][0])
        self.assertEqual(h.state()["tickets"][0]["routing"]["model"], "pro-test")

    def test_an_external_route_is_the_same_when_planned_and_from_the_command_line(self):
        h = self.project()
        run_moves.publish_plan(h.a)
        run_moves.route_ticket(h.a, "01", planned=True, **self.EXTERNAL)
        self.assertEqual(h.state()["tickets"][0]["routing"], self.EXTERNAL)
        code, out = h.ap("ticket", "02", "route", "--provider", "deepseek", "--model", "flash-test", "--effort", "high",
                         "--reason", "выбрано")
        self.assertEqual(code, 0, out)
        self.assertEqual(h.state()["tickets"][1]["routing"], self.EXTERNAL)

    def test_an_external_provider_route_is_refused_in_a_strict_run_and_for_a_started_ticket(self):
        h = self.project()
        run_moves.publish_plan(h.a)
        for key in ("strictRouting", "gateSigned", "gateMark"):
            with run_core.change(h.a) as state:
                state[key] = True
            self.assertIn("строг", str(self.refused(run_moves.route_ticket, h.a, "01", **self.EXTERNAL)))
            self.assertNotIn("routing", h.state()["tickets"][0])
            with run_core.change(h.a) as state:
                del state[key]
        run_moves.move_ticket(h.a, "01", "start")
        self.assertIn("не начат", str(self.refused(run_moves.route_ticket, h.a, "01", **self.EXTERNAL)))
        run_moves.move_ticket(h.a, "02", "fail", note="нет")
        self.assertIn("не начат", str(self.refused(run_moves.route_ticket, h.a, "02", **self.EXTERNAL)))
        with run_core.change(h.a) as state:
            state["tickets"][0]["status"] = "done"
        self.assertIn("не начат", str(self.refused(run_moves.route_ticket, h.a, "01", **self.EXTERNAL)))

    def test_an_external_provider_does_not_open_the_premium_models_or_other_options(self):
        h = self.project()
        run_moves.publish_plan(h.a)
        for model in ("opus", "fable", "astra", "Claude-OPUS-4", "x-Fable-1", "deepseek-astra"):
            self.refused(run_moves.route_ticket, h.a, "01", **dict(self.EXTERNAL, model=model))
        for bad in ({"provider": "mistral"}, {"reason": ""}, {"reason": "  "}, {"model": "bad name"}, {"effort": ""},
                    {"capabilities": "c.json"}, {"policy": "p.json"}, {"scores": "{}"}):
            self.refused(run_moves.route_ticket, h.a, "01", **dict(self.EXTERNAL, **bad))
        self.assertNotIn("routing", h.state()["tickets"][0])


class Trees(Harness):
    """Изолированный таск: `move_tree` и `ap.py worktree` дают один и тот же прогон."""

    def project(self):
        h = self.harness()
        h.plan(isolated=True)
        root = Path(h.root)
        (root / "src" / "core").mkdir(parents=True)
        (root / "src" / "core" / "calc.py").write_text("def add(a, b):\n    return a - b\n", encoding="utf-8")
        (root / "test_calc.py").write_text(
            "import unittest\nfrom src.core.calc import add\nclass C(unittest.TestCase):\n"
            "    def test_add(self): self.assertEqual(add(2, 3), 5)\n", encoding="utf-8")
        for key, value in (("user.name", "t"), ("user.email", "t@t")):
            h.git("config", key, value)
        h.git("add", ".gitignore", "src", "test_calc.py")
        h.commit("baseline")
        run_moves.publish_plan(h.a)
        return h

    def test_an_isolated_ticket_by_command_and_by_core(self):
        cli, core = self.project(), self.project()

        def by_command(action, **fields):
            code, out = cli.ap("worktree", "01", action, *[x for k, v in fields.items() for x in ("--" + k, v)])
            self.assertEqual(code, 0, out)

        def by_core(action, **fields):
            return run_land.move_tree(core.a, "01", action, **fields)

        for h, tree in ((cli, by_command), (core, by_core)):
            tree("prepare")
            cwd = run_core.status(h.a)["tickets"][0]["worktree"]["cwd"]
            run_moves.move_ticket(h.a, "01", "start")
            (Path(cwd) / "src" / "core" / "calc.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
            tree("verify", suite="test_calc.py")
            tree("finalize", tests="1/0")
            tree("land", tests="1/0")
            run_moves.move_ticket(h.a, "01", "done", commit=h.state()["tickets"][0]["commit"])
            tree("release")
            self.assertFalse(Path(cwd).exists())
        self.assertEqual(self.shape(core.a), self.shape(cli.a))
        got = [{k: t.get(k) for k in ("status", "tests", "testsSource")} for t in (core.state()["tickets"][0], cli.state()["tickets"][0])]
        self.assertEqual(got[0], got[1])
        self.assertEqual(got[0]["status"], "done")
        self.assertIn("a + b", (Path(core.root) / "src" / "core" / "calc.py").read_text(encoding="utf-8"))

    def test_refusals_write_nothing_and_status_only_reads(self):
        h = self.project()
        before = (Path(h.a) / "state.js").read_bytes()
        self.assertIn("missing", run_land.move_tree(h.a, "01", "status")[0])
        for args in (("01", "land"), ("02", "prepare"), ("77", "prepare"), ("01", "сломай")):
            with self.subTest(args=args):
                self.refused(run_land.move_tree, h.a, *args)
        self.assertEqual((Path(h.a) / "state.js").read_bytes(), before)


class StatusCommand(unittest.TestCase):
    def test_prints_one_json_and_fails_with_json(self):
        with tempfile.TemporaryDirectory() as root:
            base = project(root)
            for tool in TOOLS.glob("*.py"):
                shutil.copy(tool, base)
            call = lambda *args: subprocess.run([sys.executable, str(Path(base) / "ap.py"), "status", *args],
                                                capture_output=True, text=True, encoding="utf-8", timeout=60)
            good, extra = call(), call("лишнее")
            self.assertEqual((good.returncode, json.loads(good.stdout)), (0, run_core.status(base)))
            self.assertEqual((extra.returncode, sorted(json.loads(extra.stdout))), (1, ["api", "error"]))


if __name__ == "__main__":
    unittest.main()
