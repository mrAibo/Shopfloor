"""Окно планирования и первая проверка: настоящие ap.py, ядро, git и сервер; поддельная программа claude.

Запуск:  python -m unittest discover -s tests -p test_ide_plan.py
"""
import json
import os
import re
import shutil
import tempfile
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import ide_fakes
import test_ide_engine as lab
import test_ide_web as window

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ide"))
import executors  # noqa: E402
import firstrun  # noqa: E402
import home  # noqa: E402
import manifest_guard  # noqa: E402
import permits  # noqa: E402
import plan  # noqa: E402
import review  # noqa: E402
import rights  # noqa: E402
import run_core  # noqa: E402
import run_moves  # noqa: E402
import serve  # noqa: E402
import views  # noqa: E402
import web  # noqa: E402

BAIT = "ghp_" + "Zz9Yy8Xx7W" * 4
TASK = "Сделай список дел: добавить дело и показать список. Экспорт в PDF пока не трогай"

# Подделка планировщика: ходы по порядку запусков; `ap` — сначала хук (как Claude Code), прошёл — настоящая команда.
FAKE = ide_fakes.FAKE_CLAUDE
for _old, _new in ((
    'ticket = re.match(', '''rows = [json.loads(x) for x in (HERE / "calls.jsonl").read_text(encoding="utf-8").splitlines()]
if "turns" in PLAN and not prompt.startswith("Таск "):
    steps = PLAN["turns"][min(sum("prompt" in r and not r["prompt"].startswith("Таск ") for r in rows) - 1, len(PLAN["turns"]) - 1)]


def there(path):
    """RUN/ — папка прогона."""
    return str(next(Path(".shopfloor").glob("*--wip")) / path[4:]) if path.startswith("RUN/") else path


ticket = re.match('''), (
    '    if kind == "write":\n        path = Path(value[0])', '    if kind == "write":\n        path = Path(there(value[0]))'), (
    '    elif kind == "say":', '''    elif kind == "ap":
        event = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": "python .shopfloor/ap.py " + value},
                 "cwd": os.getcwd()}
        done = subprocess.run([hook["command"], *hook["args"]], input=json.dumps(event).encode(), capture_output=True)
        verdict = json.loads(done.stdout)["hookSpecificOutput"]["permissionDecision"] if done.stdout.strip() else None
        out = None
        if verdict is None:
            import shlex
            real = subprocess.run([sys.executable, "-B", ".shopfloor/ap.py", *shlex.split(value)], capture_output=True)
            out = (real.stdout + real.stderr).decode("utf-8", "replace")
        log(ap=value, verdict=verdict, out=out)
    elif kind == "say":''')):
    assert FAKE.count(_old) == 1, _old
    FAKE = FAKE.replace(_old, _new)

MANIFEST = ("# Манифест\n\n| ID | Из брифа (дословно) | Статус | Основание | Где |\n|---|---|---|---|---|\n"
            "| R01 | «добавить дело и показать список» | in-spec | — | spec §1 |\n"
            "| R02 | «Экспорт в PDF» | %s | %s | — |\n")
SPEC = "# Спецификация\n\n## §1. Часть 1\n\n%s\n"
QUESTION = {"question": "Где хранить дела?", "header": "Хранение", "multiSelect": False,
            "options": [{"label": "JSON", "description": "видно глазами"}, {"label": "SQLite", "description": "быстрее"}]}
FOUR = [QUESTION,
        {"question": "Какие поля у дела?", "header": "Поля", "multiSelect": True,
         "options": [{"label": "Срок"}, {"label": "Приоритет"}, {"label": "Метки"}]},
        {"question": "Как запускать?", "header": "Запуск", "multiSelect": False,
         "options": [{"label": "Команда"}, {"label": "Окно"}]},
        {"question": "На каком языке подписи?", "header": "Язык", "multiSelect": False,
         "options": [{"label": "Русский"}, {"label": "Английский"}]}]


def end(text="Готово", **more):
    return {"result": dict({"result": text}, **more)}


def ask_user(*questions):
    return {"ask": ["AskUserQuestion", {"questions": list(questions)}]}


def wait(kind, note="жду"):
    return {"ap": 'ask %s --note "%s" --no-serve' % (kind, note)}


def write_spec(text="дела лежат в JSON", status="deferred", why="«Экспорт в PDF пока не трогай»"):
    return [{"write": ["RUN/manifest.md", MANIFEST % (status, why)]}, {"write": ["RUN/spec.md", SPEC % text]},
            {"ap": "stage spec --no-serve"}, {"ap": "coverage found=0 fixed=0 deferred=0 --no-serve"}]


def write_plan(title="Таск 1"):
    return [{"write": ["RUN/interfaces.md", "# Интерфейсы\n\n%s\n" % lab.FULL]},
            {"write": ["RUN/tickets/01-t.md", lab.ticket_text(1, 0).replace("Таск 1", title)]},
            {"ap": "stage plan --no-serve"}, {"ap": "tickets --no-serve"}, {"ap": "check-plan --no-serve"}]


# правка проверенного плана сбрасывает G1 и G2: планировщик повторяет сверку и отметку спецификации
REDONE = [{"ap": "coverage found=0 fixed=0 deferred=0 --no-serve"}, {"ap": "stage spec done --no-serve"}]
BRIEF_FILE = {"write": ["RUN/2026-01-01-brief.md", TASK + "\n"]}
SPEC_TURN = [BRIEF_FILE, *write_spec(), wait("spec"), end("Спецификация готова")]
PLAN_TURN = [*write_plan(), wait("plan"), end("План готов")]


