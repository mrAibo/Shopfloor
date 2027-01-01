"""Договор исполнителя (spec §5): задание, итог, разбор ответа по `prompts/executor.md`."""
import os
import re
import shutil
import sys
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "skills" / "shopfloor" / "tools"))

from permits import Usage  # noqa: E402
from run_core import redact_secrets  # noqa: E402

# ответы на вопрос о разрешении (spec §4.10): консоль возвращает один из них
YES, ALWAYS, NO = "да", "да, до конца сборки", "нет"


UNANSWERED = ("Сборку остановили, пока человек не ответил на твой вопрос: ответа не было, это не отказ. Нужно это "
              "действие — спроси снова.")


class ExecutorError(Exception):
    """Запуск не начинался; текст — причина словами."""


class Task(NamedTuple):
    prompt: str
    root: str                  # папка проекта
    model: str
    effort: str
    role: str = "executor"     # роль из rights.ROLES
    checks: tuple = ()         # согласованные команды проверки
    session: str = None        # продолжить эту сессию
    approved: set = None       # «да, до конца сборки»: один набор на все запуски сборки
    words: tuple = ()
    opus: bool = False         # пользователь подтвердил Opus для этого таска
    answers: tuple = ()        # на какие ожидания сборки он ответил: пары (вид, since)
    add_dir: str = None        # папка с навыком для сессии (`--add-dir`); читать её можно
    readable: tuple = ()       # ещё папки вне проекта, которые можно читать
    scratch: str = ""          # временная папка роли: писать можно; не внутри `~/.shopfloor` — там всё закрыто
    round: int = 0             # ревью: сколько кругов приёмки ему отдано (`rights.Scene.round`)
    auto: bool = False         # на карточке согласия выбран «Авто» (`rights.Scene.auto`)
    granted: bool = False      # согласие на карточке дано: приёмка ставит зависимости и запускает копию без вопроса
    before: Usage = Usage()    # что уже записано по `session`: её итог при продолжении приходит вместе с прежним
    python: str = ""           # Python окружения копии: на него идут `python` и `pip` приёмки


class Reply(NamedTuple):
    status: str                # DONE | DONE_WITH_CONCERNS | BLOCKED | NEEDS_CONTEXT
    files: tuple = ()
    tests: str = ""
    interfaces: str = ""
    requirements: str = ""
    concerns: str = ""
    blockers: str = ""


class Outcome(NamedTuple):
    ended: str                 # done | timeout | stopped | limit | crash | rate (лимит подписки) | overage (доплата)
    session: str
    usage: Usage
    reply: Reply               # None — ответ не по договору
    text: str                  # последний ответ модели или причина сбоя


class Probe(NamedTuple):
    path: str
    version: str
    auth: str                  # откуда вход, словами
    models: tuple
    efforts: tuple
    warnings: tuple
    problem: str               # None — можно запускать; иначе причина и команда
    billing: str = "key"       # "subscription" — вход по подписке; "key" — ключ API и всё неопределённое


class Executor:
    """Адаптер: `probe(root)`, `command(task, launch)`,
    `run(task, launch, ask, feed, stop, choose, survey, opened, on_rate)`, `usage(event)`, `outcome(events)`.
    `find(имя)` — поиск программы. `priced` — у запуска есть цена в долларах: нет (DSH) — разрешение их не удерживает."""

    name = ""
    priced = True

    def __init__(self, find=None):
        self.find = find or shutil.which


def visible(text):
    """Управляющие знаки — видимыми: команда на экране не может спрятать часть себя."""
    return "".join(c if c.isprintable() or c == "\n" else repr(c)[1:-1] for c in str(text))


def brief(text):
    """Одна короткая строка ленты без значений секретов."""
    return visible(" ".join(redact_secrets(str(text))[0].split()))[:200]


def planted(path, root):
    """Программа из текущей папки или из проекта — чужой файл (Windows ищет и в текущей папке)."""
    if os.path.dirname(os.path.normcase(path)) == os.path.normcase(os.getcwd()):
        return True
    if not root:
        return False
    top = os.path.join(os.path.normcase(os.path.realpath(root)), "")
    return any(os.path.normcase(p).startswith(top) for p in (path, os.path.realpath(path)))


STATUS = re.compile(r"^[ \t>*_`#-]*STATUS[*_`]*[ \t]*:[ \t*_`]*(DONE_WITH_CONCERNS|DONE|BLOCKED|NEEDS_CONTEXT)\b"
                    r"(?![ \t*_`]*\|)")           # строка с `|` — это сам образец из договора, а не ответ
FIELD = re.compile(r"^[ \t>*_`#-]*(FILES|TESTS|REDPROOF|INTERFACES|REQUIREMENTS|COMMIT|CONCERNS|BLOCKERS)"
                   r"[*_`]*[ \t]*:(?:\*\*)?[ \t]*(.*)$")


def parse_reply(text):
    """→ Reply или None, если строки `STATUS:` нет. Берётся последний блок: выше может быть что угодно."""
    lines = str(text or "").splitlines()
    starts = [i for i, line in enumerate(lines) if STATUS.match(line)]
    if not starts:
        return None
    fields, name = {}, None
    for line in lines[starts[-1] + 1:]:
        found = FIELD.match(line)
        if found:
            name = found[1].lower()
            fields[name] = [found[2]]
        elif line.strip().startswith("```"):                  # конец блока; внутри INTERFACES — пример кода
            name = name if name == "interfaces" else None
        elif not line.strip() and name != "interfaces" and any(fields.get(name, ())):
            name = None                                       # пустая строка после значения: дальше уже не поле
        elif name:
            fields[name].append(line)

    def value(key):
        joined = "\n".join(x.rstrip() for x in fields.get(key, ())).strip()
        return "" if joined.casefold() in ("—", "-", "нет", "none", "n/a") else joined
    files = (x.strip().lstrip("-*• ").strip().strip("`") for x in re.split(r"[\n,]|[ \t]·[ \t]", value("files")))
    return Reply(STATUS.match(lines[starts[-1]])[1], tuple(x for x in files if x not in ("", "—", "-")), value("tests"),
                 value("interfaces"), value("requirements"), value("concerns"), value("blockers"))
