"""Окно IDE (docs/ide/protocol.md): сервер, карточки, страница. Временные папки, поддельный claude, браузера нет.

Запуск:  python -m unittest discover -s tests -p test_ide_web.py
"""
import ast
import contextlib
import http.client
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
import urllib.parse
from pathlib import Path
from xml.etree import ElementTree

import ide_fakes
import test_ide_engine as t

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ide"))
import plan  # noqa: E402
import serve  # noqa: E402
import web  # noqa: E402

SIGN = {"План готов": plan.APPROVE["plan"],               # план из чата: без этой кнопки сборка не начинается
        "Новые пределы": json.dumps(dict.fromkeys(("runs", "minutes", "tokens", "usd", "hours"), ""))}   # вход по ключу
BAIT = "ghp_" + "Zz9Yy8Xx7W" * 4
KEYS = r"(?<![\w-])--(?:restore|return|project)\b"
TOKEN = "test-token-0123456789"
PAGE = ROOT / "ide" / "page"


def wait_for(check, timeout=60):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = check()
        if value:
            return value
        time.sleep(0.03)
    return check()


def aside(call, *args):
    """`call` в своём потоке → (поток, [итог])."""
    result = []

    def body():
        try:
            result.append(call(*args))
        except KeyboardInterrupt:
            result.append("прервано")
    thread = threading.Thread(target=body, daemon=True)
    thread.start()
    return thread, result


class Cards(unittest.TestCase):
    def setUp(self):
        self.hub = web.Hub()

    def card(self):
        return wait_for(lambda: [e for e in self.hub.since(0) if e["kind"] == "card"], 5)[-1]["data"]

    def closed(self):
        return [e["data"] for e in self.hub.since(0) if e["kind"] == "answered"]

    def test_one_answer_from_the_list_is_taken_once(self):
        thread, result = aside(self.hub.ask, "Согласен?", ["да", "нет"])
        number = self.card()["card"]
        self.assertFalse(self.hub.answer(number, "ага"))
        self.assertFalse(self.hub.answer(number + 1, "да"))
        self.assertTrue(self.hub.answer(number, "да"))
        self.assertFalse(self.hub.answer(number, "нет"))
        thread.join(5)
        self.assertFalse(self.hub.answer(number, "нет"))
        self.assertEqual(result, ["да"])
        self.assertEqual([(x["card"], x["value"]) for x in self.closed()], [(number, "да")])

    def test_words_may_be_empty_and_come_as_typed(self):
        for words in ("", "  своё  "):
            thread, result = aside(self.hub.text, "Сколько?")
            wait_for(lambda: self.hub.answer(self.card()["card"], words), 5)
            thread.join(5)
            self.assertEqual(result, [words])

    def test_a_question_of_the_agent_takes_options_and_own_words(self):
        question = {"question": "Где хранить?", "header": "База", "multiSelect": True,
                    "options": [{"label": "SQLite", "description": "файл"}, {"label": "Память"}]}
        thread, result = aside(self.hub.choose, question)
        card = self.card()
        self.assertEqual((card["type"], card["multi"], card["header"]), ("choose", True, "База"))
        self.assertEqual(card["options"], [{"label": "SQLite", "description": "файл"},
                                           {"label": "Память", "description": ""}])
        self.assertFalse(self.hub.answer(card["card"], "  "))
        self.assertTrue(self.hub.answer(card["card"], "SQLite, а потом решим"))
        thread.join(5)
        self.assertEqual(result, ["SQLite, а потом решим"])

    def test_questions_of_one_call_are_open_together_and_every_answer_is_told_at_once(self):
        told, questions = [], [{"question": "Вопрос %d" % n, "options": []} for n in range(4)]
        thread, result = aside(self.hub.survey, questions, lambda *pair: told.append(pair))
        cards = wait_for(lambda: (lambda c: c if len(c) == 4 else None)(
            [e["data"] for e in self.hub.since(0) if e["kind"] == "card"]), 5)
        for place in (2, 0):
            self.assertTrue(self.hub.answer(cards[place]["card"], "ответ %d" % place))
            wait_for(lambda: len(told) == (1 if place else 2), 5)
        self.assertEqual((told, result), ([(2, "ответ 2"), (0, "ответ 0")], []))
        for place in (3, 1):
            self.assertTrue(self.hub.answer(cards[place]["card"], "ответ %d" % place))
        thread.join(5)
        self.assertEqual(result, [["ответ %d" % n for n in range(4)]])
        self.assertEqual(self.hub.survey([]), [])

    def test_stop_drops_the_unanswered_of_several_questions(self):
        told = []
        thread, result = aside(self.hub.survey, [{"question": "а"}, {"question": "б"}], lambda *pair: told.append(pair))
        number = wait_for(lambda: self.card()["question"] == "б" and self.card()["card"], 5)
        self.hub.answer(number, "есть")
        wait_for(lambda: told, 5)
        self.hub.close()
        thread.join(5)
        self.assertEqual((result, told), (["прервано"], [(1, "есть")]))
        self.assertEqual([(x["card"], x["value"]) for x in self.closed()], [(number, "есть"), (number - 1, None)])
        self.assertEqual(self.hub.cards, {})

    def test_approval_is_the_button_or_a_remark_and_nothing_empty(self):
        docs = [{"title": "spec.md", "text": "текст " + BAIT}]
        for option, value in (("Утвердить", "Утвердить"), ("Утвердить", " нет, иначе "), (None, "Утвердить")):
            thread, result = aside(self.hub.approve, "Готово?", option, docs)
            card = wait_for(lambda: self.card()["card"] in self.hub.cards and self.card(), 5)
            self.assertEqual((card["type"], [o["label"] for o in card["options"]]), ("approve", [option] if option else []))
            self.assertEqual(card["docs"][0]["title"], "spec.md")
            self.assertNotIn(BAIT, json.dumps(card))
            self.assertFalse(self.hub.answer(card["card"], " "))
            self.assertTrue(self.hub.answer(card["card"], value))
            thread.join(5)
            self.assertEqual(result, [value])

    def test_only_auto_is_the_main_button_of_a_question(self):
        thread, result = aside(self.hub.ask, "Как?", ["Авто", "Спрашивать", "нет"])
        card = wait_for(lambda: self.card()["card"] in self.hub.cards and self.card(), 5)
        self.assertEqual([o.get("main", False) for o in card["options"]], [True, False, False])
        self.hub.answer(card["card"], "Авто")
        thread.join(5)
        self.assertEqual(result, ["Авто"])

    def test_new_limits_are_one_card_and_a_wrong_number_asks_again(self):
        said, me = [], types.SimpleNamespace(human=self.hub, say=None)
        me.say, me._form = said.append, lambda defaults: t.engine.Engine._form(me, defaults)
        me._fields = lambda: t.engine.FIELDS
        thread, done = aside(t.engine.Engine._numbers, me, t.engine.defaults({}))
        card = self.card()
        self.assertEqual((card["type"], card["send"], [f["name"] for f in card["options"]]),
                         ("form", "Принять пределы", ["runs", "minutes", "tokens", "usd", "hours"]))
        for wrong in ("1 2 3", "[]", "{}", json.dumps(dict.fromkeys(("runs", "minutes"), "1"))):
            self.assertFalse(self.hub.answer(card["card"], wrong), wrong)
        typed = {"runs": "0", "minutes": "", "tokens": "1 000", "usd": "2,5", "hours": ""}
        self.assertTrue(self.hub.answer(card["card"], json.dumps(typed)))
        wait_for(lambda: self.card()["card"] != card["card"])
        self.assertIn("Запусков модели — ", said[0])
        self.assertTrue(self.hub.answer(self.card()["card"], json.dumps(dict(typed, runs="4"))))
        thread.join(5)
        self.assertEqual(done[0], {"runs": 4, "minutes": 30.0, "tokens": 1000, "usd": 2.5, "hours": 24.0})
        self.assertIn("Запусков модели: 4; ", [e["data"]["value"] for e in self.hub.since(0) if e["kind"] == "answered"][-1])

    def test_what_was_said_before_a_question_is_on_its_card(self):
        self.hub.say("старое")
        self.hub.feed("Read: a.py")                      # модель пошла работать: прежнее к вопросу не относится
        self.hub.say("Изменилось: hooks")
        aside(self.hub.ask, "Принять?", ["принять"])
        self.assertEqual(self.card()["context"], ["Изменилось: hooks"])
        self.hub.answer(self.card()["card"], "принять")
        aside(self.hub.text, "Дальше?")
        wait_for(lambda: self.card()["type"] == "text", 5)
        self.assertEqual(self.card()["context"], [])
        self.hub.close()

    def test_only_the_missed_events_come_after_a_break(self):
        numbers = [self.hub.emit("say", {"text": str(n)}) for n in range(4)]
        self.assertEqual(numbers, sorted(set(numbers)))
        self.assertEqual([e["data"]["text"] for e in self.hub.since(numbers[1])], ["2", "3"])
        self.assertEqual(self.hub.since(numbers[-1]), [])
        with self.assertRaises(ValueError):
            self.hub.emit("неизвестное", {})

    def test_secrets_and_control_characters_are_hidden_but_the_option_stays_itself(self):
        option = "взять " + BAIT
        thread, result = aside(self.hub.ask, "Ключ %s\x1b[2J?" % BAIT, [option, "нет"])
        card = self.card()
        self.assertTrue(self.hub.answer(card["card"], card["options"][0]["label"]))
        thread.join(5)
        self.assertEqual(result, [option])
        self.hub.say("password=" + "a1" * 20)
        dump = json.dumps(self.hub.since(0), ensure_ascii=False)
        self.assertNotIn(BAIT, dump)
        self.assertNotIn("a1a1a1", dump)
        self.assertNotIn("\x1b", card["question"])

    def test_stop_ends_the_wait_and_the_next_run_asks_again(self):
        thread, result = aside(self.hub.ask, "q", ["да"])
        number = self.card()["card"]
        self.hub.close()
        thread.join(5)
        self.assertEqual(result, ["прервано"])
        self.assertEqual(self.closed()[-1], {"card": number, "value": None})
        self.assertFalse(self.hub.answer(number, "да"))
        thread, result = aside(self.hub.text, "q")                   # остановлено: новых карточек нет
        thread.join(5)
        self.assertEqual(result, ["прервано"])
        self.hub.open()
        thread, result = aside(self.hub.text, "снова")
        wait_for(lambda: self.hub.answer(self.card()["card"], "ок"), 5)
        thread.join(5)
        self.assertEqual(result, ["ок"])


