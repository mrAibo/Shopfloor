#!/usr/bin/env python3
"""Посадка таска: проверка, коммит зоны, `done` — те же правила для `ap.py ticket NN land` и для другой программы.

`land_ticket` — действие целиком (docs/autopilot/core-api.md), `land_to` — то же внутри команды. Здесь же запуск команд
из interfaces.md, подсчёт тестов и единственный коммит (`commit_paths`). Без печати и выхода, отказ — RunError.
"""

import hashlib
import os
import re
import subprocess

from run_core import RunError, log, opened, redact_secrets, run_dir, save, ticket_files, unlocked
from run_moves import (
    ACTIVE_EXECUTOR, SECRET_IN_QUOTE, blocker_ledger, failed_ticket_refusal, reconcile_requirements, ticket_to)

WIN = os.name == "nt"
UNCOUNTED = ("не смог посчитать тесты: вывод не unittest, pytest, cargo, jest, vitest, mocha, "
             "node --test или go test -v (для go флаг -v обязателен)")


def interfaces_text(base, state):
    try:
        with open(os.path.join(base, state.get("dir") or "", "interfaces.md"), encoding="utf-8-sig") as f:
            return f.read()
    except OSError:
        return ""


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


def run_shell(base, command, timeout):
    """→ (код, вывод); код None — таймаут (потомки убиты). Оболочка системы."""
    import process_containment
    try:
        r = process_containment.run_contained("cmd /c " + command if WIN else ["sh", "-c", command],
                                              timeout=timeout, cwd=os.path.dirname(base))
    except subprocess.TimeoutExpired:
        return None, ""
    except OSError as exc:
        return 127, str(exc)
    return r.returncode, (r.stdout or "") + "\n" + (r.stderr or "")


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


def commit_paths(base, paths, message, trailers):
    """Единственное место, где ap.py коммитит: `git commit --only -- <пути>` с трейлерами → короткий SHA.
    Старый путь переименования: у дословного пути при любом сходстве, у каталога — при R100.
    Без `git add -base` и `git stash`; сбой git — OSError с его последней строкой; нечего коммитить — None."""
    def git(*args):
        r = subprocess.run(["git", "--literal-pathspecs", "-C", os.path.dirname(base)] + list(args), capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=120)
        if r.returncode:
            raise OSError(last_line(r.stderr or r.stdout) or "git вернул код %d" % r.returncode)
        return r.stdout.strip()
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
    if subprocess.run(["git", "--literal-pathspecs", "-C", os.path.dirname(base), "diff", "--cached", "--quiet", "--"] + paths,
                      capture_output=True).returncode == 0:
        return None                                   # после нормализации концов строк менять нечего
    git("commit", "-q", "--only", "-m", message, *["--trailer=" + t for t in trailers], "--", *paths)
    return git("rev-parse", "--short", "HEAD")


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


def red_check_text(head, out):
    """Красная проверка: заголовок, имена упавших тестов (до 20, T01) и хвост вывода — для land, stage review, finish."""
    names, lines = failed_tests(out), [head]
    if names:
        lines += ["упавшие тесты (до 20):"] + ["  - " + n for n in names[:20]]
        if len(names) > 20:
            lines.append("  … и ещё %d" % (len(names) - 20))
    lines.append("хвост вывода (последние 15 строк):")
    return "\n".join(lines + ["  " + x.rstrip() for x in [y for y in out.splitlines() if y.strip()][-15:]])


