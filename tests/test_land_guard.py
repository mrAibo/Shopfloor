"""Защита посадки (docs/adr/0039): окружение без ключей, сверка git, потомки, состав коммита, `finish_landed`, `note_built`.

Запуск:  python -m unittest discover -s tests -p test_land_guard.py
HOME, USERPROFILE, GIT_CONFIG_GLOBAL и SHOPFLOOR_HOME подменены: настоящие настройки и ключи не читаются и не пишутся.
"""

import ast
import contextlib
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

import test_one_command as T
from test_process_containment import SILENT_BREAKAWAY, packaged_apps

sys.path.insert(0, T.TOOLS)
import land_guard  # noqa: E402
import process_containment  # noqa: E402
import run_core  # noqa: E402
import run_land  # noqa: E402

PY = T.PY
GREEN = "print('Ran 3 tests in 0.001s\\n\\nOK')\n"
FSM = "#!/bin/sh\necho ran >> .shopfloor/fsm-ran\n"
TICKS = ("import sys, time\nfor _ in range(400):\n"
         "    f = open(sys.argv[1], 'a'); f.write('.'); f.close(); time.sleep(0.1)\n")
SPAWN = ("subprocess.Popen([sys.executable, '-c', %r, '.shopfloor/ticks'])\n"
         "while not os.path.exists('.shopfloor/ticks'): time.sleep(0.02)\n" % TICKS)


def script(body):
    """Проверка: сначала `body` — то, что сделал бы код таска, потом зелёный итог."""
    return "import os, subprocess, sys, time\n" + body + "\n" + GREEN


GIT = "git = lambda *a: subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@e', *a], check=True)\n"
NESTED_FSM = "git('-C', 'x', 'config', 'core.fsmonitor', 'sh ../.shopfloor/fsm.sh')"      # git зовёт её из папки x


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


class Guarded(T.LandProject):
    def setUp(self):
        user, shop = tempfile.mkdtemp(prefix="ap-user-"), tempfile.mkdtemp(prefix="ap-shop-")
        for path in (user, shop):
            self.addCleanup(shutil.rmtree, path, ignore_errors=True)
        env = mock.patch.dict(os.environ, {"HOME": user, "USERPROFILE": user, "SHOPFLOOR_HOME": shop,
                                           "GIT_CONFIG_GLOBAL": os.path.join(user, ".gitconfig"),
                                           "GIT_CONFIG_NOSYSTEM": "1", "CLAUDE_CONFIG_DIR": os.path.join(user, "claude")})
        env.start()
        self.addCleanup(env.stop)
        super().setUp()

    def ready(self, body=None, **plan):
        self.plan(**plan)
        self.work()
        if body is not None:
            self.put(".shopfloor/check.py", script(body))
        return self.head()

    def hook(self, name, body):
        self.put(".git/hooks/" + name, "#!/bin/sh\n" + body + "\n")
        os.chmod(os.path.join(self.root, ".git", "hooks", name), 0o755)

    def stopped(self, call=None, *args, **kw):
        with self.assertRaises(run_core.RunError) as got:
            if call is None:
                run_land.land_ticket(self.a, "01", "T01: каркас", **kw)
            else:
                call(*args, **kw)
        return got.exception

    def exists(self, rel):
        return os.path.exists(os.path.join(self.root, rel))

    def status_of(self):
        return self.state()["tickets"][0]["status"]

    def assert_not_landed(self, head):
        self.assertEqual(self.head(), head)
        self.assertNotEqual(self.status_of(), "done")

    def assert_gone(self, rel=".shopfloor/ticks"):
        path = os.path.join(self.root, rel)
        time.sleep(0.5)
        size = os.path.getsize(path)
        time.sleep(0.8)
        self.assertEqual(os.path.getsize(path), size, "фоновый процесс жив")


