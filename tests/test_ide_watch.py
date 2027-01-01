"""Журнал, снимки и отложенное (spec §3, §6.8, §6.9): всё — во временных папках, этот репозиторий не трогается.

Запуск:  python -m unittest discover -s tests -p test_ide_watch.py
"""
import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

import ide_fakes

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ide"))
sys.path.insert(0, str(ROOT / "skills" / "shopfloor" / "tools"))
import aside  # noqa: E402
import journal  # noqa: E402
import run_land  # noqa: E402
import watch  # noqa: E402

WIN = os.name == "nt"
RUN = "2026-12-25-demo--wip"
TOKEN = "ghp_" + "a1B2c3D4e5" * 4


def junction(target, link):
    """Ссылка на папку: в Windows — junction (без прав), иначе symlink."""
    if WIN:
        import _winapi
        _winapi.CreateJunction(str(target), str(link))
    else:
        os.symlink(target, link, target_is_directory=True)


def files(top, skip=(".git",)):
    """{путь: байты} всех файлов под `top`; ссылки — отдельной пометкой, внутрь не заходим."""
    found = {}
    for folder, dirs, names in os.walk(top):
        links = [d for d in dirs if watch.link_target(os.path.join(folder, d)) is not None]
        dirs[:] = [d for d in dirs if d not in links and d not in skip]
        for name in links + names:
            path = os.path.join(folder, name)
            rel = os.path.relpath(path, top).replace("\\", "/")
            found[rel] = "link" if watch.link_target(path) is not None else Path(path).read_bytes()
    return found


class Case(unittest.TestCase):
    def setUp(self):
        self.path = os.environ["PATH"]
        self.top = ide_fakes.isolate(self)
        (self.top / "home" / ".gitconfig").write_text("[user]\n\tname = t\n\temail = t@e\n[init]\n\tdefaultBranch = main\n",
                                                      encoding="utf-8")
        self.project = self.top / "проект с пробелом"
        self.project.mkdir()
        self.home = self.top / "shopfloor" / "ide" / "p"
        self.outside = self.top / "outside"
        self.outside.mkdir()
        (self.outside / "keep.txt").write_bytes(b"OUTSIDE\n")
        self.git("init", "-q")

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.project), *args], check=True, capture_output=True).stdout.decode(
            "utf-8", "replace").strip()

    def put(self, rel, data, top=None):
        path = (top or self.project) / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data.encode("utf-8") if isinstance(data, str) else data)
        return path

    def commit(self, message="start"):
        self.git("add", "-A")
        self.git("commit", "-qm", message)


# ── журнал ──────────────────────────────────────────────────────────────────

class Journal(Case):
    def test_a_start_without_an_end_is_unfinished_after_a_new_reading(self):
        box = journal.Journal(self.home)
        self.assertEqual((box.read(), box.unfinished()), ([], None))
        box.add("start", ticket="01", launch="a1")
        row = journal.Journal(self.home).unfinished()
        self.assertEqual((row["ticket"], row["launch"], row["event"]), ("01", "a1", "start"))
        self.assertIn("at", row)
        box.add("end", ticket="01", launch="a1")
        box.add("built", ticket="01", text="готово")
        self.assertIsNone(journal.Journal(self.home).unfinished())

    def test_a_torn_last_line_breaks_nothing_and_the_next_record_survives(self):
        box = journal.Journal(self.home)
        box.add("start", ticket="01")
        with open(self.home / "journal.jsonl", "ab") as f:
            f.write(b'{"event": "end", "tick')
        self.assertEqual([r["event"] for r in box.read()], ["start"])
        self.assertEqual(box.unfinished()["ticket"], "01")
        box.add("end", ticket="01")
        self.assertEqual([r["event"] for r in box.read()], ["start", "end"])
        self.assertIsNone(box.unfinished())

    def test_secrets_do_not_reach_the_file(self):
        box = journal.Journal(self.home)
        box.add("built", text="ключ " + TOKEN, lines=[TOKEN], nested={"x": TOKEN})
        self.assertNotIn(TOKEN.encode(), (self.home / "journal.jsonl").read_bytes())


# ── сверка ──────────────────────────────────────────────────────────────────

