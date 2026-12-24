"""R24: перенос проекта `.autopilot/` → `.shopfloor/` (`ap.py migrate`, docs/adr/0037)."""
import hashlib
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.join(os.path.dirname(HERE), "skills", "shopfloor")
TOOLS = os.path.join(SKILL, "tools")
sys.path.insert(0, TOOLS)
import migrate  # noqa: E402
import worktrees  # noqa: E402

MEMORY = """<!-- autopilot:start -->
# Мой Autopilot для теплицы

## Как здесь работает Autopilot

Таски — в `.autopilot/`, ключ — `~/.autopilot/gate.key` (`$AUTOPILOT_HOME`). Прерванную сборку продолжает «продолжи автопилот».
Агент `autopilot-executor-03-x`, папка `.autopilot-old` и `my.autopilot` — не трогать.

### Правка без автопилота

| что правили | `git log "$(git log -1 --format=%h --grep='^Autopilot: сборка сдана')"..HEAD -- . ':(exclude).autopilot'` |
<!-- autopilot:end -->
"""
SETTINGS = {"permissions": {"allow": ["Bash(python3 .autopilot/ap.py *)"]}, "hooks": {
    "PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "py", "onFailure": "block",
                                                  "args": ["${CLAUDE_PROJECT_DIR}/.autopilot/claude_agent_guard.py"]}]}],
    "SubagentStop": [{"matcher": "autopilot-.*", "hooks": [{"type": "command", "command": "py", "args": [
        "${CLAUDE_PROJECT_DIR}/.autopilot/claude_attest.py"]}]}]}}
# Выполняется копией инструментов проекта: сдать подписанный прогон (без самой сборки) и подписать маршрут.
FINISH = """
import json, sys, brand, state_io, gate_sign, run_life
s = state_io.read_state_file(sys.argv[1] + "/state.js")
s["finishedAt"] = "2026-12-24T10:00:00+00:00"
s["tickets"] = [{"id": "01", "status": "done", "routing": {"agentType": brand.PREFIX + "executor-01-x"}}]
r = s["tickets"][0]["routing"]; r["sig"] = gate_sign.sign(gate_sign.routing_payload("01", r))
state_io.write_state_file(sys.argv[1] + "/state.js", s)
run_life.sync_run_record(sys.argv[1], s)
"""
SIGNED = """
import sys, os, state_io, gate_sign
s = state_io.read_state_file(sys.argv[1] + "/state.js")
r = s["tickets"][0]["routing"] if s["tickets"] else {}
print(gate_sign.run_status(s, os.path.dirname(sys.argv[1])), gate_sign.verify(gate_sign.routing_payload("01", r), r.get("sig")))
"""


def tree(root):
    out = {}
    for folder, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__")]
        for name in files:
            path = os.path.join(folder, name)
            with open(path, "rb") as f:
                out[os.path.relpath(path, root).replace(os.sep, "/")] = hashlib.sha256(f.read()).hexdigest()
    return out


def read(*parts):
    with open(os.path.join(*parts), encoding="utf-8") as f:
        return f.read()


