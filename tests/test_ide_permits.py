"""Разрешения на запуск и папка IDE (spec §1, §6.1): без взятого запуска модели нет, потраченное не возвращается."""
import json
import os
import subprocess
import sys
import threading
import unittest
from pathlib import Path
from unittest import mock

import ide_fakes

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ide"))
import home  # noqa: E402
import permits  # noqa: E402

RUN, OTHER = "demo|2026-12-25T10:00:00", "demo|2026-12-25T12:00:00"
GOOD = dict(runs=3, minutes=10, tokens=1000, usd=10, hours=2)


class Case(unittest.TestCase):
    def setUp(self):
        self.top = ide_fakes.isolate(self)
        self.folder = self.top / "shopfloor" / "ide" / "p"
        self.now = 1_000_000.0

    def permits(self, run=RUN):
        return permits.Permits(self.folder, run, clock=lambda: self.now)

    def granted(self, kind="build", **more):
        box = self.permits()
        box.grant(kind, **dict(GOOD, **more))
        return box

    def refused(self, call, *words):
        with self.assertRaises(permits.PermitError) as caught:
            call()
        for word in words:
            self.assertIn(word, str(caught.exception))

    def file(self):
        return json.loads((self.folder / "permits.json").read_text(encoding="utf-8"))


class Refusals(Case):
    def test_without_a_permit(self):
        self.refused(lambda: self.permits().take("build"), "нет разрешения на сборку")
        self.refused(lambda: self.permits().left("build"), "нет разрешения")
        self.refused(lambda: self.permits().take("review"), "вид")

    def test_a_plan_permit_does_not_run_tasks(self):
        box = self.granted("plan")
        self.refused(lambda: box.take("build"), "только разрешение на планирование", "на сборку")
        box.take("plan")

    def test_a_permit_of_another_run(self):
        self.granted()
        self.refused(lambda: self.permits(OTHER).take("build"), "другому прогону")
        self.refused(lambda: self.permits(OTHER).left("build"), "другому прогону")

    def test_expired(self):
        box = self.granted()
        self.now += 2 * 3600
        self.refused(lambda: box.take("build"), "срок")

    def test_runs_and_an_unfinished_one_stays_spent_after_a_restart(self):
        box = self.granted(runs=2, usd=100)
        box.take("build")                                    # IDE упала, не закрыв
        box = self.permits()
        self.assertEqual(box.left("build")["runs"], 1)
        box.close(box.take("build"), permits.Usage(1, 0.1, 1))
        self.refused(lambda: box.take("build"), "кончились запуски")

    def test_minutes_tokens_and_money(self):
        for usage, word in ((permits.Usage(1, 0.1, 600), "кончились минуты"),
                            (permits.Usage(1000, 0.1, 1), "кончились токены"),
                            (permits.Usage(1, 10.0, 1), "кончилась сумма")):
            box = self.granted()
            box.close(box.take("build"), usage)
            self.refused(lambda: box.take("build"), word)
            self.assertEqual(self.permits().left("build")["runs"], 2)

    def test_no_money_for_even_a_cent(self):
        box = self.granted(usd=0.012)
        self.refused(lambda: box.take("build"), "сумма")

    def test_grant_takes_only_positive_numbers(self):
        box = self.permits()
        for field, value in (("runs", 0), ("runs", 1.5), ("runs", True), ("runs", "3"), ("minutes", -1),
                             ("tokens", 0), ("usd", float("nan")), ("usd", float("inf")), ("usd", None),
                             ("hours", 0)):
            self.refused(lambda: box.grant("build", **dict(GOOD, **{field: value})))
        self.refused(lambda: box.grant("everything", **GOOD), "вид")
        self.assertFalse((self.folder / "permits.json").exists())


