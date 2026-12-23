"""graphify по желанию: строка `init` без него, `graphify-out/` в .gitignore с ним, строка промпта исполнителя."""
import os
import shutil
import tempfile
import unittest
from unittest import mock

import test_ap
from test_spend_accounting import load_ap


class GraphifyHint(unittest.TestCase):
    def setUp(self):
        self.ap = load_ap()
        self.root = tempfile.mkdtemp(prefix="ap-graphify-")
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        patch = mock.patch.object(self.ap, "ROOT", self.root)
        patch.start()
        self.addCleanup(patch.stop)

    def which(self, found):
        return mock.patch.object(self.ap.shutil, "which", return_value="/x/graphify" if found else None)

    def test_absent_installed_and_built(self):
        with self.which(False):
            note = self.ap.graphify_note()
        self.assertIn("uv tool install graphifyy", note)
        self.assertIn("без него всё работает как раньше", note)
        with self.which(True):
            self.assertIn("graphify extract . --code-only --exclude .autopilot", self.ap.graphify_note())
            os.makedirs(os.path.join(self.root, "graphify-out"))
            open(os.path.join(self.root, "graphify-out", "graph.json"), "w").close()
            self.assertIsNone(self.ap.graphify_note())                 # карта есть — молчим

    def test_gitignore_gets_graphify_out_only_when_installed(self):
        gi = os.path.join(self.root, ".gitignore")
        with self.which(False):
            self.ap.run_life.ensure_gitignore(os.path.join(self.root, ".autopilot"))
        self.assertNotIn("graphify-out/", open(gi, encoding="utf-8").read())
        with self.which(True):
            self.ap.run_life.ensure_gitignore(os.path.join(self.root, ".autopilot"))
        self.assertIn("graphify-out/", open(gi, encoding="utf-8").read().splitlines())

    def test_init_prints_the_hint_once(self):
        run = test_ap.Run()
        run.setUp()
        self.addCleanup(run.tearDown)
        code, out = run.ap("init", "--slug", "demo", "--title", "Демо", "--no-serve")
        self.assertEqual(code, 0, out)
        found = shutil.which("graphify") is not None
        self.assertEqual(sum("graphify" in l for l in out.splitlines()), 0 if found and os.path.isfile(
            os.path.join(run.root, "graphify-out", "graph.json")) else 1, out)

    def test_executor_prompt_says_graph_first_and_falls_back(self):
        with open(os.path.join(test_ap.SKILL, "prompts", "executor.md"), encoding="utf-8") as f:
            line = next(l for l in f if "graphify-out/graph.json" in l)
        for word in ("graphify explain", "неполный", "grep", "ищи как обычно", "не строй"):
            self.assertIn(word, line)


if __name__ == "__main__":
    unittest.main()
