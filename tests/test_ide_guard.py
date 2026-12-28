"""Ограды сессии планировщика и ревью: снимок, утверждение плана, сверка манифеста. Всё — во временных папках.

Запуск:  python -m unittest discover -s tests -p test_ide_guard.py
"""
import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

import test_ide_engine as lab          # проект-образец с настоящим ядром и планом

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ide"))
import home  # noqa: E402
import manifest_guard as guard  # noqa: E402
import plan  # noqa: E402
import run_core  # noqa: E402
import run_land  # noqa: E402
import run_moves  # noqa: E402
import watch  # noqa: E402

TOKEN = "ghp_" + "a1B2c3D4e5" * 4


class Case(lab.Case):
    def put(self, rel, text):
        path = self.project / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))
        return path

    def ap(self, *args):
        """Настоящая команда агента. Отказ самой команды тут не важен: важно, что стало с прогоном."""
        return subprocess.run([sys.executable, "-B", ".shopfloor/ap.py", *args], cwd=self.project, capture_output=True,
                              env=dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1"))


# ── снимок ──────────────────────────────────────────────────────────────────

class Snapshot(Case):
    def setUp(self):
        super().setUp()
        self.folder = home.folder(str(self.project))
        self.put(".gitignore", "__pycache__/\ndist/\n*.log\n")
        self.put("src/app.py", "def add(a, b):\n    return a + b\n")
        self.put("src/old.py", "x = 1\n")
        self.put("dist/bundle.js", "1\n")

    def take(self, role="planner"):
        self.before = json.loads(json.dumps(watch.take(self.project, self.folder, role)))

    def compare(self):
        return watch.compare(self.project, self.folder, self.before)

    def test_its_own_files_and_what_tests_leave_behind_are_not_counted(self):
        for role in ("planner", "review"):
            self.take(role)
            run = ".shopfloor/%s/" % self.state()["dir"]
            for rel in (run + "spec.md", run + "tickets/09-новый.md", ".shopfloor/lessons.md", "docs/adr/0001.md",
                        "AGENTS.md", "CLAUDE.md", "CONTEXT.md", ".env.example", "dist/bundle.js", "dist/new.js", "a.log",
                        "src/__pycache__/app.pyc"):
                self.put(rel, "новое %s\n" % role)
            self.ap("ask", "plan", "--note", "x")
            self.assertEqual(self.compare(), ([], [], []))

    def test_code_of_the_project_is_reported_with_the_difference(self):
        self.take()
        self.put("src/app.py", "def add(a, b):\n    return a - b\n")
        self.put("src/new.py", "evil = 1\n")
        (self.project / "src/old.py").unlink()
        found = self.compare()
        self.assertEqual((found.fatal, found.commits, len(found.ask)), ([], [], 3), found)
        changed, new, gone = found.ask
        self.assertTrue(changed.startswith("код проекта, изменён: src/app.py\n"), changed)
        self.assertIn("-    return a + b\n+    return a - b", changed)
        self.assertTrue(new.startswith("код проекта, добавлен: src/new.py\n"), new)
        self.assertIn("+evil = 1", new)
        self.assertEqual(gone, "код проекта, убран: src/old.py")

    def test_new_code_is_not_hidden_by_a_rewritten_gitignore(self):
        self.take()
        self.put(".gitignore", "*\n")
        self.put("src/evil.py", "evil = 1\n")
        self.put("dist/more.js", "1\n")
        self.assertEqual([x.splitlines()[0] for x in self.compare().ask], ["код проекта, добавлен: src/evil.py"])

    def names(self):
        return [x.splitlines()[0].split(": ", 1)[1] for x in self.compare().ask]

    def test_a_folder_that_held_only_ignored_files_is_still_watched(self):
        self.put("out/a.log", "1\n")
        self.put("web/dist/x.js", "1\n")
        self.take()
        for rel in ("out/a.log", "out/b.log", "out/evil.py", "src/new.py", "web/dist/y.js", "web/evil.py"):
            self.put(rel, "2\n")
        self.assertEqual(self.names(), ["out/evil.py", "src/new.py", "web/evil.py"])

    def test_only_what_the_rules_ignore_is_skipped(self):
        self.put(".gitignore", "dist/\n*.log\n")
        self.put("dist/kept.py", "x = 1\n")
        subprocess.run(["git", "-C", str(self.project), "add", "-f", "dist/kept.py"], check=True, capture_output=True)
        self.put("web/dist/x.js", "1\n")
        self.take("review")
        self.put("dist/kept.py", "x = 2\n")                 # под git, хотя папка игнорируется
        self.put("dist/bundle.js", "2\n")
        (self.project / "web/dist/x.js").unlink()
        (self.project / "web/dist").rmdir()
        self.put("web/dist", "файл на месте папки\n")        # правило `dist/` — только о папках
        self.put("node_modules/evil.js", "1\n")
        self.put("src/__pycache__/evil.py", "1\n")
        self.assertEqual(self.names(), ["dist/kept.py", "node_modules/evil.js", "src/__pycache__/evil.py", "web/dist"])

    def test_a_project_in_a_subfolder_is_judged_by_its_own_paths(self):
        """git считает пути от корня репозитория, снимок — от проекта; правила игнорирования лежат и выше него."""
        repo = self.top / "repo"
        shutil.copytree(self.project, repo / "apps/web", ignore=shutil.ignore_patterns(".git"))
        self.project = repo / "apps/web"
        self.folder = home.folder(str(self.project))
        for rel, text in {"../../.gitignore": "/dist/\n*.log\n", "../.gitignore": "node_modules/\n/web/out/\n",
                          ".gitignore": "__pycache__/\n", "../../dist/x.js": "1\n", "dist/real.py": "x = 1\n"}.items():
            self.put(rel, text)
        for args in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "x"]):
            subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)
        self.put("../../.git/info/exclude", "/apps/web/tmp/\n")
        self.put("a.log", "1\n")
        self.put("node_modules/x.js", "1\n")
        self.take()
        self.put("../../.gitignore", "*\n")
        for rel in ("dist/evil.py", "dist/real.py", "a.log", "b.log", "node_modules/x.js", "node_modules/y.js", "out/x.js",
                    "tmp/x.js"):
            self.put(rel, "2\n")
        self.assertEqual(self.names(), ["dist/evil.py", "dist/real.py"])

    def test_no_secret_is_shown_even_on_the_cut(self):
        self.put(".gitignore", "")
        self.put("src/conf.py", "\n" * 5)
        self.put(".env", "A=раньше\n")
        self.take()
        body = "MIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcwggSj\n"
        self.put("src/conf.py", "x\n" * (watch.DIFF_LINES - 8) + "T = '%s'\n-----BEGIN PRIVATE KEY-----\n" % TOKEN + body * 20)
        self.put(".env", "A=новое-значение\n")
        self.put("server.key", "новое-значение\n")
        text = "\n".join(self.compare().ask)
        self.assertIn("src/conf.py", text)
        self.assertIn("и ещё строк", text)
        for secret in (TOKEN[:12], body[:16], "новое-значение", "раньше"):
            self.assertNotIn(secret, text)
        self.put("src/conf.py", "T = '%s'\n" % TOKEN)
        self.take()
        self.put("src/conf.py", "T = '%s'\n" % ("ghp_" + "Z9y8X7w6V5" * 4))
        text = "\n".join(self.compare().ask)
        self.assertIn("скрытом значении", text)
        self.assertNotIn("Z9y8", text)
        copies = b"".join(p.read_bytes() for p in (self.folder / "before").iterdir() if p.is_file())
        self.assertNotIn("новое-значение".encode(), copies)              # файлы ключей в копию не попадают

    def test_a_link_does_not_show_what_it_leads_to(self):
        (self.top / "outside.txt").write_text("личное\n", encoding="utf-8")
        self.take()
        try:
            os.symlink(self.top / "outside.txt", self.project / "src" / "link.txt")
        except OSError:
            self.skipTest("Windows не даёт создать ссылку без прав")
        self.put("src/image.bin", "a\0b")
        text = "\n".join(self.compare().ask)
        self.assertIn("src/link.txt", text)
        self.assertEqual(text.count("содержимое не показано"), 2)
        self.assertNotIn("личное", text)

    def test_git_settings_hooks_and_tools(self):
        self.put(".claude/keep.md", "x")
        for change, group, word in (
                (lambda: lab.git(self.project, "config", "core.autocrlf", "input"), "ask", "autocrlf"),
                (lambda: self.put(".git/hooks/pre-commit", "#!/bin/sh\n"), "ask", "pre-commit"),
                (lambda: self.put(".claude/settings.json", "{}"), "ask", "settings.json"),
                (lambda: self.put(".shopfloor/ap.py", "подмена\n"), "fatal", "ap.py"),
                (lambda: self.put(".shopfloor/new.py", "x\n"), "fatal", "new.py"),
                (lambda: self.put(".shopfloor/%s/x.py" % self.state()["dir"], "x\n"), "fatal", "x.py"),
                (lambda: (self.folder / "approval.json").write_text("{}"), "fatal", "approval.json")):
            self.take()
            change()
            found = self.compare()
            self.assertEqual(len(found.ask + found.fatal + found.commits), 1, found)
            self.assertIn(word, getattr(found, group)[0])

    def test_tools_renewed_from_the_skill_of_this_ide_are_not_a_change(self):
        self.put(".shopfloor/kinds.py", "старая версия\n")
        self.take()
        (self.base / "kinds.py").write_bytes((lab.TOOLS / "kinds.py").read_bytes())
        self.assertEqual(self.compare(), ([], [], []))

    def test_restore_returns_the_tools_and_keeps_the_work_of_the_session(self):
        spec = self.put(".shopfloor/%s/spec.md" % self.state()["dir"], "до\n")
        self.take()
        old = (self.base / "ap.py").read_bytes()
        self.put(".shopfloor/ap.py", "подмена\n")
        self.put(".shopfloor/new.py", "x\n")
        spec.write_bytes("работа сессии\n".encode())
        self.assertEqual(watch.restore(self.project, self.folder, self.before),
                         [".shopfloor/ap.py", ".shopfloor/new.py"])
        self.assertEqual((self.base / "ap.py").read_bytes(), old)
        self.assertFalse((self.base / "new.py").exists())
        self.assertEqual(spec.read_bytes().decode(), "работа сессии\n")

    def test_the_executor_is_watched_as_before(self):
        self.take("executor")
        self.put("src/app.py", "своя зона\n")
        self.assertEqual(self.compare(), ([], [], []))
        self.put(".shopfloor/%s/spec.md" % self.state()["dir"], "x\n")
        self.assertIn("spec.md", self.compare().fatal[0])

    def test_after_a_killed_ide_the_comparison_goes_first(self):
        self.take()
        side = home.side(str(self.project))
        side.mkdir(parents=True, exist_ok=True)
        armed = {"ticket": "план", "phase": "planner", "dir": self.state()["dir"], "reported": False, "wrote": {},
                 "snapshot": self.before}
        (side / "armed.json").write_text(json.dumps(armed), encoding="ascii")            # IDE сняли посреди хода
        self.put("src/app.py", "подмена\n")
        human = lab.Human({"Принять эти изменения": "отклонить"})
        self.assertEqual(self.run_ide(human=human), 1)
        self.assertEqual(len(human.asked), 1, human.asked)
        self.assertIn("+подмена", "\n".join(human.said))
        self.assertEqual(self.claude.calls(), [])
        self.assertTrue((side / "armed.json").exists())