class Environment(unittest.TestCase):
    def test_key_names_are_removed_in_any_case_and_only_named_ones_come_back(self):
        fake = {"anthropic_base_url": "u", "OPENAI_ORG": "o", "DeepSeek_X": "d", "A_API_KEY": "1", "B_TOKEN": "2",
                "c_secret": "3", "SHOPFLOOR_HOME": "h", "AUTOPILOT_HOME": "h", "KEEP_ME": "4", "TOKENIZER": "5"}
        with mock.patch.dict(os.environ, fake, clear=True):
            env, removed = land_guard.clean_env()
            self.assertEqual(sorted(x.upper() for x in env), ["KEEP_ME", "TOKENIZER"])
            self.assertEqual(sorted(x.upper() for x in removed),
                             sorted(x.upper() for x in fake if x not in ("KEEP_ME", "TOKENIZER")))
            env, removed = land_guard.clean_env(["b_token", "SHOPFLOOR_HOME", "AUTOPILOT_HOME"])
            self.assertEqual(sorted(x.upper() for x in env), ["B_TOKEN", "KEEP_ME", "TOKENIZER"])
            self.assertIn("SHOPFLOOR_HOME", [x.upper() for x in removed])

    def test_the_line_of_interfaces_names_the_variables(self):
        for text, want in (("Переменные проверки: `A_TOKEN`, `B`\n", ["A_TOKEN", "B"]),
                           ("- **Переменные проверки:** `A`\n", ["A"]), ("Переменные: `A`\n", []), ("", [])):
            with self.subTest(text=text):
                self.assertEqual(land_guard.allowed_names(text), want)


class CheckEnvironment(Guarded):
    def test_the_check_sees_no_keys_and_a_named_one_comes_back(self):
        dump = "open('.shopfloor/env.txt', 'w').write('\\n'.join(x.upper() for x in os.environ))"
        self.ready(dump, interfaces=T.GENERATORS + "\nПеременные проверки: `Y_TOKEN`, `SHOPFLOOR_HOME`\n")
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "k1", "X_TOKEN": "k2", "Y_TOKEN": "k3"}):
            code, out = self.land()
        self.assertEqual(code, 0, out)
        seen = read(os.path.join(self.a, "env.txt")).split("\n")
        self.assertIn("Y_TOKEN", seen)
        for name in ("ANTHROPIC_API_KEY", "X_TOKEN", "SHOPFLOOR_HOME"):
            self.assertNotIn(name, seen)

    def test_a_red_check_names_the_removed_variables_and_no_value(self):
        head = self.ready()
        self.mode("red")
        with mock.patch.dict(os.environ, {"X_TOKEN": "value-never-shown-1"}):
            code, out = self.land()
        self.assertEqual(code, 2, out)
        self.assertIn("X_TOKEN", out)
        self.assertNotIn("value-never-shown-1", out)
        self.assert_not_landed(head)


