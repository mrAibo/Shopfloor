"""Вход агента (docs/ide/protocol.md): права, карточки, переключатель, ожидание, второй взгляд. Настоящий сервер окна,
поддельный claude, временные папки; настоящих claude, dsh и codex нет.

Запуск:  python -m unittest discover -s tests -p test_ide_agent.py
"""
import contextlib
import hashlib
import io
import json
import os
import re
import stat
import sys
import threading
import time
import types
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock

import ide_fakes
import test_ide_engine as t
import test_ide_plan as planlab
import test_ide_web as w

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ide"))
import agent_door  # noqa: E402
import home  # noqa: E402
import manifest_guard  # noqa: E402
import plan  # noqa: E402
import review  # noqa: E402
import serve  # noqa: E402
import strings_ru as ui  # noqa: E402
import web  # noqa: E402

AGENT = "agent-token-9876543210abcdef"
PAGE_TOKEN = w.TOKEN
BAIT = w.BAIT
ASKED = "посмотри ещё раз, что получилось"


class Agent(w.Client):
    """Агент глазами сервера: токен агента, свои Host и Origin."""

    def __init__(self, port, token=AGENT):
        super().__init__(port, token)

    def get(self, path, token=True, **query):
        extra = "".join("&%s=%s" % (key, urllib.parse.quote(str(value))) for key, value in query.items())
        tail = (self.token if token is True else token) + extra if token else None
        return self.call("GET", path, token=tail if token else False)

    def do(self, name, **data):
        status, text, _ = self.call("POST", "/api/agent/do", dict(data, name=name))
        return status, json.loads(text)

    def state(self, **query):
        status, text, _ = self.get("/api/agent/state", **query)
        return status, json.loads(text)

    def wait(self, **query):
        status, text, _ = self.get("/api/agent/wait", **query)
        return status, json.loads(text)


def ordinary_card(hub, question="Где хранить дела?", options=("JSON", "SQLite")):
    """Вопрос модели сессии — обычная карточка; её держит свой поток, как у движка."""
    asked = {"question": question, "header": "База", "multiSelect": False, "options": [{"label": x} for x in options]}
    thread, result = w.aside(hub.choose, asked, True)
    number = w.wait_for(lambda: next((e["data"]["card"] for e in hub.since(0) if e["kind"] == "card"
                                      and e["data"]["question"] == question), None), 5)
    return thread, result, number


class Cards(unittest.TestCase):
    """Карточка знает, обычная ли она; ответ агента — отдельный путь со своими отказами."""

    def setUp(self):
        self.hub = web.Hub()

    def cards(self):
        return [e["data"] for e in self.hub.since(0) if e["kind"] == "card"]

    def closed(self):
        return [e["data"] for e in self.hub.since(0) if e["kind"] == "answered"]

    def open_cards_of(self, call, *args, count=1):
        """Вызов движка в своём потоке; ждём, пока появятся его `count` карточек → их данные."""
        before = len(self.cards())
        w.aside(call, *args)
        w.wait_for(lambda: len(self.cards()) == before + count, 5)
        return self.cards()[before:]

    def test_only_a_question_of_the_model_is_ordinary_and_the_rest_never_is(self):
        questions = [{"question": "Вопрос %d" % n, "options": []} for n in range(2)]
        found = []
        found += self.open_cards_of(self.hub.survey, questions, None, True, count=2)
        found += self.open_cards_of(self.hub.choose, questions[0], True)
        found += self.open_cards_of(self.hub.survey, questions, count=2)
        found += self.open_cards_of(self.hub.choose, questions[0])
        found += self.open_cards_of(self.hub.ask, "Согласен?", ["да"])
        found += self.open_cards_of(self.hub.text, "Что?")
        found += self.open_cards_of(self.hub.approve, "Готово?", "Утвердить", [])
        found += self.open_cards_of(self.hub.form, "Пределы", "Принять", [
            {"name": "a", "label": "a", "value": "1", "whole": True, "max": 9}])
        self.assertEqual([(c["type"], c["ordinary"]) for c in found], [
            ("choose", True), ("choose", True), ("choose", True), ("choose", False), ("choose", False), ("choose", False),
            ("ask", False), ("text", False), ("approve", False), ("form", False)])
        self.hub.close()

    def test_a_human_answer_says_who_gave_it(self):
        thread, result = w.aside(self.hub.ask, "Согласен?", ["да", "нет"])
        number = w.wait_for(lambda: self.cards() and self.cards()[0]["card"], 5)
        self.assertTrue(self.hub.answer(number, "да"))
        thread.join(5)
        self.assertEqual(self.closed(), [{"card": number, "value": "да", "by": "human"}])

    def test_the_agent_answers_an_ordinary_card_once_and_the_feed_says_so(self):
        thread, result, number = ordinary_card(self.hub)
        self.assertEqual(self.hub.answer_by_agent(number, "SQLite"), "ok")
        thread.join(5)
        self.assertEqual(self.hub.answer_by_agent(number, "JSON"), "closed")
        self.assertEqual(result, ["SQLite"])
        self.assertTrue(getattr(result[0], "by_agent", False))
        self.assertIsInstance(result[0], web.AgentWords)
        self.assertEqual(self.closed(), [{"card": number, "value": "SQLite", "by": "agent"}])
        lines = [e["data"]["text"] for e in self.hub.since(0) if e["kind"] == "say"]
        self.assertEqual(lines, ["Ответил агент: SQLite"])
        self.assertEqual(self.hub.context, [])                     # строка не уходит в «что нужно знать» следующей карточки

    def test_what_the_agent_said_is_masked_and_cut_in_the_feed(self):
        thread, result, number = ordinary_card(self.hub)
        self.assertEqual(self.hub.answer_by_agent(number, "ключ " + BAIT + " " + "я" * 400), "ok")
        thread.join(5)
        line = next(e["data"]["text"] for e in self.hub.since(0) if e["kind"] == "say")
        self.assertNotIn(BAIT[:8], line)
        self.assertIn("REDACTED", line)
        self.assertLessEqual(len(line), len("Ответил агент: ") + 300)
        self.assertTrue(line.endswith("…"))

    def test_a_secret_is_masked_before_the_cut_so_no_piece_of_it_is_left(self):
        thread, result, number = ordinary_card(self.hub)
        self.hub.answer_by_agent(number, "я" * 280 + " " + BAIT)
        thread.join(5)
        line = next(e["data"]["text"] for e in self.hub.since(0) if e["kind"] == "say")
        self.assertNotIn(BAIT[:6], line)

    def test_every_other_card_is_for_the_human_whatever_the_agent_sends(self):
        made = {"ask": (self.hub.ask, ("Согласен?", ["да", "нет"])), "text": (self.hub.text, ("Что?",)),
                "approve": (self.hub.approve, ("План готов. Утвердить?", "Утвердить план", [])),
                "choose": (self.hub.choose, ({"question": "Продолжить?", "options": [{"label": "да"}]},)),
                "form": (self.hub.form, ("Пределы", "Принять пределы", [
                    {"name": "runs", "label": "Запусков", "value": "3", "whole": True, "max": 9}]))}
        numbers = {}
        for name, (call, args) in made.items():
            w.aside(call, *args)
            numbers[name] = w.wait_for(lambda: next((c["card"] for c in self.cards() if c["card"] not in numbers.values()), None), 5)
        for name, number in numbers.items():
            for value in ("да", "Утвердить план", '{"runs": "3"}', "что угодно"):
                self.assertEqual(self.hub.answer_by_agent(number, value), "human-only", (name, value))
        self.assertEqual([e for e in self.hub.since(0) if e["kind"] == "answered"], [])
        self.assertEqual(len(self.hub.open_cards()), 5)
        self.hub.close()

    def test_a_closed_card_and_an_empty_answer_are_closed(self):
        thread, result, number = ordinary_card(self.hub)
        for empty in ("", "   ", "\n"):
            self.assertEqual(self.hub.answer_by_agent(number, empty), "closed", repr(empty))
        self.assertEqual(self.hub.answer_by_agent(number + 40, "да"), "closed")
        self.assertEqual(len(self.hub.open_cards()), 1)
        self.hub.close()
        thread.join(5)
        self.assertEqual(self.hub.answer_by_agent(number, "да"), "closed")          # снята остановкой

    def test_open_cards_are_those_without_an_answer(self):
        thread, _, number = ordinary_card(self.hub)
        w.aside(self.hub.ask, "Согласен?", ["да"])
        w.wait_for(lambda: len(self.hub.open_cards()) == 2, 5)
        found = {c["card"]: c for c in self.hub.open_cards()}
        self.assertEqual(set(found[number]), {"card", "type", "question", "header", "options", "multi", "ordinary", "send"})
        self.assertEqual((found[number]["type"], found[number]["ordinary"], found[number]["header"]), ("choose", True, "База"))
        self.assertEqual([o["label"] for o in found[number]["options"]], ["JSON", "SQLite"])
        self.hub.answer_by_agent(number, "JSON")
        thread.join(5)
        self.assertEqual([c["question"] for c in self.hub.open_cards()], ["Согласен?"])
        self.hub.close()


