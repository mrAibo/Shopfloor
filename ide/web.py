"""Окно IDE: человек за страницей (`Hub`) и локальный сервер (docs/ide/protocol.md; образец — ADR 0001 и 0015)."""
import collections
import hmac
import http.server
import json
import re
import sys
import threading
import time
import urllib.parse
from pathlib import Path

for _folder in (str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1] / "skills" / "shopfloor" / "tools")):
    if _folder not in sys.path:
        sys.path.insert(0, _folder)

import run_core  # noqa: E402
import strings_ru as ui  # noqa: E402
from executors.claude import visible  # noqa: E402

PAGE = Path(__file__).resolve().parent / "page"
STATIC = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
          "/strings.ru.js": ("strings.ru.js", "text/javascript"), "/style.css": ("style.css", "text/css")}
ROUTES = {("GET", "/api/state"): "send_state", ("GET", "/api/events"): "send_events", ("GET", "/api/ticket"): "send_ticket",
          ("POST", "/api/answer"): "take_answer", ("POST", "/api/action"): "take_action",
          ("POST", "/api/words"): "take_words"}
KINDS = ("say", "feed", "card", "answered", "run")
KEPT = 2000                  # событий в памяти: столько же видит вкладка, открытая заново
BODY_MAX = 65536
BEAT = 15                    # сек. между пустыми строками потока: так видно, что вкладку закрыли
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src data:; base-uri 'none'; "
       "form-action 'none'; frame-ancestors 'none'")