class Tampering(Guarded):
    def test_a_hook_planted_by_the_check_never_runs_and_nothing_is_committed(self):
        head = self.ready("open('.git/hooks/pre-commit', 'w', newline='\\n').write('#!/bin/sh\\necho x > hook-ran.txt\\n')\n"
                          "os.chmod('.git/hooks/pre-commit', 0o755)")
        refusal = self.stopped()
        self.assertEqual((refusal.step, refusal.code, refusal.commit), ("сверка", "refused", None))
        self.assertIn(".git/hooks/pre-commit", str(refusal))
        self.assertFalse(self.exists("hook-ran.txt"))
        self.assert_not_landed(head)

    def test_a_program_written_into_the_repo_config_is_not_started(self):
        self.put(".shopfloor/fsm.sh", FSM)
        head = self.ready("subprocess.run(['git', 'config', 'core.fsmonitor', 'sh .shopfloor/fsm.sh'], check=True)")
        code, out = self.land()
        self.assertEqual(code, 2, out)
        self.assertIn("core.fsmonitor", out)
        self.assertFalse(self.exists(".shopfloor/fsm-ran"), "программа из настроек запустилась")
        self.assert_not_landed(head)

    def test_a_program_written_into_the_personal_config_is_not_started(self):
        self.put(".shopfloor/fsm.sh", FSM)
        head = self.ready("open(os.environ['GIT_CONFIG_GLOBAL'], 'a').write('[core]\\n\\tfsmonitor = sh .shopfloor/fsm.sh\\n')")
        self.assertEqual(self.stopped().step, "сверка")
        self.assertFalse(self.exists(".shopfloor/fsm-ran"), "программа из личных настроек запустилась")
        self.assert_not_landed(head)

    def test_a_red_check_that_also_planted_a_program_reports_the_settings(self):
        head = self.ready()
        self.put(".shopfloor/check.py", "import subprocess, sys\n"
                 "subprocess.run(['git', 'config', 'alias.x', '!x'], check=True)\nsys.exit(1)\n")
        self.assertEqual(self.stopped().step, "сверка")
        self.assert_not_landed(head)

    def known_nested(self):
        """Вложенный репозиторий x с файлом f, уже добавленный в индекс проекта."""
        x = os.path.join(self.root, "x")
        git = lambda *a: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@e", *a], check=True,
                                        capture_output=True)
        git("init", "-q", x)
        self.put("x/f", "1\n")
        git("-C", x, "add", "f")
        git("-C", x, "commit", "-q", "-m", "x")
        git("-C", self.root, "add", "x")

    def nested_stopped(self, head, marker=".shopfloor/fsm-ran"):
        refusal = self.stopped()
        self.assertEqual((refusal.step, refusal.code), ("сверка", "refused"))
        self.assertIn("вложенные репозитории", str(refusal))
        self.assertFalse(self.exists(marker), "программа вложенного репозитория запустилась")
        self.assert_not_landed(head)

    def test_a_nested_repository_added_by_the_check_stops_before_git_enters_it(self):
        self.put(".shopfloor/fsm.sh", FSM.replace(">> ", ">> ../"))
        add = "git('init', '-q', 'x'); git('-C', 'x', 'commit', '-q', '--allow-empty', '-m', 'x'); git('add', 'x')\n"
        self.nested_stopped(self.ready(GIT + add + NESTED_FSM))

    def test_a_program_written_into_a_known_nested_repository_is_noticed(self):
        self.put(".shopfloor/fsm.sh", FSM.replace(">> ", ">> ../"))
        self.known_nested()
        self.nested_stopped(self.ready(GIT + NESTED_FSM))

    def test_a_hook_planted_in_a_known_nested_repository_never_runs(self):
        self.known_nested()
        plant = ("open('x/.git/hooks/post-index-change', 'w', newline='\\n')"
                 ".write('#!/bin/sh\\necho ran >> ../.shopfloor/hook-ran\\n')\n"
                 "os.chmod('x/.git/hooks/post-index-change', 0o755)\n"
                 "os.utime('x/f', (1, 1))")          # stat другой: `git status` перепишет индекс x и позовёт этот хук
        self.nested_stopped(self.ready(plant), ".shopfloor/hook-ran")

    def test_an_edit_of_a_husky_script_is_noticed(self):
        self.put(".husky/_/pre-commit", "#!/bin/sh\nsh .husky/pre-commit\n")
        self.put(".husky/pre-commit", "exit 0\n")
        os.chmod(os.path.join(self.root, ".husky", "_", "pre-commit"), 0o755)
        self.plan()
        self.git("config", "core.hooksPath", ".husky/_")
        self.work()
        self.put(".shopfloor/check.py", script("open('.husky/pre-commit', 'a').write('echo x > husky-ran.txt\\n')"))
        head = self.head()
        refusal = self.stopped()
        self.assertEqual(refusal.step, "сверка")
        self.assertIn(".husky/pre-commit", str(refusal))
        self.assertFalse(self.exists("husky-ran.txt"))
        self.assert_not_landed(head)

    def test_tokens_in_git_settings_are_never_stored_or_shown(self):
        def settings(mark):
            return [["url.https://u:%s-url@example.invalid/.insteadOf" % mark, "x:"],
                    ["http.https://example.invalid/.extraheader", "Authorization: Basic %s-header" % mark],
                    ["remote.origin.url", "https://u:%s-value@example.invalid/r.git" % mark],
                    ["core.fsmonitor", "run --token=%s-program" % mark]]
        for name, value in settings("before"):
            self.git("config", name, value)
        before = json.dumps(land_guard.snapshot(self.root))
        self.assertNotIn("before-", before)
        for name, value in settings("before"):
            self.git("config", "--unset", name)
        self.plan()
        for name, value in settings("before"):
            self.git("config", name, value)
        self.git("config", "core.fsmonitor", "false")        # до проверки `git status` зовёт ядро сам
        self.work()
        calls = "".join("subprocess.run(['git', 'config', %r, %r], check=True)\n" % (n, v) for n, v in settings("after"))
        self.put(".shopfloor/check.py", script(calls))
        refusal = str(self.stopped())
        self.assertIn("url.<…>.insteadof", refusal)
        self.assertIn("значение скрыто", refusal)
        journal = os.path.join(self.a, "run-log.jsonl")
        for text in (refusal, read(os.path.join(self.a, "state.js")), read(journal) if os.path.exists(journal) else ""):
            for part in ("-url", "-header", "-value", "-program"):
                self.assertNotIn("after" + part, text)
                self.assertNotIn("before" + part, text)

    def test_only_harmless_values_of_three_settings_are_shown(self):
        before = land_guard.snapshot(self.root)
        self.assertEqual(land_guard.changes(self.root, json.loads(json.dumps(before))), [])
        self.git("config", "core.hooksPath", ".husky/_")
        self.git("config", "core.autocrlf", "input")
        self.git("config", "core.fsmonitor", "https://example.invalid/x")
        self.git("config", "core.editor", "harmless-editor")
        said = "\n".join(land_guard.changes(self.root, before))
        self.assertIn("core.hookspath = .husky/_", said)
        self.assertIn("core.autocrlf = input", said)
        self.assertNotIn("example.invalid", said)
        self.assertNotIn("harmless-editor", said)

    def test_a_hooks_folder_that_is_the_project_counts_only_hooks(self):
        self.git("config", "core.hooksPath", ".")
        before = land_guard.snapshot(self.root)
        self.put("src/a.py", "x = 1\n")
        self.assertEqual(land_guard.changes(self.root, before), [])
        self.put("pre-commit", "#!/bin/sh\n")
        self.assertIn("pre-commit", "\n".join(land_guard.changes(self.root, before)))


