"""Таблица плана в окне (история 16): строки, смена модели у неначатого таска, запуск с пределами.

Запуск:  python -m unittest discover -s tests -p test_ide_table.py
"""
import json
import os
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import test_ide_engine as t
import test_ide_web as w

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ide"))
import engine  # noqa: E402
import views  # noqa: E402
from executors import claude  # noqa: E402

LIMITS = {"runs": 7, "minutes": 40, "tokens": 900000, "usd": 3.5, "hours": 2}


class Table(t.Case):
    open_window, person, build, finished, output, question = (
        w.Window.open_window, w.Window.person, w.Window.build, w.Window.finished, w.Window.output, w.Window.question)

    def setUp(self):
        super().setUp()
        t.ide_fakes.no_review(self)
        self.open_window()

    def settle(self):
        old = time.time() - t.LATER                              # план записан давно: чат закрыт
        os.utime(self.base / "state.js", (old, old))

    def route(self, ticket="02", model="sonnet", effort="high"):
        return self.client.post("/api/action", name="route", ticket=ticket, model=model, effort=effort)

    def row(self, ident):
        return next(x for x in self.client.state()["tickets"] if x["id"] == ident)

    def launched(self, ident):
        return [r["model"] for r in self.rows("start") if r["ticket"] == ident]

    def test_the_rows_say_who_does_and_checks_what_and_why(self):
        first, second = views.plan_rows(str(self.project))
        self.assertEqual(first, {"id": "01", "title": "Таск 1", "status": "pending", "difficulty": "mechanical",
                                 "model": "haiku", "effort": "high", "advised_model": "haiku",
                                 "advised_effort": "high", "reviewer": "sonnet", "reason": "типовая задача"})
        self.assertEqual(second["reviewer"], "")
        state = self.client.state()
        self.assertEqual(state["choices"], {"models": ["haiku", "sonnet"],
                                            "efforts": ["low", "medium", "high", "xhigh", "max"]})
        self.assertEqual(sorted(state["limits"]), sorted(LIMITS))
        self.assertIsNone(state["tickets"][0]["pending"])

    def test_a_change_is_kept_and_the_advice_stays(self):
        self.settle()
        self.assertEqual(self.route(), (200, {"ok": True}))
        row = self.row("02")
        self.assertEqual((row["model"], row["effort"], row["advised_model"], row["pending"]),
                         ("sonnet", "high", "haiku", None))
        self.assertEqual(self.ticket("02")["routing"]["model"], "sonnet")
        self.open_window()                                       # новое окно и перезагрузка страницы
        self.assertEqual(self.row("02")["model"], "sonnet")
        self.person()
        self.build()
        self.assertEqual(self.finished()["code"], 0, self.output())
        self.assertEqual((self.launched("01"), self.launched("02")), (["haiku"], ["sonnet"]))

    def test_only_haiku_and_sonnet_with_known_efforts(self):
        self.settle()
        before = (self.base / "state.js").read_bytes()
        for bad in ({"model": "opus"}, {"model": "fable"}, {"effort": "ultra"}, {"ticket": "9;"}, {"model": None}):
            self.assertEqual(self.route(**bad), (409, {"ok": False, "error": "bad-request"}), bad)
        self.assertEqual(self.route(ticket="07")[1]["error"], "started")
        self.assertEqual((self.base / "state.js").read_bytes(), before)

    def test_a_fresh_write_of_a_chat_refuses_the_change(self):
        self.app.clock = time.time                               # state.js только что записан «чатом»
        status, reply = self.route()
        self.assertEqual(status, 409, reply)
        self.assertIn("state.js только что менял", reply["error"])
        self.assertIsNone(self.row("02")["pending"])

    def test_a_change_while_the_executor_works_waits_for_the_check_and_stops_nothing(self):
        self.settle()
        self.person({"Брать следующий": None})                   # карточку закрывает тест
        seen, real = [], claude.Claude.run

        def run(executor, task, launch, **hooks):
            if task.prompt.startswith("Таск 01."):
                before = (self.base / "state.js").read_bytes()
                seen.append((self.route(), self.row("02")["pending"], self.row("02")["model"],
                             (self.base / "state.js").read_bytes() == before, self.route("01")[1]["error"]))
            return real(executor, task, launch, **hooks)
        with mock.patch.object(claude.Claude, "run", run):
            self.build()
            number = self.question("Брать следующий")
            row = self.row("02")                                 # сверено: записано, не дожидаясь старта
            self.client.post("/api/answer", card=number, value="да")
            self.assertEqual(self.finished()["code"], 0, self.output())
        self.assertEqual(seen, [((200, {"ok": True}), {"model": "sonnet", "effort": "high"}, "haiku", True, "started")])
        self.assertEqual((row["model"], row["pending"]), ("sonnet", None))
        self.assertEqual(self.launched("02"), ["sonnet"])
        self.assertEqual(self.statuses(), ["done", "done"])

    def test_a_change_at_the_start_is_either_taken_or_refused(self):
        self.settle()
        self.person()
        replies, threads = [], []
        real = engine.run_moves.move_ticket

        def move(base, ids, act, **fields):
            if act == "start" and ids == ["02"]:
                threads.append(threading.Thread(target=lambda: replies.append(self.route()), daemon=True))
                threads[0].start()
                time.sleep(0.5)                                  # правка пришла, пока таск берётся
            return real(base, ids, act, **fields)
        with mock.patch.object(engine.run_moves, "move_ticket", move):
            self.build()
            self.assertEqual(self.finished()["code"], 0, self.output())
        threads[0].join(20)
        self.assertEqual(replies, [(409, {"ok": False, "error": "started"})])
        self.assertEqual(self.launched("02"), ["haiku"])
        self.assertNotIn("routing", self.ticket("02"))

    def test_limits_over_the_ceiling_do_not_reach_the_permit(self):
        self.settle()
        self.permit_file().parent.mkdir(parents=True, exist_ok=True)
        self.permit_file().write_text("{}", encoding="utf-8")
        for key, top in engine.CEILING.items():
            for value in (10 ** 400, 1e308, top + 1):
                if value == 1e308 and key in ("runs", "tokens"):
                    value = int(value)
                status, reply = self.client.post("/api/action", name="build", limits=dict(LIMITS, **{key: value}))
                self.assertEqual((status, reply["error"]), (409, "bad-request"), (key, value))
            self.assertTrue(w.serve._limits(dict(LIMITS, **{key: top})), key)
        self.assertEqual((self.permit_file().read_text(encoding="utf-8"), self.app.running), ("{}", False))
        asked = mock.Mock()                                       # и набранное на вопросы — путь консоли, без формы
        asked.human.form, asked._fields.return_value = None, engine.FIELDS
        asked.human.text.side_effect = ["1001", "1" + "0" * 400, "1000", "1e308", "", "", "", ""]
        self.assertEqual(engine.Engine._numbers(asked, LIMITS), dict(LIMITS, runs=1000))
        text = (w.PAGE / "strings.ru.js").read_text(encoding="utf-8")
        for top in engine.CEILING.values():                       # потолок назван и на экране
            self.assertIn("{:,}".format(top).replace(",", " "), text)

    def test_the_button_with_limits_is_the_permit_and_bad_limits_are_refused(self):
        self.settle()
        for bad in ({}, dict(LIMITS, runs=0), dict(LIMITS, usd="3"), dict(LIMITS, tokens=1.5),
                    {k: v for k, v in LIMITS.items() if k != "hours"}, dict(LIMITS, extra=1), 5, None):
            self.assertEqual(self.client.post("/api/action", name="build", limits=bad)[0], 409, bad)
        self.person()
        self.assertEqual(self.client.post("/api/action", name="build", limits=LIMITS)[0], 200)
        self.assertEqual(self.finished()["code"], 0, self.output())
        asked = " ".join(q for _, q in self.asked)
        self.assertNotIn("Запусков модели", asked)
        self.assertNotIn("Выдать разрешение", asked)
        permit = json.loads(self.permit_file().read_text(encoding="utf-8"))["build"]
        self.assertEqual({k: permit[k] for k in ("runs", "minutes", "tokens", "usd")},
                         {k: LIMITS[k] for k in ("runs", "minutes", "tokens", "usd")})


if __name__ == "__main__":
    unittest.main()