def clean(value):
    """Всё, что уходит странице, — без значений секретов и невидимых знаков, как в консоли."""
    if isinstance(value, str):
        return visible(run_core.mask_secrets(value))
    if isinstance(value, dict):
        return {k: clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [clean(v) for v in value]
    return value


def _read_form(value, fields):
    """Ответ на карточку с полями — JSON {имя: строка} ровно по её полям → строкой для ленты, иначе None."""
    try:
        typed = json.loads(value)
    except (ValueError, RecursionError):
        return None
    if not (isinstance(typed, dict) and set(typed) == {f["name"] for f in fields}
            and all(isinstance(x, str) for x in typed.values())):
        return None
    return "; ".join("%s: %s" % (f["label"], typed[f["name"]]) for f in fields)


def unread(header):
    """Сколько байт непрочитанного тела дочитать перед закрытием; длина кривая — до того же предела."""
    try:
        length = int(header or 0)
    except ValueError:
        length = -1
    return 2 * BODY_MAX if length < 0 else min(length, 2 * BODY_MAX)


class Hub:
    """Человек за страницей: договор `console.Console` (`say`, `ask`, `text`), ещё `choose`, `survey`, `approve` и `feed`.
    Вопрос — карточка с номером; поток движка ждёт ответа на неё. `docs` — что прочитать до ответа: [{title, text}].
    `stop` — общий с движком: ожидание кончается KeyboardInterrupt."""

    def __init__(self):
        self.stop = threading.Event()
        self.changed = threading.Condition()
        self.events, self.seq = collections.deque(maxlen=KEPT), 0
        self.cards, self.number = {}, 0
        self.context, self.last = [], ""         # сказанное движком перед вопросом; последняя его строка

    # ── сторона движка ──

    def say(self, text):
        with self.changed:
            self.last = clean(str(text))
            self.context.append(self.last)
            self.emit("say", {"text": self.last})

    def feed(self, text):
        """Ход работы агента: к следующему вопросу движка сказанное до запуска не относится."""
        with self.changed:
            self.context.clear()
            self.emit("feed", {"text": ui.feed(str(text))})

    def ask(self, question, options, docs=()):
        """Один из `options`."""
        shown = [clean(o) for o in options]
        return options[shown.index(self._wait([self._card("ask", question, shown, docs=docs, options=[
            dict({"label": label, "description": ""}, **({"main": True} if label == ui.AUTO else {}))
            for label in shown])])[0])]

    def text(self, question):
        """Строка человека; «» — пустой ответ."""
        return self._wait([self._card("text", question)])[0]

    def approve(self, question, option, docs):
        """Утвердить (`option`) или вернуть с замечанием своими словами; `option` None — утвердить нельзя."""
        return self._wait([self._card("approve", question, docs=docs, options=[
            {"label": option, "description": ""}] if option else [])])[0]

    def form(self, question, send, fields):
        """Несколько чисел одной карточкой → {имя: набранное}. `fields`: [{name, label, value, whole, max}]."""
        return json.loads(self._wait([self._card("form", question, options=[dict(f) for f in fields], send=send)])[0])

    def choose(self, question):
        """Вопрос агента в форме `AskUserQuestion` → выбранные варианты через запятую или свой ответ."""
        return self.survey([question])[0]

    def survey(self, questions, taken=None):
        """Вопросы одного вызова `AskUserQuestion` сразу → ответы по порядку. `taken(место, ответ)` — на каждый ответ,
        не дожидаясь остальных."""
        with self.changed:                       # карточки — разом: между ними не вклинится остановка
            numbers = [self._card("choose", q.get("question", ""), header=q.get("header") or "",
                                  multi=bool(q.get("multiSelect")), options=[
                                      {"label": o.get("label", ""), "description": o.get("description") or ""}
                                      for o in q.get("options") or []]) for q in questions]
        return self._wait(numbers, taken)

    def _card(self, kind, question, allowed=None, header="", multi=False, options=(), docs=(), send=""):
        """Показать карточку → её номер."""
        with self.changed:
            if self.stop.is_set():
                raise KeyboardInterrupt
            self.number += 1
            self.cards[self.number] = {"type": kind, "allowed": allowed,
                                       "fields": options if kind == "form" else None}
            self.emit("card", {"card": self.number, "type": kind, "question": str(question), "header": header,
                               "options": options, "multi": multi, "context": list(self.context), "docs": docs,
                               "send": send})
            self.context.clear()
            return self.number

    def _wait(self, numbers, taken=None):
        """Дождаться ответов на карточки `numbers` → ответы; остановка снимает неотвеченные."""
        cards, told = [self.cards[n] for n in numbers], set()
        try:
            while len(told) < len(cards):
                with self.changed:
                    self.changed.wait_for(lambda: self.stop.is_set() or any(
                        "value" in c for i, c in enumerate(cards) if i not in told))
                    fresh = [i for i, c in enumerate(cards) if "value" in c and i not in told]
                    if not fresh and self.stop.is_set():
                        for number, card in zip(numbers, cards):
                            if "value" not in card:
                                self.emit("answered", {"card": number, "value": None})
                                card["value"] = None                      # снята: ответ уже не примется
                        raise KeyboardInterrupt
                for i in fresh:                  # без замка: `taken` пишет на диск
                    told.add(i)
                    if taken:
                        taken(i, cards[i]["value"])
            return [c["value"] for c in cards]
        finally:
            for number in numbers:
                self.cards.pop(number, None)

    # ── сторона страницы ──

    def emit(self, kind, data):
        """Событие для всех вкладок → его номер."""
        if kind not in KINDS:
            raise ValueError("неизвестное событие «%s»" % kind)
        with self.changed:
            self.seq += 1
            self.events.append({"seq": self.seq, "kind": kind, "at": time.time(), "data": clean(data)})
            self.changed.notify_all()
            return self.seq

    def since(self, seq):
        with self.changed:
            return [e for e in self.events if e["seq"] > seq]

    def wait(self, seq, timeout):
        """`since`, но до `timeout` секунд ждёт первого нового события."""
        with self.changed:
            self.changed.wait_for(lambda: self.seq > seq, timeout)
            return self.since(seq)

    def answer(self, card, value):
        """Ответ на открытую карточку принимается один раз; чужой вариант и пустой ответ агенту — нет."""
        with self.changed:
            found = self.cards.get(card)
            if (not found or "value" in found or found["allowed"] is not None and value not in found["allowed"]
                    or found["type"] in ("choose", "approve") and not value.strip()):
                return False
            shown = value
            if found["type"] == "form":
                shown = _read_form(value, found["fields"])
                if shown is None:
                    return False
            found["value"] = value
            self.emit("answered", {"card": card, "value": shown})
            return True

    def open(self):
        """Начало прогона: остановка прошлого больше не действует."""
        with self.changed:
            self.context.clear()
            self.stop.clear()

    def close(self):
        """Остановка: открытые карточки снимаются, новых до `open` не будет."""
        with self.changed:
            self.stop.set()
            self.changed.notify_all()


def make_server(hub, app, token, port=0):
    """HTTP-сервер окна на 127.0.0.1. `app`: `state() -> dict`, `ticket(ident) -> dict | None`, `action(name, data)` и
    `words(kind, ident, text)` → dict с полем `ok`.
    403 — чужой Host или Origin, `Sec-Fetch-Site: cross-site`; для данных ещё и без `?t=<token>`."""

    class Handler(http.server.BaseHTTPRequestHandler):
        body_taken = False

        def log_message(self, *args):
            """Журнала нет: в строке запроса токен."""

        def end_headers(self):
            for name, value in (("Referrer-Policy", "no-referrer"), ("Cache-Control", "no-store"),
                                ("X-Content-Type-Options", "nosniff"), ("Content-Security-Policy", CSP)):
                self.send_header(name, value)
            super().end_headers()

        def local(self):
            """Запрос со своей страницы: Host — этот сервер, Origin, если есть, — он же."""
            host = (self.headers.get("Host") or "").lower()
            origin = self.headers.get("Origin")
            return (host in ["%s:%d" % (name, self.server.server_port) for name in ("127.0.0.1", "localhost")]
                    and (self.headers.get("Sec-Fetch-Site") or "").lower() != "cross-site"
                    and (origin is None or origin.lower() == "http://" + host))

        def signed(self, url):
            given = (urllib.parse.parse_qs(url.query).get("t") or [""])[0]
            return hmac.compare_digest(given.encode("utf-8", "replace"), token.encode())

        def reply(self, status, payload):
            self.send(status, "application/json", json.dumps(clean(payload), ensure_ascii=False).encode("utf-8"))
            self.close_connection = True
            if not self.body_taken:           # непрочитанное тело: закрытый сокет слал бы RST и рвал ответ
                try:
                    left = unread(self.headers.get("Content-Length"))
                    self.connection.settimeout(0.2)
                    while left > 0:
                        chunk = self.rfile.read1(left)
                        if not chunk:
                            break
                        left -= len(chunk)
                except (OSError, ValueError):
                    pass

        def send(self, status, kind, body):
            self.send_response(status)
            self.send_header("Content-Type", kind + "; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def refuse(self, status, error):
            self.reply(status, {"ok": False, "error": error})

        def do_GET(self):
            url = urllib.parse.urlsplit(self.path)
            name = ROUTES.get(("GET", url.path))
            if not self.local():
                return self.refuse(403, "forbidden")
            if url.path in STATIC:
                file, kind = STATIC[url.path]
                return self.send(200, kind, (PAGE / file).read_bytes())
            if not name:
                return self.refuse(404, "not-found")
            if not self.signed(url):
                return self.refuse(403, "forbidden")
            getattr(self, name)()

        def do_POST(self):
            url = urllib.parse.urlsplit(self.path)
            name = ROUTES.get(("POST", url.path))
            if (not self.local() or not self.signed(url) or not self.headers.get("Origin")
                    or "Content-Type" not in self.headers or self.headers.get_content_type() != "application/json"):
                return self.refuse(403, "forbidden")
            if not name:
                return self.refuse(404, "not-found")
            length = self.headers.get("Content-Length") or ""
            if not re.fullmatch("[0-9]{1,9}", length):
                return self.refuse(400, "bad-request")
            if int(length) > BODY_MAX:
                return self.refuse(413, "too-large")
            self.connection.settimeout(10)
            try:
                raw = self.rfile.read(int(length))
                self.body_taken = True
                body = json.loads(raw.decode("utf-8"))
            except (OSError, ValueError, RecursionError):
                body = None
            if not isinstance(body, dict):
                return self.refuse(400, "bad-request")
            getattr(self, name)(body)

        def send_state(self):
            self.reply(200, app.state())

        def send_ticket(self):
            ident = (urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("ticket") or [""])[0]
            found = app.ticket(ident)
            if found is None:
                return self.refuse(404, "not-found")
            self.reply(200 if found.get("ok", True) else 409, found)

        def send_events(self):
            """Поток событий; `Last-Event-ID` браузер шлёт сам, когда соединение оборвалось."""
            last = self.headers.get("Last-Event-ID") or ""
            seq = int(last) if re.fullmatch("[0-9]{1,15}", last) else 0
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.end_headers()
            self.close_connection = True
            try:
                while True:
                    found = hub.wait(seq, BEAT)
                    text = "".join("id: %d\ndata: %s\n\n" % (e["seq"], json.dumps(e, ensure_ascii=False)) for e in found)
                    self.wfile.write((text or ":\n\n").encode("utf-8"))
                    seq = found[-1]["seq"] if found else seq
            except OSError:                                    # вкладку закрыли: прогон это не трогает
                pass

        def take_answer(self, body):
            card, value = body.get("card"), body.get("value")
            if type(card) is not int or not isinstance(value, str):
                return self.refuse(400, "bad-request")
            if not hub.answer(card, value):
                return self.refuse(409, "closed")
            self.reply(200, {"ok": True})

        def take_action(self, body):
            if not isinstance(body.get("name"), str):
                return self.refuse(400, "bad-request")
            result = app.action(body["name"], body)
            self.reply(200 if result.get("ok") else 409, result)

        def take_words(self, body):
            result = app.words(*(body.get(key) for key in ("kind", "ident", "text")))
            self.reply(200 if result.get("ok") else 409, result)

    class Server(http.server.ThreadingHTTPServer):
        allow_reuse_address = sys.platform != "win32"          # на Windows это пустило бы на тот же порт чужую программу

        def handle_error(self, request, client_address):
            if not isinstance(sys.exc_info()[1], ConnectionError):
                super().handle_error(request, client_address)

    return Server(("127.0.0.1", port), Handler)