class Heard(t.Case):
    """Слова агента не слова пользователя: на каждом пути ввода — отдельный тест."""

    COUNT = 1

    def test_the_words_of_the_agent_are_not_remembered_and_the_words_of_the_user_are(self):
        manifest_guard.heard(str(self.project), web.AgentWords("убери R01, он не нужен"))
        self.assertEqual(manifest_guard._load(str(self.project))["words"], [])
        manifest_guard.heard(str(self.project), "убери R01, он не нужен")
        self.assertEqual(manifest_guard._load(str(self.project))["words"], ["убери R01, он не нужен"])


class Roles(t.Case):
    """Какой вопрос обычный: решает код, а не слова вопроса."""

    COUNT = 1

    def session(self, role, human):
        """Сессия роли без движка: `_talk` берёт у неё книгу, человека, проект и `_ordinary`."""
        me = types.SimpleNamespace(book={"role": role}, say=lambda text: None, human=human, project=str(self.project),
                                   pressed=False)
        me._ordinary = lambda: plan.Planning._ordinary(me)
        return me

    def talk(self, role, kind):
        seen = []
        me = self.session(role, types.SimpleNamespace(choose=lambda question, ordinary=False: seen.append(ordinary) or "ок"))
        wait = {"kind": kind, "note": "", "since": "2026-01-01T10:00:00+03:00"} if kind else None
        plan.Planning._talk(me, wait, "вопрос")
        return seen, me.pressed

    def test_the_briefing_of_the_planner_and_of_the_review_is_ordinary(self):
        for role in ("planner", "review"):
            self.assertEqual(self.talk(role, "briefing"), ([True], True), role)

    def test_the_rest_of_the_waits_and_the_silence_are_for_the_human(self):
        for role, kind in (("acceptance", "briefing"), ("planner", "action"), ("planner", "stop"), ("review", "action"),
                           ("planner", None), ("review", None)):
            self.assertEqual(self.talk(role, kind)[0], [False], (role, kind))

    def test_the_rules_of_the_planner_and_of_the_review_explain_the_mark_of_the_agent(self):
        mark = "«%s»" % plan.BY_AGENT.split(":")[0]
        for name, rules in (("planner", plan.RULES), ("review", review.RULES)):
            text = " ".join(rules.split())
            for part in (mark, "не сам пользователь", "не снимай", "не откладывай"):
                self.assertIn(part, text, name)
        self.assertIn("сдачу «с оговорками» по нему не готовь", " ".join(review.RULES.split()))

    def test_an_answer_of_the_agent_is_marked_and_does_not_count_as_a_paid_go_ahead(self):
        human = types.SimpleNamespace(choose=lambda question, ordinary=False: web.AgentWords("поиск не нужен"))
        me = self.session("planner", human)
        prompt = plan.Planning._talk(me, {"kind": "briefing", "note": "", "since": "x"}, "вопрос")
        self.assertEqual(prompt, "Ответ агента пользователя: поиск не нужен\n\n" + plan.NEXT)
        self.assertFalse(me.pressed)                                          # платный ход разрешает только человек
        self.assertEqual(manifest_guard._load(str(self.project))["words"], [])
        human.choose = lambda question, ordinary=False: "поиск нужен"
        self.assertEqual(plan.Planning._talk(me, {"kind": "briefing", "note": "", "since": "x"}, "вопрос"),
                         "Ответ пользователя: поиск нужен\n\n" + plan.NEXT)
        self.assertTrue(me.pressed)
        self.assertEqual(manifest_guard._load(str(self.project))["words"], ["поиск нужен"])


PDF = {"question": "Что делать с экспортом в PDF?", "header": "PDF", "multiSelect": False,
       "options": [{"label": "Оставить отложенным"}, {"label": "Сделать"}]}
PDF_WORDS = "Экспорт в PDF не нужен"
# планировщик снимает R02 и в основании цитирует слова ответа на свой вопрос
DROPPED = [planlab.BRIEF_FILE, *planlab.write_spec(status="dropped", why="пользователь: «%s»" % PDF_WORDS),
           planlab.wait("spec"), planlab.end()]


class Planned(planlab.Case):
    """Вопросы сессии планировщика: ответ агента помечен для модели и не слова пользователя (на каждом пути ввода)."""

    def open_cards_with(self, part):
        return [c for c in self.hub.open_cards() if part in c["question"]]

    def agent_answers(self, part, value):
        """Агент отвечает на открытую карточку с `part` в вопросе → итог `answer_by_agent`."""
        card = w.wait_for(lambda: next(iter(self.open_cards_with(part)), None), 30)
        self.assertTrue(card, self.output())
        self.answered.append(card["card"])                       # `go` не должен принять её за неотвеченную
        return self.hub.answer_by_agent(card["card"], value)

    def heard(self):
        return manifest_guard._load(str(self.project))["words"]

    def test_the_question_of_the_planner_goes_to_the_model_marked_and_is_not_the_words_of_the_user(self):
        self.turns([planlab.ask_user(planlab.QUESTION), *planlab.SPEC_TURN], planlab.PLAN_TURN)
        self.assertIn("Где хранить", self.begin())
        self.assertEqual([c["ordinary"] for c in self.open_cards_with("Где хранить")], [True])
        self.assertEqual(self.agent_answers("Где хранить", "возьмите SQLite, он быстрее"), "ok")
        self.done(self.go())
        reply = self.claude.calls("asked")[0]["reply"]["updatedInput"]["answers"]
        self.assertEqual(reply, {"Где хранить дела?": "Ответ агента пользователя: возьмите SQLite, он быстрее"})
        self.assertNotIn("возьмите SQLite, он быстрее", self.heard())
        self.assertIn(planlab.TASK, self.heard())                 # слова самой задачи — пользователя
        by = [e["data"]["by"] for e in self.hub.since(0) if e["kind"] == "answered" and e["data"]["value"] is not None]
        self.assertIn("agent", by)

    def test_the_marked_answer_survives_a_kill_and_is_marked_again_after_it(self):
        """Ответ лежит на диске с пометкой: после перезапуска окна модель получает его так же."""
        self.turns([planlab.ask_user(planlab.FOUR[0], planlab.FOUR[1]), *planlab.SPEC_TURN], planlab.PLAN_TURN)
        self.assertIn("Где хранить", self.begin())
        self.assertEqual(self.agent_answers("Где хранить", "JSON"), "ok")
        w.wait_for(lambda: self.record() and self.record().get("asked")
                   and self.record()["asked"]["answers"][0] == "Ответ агента пользователя: JSON", 10)
        self.assertEqual(self.record()["asked"]["answers"], ["Ответ агента пользователя: JSON", None])

    def test_the_briefing_answer_of_the_agent_is_marked_for_the_model(self):
        self.turns([planlab.wait("briefing"), planlab.end("Нужен ли поиск?")], planlab.SPEC_TURN, planlab.PLAN_TURN)
        self.assertIn("вопросы по задаче", self.begin())
        self.assertEqual([c["ordinary"] for c in self.open_cards_with("вопросы по задаче")], [True])
        self.assertEqual(self.agent_answers("вопросы по задаче", "поиск не нужен; цвет любой"), "ok")
        self.done(self.go())
        self.assertTrue(self.prompts()[1].startswith("Ответ агента пользователя: поиск не нужен; цвет любой\n\n"))
        self.assertNotIn("поиск не нужен; цвет любой", self.heard())

    def test_a_wait_for_an_action_is_never_an_ordinary_question(self):
        self.turns([planlab.wait("action", "два таска?"), planlab.end("Что делаем?")])
        self.assertIn("действие за тобой", self.begin())
        card = self.open_cards_with("действие за тобой")[0]
        self.assertFalse(card["ordinary"])
        self.assertEqual(self.hub.answer_by_agent(card["card"], "да"), "human-only")
        self.assertEqual(len(self.hub.open_cards()), 1)
        self.hub.close()

    def test_a_row_dropped_by_the_words_of_the_agent_gets_the_card_of_the_check(self):
        self.turns([planlab.ask_user(PDF), *DROPPED])
        self.assertIn("Что делать с экспортом", self.begin())
        self.assertEqual(self.agent_answers("Что делать с экспортом", PDF_WORDS), "ok")
        self.assertIn("R02: строка снята без твоих слов", self.go())
        card = self.open_cards_with("Требование изменено")[0]
        self.assertFalse(card["ordinary"])
        self.assertEqual(self.hub.answer_by_agent(card["card"], "подтвердить своими словами"), "human-only")
        self.hub.close()

    def test_the_same_words_of_the_user_do_drop_the_row_without_a_card(self):
        """Контроль: слова те же, ответил человек — строка принимается; значит, карточку выше дало именно «ответил агент»."""
        self.turns([planlab.ask_user(PDF), *DROPPED], planlab.PLAN_TURN)
        self.rules["Что делать с экспортом"] = PDF_WORDS
        self.done(self.begin())
        self.assertEqual({r["id"]: r["status"] for r in manifest_guard.rows(self.base)}["R02"], "dropped")
        self.assertEqual(self.cards("Требование изменено"), [])


