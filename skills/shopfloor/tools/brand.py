"""Имена папок, переменных и профилей — только здесь (docs/adr/0037). До 2026-12 всё называлось `autopilot`.

Инструменты, лежащие в `.autopilot/`, работают по старым именам: обновлённый навык подкладывает новые `.py` и в не
перенесённый проект. Модуль отдельный, а не часть state_io: прежний `ap.py` подменяет файлы посреди своей команды, и у него
в памяти уже старый state_io, а этот он прочтёт с диска.
"""

import os
from pathlib import Path

OLD_NAME, NEW_NAME = "autopilot", "shopfloor"
NAME = (OLD_NAME if os.path.basename(os.path.dirname(os.path.abspath(__file__))).casefold() == "." + OLD_NAME
        else NEW_NAME)
FOLDER = "." + NAME                                   # папка сборок в проекте
FOLDERS = ("." + NEW_NAME, "." + OLD_NAME)            # защита закрывает от агентов обе
PREFIX = NAME + "-"                                   # профили агентов
PREFIXES = (NEW_NAME + "-", OLD_NAME + "-")           # читаются обе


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