class Spending(Case):
    def test_the_budget_is_80_percent_of_what_is_left_and_an_open_launch_holds_it(self):
        box = self.granted()
        first = box.take("build")
        self.assertEqual((first.usd, first.kind, first.seconds), (8.0, "build", 600))
        second = box.take("build")                           # первый не закрыт: его 8 долларов считаются занятыми
        self.assertEqual(second.usd, 1.6)
        box.close(first, permits.Usage(100, 1.0, 60))
        left = box.left("build")
        self.assertEqual((left["runs"], left["usd"], left["tokens"], left["minutes"], left["no_data"]),
                         (1, 10 - 1.0 - 1.6, 900, 9, 1))

    def test_the_time_of_a_launch_ends_with_the_permit(self):
        box = self.granted(hours=0.1)
        self.now += 300
        self.assertAlmostEqual(box.take("build").seconds, 60, places=3)

    def test_unknown_usage_is_counted_as_no_data(self):
        box = self.granted()
        box.close(box.take("build"), permits.Usage(None, None, 30))
        box.close(box.take("build"), None)
        left = box.left("build")
        self.assertEqual((left["usd"], left["tokens"], left["no_data"], left["minutes"]), (10, 1000, 2, 9.5))

    def test_a_started_launch_without_a_sum_keeps_its_limit_and_one_never_started_costs_nothing(self):
        box = self.granted(runs=6)
        for usage, left in ((permits.Usage(5, None, 1), 2.0), (None, 0.4)):
            launch = box.take("build")
            launch.use()
            box.close(launch, usage)
            self.assertAlmostEqual(box.left("build")["usd"], left)
        box.close(box.take("build"), None)                   # не начинался: модель не вызывалась
        self.assertAlmostEqual(box.left("build")["usd"], 0.4)

    def test_a_launch_closed_by_another_process_counts_as_started(self):
        box = self.granted()
        launch = box.take("build")
        permits._OPEN.clear()                                # IDE перезапустилась и не знает, начинался ли он
        box.close(launch, None)
        self.assertAlmostEqual(box.left("build")["usd"], 2.0)

    def test_a_launch_is_closed_once(self):
        box = self.granted()
        launch = box.take("build")
        box.close(launch, permits.Usage(10, 1.0, 1))
        box.close(launch, permits.Usage(10, 1.0, 1))
        self.assertEqual(box.left("build")["tokens"], 990)

    def test_a_new_permit_replaces_the_old_one_and_an_old_launch_adds_nothing(self):
        box = self.granted()
        old = box.take("build")
        box.grant("build", **GOOD)
        box.close(old, permits.Usage(500, 5.0, 100))
        left = box.left("build")
        self.assertEqual((left["runs"], left["tokens"], left["usd"]), (3, 1000, 10))


class Unpriced(Case):
    """Запуск без цены (DSH): доллары не удерживаются, не списываются и не мешают взять запуск."""

    def test_an_unpriced_launch_holds_no_money_and_ignores_an_empty_sum(self):
        box = self.granted(runs=5)
        box.close(box.take("build"), permits.Usage(1, 10.0, 1))           # сумма кончилась
        self.refused(lambda: box.take("build"), "кончилась сумма")
        launch = box.take("build", priced=False)
        self.assertIsNone(launch.usd)
        self.assertEqual((launch.kind, launch.seconds > 0), ("build", True))
        self.assertEqual(box.held(), 0)
        self.assertEqual(self.file()["build"]["launches"][launch.ident]["usd"], 0)
        launch.use()                                                      # он годится для запуска, как и обычный

    def test_closing_an_unpriced_launch_writes_zero_dollars_whatever_the_usage_says(self):
        box = self.granted()
        launch = box.take("build", priced=False)
        self.assertIsNone(box.close(launch, permits.Usage(40, 3.0, 5), priced=False))
        record = self.file()["build"]["launches"][launch.ident]
        self.assertEqual((record["usd"], record["tokens"], record["seconds"], record["closed"]), (0, 40, 5, True))
        left = box.left("build")
        self.assertEqual((left["usd"], left["tokens"], left["runs"]), (10, 960, 2))

    def test_an_unpriced_launch_cut_short_or_forgotten_leaves_nothing_held(self):
        box = self.granted()
        for forget in (False, True):
            launch = box.take("build", priced=False)
            launch.use()
            if forget:
                permits._OPEN.clear()                                     # IDE перезапустилась
            self.assertIsNone(box.close(launch, None, priced=False))
            self.assertEqual((box.held(), box.left("build")["usd"]), (0, 10))
        self.assertEqual(box.left("build")["no_data"], 2)                 # токенов не знаем — «нет данных», не ноль

    def test_the_other_limits_still_hold_for_an_unpriced_launch(self):
        box = self.granted(runs=1)
        box.take("build", priced=False)
        self.refused(lambda: box.take("build", priced=False), "кончились запуски")
        box = self.granted("plan", tokens=5)
        box.close(box.take("plan", priced=False), permits.Usage(5, None, 1), priced=False)
        self.refused(lambda: box.take("plan", priced=False), "кончились токены")
        self.refused(lambda: self.permits(OTHER).take("build", priced=False), "другому прогону")

    def test_the_default_is_priced_as_before(self):
        box = self.granted()
        launch = box.take("build")
        self.assertEqual(launch.usd, 8.0)
        self.assertEqual(box.close(launch, permits.Usage(1, 2.5, 1)), 2.5)
        self.assertEqual(box.left("build")["usd"], 7.5)