class Gate(t.Case):
    """Окно с двумя дверями: страница (токен страницы) и агент (токен агента); настоящий сервер, поддельный claude."""

    person, build, finished, output, question = (w.Window.person, w.Window.build, w.Window.finished, w.Window.output,
                                                 w.Window.question)

    def setUp(self):
        super().setUp()
        ide_fakes.no_review(self)
        self.open_window()
        self.addCleanup(self.nothing_leaks)

    def open_window(self):
        self.hub = web.Hub()
        self.app = serve.App(str(self.project), self.hub, find=self.claude.find, clock=lambda: time.time() + t.LATER)
        self.server = web.make_server(self.hub, self.app, PAGE_TOKEN, agent_token=AGENT)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.addCleanup(self.app.shutdown, 5)
        self.client, self.asked = w.Client(self.server.server_port), []
        self.agent = Agent(self.server.server_port)

    def nothing_leaks(self):
        """Токен страницы агент не видит ни в одном ответе, токен агента страница — тоже."""
        self.assertNotIn(PAGE_TOKEN, "".join(self.agent.seen))
        self.assertNotIn(AGENT, "".join(self.client.seen))

    def fingerprint(self):
        """Всё, что агент менять не вправе: запись прогона, события, карточки, запуски модели, резерв, окно."""
        return {"state": hashlib.sha256((self.base / "state.js").read_bytes()).hexdigest(), "seq": self.hub.seq,
                "cards": [c["card"] for c in self.hub.open_cards()], "sessions": len(self.claude.sessions()),
                "running": self.app.running, "reserve": self.app.state()["reserve"],
                "statuses": self.statuses(), "answers": self.app.agent_answers}

    def refused(self, name, button, **data):
        """Агент просит `name`: 403 `human-only`, в подсказке настоящая кнопка окна, ничего не изменилось."""
        before = self.fingerprint()
        status, body = self.agent.do(name, **data)
        self.assertEqual((status, body["ok"], body["error"]), (403, False, "human-only"), (name, body))
        self.assertIn(button, body["todo"], (name, body))
        self.assertEqual(self.fingerprint(), before, name)
        return body

    def open_card(self, call, *args):
        """Карточка человеку, как её открывает движок (в своём потоке) → номер."""
        before = {c["card"] for c in self.hub.open_cards()}
        thread, result = w.aside(call, *args)
        number = w.wait_for(lambda: next((c["card"] for c in self.hub.open_cards() if c["card"] not in before), None), 5)
        self.assertTrue(number)
        return number, thread, result

    def switch(self, on):
        self.assertEqual(self.client.post("/api/action", name="agent-answers", on=on), (200, {"ok": True}))

    def human_closes(self, number, value, thread):
        """Человек отвечает кнопкой страницы: карточка с отказа агента не потеряна."""
        self.assertEqual(self.client.post("/api/answer", card=number, value=value), (200, {"ok": True}))
        thread.join(5)


class Doors(Gate):
    def test_the_token_of_the_page_opens_nothing_of_the_agent(self):
        page = w.Client(self.server.server_port)
        for method, path, body in (("GET", "/api/agent/state", None), ("GET", "/api/agent/wait", None),
                                   ("GET", "/api/agent/ticket", None), ("POST", "/api/agent/do", {"name": "stop"})):
            self.assertEqual(page.call(method, path, body)[0], 403, path)
        self.assertEqual(self.app.running, False)

    def test_the_token_of_the_agent_opens_nothing_of_the_page(self):
        spy = w.Client(self.server.server_port, AGENT)
        for method, path, body in (("GET", "/api/state", None), ("GET", "/api/events", None), ("GET", "/api/ticket", None),
                                   ("POST", "/api/action", {"name": "stop"}), ("POST", "/api/answer", {"card": 1, "value": "да"}),
                                   ("POST", "/api/words", {"kind": "finish", "ident": "", "text": "сдать как есть"})):
            self.assertEqual(spy.call(method, path, body)[0], 403, path)
        self.assertEqual(self.fingerprint()["seq"], 0)
        for path in web.STATIC:                                       # файлы страницы токена не требуют ни у кого
            self.assertEqual(spy.call("GET", path, token=None)[0], 200)

    def test_no_token_a_wrong_one_a_foreign_host_origin_or_site_is_refused_on_every_agent_path(self):
        port = self.server.server_port
        for method, path, body in (("GET", "/api/agent/state", None), ("GET", "/api/agent/wait", None),
                                   ("GET", "/api/agent/ticket", None), ("POST", "/api/agent/do", {"name": "stop"})):
            for wrong in ({"token": None}, {"token": "другой".encode().hex()}, {"Host": "evil.example"},
                          {"Host": "evil.example:%d" % port}, {"Host": None}, {"Origin": "http://evil.example"},
                          {"Origin": "http://127.0.0.1:%d" % (port + 1)}, {"Origin": "null"}, {"Sec_Fetch_Site": "cross-site"}):
                with self.subTest(path=path, wrong=wrong):
                    self.assertEqual(self.agent.call(method, path, body, **wrong)[0], 403)
        self.assertEqual(self.agent.call("POST", "/api/agent/do", {"name": "stop"}, Origin=None)[0], 403)
        for kind in ("text/plain", None):
            self.assertEqual(self.agent.call("POST", "/api/agent/do", {"name": "stop"}, Content_Type=kind)[0], 403)
        self.assertEqual(self.agent.call("POST", "/api/agent/do", raw=b"x" * (web.BODY_MAX + 1))[0], 413)
        self.assertEqual(self.agent.call("POST", "/api/agent/do", {"name": "stop"}, Content_Length="-1")[0], 400)
        for raw in (b"{", b"[]", b"{}", b'{"name": 1}'):
            self.assertEqual(self.agent.call("POST", "/api/agent/do", raw=raw)[0], 400, raw)
        self.assertEqual(self.agent.call("GET", "/api/agent/state", Host="localhost:%d" % port)[0], 200)

    def test_without_the_token_of_an_agent_the_window_has_no_agent_paths(self):
        server = web.make_server(web.Hub(), w.FakeApp(), PAGE_TOKEN)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        for token in (AGENT, PAGE_TOKEN):
            for method, path in (("GET", "/api/agent/state"), ("POST", "/api/agent/do")):
                client = w.Client(server.server_port, token)
                self.assertIn(client.call(method, path, {"name": "stop"} if method == "POST" else None)[0], (403, 404), path)

    def test_the_agent_reads_the_picture_and_never_the_address_of_the_window(self):
        self.client.state()
        status, state = self.agent.state(full="1")
        self.assertEqual(status, 200)
        text = json.dumps(state, ensure_ascii=False)
        self.assertNotIn("?t=", text)
        self.assertNotIn(PAGE_TOKEN, text)
        self.assertEqual({"phase", "running", "stopping", "last", "title", "tickets", "waiting", "cards", "agent_answers",
                          "feed", "left", "spend", "checks", "cursor", "problem", "report", "landed", "requirements"},
                         set(state))
        self.assertEqual((state["phase"], state["running"], state["agent_answers"]), ("build", False, False))
        self.assertEqual([x["id"] for x in state["tickets"]], ["01", "02"])
        self.assertEqual(set(state["tickets"][0]), {"id", "title", "status", "why"})
        self.assertNotIn("report", self.agent.state()[1])                      # без full — только главное
        status, text, _ = self.agent.get("/api/agent/ticket", ticket="01")
        self.assertEqual((status, json.loads(text)["commit"]), (200, None))
        self.assertEqual(self.agent.get("/api/agent/ticket", ticket="99")[0], 404)


