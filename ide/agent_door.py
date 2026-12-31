"""Вторая дверь окна: что программа-агент может сама, а что остаётся человеку (docs/ide/protocol.md, `/api/agent/*`).

Белый список закрыт по умолчанию: всё, чего нет в `ALLOWED`, сервер отклоняет — HTTP 403, `human-only` и слова о том, какую
кнопку нажать в окне. Деньги, утверждение, чужие слова и обратимость — у человека. Модуль только читает прогон (`App.state`, а он —
`run_core.status`) и пишет в ленту; `state.js` не трогает: прогон ведёт один движок. Токен страницы сюда не доходит — ни в
запросах, ни в ответах.
"""
import re
import sys
import time
from pathlib import Path

IDE = Path(__file__).resolve().parent
for _folder in (str(IDE), str(IDE.parent / "skills" / "shopfloor" / "tools")):
    if _folder not in sys.path:
        sys.path.insert(0, _folder)

import strings_ru as ui  # noqa: E402

ALLOWED = ("plan", "stop", "answer", "window", "close", "second-look")
# решение человека → ключ текста в `strings_ru`; новая кнопка окна агенту сама не достаётся
HUMAN_ONLY = {"build": "AGENT_BUILD", "continue": "AGENT_CONTINUE", "reserve": "AGENT_RESERVE", "route": "AGENT_ROUTE",
              "return": "AGENT_RETURN", "restore": "AGENT_RESTORE", "repo": "AGENT_REPO", "check": "AGENT_CHECK",
              "open": "AGENT_OPEN", "agent-answers": "AGENT_SWITCH", "drop": "AGENT_DROP", "reset": "AGENT_RETURN",
              "finish": "AGENT_FINISH", "approve": "AGENT_APPROVE", "accept": "AGENT_ACCEPT", "grant": "AGENT_GRANT",
              "overage": "AGENT_OVERAGE", "model": "AGENT_MODEL"}
PLANNER = "sonnet"            # остальных планировщиков (Opus, Fable, Astra) выбирает человек
FEED = 30                     # строк ленты в `state`
LINE = 600                    # знаков одной строки ленты в `state`
SECOND_WORDS = 2              # слов в просьбе пользователя, чтобы начать второй взгляд


class AgentWords(str):
    """Слова, пришедшие через дверь агента (ответ на карточку, задача): это не слова пользователя, `manifest_guard.heard`
    их не запоминает. Тот же класс — `web.AgentWords`."""
    by_agent = True


def refusal(what):
    """Отказ «только человек в окне» → {ok, error, todo}. `what` — имя действия или открытая карточка (`Hub.open_cards`)."""
    if isinstance(what, dict):
        todo = _card_todo(what)
    else:
        todo = getattr(ui, HUMAN_ONLY[what]) if what in HUMAN_ONLY else ui.AGENT_UNKNOWN
    return {"ok": False, "error": "human-only", "todo": todo}


def _card_todo(card):
    """Что нажать на этой карточке: подпись — из её же вариантов, у формы — её кнопка."""
    first = card["question"].split("\n")[0]
    question = first if len(first) <= ui.AGENT_CARD_EDGE else first[:ui.AGENT_CARD_EDGE - 1].rstrip() + "…"
    labels = ["«%s»" % o["label"] for o in card["options"] if card["type"] in ("ask", "approve") and o.get("label")]
    if card["type"] == "form":
        return ui.AGENT_CARD_FORM % (card["send"], question)
    if labels:
        return ui.AGENT_CARD_PRESS % (" или ".join(labels), question)
    return ui.AGENT_CARD_TYPE % question


def _card(app, card):
    """Карточка для агента: может ли он на неё ответить, а если нет — что нажать человеку."""
    may = bool(card["ordinary"] and app.agent_answers)
    out = dict(card, may_answer=may)
    if not may:
        out["todo"] = (refusal(card) if not card["ordinary"] else {"todo": ui.AGENT_OFF})["todo"]
    return out