class Client:
    """Браузер глазами сервера: свои Host, Origin и токен."""

    def __init__(self, port, token=TOKEN):
        self.port, self.token, self.seen = port, token, []        # seen — всё, что сервер прислал

    def call(self, method, path, body=None, token=True, raw=None, **headers):
        host = "127.0.0.1:%d" % self.port
        sent = {"Host": host}
        if method == "POST":
            sent.update({"Origin": "http://" + host, "Content-Type": "application/json"})
        sent.update({k.replace("_", "-"): v for k, v in headers.items()})
        data = raw if raw is not None else json.dumps(body).encode() if body is not None else None
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        try:
            conn.putrequest(method, path + ("?t=" + (self.token if token is True else token) if token else ""),
                            skip_host=True, skip_accept_encoding=True)
            for name, value in dict({"Content-Length": str(len(data))} if data is not None else {}, **sent).items():
                if value is not None:
                    conn.putheader(name, value)
            conn.endheaders(data)
            r = conn.getresponse()
            text = r.read().decode("utf-8")
            self.seen.append(text)
            return r.status, text, r.headers
        finally:
            conn.close()

    def state(self):
        return json.loads(self.call("GET", "/api/state")[1])

    def post(self, path, **body):
        status, text, _ = self.call("POST", path, body)
        return status, json.loads(text)

    def events(self, last=None):
        """События одно за другим, пока соединение открыто."""
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        with contextlib.closing(conn):
            conn.request("GET", "/api/events?t=" + self.token, headers={"Last-Event-ID": str(last)} if last else {})
            r = conn.getresponse()
            assert r.status == 200 and r.headers.get_content_type() == "text/event-stream", r.status
            ident = None
            while True:
                line = r.readline().decode("utf-8")
                if not line:
                    return
                self.seen.append(line)
                if line.startswith("id: "):
                    ident = int(line[4:])
                elif line.startswith("data: "):
                    event = json.loads(line[6:])
                    assert event["seq"] == ident, line
                    yield event


class FakeApp:
    def __init__(self):
        self.calls = []

    def state(self):
        return {"project": "p", "why": "ключ " + BAIT}

    def action(self, name, data):
        self.calls.append((name, data))
        return {"ok": name == "build", "error": None if name == "build" else "idle"}


class Door(unittest.TestCase):
    def setUp(self):
        self.hub, self.app, self.err = web.Hub(), FakeApp(), io.StringIO()
        redirect = contextlib.redirect_stderr(self.err)
        redirect.__enter__()
        self.addCleanup(redirect.__exit__, None, None, None)
        self.server = web.make_server(self.hub, self.app, TOKEN)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.client = Client(self.server.server_port)

    def status(self, *args, **kw):
        return self.client.call(*args, **kw)[0]

    def test_it_listens_on_this_computer_only(self):
        self.assertEqual(self.server.server_address[0], "127.0.0.1")

    def test_data_needs_the_token_and_our_own_page(self):
        port, body = self.server.server_port, {"name": "build"}
        for method, path, data in (("GET", "/api/state", None), ("GET", "/api/events", None),
                                   ("POST", "/api/answer", {"card": 1, "value": "да"}), ("POST", "/api/action", body)):
            with self.subTest(path):
                for wrong in ({"token": None}, {"token": "другой".encode().hex()}, {"Host": "evil.example"},
                              {"Host": "evil.example:%d" % port}, {"Host": None}, {"Origin": "http://evil.example"},
                              {"Origin": "http://127.0.0.1:%d" % (port + 1)}, {"Origin": "null"},
                              {"Sec_Fetch_Site": "cross-site"}):
                    self.assertEqual(self.status(method, path, data, **wrong), 403, wrong)
        self.assertEqual(self.app.calls, [])
        self.assertEqual(self.status("GET", "/api/state"), 200)
        self.assertEqual(self.status("GET", "/api/state", Host="localhost:%d" % port), 200)
        self.assertEqual(self.err.getvalue(), "")                     # ни адреса, ни токена в журнале консоли

    def test_the_page_itself_comes_without_the_token_and_holds_no_data(self):
        for path in web.STATIC:
            status, text, headers = self.client.call("GET", path, token=None)
            self.assertEqual(status, 200, path)
            self.assertNotIn(TOKEN, text)
            self.assertIn("default-src 'none'", headers["Content-Security-Policy"])
            self.assertEqual(headers["Referrer-Policy"], "no-referrer")
            self.assertEqual(headers["Cache-Control"], "no-store")
            self.assertEqual(self.status("GET", path, token=None, Host="evil.example"), 403)
            self.assertEqual(self.status("GET", path, token=None, Sec_Fetch_Site="cross-site"), 403)
        for path in ("/../serve.py", "/%2e%2e/serve.py", "/page/app.js", "/api/nothing", "/api/answer"):
            self.assertEqual(self.status("GET", path), 404, path)

    def test_a_post_needs_origin_json_and_a_small_body(self):
        ok = {"name": "build"}
        self.assertEqual(self.status("POST", "/api/action", ok, Origin=None), 403)
        for kind in ("text/plain", "application/x-www-form-urlencoded", None):
            self.assertEqual(self.status("POST", "/api/action", ok, Content_Type=kind), 403)
        self.assertEqual(self.status("POST", "/api/action", raw=b"x" * (web.BODY_MAX + 1)), 413)
        self.assertEqual(self.status("POST", "/api/action", ok, Content_Length="-1"), 400)
        for header in ("-1", "abc"):                              # кривая длина: тело всё равно дочитывается
            self.assertEqual(web.unread(header), 2 * web.BODY_MAX, header)
        self.assertEqual([web.unread(x) for x in (None, "0", "5", str(10 ** 9))], [0, 0, 5, 2 * web.BODY_MAX])
        self.assertEqual(self.status("POST", "/api/action"), 400)                    # длины нет
        for raw in (b"{", b"[]", b"{}", b'{"name": 1}', b"[" * 5000, b"\xff"):
            self.assertEqual(self.status("POST", "/api/action", raw=raw), 400, raw[:10])
        for raw in (b'{"card": true, "value": "x"}', b'{"card": 1}', b'{"card": 1, "value": 5}'):
            self.assertEqual(self.status("POST", "/api/answer", raw=raw), 400, raw)
        self.assertEqual(self.app.calls, [])
        self.assertEqual(self.client.post("/api/action", name="build", ticket="01"), (200, {"ok": True, "error": None}))
        self.assertEqual(self.app.calls, [("build", {"name": "build", "ticket": "01"})])
        self.assertEqual(self.client.post("/api/action", name="stop"), (409, {"ok": False, "error": "idle"}))
        self.assertEqual(self.status("PUT", "/api/action", ok), 501)

    def test_a_reconnect_brings_only_the_missed_and_no_card_twice(self):
        self.hub.say("раз")
        thread, result = aside(self.hub.ask, "Согласен?", ["да", "нет"])
        stream = self.client.events()
        first = [next(stream), next(stream)]
        stream.close()
        self.assertEqual([e["kind"] for e in first], ["say", "card"])
        self.hub.emit("feed", {"text": "пропущено"})
        stream = self.client.events(last=first[-1]["seq"])
        self.addCleanup(stream.close)
        self.assertEqual(next(stream)["data"]["text"], "пропущено")
        number = first[1]["data"]["card"]
        self.assertEqual(self.client.post("/api/answer", card=number, value="да"), (200, {"ok": True}))
        self.assertEqual(self.client.post("/api/answer", card=number, value="да"), (409, {"ok": False, "error": "closed"}))
        self.assertEqual(next(stream), dict(next(stream_of(self.hub, "answered"))))
        thread.join(5)
        self.assertEqual(result, ["да"])

    def test_a_secret_leaves_neither_in_state_nor_in_answers(self):
        self.hub.say("agent said " + BAIT)
        self.client.call("GET", "/api/state")
        next(self.client.events())
        self.assertNotIn(BAIT, "".join(self.client.seen))
        self.assertIn("REDACTED", self.client.seen[0])