class Launches(Case):
    def test_a_launch_is_used_once_and_only_one_that_was_taken(self):
        box = self.granted()
        launch = box.take("build")
        twin = permits.Launch(*launch)
        self.assertFalse(launch.used)
        launch.use()
        for again in (launch, twin, permits.Launch("x", "build", 1.0, 60)):
            self.assertTrue(again.used)
            self.refused(again.use, "использован")

    def test_a_taken_launch_cannot_be_rewritten(self):
        box = self.granted()
        launch = box.take("build")
        for forged in (launch._replace(usd=1000.0), launch._replace(kind="plan"), launch._replace(seconds=10**6)):
            self.refused(forged.use, "использован")
        launch.use()

    def test_a_closed_launch_cannot_be_used(self):
        box = self.granted()
        launch = box.take("build")
        box.close(launch, None)
        self.refused(launch.use)

    def test_a_launch_of_a_dead_process_is_good_for_nothing(self):
        self.granted()
        code = ("import sys; sys.path.insert(0, %r); import permits; "
                "print(permits.Permits(%r, %r, clock=lambda: %r).take('build').ident)"
                % (str(ROOT / "ide"), str(self.folder), RUN, self.now))
        ident = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout.strip()
        self.assertIn(ident, self.file()["build"]["launches"])
        self.assertTrue(permits.Launch(ident, "build", 8.0, 600).used)

    def test_the_launch_is_on_disk_before_it_is_given(self):
        box = self.granted()
        launch = box.take("build")
        self.assertIn(launch.ident, self.file()["build"]["launches"])

    def test_a_write_that_fails_gives_no_launch_and_keeps_the_old_file(self):
        box = self.granted()
        before = (self.folder / "permits.json").read_bytes()
        with mock.patch.object(permits.state_io, "replace_with_retry", side_effect=OSError("занят")):
            self.refused(lambda: box.take("build"), "не записан")
        self.assertEqual((self.folder / "permits.json").read_bytes(), before)
        self.assertEqual(box.left("build")["runs"], 3)

    def test_two_takers_of_the_last_run_get_one(self):
        self.granted(runs=1)
        got, refused = [], []

        def take():
            try:
                got.append(self.permits().take("build"))
            except permits.PermitError as exc:
                refused.append(str(exc))
        threads = [threading.Thread(target=take) for _ in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(30)
        self.assertEqual((len(got), len(refused)), (1, 7), refused)

    def test_a_spoiled_file_refuses_until_the_user_grants_anew(self):
        box = self.granted()
        for content in ("{", "[]", '{"build": {"run": "%s"}}' % RUN, '{"build": 5}'):
            (self.folder / "permits.json").write_text(content, encoding="utf-8")
            self.refused(lambda: box.take("build"), "испорчен")
        (self.folder / "permits.json").write_text("{", encoding="utf-8")
        box.grant("build", **GOOD)
        box.take("build")


class Home(Case):
    def test_the_folder_of_a_project_is_outside_it_and_its_own(self):
        first, second = self.top / "one", self.top / "two"
        first.mkdir()
        second.mkdir()
        self.assertEqual(home.folder(first), home.folder(str(first) + os.sep))
        self.assertNotEqual(home.folder(first), home.folder(second))
        self.assertEqual(home.folder(first).parent, self.top / "shopfloor" / "ide")
        if os.name == "nt":
            self.assertEqual(home.folder(first), home.folder(str(first).upper()))

    def close_folders(self, *lines, encoding="utf-8"):
        home.closed_file().parent.mkdir(parents=True, exist_ok=True)
        home.closed_file().write_text("".join(x + "\n" for x in lines), encoding=encoding)

    def test_the_closed_list_is_empty_until_the_user_writes_it(self):
        project = self.top / "work"
        project.mkdir()
        self.assertEqual(home.closed(project), [])
        self.assertFalse(home.closed_file().exists())

    def test_a_listed_folder_and_everything_inside_it_is_closed_and_a_namesake_is_not(self):
        work, inner, sibling = self.top / "work", self.top / "work" / "a" / "b", self.top / "work-new"
        inner.mkdir(parents=True)
        sibling.mkdir()
        self.close_folders("", '"%s"' % work, encoding="utf-8-sig")       # так пишут Блокнот и «копировать путь»
        for project in (work, inner):
            self.assertEqual(home.closed(project), [str(work)], project)
        for project in (sibling, self.top):
            self.assertEqual(home.closed(project), [], project)
        if os.name == "nt":
            self.close_folders(str(work).upper().replace("\\", "/"))
            self.assertTrue(home.closed(inner))

    def test_a_list_that_cannot_be_understood_is_an_error_not_an_open_door(self):
        project = self.top / "work"
        project.mkdir()
        self.close_folders("work")
        with self.assertRaisesRegex(ValueError, "полный путь"):
            home.closed(project)
        home.closed_file().write_bytes("C:\\Работа".encode("cp1251"))
        with self.assertRaisesRegex(ValueError, "utf-8"):
            home.closed(project)


if __name__ == "__main__":
    unittest.main()