def _feed(hub):
    rows = [e for e in hub.since(0) if e["kind"] in ("say", "feed", "answered")][-FEED:]
    out = []
    for event in rows:
        data = event["data"]
        text = data["text"] if event["kind"] != "answered" else data["value"]
        out.append({"seq": event["seq"], "kind": event["kind"], "text": text if text is None or len(text) <= LINE
                    else text[:LINE - 1] + "…", **({"card": data["card"], "by": data.get("by")} if event["kind"] == "answered"
                                                   else {})})
    return out


def view(app, hub, full=False):
    """Что агент читает: прогон, таски, открытые карточки, лента, остаток. С `full` ещё отчёт и требования."""
    state = app.state()
    with hub.changed:                      # карточки, лента и номер события — из одного момента
        cards, feed, cursor = hub.open_cards(), _feed(hub), hub.seq
    out = {key: state[key] for key in ("phase", "running", "stopping", "last", "title", "waiting", "left", "spend", "checks",
                                       "problem")}
    out.update(tickets=[{key: tk[key] for key in ("id", "title", "status", "why")} for tk in state["tickets"]],
               cards=[_card(app, c) for c in cards], agent_answers=app.agent_answers, feed=feed, cursor=cursor)
    if full:
        report = state["report"]
        out.update(report=report, landed=state["landed"], requirements=(report or {}).get("requirements", []))
    return out


def _news(app, hub, cursor):
    """Что случилось после `cursor` и о чём агенту ещё не рассказано → dict события или None. Под замком `hub.changed`."""
    events = hub.since(cursor)
    cards = hub.open_cards()
    told = {e["data"]["card"] for e in events if e["kind"] == "card"}
    if any(c["card"] in told for c in cards):
        return {"event": "card", "cards": [_card(app, c) for c in cards]}
    runs = [e["data"] for e in events if e["kind"] == "run"]
    if runs and runs[-1]["state"] == "finished":                 # прошлые прогоны движка в окне — давно не новость
        last = runs[-1]
        return {"event": "stopped" if last["code"] == 130 else "finished", "state": "finished", "code": last["code"],
                "reason": last["reason"]}
    if runs and runs[-1]["state"] == "stopping":
        return {"event": "stopped", "state": "stopping", "code": None, "reason": ""}
    return None


def wait(app, hub, timeout, since=None):
    """Молчит до новой открытой карточки, конца или остановки движка и до `timeout` секунд; ждать нечего — сразу `idle`.
    Курсор «что рассказано» хранит `app.agent_cursor`, `since` его заменяет на этот вызов."""
    deadline = time.monotonic() + timeout
    with hub.changed:
        cursor = min(app.agent_cursor if since is None else since, hub.seq)
        while True:
            found = _news(app, hub, cursor)
            if not found:
                if not app.running and not hub.open_cards():
                    found = {"event": "idle"}
                elif time.monotonic() >= deadline:
                    found = {"event": "timeout"}
            if found:
                app.agent_cursor = max(app.agent_cursor, hub.seq)
                return dict(found, cursor=hub.seq)
            seq = hub.seq
            hub.changed.wait_for(lambda: hub.seq > seq, max(0.0, deadline - time.monotonic()))


def _bad():
    return 400, {"ok": False, "error": "bad-request"}


def _result(result):
    return (200 if result.get("ok") else 409), result


def _plan(app, hub, data):
    task, model = data.get("task"), data.get("model", PLANNER)
    if not isinstance(task, str) or not task.strip() or not isinstance(model, str):
        return _bad()
    if model != PLANNER:
        return 403, refusal("model")
    phase = app.state()["phase"]
    if phase != "task":
        return 403, {"ok": False, "error": "human-only",
                     "todo": ui.AGENT_PLAN_PLANNING if phase == "planning" else ui.AGENT_PLAN_BUILD}
    mark = hub.seq
    # задача агента — не слова пользователя: планирование не запомнит её как набранное им (`plan._begin`)
    result = app.action("plan", {"task": AgentWords(task), "model": model})
    if result.get("ok"):
        app.agent_cursor = max(app.agent_cursor, mark)            # прежние события — не новость, а карточка движка — новость
        hub.emit("say", {"text": ui.AGENT_PLAN_STARTED % hub.told(task)})
    return _result(result)