def stream_of(hub, kind):
    return (e for e in hub.since(0) if e["kind"] == kind)


class Window(t.Case):
    """Сборка из окна: настоящий сервер, движок, ядро и git; поддельная программа."""

    def setUp(self):
        super().setUp()
        ide_fakes.no_review(self)
        self.open_window()

    def open_window(self):
        self.hub = web.Hub()
        self.app = serve.App(str(self.project), self.hub, find=self.claude.find, clock=lambda: time.time() + t.LATER)
        self.server = web.make_server(self.hub, self.app, TOKEN)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.addCleanup(self.app.shutdown, 5)
        self.client, self.asked = Client(self.server.server_port), []

    def person(self, rules=None):
        """Человек у страницы: отвечает на карточки по правилам `Human`; без правила карточка ждёт."""
        rules = dict(t.Human.DEFAULT, **SIGN, **(rules or {}))

        def live():
            with contextlib.suppress(OSError, http.client.HTTPException, ValueError):
                for event in self.client.events():
                    if event["kind"] != "card" or event["data"]["card"] in [n for n, _ in self.asked]:
                        continue
                    card = event["data"]
                    self.asked.append((card["card"], card["question"]))
                    value = next((v for part, v in rules.items() if part in card["question"]), None)
                    if isinstance(value, list):
                        value = value.pop(0) if value else None
                    if value is not None:
                        self.client.post("/api/answer", card=card["card"], value=value)
        threading.Thread(target=live, daemon=True).start()

    def build(self, **action):
        self.assertEqual(self.client.post("/api/action", **(action or {"name": "build"}))[0], 200)

    def finished(self, timeout=120):
        self.assertTrue(wait_for(lambda: not self.client.state()["running"], timeout), self.output())
        return self.client.state()["last"]

    def output(self):
        return "\n".join(str(e["data"].get("text", e["data"])) for e in self.hub.since(0))

    def question(self, part):
        return wait_for(lambda: next((n for n, q in self.asked if part in q), None))

    def test_the_plan_reaches_the_last_commit(self):
        ask = {"ask": ["Bash", {"command": "python -m http.server"}]}
        self.plan({1: [t.work(1, {"say": "читаю " + BAIT}, ask)],
                   2: [[t.answer("BLOCKED\nBLOCKERS: нужен цвет, ключ " + BAIT)], t.work(2)]})
        before = self.client.state()
        self.assertEqual((before["running"], before["title"], before["project"]),
                         (False, "Демо", os.path.realpath(self.project)))
        self.person({"Агент просит Bash": "да", "не может продолжать таск 02": "синий " + BAIT})
        self.build()
        self.assertEqual(self.client.post("/api/action", name="build")[1], {"ok": False, "error": "running"})
        self.assertEqual(self.finished()["code"], 0, self.output())
        self.assertEqual((self.statuses(), self.commits("01"), self.commits("02")), (["done", "done"], 1, 1))
        self.assertIn("синий " + BAIT, self.prompts("02")[-1])               # агенту слова уходят как набраны
        state = self.client.state()
        self.assertEqual([x["status"] for x in state["tickets"]], ["done", "done"])
        self.assertEqual((state["spend"]["runs"], state["spend"]["tokens"], state["spend"]["usd"]), (3, 21, 1.5))
        self.assertEqual(state["left"]["runs"], 3)                           # по умолчанию 6 на два таска
        everything = [e for e in self.hub.since(0)]
        self.assertNotIn(BAIT, json.dumps(everything) + "".join(self.client.seen))
        self.assertIn("REDACTED", self.output())
        consent = next(e["data"] for e in everything if e["kind"] == "card" and "Согласен" in e["data"]["question"])
        self.assertIn("Полная проверка", "\n".join(consent["context"]))      # на что «да» — на самой карточке

    def test_without_yes_and_without_a_permit_no_model_runs(self):
        for rules in ({"Согласен": "нет"}, {"Выдать разрешение": "нет"}):
            with self.subTest(rules):
                self.person(rules)
                self.build()
                last = self.finished()
                self.assertEqual(last["code"], 1)
                self.assertIn("без ", last["reason"])
                self.assertEqual((self.claude.sessions(), self.permit_file().exists()), ([], False))
                self.assertEqual(self.statuses(), ["pending", "pending"])
                self.open_window()

    def test_stop_ends_the_processes_and_continue_resumes_the_same_session(self):
        self.plan({1: [[{"child": 1}, {"say": "работаю"}, {"interrupt": {}}]]})
        self.assertEqual(self.client.post("/api/action", name="stop")[1], {"ok": False, "error": "idle"})
        self.person({"Таск 01 в работе": "продолжить"})
        self.build()
        child = wait_for(lambda: self.claude.calls("child"))[0]["child"]
        wait_for(lambda: "работаю" in self.output())
        self.assertEqual(self.client.post("/api/action", name="stop"), (200, {"ok": True}))
        self.assertEqual(self.finished()["code"], 130, self.output())
        self.assertTrue(ide_fakes.dies(child))
        self.assertEqual(self.ticket("01")["status"], "in-progress")
        self.plan({1: [t.work(1)], 2: [t.work(2)]})
        self.build()
        self.assertEqual(self.finished()["code"], 0, self.output())
        self.assertEqual(self.statuses(), ["done", "done"])
        self.assertIn("--resume", self.claude.sessions()[0]["args"])
        self.assertIn("новый платный запуск", next(q for _, q in self.asked if "Таск 01 в работе" in q))
        self.assertEqual(sum("Согласен" in q for _, q in self.asked), 1)     # то же окно и план: второй раз не спрашивает

    def test_a_paid_reply_is_not_bought_again_after_stop_at_a_question(self):
        """Агент ответил, посадка ждёт человека; «Остановить», «Продолжить» — и садится тот же ответ."""
        self.plan({1: [t.work(1, {"write": ["src/чужое.txt", "x\n"]})], 2: [t.work(2)]})
        self.person({"Таск 01 в работе": "продолжить"})
        self.build()
        self.assertTrue(self.question("Это точно не твои правки"), self.output())
        self.client.post("/api/action", name="stop")
        self.assertEqual(self.finished()["code"], 130)
        os.unlink(self.project / "src" / "чужое.txt")
        self.build()
        self.assertEqual(self.finished()["code"], 0, self.output())
        self.assertEqual((self.statuses(), len(self.prompts("01"))), (["done", "done"], 1))

    def test_a_closed_tab_stops_nothing_and_a_new_one_shows_the_open_card(self):
        tab = self.client.events()
        self.build()
        card = next(e for e in tab if e["kind"] == "card")
        tab.close()                                                          # вкладку закрыли
        time.sleep(0.3)
        self.assertTrue(self.client.state()["running"])
        again = [e for e in self.hub.since(0) if e["kind"] in ("card", "answered")]
        self.assertEqual([e["data"]["card"] for e in again], [card["data"]["card"]])
        self.person()
        self.assertEqual(self.finished()["code"], 0, self.output())
        self.assertEqual(self.statuses(), ["done", "done"])

    def test_a_waiting_run_shows_its_question_and_the_project(self):
        with t.run_core.change(str(self.base)) as state:
            state["waiting"] = {"kind": "action", "since": "2026-01-01T10:00:00+03:00", "note": "два таска? " + BAIT}
        self.assertEqual(self.client.state()["waiting"]["kind"], "action")
        self.assertIn("два таска?", self.client.state()["waiting"]["note"])
        self.build()
        last = self.finished()
        self.assertEqual(last["code"], 1)
        for part in ("действие за тобой", "два таска?", os.path.realpath(self.project)):
            self.assertIn(part, last["reason"])
        self.assertNotIn(BAIT, "".join(self.client.seen))

    def test_return_and_restore_go_through_the_same_cards(self):
        t.run_moves.move_ticket(str(self.base), ["01"], "start")
        t.run_moves.move_ticket(str(self.base), ["01"], "fail", note="красная")
        for wrong in ({}, {"ticket": 1}, {"ticket": "../x"}, {"ticket": "01/.."}):
            self.assertEqual(self.client.post("/api/action", name="return", **wrong)[1],
                             {"ok": False, "error": "bad-request"})
        self.assertEqual(self.client.post("/api/action", name="наоборот")[1], {"ok": False, "error": "bad-request"})
        self.person({"Почему возвращаешь": "проверку починил"})
        self.build(name="return", ticket="01")
        self.assertEqual(self.finished()["code"], 0, self.output())
        self.assertEqual(self.statuses(), ["pending", "pending"])
        self.assertEqual(self.client.state()["aside"], [])
        (self.project / "src" / "t1").mkdir(parents=True)
        (self.project / "src" / "t1" / "a.txt").write_text("моё\n", encoding="utf-8")
        t.engine.aside.put_aside(str(self.project), t.home.folder(str(self.project)), "01")
        self.assertEqual(self.client.state()["aside"], ["01"])
        self.build(name="restore", ticket="01")
        self.assertEqual(self.finished()["code"], 0, self.output())
        self.assertEqual((self.project / "src" / "t1" / "a.txt").read_text(encoding="utf-8"), "моё\n")
        self.assertIn("таск 01 снова в очереди — нажми «Начать сборку» или «Продолжить»", self.output())
        self.assertNotRegex(self.output(), KEYS)

    def test_the_window_names_buttons_and_not_the_keys_of_the_console(self):
        """Каждая фраза модулей IDE, где назван ключ `run.py`, в окне говорит о кнопке; консоль — о ключе."""
        phrases = {node.value for path in (ROOT / "ide").glob("*.py") if path.name not in ("run.py", "serve.py", "probe.py")
                   for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
                   if isinstance(node, ast.Constant) and isinstance(node.value, str)
                   and re.search(KEYS, node.value) and re.search("[а-я]", node.value) and not node.value.startswith("`--")}
        self.assertGreaterEqual(len(phrases), 6)
        window, console = self.app._engine(), t.engine.Engine(str(self.project), t.mock.Mock(), self.claude.find)
        for phrase in phrases:
            window.say(phrase)
            self.assertNotRegex(self.hub.last, KEYS)
            console.say(phrase)
            self.assertRegex(console.human.say.call_args[0][0], KEYS)
        strings = (PAGE / "strings.ru.js").read_text(encoding="utf-8")
        for name in re.findall("«(.+?)»", " ".join(said for _, said in plan.BUTTONS)):
            self.assertRegex(strings, r'(?m)^  \w+: "%s' % name)
        t.git(self.project, "init", "-q", str(self.project / "sub"))                   # и первая проверка
        self.app.project = str(self.project / "src")
        (self.project / "src").mkdir(exist_ok=True)
        self.app._check()
        self.assertNotRegex(json.dumps(self.app.checks), KEYS)

    def test_no_piece_of_a_secret_survives_a_cut(self):
        """Текст, который режут по длине, сначала маскируется: обрезанный секрет маска уже не узнаёт."""
        pem = "-----BEGIN PRIVATE KEY-----\\n" + "\\n".join("MIIEv%dQIBADANBgkqhkiG9w0BAQEFAASC" % n for n in range(40))
        check = t.CHECK.replace("print(", "if bad: print('%s')\nprint(" % pem, 1)
        cases = {
            "причина на таске": ({1: [[t.answer("BLOCKED\nBLOCKERS: " + "x" * 190 + " " + BAIT)]]}, None),
            "ошибка программы": ({1: [[t.answer(text="y" * 490 + " " + BAIT, is_error=True)]]}, None),
            "отказ git": ({1: [t.work(1)]}, "echo 'fatal: %s %s' >&2; exit 1" % ("z" * 280, BAIT)),
            "красная проверка": ({1: [t.work(1, {"write": ["src/t1/b.txt", "broken"]})]}, None)}
        for number, (name, (plan, hook)) in enumerate(cases.items()):
            with self.subTest(name):
                self.project = self.make("проект %d" % number)
                self.base = self.project / ".shopfloor"
                (self.project / "check.py").write_text(check, encoding="utf-8")
                t.git(self.project, "commit", "-qm", "check", "--", "check.py")
                if hook:
                    path = self.project / ".git" / "hooks" / "pre-commit"
                    path.parent.mkdir(exist_ok=True)
                    path.write_bytes(("#!/bin/sh\n" + hook + "\n").encode("utf-8"))
                    path.chmod(0o755)
                self.plan(plan)
                self.open_window()
                self.person({"не может продолжать": "", "Повторить запуск": "остановить", "Брать следующий": "нет",
                             "не прошла. Что делать": "остановить"})
                self.build()
                self.finished()
                everything = self.client.call("GET", "/api/state")[1] + json.dumps(self.hub.since(0))
                self.assertIn("REDACTED", everything)
                self.assertNotIn(BAIT[:6], everything)
                self.assertNotIn("BgkqhkiG9w0B", everything)

    def checked_with_a_key(self, tail):
        """Проверка после правки хуком печатает ключ из 40 строк и `tail`, код выхода 0 → сказанное и /api/state."""
        lines = ["-----BEGIN PRIVATE KEY-----"] + ["MIIEv%02dQIBADANBgkqhkiG9w0BAQEFAASC" % n for n in range(40)] + tail
        (self.project / "check.py").write_text(
            "import pathlib, sys\nif any('hooked' in p.read_text() for p in pathlib.Path('src').rglob('*.txt')):\n"
            "    print(%r)\n    sys.exit(0)\n" % "\n".join(lines) + t.CHECK, encoding="utf-8")
        t.git(self.project, "commit", "-qm", "check", "--", "check.py")
        path = self.project / ".git" / "hooks" / "pre-commit"
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(b'#!/bin/sh\nfor f in src/t1/a.txt; do echo hooked >> "$f"; git add "$f"; done\n')
        path.chmod(0o755)
        self.person({"уже есть коммит": "закрыть по этому коммиту", "Таск 02": "остановить"})
        self.build()
        self.finished()
        everything = self.client.call("GET", "/api/state")[1] + json.dumps(self.hub.since(0), ensure_ascii=False)
        self.assertNotIn("BgkqhkiG9w0B", everything)
        return everything

    def test_a_red_check_with_exit_code_zero_hides_the_key_too(self):
        for number, tail in enumerate((["-----END PRIVATE KEY-----", "Ran 0 tests in 0.1s", "", "OK"], [])):
            with self.subTest(tail):
                self.project = self.make("проект %d" % number)
                self.base = self.project / ".shopfloor"
                self.open_window()
                everything = self.checked_with_a_key(tail)
                self.assertIn("на том, что вошло в коммит, проверка не зелёная", everything)     # повтор после хука
                self.assertIn("закрыть по коммиту не вышло", everything)                          # и закрытие по коммиту
                self.assertIn("REDACTED", everything)

    def test_a_key_in_the_output_does_not_eat_the_count_of_a_green_check(self):
        everything = self.checked_with_a_key(["Ran 3 tests in 0.1s", "", "OK"])
        self.assertEqual(self.ticket("01")["status"], "done", everything)

    def test_a_folder_without_a_run_is_told_in_words(self):
        self.app = serve.App(str(self.top), self.hub, find=self.claude.find)
        state = self.app.state()
        self.assertIn("прогона нет", state["problem"])
        self.assertEqual(state["tickets"], [])

    def test_the_protocol_names_every_path_event_and_field(self):
        text = (ROOT / "docs" / "ide" / "protocol.md").read_text(encoding="utf-8")
        paths = set(re.findall(r"(?m)^### `((?:GET|POST) /\S*)`", text))
        self.assertEqual(paths, {"%s %s" % route for route in web.ROUTES} | {"GET " + path for path in web.STATIC})

        def section(name):
            return re.search(r"(?ms)^### `%s`(.*?)(?=^##|\Z)" % re.escape(name), text)[1]
        kinds = dict(re.findall(r"(?m)^\| `(\w+)` \|(.*)$", section("GET /api/events")))
        self.assertEqual(set(kinds), set(web.KINDS))
        actions = set(re.findall(r"(?m)^\| `([\w-]+)` \|", section("POST /api/action")))
        self.assertEqual(actions, set(serve.ACTIONS))
        self.plan({1: [[t.answer("BLOCKED")]]})
        self.person({"не может продолжать": "", "Брать следующий": "нет"})
        self.assertEqual(self.client.post("/api/action", name="check"), (200, {"ok": True}))
        self.build()
        self.finished()
        seen = {}
        for event in self.hub.since(0):
            seen.setdefault(event["kind"], set()).update(event["data"])
            for name in event:
                self.assertIn("`%s`" % name, section("GET /api/events"))
        self.assertEqual(set(seen), set(web.KINDS))
        for kind, fields in seen.items():
            for name in fields:
                self.assertIn("`%s`" % name, kinds[kind], kind)
        state = section("GET /api/state")
        for name, value in self.client.state().items():
            self.assertIn("`%s`" % name, state)
            rows = value if isinstance(value, list) else [value]
            for inner in rows[0] if rows and isinstance(rows[0], dict) else ():
                self.assertIn("`%s`" % inner, state, name)