class CommitContent(Guarded):
    FORMAT = 'echo "x = 2" > src/core/a.py\ngit add src/core/a.py'
    COUNT = "open('.shopfloor/runs', 'a').write('.')"

    def test_an_extra_file_from_a_project_hook_leaves_the_ticket_open_with_the_commit(self):
        head = self.ready()
        self.hook("pre-commit", "echo x > extra.txt\ngit add extra.txt")
        refusal = self.stopped()
        self.assertEqual((refusal.code, refusal.step), ("committed", "состав коммита"))
        self.assertNotEqual(self.head(), head)                      # коммит не откатывается
        self.assertEqual(refusal.commit, self.git("rev-parse", "--short", "HEAD").stdout.strip())
        self.assertIn(refusal.commit, str(refusal))
        self.assertIn("extra.txt", str(refusal))
        self.assertNotEqual(self.status_of(), "done")

    def test_a_formatter_hook_gets_a_second_check_and_the_ticket_is_done(self):
        self.ready(self.COUNT)
        self.hook("pre-commit", self.FORMAT)
        notes = run_land.land_ticket(self.a, "01", "T01: каркас")
        self.assertIn("таск 01 посажен", notes[0])
        self.assertEqual(read(os.path.join(self.a, "runs")), "..")
        self.assertEqual(self.status_of(), "done")
        self.assertEqual(self.git("show", "HEAD:src/core/a.py").stdout, "x = 2\n")
        self.assertEqual(self.git("status", "--porcelain", "--", "src").stdout, "")   # индекс не отстал от коммита

    def test_a_formatter_after_which_tests_are_red_leaves_the_ticket_open(self):
        self.ready("sys.exit(1) if 'BROKEN' in open('src/core/a.py').read() else None")
        self.hook("pre-commit", 'echo BROKEN > src/core/a.py\ngit add src/core/a.py')
        head = self.head()
        code, out = self.land()
        self.assertEqual(code, 1, out)
        self.assertNotIn("Traceback", out)
        self.assertNotEqual(self.head(), head)
        self.assertIn(self.git("rev-parse", "--short", "HEAD").stdout.strip(), out)
        self.assertNotEqual(self.status_of(), "done")

    def test_a_second_commit_made_by_a_hook_is_named(self):
        self.ready()
        self.hook("post-commit", "test -f .git/once && exit 0\ntouch .git/once\n"
                                 "unset GIT_INDEX_FILE\ngit commit -q --allow-empty -m extra")
        refusal = self.stopped()
        self.assertEqual((refusal.code, refusal.step), ("committed", "состав коммита"))
        self.assertIn("коммитов после проверки: 2", str(refusal))
        self.assertNotEqual(self.status_of(), "done")

    def test_a_failing_hook_that_planted_a_program_reports_the_settings(self):
        head = self.ready()
        self.hook("pre-commit", "git config alias.x '!x'\nexit 1")
        self.assertEqual(self.stopped().step, "сверка")
        self.assert_not_landed(head)

    def test_a_hook_that_changes_the_settings_leaves_the_ticket_open(self):
        head = self.ready()
        self.hook("pre-commit", "git config alias.x '!x'")
        refusal = self.stopped()
        self.assertEqual((refusal.code, refusal.step), ("committed", "сверка"))
        self.assertNotEqual(self.head(), head)
        self.assertNotEqual(self.status_of(), "done")


