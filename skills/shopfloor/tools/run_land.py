#!/usr/bin/env python3
"""Посадка таска: проверка, коммит зоны, `done` — те же правила для `ap.py ticket NN land` и для другой программы.

`land_ticket` — действие целиком (docs/shopfloor/core-api.md), `land_to` — то же внутри команды; `finish_landed` и
`note_built` — после неё. Здесь же запуск команд из interfaces.md, подсчёт тестов и единственный коммит (`commit_paths`);
защита вокруг них — land_guard.py (docs/adr/0039). Без печати и выхода, отказ — RunError.
"""

import contextlib
import hashlib
import os
import re
import subprocess
import time

import process_containment
import state_io
from land_guard import Guard, interfaces_text
from run_core import RunError, locked, log, opened, read, redact_secrets, run_dir, save, ticket_files, unlocked
from run_moves import (
    ACTIVE_EXECUTOR, SECRET_IN_QUOTE, blocker_ledger, evidence_signature_ok, failed_ticket_refusal, gate_signed,
    profile_ok, reconcile_requirements, require_key, sequential_occupied, tests_pair, ticket_to, verified_commit,
    verified_host_required)

WIN = os.name == "nt"
UNCOUNTED = ("не смог посчитать тесты: вывод не unittest, pytest, cargo, jest, vitest, mocha, "
             "node --test или go test -v (для go флаг -v обязателен)")
DIFF_HINT = "покажи это пользователю и до его решения не запускай в проекте git; повторяй только с его согласия"
NOTE_MAX = 6000
# последняя строка вывода run_shell, когда часть дерева проверки шла вне Job (process_containment)
OUTSIDE = ("вне Job (так запускаются программы из пакета Windows, их псевдонимы `python`, `py`): %s — завершены по "
           "дереву процессов; процесс, чей родитель прожил доли секунды, мог уцелеть")
# строки, которые из текста модели в interfaces.md не переносятся: их читает ядро (проверка, переменные, генераторы)
NOT_FROM_MODEL = re.compile(r"(?i)^\s*(?:#|\||[=-]{3,}\s*$)|<!--|-->|(?:полная|целевая)\s+проверка|переменные\s+проверки")


def full_check_command(base, state):
    """Команда из строки «Полная проверка: `…`» в interfaces.md прогона; нет строки — None."""
    m = re.search(r"(?m)^[ \t>*-]*Полная проверка:[ \t]*`([^`\n]+)`", interfaces_text(base, state))
    return m.group(1).strip() if m else None


def targeted_check_command(base, state, ticket_id):
    """Команда из строки «Целевая проверка: `…`» в файле таска (`tickets/NN-*.md`; префиксы `*`, `-`, `>`, `**…**`
    допустимы); нет файла или строки — None. `land` гоняет её вместо полной, полная идёт перед ревью и в finish."""
    for path in sorted(ticket_files(run_dir(base, state.get("dir")), "%s-*.md" % ticket_id)):
        try:
            with open(path, encoding="utf-8-sig") as f:
                text = f.read()
        except OSError:
            continue
        m = re.search(r"(?m)^[ \t>*-]*Целевая проверка(?:\*\*)?:(?:\*\*)?[ \t]*`([^`\n]+)`", text)
        if m:
            return m.group(1).strip()
    return None


def covers(paths, path):
    return any(path == p.rstrip("/") or path.startswith(p.rstrip("/") + "/") for p in paths)