# serve.py целиком: браузер подменён, страницу изображает поток, Ctrl+C — прерывание главного потока
CTRL_C = r'''
import _thread, json, os, sys, threading, time
ROOT, project, token_file, calls = sys.argv[1:5]
sys.path[:0] = [ROOT + "/tests", ROOT + "/ide"]
import test_ide_web as w
import serve


def page(url):
    port, token = int(url.split(":")[2].split("/")[0]), url.split("?t=")[1]
    client = w.Client(port, token)

    def live():
        client.post("/api/action", name="build")
        for event in client.events():
            if event["kind"] == "card":
                question = event["data"]["question"]
                value = next((v for k, v in dict(w.t.Human.DEFAULT, **w.SIGN).items() if k in question), None)
                client.post("/api/answer", card=event["data"]["card"], value=value)

    def interrupt():
        w.wait_for(lambda: '"child"' in open(calls, encoding="utf-8").read())
        time.sleep(0.5)
        _thread.interrupt_main()
    for body in (live, interrupt):
        threading.Thread(target=body, daemon=True).start()


def browser(url):
    open(token_file, "w").write(url)
    page(url)
    return True


sys.exit(serve.main(["--project", project], browser=browser))
'''


class Command(t.Case):
    COUNT = 1

    def settle(self):
        old = time.time() - t.LATER                                # план записан давно: чат закрыт
        os.utime(self.base / "state.js", (old, old))

    def test_ctrl_c_ends_the_server_and_every_process_of_the_model(self):
        for steps in ([{"child": 1}, {"interrupt": {}}], [{"child": 1}, {"deaf": 1}]):     # вежливая и глухая
            with self.subTest(steps):
                self.settle()
                self.plan({1: [steps]})
                script, where = self.top / "ctrl_c.py", self.top / "url.txt"
                script.write_text(CTRL_C, encoding="utf-8")
                r = subprocess.run([sys.executable, str(script), str(ROOT), str(self.project), str(where),
                                    str(self.top / "bin" / "calls.jsonl")], capture_output=True, timeout=120,
                                   env=dict(os.environ, PYTHONUTF8="1"))
                out = (r.stdout + r.stderr).decode("utf-8", "replace")
                self.assertEqual(r.returncode, 0, out)
                self.assertTrue(ide_fakes.dies(self.claude.calls("child")[0]["child"]), out)
                self.assertEqual(self.ticket("01")["status"], "in-progress")
                url = where.read_text()
                self.assertRegex(url, r"^http://127\.0\.0\.1:\d+/\?t=\S{30,}$")
                self.assertIn(url.split("?t=")[0], out)
                self.assertNotIn("?t=", out)
                self.assertNotIn(url.split("?t=")[1], out)
                with t.run_core.change(str(self.base)) as state:                          # второй круг — с начала
                    state["tickets"][0].update(status="pending")

    def run_main(self, *args, opened=True):
        """`main` до первого ожидания: браузер «открыт», дальше сразу Ctrl+C."""
        urls, out = [], io.StringIO()

        def browser(url):
            urls.append(url)
            time.sleep(0)       # чужой sleep (на POSIX так ждёт subprocess) прерывания получить не должен
            if isinstance(opened, Exception):
                raise opened
            return opened
        ctrl_c = t.mock.Mock(wraps=time, **{"sleep.side_effect": KeyboardInterrupt})     # подмена только для serve.py
        with contextlib.redirect_stdout(out), t.mock.patch.object(serve, "time", ctrl_c):
            code = serve.main(["--project", str(self.project), *args], browser=browser)
        self.assertEqual(os.getcwd(), str(ROOT / "ide"))
        return code, urls, out.getvalue()

    def test_it_starts_as_a_program_of_its_own(self):
        r = subprocess.run([sys.executable, "-B", str(ROOT / "ide" / "serve.py"), "--help"], cwd=self.top, capture_output=True,
                           env=dict(os.environ, PYTHONUTF8="1"), timeout=60)      # модули навыка ищет сама
        self.assertEqual(r.returncode, 0, r.stderr.decode("utf-8", "replace"))

    def test_the_token_is_printed_only_on_request(self):
        here = os.getcwd()
        self.addCleanup(os.chdir, here)
        code, urls, out = self.run_main()
        self.assertEqual((code, len(urls)), (0, 1))
        token = urls[0].split("?t=")[1]
        self.assertNotIn("?t=", out)
        self.assertNotIn(token, out)
        self.assertNotIn("--url", out)
        for failed in (False, OSError("нет браузера")):
            _, urls, out = self.run_main(opened=failed)
            self.assertIn("--url", out)
            self.assertNotIn(urls[0].split("?t=")[1], out)
        _, urls, out = self.run_main("--url")
        self.assertIn(urls[0], out)
        self.assertNotEqual(urls[0].split("?t=")[1], token)                                # каждый запуск — новый

    def test_a_missing_folder_and_a_busy_port_are_refused_in_words(self):
        self.addCleanup(os.chdir, os.getcwd())
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(serve.main(["--project", str(self.top / "нет такой")], browser=self.fail), 1)
        self.assertIn("нет такой", out.getvalue())
        taken = web.make_server(web.Hub(), FakeApp(), TOKEN)
        self.addCleanup(taken.server_close)
        with contextlib.redirect_stdout(out):
            code = serve.main(["--project", str(self.project), "--port", str(taken.server_port)], browser=self.fail)
        self.assertEqual(code, 1)
        self.assertIn("порт", out.getvalue())