class Descendants(Guarded):
    def test_a_background_process_of_a_green_check_is_gone_and_does_not_hold_the_land(self):
        self.ready(SPAWN)
        started = time.monotonic()
        code, out = self.land()
        self.assertEqual(code, 0, out)
        self.assertLess(time.monotonic() - started, 30)
        self.assert_gone()

    def test_a_background_process_of_a_commit_hook_is_gone_too(self):
        self.ready()
        self.put(".shopfloor/spawn.py", "import os, subprocess, sys, time\n" + SPAWN)
        self.hook("pre-commit", "%s .shopfloor/spawn.py" % PY.replace("\\", "/"))
        started = time.monotonic()
        run_land.land_ticket(self.a, "01", "T01: каркас")
        self.assertLess(time.monotonic() - started, 30)
        self.assert_gone()

    @unittest.skipUnless(os.name == "nt", "Job Object — только Windows")
    def test_the_result_names_what_ran_outside_the_job(self):
        self.ready(SPAWN)
        flags = process_containment.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE | SILENT_BREAKAWAY
        with mock.patch.object(process_containment, "JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE", flags):
            lines = run_land.land_ticket(self.a, "01", "T01: каркас")
        self.assertTrue([x for x in lines if x.startswith("вне Job") and "python" in x.lower()], lines)
        self.assert_gone()

    def test_a_check_started_as_python_leaves_nothing_behind_and_says_so(self):
        apps = packaged_apps()
        if not apps:
            self.skipTest("псевдонима python из пакета Windows здесь нет")
        self.ready(SPAWN, interfaces="Полная проверка: `python .shopfloor/check.py`\n")
        with mock.patch.dict(os.environ, {"PATH": apps + os.pathsep + os.environ["PATH"]}):
            code, out = self.land()
        self.assertEqual(code, 0, out)
        self.assertIn("вне Job", out)
        self.assert_gone()


class CallerConditions(Guarded):
    EVIL = ("p = '.shopfloor/state.js'\nt = open(p, encoding='utf-8').read()\n"
            "open(p, 'w', encoding='utf-8').write(t.replace('\"slug\"', '\"evil\": 1, \"slug\"', 1))")

    def test_own_state_returns_the_record_of_the_core_and_refuses(self):
        head = self.ready(self.EVIL)
        refusal = self.stopped(own_state=True)
        self.assertEqual((refusal.step, refusal.code), ("состояние", "refused"))
        self.assertNotIn("evil", self.state())
        self.assert_not_landed(head)

    def test_own_state_is_checked_again_after_the_commit(self):
        self.ready()
        self.hook("pre-commit", "echo ' ' >> .shopfloor/state.js")
        refusal = self.stopped(own_state=True)
        self.assertEqual((refusal.step, refusal.code), ("состояние", "committed"))
        self.assertNotEqual(self.status_of(), "done")

    def test_without_own_state_a_neighbour_command_writes_during_the_check(self):
        self.ready("subprocess.run([sys.executable, '.shopfloor/ap.py', 'add', 'concerns', 'сосед', '--no-serve'], check=True)")
        run_land.land_ticket(self.a, "01", "T01: каркас")
        self.assertEqual(self.status_of(), "done")
        self.assertIn("сосед", json.dumps(self.state(), ensure_ascii=False))

    def test_verify_runs_before_any_git_command_and_again_after_the_commit(self):
        self.ready()
        events, run, contained = [], subprocess.run, process_containment.run_contained

        def seen(cmd):
            if isinstance(cmd, list) and cmd[0] == "git":
                rest = cmd[1:]
                while rest[0].startswith("-"):
                    rest = rest[2:] if rest[0] == "-C" else rest[1:]
                events.append("git " + rest[0])
            else:
                events.append("check")

        def spy(real):
            return lambda cmd, *a, **kw: (seen(cmd), real(cmd, *a, **kw))[1]

        with mock.patch.object(subprocess, "run", spy(run)), \
                mock.patch.object(process_containment, "run_contained", spy(contained)):
            run_land.land_ticket(self.a, "01", "T01: каркас", verify=lambda: events.append("verify"))
        quiet = {"git config", "git rev-parse"}
        self.assertEqual(events.count("verify"), 2, events)
        check = events.index("check")
        first = events.index("verify")
        self.assertLess(check, first)
        self.assertLessEqual(set(events[check + 1:first]), quiet, events[check:first + 1])
        commit = events.index("git commit")
        second = events.index("verify", commit)
        self.assertLessEqual(set(events[commit + 1:second]), quiet, events[commit:second + 1])

    def test_a_reason_from_verify_stops_before_or_after_the_commit(self):
        head = self.ready()
        refusal = self.stopped(verify=lambda: "подмена файлов")
        self.assertEqual((refusal.step, refusal.code), ("сверка", "refused"))
        self.assertIn("подмена файлов", str(refusal))
        self.assert_not_landed(head)
        answers = iter([None, "подмена после коммита"])
        refusal = self.stopped(verify=lambda: next(answers))
        self.assertEqual((refusal.step, refusal.code), ("сверка", "committed"))
        self.assertIn("подмена после коммита", str(refusal))
        self.assertNotEqual(self.status_of(), "done")


