"""Пределы по входу в Claude и лимит подписки (ADR 0038). Временные папки, поддельный claude, модели не вызываются.

Запуск:  python -m unittest discover -s tests -p test_ide_limits.py
"""
import sys
import threading
import unittest
from pathlib import Path

import test_ide_engine as t
import test_ide_executors as x
import test_ide_plan as p

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ide"))
import quota  # noqa: E402
import forecast  # noqa: E402
import permits  # noqa: E402

PLAN_LOGIN = {"loggedIn": True, "authMethod": "claude.ai"}
NOW = 1_900_000_000
RESET = 4_000_000_000                       # далеко впереди любых часов теста
CARD = "Сброс:"                             # все карточки лимита
OVERAGE = "доплату сверх подписки"


def rate(status="allowed", **more):
    return {"rate": dict({"status": status, "resetsAt": RESET, "rateLimitType": "five_hour"}, **more)}


REFUSED = [rate("rejected"), {"result": {"subtype": "success", "is_error": True, "result": "You've hit your limit"}}]


class Event(unittest.TestCase):
    def test_only_the_known_fields_of_the_right_type_are_taken(self):
        event = {"type": "rate_limit_event", "rate_limit_info": {
            "status": "allowed", "utilization": 0.4, "resetsAt": "soon", "isUsingOverage": 1, "secretField": "x",
            "rateLimitType": "five_hour", "overageStatus": None}}
        self.assertEqual(quota.fields(event), {"status": "allowed", "utilization": 0.4, "rateLimitType": "five_hour"})
        for bad in ({}, {"rate_limit_info": []}, {"rate_limit_info": {"utilization": 0.1}}, None):
            self.assertIsNone(quota.fields(bad), bad)

    def test_without_a_share_there_is_no_data_and_percent_and_milliseconds_are_understood(self):
        rows = [{"status": "allowed", "rateLimitType": "seven_day", "seen": NOW},
                {"status": "allowed", "rateLimitType": "five_hour", "utilization": 25, "resetsAt": RESET * 1000,
                 "seen": NOW}]
        five, week = quota.view(rows, NOW)
        self.assertEqual((five["left"], five["resets"], week["left"], week["resets"]), (75, RESET, None, None))

    def test_after_the_reset_the_old_value_is_not_current(self):
        rows = [{"status": "rejected", "resetsAt": NOW - 1, "seen": NOW - 100}]
        self.assertTrue(quota.view(rows, NOW)[0]["stale"])
        self.assertIsNone(quota.concern(rows, 10, NOW))
        self.assertEqual(quota.concern(rows, 10, NOW - 50)[0], "rejected")

    def test_what_stops_a_launch(self):
        row = lambda **more: [dict({"status": "allowed", "seen": NOW}, **more)]
        for rows, kind in ((row(utilization=0.95), "reserve"), (row(utilization=0.9), None),
                           (row(utilization=0.901), "reserve"), (row(status="allowed_warning"), "warning"),
                           (row(status="allowed_warning", utilization=0.5), None), (row(), None),
                           (row(status="rejected"), "rejected"),
                           (row(status="rejected", overageStatus="allowed"), None)):
            found = quota.concern(rows, 10, NOW)
            self.assertEqual(found and found[0], kind, rows)
        self.assertIsNone(quota.concern(row(utilization=0.95), 0, NOW))       # резерв выключен

    def test_when_the_extra_charge_is_running(self):
        for row, running in (({"status": "allowed", "isUsingOverage": True}, True),
                             ({"status": "allowed", "overageStatus": "allowed"}, False),       # доступна, но не идёт
                             ({"status": "allowed", "rateLimitType": "overage"}, True),
                             ({"status": "rejected", "rateLimitType": "overage"}, False),
                             ({"status": "rejected", "overageStatus": "allowed_warning"}, True)):
            self.assertEqual(quota.overage(row), running, row)