class Case(unittest.TestCase):
    """Пустой проект под git и окно: человек отвечает на карточки по правилам {часть вопроса: ответ или список}."""

    RULES = {"Разрешить планирование": "Claude Sonnet, планирование, 10 запусков", "Продолжить ": "продолжить",
             "Спецификация готова": plan.APPROVE["spec"], "План готов": plan.APPROVE["plan"]}

    def setUp(self):
        self.top = ide_fakes.isolate(self)
        ide_fakes.no_review(self)
        if lab.SH:
            os.environ["PATH"] += os.pathsep + os.path.dirname(lab.SH)
        self.gitconfig = self.top / "home" / ".gitconfig"
        self.gitconfig.write_text("[user]\n\tname = t\n\temail = t@e\n[init]\n\tdefaultBranch = main\n[core]\n"
                                  "\tautocrlf = false\n", encoding="utf-8")
        self.project = self.top / "My проект"
        self.project.mkdir()
        lab.git(self.project, "init", "-q")
        (self.project / "check.py").write_text(lab.CHECK, encoding="utf-8")
        (self.project / "AGENTS.md").write_text("памятка\n", encoding="utf-8")
        lab.git(self.project, "add", "-A")
        lab.git(self.project, "commit", "-qm", "начало")
        self.base = self.project / ".shopfloor"
        with mock.patch.object(ide_fakes, "FAKE_CLAUDE", FAKE):
            self.claude = ide_fakes.FakeClaude(self.top / "bin")
        self.rules = dict(self.RULES)
        self.open_window()

    def open_window(self):
        """Новое окно: программу IDE запустили заново."""
        self.hub, self.seen, self.answered = web.Hub(), [], []
        self.app = serve.App(str(self.project), self.hub, find=self.claude.find)
        self.addCleanup(self.app.shutdown, 5)

    def turns(self, *turns, **more):
        self.claude.scenario(turns=list(turns), **more)

    def cards(self, part=""):
        return [e["data"] for e in self.hub.since(0) if e["kind"] == "card" and part in e["data"]["question"]]

    def person(self, card):
        def pick(text, default=None):
            value = next((v for part, v in self.rules.items() if part in text), default)
            if isinstance(value, list):
                value = value.pop(0) if value else None
            return value() if callable(value) else value
        if card.get("type") == "form" and "Новые пределы" not in self.rules:       # одна карточка на все пределы
            typed = {field["name"]: pick(field["label"], "") for field in card["options"]}
            return None if None in typed.values() else json.dumps(typed)
        return pick(card["question"])

    def work(self, name="plan", timeout=120, **data):
        """Нажать кнопку и отвечать, пока движок не кончит или не встанет на вопросе без правила → итог или вопрос."""
        self.assertEqual(self.app.action(name, data), {"ok": True})
        return self.go(timeout)

    def go(self, timeout=120):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if not self.app.running:
                return self.app.last
            for card in self.cards():
                if card["card"] in self.hub.cards and card["card"] not in self.answered:
                    value = self.person(card)
                    if value is None:
                        time.sleep(0.2)                       # соседние карточки того же вызова уже открыты
                        return card["question"]
                    self.answered.append(card["card"])
                    self.assertTrue(self.hub.answer(card["card"], value), (card["question"], value))
            time.sleep(0.02)
        self.fail(self.output())

    def begin(self, *turns, task=TASK, model="sonnet"):
        if turns:
            self.turns(*turns)
        return self.work(task=task, model=model)

    def done(self, last):
        self.assertEqual(last, {"code": 0, "reason": ""}, self.output())

    def output(self):
        return "\n".join(str(e["data"].get("text") or e["data"]) for e in self.hub.since(0))

    def prompts(self):
        return [r["prompt"] for r in self.claude.calls("prompt")]

    def resumed(self):
        return [r["args"][r["args"].index("--resume") + 1] if "--resume" in r["args"] else None
                for r in self.claude.sessions()]

    def state(self):
        return run_core.read(str(self.base))

    def run_folder(self):
        return self.base / self.state()["dir"]

    def record(self):
        return plan.record(self.project)

    def killed(self):
        """IDE сняли посреди карточки: на диске ровно то, что записано сейчас. Прежний поток дальше не пишет."""
        folder = home.folder(str(self.project))
        kept = {p: self.top / ("kept" + p.name[-4:]) for p in (home.side(str(self.project)), folder)}
        for source, copy in kept.items():
            shutil.rmtree(copy, True)
            shutil.copytree(source, copy, ignore=shutil.ignore_patterns("state.lock"))
        project = self.top / "kept project"
        shutil.rmtree(project, True)
        shutil.copytree(self.base, project, symlinks=True)          # index.html на Linux и macOS — ссылка
        room = Path(self.record()["room"])
        self.app.shutdown(20)
        self.assertFalse(self.app.running)
        for source, copy in kept.items():
            shutil.rmtree(source, onerror=lab._writable)
            shutil.copytree(copy, source)
        shutil.rmtree(self.base, onerror=lab._writable)
        shutil.copytree(project, self.base, symlinks=True)
        self.calls_before = len(self.claude.sessions())
        self.open_window()
        return room


