#!/usr/bin/env python3
"""Чтение и запись .shopfloor/state.js — единственное место, знающее формат обёртки.

Файл — это `window.STATE = {…};`. Разбор терпим к BOM (Блокнот Windows), к отсутствию
префикса и к хвостовому `;`. Запись идёт через `.tmp` и замену с повтором: на Windows
дашборд читает файл раз в 10 с, и `os.replace` в этот момент может получить WinError 5/32.
Что делать с `StateError`, решает вызывающий: ap — die, controller — ControllerError,
guard — deny.
"""

import hashlib
import json
import os
import time
from pathlib import Path

WINDOWS = os.name == "nt"
# Имена папок, переменных и профилей — только здесь (docs/adr/0037). До 2026-12 всё называлось `autopilot`. Инструменты,
# лежащие в `.autopilot/`, работают по старым именам: обновлённый навык подкладывает новые `.py` и в не перенесённый проект.
OLD_NAME, NEW_NAME = "autopilot", "shopfloor"
NAME = (OLD_NAME if os.path.basename(os.path.dirname(os.path.abspath(__file__))).casefold() == "." + OLD_NAME
        else NEW_NAME)
FOLDER = "." + NAME                                   # папка сборок в проекте
FOLDERS = ("." + NEW_NAME, "." + OLD_NAME)            # защита закрывает от агентов обе
PREFIX = NAME + "-"                                   # профили агентов
PREFIXES = (NEW_NAME + "-", OLD_NAME + "-")           # читаются обе
SCHEMA_VERSION = 1
SCHEMA_FIELD = "schemaVersion"


class StateError(Exception):
    pass


def env(name, brand=NAME):
    """Переменная окружения навыка без приставки: `HOME` → `SHOPFLOOR_HOME`."""
    return os.environ.get(brand.upper() + "_" + name, "").strip()


def home(brand=NAME):
    """Папка вне проекта: ключ подписи и записи о прогонах."""
    custom = env("HOME", brand)
    return Path(custom) if custom else Path.home() / ("." + brand)


def unmigrated(root):
    """Отказ, если в проекте ещё живёт старая папка сборок, иначе None. Остатки без state.js рядом с новой папкой не мешают."""
    old, new = Path(root) / FOLDERS[1], Path(root) / FOLDERS[0]
    if NAME == OLD_NAME or not old.is_dir() or (new.is_dir() and not (old / "state.js").exists()):
        return None
    if new.is_dir():
        return ("в проекте две папки сборок: .autopilot/ и .shopfloor/, в старой есть state.js. "
                "Оставь одну (вторую убери из проекта сам) и повтори")
    here = os.path.dirname(os.path.abspath(__file__))
    tools = here if os.path.basename(here) == "tools" else "<папка навыка>/tools"
    return ("папка сборок называется по-старому: .autopilot/. Перенеси её одной командой: "
            "python3 \"%s\" migrate --project ." % os.path.join(tools, "ap.py"))


def ensure_schema_version(state):
    """Добавляет schemaVersion старому state.js; отказывает только на чужой/будущей схеме.

    Возвращает True, если поле добавлено. Не трогает остальные поля: полная миграция
    появится вместе с первой несовместимой версией, а не заранее.
    """
    if not isinstance(state, dict):
        raise StateError("state.js: ожидался объект")
    value = state.get(SCHEMA_FIELD)
    if value is None:
        state[SCHEMA_FIELD] = SCHEMA_VERSION
        return True
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise StateError("state.js: schemaVersion должен быть целым числом ≥ 1")
    if value > SCHEMA_VERSION:
        raise StateError("state.js: schemaVersion %d новее поддерживаемого %d — обнови инструменты навыка"
                         % (value, SCHEMA_VERSION))
    return False


def parse_state_text(text):
    """Текст state.js → dict. Пусто, мусор, не объект → StateError."""
    body = text.lstrip(chr(0xFEFF)).strip()  # BOM
    if not body:
        raise StateError("state.js пуст")
    if not body.startswith("{"):
        head, sep, body = body.partition("=")
        if not sep or "STATE" not in head:
            raise StateError("state.js: нет префикса window.STATE =")
    try:
        data = json.loads(body.strip().rstrip(";"))
    except ValueError as exc:
        line = getattr(exc, "lineno", "?")
        msg = getattr(exc, "msg", str(exc))
        raise StateError("state.js не разбирается (строка %s: %s)" % (line, msg)) from exc
    if not isinstance(data, dict):
        raise StateError("state.js: ожидался объект")
    return data


def _text_of(raw):
    return raw.decode("utf-8", errors="replace").lstrip(chr(0xFEFF)).replace("\r\n", "\n").replace("\r", "\n")


def ticket_fingerprint(raw):
    """sha256 нормализованного текста таска: без BOM, LF, без пробелов и табов в конце строк."""
    text = "\n".join(line.rstrip(" \t") for line in _text_of(raw).split("\n"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def fingerprint_matches(stored, raw):
    """Таск не менялся: хранимый отпечаток равен новому или одному из старых вариантов
    (сырые байты; текст с окончаниями LF/CRLF и BOM/без)."""
    if not stored:
        return False
    if stored == ticket_fingerprint(raw) or stored == hashlib.sha256(raw).hexdigest():
        return True
    text = _text_of(raw)
    for eol in ("\n", "\r\n"):
        for bom in ("", chr(0xFEFF)):
            data = (bom + text.replace("\n", eol)).encode("utf-8")
            if stored == hashlib.sha256(data).hexdigest():
                return True
    return False


def read_state_file(path):
    """Читает и разбирает файл; нет файла или порча → StateError."""
    try:
        text = Path(path).read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise StateError("state.js не прочитан: %s" % exc) from exc
    except UnicodeDecodeError as exc:
        raise StateError("state.js не в utf-8") from exc
    return parse_state_text(text)


def replace_with_retry(src, dst, *, windows=None, attempts=12):
    """os.replace с коротким ограниченным повтором при WinError 5/32 (читатель держит файл).

    Другие ошибки не повторяются; по исчерпании попыток исключение уходит наверх.
    """
    if windows is None:
        windows = WINDOWS
    for attempt in range(attempts):
        try:
            os.replace(src, dst)
            return
        except OSError as exc:
            if (not windows or getattr(exc, "winerror", None) not in (5, 32)
                    or attempt == attempts - 1):
                raise
            time.sleep(min(0.01 * (attempt + 1), 0.05))


def write_state_file(path, state, *, prefix="window.STATE = "):
    """Атомарно пишет state; при провале `.tmp` удаляется, поднимается StateError."""
    path = os.fspath(path)
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(prefix + json.dumps(state, ensure_ascii=False, indent=2) + "\n")
        replace_with_retry(tmp, path)
    except OSError as exc:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise StateError("state.js не записан (файл занят?): %s — повтори команду" % exc) from exc