class Refusals(Gate):
    """По тесту на каждое решение, которое остаётся человеку: сервер отказывает, названа кнопка, ничего не изменилось."""

    def test_the_paid_start_and_its_limits_stay_with_the_human(self):
        limits = {"runs": 5, "minutes": 30, "tokens": 100000, "usd": 5, "hours": 12}
        self.refused("build", "Начать сборку")
        self.refused("build", "Начать сборку", limits=limits)
        self.refused("reserve", "Резерв подписки", reserve=50)
        self.refused("continue", "Продолжить")
        self.assertEqual(self.claude.sessions(), [])
        number, thread, _ = self.open_card(self.hub.form, ui.LIMITS_FORM, ui.LIMITS_SEND, [
            {"name": "runs", "label": "Запусков модели", "value": "6", "whole": True, "max": 1000}])
        self.switch(True)                                           # даже включённый переключатель этого не открывает
        self.assertEqual(self.agent.do("answer", card=number, value='{"runs": "6"}')[0], 403)
        self.human_closes(number, '{"runs": "6"}', thread)

    def test_the_permit_card_is_not_for_the_agent(self):
        button = ui.PERMIT_BUTTON % (plan.PLANNERS["sonnet"], ui.runs(10))
        number, thread, _ = self.open_card(self.hub.ask, ui.PERMIT_ASK_PLAN % (ui.runs(10), 90, 10000000, 24),
                                           [button, ui.CHANGE_LIMITS, ui.NO])
        self.switch(True)
        before = self.fingerprint()
        status, body = self.agent.do("answer", card=number, value=button)
        self.assertEqual((status, body["error"]), (403, "human-only"))
        for label in (button, ui.CHANGE_LIMITS, ui.NO):
            self.assertIn(label, body["todo"])
        self.assertIn("Разрешить планирование", body["todo"])                 # и на какой карточке
        self.assertEqual(self.fingerprint(), before)
        self.human_closes(number, button, thread)

    def test_the_approval_of_the_spec_and_of_the_plan_stays_with_the_human(self):
        for ask, label in ((ui.SPEC_ASK, ui.APPROVE["spec"]), (ui.PLAN_ASK % 2, ui.APPROVE["plan"])):
            with self.subTest(label):
                number, thread, _ = self.open_card(self.hub.approve, ask, label, [{"title": "spec.md", "text": "т", "open": False}])
                self.switch(True)
                before = self.fingerprint()
                for value in (label, "верни, не нравится"):
                    status, body = self.agent.do("answer", card=number, value=value)
                    self.assertEqual((status, body["error"]), (403, "human-only"), value)
                    self.assertIn(label, body["todo"])
                    self.assertIn(ask[:20], body["todo"])
                self.assertEqual(self.fingerprint(), before)
                self.human_closes(number, label, thread)
        self.refused("approve", ui.APPROVE["spec"])
        self.refused("approve", ui.APPROVE["plan"])

    def test_the_acceptance_of_the_delivery_stays_with_the_human(self):
        number, thread, _ = self.open_card(self.hub.approve, ui.ACCEPT_ASK, ui.ACCEPT, [{"title": "report.md", "text": "т", "open": True}])
        self.switch(True)
        status, body = self.agent.do("answer", card=number, value=ui.ACCEPT)
        self.assertEqual((status, body["error"]), (403, "human-only"))
        self.assertIn("«%s»" % ui.ACCEPT, body["todo"])
        self.human_closes(number, ui.ACCEPT, thread)
        self.refused("accept", ui.ACCEPT)

    def test_the_choice_of_opus_fable_astra_and_of_a_ticket_model_stays_with_the_human(self):
        for model in ("opus", "fable", "astra"):
            self.refused("plan", "Начать планирование", task="сделай список дел", model=model)
        self.refused("route", "Модель таска", ticket="01", model="haiku", effort="low")
        self.refused("model", "Начать планирование")
        self.assertEqual(self.claude.sessions(), [])

    def test_the_overage_card_is_not_for_the_agent(self):
        number, thread, _ = self.open_card(self.hub.ask, ui.OVERAGE_ASK, [ui.OVERAGE_STOP, ui.OVERAGE_GO])
        self.switch(True)
        status, body = self.agent.do("answer", card=number, value=ui.OVERAGE_GO)
        self.assertEqual((status, body["error"]), (403, "human-only"))
        self.assertIn(ui.OVERAGE_GO, body["todo"])
        self.human_closes(number, ui.OVERAGE_STOP, thread)
        self.refused("overage", ui.OVERAGE_GO)

    def test_dropping_a_requirement_stays_with_the_human_by_words_and_by_the_card_of_the_check(self):
        self.refused("drop", "Снять", ident="R01", text="убери этот пункт, он не нужен")
        shown = "R01: строка снята без твоих слов\nбыло: | R01 | «нужно 1» | in-spec |"
        number, thread, _ = self.open_card(self.hub.ask, ui.ROW_CHANGED % (shown, ""), [ui.PUT_ROW_BACK, ui.CONFIRM_ROW])
        self.switch(True)
        status, body = self.agent.do("answer", card=number, value=ui.CONFIRM_ROW)
        self.assertEqual((status, body["error"]), (403, "human-only"))
        self.assertIn(ui.CONFIRM_ROW, body["todo"])
        self.assertIn(ui.PUT_ROW_BACK, body["todo"])
        self.human_closes(number, ui.PUT_ROW_BACK, thread)

    def test_returning_a_failed_ticket_stays_with_the_human_by_the_button_and_by_words(self):
        t.run_moves.move_ticket(str(self.base), ["01"], "start")
        t.run_moves.move_ticket(str(self.base), ["01"], "fail", note="красная")
        self.refused("return", "Вернуть в очередь", ticket="01")
        self.refused("reset", "Вернуть в очередь", ident="01", text="проверку починил")
        self.refused("restore", "Вернуть на место", ticket="01")
        self.assertEqual(self.statuses(), ["failed", "pending"])

    def test_handing_in_with_reservations_stays_with_the_human(self):
        self.refused("finish", "Сдать с оговорками", ident="", text="сдавай как есть")

    def test_what_is_not_in_the_list_of_the_agent_is_refused_in_words(self):
        self.refused("repo", "Создать репозиторий")
        self.refused("check", "Проверить снова")
        self.refused("open", "Открыть в редакторе", path="check.py")
        self.refused("agent-answers", "Агент отвечает на вопросы", on=True)
        self.assertFalse(self.app.agent_answers)
        for name in ("frobnicate", "BUILD", "", "rm -rf"):
            before = self.fingerprint()
            status, body = self.agent.do(name)
            self.assertEqual((status, body["error"]), (403, "human-only"), name)
            self.assertTrue(body["todo"])
            self.assertEqual(self.fingerprint(), before)

    def test_every_caption_in_a_hint_is_a_real_button_or_text_of_the_window(self):
        def strings(value):
            if isinstance(value, str):
                yield value
            elif isinstance(value, dict):
                for item in value.values():
                    yield from strings(item)
            elif isinstance(value, (tuple, list)):
                for item in value:
                    yield from strings(item)
        page = (ROOT / "ide" / "page" / "strings.ru.js").read_text(encoding="utf-8")
        known = " ".join([page, *(text for name in dir(ui) if name.isupper() for text in strings(getattr(ui, name)))])
        for name in agent_door.HUMAN_ONLY:
            todo = agent_door.refusal(name)["todo"]
            self.assertTrue(todo.endswith("."), name)
            quoted = re.findall("«([^»]+)»", todo)
            self.assertTrue(quoted, name)
            for caption in quoted:
                self.assertIn(caption.rstrip(":"), known, (name, caption))

    def test_a_plan_outside_the_task_phase_is_refused_with_the_button_to_press(self):
        status, body = self.agent.do("plan", task="сделай список дел")                  # у проекта уже есть прогон
        self.assertEqual((status, body["error"]), (403, "human-only"))
        self.assertTrue("Продолжить" in body["todo"] or "Начать сборку" in body["todo"], body)
        self.assertEqual(self.claude.sessions(), [])
        self.assertFalse(self.app.running)