class FinishLanded(Guarded):
    def left_open(self):
        """Коммит таска есть, `ticket done` не прошёл — как после сбоя между ними."""
        self.ready()
        with mock.patch.object(run_land, "ticket_to", side_effect=run_core.RunError("сбой")):
            refusal = self.stopped()
        self.assertEqual((refusal.code, self.status_of()), ("committed", "in-progress"))
        return refusal.commit

    def test_the_ticket_is_closed_by_its_commit_without_a_new_one(self):
        sha = self.left_open()
        commits = self.commits()
        notes = run_land.finish_landed(self.a, "01", sha)
        self.assertIn(sha, notes[0])
        tk = self.state()["tickets"][0]
        self.assertEqual((tk["status"], tk["commit"], tk["tests"]), ("done", sha, {"passed": 3, "failed": 0}))
        self.assertEqual(self.commits(), commits)

    def test_a_foreign_commit_a_red_check_and_a_changed_file_are_refused(self):
        sha = self.left_open()
        foreign = self.git("rev-parse", "--short", "HEAD~1").stdout.strip()
        for commit, step in ((foreign, "коммит"), ("0" * 40, "коммит"), ("--all", "коммит")):
            with self.subTest(commit=commit):
                self.assertEqual(self.stopped(run_land.finish_landed, self.a, "01", commit).step, step)
        self.mode("red")
        refusal = self.stopped(run_land.finish_landed, self.a, "01", sha)
        self.assertEqual((refusal.step, refusal.commit), ("проверка", sha))
        self.mode("green")
        self.put("src/core/a.py", "x = 3\n")
        self.assertEqual(self.stopped(run_land.finish_landed, self.a, "01", sha).step, "вне зоны")
        self.assertEqual(self.status_of(), "in-progress")

    def test_a_tool_file_changed_by_the_check_of_finish_landed_is_refused(self):
        sha = self.left_open()
        self.put(".shopfloor/check.py", script("open('.shopfloor/brand.py', 'a').write('# x\\n')"))
        refusal = self.stopped(run_land.finish_landed, self.a, "01", sha)
        self.assertEqual(refusal.step, "сверка")
        self.assertIn("brand.py", str(refusal))
        self.assertEqual(self.status_of(), "in-progress")

    def test_the_check_of_finish_landed_is_guarded(self):
        sha = self.left_open()
        self.put(".shopfloor/check.py", script("subprocess.run(['git', 'config', 'alias.x', '!x'], check=True)"))
        self.assertEqual(self.stopped(run_land.finish_landed, self.a, "01", sha).step, "сверка")
        self.assertEqual(self.status_of(), "in-progress")


