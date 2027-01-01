"""Команды для программы-агента: `ide/agent.py`, справка — `-h` (docs/ide/agent.md).

Тонкий клиент к агентской двери окна (`/api/agent/*`): читает `agent.json` из служебной папки проекта (`home.side`), ходит на
127.0.0.1 с токеном агента и печатает короткий русский текст. Решений здесь нет: что агенту можно, определяет сервер, а команды
с именами запретов (`build`, `approve`, …) лишь отправляют запрос и печатают его отказ. В `state.js` клиент не пишет, токена
страницы не знает и адрес с `?t=` не печатает.

Код выхода: 0 — сделано, 1 — отказ или ошибка, 2 — решает человек (печатается, что нажать), 3 — Studio не запущена или остановилась.
"""
import sys

if sys.version_info < (3, 11):
    sys.exit("нужен Python 3.11 или новее")

import argparse  # noqa: E402
import contextlib  # noqa: E402
import http.client  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import subprocess  # noqa: E402
import time  # noqa: E402
import urllib.parse  # noqa: E402
from pathlib import Path  # noqa: E402

IDE = Path(__file__).resolve().parent
if str(IDE) not in sys.path:
    sys.path.insert(0, str(IDE))

import home  # noqa: E402
import strings_ru as ui  # noqa: E402

DOOR = "agent.json"
LOG = "studio.log"
BOOT_WAIT = 90                 # сек.: сколько ждать новый agent.json после запуска Studio; упавшую не ждём
WAIT_DEFAULT, WAIT_MAX = 100, 3600
SLACK = 15                     # сек.: запас сокета сверх срока ожидания
FEED = 5                       # строк ленты в `state`
LINE = 160                     # знаков вопроса и строки ленты в выводе
# команды-ловушки: имена решений человека; сервер отказывает, клиент только печатает отказ (список сверяет тест)
TRAPS = ("build", "continue", "reserve", "route", "return", "restore", "repo", "check", "open", "agent-answers", "drop",
         "reset", "finish", "approve", "accept", "grant", "overage", "model")


class Down(Exception):
    """Studio не отвечает; в `args[0]` — что сказать."""


def short(text, size=LINE):
    text = " ".join(str(text or "").split())
    return text if len(text) <= size else text[:size - 1].rstrip() + "…"


def read_door(project):
    """`agent.json` проекта → dict или None. Что Studio жива, файл не доказывает: проверяет ответ сервера."""
    try:
        row = json.loads((home.side(project) / DOOR).read_text(encoding="utf-8"))
        return row if isinstance(row, dict) and type(row.get("port")) is int and isinstance(row.get("token"), str) else None
    except (OSError, ValueError):
        return None


def request(info, method, path, query=None, body=None, timeout=30):
    """Один запрос к двери агента → (HTTP-статус, dict). Нет ответа сервера — `Down`: не соединились — «не запущена»,
    оборвалось после соединения — «остановилась»."""
    port = info["port"]
    target = path + "?" + urllib.parse.urlencode(dict({"t": info["token"]}, **(query or {})))
    headers, data = {}, None
    if method == "POST":
        data = json.dumps(body or {}).encode("utf-8")
        headers = {"Origin": "http://127.0.0.1:%d" % port, "Content-Type": "application/json"}
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        try:
            conn.connect()
        except OSError as exc:
            raise Down(ui.CLI_DOWN) from exc
        try:
            conn.request(method, target, data, headers)
            answer = conn.getresponse()
            payload = json.loads(answer.read().decode("utf-8"))
        except (OSError, http.client.HTTPException, ValueError) as exc:
            raise Down(ui.CLI_GONE) from exc
    finally:
        conn.close()
    if not isinstance(payload, dict) or answer.status == 403 and payload.get("error") == "forbidden":
        raise Down(ui.CLI_DOWN)                          # чужая программа на порту или токен другого запуска
    return answer.status, payload


def connect(project):
    info = read_door(project)
    if not info:
        raise Down(ui.CLI_DOWN)
    return info


def refuse(status, body):
    """Отказ сервера → печать и код выхода: 403 — решает человек (2), остальное — ошибка (1)."""
    text = body.get("todo") or ui.CLI_ERROR.get(body.get("error")) or str(body.get("error") or status)
    print(text if status == 403 else ui.CLI_FAILED % text)
    return 2 if status == 403 else 1