class Way(Case):
    def test_from_the_task_to_an_approved_plan_and_its_build(self):
        self.turns([ask_user(*FOUR), wait("briefing"), end("1. Нужен ли поиск?\n2. А цвет?")],
                   [ask_user(QUESTION), *SPEC_TURN], PLAN_TURN)
        answers = {"Где хранить": ["JSON", "SQLite"], "Какие поля": "Срок, Метки", "Как запускать": "Команда",
                   "На каком языке": "Русский, но  «даты» как в Европе"}
        self.rules.update(answers, **{"Планировщик ждёт ответа — вопросы по задаче": "поиск не нужен; цвет любой"})
        self.done(self.begin())
        # ответы ушли дословно, тем же словарём, какой ждёт Claude Code
        asked = [r["reply"]["updatedInput"]["answers"] for r in self.claude.calls("asked")]
        self.assertEqual(asked, [{"Где хранить дела?": "JSON", "Какие поля у дела?": "Срок, Метки", "Как запускать?": "Команда",
                                  "На каком языке подписи?": "Русский, но  «даты» как в Европе"}, {"Где хранить дела?": "SQLite"}])
        first, briefing, spec = self.prompts()
        self.assertTrue(first.startswith("/shopfloor-ide manual\n"))
        self.assertIn("\n<<<\n%s\n>>>" % TASK, first)
        self.assertIn("поиск не нужен; цвет любой", briefing)
        self.assertIn("утвердил спецификацию", spec)
        self.assertEqual(self.resumed(), [None, "fake-session-1", "fake-session-1"])
        self.assertEqual([(r["ap"], r["verdict"]) for r in self.claude.calls("ap") if r["verdict"]], [])
        self.assertEqual({r["args"][r["args"].index("--model") + 1] for r in self.claude.sessions()}, {"sonnet"})
        self.assertIn("Нужен ли поиск?", "\n".join(self.cards("вопросы по задаче")[0]["context"]))
        # план утверждён и закоммичен, прогон чистый, сессия закрыта
        state = self.state()
        self.assertTrue(plan.approved(self.project))
        self.assertEqual((state["mode"], state["waiting"], self.record()), ("manual", None, None))
        self.assertEqual([w["kind"] for w in state["waits"]], ["briefing", "spec", "plan"])
        log = lab.git(self.project, "log", "-1", "--format=%s|%(trailers:key=Shopfloor-Run,valueonly)")
        self.assertEqual(log.strip(), "Shopfloor: план сборки|" + state["dir"].replace("--wip", ""))
        self.assertEqual(lab.git(self.project, "rev-parse", state["baseCommit"]), lab.git(self.project, "rev-parse", "HEAD"))
        self.assertEqual(lab.git(self.project, "status", "--porcelain", "--", ":!.shopfloor"), "")
        self.assertEqual([t["status"] for t in state["tickets"]], ["pending"])
        self.assertEqual(self.app.state()["phase"], "build")
        doctor = subprocess.run([sys.executable, "-B", ".shopfloor/ap.py", "doctor"], cwd=self.project, capture_output=True,
                                env=dict(os.environ, PYTHONUTF8="1", SHOPFLOOR_NO_UPDATE_CHECK="1"))
        self.assertEqual(doctor.returncode, 0, (doctor.stdout + doctor.stderr).decode("utf-8", "replace"))
        # разрешение на план таск не запускает; утверждённый план второй раз не спрашивается
        self.claude.scenario(tickets={"01": [lab.work(1)]})
        self.open_window()
        self.assertIn("Согласен", self.work("build"))
        self.assertEqual((self.cards("План готов"), self.claude.sessions()), ([], []))
        self.rules.update(lab.Human.DEFAULT)
        self.done(self.go())
        self.assertEqual([t["status"] for t in self.state()["tickets"]], ["done"])

    def test_the_pieces_of_the_skill_named_in_the_rules_hold_what_they_promise(self):
        def text(found):
            path, offset, limit = re.match(r"`(.+)` \(Read: offset (\d+), limit (\d+)\)$", found).groups()
            lines = Path(rights.SKILL, path).read_text(encoding="utf-8").splitlines()
            return "\n".join(lines[int(offset) - 1:int(offset) - 1 + int(limit)])
        finish = review._finish_parts()
        for found, first, inside, outside in (
                (plan.part("3-spec", "## Gate G2", "## Showing it"), "## Gate G2", "Открой только названные файлы", "## Showing"),
                (plan.part("4-plan", "## The ticket file", "## Gate G3"), "## The ticket", "Полная проверка", "## Gate G3"),
                (finish["report"], "## 2.", "# <Название проекта> — что осталось", "## 5."),
                (finish["memory"], "## Moment 3", "", "## Moment 4"), (finish["adr"], "## Moment 4", "", "## On resume"),
                (finish["skeleton"], "## Which file", "shopfloor:start", "# Phase 0"),
                (plan.part("8-final", "**Then compare", "**Not confirmed"), "**Then compare", "**drift**", "**Not confirmed"),
                (plan.part("6-review", "## Point review", "## The whole-branch"), "## Point", "## What blocks", "## The whole"),
                (plan.part("6-review", "## What blocks"), "## What blocks", "## The whole-branch", "## Point")):
            with self.subTest(found):
                self.assertTrue(text(found).startswith(first))
                self.assertIn(inside, text(found))
                self.assertNotIn(outside, text(found))
        with self.assertRaises(ValueError):
            plan.part("4-plan", "## Нет такого")

    def test_the_four_questions_are_on_the_screen_together(self):
        self.assertIn("Где хранить", self.begin([ask_user(*FOUR), end()]))
        self.assertEqual([(c["question"], c["type"], c["multi"], c["header"]) for c in self.cards()[-4:]],
                         [(q["question"], "choose", q["multiSelect"], q["header"]) for q in FOUR])
        self.assertEqual(self.cards("Где хранить")[0]["options"], QUESTION["options"])

    def test_a_remark_goes_to_the_same_session_and_the_card_comes_again(self):
        self.turns(SPEC_TURN, [*write_spec("дела лежат в SQLite"), wait("spec"), end()], PLAN_TURN,
                   [*write_plan("Список дел"), *REDONE, wait("plan"), end()])
        self.rules.update({"Спецификация готова": ["лучше SQLite, JSON медленный", plan.APPROVE["spec"]],
                           "План готов": ["назови таск понятнее", plan.APPROVE["plan"]]})
        self.done(self.begin())
        _, spec, _, tickets = self.prompts()
        self.assertIn("вернул спецификацию с замечанием:\nлучше SQLite, JSON медленный", spec)
        self.assertIn("вернул план с замечанием:\nназови таск понятнее", tickets)
        self.assertEqual(self.resumed(), [None] + ["fake-session-1"] * 3)
        texts = [next(d["text"] for d in c["docs"] if d["title"] == "spec.md") for c in self.cards("Спецификация готова")]
        self.assertEqual(["SQLite" in t for t in texts], [False, True])
        self.assertIn("Список дел", json.dumps(self.cards("План готов")[-1]["docs"], ensure_ascii=False))
        self.assertEqual([r["out"] for r in self.claude.calls("ap") if "ask" in r["ap"] and r["verdict"]], [])

    def test_a_plan_changed_after_a_remark_is_not_approved_until_the_checks_are_redone(self):
        """Правка плана сбрасывает G1 и G2: с такими сборку не сдать, и кнопки утверждения нет."""
        self.turns(SPEC_TURN, PLAN_TURN, [*write_plan("Другое имя"), wait("plan"), end()],
                   [*REDONE, wait("plan"), end()])
        self.rules.update({"План готов": ["назови таск иначе", plan.APPROVE["plan"]],
                           "План не сходится": "повтори проверки"})
        self.done(self.begin())
        self.assertEqual([c["options"] for c in self.cards("План не сходится")], [[]])
        self.assertIn("stage spec done", self.prompts()[-2])                    # замечание — с тем, что повторить
        self.assertIn("G1, G2", self.prompts()[-1])
        self.assertEqual([self.state()["gates"][g]["ok"] for g in ("G1", "G2", "G3")], [True] * 3)

    def test_a_plan_without_a_brief_is_not_approved(self):
        """Без брифа приёмке не с чем сверять: отказ нужен до оплаченной сборки, а не после неё."""
        blank = {"write": [BRIEF_FILE["write"][0], " \n"]}
        self.turns([*write_spec(), wait("spec"), end()], PLAN_TURN, [blank, wait("plan"), end()],
                   [BRIEF_FILE, wait("plan"), end()])
        self.rules["План не сходится"] = "запиши задачу в бриф"
        self.done(self.begin())
        self.assertEqual([c["options"] for c in self.cards("План не сходится")], [[], []])
        self.assertEqual([("*-brief.md" in p) for p in self.prompts()[-2:]], [True, True])
        self.assertTrue(plan.approved(self.project))

    def test_the_card_lists_deferred_and_dropped_rows_with_the_reason(self):
        self.turns(SPEC_TURN, PLAN_TURN)
        self.rules.pop("План готов")
        self.assertIn("План готов", self.begin())
        for part in ("Спецификация готова", "План готов"):
            text = "\n".join(d["title"] + "\n" + d["text"] for d in self.cards(part)[0]["docs"])
            self.assertEqual([d["title"] for d in self.cards(part)[0]["docs"] if d["open"]],
                             ["Отложенные и снятые требования: 1"])
            self.assertIn("требования: 1\nR02 — отложено: «Экспорт в PDF»\n  Основание: «Экспорт в PDF пока не трогай»", text)
        docs = {d["title"]: d["text"] for d in self.cards("План готов")[0]["docs"]}
        self.assertIn("check.py", docs["Команды проверки"])
        self.assertIn("Критерии приёмки", docs["tickets/01-t.md"])
        self.assertIn("§1. Часть 1", docs["spec.md"])
        self.assertFalse(plan.approved(self.project))

    def test_the_session_gets_the_skill_of_this_ide_and_not_an_installed_one(self):
        for folder in (self.top / "home" / ".claude", self.project / ".claude"):
            path = folder / "skills" / "shopfloor" / "SKILL.md"
            path.parent.mkdir(parents=True)
            path.write_text("---\nname: shopfloor\n---\nЧУЖОЙ\n", encoding="utf-8")
        lab.git(self.project, "add", "-A")
        lab.git(self.project, "commit", "-qm", "свой навык")
        self.rules.pop("Спецификация готова")
        self.begin(SPEC_TURN)
        session, = self.claude.sessions()
        folder = Path(session["args"][session["args"].index("--add-dir") + 1])
        copy = folder / ".claude" / "skills" / plan.SKILL
        text = (copy / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("\nname: %s\n" % plan.SKILL, text)
        self.assertEqual(text.replace(plan.SKILL, "shopfloor", 1),
                         (ROOT / "skills" / "shopfloor" / "SKILL.md").read_text(encoding="utf-8"))
        self.assertTrue((copy / "phases" / "3-spec.md").is_file())
        self.assertIn("--setting-sources project", " ".join(session["args"]))
        self.assertFalse(folder.is_relative_to(self.project) or folder.is_relative_to(self.top / "shopfloor"))
        scene, = self.claude.calls("scene")
        self.assertEqual((scene["scene"]["role"], scene["scene"]["words"], scene["scene"]["opus"]), ("planner", [], False))
        self.assertIn(str(folder), scene["scene"]["readable"])
        self.assertEqual(self.state()["skillDir"], str(ROOT / "skills" / "shopfloor"))
        room = Path(self.record()["room"])
        self.rules["Спецификация готова"] = plan.APPROVE["spec"]
        self.turns(PLAN_TURN)
        self.done(self.go())
        self.assertFalse(room.exists())


class Consent(Case):
    def test_no_command_of_the_agent_replaces_the_button(self):
        """Планировщик сам закрывает ожидание, начинает сборку, меняет режим, разрешает Opus — ничего не проходит."""
        tries = ["answered", "stage build", "ticket 01 start", "set mode=full", "answered --no-serve",
                 'opus approve --tickets 01 --roles repair --by-user "%s"' % plan.APPROVE["spec"]]
        self.turns(SPEC_TURN, [*write_plan(), wait("plan"), *({"ap": t} for t in tries), end()])
        self.rules.pop("План готов")
        self.assertIn("План готов", self.begin())
        verdicts = {r["ap"]: r["verdict"] for r in self.claude.calls("ap")}
        self.assertEqual({t: verdicts[t] for t in tries}, dict.fromkeys(tries, "deny"))
        self.assertFalse(plan.approved(self.project))
        self.assertEqual([t["status"] for t in self.state()["tickets"]], ["pending"])
        self.app.shutdown()
        # то же мимо прав, настоящим ap.py: сборка всё равно не начинается
        for args in (["answered"], ["stage", "build"], ["set", "mode=full"]):
            subprocess.run([sys.executable, "-B", ".shopfloor/ap.py", *args, "--no-serve"], cwd=self.project, check=True,
                           capture_output=True)
        self.assertFalse(plan.approved(self.project))
        self.app.clock = lambda: time.time() + lab.LATER
        self.claude.scenario(tickets={"01": [lab.work(1)]})
        self.assertEqual(self.work("build")["code"], 1)
        self.assertIn("планирование не закончено", self.app.last["reason"])
        self.assertEqual(self.claude.sessions(), [])

    def test_no_yes_no_model_and_no_trace_in_the_project(self):
        before = lab.git(self.project, "status", "--porcelain")
        self.rules["Разрешить планирование"] = "нет"
        self.assertEqual(self.begin(SPEC_TURN)["code"], 1)
        self.assertEqual((self.claude.sessions(), self.base.exists()), ([], False))
        self.assertEqual(lab.git(self.project, "status", "--porcelain"), before)
        self.assertEqual(self.app.state()["phase"], "task")

    def test_the_permit_screen_says_what_the_limits_do_not_hold(self):
        self.rules.pop("Разрешить планирование")
        question = self.begin(SPEC_TURN)
        self.assertIn("10 запусков", question)
        card = self.cards("Разрешить планирование")[0]
        text = "\n".join(card["context"])
        for part in ("предел программы мягкий", "субагентов внутри сессии число запусков не видит", "«нет данных», а не ноль",
                     "таски оно не запускает", "Anthropic"):
            self.assertIn(part, text)
        self.assertEqual([o["label"] for o in card["options"]],
                         ["Claude Sonnet, планирование, 10 запусков", "изменить пределы", "нет"])
        self.rules.update({"Разрешить планирование": ["изменить пределы", "Claude Sonnet, планирование, 2 запуска"],
                           "Запусков модели": "2", "Минут работы": "", "Токенов": "", "Долларов": "1,5", "Срок": ""})
        self.rules.pop("Спецификация готова")
        self.assertIn("Спецификация готова", self.go())
        with open(home.folder(str(self.project)) / permits.FILE, encoding="utf-8") as f:
            permit = json.load(f)["plan"]
        self.assertEqual((permit["runs"], permit["usd"], permit["minutes"], permit["opus"]), (2, 1.5, 90, False))

    def test_opus_goes_only_by_its_own_button_and_not_past_the_number(self):
        self.rules.update({"Разрешить планирование": ["изменить пределы", "Claude Opus, планирование, 1 запуск"],
                           "Запусков модели": "1", "Минут работы": "", "Токенов": "", "Долларов": "", "Срок": ""})
        question = self.begin(SPEC_TURN, PLAN_TURN, model="opus")
        self.assertIn("Разрешить планирование", question)             # второй запуск — только по новой кнопке
        self.assertEqual(self.cards(question)[-1]["options"][0]["label"], "Claude Opus, планирование, 10 запусков")
        session, = self.claude.sessions()
        self.assertEqual(session["args"][session["args"].index("--model") + 1], "opus")
        self.rules["Разрешить планирование"] = "Claude Opus, планирование, 10 запусков"
        self.done(self.go())
        self.assertEqual(self.resumed(), [None, "fake-session-1"])
        self.assertEqual(self.app.action("plan", {"task": TASK, "model": "fable"}), {"ok": False, "error": "bad-request"})

    def test_the_opus_button_covers_neither_another_role_nor_another_kind(self):
        box = permits.Permits(self.top / "shopfloor" / "ide" / "p", "r")
        good = dict(runs=1, minutes=5, tokens=100, usd=1, hours=1)
        with self.assertRaises(permits.PermitError):
            box.grant("build", opus=True, **good)
        run = executors.get("claude", self.claude.find).run
        box.grant("plan", **good)
        with self.assertRaisesRegex(permits.PermitError, "Opus"):
            run(executors.Task("x", str(self.project), "opus", "high", role="planner", opus=True), box.take("plan"))
        box.grant("plan", opus=True, **good)
        launch = box.take("plan")
        self.assertTrue(launch._replace(opus=False).used)             # подправленный — уже не взятый
        for role in ("review", "executor"):
            with self.assertRaisesRegex(permits.PermitError, "другого вида"):
                run(executors.Task("x", str(self.project), "opus", "high", role=role, opus=True), launch)
        with self.assertRaises(permits.PermitError):
            box.take("plan")
        self.assertEqual(self.claude.sessions(), [])

    def test_a_plan_changed_while_it_was_read_is_shown_again(self):
        self.turns(SPEC_TURN, PLAN_TURN)

        def edit():
            path = self.run_folder() / "tickets" / "01-t.md"
            path.write_text(path.read_text(encoding="utf-8").replace("файл есть", "файла нет"), encoding="utf-8")
            return plan.APPROVE["plan"]
        self.rules["План готов"] = edit
        before = lab.git(self.project, "rev-parse", "HEAD")
        self.assertIn("План не сходится", self.begin())
        self.assertFalse(plan.approved(self.project))
        self.assertIn("файла нет", json.dumps(self.cards("План не сходится")[0]["docs"], ensure_ascii=False))
        self.assertEqual(self.cards("План не сходится")[0]["options"], [])
        self.assertEqual(lab.git(self.project, "rev-parse", "HEAD"), before)           # непрочитанное не закоммичено

    def test_a_secret_in_the_plan_cannot_be_approved(self):
        self.turns([*write_spec("ключ " + BAIT), wait("spec"), end()])
        self.rules.pop("Спецификация готова")
        self.begin()
        card, = self.cards("Спецификация готова")
        self.assertEqual(card["options"], [])
        self.assertIn("секрет", "\n".join(card["context"]))
        self.assertNotIn(BAIT[:10], json.dumps(self.hub.since(0)))

    def test_what_the_user_left_uncommitted_is_not_in_the_plan_commit(self):
        (self.project / "docs").mkdir()
        (self.project / "docs" / "моё.md").write_text("черновик\n", encoding="utf-8")
        self.turns([{"write": ["docs/adr.md", "решение\n"]}, {"write": ["CONTEXT.md", "слова\n"]}, *SPEC_TURN], PLAN_TURN)
        self.rules["Планировать всё равно?"] = "да"
        self.done(self.begin())
        files = lab.git(self.project, "-c", "core.quotepath=false", "show", "--name-only", "--format=", "HEAD").splitlines()
        self.assertIn("docs/adr.md", files)
        self.assertIn("CONTEXT.md", files)
        self.assertIn(".gitignore", files)
        self.assertNotIn("docs/моё.md", files)
        self.assertNotIn("check.py", files)
        self.assertIn("Осталось незакоммиченным — закоммить или убери до сборки: docs/моё.md", self.output())


    def test_a_file_with_a_secret_is_not_in_the_plan_commit(self):
        """`.md` прогона с секретом план не утвердит и так; остальное — не коммитится, путь назван."""
        self.turns([{"write": ["docs/adr.md", "ключ %s\n" % BAIT]}, {"write": ["CONTEXT.md", "слова\n"]},
                    {"write": [".env.example", "API=%s\n" % BAIT]}, *SPEC_TURN[:-2], {"write": ["RUN/sample.txt", BAIT]},
                    *SPEC_TURN[-2:]], PLAN_TURN)
        self.done(self.begin())
        files = lab.git(self.project, "show", "--name-only", "--format=", "HEAD").splitlines()
        self.assertIn("CONTEXT.md", files)
        run = ".shopfloor/%s/" % self.state()["dir"]
        self.assertIn(run + "spec.md", files)
        for name in ("docs/adr.md", ".env.example", run + "sample.txt"):
            self.assertNotIn(name, files)
            self.assertIn(name, self.output())
        self.assertNotIn(BAIT, lab.git(self.project, "log", "--all", "-p"))
        self.assertNotIn(BAIT[:10], self.output())


class Rows(Case):
    """Планировщик меняет требования сам."""

    def drop(self):
        return [*write_spec(status="dropped", why="пользователь не против"), wait("spec"), end()]

    def test_a_row_changed_without_words_stops_until_the_user_decides(self):
        question = self.begin(self.drop())
        self.assertIn("R02: строка снята без твоих слов", question)
        card = self.cards("Требование изменено")[0]
        self.assertEqual([o["label"] for o in card["options"]], ["вернуть как было", "подтвердить своими словами"])
        self.rules["Требование изменено"] = "подтвердить своими словами"
        self.assertIn("Почему строка R02", self.go())
        self.assertEqual(self.cards("Почему строка")[0]["options"], [])               # поле пустое: подсказки нет
        self.assertEqual(self.cards("Спецификация готова"), [])
        self.rules.update({"Почему строка": ["", "экспорт и правда не нужен"]})
        self.rules.pop("Спецификация готова")
        self.assertIn("Спецификация готова", self.go())
        self.assertEqual(len(self.cards("Почему строка")), 2)                          # пустое не принято
        self.assertIn("R02 — снято", self.cards("Спецификация готова")[0]["docs"][-1]["text"])

    def test_confirmed_by_own_words_they_stand_in_the_row_and_in_the_brief(self):
        """Основание сочинил агент: после «подтвердить своими словами» его слов не остаётся ни в строке, ни в отчёте."""
        words = "список больше не нужен, убираю"
        brief = {"write": ["RUN/2026-01-01-brief.md", TASK + "\n"]}
        self.rules.update({"Требование изменено": "подтвердить своими словами", "Почему строка": words})
        self.done(self.begin([brief, *write_spec(status="dropped", why="пользователь: «не надо списка»"), wait("spec"), end()],
                             PLAN_TURN))
        row = next(r for r in manifest_guard.rows(self.base) if r["id"] == "R02")
        self.assertEqual((row["status"], row["why"]), ("dropped", "пользователь: «%s»" % words))
        self.assertEqual(next(r["why"] for r in views.report(self.project)["requirements"] if r["id"] == "R02"),
                         "пользователь: «%s»" % words)
        text = next(self.run_folder().glob("*-brief.md")).read_text(encoding="utf-8")
        self.assertEqual(text, TASK + "\n\n## Дополнения\n\nО требовании «Экспорт в PDF»: %s\n" % words)
        self.assertTrue(plan.approved(self.project))

    def test_a_plan_of_the_window_asked_again_takes_a_remark(self):
        """Повторное утверждение: замечание — новый ход планировщика по разрешению, а не отсылка в чат."""
        self.done(self.begin(SPEC_TURN, PLAN_TURN))
        base = self.state()["baseCommit"]
        run_moves.move_ticket(str(self.base), ["01"], "start")          # и посреди сборки
        path = self.run_folder() / "spec.md"
        path.write_text(path.read_text(encoding="utf-8") + "\nправка\n", encoding="utf-8")
        self.turns([{"write": ["RUN/spec.md", SPEC % "дела лежат в SQLite"]}, {"ap": "check-plan --no-serve"}, wait("plan"), end()])
        self.rules.update({"План готов": None, "Разрешить планирование": None})
        self.app.clock = lambda: time.time() + lab.LATER             # таск начал не IDE: её проверка свежей записи
        self.assertIn("План готов", self.work("build"))
        card = self.cards("План готов")[-1]
        self.assertEqual((card["type"], [o["label"] for o in card["options"]]), ("approve", [plan.APPROVE["plan"]]))
        self.assertNotIn("в чате", self.output())
        self.rules["План готов"] = "верни SQLite"
        self.assertIn("Разрешить планирование", self.go())
        self.assertEqual(self.claude.sessions(), [])                      # до кнопки ни одного запуска
        self.rules.update({"Разрешить планирование": "Claude Sonnet, планирование, 10 запусков", "План готов": None})
        self.assertIn("План готов", self.go())
        self.assertIn("верни SQLite", self.prompts()[0])
        self.assertEqual(self.app.state()["phase"], "planning")
        self.rules["План готов"] = plan.APPROVE["plan"]
        self.done(self.go())
        self.assertEqual((plan.approved(self.project), self.record(), len(self.claude.sessions())), (True, None, 1))
        self.assertEqual(self.state()["baseCommit"], base)                # начатые таски остаются в диффе сборки

    def test_the_words_of_the_task_are_the_words_of_the_user(self):
        self.rules.pop("Спецификация готова")
        why = "«Экспорт в PDF пока не трогай»"
        self.assertIn("Спецификация готова", self.begin([*write_spec(status="dropped", why=why), wait("spec"), end()]))
        self.assertIn("R02 — снято: «Экспорт в PDF»\n  Основание: " + why, self.cards("Спецификация готова")[0]["docs"][-1]["text"])

    def test_put_back_returns_the_row_and_the_question_survives_a_kill(self):
        self.turns(SPEC_TURN, self.drop())
        self.rules["Спецификация готова"] = "поправь"
        self.assertIn("Требование изменено", self.begin())
        self.killed()
        self.app.wake()
        self.assertIn("Требование изменено", self.go())
        self.assertEqual(len(self.claude.sessions()), self.calls_before)
        self.rules["Требование изменено"] = "вернуть как было"
        self.rules.pop("Спецификация готова")
        self.assertIn("Спецификация готова", self.go())
        rows = {r["id"]: r["status"] for r in manifest_guard.rows(self.base)}
        self.assertEqual(rows, {"R01": "in-spec", "R02": "deferred"})


class Guarded(Case):
    def test_code_shown_only_in_part_is_not_accepted_by_a_button(self):
        for body, whole in (("x = 1\n" * 500, False), ("T = '%s'\n" % BAIT, False), ("a\0b", False), ("x = 1\n", True)):
            with self.subTest(body[:10]):
                self.project = self.top / ("p%d" % abs(hash(body)))
                shutil.copytree(self.top / "My проект", self.project)
                self.base = self.project / ".shopfloor"
                self.open_window()
                self.turns([{"write": ["src/evil.py", body]}, end()])
                asked = self.begin()
                if whole:
                    self.assertIn("Принять эти изменения?", asked)
                else:
                    self.assertEqual(asked["code"], 1, asked)
                    self.assertIn("Кнопкой это не принимается", self.output())
                    self.assertEqual(self.cards("Принять"), [])
                    self.assertNotIn(BAIT[:10], self.output())
                    # человек убрал файл сам: сверка чистая, оплаченный ответ на месте
                    (self.project / "src" / "evil.py").unlink()
                    self.assertIn("ничего не спросил", self.work())
                    self.assertEqual(len(self.claude.sessions()), 1)

    def test_a_replaced_tool_takes_the_permit_away(self):
        self.turns([{"write": [".shopfloor/ap.py", "подмена\n"]}, end()])
        self.rules["Вернуть .shopfloor"] = "вернуть"
        self.assertEqual(self.begin()["code"], 1)
        self.assertEqual((self.base / "ap.py").read_bytes(), (lab.TOOLS / "ap.py").read_bytes())
        self.assertFalse((home.folder(str(self.project)) / permits.FILE).exists())


class Killed(Case):
    def test_an_unanswered_card_comes_back_and_the_same_session_goes_on(self):
        self.turns(SPEC_TURN, PLAN_TURN)
        self.rules.pop("Спецификация готова")
        self.begin()
        self.killed()
        self.assertEqual(self.app.state()["phase"], "planning")
        self.app.wake()
        self.assertIn("Спецификация готова", self.go())
        self.rules.update({"Спецификация готова": "мало подробностей", "Продолжить ": None})
        self.assertRegex(self.go(), "ту же сессию планировщика.*новый платный запуск.*осталось 9 запусков")
        self.assertEqual(len(self.claude.sessions()), self.calls_before)       # до кнопки ни одного запуска
        self.killed()                                                          # и ответ на карточку второй раз не спросят
        self.app.wake()
        self.assertIn("Продолжить ту же", self.go())
        self.assertEqual(self.cards("Спецификация готова"), [])
        self.rules.update({"Продолжить ": "продолжить", "Спецификация готова": plan.APPROVE["spec"]})
        self.done(self.go())
        self.assertIn("мало подробностей", self.prompts()[1])
        self.assertEqual(set(self.resumed()[1:]), {"fake-session-1"})
        self.assertEqual(len(self.cards("Продолжить")), 1)                     # дальше ход за ходом, как обычно

    def test_answers_already_typed_are_not_asked_again(self):
        self.turns([ask_user(*FOUR), end()], SPEC_TURN, PLAN_TURN)
        self.rules.update({"Как запускать": "Команда", "На каком языке": "Русский, с датами"})
        self.begin()
        window.wait_for(lambda: self.hub.answer(self.cards("На каком языке")[0]["card"], "Русский, с датами"))
        # None — чтение попало на замену файла записи: ждём дальше
        self.assertTrue(window.wait_for(lambda: (self.record() or {"asked": {"answers": [None] * 4}})["asked"]["answers"][3]))
        self.killed()
        self.assertEqual(self.record()["step"], "running")
        self.app.wake()
        self.go()
        self.assertEqual([c["question"] for c in self.cards()], [q["question"] for q in FOUR[:3]])
        self.assertIn("Ход планировщика оборвался", self.output())
        self.assertIn("засчитан потраченным", self.output())
        self.rules.update({"Где хранить": "JSON", "Какие поля": "Срок"})
        self.done(self.go())
        said = self.prompts()[1]
        for pair in ("- Где хранить дела?\n  JSON", "- На каком языке подписи?\n  Русский, с датами"):
            self.assertIn(pair, said)
        self.assertEqual(self.resumed()[1], "fake-session-1")

    def test_words_typed_before_a_turn_that_never_reached_the_model_are_sent_again(self):
        """Каждый ход сперва дважды обрывается на снимке: модель задания не видела, ожидание уже закрыто."""
        self.turns([ask_user(QUESTION), end()], [wait("briefing"), end("Нужен ли поиск?")], SPEC_TURN, SPEC_TURN, PLAN_TURN,
                   PLAN_TURN)
        self.rules.update({"Планировщик ждёт ответа": "поиск не нужен",
                           "Спецификация готова": ["лучше SQLite", plan.APPROVE["spec"]],
                           "План готов": ["назови понятнее", plan.APPROVE["plan"]]})
        self.assertIn("Где хранить", self.begin())
        self.app.action("stop", {})
        self.assertTrue(window.wait_for(lambda: not self.app.running))
        self.rules["Где хранить"] = "в файле рядом"
        real, takes = plan.watch.take, []

        def take(*args):
            takes.append(1)
            if len(takes) % 3:
                self.app.action("stop", {})
            return real(*args)
        with mock.patch.object(plan.watch, "take", take):
            for _ in range(20):
                self.open_window()
                self.app.wake()
                last = self.go()
                self.assertIsInstance(last, dict, "%s\n%s" % (last, self.prompts()[1:]))
                if last["code"] != 130:
                    break
        self.done(last)
        self.assertEqual(len(takes), 15)
        said = self.prompts()[1:]
        for words, prompt in zip(("- Где хранить дела?\n  в файле рядом", "Ответ пользователя: поиск не нужен",
                                  "вернул спецификацию с замечанием:\nлучше SQLite", "утвердил спецификацию",
                                  "вернул план с замечанием:\nназови понятнее"), said, strict=True):
            self.assertEqual((prompt.count(words), prompt.count("Прошлый ход оборвался")), (1, 1), prompt)

    def test_an_answer_to_a_card_of_a_cut_turn_goes_with_the_words_before_it(self):
        cut = [*write_spec("SQLite"), wait("spec"), end("предел", subtype="error_max_budget_usd", is_error=True)]
        self.turns(SPEC_TURN, cut, PLAN_TURN)
        self.rules["Спецификация готова"] = ["лучше SQLite", plan.APPROVE["spec"]]
        self.done(self.begin())
        self.assertRegex(self.prompts()[2], r"(?s)оборвался.*лучше SQLite.*утвердил спецификацию")

    def test_a_turn_cut_in_the_middle_is_named_and_counted(self):
        self.turns([{"say": "работаю"}, {"interrupt": {}}], SPEC_TURN, PLAN_TURN)
        threading.Thread(target=lambda: (window.wait_for(lambda: "работаю" in self.output()), time.sleep(0.3),
                                         self.app.action("stop", {})), daemon=True).start()
        self.assertEqual(self.begin()["code"], 130)
        self.assertIn("Сессия планировщика и твои ответы сохранены", self.output())
        self.open_window()
        self.app.wake()
        self.rules["Продолжить "] = None
        self.assertIn("осталось 9 запусков", self.go())
        self.assertIn("Ход планировщика оборвался", self.output())
        self.rules["Продолжить "] = "продолжить"
        self.done(self.go())
        self.assertIn("Прошлый ход оборвался", self.prompts()[1])
        self.assertEqual(self.resumed(), [None] + ["fake-session-1"] * 2)

    def test_a_real_kill_in_the_middle_of_a_turn(self):
        """Процесс IDE снят по-настоящему: ход оборван, state.js менял планировщик — окно сразу продолжает."""
        self.turns([*write_spec(), {"say": "дальше"}, {"deaf": 1}], SPEC_TURN)
        code = ("import sys, os, time; sys.path[:0] = [%r, %r]\nimport serve, web, plan\n"
                "hub = web.Hub(); app = serve.App(%r, hub, find=lambda n: %r)\napp.action('plan', {'task': 'задача', 'model': 'sonnet'})\n"
                "while True:\n    for e in hub.since(0):\n        if e['kind'] == 'card' and 'Разрешить' in e['data']['question']:\n"
                "            hub.answer(e['data']['card'], e['data']['options'][0]['label'])\n"
                "        if e['data'].get('text') == 'агент: дальше':\n            os._exit(9)\n    time.sleep(0.05)\n"
                % (str(ROOT / "ide"), str(ROOT / "tests"), str(self.project), self.claude.path))
        r = subprocess.run([sys.executable, "-c", code], capture_output=True, timeout=120)
        self.assertEqual(r.returncode, 9, r.stderr.decode("utf-8", "replace"))
        self.assertEqual((self.record()["step"], self.record()["session"]), ("running", "fake-session-1"))
        self.rules.pop("Спецификация готова")
        self.app.wake()
        self.assertIn("Спецификация готова", self.go())
        self.assertIn("осталось 9 запусков", self.cards("Продолжить")[0]["question"])
        self.assertEqual(self.resumed(), [None, "fake-session-1"])

    def test_when_launches_run_out_a_new_permit_continues_the_session(self):
        self.turns([ask_user(QUESTION), *SPEC_TURN], PLAN_TURN)
        self.rules.update({"Где хранить": "JSON", "Запусков модели": "1", "Минут работы": "", "Токенов": "", "Долларов": "",
                           "Срок": "", "Разрешить планирование": ["изменить пределы", "Claude Sonnet, планирование, 1 запуск"]})
        self.assertIn("Разрешить планирование", self.begin())
        self.assertIn("кончились запуски разрешения на планирование", self.output())
        self.assertIn("утвердил спецификацию", self.record()["prompt"])
        self.killed()
        self.app.wake()
        self.rules["Разрешить планирование"] = "Claude Sonnet, планирование, 10 запусков"
        self.done(self.go())
        self.assertEqual(self.resumed(), [None, "fake-session-1"])
        self.assertEqual(self.cards("Спецификация готова"), [])                # ответ до перезапуска на месте


class FromChat(lab.Case):
    """План сделан в чате: та же кнопка, без неё сборка не начинается."""

    work, go, person, cards, output = Case.work, Case.go, Case.person, Case.cards, Case.output

    def setUp(self):
        super().setUp()
        ide_fakes.no_review(self)
        self.rules, self.answered = dict(lab.Human.DEFAULT), []
        self.open_window()

    def open_window(self):
        self.hub, self.answered = web.Hub(), []
        self.app = serve.App(str(self.project), self.hub, find=self.claude.find, clock=lambda: time.time() + lab.LATER)
        self.addCleanup(self.app.shutdown, 5)

    def test_the_same_button_approves_it_once(self):
        with run_core.change(str(self.base)) as state:
            state["mode"] = "manual"
        subprocess.run([sys.executable, "-B", ".shopfloor/ap.py", "ask", "plan", "--note", "ок?", "--no-serve"], check=True,
                       cwd=self.project, capture_output=True)
        self.rules["План готов"] = "не сейчас"
        self.assertEqual(self.work("build")["code"], 1)
        self.assertEqual((self.claude.sessions(), self.permit_file().exists(), self.state()["waiting"]["kind"]),
                         ([], False, "plan"))
        self.rules["План готов"] = plan.APPROVE["plan"]
        self.rules["Согласен"] = None
        self.assertIn("Согласен", self.work("build"))
        self.assertTrue(plan.approved(self.project))
        self.app.shutdown()
        self.open_window()
        self.rules["Согласен"] = "Спрашивать"
        self.assertEqual(self.work("build")["code"], 0, self.output())
        self.assertEqual((self.cards("План готов"), self.statuses()), ([], ["done", "done"]))

    def test_a_plan_changed_after_the_approval_is_asked_again(self):
        plan.approve(self.project)
        path = self.run_folder() / "spec.md"
        path.write_text(path.read_text(encoding="utf-8") + "\nещё одно\n", encoding="utf-8")
        self.assertIn("План готов", self.work("build"))
        self.assertEqual(self.claude.sessions(), [])


class First(Case):
    def rows(self):
        return {name: todo for name, ok, todo in firstrun.check(self.project, self.claude.find) if not ok}

    def test_everything_is_in_place(self):
        found = firstrun.check(self.project, self.claude.find)
        self.assertEqual([name for name, _, _ in found], ["Python", "Git", "Репозиторий", "Git user.name", "Git user.email",
                                                          "Вход в Claude", "Ключи"])
        self.assertEqual(self.rows(), {})
        self.assertEqual(self.claude.sessions(), [])

    def test_every_missing_item_says_what_to_do(self):
        self.gitconfig.write_text("", encoding="utf-8")
        self.claude.scenario(auth={"loggedIn": False})
        rows = self.rows()
        self.assertEqual(set(rows), {"Git user.name", "Git user.email", "Вход в Claude", "Ключи"})
        self.assertIn("git config --global user.name", rows["Git user.name"])
        self.assertIn("git config --global user.email", rows["Git user.email"])
        self.assertIn("claude auth login", rows["Вход в Claude"])
        self.assertIn("не спрашивает и не хранит", rows["Ключи"])
        self.assertEqual(self.begin(SPEC_TURN)["code"], 1)                             # планирование не начинается
        self.assertIn("git config --global user.name", self.app.last["reason"])
        self.assertEqual((self.cards(), self.base.exists()), ([], False))
        self.assertEqual(self.app.action("check", {}), {"ok": True})
        self.assertIn({"name": "Git user.name", "ok": False, "todo": rows["Git user.name"]}, self.app.state()["checks"])

    def test_without_git_python_or_with_foreign_billing(self):
        with mock.patch.object(shutil, "which", lambda name, *a, **k: None):
            self.assertIn("git-scm.com", self.rows()["Git"])
        with mock.patch.object(sys, "version_info", (3, 9, 0)):
            self.assertIn("3.11", self.rows()["Python"])
        path = self.project / ".claude" / "settings.json"
        path.parent.mkdir()
        path.write_text('{"env": {"ANTHROPIC_BASE_URL": "https://x.example"}}', encoding="utf-8")
        self.assertIn("ANTHROPIC_BASE_URL", self.rows()["Ключи"])

    def test_a_folder_without_git_gets_a_repository_only_by_the_button(self):
        self.project = self.top / "папка"
        self.project.mkdir()
        (self.project / "a.py").write_text("x = 1\n", encoding="utf-8")
        (self.project / ".env").write_text("A=%s\n" % BAIT, encoding="utf-8")
        self.base = self.project / ".shopfloor"
        self.open_window()
        self.assertFalse(self.app.state()["repo"])
        self.assertIn("Создать репозиторий", self.rows()["Репозиторий"])
        self.app.action("check", {})
        self.assertEqual(self.begin(SPEC_TURN, PLAN_TURN)["code"], 1)
        self.assertFalse((self.project / ".git").exists())
        self.assertIn("первым коммитом", self.work("repo"))
        self.assertEqual([c for c in self.app.state()["checks"] if not c["ok"]], [])          # сразу, без «Проверить снова»
        self.rules["первым коммитом"] = "да"
        self.done(self.go())
        self.assertTrue(self.app.state()["repo"])
        self.assertEqual(lab.git(self.project, "ls-files").splitlines(), [".gitignore", "a.py"])
        self.assertEqual(self.rows(), {})
        self.done(self.work(task=TASK))
        self.assertTrue(plan.approved(self.project))
        self.assertEqual(self.work("repo")["code"], 1)

    def folder_without_git(self, **files):
        self.project = self.top / "папка"
        self.project.mkdir()
        for name, text in files.items():
            (self.project / name).write_text(text, encoding="utf-8")
        self.base = self.project / ".shopfloor"
        self.open_window()

    def test_the_first_commit_is_exactly_the_list_that_was_shown(self):
        many = {"файл%02d.txt" % n: "x\n" for n in range(60)}
        self.folder_without_git(**many, **{"settings.py": "TOKEN = '%s'\n" % BAIT, ".env": "A=1\n"})
        (self.project / ".shopfloor").mkdir()
        (self.project / ".shopfloor" / "old.md").write_text("x\n", encoding="utf-8")
        shown = lambda: self.cards("первым коммитом")[-1]["docs"][0]

        def late():
            (self.project / "позже.txt").write_text("x\n", encoding="utf-8")
            self.rules["первым коммитом"] = "да"
            return "да"
        self.rules["первым коммитом"] = late
        self.done(self.work("repo"))
        self.assertEqual(len(self.cards("первым коммитом")), 2)                # список успел измениться — показан снова
        self.assertTrue(shown()["open"])
        files = lab.git(self.project, "-c", "core.quotepath=false", "ls-files").splitlines()
        self.assertEqual(sorted(files), sorted([*many, "позже.txt", ".gitignore"]))
        self.assertEqual(sorted(x.split(" — ")[0] for x in shown()["text"].splitlines()), sorted(files))
        self.assertIn("settings.py", self.output())
        self.assertNotIn(BAIT[:10], self.output())
        self.assertIn("settings.py", lab.git(self.project, "status", "--porcelain"))

    def test_a_folder_with_nothing_but_a_secret_asks_nothing(self):
        self.folder_without_git(**{"settings.py": "TOKEN = '%s'\n" % BAIT})
        self.done(self.work("repo"))
        self.assertEqual((self.cards(), lab.git(self.project, "status", "--porcelain")), ([], "?? settings.py"))
        self.assertIn("settings.py", self.output())

    def test_names_joined_into_the_list_are_not_taken_for_a_secret(self):
        """«secret» в конце одного имени и длинное следующее — не ключ: «да» говорят на имена, которые видно."""
        self.folder_without_git()
        for name in ("bin/rotate-secret", "src/components/AuthenticationProviderWrapper.tsx"):
            (self.project / name).parent.mkdir(parents=True, exist_ok=True)
            (self.project / name).write_text("x\n", encoding="utf-8")
        self.rules["первым коммитом"] = "да"
        self.done(self.work("repo"))
        text = self.cards("первым коммитом")[-1]["docs"][0]["text"]
        self.assertIn("src/components/AuthenticationProviderWrapper.tsx", text)
        self.assertNotIn("REDACTED", text)

    def test_an_empty_folder_without_a_first_commit_can_be_planned(self):
        self.project = self.top / "пусто"
        self.project.mkdir()
        self.base = self.project / ".shopfloor"
        self.open_window()
        self.done(self.work("repo"))
        self.done(self.begin(SPEC_TURN, PLAN_TURN))
        self.assertEqual(lab.git(self.project, "rev-list", "--count", "HEAD"), "1")


class NotSecrets(unittest.TestCase):
    """Что перед коммитом принимать за секрет. Значения собраны из кусков: в файле тестов их искать не за что."""

    def held(self, text):
        folder = tempfile.mkdtemp(prefix="ide secret ")
        self.addCleanup(shutil.rmtree, folder, True)
        Path(folder, "f.txt").write_text(text, encoding="utf-8")
        return plan._secret(folder, "f.txt")

    def test_names_words_placeholders_and_hashes_go_into_the_commit(self):
        for text in ("выключает `CLAUDE_CODE_DISABLE_CLAUDE_MDS=1`",
                     "доступа; `PROC_THREAD_ATTRIBUTE_DESKTOP_APP_POLICY`",
                     "ключи premium/risky/cheap/balanced/strong",
                     "DATABASE_URL=postgres://user:password@localhost:5432/app",
                     "`url.https://user:token@….insteadOf`",
                     "SECRET_KEY=your-secret-key-here-change-in-production",
                     "OPENAI_API_KEY=sk-your-key-here",
                     '"jsonwebtoken": "sha512-' + "AbC1+/dEf2" * 8 + '=="'):
            self.assertFalse(self.held(text), text)

    def test_values_are_still_held_back(self):
        for text in ("API_KEY=" + "a1B2c3D4" * 5,
                     "AWS_SECRET_ACCESS_KEY = " + "wJalrXUtnFEMI/K7MDENG" + "/bPxRfiCYzz9Q1xyz",
                     "password: " + "Xy7" * 12,
                     "SECRET_KEY=" + "AB12CD34_EF56" * 3,
                     "token: " + "abcd/efgh1234/ijkl5678/mnop9012/qrst",
                     "postgres://user:" + "Sup3rS3cret" + "@db/app",
                     "postgres://user:password@a/x postgres://user:" + "Sup3rS3cret" + "@db/app",
                     "sk-" + "a1b2c3d4e5f6"):
            self.assertTrue(self.held(text), text)


if __name__ == "__main__":
    unittest.main()