class Answers(Gate):
    """Обычные вопросы: агент отвечает, только когда человек включил это в окне."""

    def test_the_switch_is_off_in_a_new_window_and_only_the_page_turns_it(self):
        thread, result, number = ordinary_card(self.hub)
        self.assertEqual(self.client.state()["agent"], {"answers": False})
        before = self.fingerprint()
        status, body = self.agent.do("answer", card=number, value="SQLite")
        self.assertEqual((status, body["error"]), (403, "agent-answers-off"))
        self.assertIn("Агент отвечает на вопросы", body["todo"])
        self.assertEqual(self.fingerprint(), before)
        self.switch(True)
        self.assertEqual(self.client.state()["agent"], {"answers": True})
        self.assertEqual(self.agent.state()[1]["agent_answers"], True)
        self.assertEqual(self.agent.do("answer", card=number, value="SQLite"), (200, {"ok": True}))
        thread.join(5)
        self.assertEqual(result, ["SQLite"])
        self.assertTrue(result[0].by_agent)
        self.switch(False)
        thread, result, number = ordinary_card(self.hub, "Какой язык?")
        self.assertEqual(self.agent.do("answer", card=number, value="Русский")[1]["error"], "agent-answers-off")
        self.hub.close()
        self.open_window()                                                       # новое окно — снова выключено
        self.assertEqual(self.client.state()["agent"], {"answers": False})

    def test_the_page_flips_the_switch_only_with_a_real_boolean(self):
        for wrong in ({}, {"on": 1}, {"on": "true"}, {"on": None}, {"on": [True]}):
            self.assertEqual(self.client.post("/api/action", name="agent-answers", **wrong),
                             (409, {"ok": False, "error": "bad-request"}), wrong)
        self.assertFalse(self.app.agent_answers)

    def test_the_answer_of_the_agent_is_seen_in_the_feed_with_who_gave_it(self):
        self.switch(True)
        thread, result, number = ordinary_card(self.hub)
        self.assertEqual(self.agent.do("answer", card=number, value="SQLite, он быстрее")[0], 200)
        thread.join(5)
        events = self.hub.since(0)
        self.assertEqual([e["data"] for e in events if e["kind"] == "answered"],
                         [{"card": number, "value": "SQLite, он быстрее", "by": "agent"}])
        self.assertIn("Ответил агент: SQLite, он быстрее", [e["data"]["text"] for e in events if e["kind"] == "say"])
        self.assertIn("Ответил агент: SQLite, он быстрее", "\n".join(x["text"] for x in self.agent.state()[1]["feed"] if x["text"]))

    def test_the_switch_does_not_open_the_cards_of_the_human(self):
        self.switch(True)
        made = [(self.hub.ask, ("Согласен?", ["да", "нет"])), (self.hub.text, ("Что?",)),
                (self.hub.approve, ("План готов. Утвердить?", "Утвердить план", [])),
                (self.hub.choose, ({"question": "Продолжить?", "options": [{"label": "да"}, {"label": "нет"}]},)),
                (self.hub.form, ("Пределы", "Принять пределы", [{"name": "runs", "label": "Запусков", "value": "3",
                                                                    "whole": True, "max": 9}]))]
        for call, args in made:
            number, thread, _ = self.open_card(call, *args)
            before = self.fingerprint()
            for value in ("да", "Утвердить план", '{"runs": "3"}', "своими словами"):
                status, body = self.agent.do("answer", card=number, value=value)
                self.assertEqual((status, body["ok"], body["error"]), (403, False, "human-only"), (args[0], value))
            self.assertEqual(self.fingerprint(), before)
        self.assertEqual(len(self.hub.open_cards()), 5)
        self.hub.close()

    def test_a_closed_card_an_unknown_one_and_an_empty_answer_are_closed(self):
        self.switch(True)
        thread, result, number = ordinary_card(self.hub)
        for empty in ("", "  ", "\n"):
            self.assertEqual(self.agent.do("answer", card=number, value=empty), (409, {"ok": False, "error": "closed"}), repr(empty))
        self.assertEqual(self.agent.do("answer", card=number + 9, value="да")[1]["error"], "closed")
        self.assertEqual(self.agent.do("answer", card=number, value="JSON")[0], 200)
        thread.join(5)
        self.assertEqual(self.agent.do("answer", card=number, value="SQLite"), (409, {"ok": False, "error": "closed"}))
        thread, result, other = ordinary_card(self.hub, "Какой язык?")
        self.hub.close()                                                 # снята остановкой
        thread.join(5)
        self.assertEqual(self.agent.do("answer", card=other, value="да"), (409, {"ok": False, "error": "closed"}))
        for wrong in ({}, {"card": "1", "value": "да"}, {"card": True, "value": "да"}, {"card": 1, "value": 5}):
            self.assertEqual(self.agent.do("answer", **wrong)[0], 400, wrong)

    def test_two_agents_answer_one_card_and_only_one_is_taken(self):
        self.switch(True)
        thread, result, number = ordinary_card(self.hub)
        codes, gate = [], threading.Barrier(2)

        def answer(who):
            client = Agent(self.server.server_port)
            gate.wait(5)
            codes.append(client.do("answer", card=number, value="ответ %d" % who)[0])
        threads = [threading.Thread(target=answer, args=(n,)) for n in (1, 2)]
        for one in threads:
            one.start()
        for one in threads:
            one.join(10)
        self.assertEqual(sorted(codes), [200, 409])
        thread.join(5)
        self.assertEqual(len(result), 1)
        self.assertEqual(len([e for e in self.hub.since(0) if e["kind"] == "answered"]), 1)

    def test_a_card_of_a_real_stuck_ticket_is_the_human_s_even_with_the_switch_on(self):
        self.plan({1: [[t.answer("BLOCKED\nBLOCKERS: нужен цвет")], t.work(1)], 2: [t.work(2)]})
        self.switch(True)
        self.person({"не может продолжать таск 01": None})
        self.build()
        number = self.question("не может продолжать таск 01")
        self.assertTrue(number, self.output())
        before = self.fingerprint()
        status, body = self.agent.do("answer", card=number, value="синий")
        self.assertEqual((status, body["error"]), (403, "human-only"))
        self.assertIn("не может продолжать таск 01", body["todo"])
        self.assertEqual(self.fingerprint(), before)
        self.assertEqual(self.client.post("/api/answer", card=number, value="синий"), (200, {"ok": True}))
        self.assertEqual(self.finished()["code"], 0, self.output())
        self.assertEqual(self.statuses(), ["done", "done"])

    def test_the_cards_of_a_real_build_are_for_the_human_whatever_the_switch(self):
        self.switch(True)
        self.build()
        w.wait_for(lambda: self.hub.open_cards(), 30)
        seen = []
        for _ in range(3):                                               # согласие, разрешение — что бы ни открылось
            for card in self.hub.open_cards():
                status, body = self.agent.do("answer", card=card["card"], value=(card["options"] or [{"label": "да"}])[0]["label"])
                self.assertEqual((status, body["error"]), (403, "human-only"), card["question"])
                seen.append(card["question"])
            time.sleep(0.1)
        self.assertTrue(seen)
        self.person()
        self.assertEqual(self.finished()["code"], 0, self.output())
        self.assertEqual([e["data"]["by"] for e in self.hub.since(0) if e["kind"] == "answered"
                          and e["data"]["value"] is not None].count("agent"), 0)