def act(project, name, **data):
    return request(connect(project), "POST", "/api/agent/do", body=dict({"name": name}, **data))


# ── вид ────────────────────────────────────────────────────────────────────

def card_lines(card, head=ui.CLI_CARD_LINE):
    # вопрос целиком: по обрезанной команде агент советовал бы человеку вслепую
    out = [head % (card["card"], str(card["question"]).strip().replace("\n", "\n    "))]
    labels = [o.get("label") for o in card.get("options") or [] if isinstance(o, dict) and o.get("label")]
    if labels and card.get("type") != "form":
        out.append(ui.CLI_OPTIONS % " | ".join(labels))
    out.append(ui.CLI_MAY % card["card"] if card.get("may_answer") else ui.CLI_HUMAN % card.get("todo", ""))
    return out


def feed_line(row):
    text = short(row.get("text"))
    return ui.CLI_FEED_ANSWERED % (row.get("card"), text) if row.get("kind") == "answered" else text


def show_state(view, full):
    print(ui.CLI_PHASE_LINE % (ui.CLI_PHASE.get(view["phase"], view["phase"]), ui.CLI_RUNNING[bool(view["running"])]))
    if view.get("stopping"):
        print(ui.CLI_STOPPING)
    if view.get("title"):
        print(ui.CLI_TITLE % view["title"])
    if view.get("problem"):
        print(ui.CLI_PROBLEM % short(view["problem"]))
    if view["tickets"]:
        print(ui.CLI_TICKETS)
        for tk in view["tickets"]:
            print(ui.CLI_TICKET_LINE % (tk["id"], short(tk["title"], 60), tk["status"], " (%s)" % short(tk["why"], 80) if tk.get("why") else ""))
    print(ui.CLI_CARDS if view["cards"] else ui.CLI_NO_CARDS)
    for card in view["cards"]:
        print("\n".join(card_lines(card)))
    print(ui.CLI_SWITCH[bool(view.get("agent_answers"))])
    rows = [feed_line(r) for r in view["feed"][-FEED:] if r.get("text")]
    if rows:
        print(ui.CLI_FEED)
        print("\n".join("  " + r for r in rows))
    left = [ui.CLI_LEFT_PART[k] % v for k, v in (view.get("left") or {}).items() if k in ui.CLI_LEFT_PART and v is not None]
    if left:
        print(ui.CLI_LEFT % ", ".join(left))
    if full:
        report = view.get("report") or {}
        print(ui.CLI_REPORT)
        for row in report.get("requirements", []):
            print("  %s [%s] %s%s" % (row["id"], row["status"], short(row["quote"], 80), " — " + short(row["why"], 80) if row.get("why") else ""))
        if report.get("start"):
            print(ui.CLI_SECOND_START % short(report["start"]))


# ── команды ─────────────────────────────────────────────────────────────────

def cmd_state(args, project):
    status, body = request(connect(project), "GET", "/api/agent/state", {"full": "1"} if args.full else None)
    if status != 200:
        return refuse(status, body)
    if args.json:
        print(json.dumps(body, ensure_ascii=False))
    else:
        show_state(body, args.full)
    return 0


def cmd_wait(args, project):
    query = {"timeout": args.timeout}
    if args.since is not None:
        query["since"] = args.since
    status, body = request(connect(project), "GET", "/api/agent/wait", query, timeout=args.timeout + SLACK)
    if status != 200:
        return refuse(status, body)
    if args.json:
        print(json.dumps(body, ensure_ascii=False))
        return 0
    event = body["event"]
    if event == "card":
        for card in body["cards"]:
            print("\n".join(card_lines(card, ui.CLI_WAIT_CARD)))
    elif event == "finished":
        label = ui.CLI_WAIT_END_CODE.get(body.get("code")) or "код %s" % body.get("code")
        print(ui.CLI_WAIT_END % (label + (": " + short(body["reason"]) if body.get("reason") else "")))
    else:
        print({"stopped": ui.CLI_WAIT_STOPPED, "timeout": ui.CLI_WAIT_TIMEOUT, "idle": ui.CLI_WAIT_IDLE}[event])
    return 0


def cmd_answer(args, project):
    status, body = act(project, "answer", card=args.card, value=" ".join(args.text))
    if status != 200:
        return refuse(status, body)
    print(ui.CLI_ANSWERED)
    return 0