class Money(x.Case):
    """Предел в долларах — только у входа по ключу."""

    def grant(self, money, **more):
        held = permits.Permits(self.top / "p", "r", money=money)
        held.grant("build", runs=2, minutes=5, tokens=100, hours=1, **more)
        return held

    def test_a_subscription_permit_has_no_dollars_and_keeps_the_other_limits(self):
        held = self.grant(False)
        self.assertIsNone(held.left("build")["usd"])
        launch = held.take("build")
        self.assertIsNone(launch.usd)
        self.assertIsNone(held.close(launch, permits.Usage(7, 0.2, 1)))
        self.assertEqual((held.left("build")["runs"], held.left("build")["tokens"], held.held()), (1, 93, 0))

    def test_a_key_needs_dollars(self):
        with self.assertRaisesRegex(permits.PermitError, "долларов"):
            self.grant(True)
        self.grant(False)                                                  # выдано по подписке, вошли по ключу
        with self.assertRaisesRegex(permits.PermitError, "предела в долларах"):
            permits.Permits(self.top / "p", "r").take("build")

    def test_a_launch_stopped_by_the_limit_is_not_counted(self):
        held = self.grant(False)
        held.close(held.take("build"), permits.Usage(5, None, 1), free=True)
        self.assertEqual((held.left("build")["runs"], held.left("build")["tokens"]), (2, 95))

    def test_the_login_decides_the_budget_flag(self):
        for auth, billing in ((PLAN_LOGIN, "subscription"), ({"loggedIn": True, "authMethod": "oauth_token"}, "subscription"),
                              ({"loggedIn": True, "authMethod": "api_key"}, "key"),
                              ({"loggedIn": True, "authMethod": "third_party"}, "key"), ({"loggedIn": True}, "key")):
            with self.subTest(auth):
                self.fake.scenario(auth=auth)
                self.assertEqual(self.executor().probe().billing, billing)
                launch = self.take()
                self.run_task(launch=launch)
                self.permits.close(launch, None)
                self.assertEqual("--max-budget-usd" in self.fake.sessions()[0]["args"], billing == "key")

    def test_a_key_launch_without_dollars_does_not_start(self):
        held = self.grant(False)
        launch = held.take("build")
        with self.assertRaisesRegex(permits.PermitError, "долларах"):
            self.run_task(launch=launch)                                   # поддельный claude «вошёл по ключу»
        self.assertEqual(self.fake.sessions(), [])

    def run_limited(self, seen, *steps, stop_on_overage=True):
        self.fake.scenario(auth=PLAN_LOGIN, steps=list(steps))
        held = self.grant(False)
        return self.executor().run(self.task(), held.take("build"), None, self.lines.append, threading.Event(),
                                   on_rate=lambda row: seen.append(row) or stop_on_overage and quota.overage(row))

    def test_an_event_with_a_share_and_without_is_passed_on(self):
        seen = []
        outcome = self.run_limited(seen, rate(utilization=0.4, nothing="new"), rate(), {"result": {}})
        self.assertEqual(outcome.ended, "done")
        self.assertEqual([row.get("utilization") for row in seen], [0.4, None])
        self.assertNotIn("nothing", seen[0])

    def test_a_refused_turn_ends_as_the_limit_and_not_as_a_crash(self):
        self.assertEqual(self.run_limited([], *REFUSED).ended, "rate")

    def test_the_extra_charge_interrupts_the_turn(self):
        outcome = self.run_limited([], rate(isUsingOverage=True), {"interrupt": {}})
        self.assertEqual(outcome.ended, "overage")
        self.assertTrue(self.fake.calls("interrupted"))