class Waiting(Gate):
    """`wait`: одна команда, молчит до карточки, конца, остановки или своего срока."""

    def spent(self, call):
        start = time.monotonic()
        result = call()
        return result, time.monotonic() - start

    def test_with_nothing_running_and_no_card_it_says_idle_at_once(self):
        (status, body), took = self.spent(lambda: self.agent.wait(timeout=30))
        self.assertEqual((status, body["event"]), (200, "idle"))
        self.assertLess(took, 5)
        self.assertEqual(body["cursor"], self.hub.seq)

    def test_it_is_silent_until_a_new_card_opens_and_does_not_tell_it_twice(self):
        self.app.running = True                                          # как у идущего прогона
        answers = []
        thread = threading.Thread(target=lambda: answers.append(self.agent.wait(timeout=30)), daemon=True)
        thread.start()
        time.sleep(0.6)
        self.assertEqual((thread.is_alive(), answers), (True, []))        # до события — ни байта
        self.hub.say("пока ничего важного")
        self.hub.feed("Read: файл")
        time.sleep(0.3)
        self.assertEqual((thread.is_alive(), answers), (True, []))        # лента — не событие
        number, ask, _ = self.open_card(self.hub.ask, "Согласен?", ["да", "нет"])
        thread.join(10)
        (status, body), = answers
        self.assertEqual((status, body["event"], [c["card"] for c in body["cards"]]), (200, "card", [number]))
        self.assertEqual(body["cards"][0]["may_answer"], False)
        self.assertIn("«да»", body["cards"][0]["todo"])
        (status, again), took = self.spent(lambda: self.agent.wait(timeout=1))     # та же открытая карточка — не новость
        self.assertEqual((again["event"], took >= 0.9), ("timeout", True))
        self.assertEqual(self.agent.wait(since=0, timeout=2)[1]["event"], "card")   # `since` заменяет курсор сервера
        self.human_closes(number, "да", ask)
        self.app.running = False

    def test_it_returns_with_the_code_and_the_reason_when_the_engine_ends(self):
        self.person({"Согласен": "нет"})
        self.build()
        self.assertEqual(self.finished()["code"], 1)
        status, body = self.agent.wait(timeout=5)
        self.assertEqual((status, body["event"], body["code"]), (200, "finished", 1))
        self.assertIn("без согласия", body["reason"])
        self.assertEqual(self.agent.wait(timeout=5)[1]["event"], "idle")  # конец рассказан один раз

    def test_a_build_goes_to_the_end_card_by_card(self):
        self.build()
        told = []
        for _ in range(12):
            status, body = self.agent.wait(timeout=30)
            told.append(body["event"])
            if body["event"] != "card":
                break
            for card in body["cards"]:                                   # человек нажимает по карточкам, агент ждёт
                value = next((v for part, v in dict(t.Human.DEFAULT, **w.SIGN).items() if part in card["question"]), None)
                self.assertFalse(card["may_answer"])
                self.assertEqual(self.client.post("/api/answer", card=card["card"], value=value)[0], 200, card["question"])
        self.assertEqual(told[-1], "finished", told)
        self.assertIn("card", told)
        self.assertEqual(self.statuses(), ["done", "done"])

    def test_a_stop_ends_the_wait_as_stopped(self):
        self.plan({1: [[{"child": 1}, {"say": "работаю"}, {"interrupt": {}}]]})
        self.person()
        self.build()
        w.wait_for(lambda: "работаю" in self.output(), 60)
        self.assertEqual(self.agent.do("stop"), (200, {"ok": True}))
        status, body = self.agent.wait(timeout=30)
        self.assertEqual((status, body["event"]), (200, "stopped"))
        self.assertEqual(self.finished()["code"], 130, self.output())
        self.assertEqual(self.agent.wait(timeout=5)[1]["event"], "stopped")        # конец с кодом 130 — тоже остановка
        self.assertEqual(self.agent.wait(timeout=5)[1]["event"], "idle")

    def test_a_stop_by_the_human_is_told_too(self):
        self.plan({1: [[{"child": 1}, {"say": "работаю"}, {"interrupt": {}}]]})
        self.person()
        self.build()
        w.wait_for(lambda: "работаю" in self.output(), 60)
        self.agent.wait(timeout=1)                                        # всё прежнее рассказано
        self.assertEqual(self.client.post("/api/action", name="stop"), (200, {"ok": True}))
        self.assertEqual(self.agent.wait(timeout=30)[1]["event"], "stopped")
        self.finished()

    def test_it_ends_by_its_own_term(self):
        self.app.running = True
        (status, body), took = self.spent(lambda: self.agent.wait(timeout=1))
        self.assertEqual((status, body["event"]), (200, "timeout"))
        self.assertTrue(0.9 <= took < 6, took)
        self.app.running = False

    def test_a_wrong_term_is_a_bad_request_and_the_limit_is_an_hour(self):
        for wrong in ("0", "3601", "abc", "-1", "1.5", "", "100000", "٣"):
            self.assertEqual(self.agent.get("/api/agent/wait", timeout=wrong)[0], 400, wrong)
        self.assertEqual(self.agent.get("/api/agent/wait", since="abc")[0], 400)
        self.assertEqual(self.agent.wait(timeout=3600)[1]["event"], "idle")       # потолок принят, ждать нечего
        self.assertEqual(self.agent.wait(timeout=1)[1]["event"], "idle")
        self.assertEqual(self.agent.get("/api/agent/wait")[0], 200)               # срок по умолчанию — 100

    def test_the_cursor_of_the_server_is_kept_by_the_server(self):
        self.assertEqual(self.app.agent_cursor, 0)
        self.hub.say("раз")
        self.agent.wait(timeout=1)
        self.assertEqual(self.app.agent_cursor, self.hub.seq)

    def test_an_end_that_came_before_the_first_wait_is_still_told(self):
        self.person({"Согласен": "нет"})
        self.build()
        self.finished()
        self.assertEqual(self.agent.wait(timeout=5)[1]["event"], "finished")


# манифест без отложенных строк: задача агента ничего не закрывает, карточки сверки не будет
ONE_ROW = ("# Манифест\n\n| ID | Из брифа (дословно) | Статус | Основание | Где |\n|---|---|---|---|---|\n"
           "| R01 | «добавить дело и показать список» | in-spec | — | spec §1 |\n")
SPEC_ONE = [planlab.BRIEF_FILE, {"write": ["RUN/manifest.md", ONE_ROW]}, {"write": ["RUN/spec.md", planlab.SPEC % "дела лежат в JSON"]},
            {"ap": "stage spec --no-serve"}, {"ap": "coverage found=0 fixed=0 deferred=0 --no-serve"}, planlab.wait("spec"),
            planlab.end("Спецификация готова")]


class Opened(planlab.Case):
    """Окно планирования с настоящим сервером и дверью агента; `killed` открывает такое же заново."""

    def open_window(self):
        super().open_window()
        self.server = web.make_server(self.hub, self.app, PAGE_TOKEN, agent_token=AGENT)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.agent = Agent(self.server.server_port)


class Started(Opened):
    """Агент начинает планирование: только с задачей, только Sonnet, и всё платное — карточками человеку."""

    def test_the_task_goes_to_the_planner_and_the_permit_is_the_human_s(self):
        self.turns(SPEC_ONE, planlab.PLAN_TURN)
        for wrong in ({}, {"task": ""}, {"task": "   "}, {"task": 5}, {"task": "дело", "model": 3}):
            self.assertEqual(self.agent.do("plan", **wrong)[0], 400, wrong)
        self.assertEqual(self.agent.do("plan", task=planlab.TASK, model="fable")[1]["error"], "human-only")
        self.assertEqual(self.claude.sessions(), [])
        self.assertEqual(self.agent.do("plan", task=planlab.TASK), (200, {"ok": True}))
        self.assertEqual(self.agent.do("plan", task=planlab.TASK)[1]["error"], "running")        # второй раз — занято
        status, body = self.agent.wait(timeout=60)
        self.assertEqual((status, body["event"]), (200, "card"))
        card = body["cards"][0]
        self.assertIn("Разрешить планирование", card["question"])
        self.assertEqual(card["may_answer"], False)
        self.assertIn("Claude Sonnet, планирование", card["todo"])
        self.assertEqual(self.claude.sessions(), [])                                       # без кнопки человека модели нет
        self.assertEqual(self.agent.do("answer", card=card["card"], value=card["options"][0]["label"])[0], 403)
        self.done(self.go())                                                               # человек (правила) нажимает всё
        self.assertIn("\n<<<\n%s\n>>>" % planlab.TASK, self.prompts()[0])
        said = [e["data"]["text"] for e in self.hub.since(0) if e["kind"] == "say"]
        self.assertTrue(any(line.startswith("Агент начал планирование. Задача: «Сделай список дел") for line in said), said)
        self.assertEqual(self.agent.do("plan", task="ещё одна")[1]["error"], "human-only")  # прогон уже есть
        self.assertIn("Начать сборку", self.agent.do("plan", task="ещё одна")[1]["todo"])

    def test_a_planning_in_progress_is_continued_by_the_human(self):
        self.turns(planlab.SPEC_TURN, planlab.PLAN_TURN)
        self.rules.pop("Спецификация готова")
        self.assertIn("Спецификация готова", self.begin())
        status, body = self.agent.do("plan", task="другая задача")
        self.assertEqual((status, body["error"]), (403, "human-only"))
        self.assertIn("Продолжить планирование", body["todo"])
        self.hub.close()


DEFER = "R02 отложить"
HANDED = "Сделай список дел: добавить дело и показать список. " + DEFER


def closing(status):
    """Планировщик закрывает R02 (`dropped` или `deferred`) и в основании цитирует слова задачи."""
    return [planlab.BRIEF_FILE, *planlab.write_spec(status=status, why="«%s»" % DEFER), planlab.wait("spec"), planlab.end()]