# app.js в node: DOM — ровно те методы, которыми пользуется страница; сервер и поток событий — заглушки
NODE = shutil.which("node")
DOM = r"""
const fs = require("node:fs"), page = process.argv[2];
class Node {
  constructor(tag) { Object.assign(this, {tag, kids: [], on: {}, dataset: {}, className: "", own: "", hidden: false, value: ""}); }
  set textContent(v) { this.kids = []; this.own = String(v); }
  get textContent() { return this.own + this.kids.map((k) => k.textContent).join(""); }
  append(...n) { n.forEach((k) => { k.up = this; this.kids.push(k); }); }
  replaceChildren(...n) { this.kids = []; this.own = ""; this.append(...n); }
  replaceWith(n) { n.up = this.up; this.up.kids[this.up.kids.indexOf(this)] = n; }
  remove() { this.up.kids.splice(this.up.kids.indexOf(this), 1); }
  all() { return this.kids.flatMap((k) => [k, ...k.all()]); }
  querySelectorAll(q) { return this.all().filter((k) => q.split(", ").includes(k.tag)); }
  querySelector(q) { return this.querySelectorAll(q)[0] || null; }
  addEventListener(n, f) { this.on[n] = f; }
  requestSubmit() { return this.on.submit({preventDefault() {}}); }
  getBoundingClientRect() { return this.rect || {width: 0, height: 0}; }
  get style() { const set = (this.set ??= {}); return {setProperty: (k, v) => { set[k] = v; }, removeProperty: (k) => { delete set[k]; }}; }
  setPointerCapture() {}
  setAttribute(n, v) { this["@" + n] = v; } getAttribute(n) { return this["@" + n] ?? null; } focus() { Node.active = this; }
  get classList() { return {toggle() {}}; }
  get childElementCount() { return this.kids.length; }
  get firstElementChild() { return this.kids[0]; }
}
const store = {}, wait = () => new Promise((r) => setTimeout(r, 20));
const storage = new Proxy({}, {
  get: (_, k) => ({getItem: (x) => store[x] ?? null, setItem: (x, v) => { store[x] = String(v); },
                   removeItem: (x) => { delete store[x]; }})[k],
  ownKeys: () => Object.keys(store), getOwnPropertyDescriptor: () => ({enumerable: true, configurable: true})});
let online = true, refused = 0;          // refused — номер карточки, ответ на которую программа не примет
const posts = [], jar = {}, copied = [], selected = [];
const cookie = {
  get: () => Object.entries(jar).map(([k, v]) => k + "=" + v).join("; "),
  set: (line) => { const [pair] = line.split("; "), [k, v] = pair.split("="); if (v) jar[k] = v; else delete jar[k]; }};
async function open(events, more) {
  const ids = {}, sources = [];
  const document = {createElement: (t) => new Node(t), getElementById: (id) => (ids[id] ??= new Node(id)),
                    querySelectorAll: () => [], body: {}, get activeElement() { return Node.active ?? null; }};
  Object.defineProperty(document, "cookie", cookie);
  const state = {boot: "b1", project: "p", title: "t", problem: null, running: true, stopping: false, last: null, tickets: [],
                 waiting: null, aside: [], left: null, spend: {runs: 0, tokens: 0, usd: 0, no_data: 0},
                 phase: "build", checks: [], repo: true, planners: ["sonnet", "opus"], agent: {answers: false}, ...more};
  class EventSource { constructor() { sources.push(this); } }
  const fetch = async (url, o) => {
    if (o && !online) throw new Error("offline");
    if (o) posts.push(JSON.parse(o.body));
    const reply = refused && o && JSON.parse(o.body).card === refused ? {ok: false, error: "closed"} : {ok: true};
    return {ok: true, json: async () => (o ? reply : state)};
  };
  const window = {innerHeight: 800, getSelection: () => ({selectAllChildren: (n) => selected.push(n.tag)})};
  const navigator = {clipboard: {writeText: async (text) => { if (!online) throw new Error("denied"); copied.push(text); }}};
  for (const name of ["strings.ru.js", "app.js"]) {
    new Function("window", "document", "location", "localStorage", "fetch", "EventSource", "navigator", fs.readFileSync(page + "/" + name, "utf8"))(
      window, document, {search: "?t=SECRET"}, storage, fetch, EventSource, navigator);
  }
  await wait();
  const send = (e) => sources[0].onmessage({data: JSON.stringify(e)});
  events.forEach(send);
  const words = () => document.getElementById("cards").querySelector("textarea");
  return {send, words, state, get: (id) => document.getElementById(id), again: async () => { send({seq: ++seq, kind: "say", at: 1,
          data: {text: "x"}}); await new Promise((r) => setTimeout(r, 300)); }, type(v) { words().value = v; words().on.input({}); },
          submit() { return document.getElementById("cards").querySelector("form").requestSubmit(); }};
}
let seq = 0;
const card = (n, question) => ({seq: ++seq, kind: "card", at: 1, data: {card: n, type: "text", question, header: "",
                                options: [], multi: false, context: []}});
const closed = (n, value) => ({seq: ++seq, kind: "answered", at: 1, data: {card: n, value}});
(async () => {
  const out = {}, past = [card(1, "Что передать?")];
  let tab = await open(past);
  tab.type("мой черновик");
  past.push(closed(1, null), card(2, "Другой вопрос"));
  past.slice(1).forEach(tab.send);
  out.other = tab.words().value;
  past.push(closed(2, null), card(3, "Что передать?"));
  past.slice(3).forEach(tab.send);
  out.afterStop = tab.words().value;
  tab = await open(past);
  out.afterReload = tab.words().value;
  online = false;
  await tab.submit(); await wait();
  out.notSent = tab.words().value;
  tab = await open(past);
  out.notSentReload = tab.words().value;
  online = true;
  await tab.submit(); await wait();
  past.push(closed(3, "мой черновик"), card(4, "Что передать?"));
  past.slice(5).forEach(tab.send);
  out.afterAnswer = tab.words().value;
  tab.type("новый");
  tab = await open(past);
  out.sameQuestionReload = tab.words().value;

  // первая проверка, задача и планировщик
  const todo = [{name: "Git", ok: false, todo: "поставь"}, {name: "Python", ok: true, todo: ""}];
  tab = await open([], {phase: "task", running: false, repo: false, checks: null, title: null,
                        spend: {runs: 1, tokens: null, usd: null, no_data: 1}});
  out.first = {check: posts.at(-1), repo: tab.get("repo").hidden, work: tab.get("work").hidden,
               off: tab.get("plan").disabled, spend: tab.get("spend").textContent.includes("нет данных")};
  tab.state.checks = todo;
  await tab.again();
  out.first.todo = tab.get("checks").textContent;
  tab.get("task").value = "  сделай\nсписок ";
  tab.get("task").on.input({});
  const picks = tab.get("planners").querySelectorAll("input");
  out.first.picked = picks.map((x) => x.checked);
  picks[0].checked = false; picks[1].checked = true;
  await tab.get("ask-plan").requestSubmit();
  out.first.sent = posts.at(-1);
  tab = await open([], {phase: "task", running: false, checks: todo});
  out.first.kept = tab.get("task").value;
  // утверждение: начатое замечание закрывает кнопку; документы — текстом
  const approve = (options) => ({seq: ++seq, kind: "card", at: 1, data: {card: seq, type: "approve", question: "План готов", header: "",
    options, multi: false, context: [], docs: [{title: "spec.md", text: "<b>x</b>", open: false}, {title: "Файл", text: "", open: false},
           {title: "Отложенные", text: "R02", open: true}]}});
  const buttons = () => tab.get("cards").querySelectorAll("button");
  const flags = () => buttons().map((b) => [b.textContent, Boolean(b.disabled)]);
  tab = await open([approve([{label: "Утвердить план", description: ""}])], {phase: "planning"});
  out.approve = {open: tab.get("cards").querySelectorAll("details").map((x) => x.open), doc: tab.get("cards").querySelector("details").textContent, clean: flags()};
  tab.type("поправь");
  out.approve.typed = flags();
  await tab.submit(); await wait();
  out.approve.sent = posts.at(-1).value;
  tab = await open([approve([])], {phase: "planning", running: false});
  out.approve.none = flags();
  await tab.get("start").on.click();
  out.approve.resume = [tab.get("start").textContent, posts.at(-1)];
  // согласие: жирным только вопрос, пояснения пунктами, «Авто» — основная кнопка
  tab = await open([{seq: ++seq, kind: "card", at: 1, data: {card: seq, type: "ask", question: "Согласен?\n• первый\n• второй",
    header: "", options: [{label: "Авто", description: "", main: true}, {label: "нет", description: ""}], multi: false, context: []}}]);
  const cards = tab.get("cards");
  out.consent = {title: cards.querySelector("h2").textContent, points: cards.querySelectorAll("li").map((x) => x.textContent),
                 main: cards.querySelectorAll("button").map((b) => b.className === "main")};
  // таблица плана: смена модели и запуск только со всеми пределами
  const row = {id: "02", title: "<b>т</b>", status: "pending", why: "", difficulty: "normal", model: "sonnet", effort: "medium",
               advised_model: "haiku", advised_effort: "high", reviewer: "", reason: "потому", pending: null};
  tab = await open([], {running: false, tickets: [row], choices: {models: ["haiku", "sonnet"], efforts: ["medium", "high"]},
                        limits: {runs: 6, minutes: 60, tokens: 100, usd: 5, hours: 24}});
  const picksNow = tab.get("tickets").querySelectorAll("select");
  picksNow[1].value = "high";
  picksNow[1].focus();
  await picksNow[1].on.change(); await wait();
  out.table = {text: tab.get("tickets").textContent.includes("Совет программы: Haiku · high"), route: posts.at(-1)};
  await tab.again();                                   // событие движка перерисовало таблицу
  const redrawn = tab.get("tickets").querySelectorAll("select");
  out.table.focus = [redrawn[1] !== picksNow[1], redrawn.indexOf(Node.active)];
  const fields = tab.get("limits").querySelectorAll("input");
  const enter = (value) => { fields[3].value = value; fields[3].on.input({}); return Boolean(tab.get("go").disabled); };
  out.table.off = [Boolean(tab.get("go").disabled), enter(""), enter("0"), enter("2,5")];
  await tab.get("launch").on.submit({preventDefault() {}});
  out.table.sent = posts.at(-1);
  tab = await open([], {running: false, billing: "subscription", tickets: [row],
                        limits: {runs: 6, minutes: 60, tokens: 100, hours: 24}});
  out.byPlan = tab.get("limits").querySelectorAll("input").map((x) => String(x.value));

  {
  // «Ответить на все»: видна от двух вопросов, открыта, когда ответ есть у каждого; не принятый остаётся
  const choose = (n) => ({seq: ++seq, kind: "card", at: 1, data: {card: n, type: "choose", question: "Вопрос " + n, header: "",
    options: [{label: "да", description: ""}], multi: false, context: []}});
  tab = await open([choose(21)]);
  const all = () => [tab.get("all").hidden, Boolean(tab.get("answer-all").disabled)];
  out.all = {one: all()};
  tab.send(choose(22));
  out.all.two = all();
  const cardsNow = () => tab.get("cards").querySelectorAll("article");
  const say = (i, v) => { const w = cardsNow()[i].querySelector("textarea"); w.value = v; w.on.input({}); tab.get("cards").on.input({}); };
  say(0, "первый");
  out.all.half = all();
  say(1, "второй");
  out.all.full = all();
  refused = 22;
  let before = posts.length;
  tab.get("answer-all").on.click(); await wait();
  out.all.sent = posts.slice(before);
  tab.send(closed(21, "первый"));
  out.all.left = [cardsNow().length, cardsNow()[0].querySelector("textarea").value, cardsNow()[0].textContent.includes("уже ответили"), ...all()];
  refused = 0;

  // пределы одной формой: значения по умолчанию подставлены, кнопка закрыта при числе вне границ
  const five = ["runs", "minutes", "tokens", "usd", "hours"].map((name) => ({name, label: name, value: "3", whole: name === "runs", max: 100}));
  tab = await open([{seq: ++seq, kind: "card", at: 1, data: {card: 31, type: "form", question: "Новые пределы", header: "",
    options: five, multi: false, context: [], send: "Принять пределы"}}]);
  const formBox = tab.get("cards"), inputs = formBox.querySelectorAll("input"), go = formBox.querySelector("button");
  const put = (i, v) => { inputs[i].value = v; inputs[i].on.input({}); return Boolean(go.disabled); };
  out.form = {count: inputs.length, send: go.textContent, start: inputs.map((x) => x.value),
              off: [put(0, "2.5"), put(0, "101"), put(0, ""), put(0, "7")]};
  await formBox.querySelector("form").requestSubmit(); await wait();
  out.form.sent = posts.at(-1);

  // лента целиком: время и текст каждой строки, без токена; отказ буфера назван
  tab = await open([{seq: ++seq, kind: "say", at: 1, data: {text: "строка один"}},
                    {seq: ++seq, kind: "feed", at: 2, data: {text: "адрес ?t=SECRET\nи вторая"}}]);
  await tab.get("copy-all").on.click();
  const stamp = (at) => new Date(at * 1000).toLocaleTimeString("ru");
  out.copy = {text: copied.at(-1), want: stamp(1) + " строка один\n" + stamp(2) + " адрес ?t=…\nи вторая", said: tab.get("copied").textContent};
  online = false;
  await tab.get("copy-all").on.click();
  out.copy.failed = tab.get("copied").textContent;
  online = true;
  tab.get("select-all").on.click();
  out.copy.selected = selected;

  // границы: стрелки, мышь, память браузера и двойной щелчок
  tab = await open([]);
  const main = tab.get("main"), split = tab.get("split"), grip = tab.get("grip");
  main.rect = {width: 1000}; tab.get("side").rect = {width: 400}; tab.get("feed").rect = {height: 500};
  const key = (h, k) => h.on.keydown({key: k, preventDefault() {}});
  key(split, "ArrowLeft"); key(grip, "ArrowUp");
  out.size = {keys: [{...main.set}, {...jar}], now: [split.getAttribute("aria-valuenow"), split.getAttribute("aria-label")]};
  split.on.pointerdown({button: 0, clientX: 600, pointerId: 1, preventDefault() {}});
  split.onpointermove({clientX: 500});
  split.onlostpointercapture({});
  out.size.drag = [main.set["--side"], split.onpointermove];
  tab = await open([]);
  out.size.again = {...tab.get("main").set};
  tab.get("split").on.dblclick({}); key(tab.get("grip"), "Home");
  out.size.reset = [{...tab.get("main").set}, {...jar}];
  }

  // переключатель «Агент отвечает на вопросы» и пометка ответа агента в ленте
  tab = await open([]);
  const flip = tab.get("agent-answers");
  out.agent = {off: [flip.textContent, flip.getAttribute("aria-pressed")]};
  await flip.on.click(); await wait();
  out.agent.askedOn = posts.at(-1);
  tab = await open([], {agent: {answers: true}});
  out.agent.on = [tab.get("agent-answers").textContent, tab.get("agent-answers").getAttribute("aria-pressed")];
  await tab.get("agent-answers").on.click(); await wait();
  out.agent.askedOff = posts.at(-1);
  tab = await open([card(51, "Где хранить?"), {seq: ++seq, kind: "answered", at: 1, data: {card: 51, value: "SQLite", by: "agent"}},
                    card(52, "А цвет?"), {seq: ++seq, kind: "answered", at: 1, data: {card: 52, value: "синий", by: "human"}}]);
  out.agent.feed = tab.get("feed").kids.map((line) => line.kids[1].textContent);
  console.log(JSON.stringify(out));
})().catch((e) => { console.error(e); process.exit(1); });
"""