class Build(t.Case):
    """Сборка по подписке: что спрашивается и что остаётся."""

    def by_plan(self, first=(), **more):
        self.plan({1: [list(first) or t.work(1)] + [t.work(1)], 2: [t.work(2)]}, auth=PLAN_LOGIN, **more)

    def test_no_dollar_limit_in_the_build(self):
        self.by_plan()
        self.assertEqual(self.run_ide(), 0, self.human.output())
        self.assertEqual(self.statuses(), ["done", "done"])
        self.assertEqual([c for c in self.claude.sessions() if "--max-budget-usd" in c["args"]], [])
        self.assertNotIn("Долларов", " ".join(self.human.asked))
        self.assertIn("примерно по ценам API", self.human.output())
        self.assertEqual({r["billing"] for r in self.rows("start")}, {"subscription"})

    def test_a_reached_limit_continues_the_same_session_and_is_not_a_failure(self):
        self.by_plan(REFUSED)
        self.assertEqual(self.run_ide({CARD: "продолжить"}), 0, self.human.output())
        self.assertEqual(self.statuses(), ["done", "done"])
        asked = " ".join(self.human.asked)
        self.assertIn("Лимит подписки кончился", asked)
        self.assertNotIn("Повторить", asked)
        resumed = [c["args"][c["args"].index("--resume") + 1] for c in self.claude.sessions() if "--resume" in c["args"]]
        self.assertEqual(resumed, ["fake-session-1"])
        self.assertEqual(self.rows("rate")[0]["status"], "rejected")
        left = permits.Permits(self.engine.home, self.engine.run_id, money=False).left("build")
        self.assertEqual(self.engine.left["runs"], left["runs"])
        self.assertEqual(len(self.rows("start")) - 1, sum(not v.get("free") for v in self.launches().values()))

    def launches(self):
        import json
        return json.loads(self.permit_file().read_text(encoding="utf-8"))["build"]["launches"]

    def test_waiting_keeps_the_ticket_and_the_session(self):
        self.by_plan(REFUSED)
        self.assertEqual(self.run_ide({CARD: "подождать сброса"}), 1)
        self.assertEqual(self.statuses(), ["in-progress", "pending"])
        self.assertIn("ждём сброса", self.human.output())
        self.assertEqual(self.rows("end")[-1]["session"], "fake-session-1")
        # после запуска IDE заново: сам не начинается, по кнопке идёт та же сессия
        self.claude.scenario(auth=PLAN_LOGIN, tickets={"01": [t.work(1)], "02": [t.work(2)]})
        self.assertEqual(self.run_ide({"в работе. Что делать": "продолжить", CARD: "продолжить"}), 0, self.human.output())
        self.assertIn("--resume", self.claude.sessions()[0]["args"])
        self.assertIn(CARD, " ".join(self.human.asked))

    def test_the_reserve_and_a_warning_without_a_share_ask_before_the_next_ticket(self):
        for name, event, why in (("резерв", rate(utilization=0.95), "меньше резерва (остаток 5%)"),
                                 ("близко", rate("allowed_warning"), "доля не сообщается")):
            with self.subTest(why):
                self.project = self.make(name)
                self.base = self.project / ".shopfloor"
                self.by_plan([event, *t.work(1)])
                self.assertEqual(self.run_ide({CARD: "подождать сброса"}), 1, self.human.output())
                self.assertEqual(self.statuses(), ["done", "pending"])
                self.assertIn(why, " ".join(self.human.asked))

    def test_the_extra_charge_only_after_a_separate_consent(self):
        self.by_plan([rate(isUsingOverage=True), {"interrupt": {}}])
        self.assertEqual(self.run_ide({OVERAGE: "разрешить доплату"}), 0, self.human.output())
        self.assertEqual(self.statuses(), ["done", "done"])
        self.assertEqual(" ".join(self.human.asked).count("Разрешить доплату"), 1)
        self.project = self.make("второй")
        self.base = self.project / ".shopfloor"
        self.by_plan([rate(isUsingOverage=True), {"interrupt": {}}])
        self.assertEqual(self.run_ide({OVERAGE: "остановить"}), 1, self.human.output())
        self.assertEqual(self.statuses(), ["in-progress", "pending"])


class Planner(p.Case):
    def test_a_limit_during_planning_asks_once_and_goes_on_in_the_same_session(self):
        self.turns(REFUSED, [p.ask_user(p.QUESTION), *p.SPEC_TURN], p.PLAN_TURN, auth=PLAN_LOGIN)
        self.rules.update({"Разрешить планирование": "Claude Sonnet, планирование, 10 запусков",
                           "Где хранить": "JSON", CARD: "продолжить"})
        self.done(self.begin())
        first = self.cards("Разрешить планирование")[0]["question"]
        self.assertNotIn("$", first)
        self.assertEqual(len(self.cards(CARD)), 1)
        self.assertEqual(self.cards("Продолжить "), [])                    # второй кнопки на то же самое нет
        self.assertEqual(self.resumed()[1], "fake-session-1")
        state = self.app.state()
        self.assertEqual((state["billing"], state["rate"][0]["status"], state["reserve"]), ("subscription", "rejected", 10))


