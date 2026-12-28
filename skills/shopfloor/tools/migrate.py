"""Перенос проекта со старого имени: `.autopilot/` → `.shopfloor/` (docs/adr/0037). Команда — `ap.py migrate --project .`.

Порядок: все отказы до первой правки; ключ и запись о прогоне копируются (старые остаются); папка переименовывается целиком;
правятся имена в памяти проекта, `.gitignore`, хуках и профилях. Метка MARK лежит в папке, пока перенос не закончен:
прерванный продолжается той же командой. Архивы сборок по содержанию не меняются.
"""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess

import gate_sign
import run_core
import run_life
import brand
import state_io

OLD, NEW = brand.FOLDERS[1], brand.FOLDERS[0]
MARK = "migrate.pending"
ROLES = "(?:executor|reviewer|acceptance|explorer)"
# Файлы проекта, где встречаются имена; PROGRESS.md и profile.md — живая память, а не архив.
TEXTS = ("AGENTS.md", "CLAUDE.md", "CONTEXT.md", "GLOSSARY.md", ".gitignore", ".claude/settings.json",
         ".claude/settings.local.json", NEW + "/PROGRESS.md", NEW + "/profile.md")
# После `git pull` на втором компьютере остаются файлы вне git: старая папка и профили. Без этих строк они видны git, и `land`
# с worktree считают их чужими правками. Комментарий отличает блок от таких же строк пользователя: те переименовываются.
LEFTOVERS = ("# остатки старых имён после git pull (Shopfloor, ADR 0037)\n"
             "/.autopilot/\n/.claude/agents/autopilot-*.md\n/.codex/agents/autopilot-*.toml\n")
_NOTE, *_LINES = LEFTOVERS.splitlines()
KEPT = re.compile(r"(%s\r?\n(?:(?:%s)(?:\r?\n|$))*)" % (re.escape(_NOTE), "|".join(map(re.escape, _LINES))))
# Только наши имена: слово «autopilot» в тексте пользователя может значить другое.
NAMES = [
    # срез истории в памяти проекта должен находить и старые, и новые коммиты: до общих замен
    (re.compile(r"--grep='\^Autopilot: сборка сдана'(?: --grep='\^Shopfloor: сборка сдана')?"),
     "--grep='^@@Old: сборка сдана' --grep='^Shopfloor: сборка сдана'"),
    (re.compile(r"(?:':\(exclude\)\.shopfloor' )?':\(exclude\)\.autopilot'"), "':(exclude).shopfloor' ':(exclude).@@old'"),
    (re.compile(r"(?<![\w-])\.autopilot(?![\w-])"), ".shopfloor"),
    (re.compile(r"\bAUTOPILOT_(?=HOME|CONTEXT_HINT|SILENCE_SECONDS|NO_UPDATE_CHECK|BLIND_SHOTS|SCREENSHOT_DIR)"), "SHOPFLOOR_"),
    (re.compile(r"\bautopilot-(?=" + ROLES + r"\b|\.\*)"), "shopfloor-"),
    (re.compile(r"(?<=agents/)autopilot-"), "shopfloor-"),
    (re.compile(r"\bAutopilot-(?=Run\b|Ticket\b)"), "Shopfloor-"),
    (re.compile(r"(?<=<!-- )autopilot:(?=(?:start|end|glossary|progress) -->)"), "shopfloor:"),
    (re.compile(r"Autopilot(?=: (?:сборка сдана|план сборки))"), "Shopfloor"),
    (re.compile(r"(?<=Как здесь работает )Autopilot\b"), "Shopfloor"),
    (re.compile(r"(?<=пишет только )автопилот\b"), "Shopfloor"),
    (re.compile(r"(?<=равк[аи] без )автопилота\b"), "Shopfloor"),
    (re.compile(r"(?<!или )«продолжи автопилот»"), "«продолжи сборку» или «продолжи автопилот»"),
    (re.compile(r"@@Old"), "Autopilot"), (re.compile(r"@@old"), "autopilot"),
]


def renamed(text):
    """Текст с новыми именами. Повтор на своём же результате ничего не меняет: прерванный перенос продолжается."""
    parts = KEPT.split(text)                               # нечётные части — блок LEFTOVERS, он остаётся как есть
    for i in range(0, len(parts), 2):
        for pattern, new in NAMES:
            parts[i] = pattern.sub(new, parts[i])
    return "".join(parts)