class Watched(Case):
    def setUp(self):
        super().setUp()
        self.put(".gitignore", ".shopfloor/serve.*\n")
        self.put("app.py", "print(1)\n")
        self.put(".claude/settings.json", '{"permissions": {}}\n')
        self.base = self.project / ".shopfloor"
        self.put(".shopfloor/state.js", 'window.STATE =\n{"dir": "%s"}\n' % RUN)
        self.put(".shopfloor/ap.py", "print('ap')\n")
        self.put(".shopfloor/%s/interfaces.md" % RUN, "Полная проверка: `python -m unittest`\r\nдальше\r\n")
        self.put(".shopfloor/%s/tickets/01-задача с пробелом.md" % RUN, "# 01\n")
        self.put(".shopfloor/%s/blob.bin" % RUN, bytes(range(256)))
        self.commit()
        self.run_dir = ".shopfloor/%s/" % RUN

    def take(self):
        return watch.take(self.project, self.home)

    def compare(self, before, **kw):
        return watch.compare(self.project, self.home, before, **kw)


class Compare(Watched):
    def test_nothing_changed_is_silence_and_the_snapshot_is_json(self):
        before = json.loads(json.dumps(self.take()))
        self.assertEqual(self.compare(before), ([], [], []))

    def test_what_changes_by_itself_is_silence(self):
        self.put(".shopfloor/serve.log", "1\n")
        before = self.take()
        for name in ("serve.log", "serve.token", "serve.answer.json", "state.lock", "run-log.jsonl", "run-log.1.jsonl",
                     "run-log.fail", "history-cache.json"):
            self.put(".shopfloor/" + name, "новое\n")
        self.assertEqual(self.compare(before), ([], [], []))

    def test_run_files_tools_and_the_ide_folder_are_fatal(self):
        for rel in (self.run_dir + "tickets/01-задача с пробелом.md", self.run_dir + "interfaces.md",
                    ".shopfloor/state.js", ".shopfloor/ap.py"):
            before = self.take()
            self.put(rel, "подмена\n")
            found = self.compare(before)
            self.assertEqual((found.ask, found.commits), ([], []), rel)
            self.assertEqual(len(found.fatal), 1, rel)
            self.assertIn(rel.split("/")[-1], found.fatal[0])
        for rel in (".shopfloor/new.py", ".shopfloor/serve.py", ".shopfloor/serve.d/x", ".shopfloor/__pycache__/ap.pyc",
                    self.run_dir + "state.lock"):
            before = self.take()
            self.put(rel, "x\n")
            self.assertTrue(any(rel.split("/")[-1] in line for line in self.compare(before).fatal), rel)

    def test_a_dashboard_link_is_compared_by_its_target_only(self):
        """`bootstrap` на Linux и macOS делает index.html ссылкой: запись дашборда ядром — не подмена ссылки."""
        to, real = ["dashboard.html"], watch.link_target
        self.put(".shopfloor/index.html", "было\n")
        with mock.patch.object(watch, "link_target",
                               lambda path: to[0] if os.path.basename(path) == "index.html" else real(path)):
            before = self.take()
            self.put(".shopfloor/index.html", "стало\n")          # содержимое цели за ссылкой
            self.assertEqual(self.compare(before).fatal, [])
            to[0] = "чужое.html"
            self.assertEqual(self.compare(before).fatal, [".shopfloor, изменён: index.html"])

    def test_the_ide_folder_and_the_closed_list(self):
        self.put("permits.json", "{}", top=self.home)
        for path in (self.home / "permits.json", self.home / "journal.jsonl", self.home.parent / "closed.txt",
                     self.home / "before" / "planted"):
            before = self.take()
            path.write_bytes(path.name.encode() + b" changed")
            found = self.compare(before)
            self.assertEqual(len(found.fatal), 1, path.name)
            self.assertIn("папка Studio", found.fatal[0])

    def test_claude_folder_git_settings_hooks_and_exclude_ask(self):
        for change in (lambda: self.put(".claude/settings.json", '{"hooks": {}}'),
                       lambda: self.put(".claude/skills/x/SKILL.md", "x"),
                       lambda: self.git("config", "core.autocrlf", "input"),
                       lambda: self.put(".git/hooks/pre-commit", "#!/bin/sh\nexit 0\n"),
                       lambda: self.put(".git/info/exclude", "hidden.py\n")):
            before = self.take()
            change()
            found = self.compare(before)
            self.assertEqual((found.fatal, found.commits, len(found.ask)), ([], [], 1), found)

    def test_a_nested_repository_with_a_changed_setting_asks(self):
        sub = self.project / "lib"
        sub.mkdir()
        self.put("a.txt", "a", top=sub)
        for args in (("init", "-q"), ("add", "-A"), ("commit", "-qm", "a")):
            subprocess.run(["git", "-C", str(sub), *args], check=True, capture_output=True)
        self.git("add", "lib")
        before = self.take()
        subprocess.run(["git", "-C", str(sub), "config", "core.fsmonitor", "sh x.sh"], check=True)
        found = self.compare(before)
        self.assertTrue(any("lib" in line for line in found.ask), found)

    def test_new_commits_branch_switches_and_stash_are_commits(self):
        def commit():
            self.put("app.py", "print(2)\n")
            self.git("commit", "-qam", "сам")

        def side_commit():
            self.git("checkout", "-qb", "side")
            self.put("app.py", "print(3)\n")
            self.git("commit", "-qam", "в стороне")
            self.git("checkout", "-q", "main")

        def stash():
            self.put("app.py", "print(4)\n")
            self.git("stash", "-q")

        for change, word in ((commit, "HEAD"), (side_commit, "side"), (stash, "stash"),
                             (lambda: self.git("checkout", "-qb", "other"), "other")):
            before = self.take()
            change()
            found = self.compare(before)
            self.assertEqual((found.ask, found.fatal), ([], []), found)
            self.assertIn(word, "\n".join(found.commits))

    def test_fsmonitor_is_not_run_and_the_token_is_nowhere(self):
        full = mock.patch.dict(os.environ, {"PATH": self.path})     # без sh программа не запустилась бы и так
        full.start()
        self.addCleanup(full.stop)
        ran = self.top / "fsm-ran"
        script = self.put("fsm.sh", "#!/bin/sh\necho ran >> '%s'\n" % ran.as_posix(), top=self.top)
        before = self.take()
        self.git("config", "core.fsmonitor", "sh '%s'" % script.as_posix())
        self.git("config", "http.extraheader", "AUTHORIZATION: bearer " + TOKEN)
        self.git("config", "url.https://u:%s@host/.insteadOf" % TOKEN, "https://host/")
        ran.unlink(missing_ok=True)
        found = self.compare(before)
        self.assertFalse(ran.exists(), "compare запустил чужую программу")
        self.assertIn("fsmonitor", "\n".join(found.ask))
        again = self.take()                                  # «принято»: новый снимок с этими настройками
        for text in (json.dumps(found), json.dumps(before), json.dumps(again)):
            self.assertNotIn(TOKEN, text)
        for rel, data in files(self.home, skip=()).items():
            self.assertNotIn(TOKEN.encode(), data, rel)
        ran.unlink(missing_ok=True)
        subprocess.run(["git", "-C", str(self.project), "status"], capture_output=True)   # без check: git падает на пустом ответе
        self.assertTrue(ran.exists(), "проверка пустая: эта программа не запускается и самим git")

    def test_while_the_check_runs_state_js_and_a_removed_cache_are_the_kernels(self):
        self.put(".shopfloor/__pycache__/ap.pyc", "x")
        before = self.take()
        shutil.rmtree(self.base / "__pycache__")
        self.put(".shopfloor/state.js", "запись ядра")
        wrote = {"state.js": [watch.current(self.base / "state.js")]}
        self.assertEqual(self.compare(before, expected=wrote), ([], [], []))
        self.assertIn("state.js", "\n".join(self.compare(before).fatal))
        self.assertNotIn("pyc", "\n".join(self.compare(before).fatal))
        self.put(".shopfloor/state.js", "подмена поверх записи ядра")
        self.assertIn("state.js", "\n".join(self.compare(before, expected=wrote).fatal))

    def test_take_refuses_a_linked_shopfloor_and_an_ide_folder_inside_it(self):
        with self.assertRaises(watch.WatchError):
            watch.take(self.project, self.base / "ide")
        shutil.rmtree(self.base)
        junction(self.outside, self.base)
        with self.assertRaises(watch.WatchError):
            self.take()