class Window(p.Case):
    def test_the_reserve_is_named_in_the_window_and_checked(self):
        for wrong in (-1, 101, "5", None, 1.5):
            self.assertEqual(self.app.action("reserve", {"reserve": wrong}), {"ok": False, "error": "bad-request"}, wrong)
        self.assertEqual(self.app.action("reserve", {"reserve": 25}), {"ok": True})
        self.assertEqual(self.app.state()["reserve"], 25)



class Forecast(unittest.TestCase):
    """Прогноз по журналу прошлых сборок: только числа, класс и модель."""

    @staticmethod
    def rows(run, ticket, model, difficulty="mechanical", role="executor", tokens=100, seconds=60, usd=0.5, built=True):
        launch = "%s-%s-%s" % (run, ticket, role)
        found = [{"event": "start", "run": run, "ticket": ticket, "launch": launch, "model": model, "role": role,
                  "difficulty": difficulty},
                 {"event": "end", "run": run, "ticket": ticket, "launch": launch, "tokens": tokens, "seconds": seconds,
                  "usd": usd}]
        return found + ([{"event": "built", "run": run, "ticket": ticket}] if built else [])

    def history(self, count):
        rows = []
        for n in range(count):
            rows += self.rows("r%d" % n, "01", "haiku", tokens=100 + n, usd=1.0 + n)
            rows += self.rows("r%d" % n, "planner", "sonnet", None, "planner", 10, 30, 0.1, built=False)
            rows.append({"event": "landed", "run": "r%d" % n})
        return forecast.samples(rows)

    def table(self, tickets, tasks, other):
        return {row["model"]: row for row in forecast.build(tickets, tasks, other)}

    def test_with_history_the_spread_and_the_count_are_shown(self):
        ahead = [("mechanical", "haiku"), ("mechanical", "haiku")]
        rows = self.table(ahead, *self.history(3))
        self.assertEqual((rows["plan"]["state"], rows["plan"]["count"]), ("ok", 3))
        self.assertEqual((rows["plan"]["tokens"], rows["plan"]["minutes"], rows["plan"]["usd"]),
                         ([200, 204], [2.0, 2.0], [2.0, 6.0]))
        self.assertEqual(rows["haiku"]["usd"], rows["plan"]["usd"])
        self.assertEqual((rows["sonnet"]["state"], rows["sonnet"]["usd"], rows["sonnet"]["count"]), ("none", None, 0))
        self.assertEqual((rows["overhead"]["state"], rows["overhead"]["tokens"]), ("ok", [10, 10]))

    def test_without_history_there_is_no_number(self):
        rows = self.table([("mechanical", "haiku")], [], [])
        self.assertEqual({(r["state"], r["usd"], r["count"]) for r in rows.values()}, {("none", None, 0)})
        few = self.table([("mechanical", "haiku")], *self.history(2))
        self.assertEqual((few["plan"]["state"], few["plan"]["usd"], few["plan"]["count"]), ("few", None, 2))
        other = self.table([("complex", "haiku")], *self.history(3))            # другого класса не подставляется
        self.assertEqual(other["plan"]["state"], "none")

    def test_old_rows_and_incomplete_spend_are_not_counted(self):
        rows = [r for r in self.rows("a", "01", "haiku")]
        del rows[0]["role"]                                                    # журнал прежней версии
        rows += self.rows("b", "01", "haiku", usd=None)
        rows += self.rows("c", "01", "haiku", built=False)                     # таск не посажен
        self.assertEqual(forecast.samples(rows), ([], []))


class History(t.Case):
    def test_a_build_leaves_what_the_forecast_needs_and_nothing_else_is_taken(self):
        self.assertEqual(self.run_ide(), 0, self.human.output())
        tasks, other = forecast.history()                   # HOME и SHOPFLOOR_HOME подменены: только этот прогон
        self.assertEqual([(d, m) for d, m, _ in tasks], [("mechanical", "haiku")] * 2)
        self.assertTrue(all(used["tokens"] == 7 and used["usd"] == 0.5 and used["minutes"] > 0 for *_, used in tasks))
        self.assertEqual(other, [])                                            # сданной сборки ещё нет
        self.assertNotIn("проект", str((tasks, other)))


if __name__ == "__main__":
    unittest.main()
