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
import run_core  # noqa: E402
import run_life  # noqa: E402
import run_moves  # noqa: E402
import state_io  # noqa: E402
import test_ap  # noqa: E402

RUN = "2026-12-23-demo--wip"
MANIFEST = "| ID | Q | S | W | T |\n|---|---|---|---|---|\n| R01 | «один» | done | — | T01 |\n| R02 | «два» | %s | — | — |\n"


def project(root, status="open", **state):
    base = Path(root) / ".autopilot"
    (base / RUN / "tickets").mkdir(parents=True)
    (base / RUN / "manifest.md").write_text(MANIFEST % status, encoding="utf-8")
    state_io.write_state_file(str(base / "state.js"), dict({"slug": "demo", "dir": RUN}, **state))
    return str(base)


class Core(unittest.TestCase):
    def test_core_neither_prints_nor_exits_nor_knows_its_folder(self):
        for name, extra in (("run_core.py", {"subprocess"}), ("run_moves.py", set()), ("run_life.py", set())):    # два последних зовут git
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
            self.assertEqual(os.listdir(root), [".autopilot"])        # в папке без прогона state.lock не появился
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
                               text=True, encoding="utf-8", env=dict(os.environ, AUTOPILOT_HOME=self.tmp.name))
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


class Life(unittest.TestCase):
    """Начало, сдача и второй бриф: `run_life` и команды `ap.py` дают один и тот же прогон."""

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
        keep = ("slug dir title mode depth kind skillDir skillVersion strictRouting gateSigned startedAt finishedAt stages result "
                "landedWith requirements gates blind tests").split()
        return ({k: state.get(k) for k in keep}, [x["k"] for x in state["log"]],
                (Path(base) / "README.md").read_text(encoding="utf-8"))

    def test_start_by_command_and_by_core(self):
        cli, core = self.harness(), self.harness()
        cli.init()
        run_life.start_run(core.a, "repair-bot", title="Бот", skill_dir=test_ap.SKILL)
        self.assertEqual(self.shape(core.a), self.shape(cli.a))
        self.assertIn(".autopilot/state.lock", (Path(core.root) / ".gitignore").read_text(encoding="utf-8"))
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
        core = os.path.join(other, ".autopilot")
        code, out = h.ap("finish", "--result", "готово")
        self.assertEqual(code, 0, out)
        run_life.finish_run(core, "готово")
        self.assertEqual(self.shape(core), self.shape(h.a))
        self.assertFalse(run_core.status(core)["run"]["dir"].endswith("--wip"))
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