def _read(path):
    return path.read_bytes().decode("utf-8")               # байты: окончания строк и BOM остаются как были


def _link(path):
    return path.is_symlink() or getattr(path, "is_junction", lambda: False)()


def _texts(root, folder):
    """[(путь, новый текст)] файлов, где есть старые имена. Нечитаемый файл — отказ."""
    out = []
    for name in TEXTS:
        path = root / name.replace(NEW, folder)
        if not path.is_file():
            continue
        try:
            text = _read(path)
        except (OSError, UnicodeDecodeError) as exc:
            raise run_core.RunError("не читается %s (%s): поправь файл и повтори" % (name, type(exc).__name__)) from exc
        if renamed(text) != text:
            out.append((path, renamed(text)))
    return out


def check(root):
    """Все отказы переноса; ничего не меняет. → "move" | "resume" | "done"."""
    old, new = root / OLD, root / NEW
    if _link(old) or _link(new):
        raise run_core.RunError("%s или %s — ссылка: перенеси настоящую папку" % (OLD, NEW))
    if old.is_dir() and new.is_dir():
        left = sorted(p.name for p in old.iterdir())
        raise run_core.RunError(
            "в проекте обе папки, %s и %s: какая верная, решаешь ты. В старой: %s. %s Ничего не изменено"
            % (OLD, NEW, ", ".join(left[:12]) + (" и ещё %d" % (len(left) - 12) if len(left) > 12 else "") or "пусто",
               "В ней есть state.js — это целый проект." if "state.js" in left else
               "state.js в ней нет — похоже на остатки вне git после `git pull`: убери её из проекта, если они не нужны."))
    if not old.is_dir() and not new.is_dir():
        raise run_core.RunError("в %s нет ни %s, ни %s: переносить нечего" % (root, OLD, NEW))
    base = old if old.is_dir() else new
    if base == new and not (new / MARK).exists():
        return "done"
    state = run_core.read(str(base))
    if state and not state.get("finishedAt"):
        raise run_core.RunError(
            "сборка %s не закончена: сначала доведи её до сдачи старыми командами (`python3 %s/ap.py …`, они остаются "
            "рабочими), потом повтори перенос. Ничего не изменено" % (state.get("dir"), OLD))
    trees = base / "worktrees"
    if trees.is_dir() and any(trees.iterdir()):
        raise run_core.RunError("в %s/worktrees остались рабочие копии тасков: git помнит их по старому пути. "
                                "Разбери их (`git worktree list`) и повтори" % base.name)
    _texts(root, base.name)
    return "move" if base == old else "resume"


def copy_home(root, state, fresh):
    """Ключ подписи и запись о прогоне этого проекта — в новую домашнюю папку; старые остаются. → строки.
    `fresh` — идёт перенос: запись берётся как есть, свежая. Иначе (папку принёс `git pull`) — только недостающая и того же прогона."""
    source, target = brand.home(brand.OLD_NAME), brand.home()
    if source == target:
        return []
    old_key, new_key = gate_sign._stored_key(source / "gate.key"), gate_sign._stored_key(target / "gate.key")
    if old_key[2] is None and new_key[2] != "missing" and new_key[1] != old_key[1]:
        raise run_core.RunError("в %s и %s разные ключи подписи: подписи этого проекта новым ключом не сойдутся. "
                                "Оставь в новой папке старый ключ (свой сохрани отдельно) и повтори" % (source, target))
    notes = ["ключ подписи скопирован в %s, старый на месте" % target] if gate_sign.adopt_old_key() else []
    record = gate_sign.record_path(str(root))
    for name in (record.name, record.name + ".skill"):
        src, dst = source / "runs" / name, record.with_name(name)
        if not src.is_file() or (not fresh and (dst.exists() or not _same_run(source / "runs" / record.name, state))):
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
        notes.append("запись о прогоне скопирована: runs/%s" % name[:12])
    answer = source / "user-profiles"                       # согласие касалось старых имён: о нём `init` спросит снова
    if answer.is_file() and answer.read_text(encoding="utf-8").strip() == "decline" and not (target / "user-profiles").exists():
        target.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(answer, target / "user-profiles")
    return notes


def _same_run(record, state):
    try:
        return bool(state) and json.loads(record.read_text(encoding="utf-8")).get("run") == gate_sign._run_id(state)
    except (OSError, ValueError, AttributeError):
        return False