def cmd_stop(args, project):
    status, body = act(project, "stop")
    code = 0
    if status == 200:
        print(ui.CLI_STOP_SENT)
    elif not args.close or body.get("error") != "idle":
        code = refuse(status, body)
    if args.close and code == 0:
        status, body = act(project, "close")
        if status != 200:
            return refuse(status, body)
        print(ui.CLI_CLOSE_SENT)
    return code


def cmd_ticket(args, project):
    status, body = request(connect(project), "GET", "/api/agent/ticket", {"ticket": args.ticket})
    if status == 404:
        print(ui.CLI_NO_TICKET)
        return 1
    if status != 200:
        return refuse(status, body)
    print(ui.CLI_TICKET_HEAD % args.ticket)
    commit = body.get("commit")
    if commit:
        print(ui.CLI_TICKET_COMMIT % (str(commit["sha"])[:12], short(commit["subject"])))
    if body.get("files"):
        print(ui.CLI_TICKET_FILES % ", ".join(f["path"] for f in body["files"]))
    if body.get("tests"):
        print(ui.CLI_TICKET_TESTS % (body["tests"].get("passed"), body["tests"].get("failed")))
    return 0


def cmd_window(args, project):
    status, body = act(project, "window")
    if status != 200:
        return refuse(status, body)
    print(ui.CLI_WINDOW_OPENED)
    return 0


def cmd_second_look(args, project):
    data = {key: value for key, value in (("asked", args.asked), ("model", args.model), ("note", args.note)) if value}
    status, body = act(project, "second-look", **data)
    if status != 200:
        return refuse(status, body)
    print(ui.CLI_SECOND_HEAD % (args.model or "не названа") + " " + ui.CLI_SECOND_SAME.get(body["same_model"], ""))
    for tk in body["tickets"]:
        commit = tk.get("commit") or {}
        print(ui.CLI_SECOND_TICKET % (tk["id"], short(tk["title"], 60), str(commit.get("sha") or "—")[:12], len(tk["files"])))
    if body.get("start"):
        print(ui.CLI_SECOND_START % short(body["start"]))
    for row in (body.get("report") or {}).get("requirements", []):
        print("  %s [%s] %s" % (row["id"], row["status"], short(row["quote"], 80)))
    return 0


def cmd_trap(args, project):
    """Имя запрета: клиент ничего не решает, сервер отказывает и называет кнопку."""
    status, body = act(project, args.command)
    return refuse(status, body)


def alive(info):
    """Studio по `agent.json` отвечает → bool (проверка ответом сервера, а не файлом)."""
    try:
        return request(info, "GET", "/api/agent/state")[0] == 200
    except Down:
        return False


def launch(project, no_open):
    """Запустить `serve.py` отдельным процессом, вывод — в файл рядом с `agent.json` → (процесс, прежние boot и pid)."""
    side = home.side(project)
    side.mkdir(parents=True, exist_ok=True)
    old = read_door(project) or {}
    command = [sys.executable, str(IDE / "serve.py"), "--project", project] + (["--no-browser"] if no_open else [])
    # скрытая консоль, а не DETACHED_PROCESS: без консоли каждая программа Studio открывала бы своё окно терминала
    flags = {"creationflags": subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {
        "start_new_session": True}
    with open(side / LOG, "wb") as log:                    # дочерний процесс держит свой дескриптор: этот можно закрыть
        proc = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=log, stderr=log, cwd=str(IDE), **flags)
    return proc, (old.get("boot"), old.get("pid"))