def _stop(app, hub, data):
    return _result(app.action("stop", {}))


def _answer(app, hub, data):
    card, value = data.get("card"), data.get("value")
    if type(card) is not int or not isinstance(value, str):
        return _bad()
    found = next((c for c in hub.open_cards() if c["card"] == card), None)
    if not found:
        return 409, {"ok": False, "error": "closed"}
    if not found["ordinary"]:
        return 403, refusal(found)
    if not app.agent_answers:
        return 403, {"ok": False, "error": "agent-answers-off", "todo": ui.AGENT_OFF}
    done = hub.answer_by_agent(card, value)
    if done == "ok":
        return 200, {"ok": True}
    return (403, refusal(found)) if done == "human-only" else (409, {"ok": False, "error": "closed"})


def _window(app, hub, data):
    """Открыть окно ещё раз: адрес с токеном программа открывает сама и агенту не называет."""
    try:
        opened = bool(app.open_page()) if app.open_page else False
    except Exception:                                             # чужое сообщение могло бы назвать адрес
        opened = False
    if opened:
        return 200, {"ok": True, "opened": True}
    return 409, {"ok": False, "error": "not-opened", "todo": ui.AGENT_NOT_OPENED}


def _close(app, hub, data):
    hub.emit("say", {"text": ui.AGENT_CLOSING})
    app.quit.set()
    return 200, {"ok": True}


def _second_look(app, hub, data):
    """Что агент читает для второго взгляда, и строки в ленту. Ничего не закрывает, не отвечает и не решает."""
    asked, model, note = data.get("asked"), data.get("model"), data.get("note")
    if not all(x is None or isinstance(x, str) for x in (asked, model, note)):
        return _bad()
    if len(re.findall(r"\w+", asked or "")) < SECOND_WORDS:
        return 403, {"ok": False, "error": "not-asked", "todo": ui.AGENT_NOT_ASKED}
    state = app.state()
    planted = [tk for tk in state["tickets"] if tk["status"] == "done"]
    if not planted:
        return 409, {"ok": False, "error": "nothing-to-see", "todo": ui.AGENT_NOTHING_TO_SEE}
    report = state["report"] or {}
    # кто писал код: модель, которую берёт движок (маршрут таска или совет программы), у DeepSeek — он сам
    writers = sorted({"deepseek" if tk["id"] in report.get("deepseek", []) else tk["model"] for tk in planted} - {None, ""})
    model = (model or "").strip()
    same = ("unknown" if not model or not writers else
            "same" if any(name in model.casefold() for name in writers) else "other")
    how = ui.AGENT_SECOND_LOOK_MODEL["unnamed" if not model else same].format(model=hub.told(model))
    seen = []
    for tk in planted:
        found = app.ticket(tk["id"]) or {}
        ok = found.get("ok", True)
        seen.append({"id": tk["id"], "title": tk["title"], "commit": found.get("commit") if ok else None,
                     "files": found.get("files", []) if ok else []})
    hub.emit("say", {"text": ui.AGENT_SECOND_LOOK % (hub.told(asked), how)})
    if note and note.strip():
        hub.emit("say", {"text": ui.AGENT_SECOND_LOOK_NOTE % hub.told(note)})
    return 200, {"ok": True, "report": state["report"], "tickets": seen, "start": report.get("start", ""),
                 "writers": writers, "same_model": same}


DO = {"plan": _plan, "stop": _stop, "answer": _answer, "window": _window, "close": _close, "second-look": _second_look}


def do(app, hub, name, data):
    """Действие агента → (HTTP-статус, ответ). Что не названо в `ALLOWED` — отказ `human-only`."""
    if name not in ALLOWED:
        return 403, refusal(name)
    return DO[name](app, hub, data)