def hide_leftovers(root):
    """Блок LEFTOVERS в `.gitignore`, один раз."""
    path = root / ".gitignore"
    text = _read(path) if path.is_file() else ""
    if _NOTE not in text:
        path.write_bytes((text + ("\n" if text and not text.endswith("\n") else "") + LEFTOVERS).encode("utf-8"))


def rename_profiles(root):
    """Профили агентов проекта — под новые имена. Файл с новым именем уже есть — старый остаётся. → (строки, пути)."""
    notes, touched = [], []
    for folder, ext in ((".claude/agents", ".md"), (".codex/agents", ".toml")):
        if _link(root / folder) or not (root / folder).is_dir():
            continue
        for path in sorted((root / folder).iterdir()):
            if _link(path) or not re.fullmatch(r"autopilot-%s(?:-[A-Za-z0-9._-]+)?%s" % (ROLES, re.escape(ext)), path.name):
                continue
            target = path.with_name("shopfloor-" + path.name[len("autopilot-"):])
            if target.exists():
                notes.append("! %s/%s оставлен: %s уже есть" % (folder, path.name, target.name))
                continue
            text = renamed(_read(path))
            target.write_bytes(text.encode("utf-8"))
            path.unlink()
            touched += [path, target]
    return notes + (["профили агентов переименованы: %d" % (len(touched) // 2)] if touched else []), touched


def commit_hint(root, paths):
    """Готовая команда коммита: только пути, которые git знает или может взять. Не git — None."""
    def git(*args):
        return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, encoding="utf-8")
    if git("rev-parse", "--git-dir").returncode:
        return None
    names = []
    for path in paths:
        name = path.relative_to(root).as_posix()
        known = git("ls-files", "--", name).stdout.strip()
        if name not in names and not name.startswith(NEW + "/") and (known or (path.exists() and git("check-ignore", "-q", name).returncode)):
            names.append(name)
    listed = " ".join('"%s"' % n if " " in n else n for n in names)
    return ('git add -A -- %s && git commit -m "chore: .autopilot -> .shopfloor" -- %s' % (listed, listed)) if names else None


def move(root, stop_server, install):
    """Весь перенос. `stop_server(папка)` гасит сервер дашборда, `install()` ставит инструменты в новую папку. → строки."""
    root = Path(os.path.abspath(root))
    step = check(root)
    old, new = root / OLD, root / NEW
    if step == "done":
        notes = copy_home(root, run_core.read(str(new)), False)
        return ["уже перенесено: %s на месте, файлы проекта не менялись" % NEW] + notes
    base = old if step == "move" else new
    if step == "move":
        with run_core.locked(str(old), 2):                  # другое окно сейчас пишет в эту папку — отказ
            notes = copy_home(root, run_core.read(str(old)), True)
            (old / MARK).write_text("перенос не закончен: повтори `ap.py migrate --project .`\n", encoding="utf-8")
        stop_server(str(old))
        try:
            state_io.replace_with_retry(str(old), str(new), attempts=60)
        except OSError as exc:                              # папка на прежнем месте, правок ещё нет
            (old / MARK).unlink(missing_ok=True)
            raise run_core.RunError("папка не переименована (%s): закрой программы, которые держат в ней файлы, и повтори. "
                                    "Файлы проекта не изменены" % exc) from exc
        notes.append("%s → %s, вместе с архивом сборок" % (OLD, NEW))
    else:
        notes = copy_home(root, run_core.read(str(new)), True) + ["продолжаю прерванный перенос"]
    texts = _texts(root, base.name if step == "resume" else NEW)
    for path, text in texts:
        path.write_bytes(text.encode("utf-8"))
        notes.append("новые имена: %s" % path.relative_to(root).as_posix())
    more, touched = rename_profiles(root)
    notes += more
    run_life.ensure_gitignore(str(new))
    hide_leftovers(root)
    install()
    (new / MARK).unlink()
    left = sorted(k for k in os.environ if k.startswith("AUTOPILOT_"))
    if left:
        notes.append("! переменные окружения со старым именем больше не читаются, переименуй их в SHOPFLOOR_…: " + ", ".join(left))
    hint = commit_hint(root, [old, new, root / ".gitignore"] + [p for p, _ in texts] + touched)
    if hint:
        notes.append("закоммить перенос: " + hint)
    notes.append("открой новый чат: в этом могли остаться прежние хуки и профили")
    return notes