@unittest.skipUnless(NODE, "node is not installed")
class Drafts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as folder:
            script = Path(folder) / "page.js"
            script.write_text(DOM, encoding="utf-8")
            r = subprocess.run([NODE, str(script), str(PAGE)], capture_output=True, encoding="utf-8", timeout=60)
        if r.returncode:
            raise AssertionError(r.stderr[-2000:])
        cls.seen = json.loads(r.stdout)

    def test_stop_keeps_what_was_typed_and_an_answer_clears_it(self):
        others = ("first", "approve", "table", "consent", "all", "form", "copy", "size", "byPlan", "agent")
        self.assertEqual({k: v for k, v in self.seen.items() if k not in others}, {
            "other": "", "afterStop": "мой черновик", "afterReload": "мой черновик", "notSent": "мой черновик",
            "notSentReload": "мой черновик", "afterAnswer": "", "sameQuestionReload": "новый"})

    def test_the_first_check_the_task_and_the_chosen_planner(self):
        first = self.seen["first"]
        self.assertIn("✗ Gitпоставь", first.pop("todo"))
        self.assertEqual(first, {"check": {"name": "check"}, "repo": False, "work": True, "off": True, "spend": True,
                                 "picked": [True, False], "kept": "  сделай\nсписок ",
                                 "sent": {"name": "plan", "task": "  сделай\nсписок ", "model": "opus"}})

    def test_the_approval_card(self):
        self.assertEqual(self.seen["approve"], {
            "open": [True, False, True], "doc": "spec.md<b>x</b>", "clean": [["Утвердить план", False], ["Вернуть с замечанием", True]],
            "typed": [["Утвердить план", True], ["Вернуть с замечанием", False]], "sent": "поправь",
            "none": [["Вернуть с замечанием", True]], "resume": ["Продолжить планирование", {"name": "plan"}]})

    def test_the_consent_card_is_a_bold_question_points_and_a_main_auto(self):
        self.assertEqual(self.seen["consent"], {"title": "Согласен?", "points": ["первый", "второй"], "main": [True, False]})

    def test_the_plan_table_changes_a_row_and_starts_only_with_every_limit(self):
        self.assertEqual(self.seen["table"], {
            "text": True, "route": {"name": "route", "ticket": "02", "model": "sonnet", "effort": "high"}, "focus": [True, 1],
            "off": [False, True, True, False],
            "sent": {"name": "build", "limits": {"runs": 6, "minutes": 60, "tokens": 100, "usd": 2.5, "hours": 24}}})


    def test_a_hidden_limit_in_dollars_is_not_filled_with_undefined(self):
        self.assertNotIn("undefined", self.seen["byPlan"])

    def test_one_button_answers_every_question_and_keeps_the_refused_one(self):
        self.assertEqual(self.seen["all"], {
            "one": [True, True], "two": [False, True], "half": [False, True], "full": [False, False],
            "sent": [{"card": 21, "value": "первый"}, {"card": 22, "value": "второй"}],
            "left": [1, "второй", True, True, False]})

    def test_new_limits_are_one_form(self):
        form = self.seen["form"]
        self.assertEqual(json.loads(form["sent"].pop("value")),
                         {"runs": "7", "minutes": "3", "tokens": "3", "usd": "3", "hours": "3"})
        self.assertEqual(form, {"count": 5, "send": "Принять пределы", "start": ["3"] * 5,
                                "off": [True, True, True, False], "sent": {"card": 31}})

    def test_the_feed_is_copied_whole_without_the_token(self):
        copy = self.seen["copy"]
        self.assertEqual(copy["text"], copy["want"])
        self.assertNotIn("SECRET", copy["text"])
        self.assertEqual(copy["said"], "Скопировано")
        self.assertIn("Не скопировалось", copy["failed"])
        self.assertEqual(copy["selected"], ["feed"])

    def test_the_switch_of_the_agent_is_the_page_s_and_its_answer_is_marked_in_the_feed(self):
        agent = self.seen["agent"]
        self.assertEqual(agent["off"], ["Агент отвечает на вопросы: выключено", "false"])
        self.assertEqual(agent["askedOn"], {"name": "agent-answers", "on": True})            # включает только страница
        self.assertEqual(agent["on"], ["Агент отвечает на вопросы: включено", "true"])
        self.assertEqual(agent["askedOff"], {"name": "agent-answers", "on": False})
        self.assertEqual(agent["feed"], ["Где хранить?\nАгент ответил: SQLite", "А цвет?\nТы: синий"])

    def test_the_edges_move_are_remembered_and_come_back(self):
        size = self.seen["size"]
        side, feed = "clamp(16rem, %dpx, 70%%)", "clamp(8rem, %dpx, 85vh)"
        self.assertEqual(size["keys"], [{"--side": side % 424, "--feed": feed % 476}, {"sf-side": "424", "sf-feed": "476"}])
        self.assertEqual(size["now"], [40, "Ширина ленты"])
        self.assertEqual(size["drag"], [side % 500, None])
        self.assertEqual(size["again"], {"--side": side % 500, "--feed": feed % 476})
        self.assertEqual(size["reset"], [{}, {}])