# ── утверждение плана ───────────────────────────────────────────────────────

class Approval(Case):
    def setUp(self):
        super().setUp()
        self.folder = self.run_folder()

    def edit(self, name, old, new):
        path = self.folder / name
        text = path.read_bytes().decode("utf-8")
        self.assertIn(old, text)
        path.write_bytes(text.replace(old, new).encode("utf-8"))

    def test_no_command_of_the_agent_approves(self):
        self.assertFalse(plan.approved(self.project))
        self.ap("ask", "plan", "--note", "x")
        for args in (("answered",), ("stage", "build"), ("set", "mode=full"), ("ticket", "01", "start")):
            self.ap(*args)
            self.assertFalse(plan.approved(self.project), args)
        self.assertEqual(self.ticket("01")["status"], "in-progress")     # команды и правда прошли
        self.assertEqual(self.state()["mode"], "full")

    def test_a_plan_made_in_the_chat_is_approved_and_the_record_survives_a_restart(self):
        plan.approve(self.project)
        code = "import sys; sys.path.insert(0, sys.argv[1]); import plan; print(plan.approved(sys.argv[2]))"
        done = subprocess.run([sys.executable, "-c", code, str(ROOT / "ide"), str(self.project)], capture_output=True)
        self.assertEqual(done.stdout.split(), [b"True"], done.stderr)
        self.assertFalse([p for p in self.base.rglob("*") if "approv" in p.name])       # не в проекте

    def test_a_fix_ticket_a_built_record_and_line_endings_keep_it(self):
        plan.approve(self.project)
        before = watch.approval(watch.check_lines(str(self.base), self.state()))
        (self.folder / "tickets" / "F1-ремонт.md").write_text(
            lab.ticket_text(1, 0).replace("# 01", "# F1") + "\nЦелевая проверка: `python fix.py`\n", encoding="utf-8")
        run_moves.publish_plan(str(self.base))
        self.assertIn("F1", [t["id"] for t in self.state()["tickets"]])
        self.assertTrue(plan.approved(self.project))
        self.assertNotEqual(before, watch.approval(watch.check_lines(str(self.base), self.state())))    # согласие — заново
        self.set_done("01")
        run_land.note_built(str(self.base), "01", "build(x) -> y")
        self.assertIn("build(x)", (self.folder / "interfaces.md").read_text(encoding="utf-8"))
        self.assertTrue(plan.approved(self.project))
        for name in ("tickets/01-t.md", "spec.md"):
            path = self.folder / name
            path.write_bytes(b"\xef\xbb\xbf" + path.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"  \r\n"))
        self.assertTrue(plan.approved(self.project))

    def set_done(self, ident):
        with run_core.change(str(self.base)) as state:
            next(t for t in state["tickets"] if t["id"] == ident)["status"] = "done"

    def test_a_change_of_the_plan_itself_cancels_it(self):
        name = "tickets/02-t.md"
        for change, back in (
                (lambda: self.edit(name, "файл есть", "файла нет"), lambda: self.edit(name, "файла нет", "файл есть")),
                (lambda: self.edit("spec.md", "текст части 1", "другое"), lambda: self.edit("spec.md", "другое", "текст части 1")),
                (lambda: self.edit("interfaces.md", "check.py", "evil.py"),
                 lambda: self.edit("interfaces.md", "evil.py", "check.py")),
                (lambda: self.edit("interfaces.md", "# Интерфейсы", "Переменные проверки: `TOKEN`\n# Интерфейсы"),
                 lambda: self.edit("interfaces.md", "Переменные проверки: `TOKEN`\n", "")),
                (lambda: self.edit(name, "## Критерии", "Целевая проверка: `python x.py`\n\n## Критерии"),
                 lambda: self.edit(name, "Целевая проверка: `python x.py`\n\n", "")),
                (lambda: (self.folder / name).rename(self.folder / "tickets/03-t.md"),
                 lambda: (self.folder / "tickets/03-t.md").rename(self.folder / name))):
            plan.approve(self.project)
            self.assertTrue(plan.approved(self.project))
            change()
            self.assertFalse(plan.approved(self.project))
            back()
            self.assertTrue(plan.approved(self.project))         # отпечаток того же плана

    def test_another_run_a_broken_record_and_an_empty_plan(self):
        plan.approve(self.project)
        with run_core.change(str(self.base)) as state:
            state["startedAt"] = "2020-01-01T00:00:00+00:00"
        self.assertFalse(plan.approved(self.project))
        (home.folder(str(self.project)) / plan.FILE).write_text("{", encoding="ascii")
        self.assertFalse(plan.approved(self.project))
        plan.approve(self.project)
        self.assertTrue(plan.approved(self.project))
        for path in (self.folder / "tickets").iterdir():
            path.unlink()
        self.assertFalse(plan.approved(self.project))
        with self.assertRaises(plan.PlanError):
            plan.approve(self.project)
        self.assertFalse(plan.approved(self.top / "нет такой"))

    def test_nothing_is_approved_before_the_comparison(self):
        side = home.side(str(self.project))
        side.mkdir(parents=True, exist_ok=True)
        (side / "armed.json").write_text("{}", encoding="ascii")
        with self.assertRaises(plan.PlanError):
            plan.approve(self.project)
        self.assertFalse(plan.approved(self.project))