class Handed(Opened):
    """Задачу передал агент: её слова не слова пользователя, и Studio помнит это после перезапуска."""

    def asked_by_agent(self, status):
        self.turns(closing(status))
        self.assertEqual(self.agent.do("plan", task=HANDED), (200, {"ok": True}))
        return self.go()

    def card_survives_a_restart(self, status, says):
        self.assertIn("R02: строка %s без твоих слов" % says, self.asked_by_agent(status))
        card = self.cards("Требование изменено")[0]
        self.assertEqual([o["label"] for o in card["options"]], [ui.PUT_ROW_BACK, ui.CONFIRM_ROW])
        self.assertFalse(card["ordinary"])                                 # на неё не ответит ни переключатель, ни агент
        self.assertEqual(manifest_guard._load(str(self.project))["words"], [])
        self.killed()
        self.app.wake()
        self.assertIn("Требование изменено", self.go())                    # окно открыли заново — вопрос тот же
        self.assertEqual(len(self.claude.sessions()), self.calls_before)   # и новых платных запусков он не стоил
        self.assertEqual(manifest_guard._load(str(self.project))["words"], [])

    def test_a_requirement_deferred_by_the_task_of_the_agent_asks_the_human_also_after_a_restart(self):
        self.card_survives_a_restart("deferred", "отложена по задаче агента")
        own = "экспорт в PDF и правда подождёт"                            # человек подтверждает своими словами
        self.rules.update({"Требование изменено": ui.CONFIRM_ROW, "Почему строка": own})
        self.rules.pop("Спецификация готова")
        self.assertIn("Спецификация готова", self.go())
        row = next(r for r in manifest_guard.rows(self.base) if r["id"] == "R02")
        self.assertEqual((row["status"], row["why"]), ("deferred", "пользователь: «%s»" % own))
        self.assertEqual(manifest_guard._load(str(self.project))["words"], [own])      # слов агента в них нет

    def test_a_requirement_dropped_by_the_task_of_the_agent_asks_the_human_also_after_a_restart(self):
        self.card_survives_a_restart("dropped", "снята")

    def human_typed(self, status):
        """Те же ходы и та же задача, но набрана в окне, — как всегда: строка принимается без карточки."""
        self.rules.pop("Спецификация готова")
        self.assertIn("Спецификация готова", self.begin(closing(status), task=HANDED))
        self.assertEqual(self.cards("Требование изменено"), [])
        self.assertEqual({r["id"]: r["status"] for r in manifest_guard.rows(self.base)}["R02"], status)
        data = manifest_guard._load(str(self.project))
        self.assertEqual((data["words"], data.get("by_agent")), ([HANDED], None))

    def test_the_same_task_typed_in_the_window_defers_without_a_card(self):
        self.human_typed("deferred")

    def test_the_same_task_typed_in_the_window_drops_without_a_card(self):
        self.human_typed("dropped")

    def test_the_task_of_the_agent_is_not_the_words_of_the_user_for_the_guard_nor_for_by_user(self):
        by_user = {"ap": 'ticket 01 reset --by-user "%s" --no-serve' % DEFER}
        self.turns([by_user, *SPEC_ONE])
        self.rules.pop("Спецификация готова")
        self.assertEqual(self.agent.do("plan", task=HANDED), (200, {"ok": True}))
        self.assertIn("Спецификация готова", self.go())
        data = manifest_guard._load(str(self.project))
        self.assertEqual((data["words"], data["by_agent"]), ([], True))
        self.assertEqual([r["verdict"] for r in self.claude.calls("ap") if "--by-user" in r["ap"]], ["deny"])
        first = self.prompts()[0]
        self.assertIn("\n<<<\n%s\n>>>" % HANDED, first)                    # задача дословно, как всегда
        self.assertTrue(first.endswith(plan.TASK_BY_AGENT), first)         # и модель знает, что её дал агент

    def test_a_task_typed_in_the_window_is_given_to_the_planner_without_the_note(self):
        self.done(self.begin(planlab.SPEC_TURN, planlab.PLAN_TURN))
        self.assertNotIn(plan.TASK_BY_AGENT, self.prompts()[0])
        self.assertEqual(manifest_guard._load(str(self.project))["words"], [planlab.TASK])


class SecondLook(Gate):
    """Второй взгляд — по просьбе пользователя, ничего не решает и не меняет."""

    def built(self):
        self.person()
        self.build()
        self.assertEqual(self.finished()["code"], 0, self.output())

    def quiet(self):
        """Всё, что второй взгляд менять не вправе (кроме ленты)."""
        return {key: value for key, value in self.fingerprint().items() if key != "seq"}

    def writers(self):
        """С какими моделями запускали таски на самом деле: журнал запусков, а не то, что говорит окно."""
        found = sorted({row["model"] for row in self.rows("start") if row.get("ticket") in ("01", "02")})
        self.assertTrue(found)
        return found

    def test_it_needs_the_words_of_the_user_and_a_planted_ticket(self):
        self.assertEqual(self.agent.do("second-look", asked=ASKED)[0:2], (409, {"ok": False, "error": "nothing-to-see",
                                                                                 "todo": ui.AGENT_NOTHING_TO_SEE}))
        for wrong in ({}, {"asked": ""}, {"asked": "проверь"}, {"asked": "  проверь  "}, {"asked": "...", "model": "sonnet"}):
            status, body = self.agent.do("second-look", **wrong)
            self.assertEqual((status, body["error"]), (403, "not-asked"), wrong)
            self.assertIn("по просьбе пользователя", body["todo"])
        for wrong in ({"asked": 5}, {"asked": ASKED, "model": 5}, {"asked": ASKED, "note": ["x"]}):
            self.assertEqual(self.agent.do("second-look", **wrong)[0], 400, wrong)

    def test_it_gives_what_to_read_says_who_wrote_the_code_and_changes_nothing(self):
        self.built()
        writers = self.writers()
        before = self.quiet()
        seq = self.hub.seq
        with mock.patch.object(t.run_core, "change", side_effect=AssertionError("запись ядра")), \
                mock.patch.object(t.run_core, "save", side_effect=AssertionError("запись ядра")):
            status, body = self.agent.do("second-look", asked=ASKED, model="Claude " + writers[0].capitalize() + " 5",
                                         note="в таске 01 нет проверки пустого ввода")
        self.assertEqual(status, 200, body)
        self.assertEqual((body["same_model"], body["writers"]), ("same", writers))
        self.assertEqual([x["id"] for x in body["tickets"]], ["01", "02"])
        for found in body["tickets"]:
            self.assertRegex(found["commit"]["sha"], "^[0-9a-f]{7,64}$")
            self.assertEqual([f["path"] for f in found["files"]], ["src/t%d/a.txt" % int(found["id"])])
        self.assertEqual({r["id"] for r in body["report"]["requirements"]}, {"R01", "R02"})
        self.assertIn("start", body)
        lines = [e["data"]["text"] for e in self.hub.since(seq) if e["kind"] == "say"]
        self.assertEqual(len(lines), 2, lines)
        self.assertIn("по просьбе пользователя: «%s»" % ASKED, lines[0])
        self.assertIn("Модель агента Claude %s 5 — та же, что писала код" % writers[0].capitalize(), lines[0])
        self.assertEqual(lines[1], "Замечание второго взгляда (агент): в таске 01 нет проверки пустого ввода. Решение за человеком.")
        self.assertEqual(self.quiet(), before)

    def test_the_model_is_the_same_other_or_not_named(self):
        self.built()
        writers = self.writers()
        cases = (("claude-%s-5-5" % writers[0], "same", "та же"), ("gpt-совсем-другая", "other", "другая"),
                 (None, "unknown", "не названа"), ("  ", "unknown", "не названа"))
        for model, kind, word in cases:
            with self.subTest(model=model):
                seq = self.hub.seq
                status, body = self.agent.do("second-look", asked=ASKED, **({"model": model} if model is not None else {}))
                self.assertEqual((status, body["same_model"]), (200, kind))
                line = next(e["data"]["text"] for e in self.hub.since(seq) if e["kind"] == "say")
                self.assertIn(word, line)

    def test_the_words_of_the_user_are_masked_cut_and_no_note_means_no_second_line(self):
        self.built()
        seq = self.hub.seq
        status, body = self.agent.do("second-look", asked="смотри, ключ %s и ещё " % BAIT + "слов " * 200)
        self.assertEqual(status, 200)
        lines = [e["data"]["text"] for e in self.hub.since(seq) if e["kind"] == "say"]
        self.assertEqual(len(lines), 1)
        self.assertNotIn(BAIT[:8], lines[0])
        self.assertIn("REDACTED", lines[0])
        self.assertIn("…", lines[0])
        self.assertNotIn(BAIT[:8], json.dumps(self.agent.seen))

    def test_no_card_is_closed_and_no_decision_is_taken(self):
        self.built()
        number, thread, _ = self.open_card(self.hub.approve, ui.ACCEPT_ASK, ui.ACCEPT, [])
        before = self.quiet()
        self.assertEqual(self.agent.do("second-look", asked=ASKED, note="надо поправить")[0], 200)
        self.assertEqual(self.quiet(), before)
        self.assertEqual([c["card"] for c in self.hub.open_cards()], [number])
        self.hub.close()