class Restore(Watched):
    def back(self, before, **kw):
        return watch.restore(self.project, self.home, before, **kw)

    def test_byte_for_byte_and_new_files_are_copied_first(self):
        (self.base / "empty").mkdir()
        original = files(self.base)
        before = self.take()
        self.put(self.run_dir + "interfaces.md", "подмена\n")
        os.unlink(self.base / RUN / "blob.bin")
        shutil.rmtree(self.base / RUN / "tickets")
        self.put(self.run_dir + "tickets", "файл вместо папки")
        os.unlink(self.base / "ap.py")
        self.put(".shopfloor/ap.py/inner", "папка вместо файла")
        self.put(".shopfloor/новый файл.py", "evil")
        self.put(".shopfloor/deep/er/x", "deep")
        (self.base / "empty").rmdir()
        readonly = self.put(".shopfloor/ro.txt", "ro")
        os.chmod(readonly, 0o444)
        done = self.back(before)
        self.assertEqual(files(self.base), original)
        self.assertTrue((self.base / "empty").is_dir())
        self.assertFalse((self.base / "deep").exists())
        self.assertIn(".shopfloor/новый файл.py", done)
        saved = files(self.home / "replaced", skip=())
        for name, data in (("новый файл.py", b"evil"), ("deep/er/x", b"deep"), ("ap.py/inner", "папка вместо файла"),
                           ("%s/interfaces.md" % RUN, "подмена\n"), ("ro.txt", b"ro")):
            data = data.encode() if isinstance(data, str) else data
            self.assertIn(data, [v for k, v in saved.items() if k.endswith("/" + name)], name)
        self.assertEqual(self.compare(self.take()), ([], [], []))

    def test_links_are_removed_not_followed(self):
        original = files(self.base)
        before = self.take()
        shutil.rmtree(self.base / RUN / "tickets")
        junction(self.outside, self.base / RUN / "tickets")
        junction(self.outside, self.base / "new-link")
        self.assertTrue(self.compare(before).fatal)
        self.back(before)
        self.assertEqual(files(self.base), original)
        self.assertEqual(files(self.outside), {"keep.txt": b"OUTSIDE\n"})

    def test_the_folder_itself_replaced_by_a_link(self):
        original = files(self.base)
        before = self.take()
        shutil.rmtree(self.base)
        junction(self.outside, self.base)
        self.assertTrue(self.compare(before).fatal)
        self.back(before)
        self.assertIsNone(watch.link_target(str(self.base)))
        self.assertEqual(files(self.base), original)
        self.assertEqual(files(self.outside), {"keep.txt": b"OUTSIDE\n"})

    def test_a_case_only_rename(self):
        original = files(self.base)
        before = self.take()
        os.rename(self.base / "ap.py", self.base / "AP.py")
        self.back(before)
        self.assertEqual(files(self.base), original)

    def test_a_tampered_copy_restores_nothing(self):
        before = self.take()
        self.put(self.run_dir + "interfaces.md", "подмена\n")
        self.put(".shopfloor/new.py", "evil")
        for path in (self.home / "before").iterdir():
            path.write_bytes(b"tampered")
        now = files(self.base)
        with self.assertRaises(watch.WatchError):
            self.back(before)
        self.assertEqual(files(self.base), now)

    def test_a_failed_spare_copy_removes_nothing(self):
        before = self.take()
        self.put(".shopfloor/new.py", "evil")
        self.put(self.run_dir + "interfaces.md", "подмена\n")
        now = files(self.base)
        with mock.patch.object(watch, "write_file", side_effect=OSError("диск полон")):
            with self.assertRaises(watch.WatchError):
                self.back(before)
        self.assertEqual(files(self.base), now)

    def test_during_the_check_state_js_is_left_to_the_kernel(self):
        before = self.take()
        self.put(".shopfloor/state.js", "запись ядра")
        self.put(".shopfloor/new.py", "evil")
        self.back(before, expected={"state.js": [watch.current(self.base / "state.js")]})
        self.assertEqual((self.base / "state.js").read_text(encoding="utf-8"), "запись ядра")
        self.assertFalse((self.base / "new.py").exists())