def porcelain(base):
    """{путь: (XY, sha256 содержимого)} по `git status --porcelain`; None — git не ответил."""
    try:
        r = subprocess.run(["git", "-C", os.path.dirname(base), "status", "--porcelain=v1", "-z", "--untracked-files=all"],
                           capture_output=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode:
        return None
    found, parts, n = {}, r.stdout.decode("utf-8", "replace").split("\0"), 0
    while n < len(parts):
        entry = parts[n]
        n += 1
        if len(entry) < 4:
            continue
        if entry[0] in "RC":
            n += 1                                    # следом идёт прежний путь
        try:
            with open(os.path.join(os.path.dirname(base), entry[3:]), "rb") as f:
                digest = hashlib.sha256(f.read()).hexdigest()
        except OSError:
            digest = None
        found[entry[3:]] = (entry[:2], digest)
    return found


def run_shell(base, command, timeout, env=None):
    """→ (код, вывод); код None — таймаут. Оболочка системы; потомки завершаются всегда, и после успеха; кого Job не
    держал — последней строкой вывода (OUTSIDE)."""
    try:
        r = process_containment.run_contained("cmd /c " + command if WIN else ["sh", "-c", command],
                                              timeout=timeout, cwd=os.path.dirname(base), env=env)
    except subprocess.TimeoutExpired:
        return None, ""
    except OSError as exc:
        return 127, str(exc)
    out = (r.stdout or "") + "\n" + (r.stderr or "")
    if getattr(r, "escaped", None):
        out = out.rstrip("\n") + "\n" + OUTSIDE % ", ".join(r.escaped)
    return r.returncode, out


def outside_note(out):
    """Строка OUTSIDE для итога команды: при зелёной проверке вывод никто не показывает."""
    last = out.rstrip("\n").rsplit("\n", 1)[-1]
    return [last] if last.startswith(OUTSIDE.split(":")[0]) else []


def _cut_short(guard):
    """Проверку или коммит прервали (Ctrl+C): их код мог успеть переписать state.js — вернуть запись ядра."""
    if guard.state_file:
        with contextlib.suppress(Exception):          # причину прерывания сверка не подменяет
            guard.refusal()


def guarded(guard, base, command, timeout):
    """Работа без state.lock для `run(работа)`: снимок, команда в окружении без ключей, сверка.
    → (код, вывод, отказ сверки (шаг, слова) или None)."""
    def work():
        try:
            guard.take()
        except OSError:
            return None, "", ("сверка", "git не отвечает — настройки не с чем сверить, команда не запускалась")
        try:
            code, out = run_shell(base, command, timeout, guard.env)
            return code, out, guard.refusal()
        except BaseException:
            _cut_short(guard)
            raise
    return work


def env_note(removed):
    """Красная проверка называет убранные из окружения переменные — только имена."""
    return ("из окружения проверки убраны: %s (нужную впиши в interfaces.md строкой «Переменные проверки: `ИМЯ`»)"
            % ", ".join(removed)) if removed else ""


def count_tests(text):
    """Вывод проверки (форматы — в UNCOUNTED) → (прошло, упало); формат не узнан — None."""
    text = re.sub(r"\x1b\[[0-9;]*m", "", text)
    ran = re.findall(r"^Ran (\d+) tests? in", text, re.M)
    if ran:
        tail = text[text.rfind("Ran " + ran[-1]):]
        n = lambda key: sum(int(x) for x in re.findall(key + r"=(\d+)", tail))
        failed = n("(?<!expected )failures") + n("errors")
        return int(ran[-1]) - failed - n("skipped"), failed
    cargo = re.findall(r"^test result: \w+\. (\d+) passed; (\d+) failed", text, re.M)
    if cargo:
        return sum(int(p) for p, _ in cargo), sum(int(f) for _, f in cargo)
    total = lambda pattern: sum(int(x) for x in re.findall(pattern, text, re.M))
    summary = "\n".join(re.findall(r"^(?:Tests: +.*\d+ total| +Tests +.*\(\d+\))\s*$", text, re.M))
    if summary:                                       # jest, vitest
        n = lambda word: sum(int(x) for x in re.findall(r"(\d+) " + word, summary))
        return n("passed"), n("failed")
    if re.search(r"^ +\d+ passing\b", text, re.M):    # mocha
        return total(r"^ +(\d+) passing\b"), total(r"^ +(\d+) failing\s*$")
    if re.search(r"^(?:#|ℹ) pass \d+\s*$", text, re.M):  # node --test
        return total(r"^(?:#|ℹ) pass (\d+)\s*$"), total(r"^(?:#|ℹ) (?:fail|cancelled) (\d+)\s*$")
    go = re.findall(r"^--- (PASS|FAIL): ", text, re.M)  # go test -v; подтесты входят в свой тест
    if go:
        return go.count("PASS"), go.count("FAIL")
    for line in reversed(text.splitlines()):
        if re.search(r"\b(?:passed|failed|errors?)\b", line) and re.search(r"\bin [\d.]+s", line):
            n = lambda word: sum(int(x) for x in re.findall(r"(\d+) " + word, line))
            return n("passed"), n("failed") + n("errors?")
    return None


def failed_tests(out):
    """Вывод unittest → ['FAIL: имя (модуль.Класс)', 'ERROR: …'] без повторов, в порядке вывода."""
    return list(dict.fromkeys(m.group(1) for m in re.finditer(r"^((?:FAIL|ERROR): \S.*\(.+\))\s*$", out, re.M)))


def last_line(text):
    return next((x.strip()[:200] for x in reversed(text.splitlines()) if x.strip()), "")


def _git_run(root, args, env=None, text=None):
    """git с завершением потомков: при коммите работают хуки проекта, то есть код таска."""
    try:
        return process_containment.run_contained(["git", "--literal-pathspecs", "-C", root] + list(args),
                                                 timeout=120, env=env, text=text)
    except subprocess.TimeoutExpired:
        raise OSError("git %s не уложился в 120 с" % args[0]) from None


def _git(root, *args, env=None, text=None):
    r = _git_run(root, args, env, text)
    if r.returncode:
        said = r.stderr or r.stdout      # в «fatal:» — что не так (замок index.lock убитого git назван только там)
        why = next((x[:300] for x in said.splitlines() if x.startswith("fatal:")), last_line(said))
        raise OSError(why or "git вернул код %d" % r.returncode)
    return r.stdout.strip()


def _head(root):
    """Полный SHA HEAD; коммитов ещё нет — пустая строка."""
    return _git_run(root, ["rev-parse", "--verify", "-q", "HEAD"]).stdout.strip()


def raw_diff(out):
    """`git diff-index|diff-tree -r -z` → {путь: «режим blob» после изменения}."""
    parts = out.split("\0")
    return {path: " ".join((meta.split()[1], meta.split()[3])) for meta, path in zip(parts[0::2], parts[1::2])}


def commit_paths(base, paths, message, trailers, env=None, made=None):
    """Единственное место, где ap.py коммитит: `git commit --only -- <пути>` с трейлерами → короткий SHA.
    Старый путь переименования: у дословного пути при любом сходстве, у каталога — при R100.
    Без `git add -base` и `git stash`; сбой git — OSError с его последней строкой; нечего коммитить — None.
    `env` — окружение git и хуков проекта; в `made` кладётся, что подготовлено к коммиту (для `commit_drift`)."""
    root = os.path.dirname(base)

    def git(*args):
        return _git(root, *args, env=env)
    git("add", "--", *paths)
    # `git mv old new` ставит в индекс обе половины; `--only -- new` оставил бы там `D old`: прежний путь берём из индекса
    parts = git("diff", "--cached", "--name-status", "-M", "-z").split("\0")   # без путей: с ними переименование — просто `base new`
    moved, n = [], 0
    while n < len(parts) and parts[n]:
        width = 3 if parts[n][0] in "RC" else 2
        # дословный путь берёт прежний при любом сходстве; каталог — только R100 (иначе чужое `D`, лишь похожее на новый файл)
        if (parts[n][0] == "R" and covers(paths, parts[n + 2]) and not covers(paths, parts[n + 1])
                and (parts[n] == "R100" or parts[n + 2] in paths)):
            moved.append(parts[n + 1])
        n += width
    paths = list(paths) + moved
    if _git_run(root, ["diff", "--cached", "--quiet", "--"] + paths, env).returncode == 0:
        return None                                   # после нормализации концов строк менять нечего
    parent = _head(root)
    if made is not None:
        tree = parent or _git(root, "hash-object", "-t", "tree", "--stdin", text="")
        made.update(parent=parent, paths=paths, prepared=raw_diff(git(
            "diff-index", "--cached", "-r", "-z", "--no-renames", "--no-abbrev", tree, "--", *paths)))
    try:
        git("commit", "-q", "--only", "-m", message, *["--trailer=" + t for t in trailers], "--", *paths)
    except OSError:
        if _head(root) == parent:                     # коммит есть — упал или завис хук уже после него
            raise
    if made is not None:
        made["head"] = _head(root)
    return git("rev-parse", "--short", "HEAD")


def commit_drift(base, made):
    """Коммит против подготовленного → (пути таска с другим содержимым, лишнее и пропавшее словами)."""
    root, parent, prepared = os.path.dirname(base), made["parent"], made["prepared"]
    since = [parent, "HEAD"] if parent else ["--root", "--no-commit-id", "HEAD"]
    committed = raw_diff(_git(root, "diff-tree", "-r", "-z", "--no-renames", "--no-abbrev", *since))
    count = _git(root, "rev-list", "--count", parent + "..HEAD" if parent else "HEAD")
    one = count == "1" and (not parent or _git(root, "rev-parse", "HEAD^") == parent)
    other = [] if one else ["коммитов после проверки: " + count]
    other += ["лишний файл: " + p for p in sorted(set(committed) - set(prepared))]
    other += ["пропал из коммита: " + p for p in sorted(set(prepared) - set(committed))]
    return sorted(p for p in prepared if p in committed and committed[p] != prepared[p]), other


def worktree_differs(base, paths):
    """Рабочие файлы не такие, как в HEAD. Индекс не в счёт: после хука с `git add` он отстаёт от коммита."""
    return bool(_git(os.path.dirname(base), "diff", "--name-only", "HEAD", "--", *paths))


def split_paths(value):
    return [x.strip().replace("\\", "/") for x in re.split(r"[,;]", value) if x.strip()] if isinstance(value, str) else []


def review_signals(base, files, status):
    """Сигналы обхода (skip, xfail, --no-verify, удалённые assert) по диффу таска; только печать."""
    import review_checks
    import land_check
    untracked = [f for f in files if status.get(f, ("", ""))[0].strip() == "??"]
    return review_checks.bypass_lines(land_check.diff_text(os.path.dirname(base), files, untracked))


def run_key(name):
    """Имя прогона без `--wip`: журнал мог писаться до переименования папки."""
    return str(name or "").removesuffix("--wip")


def red_check_text(head, out, removed=()):
    """Красная проверка: заголовок, убранные переменные, имена упавших тестов (до 20, T01) и хвост вывода —
    для land, stage review, finish."""
    names, lines = failed_tests(out), [head] + ([env_note(removed)] if removed else [])
    if names:
        lines += ["упавшие тесты (до 20):"] + ["  - " + n for n in names[:20]]
        if len(names) > 20:
            lines.append("  … и ещё %d" % (len(names) - 20))
    lines.append("хвост вывода (последние 15 строк):")
    return "\n".join(lines + ["  " + x.rstrip() for x in [y for y in out.splitlines() if y.strip()][-15:]])


def land_to(base, state, i, message, run, zone=None, requirements=None, allow=None, include=None, by_user=None,
            placeholder=None, verify=None, own_state=False, checked=None):
    """Посадка таска: вне зоны → полная (или целевая) проверка → сверка git → коммит зоны с трейлерами → сверка и состав
    коммита → таск в `done` (docs/adr/0039). Стоп до коммита — RunError `refused`, после — `committed`, у обоих `step`.
    `run(работа)` — долгое без state.lock; после проверки функция проходит условия второй раз: `checked` —
    (защита, команда, git status до проверки, код, вывод). `verify`, `own_state` — как у `land_guard.Guard`.
    → (итог, строки)."""
    tk = next((x for x in state.get("tickets") or [] if x["id"] == i), None)
    if tk is None:
        raise RunError("таска %s нет — сначала `ap.py tickets`" % i)
    if not isinstance(message, str) or not message.strip():
        raise RunError('land: нужен --message "T%s: что сделано"' % i)
    notes = []

    def red(step, why, hint=None, files=()):
        raise RunError("\n".join(notes + ["land %s: стоп на шаге «%s» — %s" % (i, step, why)] + (["  " + hint] if hint else [])),
                       "refused", step=step, files=files)
    if state.get("isolateTickets") or tk.get("worktree"):
        red("режим", "изолированный прогон", "прежним путём: worktree %s verify → finalize → land, затем ticket %s done" % (i, i))
    if tk.get("status") == "done":
        red("таск", "уже сдан")
    if tk.get("status") == "failed":
        red("таск", failed_ticket_refusal(i))
    by_id = {x["id"]: x for x in state.get("tickets") or []}
    waiting = [d for d in tk.get("blockedBy", []) if by_id.get(d, {}).get("status") != "done"]
    if waiting or any(b["status"] == "open" and b.get("ticket") == i for b in blocker_ledger(state)):
        red("таск", "не готовы зависимости или есть открытые блокеры", "заверши их: " + ", ".join(waiting or [i]))
    paths = split_paths(zone) or [z.replace("\\", "/") for z in tk.get("zone") or []]
    if not paths:
        red("зона", "у таска нет зоны", "дай --zone путь1,путь2")
    reqs = ", ".join(re.findall(r"[RGD]\d+[a-z]?(?:\.\d+)?", str(requirements or "")) or tk.get("requirements") or [])
    import kinds
    import land_check
    kind = kinds.of_state(state)
    repro = kind == "bug" and bool(tk.get("repro"))            # красный тест вливается без полной проверки
    targeted = None if repro else targeted_check_command(base, state, i)    # целевая строка таска вместо полной (R05)
    check = targeted or full_check_command(base, state)
    if not check and not repro:
        red("проверка", "в interfaces.md нет строки «Полная проверка: `команда`»", "впиши её и повтори")
    extra = split_paths(include)
    flying = [z for x in state.get("tickets") or [] if x["id"] != i and x.get("status") in ACTIVE_EXECUTOR
              for z in x.get("zone") or []]
    allowed = [os.path.basename(base), ".env.example"] + flying + split_paths(allow) + extra
    current = porcelain(base)
    if current is None:
        red("вне зоны", "git не отвечает")
    status = checked[2] if checked else current                # файлы, созданные самой проверкой, в счёт не идут
    outside = [p for p in status if not covers(paths, p) and not covers(allowed, p)]
    if outside:
        red("вне зоны", "изменено %s%s" % (", ".join(outside[:3]), " и ещё %d" % (len(outside) - 3) if len(outside) > 3 else ""),
            "верни файл или назови причину (--allow путь — если он не от таска; --include путь — влить в коммит)", outside)
    files = sorted(p for p in status if covers(paths, p) or p == ".env.example" or covers(extra, p))
    active = {x["id"]: x.get("zone") or [] for x in state.get("tickets") or [] if x["id"] != i and x.get("status") in ACTIVE_EXECUTOR}
    report = land_check.preflight(os.path.dirname(base), tk.get("startHead"), state.get("baseCommit") or tk.get("startHead"),
                                  paths, i, active, files)
    if report["unsupported"]:
        notes.append("land %s: предупреждение — %s" % (i, report["unsupported"]))
    bad = land_check.problems(report, i)
    if bad:
        red("пересечения", bad[0], bad[1] if len(bad) > 1 else None)
    tests = {f for f in land_check.tracked_files(os.path.dirname(base)) if kinds.is_test_path(f)} if kind == "refactor" else set()
    kind_bad = kinds.land_problems(kind, tk, files, tests, tk.get("redproof"), state.get("tickets") or [])
    quote, hits = redact_secrets(by_user.strip()) if kind == "bug" and isinstance(by_user, str) else ("", 0)
    if hits:
        notes.append(SECRET_IN_QUOTE)
    if kind_bad and (not quote or repro):                      # красный тест слово пользователя не снимает
        red("вид «%s»" % kind, kind_bad[0], kind_bad[1] if len(kind_bad) > 1 else None)
    if not repro and not checked:
        guard = Guard(base, state, own_state, verify)
        code, out, bad = run(guarded(guard, base, check, 1800))
        if bad:                                                # до любой другой команды git
            red(bad[0], bad[1], DIFF_HINT)
        return land_to(base, state, i, message, run, zone, requirements, allow, include, by_user, placeholder, verify,
                       own_state, (guard, check, status, code, out))
    if kind_bad:
        tk.setdefault("concerns", []).append("land по слову пользователя вопреки виду bug: " + quote)
        log(base, state, "land-by-user", id=i, quote=quote)
    if repro:
        guard, code, out = Guard(base, state, own_state, verify), 0, ""
    else:
        guard, code, out = checked[0], checked[3], checked[4]
    if code is None:
        red("проверка", "таймаут 1800 с", env_note(guard.removed))
    counts = (0, 0) if repro else count_tests(out)
    if code:
        tk["lastCheck"] = "\n".join(out.strip().splitlines()[-30:])[-3000:]      # хвост для `ticket NN bundle`
        save(base, state)
        head = "land %s: стоп на шаге «проверка» — красная: код %d%s" % (i, code, ", упало %d" % counts[1] if counts else "")
        raise RunError("\n".join(notes + [red_check_text(head, out, guard.removed)]), "refused", step="проверка")
    tk.pop("lastCheck", None)
    notes += outside_note(out)
    if counts is None:
        red("проверка", UNCOUNTED, "отдельно: ticket %s done --tests N/0 --commit SHA" % i)
    passed, failed = counts
    if not repro and (passed < 1 or failed):
        red("проверка", "ноль тестов" if passed < 1 else "упало %d" % failed, env_note(guard.removed))
    if checked and (checked[1] != check or any(current.get(p) != status[p] for p in files)):
        red("проверка", "файлы таска или команда проверки изменились, пока она шла", "повтори ту же команду land")
    if not files:
        red("коммит", "в зоне нечего коммитить")
    for line in review_signals(base, files, status)[:3]:
        notes.append("land %s: сигнал обхода — %s" % (i, line))
    if repro:                                     # проверки нет, а защита нужна: коммит запускает хуки проекта
        try:
            guard.take()
        except OSError:
            red("сверка", "git не отвечает")
        bad = guard.refusal()
        if bad:
            red(bad[0], bad[1], DIFF_HINT)
    made = {}
    try:
        sha = commit_paths(base, files, message.strip(), ["Shopfloor-Run: " + run_key(state.get("dir")),
                                                          "Requirements: " + reqs, "Shopfloor-Ticket: " + i], guard.env, made)
    except OSError as exc:
        bad = guard.refusal()                     # упавший хук — тоже код таска
        if bad:
            red(bad[0], bad[1], DIFF_HINT)
        red("коммит", "git отказал (%s)" % exc, "сбой машины, не кода: ticket %s fail --note \"git отказал\" и вопрос пользователю" % i)
    except BaseException:
        _cut_short(guard)
        raise
    if sha is None:
        red("коммит", "в зоне нечего коммитить")
    bad = guard.refusal()                         # сразу после коммита, до других команд git
    if targeted:                                                # полная проверка за этой посадкой — перед ревью и в finish
        lands = state.setdefault("targetedLands", [])
        if i not in lands:
            lands.append(i)
        save(base, state)                                       # коммит уже есть: отметка не должна пропасть, если дальше отказ

    def late(step, why):
        raise RunError("\n".join(notes + [
            "land %s: коммит %s сделан, но таск не сделан — шаг «%s»: %s" % (i, sha, step, why),
            "  коммит не откатывается; %s; закрыть по нему — ticket %s done --commit %s --tests N/0" % (DIFF_HINT, i, sha)]),
            "committed", step=step, commit=sha)
    if bad:
        late(*bad)
    root = os.path.dirname(base)
    try:
        content, other = commit_drift(base, made)
        if other:
            late("состав коммита", "в коммите не то, что проверено:" + "".join("\n  - " + x for x in other[:20]))
        if content:                                             # хук изменил только файлы таска — проверяем то, что вошло
            what = ", ".join(content[:5])

            def same():
                if _head(root) != made["head"] or worktree_differs(base, made["paths"]):
                    late("состав коммита", "хук изменил %s, а рабочие файлы не совпадают с коммитом" % what)
            if repro:
                notes.append("land %s: предупреждение — хук проекта изменил %s; проверки у этого таска нет, сверь дифф" % (i, what))
            else:
                same()
                code, out, bad = run(guarded(guard, base, check, 1800))
                if bad:
                    late(*bad)
                same()
                counts = None if code is None else count_tests(out)
                if code != 0 or counts is None or counts[0] < 1 or counts[1]:
                    late("проверка", red_check_text("хук изменил %s, и на том, что вошло в коммит, проверка не зелёная" % what,
                                                    out, guard.removed))
                passed, failed = counts
                notes.append("land %s: хук проекта изменил %s — проверка повторена на том, что вошло в коммит" % (i, what))
            if not worktree_differs(base, made["paths"]):       # иначе следующий таск увидит эти файлы «вне зоны»
                with contextlib.suppress(OSError):
                    _git(root, "update-index", "--add", "--remove", "--", *made["paths"], env=guard.env)
    except OSError as exc:
        late("состав коммита", "git не отвечает (%s)" % exc)
    done = {"commit": sha} if repro else {"tests": "%d/%d" % (passed, failed), "commit": sha}
    try:
        notes += ticket_to(base, state, [i], "done", placeholder=placeholder, **done)
    except RunError as exc:
        tests_arg = " --tests %s" % done["tests"] if "tests" in done else ""    # у воспроизводящего таска тестов нет
        raise RunError("land %s: коммит %s сделан, но `ticket done` отказал — после исправления: ticket %s done%s --commit %s\n%s"
                       % (i, sha, i, tests_arg, sha, exc), "committed", step="таск", commit=sha) from exc
    if repro:
        return "таск %s посажен: коммит %s (красный тест, полная проверка не гонялась), файлов %d" % (i, sha, len(files)), notes
    ahead = " · коммитов после плана: %d" % report["ahead"] if report["ahead"] else ""
    return "таск %s посажен: коммит %s, тестов %d/0, файлов %d%s" % (i, sha, passed, len(files), ahead), notes


def land_ticket(base, ident, message, timeout=10, verify=None, own_state=False, **fields):
    """`ap.py ticket NN land` для другой программы; `fields` — zone, requirements, allow, include, by_user, placeholder.
    Гоняет проверку прогона (до 30 минут) без state.lock. `verify() -> причина | None` зовётся сразу после проверки и
    после коммита; `own_state` — state.js во время проверки пишет только ядро. → [итог, предупреждения…]."""
    base = os.path.abspath(base)
    unknown = sorted(set(fields) - {"zone", "requirements", "allow", "include", "by_user", "placeholder"})
    if unknown:
        raise RunError("land_ticket: неизвестные поля: " + ", ".join(unknown))
    with opened(base, timeout) as (state, lock):
        done, notes = land_to(base, state, ident, message, lambda work: unlocked(base, state, lock, work),
                              verify=verify, own_state=own_state, **fields)
        reconcile_requirements(base, state)
    return [done] + notes


def close_landed(base, state, i, commit, run, verify=None, own_state=False):
    """Коммит таска есть, а таск открыт: пометка в коммите, проверка с той же защитой, `done` без нового коммита.
    Отказ — RunError с `step` и `commit`. → (итог, строки)."""
    tk = next((x for x in state.get("tickets") or [] if x["id"] == i), None)
    sha = None

    def red(step, why, hint=None):
        raise RunError("\n".join(["закрытие %s: стоп на шаге «%s» — %s" % (i, step, why)] + (["  " + hint] if hint else [])),
                       "refused", step=step, commit=sha)
    if tk is None:
        red("таск", "таска нет — сначала `ap.py tickets`")
    if state.get("isolateTickets") or tk.get("worktree"):
        red("режим", "изолированный прогон")
    if tk.get("status") in ("done", "failed"):
        red("таск", "уже сдан" if tk["status"] == "done" else failed_ticket_refusal(i))
    root, commit = os.path.dirname(base), str(commit)
    try:
        if not re.fullmatch(r"[0-9a-fA-F]{4,64}", commit):
            raise OSError("не SHA")
        full = _git(root, "rev-parse", "--verify", "-q", commit + "^{commit}")
        _git(root, "merge-base", "--is-ancestor", full, "HEAD")
        marks = _git(root, "log", "-1", "--format=%(trailers:key=Shopfloor-Ticket,key=Autopilot-Ticket,valueonly,separator=%x2c)|"
                     "%(trailers:key=Shopfloor-Run,key=Autopilot-Run,valueonly,separator=%x2c)", full)
        sha = _git(root, "rev-parse", "--short", full)
    except OSError:
        red("коммит", "%s не найден в истории HEAD" % commit[:64])
    tickets, _, runs = marks.partition("|")
    if (i not in [x.strip() for x in tickets.split(",")]
            or run_key(state.get("dir")) not in [x.strip() for x in runs.split(",")]):
        red("коммит", "%s — не коммит этого таска этого прогона (нет его пометки)" % sha)
    import kinds
    repro = kinds.of_state(state) == "bug" and bool(tk.get("repro"))
    targeted = None if repro else targeted_check_command(base, state, i)
    check = targeted or full_check_command(base, state)
    if not check and not repro:
        red("проверка", "в interfaces.md нет строки «Полная проверка: `команда`»", "впиши её и повтори")
    allowed = [os.path.basename(base), ".env.example"] + [z for x in state.get("tickets") or [] if x["id"] != i
                                                          and x.get("status") in ACTIVE_EXECUTOR for z in x.get("zone") or []]

    def clean():                                          # проверяется коммит: в дереве не должно быть другого
        status = porcelain(base)
        if status is None:
            red("вне зоны", "git не отвечает")
        differs = set(_git(root, "diff", "--name-only", "-z", "HEAD").split("\0"))
        dirty = sorted(p for p, (xy, _) in status.items() if (p in differs or xy == "??") and not covers(allowed, p))
        if dirty:
            red("вне зоны", "в рабочем дереве есть то, чего нет в коммите: " + ", ".join(dirty[:3]), "убери это или закоммить")
    head = _head(root)
    clean()
    guard = Guard(base, state, own_state, verify)
    if repro:
        try:
            guard.take()
        except OSError:
            red("сверка", "git не отвечает")
        code, out, bad = 0, "", guard.refusal()
    else:
        code, out, bad = run(guarded(guard, base, check, 1800))
    if bad:
        red(bad[0], bad[1], DIFF_HINT)
    if _head(root) != head:
        red("коммит", "пока шла проверка, появился новый коммит", "повтори")
    clean()
    counts = (0, 0) if repro else None if code is None else count_tests(out)
    if code != 0 or counts is None or (not repro and (counts[0] < 1 or counts[1])):
        why = "таймаут 1800 с" if code is None else "проверка не зелёная: код %d" % code
        red("проверка", red_check_text(why, out, guard.removed))
    if targeted:
        lands = state.setdefault("targetedLands", [])
        if i not in lands:
            lands.append(i)
        save(base, state)
    done = {"commit": sha} if repro else {"tests": "%d/%d" % counts, "commit": sha}
    try:
        notes = outside_note(out) + ticket_to(base, state, [i], "done", **done)
    except RunError as exc:
        raise RunError("закрытие %s: коммит %s есть, но `ticket done` отказал: %s" % (i, sha, exc), exc.code or "refused",
                       step="таск", commit=sha) from exc
    return "таск %s закрыт по коммиту %s%s" % (i, sha, "" if repro else ": тестов %d/0" % counts[0]), notes


def finish_landed(base, ident, commit, timeout=10, verify=None, own_state=False):
    """Закрывает таск по уже сделанному коммиту (сбой между ними, пользователь принял разницу). → [итог, предупреждения…]."""
    base = os.path.abspath(base)
    with opened(base, timeout) as (state, lock):
        done, notes = close_landed(base, state, ident, commit, lambda work: unlocked(base, state, lock, work),
                                   verify, own_state)
        reconcile_requirements(base, state)
    return [done] + notes


def built_note(text):
    """Текст модели для раздела о построенном: без секретов и служебных строк, не длиннее NOTE_MAX."""
    lines = redact_secrets(str(text))[0].splitlines()
    return "\n".join(x.rstrip() for x in lines if not NOT_FROM_MODEL.search(x)).strip()[:NOTE_MAX].rstrip()


def note_built(base, ident, text, timeout=10):
    """Раздел посаженного таска в interfaces.md прогона; повтор заменяет его. state.js не меняется."""
    base = os.path.abspath(base)
    if not os.path.exists(os.path.join(base, "state.js")):
        raise RunError("прогона нет", "no-run")
    try:
        with locked(base, timeout):
            state = read(base)
            tk = next((x for x in state.get("tickets") or [] if x["id"] == ident), None)
            if tk is None or tk.get("status") != "done":
                raise RunError("note_built: таск %s не посажен — запись только о сделанном таске" % ident, "refused", step="таск")
            path = os.path.join(run_dir(base, state.get("dir")), "interfaces.md")
            try:
                with open(path, encoding="utf-8-sig", newline="") as f:
                    old = f.read()
            except FileNotFoundError:
                old = ""
            eol = "\r\n" if "\r\n" in old else "\n"
            old = old.replace("\r\n", "\n")
            start, end = "<!-- built:%s -->" % ident, "<!-- /built:%s -->" % ident
            block = "\n".join([start, "### Построено: таск %s" % ident, "", built_note(text), end])
            new, found = re.subn("(?ms)^%s$.*?^%s$" % (re.escape(start), re.escape(end)), lambda m: block, old)
            if not found:
                new = "%s\n\n%s\n" % (old.rstrip("\n"), block)
            with open(path + ".tmp", "w", encoding="utf-8", newline="") as f:
                f.write(new.replace("\n", eol))
            state_io.replace_with_retry(path + ".tmp", path)
    except OSError as exc:
        raise RunError("не записано: %s" % exc, "busy") from exc


def full_check_to(base, state, who, run):
    """`stage review` и `finish`: пока в `state["targetedLands"]` есть посадки по целевой проверке, гоняет полную
    с защитой посадки (`run(работа)` — без state.lock).
    Красная, ноль тестов, таймаут, сверка — RunError `refused`, список остаётся. Зелёная — `state["tests"]`
    = итог, список очищен. Нет строки «Полная проверка» — строка «!» вместо запуска. → список строк для notes."""
    lands = state.get("targetedLands") or []
    if not lands:
        return []
    check = full_check_command(base, state)
    if not check:
        return ["! %s: в interfaces.md нет строки «Полная проверка: `команда`» — полная проверка после целевых посадок (%s) не запущена"
                % (who, ", ".join(lands))]
    guard = Guard(base, state)
    code, out, bad = run(guarded(guard, base, check, 1800))
    if bad:
        raise RunError("%s: стоп — полная проверка: %s\n  %s" % (who, bad[1], DIFF_HINT), "refused", step=bad[0])
    late = [x for x in state.get("targetedLands") or [] if x not in lands]
    if late:
        raise RunError("%s: пока шла полная проверка, посажены таски %s — повтори команду" % (who, ", ".join(late)))
    counts = None if code is None else count_tests(out)
    why = ("таймаут 1800 с" if code is None else "красная: код %d" % code if code
           else UNCOUNTED if counts is None
           else "ноль тестов" if counts[0] < 1 else "упало %d" % counts[1] if counts[1] else None)
    if why:
        head = "%s: стоп — полная проверка после целевых посадок (%s) %s" % (who, ", ".join(lands), why)
        raise RunError(red_check_text(head, out, guard.removed), "refused", step="проверка")
    state["tests"] = {"passed": counts[0], "failed": 0}
    state["targetedLands"] = []
    return ["полная проверка после целевых посадок (%s): %d тестов" % (", ".join(lands), counts[0])] + outside_note(out)


def check_run(base, timeout=10):
    """Полная проверка, которой ждут ревью и сдача (`needs-check`). Идёт до 30 минут без state.lock. → строки итога."""
    base = os.path.abspath(base)
    with opened(base, timeout) as (state, lock):
        if state.get("targetedLands") and not full_check_command(base, state):
            raise RunError("в interfaces.md нет строки «Полная проверка: `команда`» — впиши её и повтори", "refused")
        notes = full_check_to(base, state, "проверка", lambda work: unlocked(base, state, lock, work))
        reconcile_requirements(base, state)
    return notes


TREE_ACTIONS = ("prepare", "status", "verify", "finalize", "land", "release", "recover")


def worktree_to(base, state, ident, action, run, tests=None, suite=None, timeout=None):
    """Изолированный таск: рабочая копия, проверка в ней, посадка. `run(работа)` — тесты без state.lock.
    → (итог, строки-предупреждения); агентов не запускает."""
    if action not in TREE_ACTIONS:
        raise RunError("worktree: действия — " + ", ".join(TREE_ACTIONS))
    known = {t["id"]: t for t in state.get("tickets") or []}
    tk = known.get(ident)
    if not tk:
        raise RunError("worktree: неизвестный таск " + ident)
    try:
        import worktrees
    except ImportError as exc:
        raise RunError("worktree %s: %s" % (ident, exc)) from exc
    notes = []
    try:
        if action == "status":
            info = worktrees.status(os.path.dirname(base), ident)
            return "worktree %s: %s%s" % (ident, info.get("status"),
                    " · dirty" if info.get("dirty") else ""), notes
        if action == "recover":
            record = tk.get("worktree") or {}
            actual = worktrees.status(os.path.dirname(base), ident)
            if not record:
                # Crash after git worktree add but before ap.py persisted state.
                if (tk.get("status") != "pending" or actual.get("status") != "present"
                        or actual.get("dirty")):
                    raise RunError("worktree: нельзя безопасно восстановить неподтверждённую подготовку")
                head = worktrees.git(os.path.dirname(base), "rev-parse", "HEAD").stdout.strip()
                if actual.get("commit") != head:
                    raise RunError("worktree: базовый коммит расходится; ручная проверка обязательна")
                tk["worktree"] = {"status": "prepared", "baseCommit": head,
                                  "cwd": actual["cwd"]}
                log(base, state, "worktree", act="recover-prepare", ticket=ident)
                return "worktree %s: восстановлено состояние prepared" % ident, notes
            if record.get("status") == "landed":
                if not verified_commit(base, record.get("landedCommit")):
                    raise RunError("worktree: сохранённый коммит недоступен в текущей истории")
                if actual.get("status") == "missing" and tk.get("status") == "done":
                    # Crash after Git worktree remove but before the state write.
                    record["status"] = "released"
                    log(base, state, "worktree", act="recover-release", ticket=ident)
                    return "worktree %s: восстановлено состояние released" % ident, notes
                return "worktree %s: интеграция уже зарегистрирована" % ident, notes
            if record.get("status") == "released":
                return "worktree %s: уже освобождён" % ident, notes
            if record.get("status") != "prepared":
                raise RunError("worktree: неизвестный этап восстановления")
            if actual.get("status") != "present":
                raise RunError("worktree: рабочая копия пропала; проверить вручную")
            if actual.get("dirty"):
                raise RunError("worktree: незакоммиченные изменения; восстановление не изменяет их")
            if actual.get("commit") == record.get("baseCommit"):
                return "worktree %s: подготовлен, исполнитель ещё не создал коммит" % ident, notes
            recovered = worktrees.recover(os.path.dirname(base), ident, record["baseCommit"])
            if recovered["status"] == "not-landed":
                return "worktree %s: коммит исполнителя есть, ещё не интегрирован" % ident, notes
            if verified_host_required(state):
                import test_evidence
                evidence = tk.get("testEvidence")
                if record.get("sourceCommit") == recovered["sourceCommit"]:
                    if not evidence or evidence.get("status") != "verified":
                        raise RunError("worktree: отсутствует подтверждение тестов после финализации")
                    if not evidence_signature_ok(base, state, ident, evidence):
                        raise RunError("worktree: подпись результатов тестов отсутствует или неверна")
                    check = {"passed": evidence["passed"], "failed": evidence["failed"]}
                else:
                    check = test_evidence.check(os.path.dirname(base), ident, record["baseCommit"], evidence,
                                                gate_signed(base, state))
                if tests and tests_pair(tests) != check:
                    raise RunError("worktree: числа тестов не совпадают с результатом хоста")
            else:
                check = tests_pair(tests or "")
            if check["passed"] < 1 or check["failed"] != 0:
                raise RunError("worktree: подтверждение интеграции требует пройденных тестов N/0")
            record.update(status="landed", sourceCommit=recovered["sourceCommit"],
                          landedCommit=recovered["landedCommit"])
            tk["commit"] = recovered["landedCommit"][:12]
            tk["tests"] = check
            state["tests"] = check
            log(base, state, "worktree", act="recover-land", ticket=ident)
            return "worktree %s: восстановлена уже выполненная интеграция" % ident, notes
        if action == "release":
            record = tk.get("worktree") or {}
            if record.get("status") == "released":
                return "worktree %s: уже освобождён" % ident, notes
            if (record.get("status") != "landed" or tk.get("status") != "done"
                    or not verified_commit(base, record.get("landedCommit"))):
                raise RunError("worktree: освобождение требует принятого таска и интегрированного коммита")
            result = worktrees.remove(os.path.dirname(base), ident, acknowledge_loss=True)
            record["status"] = "released"
            log(base, state, "worktree", act="release", ticket=ident)
            return "worktree %s освобождён" % ident, notes
        if action == "prepare":
            if tk.get("status") != "pending":
                raise RunError("worktree: сначала переведи таск %s в pending" % ident)
            if any(known.get(dep, {}).get("status") != "done" for dep in tk.get("blockedBy", [])):
                raise RunError("worktree: зависимости таска %s не закрыты" % ident)
            if state.get("strictRouting") and not profile_ok(base, tk):
                raise RunError("worktree: сначала подтверди модель таска %s" % ident)
            if state.get("sequentialHost") and sequential_occupied(state, ident):
                raise RunError("worktree: sequential-host допускает только один подготовленный/активный таск")
            if tk.get("worktree"):
                raise RunError("worktree: для %s уже существует запись, проверь status" % ident)
            result = worktrees.create(os.path.dirname(base), ident)
            tk["worktree"] = {"status": "prepared", "baseCommit": result["baseCommit"],
                              "cwd": result["cwd"]}
            log(base, state, "worktree", act="prepare", ticket=ident)
            try:
                deps = worktrees.link_deps(os.path.dirname(base), result["cwd"])
            except Exception as exc:                  # копия зависимостей — удобство, prepare она не роняет
                deps = "skipped: %s" % type(exc).__name__
            return "worktree %s подготовлен: %s · зависимости: %s" % (ident, result["cwd"], deps), notes
        if action == "verify":
            record = tk.get("worktree") or {}
            if (record.get("status") != "prepared" or
                    tk.get("status") not in ("in-progress", "review", "repair")):
                raise RunError("worktree: тесты требуют работающую задачу и prepared checkout")
            timeout = "90" if timeout is None else timeout
            if not isinstance(timeout, str) or not re.fullmatch(r"\d{1,3}", timeout):
                raise RunError("worktree: --timeout должен быть целым числом секунд")
            import test_evidence
            require_key(base, state)
            started = time.monotonic()
            signed = gate_signed(base, state)
            result = run(lambda: test_evidence.verify(
                os.path.dirname(base), ident, record["baseCommit"], suite, int(timeout), sign=signed))
            seconds = round(time.monotonic() - started, 1)
            tk = next((x for x in state.get("tickets") or [] if x["id"] == ident), {})
            if ((tk.get("worktree") or {}).get("status") != "prepared"
                    or tk["worktree"].get("baseCommit") != record["baseCommit"]
                    or tk.get("status") not in ("in-progress", "review", "repair")):
                raise RunError("worktree: таск %s изменился, пока шли тесты — проверь status" % ident)
            tk["testEvidence"] = result
            check = {"passed": result["passed"], "failed": 0}
            tk["tests"] = check
            state["tests"] = check
            log(base, state, "worktree", act="verify", ticket=ident,
                tests=result["passed"], suite=result["suite"], journal={"seconds": seconds})
            return "worktree %s: %d/%d тестов подтверждено на хосте" % (
                ident, result["passed"], result["failed"]), notes
        if action == "finalize":
            record = tk.get("worktree") or {}
            if (record.get("status") != "prepared" or
                    tk.get("status") not in ("in-progress", "review", "repair")):
                raise RunError("worktree: для финализации требуется запущенная задача и prepared checkout")
            if verified_host_required(state):
                import test_evidence
                check = test_evidence.check(os.path.dirname(base), ident, record["baseCommit"],
                                            tk.get("testEvidence"), gate_signed(base, state))
                if tests and tests_pair(tests) != check:
                    raise RunError("worktree: указанные тесты не совпадают с проверенными на хосте")
            else:
                check = tests_pair(tests or "")
            if check["passed"] < 1 or check["failed"] != 0:
                raise RunError("worktree: сначала независимо проверь тесты N/0")
            result = worktrees.finalize(os.path.dirname(base), ident, record["baseCommit"],
                                        tk.get("zone") or [], check["passed"], check["failed"])
            record["sourceCommit"] = result["sourceCommit"]
            tk["tests"] = check
            state["tests"] = check
            log(base, state, "worktree", act="finalize", ticket=ident)
            return "worktree %s: подготовлен проверенный коммит %s" % (
                ident, result["sourceCommit"][:12]), notes
        record = tk.get("worktree") or {}
        if record.get("status") != "prepared" or tk.get("status") not in ("in-progress", "review", "repair"):
            raise RunError("worktree: %s не запущен в подготовленной рабочей копии" % ident)
        if verified_host_required(state):
            import test_evidence
            evidence = tk.get("testEvidence")
            if record.get("sourceCommit"):
                # Host finalize consumed and committed the exact verified edit.
                if not evidence or evidence.get("status") != "verified":
                    raise RunError("worktree: нет подтверждения тестов на хосте")
                if not evidence_signature_ok(base, state, ident, evidence):
                    raise RunError("worktree: подпись результатов тестов отсутствует или неверна")
                if worktrees.source_commit(os.path.dirname(base), ident, record["baseCommit"]) != record["sourceCommit"]:
                    raise RunError("worktree: коммит изменился после финализации")
                check = {"passed": evidence["passed"], "failed": evidence["failed"]}
            else:
                check = test_evidence.check(os.path.dirname(base), ident, record["baseCommit"], evidence,
                                            gate_signed(base, state))
            if tests and tests_pair(tests) != check:
                raise RunError("worktree: указанные тесты не совпадают с проверенными на хосте")
            source = "host"
        else:
            check = tests_pair(tests or "")
            # "host" only if the receipt is bound to the current HEAD and fingerprint.
            import test_evidence
            try:
                observed = test_evidence.check(os.path.dirname(base), ident, record["baseCommit"],
                                               tk.get("testEvidence"))
            except test_evidence.EvidenceError:
                observed = None
            source = "host" if observed == check else "claimed"
        if check["passed"] < 1 or check["failed"] != 0:
            raise RunError("worktree: для интеграции нужны пройденные тесты N/0")
        result = worktrees.land(os.path.dirname(base), ident, record["baseCommit"], tk.get("zone") or [],
                                active_zones={x["id"]: x.get("zone") or [] for x in known.values()
                                              if x["id"] != ident and x.get("status") in ACTIVE_EXECUTOR})
        tk["testsSource"] = source
        if source == "claimed":
            note = "тесты тикета %s не перепроверены хостом" % ident
            assumptions = state.setdefault("debt", {}).setdefault("assumptions", [])
            if note not in assumptions:
                assumptions.append(note)
            notes.append("предупреждение: " + note + " (числа заявлены оркестратором)")
        record.update(status="landed", sourceCommit=result["sourceCommit"],
                      landedCommit=result["landedCommit"])
        tk["commit"] = result["landedCommit"][:12]
        tk["tests"] = check
        state["tests"] = check
        log(base, state, "worktree", act="land", ticket=ident)
        return "worktree %s интегрирован: %s" % (ident, tk["commit"]), notes
    except (worktrees.WorktreeError, OSError, ImportError, ValueError) as exc:
        raise RunError("worktree %s: %s" % (ident, exc)) from exc


def move_tree(base, ident, action, timeout=10, tests=None, suite=None, seconds=None):
    """`ap.py worktree NN …` для другой программы; `seconds` — предел тестов у verify. → [итог, предупреждения…]."""
    base = os.path.abspath(base)
    seconds = None if seconds is None else str(seconds)
    if action == "status":                            # только чтение: ожидание не закрываем, state.js не пишем
        state = read(base)
        if not state:
            raise RunError("прогона нет", "no-run")
        return [worktree_to(base, state, ident, action, None)[0]]
    with opened(base, timeout) as (state, lock):
        done, notes = worktree_to(base, state, ident, action, lambda work: unlocked(base, state, lock, work),
                                  tests, suite, seconds)
        reconcile_requirements(base, state)
    return [done] + notes
