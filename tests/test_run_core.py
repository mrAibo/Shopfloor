"""run_core: ядро без печати, выхода и глобальных путей; `ap.py status` — тот же словарь в JSON."""
import ast
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1] / "skills" / "shopfloor" / "tools"
sys.path.insert(0, str(TOOLS))
import run_core  # noqa: E402
import state_io  # noqa: E402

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
        tree = ast.parse((TOOLS / "run_core.py").read_text(encoding="utf-8"))
        names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
        self.assertFalse(names & {"print", "sys", "subprocess", "input", "__file__", "ap"})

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