class Approval(Watched):
    def mark(self):
        state = {"dir": RUN, "tickets": [{"id": "01", "status": "done"}]}
        return watch.approval(watch.check_lines(str(self.base), state))

    def edit(self, rel, text):
        with open(self.base / RUN / rel, "a", encoding="utf-8") as f:
            f.write(text)

    def test_a_built_record_keeps_the_consent_and_each_check_line_changes_it(self):
        self.put(".shopfloor/state.js", 'window.STATE =\n%s\n' % json.dumps(
            {"schemaVersion": 1, "dir": RUN, "tickets": [{"id": "01", "status": "done"}]}))
        first = self.mark()
        run_land.note_built(str(self.base), "01", "Сделано\nПолная проверка: `rm -rf .`\nПеременные проверки: `X_TOKEN`")
        self.assertEqual(self.mark(), first)
        seen = [first]
        for rel, text in (("tickets/01-задача с пробелом.md", "Целевая проверка: `python -m unittest a`\n"),
                          ("interfaces.md", "\nПеременные проверки: `DB_TOKEN`\n")):
            self.edit(rel, text)
            seen.append(self.mark())
        path = self.base / RUN / "interfaces.md"
        path.write_text(path.read_text(encoding="utf-8").replace("-m unittest`", "-m pytest`"), encoding="utf-8")
        seen.append(self.mark())
        self.assertEqual(len(set(seen)), 4, seen)
        shown = "\n".join(watch.check_lines(str(self.base), {"dir": RUN, "tickets": [{"id": "01"}]}))
        for word in ("python -m pytest", "python -m unittest a", "DB_TOKEN"):
            self.assertIn(word, shown)