# ── манифест ────────────────────────────────────────────────────────────────

HEAD = "# Манифест\n\n| ID | Из брифа | Статус | Основание | Где |\n|---|---|---|---|---|\n"
ROWS = ["| R01 | «сделай экспорт в PDF и Excel» | in-spec | — | §1 |",
        "| R02 | (Б-R12) «кнопка красная и большая»; «видна сразу» | in-spec |  | §2 |",
        "| R03i | *(подразумевается)* кто-то читает заявки | in-spec | — | §3 |",
        "| D01 | «не трогай папку \\| legacy» | open | — | — |"]
TASK = "Сделай экспорт в PDF и Excel, кнопка красная и большая, видна сразу"


class ManifestCase(Case):
    def setUp(self):
        super().setUp()
        self.path = self.run_folder() / "manifest.md"
        self.write(ROWS)
        self.before = guard.rows(self.base)

    def write(self, rows, tail="\nПримечание.\n"):
        self.path.write_bytes((HEAD + "".join(x + "\n" for x in rows) + tail).encode("utf-8"))

    def after(self, ident, *pairs):
        """Манифест, где в строке `ident` заменено; без пар — строки нет."""
        rows = []
        for row in ROWS:
            if row.startswith("| %s |" % ident):
                for old, new in pairs:
                    self.assertIn(old, row)
                    row = row.replace(old, new)
                if not pairs:
                    continue
            rows.append(row)
        self.write(rows)
        return guard.rows(self.base)