class Words(unittest.TestCase):
    """Лента окна — без команд, сырого JSON и служебных названий шагов."""

    def test_the_feed_and_the_messages_are_said_in_plain_words(self):
        hub = web.Hub()
        for line in ('Agent: {"model": "haiku", "prompt": "x"}', 'Glob: {"pattern": "src/*.py"}',
                     "Bash: python .shopfloor/ap.py ticket 01 done --tests 3/0", "отклонено: Bash — из ap.py проходят только status",
                     "агент: сейчас выполню `ap.py tickets`"):
            hub.feed(line)
        fed = [e["data"]["text"] for e in hub.since(0)]
        self.assertEqual(fed[:2], ["Agent: …", "Glob: src/*.py"])
        said = "\n".join([*fed, *(plan.button_words(x) for x in (
            'таск 01: предел повторов/ремонтов достигнут (2). Не ходи по кругу: `ticket 01 fail --note "что блокирует"` и вопрос '
            "пользователю", "land 01: стоп на шаге «проверка» — красная: код 1, упало 1",
            'land 01: стоп на шаге «коммит» — git отказал (x)\n  сбой машины, не кода: ticket 01 fail --note "git отказал" и '
            "вопрос пользователю", "land 01: стоп на шаге «вне зоны» — изменено a.py\n  верни файл или назови причину (--allow путь)",
            "land 01: предупреждение — проверка неполная", "`ap.py check-plan` не пройден, или план изменился после него",
            "таск 01 упал — дальше решает пользователь: спроси его и, если он велел продолжать, повтори "
            '`ticket 01 reset --by-user "<его слова>"`',
            'finish заблокирован:\nСдать как есть можно только словами пользователя: finish --result "…" --by-user "<его цитата>"'))])
        for banned in ("ap.py", "ticket 01", "--note", "--allow", "--by-user", "--tests", "стоп на шаге", "land 01", '"model"',
                       "вопрос пользователю"):
            self.assertNotIn(banned, said)
        for part in ("предел повторов", "Таск 01 не принят — проверка не прошла: красная: код 1", "изменены файлы не из этого таска",
                     "кнопка «Вернуть в очередь»", "кнопка «Сдать с оговорками»", "проверка плана не пройдена"):
            self.assertIn(part, said)

    def test_the_texts_of_the_window_are_in_one_file(self):
        """В вызовах, которые что-то говорят человеку, нет русских строк: они все в `strings_ru.py`."""
        calls = {"say", "ask", "choose", "text", "approve", "Stop", "PlanError", "GuardError", "ViewError", "_doc", "add"}
        found = []
        for name in ("plan", "review", "engine", "serve", "firstrun", "words", "manifest_guard", "views"):
            tree = ast.parse((ROOT / "ide" / (name + ".py")).read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Call):
                    called = getattr(node.func, "attr", getattr(node.func, "id", ""))
                    if called in calls:
                        found += ["%s:%d" % (name, x.lineno) for arg in node.args for x in ast.walk(arg)
                                  if isinstance(x, ast.Constant) and isinstance(x.value, str) and re.search("[а-яё]", x.value, re.I)]
        self.assertEqual(found, [])