class Reads(Gate):
    def test_reading_and_refusing_never_write_the_run(self):
        before = hashlib.sha256((self.base / "state.js").read_bytes()).hexdigest()
        with mock.patch.object(t.run_core, "change", side_effect=AssertionError("запись ядра")), \
                mock.patch.object(t.run_core, "save", side_effect=AssertionError("запись ядра")), \
                mock.patch.object(t.engine.Engine, "_core", side_effect=AssertionError("запись ядра")):
            self.agent.state()
            self.agent.state(full="1")
            self.agent.wait(timeout=1)
            self.agent.get("/api/agent/ticket", ticket="01")
            for name in agent_door.HUMAN_ONLY:
                self.assertEqual(self.agent.do(name)[0], 403)
            self.assertEqual(self.agent.do("second-look", asked=ASKED)[0], 409)
            self.assertEqual(self.agent.do("window")[0], 409)
        self.assertEqual(hashlib.sha256((self.base / "state.js").read_bytes()).hexdigest(), before)
        self.assertEqual(self.claude.sessions(), [])

    def test_the_window_opens_again_by_itself_and_never_tells_the_address(self):
        calls = []
        self.app.open_page = lambda: calls.append(1) or True
        self.assertEqual(self.agent.do("window"), (200, {"ok": True, "opened": True}))
        self.app.open_page = lambda: False
        status, body = self.agent.do("window")
        self.assertEqual((status, body["error"]), (409, "not-opened"))
        self.assertIn("--url", body["todo"])
        self.assertNotIn("?t=", json.dumps(body))
        self.app.open_page = lambda: 1 / 0
        self.assertEqual(self.agent.do("window")[1]["error"], "not-opened")
        self.assertEqual(len(calls), 1)

    def test_close_asks_the_window_to_quit(self):
        self.assertFalse(self.app.quit.is_set())
        self.assertEqual(self.agent.do("close"), (200, {"ok": True}))
        self.assertTrue(self.app.quit.is_set())
        self.assertTrue(any("закрыл Studio" in e["data"]["text"] for e in self.hub.since(0) if e["kind"] == "say"))


class Protocol(Gate):
    """docs/ide/protocol.md называет каждый агентский путь, поле, событие и действие."""

    def section(self, name):
        text = (ROOT / "docs" / "ide" / "protocol.md").read_text(encoding="utf-8")
        return re.search(r"(?ms)^### `%s`(.*?)(?=^##|\Z)" % re.escape(name), text)[1]

    def test_the_list_of_the_agent_is_closed_and_has_one_handler_per_name(self):
        self.assertEqual(set(agent_door.DO), set(agent_door.ALLOWED))
        self.assertEqual(set(agent_door.ALLOWED) & set(agent_door.HUMAN_ONLY), set())
        for name in ("build", "reserve", "route", "return", "restore", "repo", "check", "open", "agent-answers", "drop",
                     "reset", "finish", "approve", "accept", "grant", "overage", "model"):
            self.assertIn(name, agent_door.HUMAN_ONLY)

    def test_the_fields_of_the_picture_the_events_and_the_actions_are_in_the_protocol(self):
        thread, result, number = ordinary_card(self.hub)
        self.hub.say("раз")
        state = self.agent.state(full="1")[1]
        section = self.section("GET /api/agent/state")
        for name in state:
            self.assertIn("`%s`" % name, section, name)
        for name in state["cards"][0]:
            self.assertIn("`%s`" % name, section, name)
        for row in state["feed"]:
            for name in row:
                self.assertIn("`%s`" % name, section, name)
        for name in state["tickets"][0]:
            self.assertIn("`%s`" % name, section, name)
        self.hub.answer_by_agent(number, "JSON")
        thread.join(5)
        wait = self.section("GET /api/agent/wait")
        self.assertEqual(set(re.findall(r"(?m)^\| `(\w+)` \|", wait)), {"card", "finished", "stopped", "timeout", "idle"})
        found = {"idle": self.agent.wait(timeout=1)[1]}
        self.app.running = True
        found["timeout"] = self.agent.wait(timeout=1)[1]
        self.app.running = False
        for event, body in found.items():
            self.assertEqual(body["event"], event)
            for name in body:
                self.assertIn("`%s`" % name, wait, name)
        do = self.section("POST /api/agent/do")
        self.assertEqual(set(re.findall(r"(?m)^\| `([\w-]+)` \|", do)), set(agent_door.ALLOWED))
        for name in ("human-only", "agent-answers-off", "not-asked", "closed", "nothing-to-see", "not-opened"):
            self.assertIn(name, (ROOT / "docs" / "ide" / "protocol.md").read_text(encoding="utf-8"))
        self.assertEqual(set(re.findall(r"(?m)^### `((?:GET|POST) /api/agent/\S*)`", (ROOT / "docs" / "ide" / "protocol.md").read_text(
            encoding="utf-8"))), {"%s %s" % route for route in web.ROUTES if "/api/agent/" in route[1]})


class Files(t.Case):
    """`serve.main`: файл двери в служебной папке, токен страницы только у браузера."""

    COUNT = 1

    def run_main(self, *args):
        """`main` до первой паузы: браузер «открыт», на паузе читаем файл двери и сразу Ctrl+C → (url, файл, консоль)."""
        self.addCleanup(os.chdir, os.getcwd())
        urls, found, out = [], [], io.StringIO()
        where = home.side(str(self.project)) / "agent.json"

        def sleep(_):
            found.append(where.read_text(encoding="utf-8") if where.exists() else None)
            raise KeyboardInterrupt
        ctrl_c = mock.Mock(wraps=time, **{"sleep.side_effect": sleep})
        with contextlib.redirect_stdout(out), mock.patch.object(serve, "time", ctrl_c):
            code = serve.main(["--project", str(self.project), *args], browser=lambda url: urls.append(url) or True)
        self.assertEqual(code, 0)
        return urls[0], found[0], out.getvalue(), where

    def test_the_file_holds_the_token_of_the_agent_never_that_of_the_page_and_goes_with_the_window(self):
        for args in ((), ("--url",)):
            with self.subTest(args):
                url, text, out, where = self.run_main(*args)
                page = url.split("?t=")[1]
                door = json.loads(text)
                self.assertEqual(set(door), {"port", "token", "pid", "boot", "project"})
                self.assertEqual((door["pid"], door["project"]), (os.getpid(), os.path.realpath(self.project)))
                self.assertEqual(door["port"], int(url.split(":")[2].split("/")[0]))
                self.assertRegex(door["boot"], "^[0-9a-f]{16}$")
                self.assertNotEqual(door["token"], page)
                self.assertGreaterEqual(len(door["token"]), 30)
                self.assertNotIn(page, text)                                  # токена страницы на диске нет
                self.assertNotIn(door["token"], out)                          # и токена агента в консоли
                self.assertEqual(page in out, bool(args))                     # `--url` — единственное место, где он печатается
                self.assertFalse(where.exists())                              # вышли — файла нет

    def test_the_address_with_the_token_is_not_asked_for_together_with_no_browser(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err), self.assertRaises(SystemExit):
            serve.main(["--project", str(self.project), "--url", "--no-browser"])
        self.assertIn("--no-browser", err.getvalue())

    def test_the_file_is_made_for_the_owner_only(self):
        """Права просим у системы при создании файла (на Windows их не читают); на остальных проверяем и сам файл."""
        made, real_open = [], os.open

        def spy(path, flags, mode=0o777, **kw):
            made.append((os.path.basename(path), mode))
            return real_open(path, flags, mode, **kw)
        modes = []
        original = serve.publish_door

        def look(*args, **kw):
            path = original(*args, **kw)
            modes.append(stat.S_IMODE(os.stat(path).st_mode))
            return path
        with mock.patch.object(os, "open", spy), mock.patch.object(serve, "publish_door", look):
            self.run_main()
        self.assertIn(("agent.json", 0o600), made)
        if os.name != "nt":
            self.assertEqual(modes, [0o600])

    def test_the_agent_closes_the_window_through_the_door_and_the_file_goes(self):
        self.addCleanup(os.chdir, os.getcwd())
        urls, where = [], home.side(str(self.project)) / "agent.json"
        done = []
        thread = threading.Thread(target=lambda: done.append(serve.main(
            ["--project", str(self.project)], browser=lambda url: urls.append(url) or True)), daemon=True)
        thread.start()
        door = json.loads(w.wait_for(lambda: where.exists() and where.read_text(encoding="utf-8"), 60) or "{}")
        self.assertTrue(door, "файл двери не появился")
        agent, page = Agent(door["port"], door["token"]), w.Client(door["port"], urls[0].split("?t=")[1])
        self.assertEqual(agent.state()[0], 200)
        self.assertEqual(page.call("GET", "/api/agent/state")[0], 403)
        self.assertEqual(agent.call("GET", "/api/state")[0], 403)
        self.assertEqual(agent.do("close"), (200, {"ok": True}))
        thread.join(30)
        self.assertEqual((thread.is_alive(), done), (False, [0]))
        self.assertFalse(where.exists())
        self.assertNotIn(urls[0].split("?t=")[1], "".join(agent.seen))


if __name__ == "__main__":
    unittest.main()