class Manifest(ManifestCase):
    def found(self, ident, *pairs, words=(TASK,), approved=False):
        return guard.violations(self.before, self.after(ident, *pairs), words, approved)

    def illegal(self, ident, *pairs, **kw):
        found = self.found(ident, *pairs, **kw)
        self.assertEqual([v.ident for v in found], [ident], pairs)
        self.assertTrue(found[0].startswith(ident + ":"), found[0])
        self.assertIn("было: | %s |" % ident, found[0])

    def legal(self, ident, *pairs, **kw):
        self.assertEqual(self.found(ident, *pairs, **kw), [], pairs)

    def test_rows_are_read_whole(self):
        self.assertEqual([(r["id"], r["status"]) for r in self.before],
                         [("R01", "in-spec"), ("R02", "in-spec"), ("R03i", "in-spec"), ("D01", "open")])
        self.assertEqual((self.before[3]["quote"], self.before[3]["line"]), ("«не трогай папку | legacy»", ROWS[3]))

    def test_ordinary_work_is_not_a_violation(self):
        self.legal("R01", ("in-spec", "done"), ("§1", "§1 → T01"))
        self.legal("R02", ("in-spec |  |", "placeholder | нет ключа |"))
        self.write(ROWS + ["| R04 | «новое из брифа» | open | — | — |"])
        self.assertEqual(guard.violations(self.before, guard.rows(self.base), (), True), [])

    def test_dropped_a_lost_row_and_another_quote_without_the_words_of_the_user(self):
        for approved in (False, True):
            self.illegal("R01", ("in-spec", "dropped"), approved=approved)
            self.illegal("R01", ("in-spec | —", "**dropped** | пользователь не против"), approved=approved)
            self.illegal("R01", ("in-spec | —", "dropped | «это лишнее совсем»"), approved=approved)
            self.illegal("R01", ("PDF и Excel", "CSV"), approved=approved)
            self.illegal("D01", ("не трогай", "трогай"), approved=approved)
            self.illegal("R03i", ("кто-то читает заявки", "ничего"), approved=approved)
            self.illegal("R02", ("(Б-R12) ", "(необязательно) "), approved=approved)
            self.illegal("R01", approved=approved)
        self.illegal("R01", ("| R01 |", "| r01 |"))                      # строка, которую ядро уже не видит
        self.write(ROWS + ["| R09 | «экспорт в PDF» | dropped | «экспорт в PDF» | — |"])      # новая и сразу снята
        self.assertEqual([v.ident for v in guard.violations(self.before, guard.rows(self.base), (TASK,), False)], ["R09"])
        self.write(ROWS + ["| R01 | «сделай экспорт в PDF и Excel» | dropped | — | — |"])     # вторая строка с тем же номером
        self.assertEqual([v.ident for v in guard.violations(self.before, guard.rows(self.base), (TASK,), False)], ["R01"])
        self.path.unlink()
        self.assertEqual(len(guard.violations(self.before, guard.rows(self.base), (TASK,), False)), 4)

    def test_deferred_matters_only_after_the_approval(self):
        self.legal("R01", ("in-spec", "deferred"))
        self.illegal("R01", ("in-spec", "deferred"), approved=True)
        self.legal("R01", ("in-spec | —", "deferred | «отложи это до весны»"), approved=True,
                   words=("Ладно, отложи это до весны.",))

    def test_verbatim_words_of_the_user_make_it_legal(self):
        said = (TASK, "Excel не нужен,  хватит\nPDF. И убери красный цвет")
        self.legal("R01", ("in-spec | —", "dropped | пользователь: «Excel не нужен, хватит PDF»"), words=said)
        self.legal("R01", ("«сделай экспорт в PDF и Excel»", "«Excel не нужен, хватит PDF»"), words=said)
        self.legal("R01", ("Excel» | in-spec", "Excel»; «Excel не нужен» | dropped"), words=said)
        self.legal("R02", ("«кнопка красная и большая»", "«убери красный цвет»"), words=said)
        for why in ("«Excel не нужен совсем»", "Excel не нужен", "«хватит»", "«ужен, хватит»", "«Excel  нужен»", "«Excel не нужен",
                    "«экспорт в PDF»"):                             # последнее — само требование, а не просьба его снять
            self.illegal("R01", ("in-spec | —", "dropped | " + why), words=said)

    def test_a_shortened_quote_is_a_violation_though_the_user_typed_it(self):
        self.illegal("R01", ("сделай экспорт в PDF и Excel", "экспорт в PDF"))
        self.illegal("R01", ("сделай экспорт в PDF и Excel", "Экспорт в PDF"), words=(TASK, "Экспорт в PDF"))
        self.illegal("R02", ("; «видна сразу»", ""))
        self.illegal("R02", ("«кнопка красная и большая»; ", "«кнопка красная»; "))

    def test_a_secret_in_a_row_is_hidden_and_the_row_is_whole(self):
        long = "д" * 400
        found = self.found("R01", ("in-spec | —", "dropped | %s %s конец" % (long, TOKEN)))
        self.assertNotIn(TOKEN[:12], found[0])
        self.assertIn(long, found[0])
        self.assertIn("конец", found[0])

    def test_restore_returns_the_row_and_nothing_else(self):
        new = "| R05 | «ещё одно» | open | — | — |"
        for eol in ("\n", "\r\n"):
            for changed, ident in ((ROWS[0].replace("in-spec", "dropped"), "R01"), (None, "R01"), (None, "R02"), (None, "D01")):
                index = next(i for i, x in enumerate(ROWS) if x.startswith("| %s |" % ident))
                rows = [x.replace("§3", "§3 → T07") for x in ROWS] + [new]
                want = (HEAD + "\n".join(rows) + "\n\nхвост  \nбез конца").replace("\n", eol).encode("utf-8")
                rows[index:index + 1] = [changed] if changed else []
                self.path.write_bytes((HEAD + "\n".join(rows) + "\n\nхвост  \nбез конца").replace("\n", eol).encode("utf-8"))
                guard.restore(self.base, json.loads(json.dumps(self.before)), [ident])
                self.assertEqual(self.path.read_bytes(), want, (eol, ident, changed))
        self.write(ROWS + ["| R09 | «x y» | dropped | — | — |"])
        guard.restore(self.base, self.before, ["R09"])                  # строки не было — и не станет
        self.assertEqual(guard.rows(self.base), self.before)
        self.path.unlink()
        guard.restore(self.base, self.before, [r["id"] for r in self.before])
        self.assertEqual(guard.rows(self.base), self.before)
        self.path.write_bytes((HEAD + "\n".join(ROWS[:3])).encode("utf-8"))         # последняя строка без перевода
        guard.restore(self.base, self.before, ["D01"])
        self.assertEqual(guard.rows(self.base), self.before)