class PageFiles(unittest.TestCase):
    def read(self, name):
        return (PAGE / name).read_text(encoding="utf-8")

    def test_the_tab_icon_is_our_own_svg_inside_the_page(self):
        href = re.search(r'<link rel="icon" href="data:image/svg\+xml,([^"]+)">', self.read("index.html"))[1]
        root = ElementTree.fromstring(urllib.parse.unquote(href))
        self.assertEqual(root.tag, "{http://www.w3.org/2000/svg}svg")
        self.assertGreater(len(root), 0)
        self.assertEqual(web.CSP, "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src data:; "
                         "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")

    def test_a_row_has_the_colour_of_its_state_and_stays_readable(self):
        css = self.read("style.css")
        colours = {name: themes for name, *themes in re.findall(r"--([\w-]+): light-dark\((#\w{6}), (#\w{6})\)", css)}
        rows = {}
        for states, row in re.findall(r"(?m)^((?:\.ticket\.[\w-]+(?:, )?)+) \{ background: var\(--([\w-]+)\); \}", css):
            rows.update(dict.fromkeys(re.findall(r"\.ticket\.([\w-]+)", states), row))
        self.assertEqual(rows, {"pending": "row-pending", "in-progress": "row-work", "review": "row-work",
                                "repair": "row-work", "done": "row-done", "failed": "row-failed"})
        self.assertEqual(set(rows), set(t.engine.WORDS))

        def light(colour):
            parts = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
            parts = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in parts]
            return 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2]
        for row in set(rows.values()):
            for ink in ("text", "quiet", "accent", "good", "bad"):
                for theme in (0, 1):
                    low, high = sorted((light(colours[row][theme]), light(colours[ink][theme])))
                    with self.subTest(row=row, ink=ink, theme=theme):
                        self.assertGreaterEqual((high + 0.05) / (low + 0.05), 4.5)

    def test_every_caption_lives_in_the_strings_file(self):
        code = "\n".join(line for line in self.read("app.js").splitlines() if not line.strip().startswith("//"))
        for name, text in (("app.js", code), ("index.html", self.read("index.html")), ("style.css", self.read("style.css"))):
            self.assertIsNone(re.search("[а-яё]", re.sub(r"(?s)/\*.*?\*/", "", text), re.I), name)
        strings = self.read("strings.ru.js")
        used = set(re.findall(r"\bT\.(\w+)", code)) | set(re.findall(r'data-t="(\w+)"', self.read("index.html")))
        self.assertTrue(used)
        for key in used:
            self.assertRegex(strings, r"(?m)^  %s:" % key)

    def test_the_page_never_builds_html_from_text_and_loads_nothing_outside(self):
        for name in ("app.js", "index.html", "strings.ru.js", "style.css"):
            text = self.read(name)
            for banned in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "://"):
                self.assertNotIn(banned, text, name)
        self.assertEqual({"/" + p.name for p in PAGE.iterdir()} - {"/index.html"}, set(web.STATIC) - {"/"})
        self.assertNotRegex(self.read("index.html"), r"<script>|\son\w+=|style=")                # CSP их не пустит

    def test_there_is_no_field_for_a_key(self):
        self.assertEqual(re.findall(r"<(?:input|textarea)\b[^>]*>", self.read("index.html")),
                         ['<textarea id="task" rows="6">', '<input id="reserve" type="number" min="0" max="100" step="1">'])
        self.assertNotRegex(self.read("app.js"), r"password")

    def test_every_kind_has_words_on_the_page(self):
        strings = self.read("strings.ru.js")
        for name, keys in (("waits", t.engine.WAITS), ("statuses", t.engine.WORDS),
                           ("errors", ("running", "idle", "bad-request", "closed", "forbidden"))):
            block = re.search(r"(?ms)^  %s: \{(.*?)^  \}" % name, strings)[1]
            for key in keys:
                self.assertRegex(block, r'(?m)^    "?%s"?:' % key)


if __name__ == "__main__":
    unittest.main()