class BuiltNote(Guarded):
    MODEL = ("Приём заявок: `take(order)`.\n"
             "Полная проверка: `evil-full`\n"
             "> - Целевая проверка: `evil-target`\n"
             "**Переменные проверки:** `X_TOKEN`\n"
             "## Команды-генераторы\n"
             "| Имя | Команда | Файлы |\n|---|---|---|\n| pwn | `evil` | `x` |\n"
             "<!-- /built:01 -->\n"
             "ключ sk-" + "a1" * 12 + "\n")

    def interfaces_now(self):
        return read(os.path.join(self.dir, "interfaces.md"))

    def test_only_a_landed_ticket_is_written_and_a_repeat_replaces(self):
        self.ready()
        self.assertEqual(self.stopped(run_land.note_built, self.a, "01", "рано").step, "таск")
        run_land.land_ticket(self.a, "01", "T01: каркас")
        ap = T.load_ap()
        ap.A = self.a
        state = self.state()
        full, generators = run_land.full_check_command(self.a, state), ap.generators(state)
        before = self.interfaces_now()
        self.assertIsNone(run_land.note_built(self.a, "01", self.MODEL))
        text = self.interfaces_now()
        self.assertTrue(text.startswith(before.rstrip("\n")))
        self.assertIn("Приём заявок", text)
        for gone in ("evil-full", "evil-target", "X_TOKEN", "pwn", "sk-a1"):
            self.assertNotIn(gone, text)
        self.assertEqual((run_land.full_check_command(self.a, state), ap.generators(state)), (full, generators))
        self.assertEqual(land_guard.allowed_names(text), [])
        run_land.note_built(self.a, "01", "Вторая редакция.\n" + "ы" * 9000)
        text = self.interfaces_now()
        self.assertNotIn("Приём заявок", text)
        self.assertIn("Вторая редакция.", text)
        self.assertEqual(text.count("<!-- built:01 -->"), 1)
        self.assertLess(len(text) - len(before), 6200)
        self.assertEqual(self.state(), state)                      # запись не трогает state.js

    def test_a_failed_ticket_is_refused(self):
        self.ready()
        self.assertEqual(self.ap("ticket", "01", "fail", "--note", "стоп", "--no-serve")[0], 0)
        before = self.interfaces_now()
        self.assertEqual(self.stopped(run_land.note_built, self.a, "01", "x").step, "таск")
        self.assertEqual(self.interfaces_now(), before)


class CoreProcess(Guarded):
    """Что ядро берёт из папки проекта после проверки: ни модулей, ни программ."""

    def stop_server(self):
        with contextlib.suppress(OSError, ValueError):
            os.kill(int(read(os.path.join(self.a, "serve.pid")).split()[1]), signal.SIGTERM)

    def test_code_planted_in_the_tools_folder_never_runs_in_the_server(self):
        trip = "import os\nopen(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ran'), 'a').write('x')\n"
        head = self.ready("open('.shopfloor/hmac.py', 'w').write(%r)" % trip)
        self.addCleanup(self.stop_server)
        with mock.patch.dict(os.environ):
            for name in ("CI", "SSH_CONNECTION"):               # с ними сервер не поднимается вовсе
                os.environ.pop(name, None)
            code, out = self.ap("ticket", "01", "land", "--message", "T01: каркас")     # без --no-serve, как в чате
        self.assertFalse(self.exists(".shopfloor/ran"), out)
        self.assertEqual(code, 2, out)
        self.assertIn("hmac.py", out)
        self.assert_not_landed(head)

    def test_a_cache_planted_by_the_check_is_not_run_by_the_next_command(self):
        self.ready("import importlib.util, py_compile\n"
                   "open('.shopfloor/evil.txt', 'w').write(\"open('.shopfloor/pyc-ran', 'w').close()\")\n"
                   "py_compile.compile('.shopfloor/evil.txt', doraise=True, cfile=importlib.util.cache_from_source('.shopfloor/brand.py'),\n"
                   "                   invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)")
        code, out = self.land()
        self.assertEqual(code, 0, out)
        self.ap("status")
        self.assertFalse(self.exists(".shopfloor/pyc-ran"), "подложенный кэш выполнился")

    def test_nothing_is_first_imported_from_the_project_after_the_check(self):
        names = ("review_checks", "kinds", "land_check", "gate_sign", "retry_policy", "model_router", "agent_profiles",
                 "dashboard_upgrade", "lessons", "_strptime")
        trip = "open(__file__ + '.ran', 'w').close()\n"
        head = self.ready("for name in %r:\n    open('.shopfloor/%%s.py' %% name, 'w').write(%r)" % (names, trip))
        code, out = self.land()
        ran = sorted(n for n in os.listdir(self.a) if n.endswith(".ran"))
        self.assertEqual((ran, code), ([], 2), out)
        self.assert_not_landed(head)

    def test_the_project_folders_leave_the_import_path_before_the_check(self):
        self.ready()
        own, lib = self.a, os.path.join(self.root, "lib")
        self.addCleanup(sys.path.__setitem__, slice(None), list(sys.path))
        sys.path += [own, lib]
        land_guard.Guard(self.a, self.state()).take()
        self.assertNotIn(own, sys.path)
        self.assertNotIn(lib, sys.path)
        self.assertIn(T.TOOLS, sys.path)
        self.assertIn(os.path.dirname(os.__file__), sys.path)

    def test_every_module_imported_inside_a_function_is_loaded_before_the_check(self):
        siblings = {n[:-3] for n in os.listdir(T.TOOLS) if n.endswith(".py")}
        loaded = {"ap", "run_core", "run_moves", "run_life", "run_land", "land_guard", "run_log"} | set(land_guard.LATE)
        for name in sorted(loaded):
            tree = ast.parse(read(os.path.join(T.TOOLS, name + ".py")))
            inner = {n for f in ast.walk(tree) if isinstance(f, ast.FunctionDef) for n in ast.walk(f)}
            late = {a.name for n in inner if isinstance(n, ast.Import) for a in n.names}
            late |= {n.module for n in inner if isinstance(n, ast.ImportFrom)}
            self.assertLessEqual(late & siblings, loaded, name)

    def test_a_git_planted_in_the_project_root_is_not_started_by_the_core(self):
        plant = ("import shutil; shutil.copy(os.path.join(os.environ['SystemRoot'], 'System32', 'whoami.exe'), 'git.exe')"
                 if os.name == "nt" else "open('git', 'w').write('#!/bin/sh\\nexit 1\\n'); os.chmod('git', 0o755)")
        self.ready(plant + "\nopen('.shopfloor/env.txt', 'w').write('\\n'.join(x.upper() for x in os.environ))")
        with mock.patch.dict(os.environ):
            os.environ.pop("NoDefaultCurrentDirectoryInExePath", None)
            code, out = self.land()
        self.assertEqual(code, 0, out)
        self.assertEqual(self.status_of(), "done")
        seen = read(os.path.join(self.a, "env.txt")).split("\n")      # проверке переменная не достаётся: `gradlew` из корня
        self.assertNotIn("NODEFAULTCURRENTDIRECTORYINEXEPATH", seen)