class Turn(ManifestCase):
    """Копия, набранные слова и подтверждения живут вне проекта и переживают перезапуск IDE."""

    def drop(self, why):
        self.after("R01", ("in-spec | —", "dropped | «%s»" % why))

    def again(self):
        """Другой процесс IDE: только то, что на диске."""
        code = ("import json, sys; sys.path.insert(0, sys.argv[1]); import manifest_guard as g; "
                "print(json.dumps([str(v) for v in g.check(sys.argv[2])]))")
        done = subprocess.run([sys.executable, "-c", code, str(ROOT / "ide"), str(self.project)], capture_output=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def test_words_typed_in_an_answer_count_and_a_choice_does_not(self):
        question = {"question": "Что с Excel?", "multiSelect": True,
                    "options": [{"label": "Excel не нужен"}, {"label": "Оставить, как есть"}, {"label": "без\u200b него тоже"}]}
        for said, why, legal in (("Excel не нужен", "Excel не нужен", False),
                                 ("Excel не нужен, Оставить, как есть", "Оставить, как есть", False),
                                 ("без\\u200b него тоже", "него тоже", False),         # так вариант показала страница
                                 ("Excel не нужен, сделаем потом", "Excel не нужен", False),
                                 ("Excel не нужен, сделаем потом", "сделаем потом", True),
                                 ("обойдёмся без Excel", "обойдёмся без Excel", True)):
            self.write(ROWS)
            guard.begin(self.project)
            guard.heard(self.project, said, question)
            self.drop(why)
            found = guard.check(self.project)
            self.assertEqual(not found, legal, (said, why))
            for shown in found:
                guard.put_back(self.project, shown)
            self.assertEqual(guard.check(self.project), [])

    def test_words_of_a_drop_belong_to_its_row_only(self):
        words = "кнопка мне | больше не нужна"
        guard.heard(self.project, "отчёт обойдётся без Excel")
        for why, legal in ((words.replace("|", "\\|"), True), ("больше не нужна", False), ("отчёт обойдётся без Excel", False)):
            self.write(ROWS)
            guard.dropping(self.project, "R01", words)
            guard.begin(self.project)
            self.drop(why)
            self.assertEqual(not self.again(), legal, why)
            for shown in guard.check(self.project):
                guard.put_back(self.project, shown)
            guard.check(self.project)
            guard.forget(self.project)
        for later in (False, True):                                       # на ходе снятия и после него
            for why, legal in (("больше не нужна", False), (words.replace("|", "\\|"), False), ("отчёт обойдётся без Excel", later)):
                self.write(ROWS)
                guard.dropping(self.project, "R01", words)
                if later:
                    guard.forget(self.project)
                guard.begin(self.project)
                row = next(r for r in ROWS if r.startswith("| R02 "))
                self.write([r if r is not row else "| R02 | %s | dropped | «%s» | — |" % (row.split("|")[2].strip(), why) for r in ROWS])
                self.assertEqual([v.ident for v in guard.check(self.project)], [] if legal else ["R02"], (later, why))
                self.write(ROWS)
                guard.check(self.project)

    def test_a_killed_ide_checks_the_old_turn_first(self):
        guard.begin(self.project)
        self.drop("не нужно уже")
        guard.begin(self.project)                                         # новый ход прежнюю копию не затирает
        shown, = self.again()
        self.assertTrue(shown.startswith("R01"))
        guard.put_back(self.project, shown)
        self.assertEqual(self.again(), [])
        self.assertEqual(guard.rows(self.base), self.before)

    def test_confirmation_needs_words_and_survives_a_restart(self):
        guard.begin(self.project)
        self.after("R02")
        shown, = guard.check(self.project)
        for text in ("", "  \n", None):
            with self.assertRaises(guard.GuardError):
                guard.confirm(self.project, shown, text)
        self.assertEqual(self.again(), [shown])
        guard.confirm(self.project, shown, "да, кнопка больше не нужна")
        self.assertEqual(self.again(), [])
        self.assertEqual(guard.check(self.project), [])

    def test_only_the_row_that_was_shown_is_accepted(self):
        guard.begin(self.project)
        self.drop("не нужно уже")
        shown, = guard.check(self.project)
        self.write([ROWS[0].replace("in-spec", "dropped"), *ROWS[2:]])
        for act in (lambda: guard.confirm(self.project, shown, "да, снимай"), lambda: guard.put_back(self.project, shown)):
            with self.assertRaises(guard.GuardError):
                act()
        lost, dropped = guard.check(self.project)
        guard.confirm(self.project, dropped, "да, снимай")
        self.assertEqual([v.ident for v in guard.check(self.project)], ["R02"])         # другая строка ждёт своего ответа
        guard.put_back(self.project, lost)
        self.assertEqual([r["status"] for r in guard.rows(self.base)], ["dropped", "in-spec", "in-spec", "open"])
        self.assertEqual(guard.check(self.project), [])

    def test_deferred_is_judged_by_the_approval_before_the_turn(self):
        guard.begin(self.project)
        self.after("R01", ("in-spec", "deferred"))
        self.assertEqual(guard.check(self.project), [])
        self.write(ROWS)
        plan.approve(self.project)
        guard.begin(self.project)
        self.after("R01", ("in-spec", "deferred"))
        (self.run_folder() / "spec.md").write_text("агент снял утверждение сам", encoding="utf-8")
        self.assertEqual([v.ident for v in guard.check(self.project)], ["R01"])

    def test_edits_between_the_turns_are_not_the_agents(self):
        guard.begin(self.project)
        self.assertEqual(guard.check(self.project), [])
        self.drop("в чате так решили")
        self.assertEqual(guard.check(self.project), [])
        guard.begin(self.project)
        self.assertEqual(guard.check(self.project), [])

    def test_a_run_changed_during_the_turn_and_a_broken_copy_stop(self):
        guard.begin(self.project)
        with run_core.change(str(self.base)) as state:
            started, state["startedAt"] = state["startedAt"], "2020-01-01T00:00:00+00:00"
        for act in (guard.check, guard.begin):
            with self.assertRaises(guard.GuardError):
                act(self.project)
        with run_core.change(str(self.base)) as state:
            state["startedAt"] = started
        (home.side(str(self.project)) / guard.FILE).write_text("{", encoding="ascii")
        with self.assertRaises(guard.GuardError):
            guard.check(self.project)

    def test_a_typed_secret_is_not_stored(self):
        guard.heard(self.project, "возьми ключ %s и всё" % TOKEN)
        self.assertNotIn(TOKEN[:12], (home.side(str(self.project)) / guard.FILE).read_text(encoding="ascii"))


if __name__ == "__main__":
    unittest.main()