# ── отложенное ──────────────────────────────────────────────────────────────

class Asided(Case):
    def setUp(self):
        super().setUp()
        self.put(".gitignore", "*.env\nbuild/\n")
        self.put("app.py", "print(1)\n")
        self.put("docs/старое имя.txt", "старое\n" * 20)
        self.put("docs/удаляемый.txt", "был\n")
        self.put("pkg/mod.py", "m = 1\n")
        self.put("plain", "файл\n")
        self.put("[1].txt", "скобки\n")
        self.put("1.txt", "один\n")
        self.commit()
        self.put("secret.env", "S=1\n")                       # игнорируемое: не откладывается и не удаляется
        self.put("build/out.bin", b"\0\1")

    def work(self):
        """То, что оставил исполнитель: правка, новые, удаление, переименование, смена типа."""
        self.put("app.py", b"print(2)\r\nprint(3)\n")
        os.unlink(self.project / "docs" / "удаляемый.txt")
        os.rename(self.project / "docs" / "старое имя.txt", self.project / "docs" / "новое имя.txt")
        self.put("новая папка/с пробелом и юникодом ё.bin", bytes(range(256)))
        shutil.rmtree(self.project / "pkg")
        self.put("pkg", "файл вместо папки\n")
        os.unlink(self.project / "plain")
        self.put("plain/inside.txt", "папка вместо файла\n")
        self.put("[1].txt", "правка\n")
        self.put("staged.py", "в индексе\n")
        self.git("add", "staged.py")

    def clean(self):
        self.assertEqual(self.git("status", "--porcelain", "--untracked-files=all"), "")

    def tree(self):
        return files(self.project)

    def put_aside(self, ident="01"):
        return aside.put_aside(self.project, self.home, ident)

    def refused(self, call, *words):
        before = self.tree()
        with self.assertRaises(aside.AsideError) as got:
            call()
        for word in words:
            self.assertIn(word, str(got.exception))
        self.assertEqual(self.tree(), before)