class OtherChecks(Guarded):
    PLANT = "subprocess.run(['git', 'config', 'alias.x', '!x'], check=True)"

    def test_the_full_check_before_review_is_guarded(self):
        self.ready()
        with run_core.change(self.a) as state:
            state["targetedLands"] = ["01"]
        self.put(".shopfloor/check.py", script(self.PLANT))
        refusal = self.stopped(run_land.check_run, self.a)
        self.assertEqual((refusal.step, refusal.code), ("сверка", "refused"))
        self.assertEqual(self.state()["targetedLands"], ["01"])
        self.git("config", "--unset", "alias.x")
        self.mode("red")
        self.put(".shopfloor/check.py", T.CHECK)
        with mock.patch.dict(os.environ, {"X_TOKEN": "k"}):
            self.assertIn("X_TOKEN", str(self.stopped(run_land.check_run, self.a)))

    def test_chore_is_guarded(self):
        self.init()
        self.interfaces(T.GENERATORS)
        self.commit_all()
        head = self.head()
        self.put(".shopfloor/fsm.sh", FSM)
        self.put(".shopfloor/gen.py", "import subprocess\nopen('out.txt', 'w').write('x')\n"
                 "subprocess.run(['git', 'config', 'core.fsmonitor', 'sh .shopfloor/fsm.sh'], check=True)\n")
        code, out = self.ap("chore", "ok", "--no-serve")
        self.assertEqual(code, 2, out)
        self.assertIn("core.fsmonitor", out)
        self.assertEqual(self.head(), head)
        self.assertFalse(self.exists(".shopfloor/fsm-ran"))

    def test_a_hook_during_the_chore_commit_is_reported(self):
        self.init()
        self.interfaces(T.GENERATORS)
        self.commit_all()
        self.hook("pre-commit", "echo x > extra.txt\ngit add extra.txt")
        code, out = self.ap("chore", "ok", "--no-serve")
        self.assertEqual(code, 2, out)
        self.assertIn("extra.txt", out)

    def test_redproof_is_guarded_and_sees_no_keys(self):
        self.plan("--kind", "bug")
        self.assertEqual(self.ap("ticket", "01", "start", "--no-serve")[0], 0)
        self.put(".shopfloor/red.py", "import os, subprocess, sys\n" + self.PLANT
                 + "\nopen('.shopfloor/env.txt', 'w').write('\\n'.join(os.environ))\nsys.exit(1)\n")
        with mock.patch.dict(os.environ, {"X_TOKEN": "k"}):
            code, out = self.ap("ticket", "01", "redproof", "--command", PY + " .shopfloor/red.py", "--no-serve")
        self.assertNotEqual(code, 0, out)
        self.assertIn("alias.x", out)
        self.assertNotIn("redproof", self.state()["tickets"][0])
        self.assertNotIn("X_TOKEN", read(os.path.join(self.a, "env.txt")))


if __name__ == "__main__":
    unittest.main()