def land_to(base, state, i, message, run, zone=None, requirements=None, allow=None, include=None, by_user=None,
            placeholder=None, checked=None):
    """Посадка таска: вне зоны → полная (или целевая) проверка → коммит зоны с трейлерами → таск в `done`.
    Красный шаг — RunError `refused`, коммита нет. `run(команда)` — проверка без state.lock → (код, вывод); после неё
    функция проходит условия второй раз: `checked` — (команда, git status до проверки, её итог). → (итог, строки)."""
    tk = next((x for x in state.get("tickets") or [] if x["id"] == i), None)
    if tk is None:
        raise RunError("таска %s нет — сначала `ap.py tickets`" % i)
    if not isinstance(message, str) or not message.strip():
        raise RunError('land: нужен --message "T%s: что сделано"' % i)
    notes = []

    def red(step, why, hint=None):
        raise RunError("\n".join(notes + ["land %s: стоп на шаге «%s» — %s" % (i, step, why)] + (["  " + hint] if hint else [])),
                       "refused")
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
    allowed = [".autopilot", ".env.example"] + flying + split_paths(allow) + extra
    current = porcelain(base)
    if current is None:
        red("вне зоны", "git не отвечает")
    status = checked[1] if checked else current                # файлы, созданные самой проверкой, в счёт не идут
    outside = [p for p in status if not covers(paths, p) and not covers(allowed, p)]
    if outside:
        red("вне зоны", "изменено %s%s" % (", ".join(outside[:3]), " и ещё %d" % (len(outside) - 3) if len(outside) > 3 else ""),
            "верни файл или назови причину (--allow путь — если он не от таска; --include путь — влить в коммит)")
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
        return land_to(base, state, i, message, run, zone, requirements, allow, include, by_user, placeholder,
                       (check, status, run(check)))
    if kind_bad:
        tk.setdefault("concerns", []).append("land по слову пользователя вопреки виду bug: " + quote)
        log(base, state, "land-by-user", id=i, quote=quote)
    code, out = (0, "") if repro else checked[2]
    if code is None:
        red("проверка", "таймаут 1800 с")
    counts = (0, 0) if repro else count_tests(out)
    if code:
        tk["lastCheck"] = "\n".join(out.strip().splitlines()[-30:])[-3000:]      # хвост для `ticket NN bundle`
        save(base, state)
        head = "land %s: стоп на шаге «проверка» — красная: код %d%s" % (i, code, ", упало %d" % counts[1] if counts else "")
        raise RunError("\n".join(notes + [red_check_text(head, out)]), "refused")
    tk.pop("lastCheck", None)
    if counts is None:
        red("проверка", UNCOUNTED, "отдельно: ticket %s done --tests N/0 --commit SHA" % i)
    passed, failed = counts
    if not repro and (passed < 1 or failed):
        red("проверка", "ноль тестов" if passed < 1 else "упало %d" % failed)
    if checked and (checked[0] != check or any(current.get(p) != status[p] for p in files)):
        red("проверка", "файлы таска или команда проверки изменились, пока она шла", "повтори ту же команду land")
    if not files:
        red("коммит", "в зоне нечего коммитить")
    for line in review_signals(base, files, status)[:3]:
        notes.append("land %s: сигнал обхода — %s" % (i, line))
    try:
        sha = commit_paths(base, files, message.strip(), ["Autopilot-Run: " + run_key(state.get("dir")),
                                                          "Requirements: " + reqs, "Autopilot-Ticket: " + i])
    except OSError as exc:
        red("коммит", "git отказал (%s)" % exc, "сбой машины, не кода: ticket %s fail --note \"git отказал\" и вопрос пользователю" % i)
    if sha is None:
        red("коммит", "в зоне нечего коммитить")
    if targeted:                                                # полная проверка за этой посадкой — перед ревью и в finish
        lands = state.setdefault("targetedLands", [])
        if i not in lands:
            lands.append(i)
        save(base, state)                                       # коммит уже есть: отметка не должна пропасть, если `ticket done` откажет
    done = {"commit": sha} if repro else {"tests": "%d/%d" % (passed, failed), "commit": sha}
    try:
        notes += ticket_to(base, state, [i], "done", placeholder=placeholder, **done)
    except RunError as exc:
        tests_arg = " --tests %s" % done["tests"] if "tests" in done else ""    # у воспроизводящего таска тестов нет
        raise RunError("land %s: коммит %s сделан, но `ticket done` отказал — после исправления: ticket %s done%s --commit %s\n%s"
                       % (i, sha, i, tests_arg, sha, exc), "committed") from exc
    if repro:
        return "таск %s посажен: коммит %s (красный тест, полная проверка не гонялась), файлов %d" % (i, sha, len(files)), notes
    ahead = " · коммитов после плана: %d" % report["ahead"] if report["ahead"] else ""
    return "таск %s посажен: коммит %s, тестов %d/0, файлов %d%s" % (i, sha, passed, len(files), ahead), notes


def land_ticket(base, ident, message, timeout=10, **fields):
    """`ap.py ticket NN land` для другой программы; `fields` — zone, requirements, allow, include, by_user, placeholder.
    Гоняет проверку прогона (до 30 минут) без state.lock. → [итог, предупреждения…]."""
    base = os.path.abspath(base)
    unknown = sorted(set(fields) - {"zone", "requirements", "allow", "include", "by_user", "placeholder"})
    if unknown:
        raise RunError("land_ticket: неизвестные поля: " + ", ".join(unknown))
    with opened(base, timeout) as (state, lock):
        done, notes = land_to(base, state, ident, message,
                              lambda check: unlocked(base, state, lock, lambda: run_shell(base, check, 1800)), **fields)
        reconcile_requirements(base, state)
    return [done] + notes