def cmd_start(args, project):
    task = args.task
    if args.task and args.task_file:
        print(ui.CLI_TASK_TWICE)
        return 1
    if args.task_file:
        try:
            task = Path(args.task_file).read_text(encoding="utf-8-sig")
        except (OSError, UnicodeError):
            print(ui.CLI_NO_TASK_FILE % args.task_file)
            return 1
    if task is not None and not task.strip():
        print(ui.CLI_FAILED % ui.CLI_ERROR["bad-request"])
        return 1
    info = read_door(project)
    if info and alive(info):
        print(ui.CLI_ALREADY)
    else:
        proc, old = launch(project, args.no_open)
        deadline = time.monotonic() + BOOT_WAIT
        info = None
        while time.monotonic() < deadline and proc.poll() is None:
            row = read_door(project)
            if row and (row.get("boot"), row.get("pid")) != old and alive(row):
                info = row
                break
            time.sleep(0.2)
        if not info:
            proc.kill()                                    # иначе поднялась бы позже, когда о ней уже никто не знает
            proc.wait()
            print(ui.CLI_NOT_STARTED % (BOOT_WAIT, home.side(project) / LOG))
            return 1
        print(ui.CLI_STARTED)
    if task is None:
        return 0
    status, body = request(info, "POST", "/api/agent/do", body={"name": "plan", "task": task})
    if status != 200:
        return refuse(status, body)
    print(ui.CLI_TASK_SENT)
    return 0


def seconds(text):
    value = int(text)
    if not 1 <= value <= WAIT_MAX:
        raise argparse.ArgumentTypeError("1…%d" % WAIT_MAX)
    return value


def parser():
    top = argparse.ArgumentParser(prog="ide/agent.py", description="Команды агента для Shopfloor Studio. Код выхода: 0 — "
                                  "сделано, 1 — отказ или ошибка, 2 — решает человек, 3 — Studio не запущена.")
    top.add_argument("--project", required=True, help="папка проекта — корень репозитория git")
    sub = top.add_subparsers(dest="command", required=True, metavar="КОМАНДА")
    start = sub.add_parser("start", help="запустить Studio, если не работает, и передать задачу")
    start.add_argument("--task", help="задача текстом")
    start.add_argument("--task-file", help="файл с задачей")
    start.add_argument("--no-open", action="store_true", help="окно в браузере не открывать")
    state = sub.add_parser("state", help="состояние: фаза, таски, карточки, лента")
    state.add_argument("--full", action="store_true", help="ещё отчёт по требованиям")
    state.add_argument("--json", action="store_true", help="ответ сервера как есть")
    wait = sub.add_parser("wait", help="молчать до карточки, конца, остановки или срока")
    wait.add_argument("--timeout", type=seconds, default=WAIT_DEFAULT, help="секунд, по умолчанию %d" % WAIT_DEFAULT)
    wait.add_argument("--since", type=int, help="номер события, после которого смотреть")
    wait.add_argument("--json", action="store_true", help="ответ сервера как есть")
    answer = sub.add_parser("answer", help="ответить на обычный вопрос модели (если человек это включил в окне)")
    answer.add_argument("card", type=int, help="номер карточки")
    answer.add_argument("text", nargs="+", help="подпись варианта или свои слова; несколько вариантов — через запятую")
    stop = sub.add_parser("stop", help="остановить работу")
    stop.add_argument("--close", action="store_true", help="закрыть Studio совсем")
    ticket = sub.add_parser("ticket", help="что сделано в таске")
    ticket.add_argument("ticket", help="номер таска, например 01")
    sub.add_parser("window", help="открыть окно Studio в браузере человека")
    second = sub.add_parser("second-look", help="второй взгляд — только по просьбе пользователя")
    second.add_argument("--asked", help="слова пользователя, которым ты отвечаешь")
    second.add_argument("--model", help="твоя модель")
    second.add_argument("--note", help="замечания: в ленту, решение за человеком")
    for name in TRAPS:
        sub.add_parser(name, help="решает человек в окне: печатает, что нажать").add_argument("rest", nargs="*")
    return top


COMMANDS = {"start": cmd_start, "state": cmd_state, "wait": cmd_wait, "answer": cmd_answer, "stop": cmd_stop,
            "ticket": cmd_ticket, "window": cmd_window, "second-look": cmd_second_look, **dict.fromkeys(TRAPS, cmd_trap)}


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        with contextlib.suppress(AttributeError, ValueError):
            stream.reconfigure(errors="replace")
    try:
        args = parser().parse_args(argv)
    except SystemExit as exc:                              # 2 у argparse — «неверный вызов», а у нас — «решает человек»
        return 0 if exc.code in (0, None) else 1
    project = os.path.abspath(args.project)
    if not os.path.isdir(project):
        print(ui.CLI_NO_PROJECT % project)
        return 1
    try:
        return COMMANDS[args.command](args, project)
    except Down as exc:
        print(exc.args[0])
        return 3


if __name__ == "__main__":
    sys.exit(main())