class Migrate(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="ap-migrate-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.old_home, self.new_home = os.path.join(self.tmp, "old-home"), os.path.join(self.tmp, "new-home")
        self.env = dict(os.environ, AUTOPILOT_HOME=self.old_home, SHOPFLOOR_HOME=self.new_home,
                        AUTOPILOT_NO_UPDATE_CHECK="1", SHOPFLOOR_NO_UPDATE_CHECK="1", CI="1",
                        CLAUDE_CONFIG_DIR=os.path.join(self.tmp, "claude"))

    def run_py(self, *args, cwd=None):
        r = subprocess.run([sys.executable, *args], capture_output=True, text=True, encoding="utf-8", errors="replace",
                           env=self.env, cwd=cwd or self.tmp)
        return r.returncode, r.stdout + r.stderr

    def git(self, root, *args):
        r = subprocess.run(["git", "-C", root, "-c", "user.email=t@t", "-c", "user.name=t", *args],
                           capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def ap(self, root, *args):
        folder = ".shopfloor" if os.path.isdir(os.path.join(root, ".shopfloor")) else ".autopilot"
        return self.run_py(os.path.join(root, folder, "ap.py"), *args, "--no-serve", cwd=root)

    def tool(self, base, code):
        """Код рядом с копией инструментов папки `base`: имена и ключ — как у этой папки."""
        script = os.path.join(base, "probe_test.py")
        with open(script, "w", encoding="utf-8") as f:
            f.write(code)
        try:
            return self.run_py(script, base)
        finally:
            os.unlink(script)

    def migrate(self, root):
        return self.run_py(os.path.join(TOOLS, "ap.py"), "migrate", "--project", root)

    def project(self, name="p", finished=True):
        """Старый проект: инструменты в `.autopilot/`, подписанный прогон, архив, память, хуки, профили."""
        root = os.path.join(self.tmp, name)
        base = os.path.join(root, ".autopilot")
        os.makedirs(base)
        for f in os.listdir(TOOLS):
            if f.endswith(".py"):
                shutil.copy(os.path.join(TOOLS, f), base)
        shutil.copy(os.path.join(SKILL, "phases", "dashboard-template.html"), os.path.join(base, "dashboard.html"))
        self.git(root, "init", "-q")
        code, out = self.ap(root, "init", "--slug", "demo", "--strict-routing", "--skill-dir", SKILL)
        self.assertEqual(code, 0, out)
        if finished:
            code, out = self.tool(base, FINISH)
            self.assertEqual(code, 0, out)
        files = {"AGENTS.md": MEMORY, "CLAUDE.md": "@AGENTS.md\n", ".claude/settings.json": json.dumps(SETTINGS),
                 ".autopilot/2026-11-01-old/manifest.md": "| R01 | `.autopilot/` и Autopilot-Run | done |\n",
                 ".autopilot/PROGRESS.md": "<!-- autopilot:progress -->\nПоследняя сборка: `.autopilot/2026-11-01-old/`\n",
                 ".claude/agents/autopilot-executor.md": "---\nname: autopilot-executor\n---\nx\n",
                 ".claude/agents/autopilot-mine.md": "---\nname: autopilot-mine\n---\nсвой\n"}
        for rel, text in files.items():
            path = os.path.join(root, *rel.split("/"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8", newline="") as f:
                f.write(text)
        self.git(root, "add", "-A")
        self.git(root, "commit", "-qm", "Autopilot: сборка сдана")
        return root

    def refused(self, root, *words):
        before, homes = tree(root), tree(self.old_home) if os.path.isdir(self.old_home) else {}
        new = tree(self.new_home) if os.path.isdir(self.new_home) else {}
        code, out = self.migrate(root)
        self.assertEqual(code, 1, out)
        self.assertNotIn("Traceback", out)
        for w in words:
            self.assertIn(w, out)
        self.assertEqual(tree(root), before)
        self.assertEqual(tree(self.old_home) if os.path.isdir(self.old_home) else {}, homes)
        self.assertEqual(tree(self.new_home) if os.path.isdir(self.new_home) else {}, new)

    def test_archive_key_names_and_signature(self):
        root = self.project()
        archive = {k: v for k, v in tree(os.path.join(root, ".autopilot")).items() if "/" in k or k == "state.js"}
        old_home = tree(self.old_home)
        code, out = self.migrate(root)
        self.assertEqual(code, 0, out)
        base = os.path.join(root, ".shopfloor")
        self.assertFalse(os.path.exists(os.path.join(root, ".autopilot")))
        self.assertEqual({k: v for k, v in tree(base).items() if k in archive}, archive)      # история — байт в байт
        self.assertEqual(tree(self.old_home), old_home)                                       # старые ключ и записи на месте
        self.assertEqual(self.tool(base, SIGNED), (0, "signed True\n"))
        text = read(root, "AGENTS.md")
        for part in ("<!-- shopfloor:start -->", "# Мой Autopilot для теплицы", "работает Shopfloor", "`.shopfloor/`",
                     "~/.shopfloor/gate.key", "$SHOPFLOOR_HOME", "shopfloor-executor-03-x", "`.autopilot-old`", "`my.autopilot`",
                     "«продолжи сборку» или «продолжи автопилот»", "Правка без Shopfloor",
                     "--grep='^Autopilot: сборка сдана' --grep='^Shopfloor: сборка сдана'", "':(exclude).shopfloor' ':(exclude).autopilot'"):
            self.assertIn(part, text)
        settings = json.loads(read(root, ".claude", "settings.json"))
        self.assertNotIn("autopilot", json.dumps(settings))
        self.assertEqual(settings["hooks"]["SubagentStop"][0]["matcher"], "shopfloor-.*")
        self.assertIn("name: shopfloor-executor\n", read(root, ".claude", "agents", "shopfloor-executor.md"))
        self.assertTrue(os.path.exists(os.path.join(root, ".claude", "agents", "autopilot-mine.md")))    # чужой профиль
        self.assertIn("`.shopfloor/2026-11-01-old/`", read(base, "PROGRESS.md"))
        ignore = read(root, ".gitignore").splitlines()
        self.assertIn(".shopfloor/serve.*", ignore)
        self.assertEqual([x for x in ignore if ".autopilot" in x], ["/.autopilot/"])
        self.assertIn("/.claude/agents/autopilot-*.md", ignore)
        self.assertEqual(len(ignore), len(set(ignore)))
        self.assertIn("AUTOPILOT_HOME", out)
        hint = next(x for x in out.splitlines() if "git add" in x).split("перенос: ", 1)[1]
        self.assertTrue(hint.startswith("git add -A -- .autopilot .shopfloor .gitignore "), hint)
        for part in hint.replace("git commit", "git -c user.email=t@t -c user.name=t commit").split(" && "):
            r = subprocess.run(shlex.split(part), cwd=root, capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn(".autopilot", self.git(root, "ls-files").replace(".claude/agents/autopilot-mine.md", ""))
        self.assertEqual(self.ap(root, "reopen")[0], 0)                                       # подписанный прогон принимает команды

    def test_other_project_keeps_working_under_the_old_names(self):
        first, second = self.project("a"), self.project("b", finished=False)
        self.assertEqual(self.migrate(first)[0], 0)
        base = os.path.join(second, ".autopilot")
        code, out = self.ap(second, "stage", "manifest")
        self.assertEqual(code, 0, out)
        self.assertTrue(self.tool(base, SIGNED)[1].startswith("signed"))
        hook = subprocess.run([sys.executable, os.path.join(base, "claude_agent_guard.py")], input=json.dumps(
            {"tool_name": "Bash", "agent_id": "a", "tool_input": {"command": "rm -rf .autopilot/x"}}),
            capture_output=True, text=True, encoding="utf-8", env=dict(self.env, CLAUDE_PROJECT_DIR=second))
        self.assertEqual(hook.returncode, 2, hook.stderr)                                     # защита не замолчала
        self.assertFalse(os.path.exists(os.path.join(second, ".shopfloor")))
        # сдан уже после первого переноса: запись о прогоне берётся свежей, а не той, что была при копировании ключа
        self.assertEqual(self.tool(base, FINISH)[0], 0)
        code, out = self.migrate(second)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.tool(os.path.join(second, ".shopfloor"), SIGNED), (0, "signed True\n"))

    def test_renaming_twice_is_the_same_as_once(self):
        for text in (MEMORY, json.dumps(SETTINGS), ".autopilot/*.py\n.codex/agents/autopilot-*.toml\n"):
            once = migrate.renamed(text)
            self.assertNotEqual(once, text)
            self.assertEqual(migrate.renamed(once), once)

    def test_names_live_outside_the_modules_an_old_ap_already_holds(self):
        """Прежний ap.py подменяет файлы посреди команды и дальше берёт новые модули, а state_io и run_* у него в памяти старые."""
        for name in ("state_io", "run_core", "run_moves", "run_life", "run_land"):
            self.assertNotIn("\nFOLDER = ", read(TOOLS, name + ".py"), name)
        self.assertIn("\nFOLDER = ", read(TOOLS, "brand.py"))

    def test_repeat_changes_nothing(self):
        root = self.project()
        self.assertEqual(self.migrate(root)[0], 0)
        before = tree(root), tree(self.new_home)
        code, out = self.migrate(root)
        self.assertEqual(code, 0, out)
        self.assertIn("уже перенесено", out)
        self.assertEqual((tree(root), tree(self.new_home)), before)

    def test_interrupted_move_continues(self):
        root = self.project()
        base = os.path.join(root, ".shopfloor")
        with open(os.path.join(root, ".autopilot", migrate.MARK), "w") as f:
            f.write("x")
        os.rename(os.path.join(root, ".autopilot"), base)
        code, out = self.migrate(root)
        self.assertEqual(code, 0, out)
        self.assertFalse(os.path.exists(os.path.join(base, migrate.MARK)))
        self.assertIn("shopfloor:start", read(root, "AGENTS.md"))
        self.assertIn("`.shopfloor/2026-11-01-old/`", read(base, "PROGRESS.md"))
        self.assertEqual(self.tool(base, SIGNED), (0, "signed True\n"))

    def test_leftovers_line_survives_an_interrupted_and_a_repeated_move(self):
        for eol in ("\n", "\r\n"):
            text = ("/.autopilot/\n.autopilot/serve.*\n" + migrate.LEFTOVERS).replace("\n", eol)
            want = ("/.shopfloor/\n.shopfloor/serve.*\n" + migrate.LEFTOVERS).replace("\n", eol)
            self.assertEqual(migrate.renamed(text), want)                    # строка пользователя — новая, наша — прежняя
            self.assertEqual(migrate.renamed(want.replace("/.shopfloor/" + eol, "", 1)), want.replace("/.shopfloor/" + eol, "", 1))
        root = self.project()
        self.assertEqual(self.migrate(root)[0], 0)
        before = read(root, ".gitignore")
        with open(os.path.join(root, ".shopfloor", migrate.MARK), "w") as f:  # оборвалось уже после правки .gitignore
            f.write("x")
        for _ in range(2):
            code, out = self.migrate(root)
            self.assertEqual(code, 0, out)
            self.assertEqual(read(root, ".gitignore"), before)
        self.assertNotIn("/.shopfloor/", before.splitlines())

    def test_leftovers_after_git_pull_do_not_make_the_tree_dirty(self):
        first = self.project()
        second = os.path.join(self.tmp, "second")
        self.git(self.tmp, "clone", "-q", first, second)
        os.makedirs(os.path.join(second, ".claude", "agents"), exist_ok=True)
        for name in (".autopilot/serve.token", ".autopilot/run-log.jsonl", ".autopilot/local.py",
                     ".claude/agents/autopilot-reviewer.md"):                                   # файлы вне git
            with open(os.path.join(second, *name.split("/")), "w") as f:
                f.write("x")
        code, out = self.migrate(first)
        self.assertEqual(code, 0, out)
        for part in next(x for x in out.splitlines() if "git add" in x).split("перенос: ", 1)[1].split(" && "):
            self.git(first, *shlex.split(part)[1:])
        self.assertEqual(self.git(first, "status", "--porcelain"), "")
        self.git(second, "pull", "-q")
        self.assertEqual(sorted(os.listdir(os.path.join(second, ".autopilot"))), ["local.py", "run-log.jsonl", "serve.token"])
        self.assertEqual(self.git(second, "status", "--porcelain", "--untracked-files=all"), "")
        self.assertTrue(os.path.isdir(worktrees.create(second, "01")["cwd"]))

    def test_folder_brought_by_git_pull_gets_key_and_missing_record(self):
        root = self.project()
        os.rename(os.path.join(root, ".autopilot"), os.path.join(root, ".shopfloor"))
        before = tree(root)
        code, out = self.migrate(root)
        self.assertEqual(code, 0, out)
        self.assertEqual(tree(root), before)
        self.assertEqual(self.tool(os.path.join(root, ".shopfloor"), SIGNED), (0, "signed True\n"))

    def test_refusals_change_nothing(self):
        self.refused(self.project("wip", finished=False), "не закончена", ".autopilot/ap.py")
        root = self.project("both")
        os.makedirs(os.path.join(root, ".shopfloor"))
        self.refused(root, "обе папки", "state.js")
        root = self.project("trees")
        os.makedirs(os.path.join(root, ".autopilot", "worktrees", "T01"))
        self.refused(root, "worktrees")
        root = self.project("bytes")
        with open(os.path.join(root, "AGENTS.md"), "wb") as f:
            f.write(b"\xff\xfe.autopilot")
        self.refused(root, "AGENTS.md")
        root = self.project("broken")
        with open(os.path.join(root, ".autopilot", "state.js"), "w") as f:
            f.write("window.STATE = {")
        self.refused(root, "state.js")
        root = self.project("keys")
        os.makedirs(self.new_home, exist_ok=True)
        with open(os.path.join(self.new_home, "gate.key"), "wb") as f:
            f.write(b"k" * 32)
        self.refused(root, "разные ключи")
        os.makedirs(os.path.join(self.tmp, "empty"))
        self.refused(os.path.join(self.tmp, "empty"), "переносить нечего")

    def test_skill_names_the_command_and_starts_nothing_beside(self):
        root = self.project()
        before = tree(root)
        for command in (["bootstrap", "--project", root], ["doctor"]):
            code, out = self.run_py(os.path.join(TOOLS, "ap.py"), *command, cwd=root)
            self.assertNotEqual(code, 0, out)
            self.assertIn("migrate --project .", out)
        self.assertEqual(tree(root), before)
        shutil.copytree(os.path.join(root, ".autopilot"), os.path.join(root, ".shopfloor"))
        os.unlink(os.path.join(root, ".shopfloor", "state.js"))
        code, out = self.run_py(os.path.join(root, ".shopfloor", "ap.py"), "init", "--slug", "x", "--no-serve", cwd=root)
        self.assertEqual(code, 1, out)
        self.assertIn("две папки", out)

    def test_new_run_takes_the_key_of_the_old_name(self):
        self.project("a")
        root = os.path.join(self.tmp, "fresh")
        os.makedirs(root)
        self.assertEqual(self.run_py(os.path.join(TOOLS, "ap.py"), "bootstrap", "--project", root)[0], 0)
        code, out = self.ap(root, "init", "--slug", "new", "--strict-routing", "--skill-dir", SKILL)
        self.assertEqual(code, 0, out)
        self.assertEqual(tree(self.new_home)["gate.key"], tree(self.old_home)["gate.key"])


if __name__ == "__main__":
    unittest.main()