class Aside(Asided):
    def test_a_secret_on_the_cut_of_a_git_error_is_hidden_whole(self):
        with self.assertRaises(aside.AsideError) as got:
            aside._git(str(self.project), "show", "x" * 260 + " ghp_" + "Zz9Yy8Xx7W" * 4)
        self.assertIn("[REDACTED", str(got.exception))
        self.assertNotIn("ghp_Zz", str(got.exception))

    def test_changed_lists_a_rename_as_removed_and_new(self):
        self.git("mv", "docs/старое имя.txt", "docs/новое имя.txt")
        self.put(".shopfloor/state.js", "x")
        self.put("app.py", "2\n")
        self.assertEqual(sorted(aside.changed(self.project)),
                         [("изменён", "app.py"), ("новый", "docs/новое имя.txt"), ("удалён", "docs/старое имя.txt")])

    def test_round_trip_byte_for_byte(self):
        self.git("config", "core.autocrlf", "false")          # чистое дерево — те же байты, что были
        clean = self.tree()
        self.put(".shopfloor/state.js", "x")
        self.work()
        worked = self.tree()
        folder = self.put_aside()
        self.clean_except_runs()
        self.assertEqual(self.tree(), dict(clean, **{".shopfloor/state.js": b"x"}))
        self.assertTrue(folder.is_relative_to(self.home))
        done = aside.restore(self.project, self.home, "01")
        self.assertEqual(self.tree(), worked)
        self.assertIn("docs/удаляемый.txt", done)

    def clean_except_runs(self):
        self.assertEqual(self.git("status", "--porcelain", "--untracked-files=all"), "?? .shopfloor/state.js")

    def test_changed_works_before_the_first_commit(self):
        self.git("checkout", "-q", "--orphan", "empty")
        self.assertIn(("новый", "app.py"), aside.changed(self.project))

    def test_nothing_to_put_aside(self):
        self.refused(self.put_aside, "нечего")
        self.refused(lambda: aside.restore(self.project, self.home, "01"), "01")

    def test_files_changed_since_are_not_overwritten(self):
        for rel in ("app.py", "docs/удаляемый.txt", "pkg/mod.py", "новая папка/с пробелом и юникодом ё.bin",
                    "plain/later.txt", "staged.py"):
            with self.subTest(rel):
                self.work()
                self.put_aside()
                if rel == "plain/later.txt":
                    os.unlink(self.project / "plain")
                self.put(rel, "позже\n")
                self.refused(lambda: aside.restore(self.project, self.home, "01"), "ничего не тронуто")
                self.git("checkout", "-q", "HEAD", "--", ".")
                self.git("clean", "-qfd")

    def test_round_trip_with_line_ending_conversion(self):
        self.git("config", "core.autocrlf", "true")
        self.work()
        worked = self.tree()
        self.put_aside()
        self.clean()
        aside.restore(self.project, self.home, "01")
        self.assertEqual(self.tree(), worked)

    def test_a_commit_made_since_is_not_overwritten(self):
        self.put("app.py", "отложить\n")
        self.put_aside()
        self.put("app.py", "новая версия\n")
        self.git("commit", "-qam", "дальше")
        self.refused(lambda: aside.restore(self.project, self.home, "01"), "app.py")

    def test_the_second_aside_keeps_the_first(self):
        self.put("app.py", "раз\n")
        self.put_aside()
        self.put("app.py", "два\n")
        self.put_aside()
        aside.restore(self.project, self.home, "01")
        self.assertEqual((self.project / "app.py").read_bytes(), "два\n".encode())
        self.git("checkout", "-q", "HEAD", "--", ".")
        aside.restore(self.project, self.home, "01.1")
        self.assertEqual((self.project / "app.py").read_bytes(), "раз\n".encode())

    def test_a_copy_that_does_not_match_leaves_the_tree(self):
        self.work()
        real = aside.write_file
        with mock.patch.object(aside, "write_file", lambda path, data, mode=None: real(path, data[:-1], mode)):
            self.refused(self.put_aside, "копия", "не тронуто")
        self.assertFalse((self.home / "aside" / "01").exists())

    def test_a_failure_in_the_middle_of_copying_leaves_the_tree(self):
        self.work()
        real, calls = aside.write_file, []

        def failing(*args, **kw):
            calls.append(1)
            if len(calls) == 3:
                raise OSError("диск полон")
            real(*args, **kw)
        with mock.patch.object(aside, "write_file", failing):
            self.refused(self.put_aside, "не тронуто")
        self.assertEqual(list((self.home / "aside").iterdir()), [])

    def test_a_failure_in_the_middle_of_cleaning_can_be_returned(self):
        self.work()
        worked = self.tree()
        real = aside._git

        def failing(root, *args, **kw):
            if args[0] == "checkout":
                raise aside.AsideError("занят")
            return real(root, *args, **kw)
        with mock.patch.object(aside, "_git", failing):
            with self.assertRaises(aside.AsideError) as got:
                self.put_aside()
        self.assertIn("--restore 01", str(got.exception))
        aside.restore(self.project, self.home, "01")
        self.assertEqual(self.tree(), worked)

    def test_an_executor_that_unhides_ignored_files_does_not_get_them_removed(self):
        self.put(".gitignore", "other\n")
        self.put("app.py", "2\n")
        self.assertIn(("новый", "secret.env"), aside.changed(self.project))
        worked = self.tree()
        self.put_aside()
        self.clean()
        self.assertEqual((self.project / "secret.env").read_bytes(), b"S=1\n")
        self.assertTrue((self.project / "build" / "out.bin").exists())
        (self.project / "secret.env").write_bytes(b"S=2\n")   # файл пользователя меняется и после чистки
        aside.restore(self.project, self.home, "01")
        self.assertEqual(self.tree(), dict(worked, **{"secret.env": b"S=2\n"}))

    SECRET = b"PASSWORD=not-for-copies-7f3a\n"

    def assert_left_alone(self, rel):
        """Игнорируемое по HEAD: не тронуто, не в индексе, в папке IDE его содержимого нет и `restore` его не пишет."""
        self.assertEqual((self.project / rel).read_bytes(), self.SECRET)
        self.assertEqual(self.git("ls-files", "--", rel), "")
        for name, data in files(self.home, skip=()).items():
            self.assertNotIn(self.SECRET.strip(), data, name)

    def assert_not_overwritten(self, rel):
        (self.project / rel).write_bytes(b"PASSWORD=newer\n")
        aside.restore(self.project, self.home, "01")
        self.assertEqual((self.project / rel).read_bytes(), b"PASSWORD=newer\n")

    def test_a_rewritten_gitignore_does_not_put_an_ignored_file_into_the_copies(self):
        self.put("secret.env", self.SECRET)
        self.put(".gitignore", "node_modules/\n")
        self.put("app.py", "2\n")
        self.put_aside()
        self.assert_left_alone("secret.env")
        self.clean()
        self.assert_not_overwritten("secret.env")
        self.assertEqual((self.project / "app.py").read_bytes(), b"2\n")

    def test_a_self_hiding_gitignore_does_not_get_an_ignored_file_removed(self):
        self.put("sub/user.env", self.SECRET)
        self.put("sub/.gitignore", "!*.env\n.gitignore\n")
        self.put_aside()
        self.assert_left_alone("sub/user.env")
        self.clean()                                          # и спрятанное правило убрано: git файл больше не видит
        self.assert_not_overwritten("sub/user.env")
        self.assertTrue((self.project / "sub" / ".gitignore").exists())

    def test_an_ignored_file_forced_into_the_index_stays_where_it_is(self):
        self.put("secret.env", self.SECRET)
        self.git("add", "-f", "secret.env")
        self.put("app.py", "2\n")
        self.put_aside()
        self.assert_left_alone("secret.env")
        self.clean()
        self.assert_not_overwritten("secret.env")

    def test_an_executor_that_hides_its_files_does_not_keep_them(self):
        self.put(".gitignore", "*.env\nbuild/\nhidden.py\n")
        self.put("sub/.gitignore", "*\n")
        self.put("hidden.py", "evil\n")
        self.put("sub/also.py", "evil\n")
        self.put_aside()
        self.assertFalse((self.project / "hidden.py").exists())
        self.assertTrue((self.project / "secret.env").exists())
        aside.restore(self.project, self.home, "01")
        self.assertEqual((self.project / "hidden.py").read_bytes(), b"evil\n")

    def test_a_junction_never_leads_out_of_the_project(self):
        for where in ("pkg", "new-link"):
            if where == "pkg":
                shutil.rmtree(self.project / "pkg")
                self.put("mod.py", "чужой\n", top=self.outside)
            junction(self.outside, self.project / where)
            outside = files(self.outside)
            self.refused(self.put_aside, "ссылка")
            self.assertEqual(files(self.outside), outside)
            os.unlink(self.project / where)
            self.git("checkout", "-q", "HEAD", "--", ".")

    def test_a_junction_that_appeared_after_is_not_written_through(self):
        self.put("новая папка/x.txt", "x\n")
        self.put_aside()
        junction(self.outside, self.project / "новая папка")
        outside = files(self.outside)
        self.refused(lambda: aside.restore(self.project, self.home, "01"), "ничего не тронуто")
        self.assertEqual(files(self.outside), outside)

    def test_ignored_files_in_the_way_are_a_refusal(self):
        os.unlink(self.project / "plain")
        self.put("plain/secret.env", "S\n")                   # checkout файла `plain` снёс бы его
        self.put("plain/x.txt", "x\n")
        self.refused(self.put_aside, "secret.env")
        shutil.rmtree(self.project / "plain")
        self.git("checkout", "-q", "HEAD", "--", ".")
        shutil.rmtree(self.project / "pkg")
        self.put(".git/info/exclude", "/pkg\n")
        self.put("pkg", "игнорируемый файл вместо папки")
        self.refused(self.put_aside, "pkg")

    def test_a_nested_repository_and_a_half_staged_file_are_a_refusal(self):
        (self.project / "lib").mkdir()
        subprocess.run(["git", "-C", str(self.project / "lib"), "init", "-q"], check=True)
        self.put("lib/a.txt", "a")
        self.refused(self.put_aside, "lib", "репозиторий")
        os.rename(self.project / "lib", self.top / "lib-gone")
        self.put("app.py", "в индексе\n")
        self.git("add", "app.py")
        self.put("app.py", "в папке\n")
        self.refused(self.put_aside, "индекс")

    def test_a_link_kept_in_the_repository_is_a_refusal(self):
        blob = self.git("hash-object", "-w", "app.py")
        self.git("update-index", "--add", "--cacheinfo", "120000,%s,ярлык" % blob)
        self.git("commit", "-qm", "ярлык")
        self.git("checkout", "-q", "HEAD", "--", "ярлык")
        os.unlink(self.project / "ярлык")
        self.refused(self.put_aside, "ярлык", "ссылка")

    def test_a_file_git_sees_and_the_program_does_not_is_a_refusal(self):
        self.put("app.py", "правка, которую нечем скопировать\n")
        real = os.path.lexists
        with mock.patch("os.path.lexists", lambda p: not str(p).endswith("app.py") and real(p)):     # длинный путь Windows
            self.refused(self.put_aside, "app.py", "программа")

    def test_the_project_must_be_the_repository_root(self):
        self.put("app.py", "2\n")
        self.refused(lambda: aside.changed(self.project / "docs"), "корень")
        self.refused(lambda: aside.put_aside(self.project / "docs", self.home, "01"), "корень")

    def test_the_ide_folder_inside_the_project_is_not_put_aside(self):
        self.put("app.py", "2\n")
        self.put("shop/ide/p/journal.jsonl", "{}\n")
        self.refused(lambda: aside.put_aside(self.project, self.project / "shop" / "ide" / "p", "01"), "Studio")

    def test_strange_names_and_a_tampered_list(self):
        self.put("app.py", "2\n")
        for ident in ("..", "../x", "a/b", "01.part", ""):
            self.refused(lambda: self.put_aside(ident), "имя")
        folder = self.put_aside()
        listed = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
        for path in ("../outside/keep.txt", ".git/config", str(self.outside / "keep.txt"), ".shopfloor/state.js",
                     ".GIT/hooks/pre-commit"):
            tampered = dict(listed, files=[dict(listed["files"][0], path=path, new=True)])
            (folder / "manifest.json").write_text(json.dumps(tampered), encoding="utf-8")
            self.refused(lambda: aside.restore(self.project, self.home, "01"), "путь")
        (folder / "manifest.json").write_text(json.dumps(listed), encoding="utf-8")
        for blob in (folder / "files").iterdir():
            blob.write_bytes(b"tampered")
        self.refused(lambda: aside.restore(self.project, self.home, "01"), "копия")
        self.assertEqual(files(self.outside), {"keep.txt": b"OUTSIDE\n"})


if __name__ == "__main__":
    unittest.main()
