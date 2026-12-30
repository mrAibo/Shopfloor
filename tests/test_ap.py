"""Тесты skills/shopfloor/tools/ap.py — учёта прогона Shopfloor.

Запуск из корня репозитория:  python3 -m unittest discover -s tests
Каждый тест поднимает временный git-репозиторий с .shopfloor/ и зовёт ap.py
как оркестратор — отдельным процессом, без сервера (--no-serve).
"""

import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.join(os.path.dirname(HERE), "skills", "shopfloor")
AP = os.path.join(SKILL, "tools", "ap.py")
ROUTER = os.path.join(SKILL, "tools", "model_router.py")
PROFILES = os.path.join(SKILL, "tools", "agent_profiles.py")
WORKTREES = os.path.join(SKILL, "tools", "worktrees.py")
RETRY_POLICY = os.path.join(SKILL, "tools", "retry_policy.py")
SCHEDULER = os.path.join(SKILL, "tools", "scheduler.py")
CONTROLLER = os.path.join(SKILL, "tools", "controller.py")
TEST_EVIDENCE = os.path.join(SKILL, "tools", "test_evidence.py")
TEMPLATE = os.path.join(SKILL, "phases", "dashboard-template.html")
sys.path.insert(0, os.path.join(SKILL, "tools"))
import gate_sign  # noqa: E402

MANIFEST = """# Манифест требований

| ID | Из брифа (дословно) | Статус | Основание | Где |
|----|---------------------|--------|-----------|-----|
| R01 | «принимает заявки» | in-spec | — | spec §2 |
| R02 | «складывает в таблицу» | in-spec | — | spec §4 |
| R03 | «SMS» | dropped | «не надо» | — |
| R05 | «цвета студии» | in-spec | — | spec §6 |
"""


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def ticket(tid, title, reqs, deps, zone, wave, review="нет", model="обычная", risk="обычный"):
    return ("# %s — %s\n\n**Требования:** %s\n**Зависит от:** %s\n**Зона:** %s\n"
            "**Волна:** %s\n**Ревью:** %s\n**Модель:** %s\n**Класс:** механический\n**Риск:** %s\n**Причина класса:** типовая задача\n"
            "\n## Критерии приёмки\n\n- [ ] что-то\n"
            % (tid, title, reqs, deps, " · ".join("`%s`" % z for z in zone), wave, review, model, risk))


class Run(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="ap-test-")
        self.git("init", "-q")
        self.git("config", "maintenance.auto", "false")    # проект копируют вместе с .git:
        self.git("config", "gc.auto", "0")                 # фоновое обслуживание мешает copytree
        self.git("-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", "init")
        self.a = os.path.join(self.root, ".shopfloor")
        os.makedirs(self.a)
        self.home = tempfile.mkdtemp(prefix="ap-home-")
        # Env (not just ap()) so controller subprocesses find the same key.
        self._home_env = mock.patch.dict(os.environ, {"SHOPFLOOR_HOME": self.home})
        self._home_env.start()
        shutil.copy(TEMPLATE, os.path.join(self.a, "dashboard.html"))
        shutil.copy(AP, os.path.join(self.a, "ap.py"))
        shutil.copy(ROUTER, os.path.join(self.a, "model_router.py"))
        shutil.copy(PROFILES, os.path.join(self.a, "agent_profiles.py"))
        shutil.copy(WORKTREES, os.path.join(self.a, "worktrees.py"))
        shutil.copy(RETRY_POLICY, os.path.join(self.a, "retry_policy.py"))
        shutil.copy(SCHEDULER, os.path.join(self.a, "scheduler.py"))
        shutil.copy(CONTROLLER, os.path.join(self.a, "controller.py"))
        shutil.copy(TEST_EVIDENCE, os.path.join(self.a, "test_evidence.py"))
        for name in ("run_core.py", "run_moves.py", "run_life.py", "run_land.py", "land_guard.py", "state_io.py", "brand.py", "process_containment.py", "gate_sign.py", "run_log.py", "dashboard_upgrade.py",
                     "plan_items.py", "review_checks.py", "kinds.py", "land_check.py", "silence.py", "lessons.py"):
            shutil.copy(os.path.join(SKILL, "tools", name), os.path.join(self.a, name))

    def tearDown(self):
        self._home_env.stop()
        shutil.rmtree(self.home, ignore_errors=True)
        shutil.rmtree(self.root, ignore_errors=True)

    def git(self, *args):
        return subprocess.run(["git", "-C", self.root] + list(args), capture_output=True, text=True, encoding="utf-8")

    def ap(self, *args):
        env = dict(os.environ, SHOPFLOOR_NO_UPDATE_CHECK="1", SHOPFLOOR_HOME=self.home)
        r = subprocess.run([sys.executable, os.path.join(self.a, "ap.py")] + list(args) + ["--no-serve"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, cwd=self.root)
        return r.returncode, r.stdout + ("\n[stderr] " + r.stderr[-2000:] if r.returncode and r.stderr else "")

    def state(self):
        raw = read(os.path.join(self.a, "state.js"))
        return json.loads(raw.split("=", 1)[1])

    def stage(self, sid):
        return next(s for s in self.state()["stages"] if s["id"] == sid)

    def init(self, strict=False, isolated=False, sequential=False):
        args = ["init", "--slug", "repair-bot", "--title", "Бот", "--skill-dir", SKILL]
        if strict:
            args.append("--strict-routing")
        if isolated:
            args.append("--isolated-tickets")
        if sequential:
            args.append("--sequential-host")
        code, out = self.ap(*args)
        self.assertEqual(code, 0, out)
        self.dir = os.path.join(self.a, self.state()["dir"])
        return out

    def write(self, rel, text):
        path = os.path.join(self.dir, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def manifest(self):
        return read(os.path.join(self.dir, "manifest.md"))

    def commit(self, name):
        result = self.git("-c", "user.email=t@t", "-c", "user.name=t",
                          "commit", "-q", "--allow-empty", "-m", name)
        self.assertEqual(result.returncode, 0, result.stderr)
        return self.git("rev-parse", "--short", "HEAD").stdout.strip()

    def ready_to_finish(self):
        self.plan()
        self.ap("tickets")
        self.ap("stage", "spec")
        self.ap("coverage", "found=0", "fixed=0", "deferred=0")
        self.ap("check-plan")
        self.ap("ticket", "01", "start")
        sha1 = self.commit("T01")
        code, out = self.ap("ticket", "01", "done", "--tests", "3/0",
                            "--commit", sha1, "--placeholder", "R05")
        self.assertEqual(code, 0, out)
        self.ap("ticket", "02", "start")
        sha2 = self.commit("T02")
        code, out = self.ap("ticket", "02", "done", "--tests", "5/0", "--commit", sha2)
        self.assertEqual(code, 0, out)
        self.ap("tests", "5/0")
        self.ap("blind", "checked=4", "matched=4")
        self.git("add", "-A")
        self.git("-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "run")

    def test_switch_strict_run_to_sequential_preserves_manifest_and_waiting(self):
        self.init(strict=True)
        self.write("manifest.md", MANIFEST)
        self.ap("stage", "manifest")
        self.ap("ask", "stop", "--note", "named child unavailable")
        original = self.state()
        manifest_before = self.manifest()
        code, out = self.ap("execution", "sequential-host")
        self.assertEqual(code, 0, out)
        state = self.state()
        self.assertFalse(state["strictRouting"])
        self.assertTrue(state["sequentialHost"])
        self.assertTrue(state["isolateTickets"])
        self.assertEqual(state["startedAt"], original["startedAt"])
        self.assertEqual(state["dir"], original["dir"])
        self.assertEqual(state["stages"], original["stages"])
        self.assertEqual(self.manifest(), manifest_before)
        self.assertIsNone(state["waiting"])
        self.assertEqual(state["log"][-1]["k"], "execution")
        self.assertEqual(self.ap("schedule", "--max-parallel", "2")[0], 1)
        self.assertEqual(self.ap("execution", "sequential-host")[0], 0)
        self.assertEqual(self.state()["dir"], original["dir"])

    def test_switch_rejects_active_ticket_without_modifying_persisted_state(self):
        self.plan(strict=True)
        self.ap("tickets")
        state = self.state()
        state["tickets"][0]["status"] = "in-progress"
        with open(os.path.join(self.a, "state.js"), "w", encoding="utf-8") as f:
            f.write("window.STATE =\n" + json.dumps(state, ensure_ascii=False))
        before = read(os.path.join(self.a, "state.js"))
        code, out = self.ap("execution", "sequential-host")
        self.assertNotEqual(code, 0, out)
        self.assertIn("начала задач", out)
        self.assertEqual(read(os.path.join(self.a, "state.js")), before)

    def test_switch_rejects_approved_routing_and_worktree_directory(self):
        self.init(strict=True)
        state = self.state()
        state["tickets"] = [{"id": "01", "status": "pending",
                              "routing": {"verified": True, "model": "sonnet"}}]
        with open(os.path.join(self.a, "state.js"), "w", encoding="utf-8") as f:
            f.write("window.STATE =\n" + json.dumps(state))
        self.assertNotEqual(self.ap("execution", "sequential-host")[0], 0)
        state["tickets"] = []
        with open(os.path.join(self.a, "state.js"), "w", encoding="utf-8") as f:
            f.write("window.STATE =\n" + json.dumps(state))
        os.makedirs(os.path.join(self.a, "worktrees"))
        self.write("tickets/test.md", "keep")
        with open(os.path.join(self.a, "worktrees", "T01"), "w") as f:
            f.write("occupied")
        self.assertNotEqual(self.ap("execution", "sequential-host")[0], 0)
        self.assertTrue(self.state()["strictRouting"])

    def test_switch_rejects_finished_or_wrong_execution_mode(self):
        self.init(sequential=True)
        self.assertEqual(self.ap("execution", "sequential-host")[0], 0)
        self.assertNotEqual(self.ap("execution", "native")[0], 0)
        state = self.state()
        state["finishedAt"] = "2026-10-26T20:00:00+01:00"
        with open(os.path.join(self.a, "state.js"), "w", encoding="utf-8") as f:
            f.write("window.STATE =\n" + json.dumps(state))
        self.assertNotEqual(self.ap("execution", "sequential-host")[0], 0)

    # ── init ───────────────────────────────────────────────────────────────
    def test_init_creates_run(self):
        self.init()
        s = self.state()
        self.assertTrue(re.match(r"\d{4}-\d{2}-\d{2}-repair-bot--wip$", s["dir"]))
        self.assertTrue(os.path.isdir(os.path.join(self.dir, "tickets")))
        self.assertEqual([x["status"] for x in s["stages"]], ["active"] + ["pending"] * 7)
        self.assertRegex(s["startedAt"], r"T\d\d:\d\d:\d\d[+-]\d\d:\d\d$")
        self.assertIn("в работе", read(os.path.join(self.a, "README.md")))
        self.assertIn(".shopfloor/serve.*", read(os.path.join(self.root, ".gitignore")))
        self.assertIn(".shopfloor/worktrees/", read(os.path.join(self.root, ".gitignore")))
        self.assertIn(".shopfloor/model-capabilities.json", read(os.path.join(self.root, ".gitignore")))
        self.assertIn(".shopfloor/history-cache.json", read(os.path.join(self.root, ".gitignore")))
        self.assertIn("window.STATE={", read(os.path.join(self.a, "dashboard.html")))

    def test_init_records_skill_version(self):
        self.init()
        m = re.search(r"^\s+version:\s*[\"']?([\d.]+)", read(os.path.join(SKILL, "SKILL.md")), re.M)
        self.assertEqual(self.state()["skillVersion"], m.group(1))

    def test_init_omits_skill_version_without_one(self):
        fake = os.path.join(self.root, "fake-skill")
        os.makedirs(fake)
        with open(os.path.join(fake, "SKILL.md"), "w", encoding="utf-8") as f:
            f.write("---\nname: x\n---\n")
        code, out = self.ap("init", "--slug", "no-ver", "--skill-dir", fake)
        self.assertEqual(code, 0, out)
        self.assertNotIn("skillVersion", self.state())

    def test_init_refuses_on_live_run(self):
        self.init()
        code, out = self.ap("init", "--slug", "other")
        self.assertNotEqual(code, 0)
        self.assertIn("продолжение", out)

    def test_init_archives_finished_run(self):
        self.ready_to_finish()
        first = self.state()["dir"]
        self.ap("finish", "--result", "готово")
        code, out = self.ap("init", "--slug", "second")
        self.assertEqual(code, 0, out)
        self.assertTrue(os.path.exists(os.path.join(self.a, first.replace("--wip", ""), "state.js")))
        self.assertTrue(self.state()["dir"].endswith("second--wip"))

    def test_state_with_bom_and_no_prefix_is_read_and_rewritten(self):
        self.init()
        raw = read(os.path.join(self.a, "state.js"))
        body = raw.split("=", 1)[1].strip()
        with open(os.path.join(self.a, "state.js"), "wb") as f:
            f.write(b"\xef\xbb\xbf" + body.encode("utf-8") + b";")
        code, out = self.ap("set", "tier=T2")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.state()["tier"], "T2")

    def test_corrupt_state_is_a_clear_error(self):
        self.init()
        with open(os.path.join(self.a, "state.js"), "w", encoding="utf-8") as f:
            f.write("window.STATE = {broken")
        code, out = self.ap("set", "tier=T2")
        self.assertNotEqual(code, 0)
        self.assertIn("не разбирается", out)

    def old_state_text(self):
        return read(os.path.join(self.a, "state.js"))

    def test_force_init_archives_old_state_into_run_folder(self):
        self.init()
        old = self.old_state_text()
        code, out = self.ap("init", "--slug", "other", "--force")
        self.assertEqual(code, 0, out)
        self.assertEqual(read(os.path.join(self.dir, "state.js")), old)
        self.assertIn("%s/state.js" % os.path.basename(self.dir), out)
        self.assertTrue(self.state()["dir"].endswith("other--wip"))

    def test_force_init_without_run_folder_goes_to_archive_dir(self):
        self.init()
        old = self.old_state_text()
        shutil.rmtree(self.dir)
        code, out = self.ap("init", "--slug", "other", "--force")
        self.assertEqual(code, 0, out)
        archived = os.listdir(os.path.join(self.a, "archive"))
        self.assertEqual(len(archived), 1)
        self.assertTrue(archived[0].endswith("-state.js"), archived)
        self.assertEqual(read(os.path.join(self.a, "archive", archived[0])), old)
        self.assertIn("archive/", out)

    def test_force_init_never_overwrites_an_existing_archive(self):
        self.init()
        old = self.old_state_text()
        with open(os.path.join(self.dir, "state.js"), "w", encoding="utf-8") as f:
            f.write("EARLIER ARCHIVE")
        code, out = self.ap("init", "--slug", "other", "--force")
        self.assertEqual(code, 0, out)
        self.assertEqual(read(os.path.join(self.dir, "state.js")), "EARLIER ARCHIVE")
        self.assertEqual(read(os.path.join(self.dir, "state-2.js")), old)
        self.assertIn("state-2.js", out)

    # ── stages ─────────────────────────────────────────────────────────────
    def test_opening_a_stage_closes_the_previous(self):
        self.init()
        self.ap("stage", "manifest")
        self.assertEqual(self.stage("preflight")["status"], "done")
        self.assertEqual(self.stage("manifest")["status"], "active")

    def test_review_closes_build(self):
        self.init()
        self.ap("stage", "build")
        self.ap("stage", "review")
        self.assertEqual(self.stage("build")["status"], "done")

    def test_passed_stage_with_artifact_is_marked_done(self):
        self.init()
        self.write("manifest.md", MANIFEST)
        code, out = self.ap("stage", "spec")
        self.assertEqual(self.stage("manifest")["status"], "done")
        self.assertIn("briefing", out)                     # ни файла, ни отметки — подсказка
        self.assertEqual(self.stage("briefing")["status"], "pending")

    def test_skip_needs_a_reason(self):
        self.init()
        code, _ = self.ap("stage", "briefing", "skip")
        self.assertNotEqual(code, 0)
        self.ap("stage", "briefing", "skip", "--note", "полный автомат — самобрифинг")
        self.assertEqual(self.stage("briefing")["status"], "skipped")

    # ── tickets and the manifest ───────────────────────────────────────────
    def plan(self, strict=False, isolated=False, sequential=False):
        self.init(strict=strict, isolated=isolated, sequential=sequential)
        self.write("manifest.md", MANIFEST)
        self.write("tickets/01-karkas.md", ticket("01", "Каркас", "R01, R05", "—", ["src/core/"], 1, "да — фундамент", "сильная"))
        self.write("tickets/02-priem.md", ticket("02", "Приём", "R01.1, R02, A01", "01", ["src/bot/"], 2))

    def test_tickets_publish_and_move_rows_in_ticket(self):
        self.plan()
        code, out = self.ap("tickets")
        t = {x["id"]: x for x in self.state()["tickets"]}
        self.assertEqual(t["02"]["requirements"], ["R01.1", "R02", "A01"])
        self.assertEqual(t["02"]["blockedBy"], ["01"])
        self.assertEqual(t["01"]["zone"], ["src/core/"])
        self.assertEqual(t["01"]["review"], "да — фундамент")
        self.assertEqual(t["02"]["status"], "pending")
        m = self.manifest()
        self.assertRegex(m, r"\| R01 \|[^\n]*\| in-ticket \|[^\n]*T01, T02")
        self.assertRegex(m, r"\| R03 \|[^\n]*\| dropped \|")
        self.assertEqual(self.state()["requirements"]["inTicket"], 3)

    def test_check_plan_passes_a_sound_plan(self):
        self.plan()
        code, out = self.ap("check-plan")
        self.assertIn("G3: трасса сходится", out)

    def test_check_plan_catches_defects(self):
        self.plan()
        self.write("tickets/03-tablica.md", ticket("03", "Таблица", "R02", "02", ["src/bot/sheets/"], 2))
        self.write("tickets/04-nichei.md", ticket("04", "Ничей", "", "—", [], 1))
        code, out = self.ap("check-plan")
        self.assertIn("в волне 2, но его зависимости позволяют не раньше 3", out)
        self.assertIn("таски 02 и 03 в одной волне пишут в src/bot/sheets/", out)
        self.assertIn("таск 04 ни к чему не привязан", out)
        self.assertIn("у таска 04 нет зоны", out)

    def test_check_plan_blocks_previously_done_unowned_requirement(self):
        self.plan()
        self.write("manifest.md", MANIFEST +
                   "| G01 | «ранее сделано» | done | — | T99 |\n")
        code, out = self.ap("check-plan")
        self.assertNotEqual(code, 0, out)
        self.assertIn("требование G01 (done) не попало", out)
        self.assertFalse(self.state()["gates"]["G3"]["ok"])

    def test_check_plan_blocks_duplicate_manifest_ids(self):
        self.plan()
        self.write("manifest.md", MANIFEST +
                   "| R01 | «другая формулировка» | done | — | T01 |\n")
        code, out = self.ap("check-plan")
        self.assertNotEqual(code, 0, out)
        self.assertIn("повторяются ID требований", out)
        self.assertFalse(self.state()["gates"]["G3"]["ok"])

    def test_check_plan_blocks_unknown_manifest_status(self):
        # A typo like «ticket» for «in-ticket» used to hide the row from every gate count.
        self.plan()
        self.write("manifest.md", MANIFEST.replace("| R02 | «складывает в таблицу» | in-spec |",
                                                   "| R02 | «складывает в таблицу» | ticket |"))
        code, out = self.ap("check-plan")
        self.assertNotEqual(code, 0, out)
        self.assertIn("неизвестный статус «ticket» у R02", out)
        self.assertFalse(self.state()["gates"]["G3"]["ok"])

    def test_check_plan_catches_a_requirement_in_no_ticket(self):
        self.plan()
        self.write("manifest.md", MANIFEST + "| G01 | «отмена» | in-spec | — | spec §5 |\n")
        code, out = self.ap("check-plan")
        self.assertIn("требование G01", out)

    def test_done_closes_rows_only_when_all_their_tickets_are_done(self):
        self.plan()
        self.ap("tickets")
        self.ap("ticket", "01", "start")
        sha1 = self.commit("T01")
        self.ap("ticket", "01", "done", "--tests", "3/0", "--commit", sha1, "--placeholder", "R05")
        m = self.manifest()
        self.assertRegex(m, r"\| R01 \|[^\n]*\| in-ticket \|")     # ещё и в таске 02
        self.assertIn("placeholder", m)
        self.ap("ticket", "02", "start")
        sha2 = self.commit("T02")
        self.ap("ticket", "02", "done", "--tests", "5/0", "--commit", sha2)
        m = self.manifest()
        self.assertRegex(m, r"\| R01 \|[^\n]*\| done \|")
        self.assertRegex(m, r"\| R02 \|[^\n]*\| done \|")
        s = self.state()
        self.assertEqual(s["requirements"]["done"], 2)
        self.assertEqual(s["requirements"]["placeholder"], 1)
        self.assertEqual(s["tests"], {"passed": 5, "failed": 0})

    def test_ticket_lifecycle_counters(self):
        self.plan()
        self.ap("tickets")
        self.ap("ticket", "01", "start")
        self.ap("ticket", "01", "review")
        self.ap("ticket", "01", "repair", "--note", "ключ схемы — R01")
        self.ap("ticket", "02", "retry")
        t = {x["id"]: x for x in self.state()["tickets"]}
        self.assertEqual(t["01"]["status"], "repair")
        self.assertEqual(t["01"]["repairs"], 1)
        self.assertEqual(t["01"]["repairFindings"], ["ключ схемы — R01"])
        self.assertEqual(t["02"]["retries"], 1)
        self.assertTrue(t["02"]["startedAt"])
        self.ap("ticket", "02", "reset")
        t = {x["id"]: x for x in self.state()["tickets"]}
        self.assertEqual(t["02"]["status"], "pending")
        self.assertNotIn("startedAt", t["02"])

    def test_unknown_ticket_is_an_error(self):
        self.plan()
        self.ap("tickets")
        code, out = self.ap("ticket", "09", "start")
        self.assertNotEqual(code, 0)

    def test_escaped_pipe_in_a_quote(self):
        self.init()
        self.write("manifest.md", MANIFEST.replace("«складывает в таблицу»", "«таблица \\| или база»"))
        self.write("tickets/01-a.md", ticket("01", "A", "R01, R02, R05", "—", ["a/"], 1))
        self.ap("tickets")
        self.assertRegex(self.manifest(), r"\| R02 \| «таблица \\\| или база» \| in-ticket \|")

    def test_d_rows_are_constraints_not_requirements(self):
        self.plan()
        self.write("manifest.md", MANIFEST + "| D01 | схема не держит два адреса | in-spec | таск 02 | spec §3 |\n")
        code, out = self.ap("check-plan")
        self.assertNotIn("D01", out)
        self.assertEqual(self.state()["requirements"]["total"], 4)

    def test_dependencies_accept_a_t_prefix(self):
        self.plan()
        self.write("tickets/03-c.md", ticket("03", "C", "R02", "T1, T02", ["c/"], 3))
        self.ap("tickets")
        t = {x["id"]: x for x in self.state()["tickets"]}
        self.assertEqual(t["03"]["blockedBy"], ["01", "02"])

    def test_a_lettered_dependency_is_not_turned_into_a_number(self):
        # ported from upstream f50d1b1: E35 depends on E34 of its own wave, not on ticket 34
        self.plan()
        self.write("tickets/34-a.md", ticket("34", "A", "R02", "—", ["a/"], 1))
        self.write("tickets/E34-b.md", ticket("E34", "B", "R02", "—", ["b/"], 2))
        self.write("tickets/E35-c.md", ticket("E35", "C", "R02", "E34", ["c/"], 2))
        self.write("tickets/E36-d.md", ticket("E36", "D", "R02", "X7", ["d/"], 3))
        code, out = self.ap("check-plan")
        t = {x["id"]: x for x in self.state()["tickets"]}
        self.assertEqual(t["E35"]["blockedBy"], ["E34"])
        self.assertIn("таск E35 в волне 2, но его зависимости позволяют не раньше 3", out)
        self.assertIn("таск E36 зависит от несуществующего X7", out)
        self.assertFalse(self.state()["gates"]["G3"]["ok"])

    def test_empty_tickets_dir_does_not_pass_the_plan(self):
        self.init()
        self.write("manifest.md", MANIFEST)
        self.ap("stage", "build")
        self.assertEqual(self.stage("plan")["status"], "pending")
        self.write("tickets/01-a.md", ticket("01", "A", "R01", "—", ["a/"], 1))
        self.ap()
        self.assertEqual(self.stage("plan")["status"], "done")

    # ── lists and numbers ──────────────────────────────────────────────────
    def test_remove_concerns_takes_exactly_one(self):
        self.init()
        self.ap("add", "concerns", "a.py:4 — раз", "a.py:40 — два", "a.py:4")
        for text in ("a.py", "нет такого", " "):
            self.assertEqual(self.ap("remove", "concerns", text)[0], 1, text)
        self.ap("remove", "concerns", "a.py:4")                    # полное совпадение важнее части
        self.ap("remove", "concerns", "два")
        self.assertEqual(self.state()["concerns"], ["a.py:4 — раз"])

    def test_add_set_and_numbers(self):
        self.init()
        self.ap("add", "concerns", "src/x.ts:4 — два формата даты")
        self.ap("add", "debt.emptyEnv", "TELEGRAM_BOT_TOKEN")
        self.ap("add", "debt.emptyEnv", "TELEGRAM_BOT_TOKEN")      # без дублей
        self.ap("set", "tier=T2", "baseCommit=abc1234")
        self.ap("coverage", "found=2", "fixed=1", "deferred=1", "--item", "R07 — отложено")
        self.ap("add", "report", "два формата даты", "лишний отступ")
        self.ap("blind", "checked=4", "matched=3", "--mismatch", "R02 — не видно")
        s = self.state()
        self.assertEqual(s["concerns"], ["src/x.ts:4 — два формата даты"])
        self.assertEqual(s["debt"]["emptyEnv"], ["TELEGRAM_BOT_TOKEN"])
        self.assertEqual((s["tier"], s["baseCommit"]), ("T2", "abc1234"))
        self.assertEqual(s["coverage"], {"found": 2, "fixed": 1, "deferred": 1, "items": ["R07 — отложено"]})
        self.assertEqual(s["report"], ["два формата даты", "лишний отступ"])
        self.assertEqual(s["blind"], {"checked": 4, "matched": 3, "mismatches": ["R02 — не видно"]})

    def test_every_event_leaves_a_beat(self):
        # updatedAt перезаписывается; журнал хранит каждое событие, чтобы рабочее
        # время считалось и тогда, когда дашборд их не видел (сон, мёртвый сервер)
        self.init()
        first = self.state()["beats"]
        self.assertEqual(first, [self.state()["startedAt"]])
        self.ap("add", "report", "раз")
        self.ap()                                   # синхронизация — не событие
        s = self.state()
        self.assertEqual(s["beats"][-1], s["updatedAt"])
        self.assertLessEqual(len(s["beats"]), 2)
        self.assertEqual(s["beats"], sorted(set(s["beats"])))

    # ── what the dashboard reads ───────────────────────────────────────────
    def test_waiting_for_the_user_is_kept_apart_from_work(self):
        # Ожидание ответа — не работа сборки: дашборд вычитает waits из часов
        self.init()
        self.ap("stage", "briefing")
        self.ap("ask", "briefing", "--note", "три вопроса")
        s = self.state()
        self.assertEqual((s["waiting"]["kind"], s["waiting"]["note"]), ("briefing", "три вопроса"))
        self.assertEqual(s["waiting"]["since"], s["updatedAt"])
        self.ap("answered")
        s = self.state()
        self.assertIsNone(s["waiting"])
        self.assertEqual(len(s["waits"]), 1)
        self.assertEqual(s["waits"][0]["kind"], "briefing")
        self.assertLessEqual(s["waits"][0]["from"], s["waits"][0]["to"])

    def test_moving_on_closes_a_forgotten_wait(self):
        self.init()
        self.ap("ask", "spec")
        self.ap("add", "report", "раз")                    # учёт — не ответ пользователя
        self.assertIsNotNone(self.state()["waiting"])
        self.ap("stage", "plan")
        s = self.state()
        self.assertIsNone(s["waiting"])
        self.assertEqual([w["kind"] for w in s["waits"]], ["spec"])

    def test_ask_needs_a_known_kind(self):
        self.init()
        code, _ = self.ap("ask", "whatever")
        self.assertNotEqual(code, 0)

    def test_log_records_events_not_syncs(self):
        self.plan()
        self.ap("tickets")
        self.ap("ticket", "01", "start")
        self.ap("ticket", "01", "repair", "--note", "пустой адрес")
        sha = self.commit("T01")
        self.ap("blocker", "resolve", "--id", "B01", "--commit", sha,
                "--tests", "7/0", "--note", "Independent rerun confirms empty address fix")
        self.ap("ticket", "01", "done", "--tests", "7/0", "--commit", sha)
        self.ap()
        kinds = [(e["k"], e.get("act")) for e in self.state()["log"]]
        self.assertEqual(kinds, [("init", None), ("tickets", None), ("ticket", "start"),
                                 ("blocker", "open"), ("ticket", "repair"),
                                 ("blocker", "resolve"), ("ticket", "done")])
        last = self.state()["log"][-1]
        self.assertEqual((last["ids"], last["tests"]), (["01"], {"passed": 7, "failed": 0}))
        self.assertEqual(self.state()["log"][4]["note"], "пустой адрес")
        self.assertEqual(self.state()["blockingFindings"][0]["status"], "resolved")

    def test_gates_follow_the_events_that_decide_them(self):
        self.plan()
        self.write("manifest.md", MANIFEST.replace("| R02 | «складывает в таблицу» | in-spec",
                                                   "| R02 | «складывает в таблицу» | open"))
        self.ap("stage", "spec")
        g = self.state()["gates"]["G1"]
        self.assertEqual((g["ok"], g["open"], g["total"]), (False, 1, 4))
        self.write("manifest.md", MANIFEST)
        self.ap("stage", "spec", "done")
        self.assertTrue(self.state()["gates"]["G1"]["ok"])
        self.ap("coverage", "found=2", "fixed=1", "deferred=1")
        self.ap("check-plan")
        self.ap("blind", "checked=4", "matched=3", "--mismatch", "R02 — не видно")
        g = self.state()["gates"]
        self.assertTrue(g["G2"]["ok"])
        self.assertTrue(g["G3"]["ok"])
        self.assertEqual((g["G4"]["ok"], g["G4"]["matched"], g["G4"]["checked"]), (False, 3, 4))

    def test_gate_numbers_are_required(self):
        # ported from upstream f50d1b1: a missing counter is not zero, nothing is written
        self.init()
        self.ap("coverage", "found=2", "fixed=1", "deferred=1")
        self.ap("blind", "checked=4", "matched=3", "--mismatch", "R02 — не видно")
        before = read(os.path.join(self.a, "state.js"))
        for args in (["coverage"], ["coverage", "fixed=1"], ["coverage", "found=1", "fixed=1"],
                     ["coverage", "found=two", "fixed=1", "deferred=1"],
                     ["coverage", "found=1", "fixed=1", "deferred=0", "extra=1"],
                     ["coverage", "found=8", "fixed=0", "deferred=0"], ["coverage", "found=1", "fixed=1", "deferred=1"],
                     ["blind"], ["blind", "checked=4"], ["blind", "checked=3", "matched=4"]):
            code, out = self.ap(*args)
            self.assertNotEqual(code, 0, args)
            self.assertIn("ошибка", out, args)
        self.assertEqual(read(os.path.join(self.a, "state.js")), before)
        self.assertTrue(self.state()["gates"]["G2"]["ok"])
        self.assertFalse(self.state()["gates"]["G4"]["ok"])
        self.assertEqual(self.state()["blind"]["mismatches"], ["R02 — не видно"])

    def test_help_touches_nothing(self):
        # ported from upstream f50d1b1: `coverage --help` used to record zeros and pass G2
        code, out = self.ap("--help")
        self.assertEqual(code, 0)
        self.assertIn("Учёт прогона Shopfloor", out)
        self.assertFalse(os.path.exists(os.path.join(self.a, "state.js")))
        self.init()
        self.ap("coverage", "found=2", "fixed=1", "deferred=1")
        before = read(os.path.join(self.a, "state.js"))
        for args in (["--help"], ["-h"], ["help"], ["coverage", "--help"], ["blind", "-h"],
                     ["stage", "final", "--help"]):
            code, out = self.ap(*args)
            self.assertEqual(code, 0, args)
            self.assertIn("ap.py coverage found=", out, args)
        self.assertEqual(read(os.path.join(self.a, "state.js")), before)
        self.assertEqual(self.state()["coverage"]["found"], 2)

    def test_requirements_carry_the_users_words(self):
        self.init()
        self.write("manifest.md", MANIFEST.replace("«цвета студии»", "*(подразумевается)* «таблица \\| база»")
                   + "| D01 | схема | in-spec | — | — |\n")
        self.ap()
        req = {r["id"]: r for r in self.state()["reqList"]}
        self.assertEqual(sorted(req), ["R01", "R02", "R03", "R05"])     # D## — не требование
        self.assertEqual(req["R01"], {"id": "R01", "text": "«принимает заявки»", "status": "in-spec"})
        self.assertEqual(req["R03"]["why"], "«не надо»")
        self.assertEqual(req["R05"]["text"], "(подразумевается) «таблица | база»")

    def test_every_write_bumps_rev(self):
        # Дашборд перерисовывается по rev: синхронизация тоже меняет то, что он показывает
        self.init()
        r = self.state()["rev"]
        self.ap()
        self.assertEqual(self.state()["rev"], r + 1)

    # ── finish ─────────────────────────────────────────────────────────────
    def test_strict_routing_blocks_unverified_dispatch(self):
        self.plan(strict=True)
        self.ap("tickets")
        code, out = self.ap("ticket", "01", "start")
        self.assertNotEqual(code, 0)
        self.assertIn("строгая маршрутизация", out)
        sha = self.commit("T01")
        code, out = self.ap("ticket", "01", "done", "--tests", "1/0", "--commit", sha)
        self.assertNotEqual(code, 0)
        self.assertIn("строгая маршрутизация", out)
        caps = os.path.join(self.a, "model-capabilities.json")
        with open(caps, "w", encoding="utf-8") as target:
            json.dump({"provider": "anthropic", "model_selection": True,
                       "models": {"haiku": ["low", "high"]}}, target)
        code, out = self.ap("ticket", "01", "route", "--provider", "anthropic",
                            "--model", "haiku", "--effort", "high", "--reason", "simple",
                            "--capabilities", caps)
        self.assertEqual(code, 0, out)
        route = self.state()["tickets"][0]["routing"]
        self.assertTrue(route["verified"])
        self.assertIn("shopfloor-executor-01-karkas", route["agentType"])
        self.assertTrue(os.path.isfile(os.path.join(self.root, route["agentFile"])))
        code, out = self.ap("ticket", "01", "start")
        self.assertEqual(code, 0, out)
        with open(os.path.join(self.root, route["agentFile"]), "a", encoding="utf-8") as profile_file:
            profile_file.write("\n# modified")
        self.ap("ticket", "01", "reset")
        code, out = self.ap("ticket", "01", "start")
        self.assertNotEqual(code, 0)
        self.assertIn("строгая маршрутизация", out)

    # ── strict Claude runs: attestation gate on done ───────────────────────
    def routed_ticket(self, strict=True, provider="anthropic", enforced=True):
        """Route and start ticket 01; return its routed agent name."""
        self.plan(strict=strict)
        self.ap("tickets")
        model = "haiku" if provider == "anthropic" else "gpt-6-luna"
        caps = os.path.join(self.a, "model-capabilities.json")
        with open(caps, "w", encoding="utf-8") as target:
            json.dump({"provider": provider, "model_selection": True,
                       "effort_selection": enforced, "models": {model: ["low", "high"]}}, target)
        code, out = self.ap("ticket", "01", "route", "--provider", provider,
                            "--model", model, "--effort", "high" if provider == "anthropic" else "low", "--reason", "simple",
                            "--capabilities", caps)
        self.assertEqual(code, 0, out)
        code, out = self.ap("ticket", "01", "start")
        self.assertEqual(code, 0, out)
        return self.state()["tickets"][0]["routing"]["agentType"]

    def seal(self, line):
        """Sign a hook line like claude_attest.py does in a gateSigned run."""
        if isinstance(line, str) or not self.state().get("gateSigned"):
            return line
        with mock.patch.dict(os.environ, {"SHOPFLOOR_HOME": self.home}):
            return dict(line, sig=gate_sign.sign(line))

    def attest(self, *lines):
        with open(os.path.join(self.a, "attestations.jsonl"), "w", encoding="utf-8") as f:
            for line in lines:
                line = self.seal(line)
                f.write((line if isinstance(line, str) else json.dumps(line)) + "\n")

    def attest_routes(self):
        """Matching hook evidence for every routed (alias) ticket, so strict done passes."""
        lines = []
        for tk in self.state()["tickets"]:
            route = tk.get("routing")
            if route:
                lines += [self.post(route["agentType"], "claude-%s-5-5" % route["model"]),
                          self.pre(route["agentType"], route["effort"])]
        self.attest(*lines)

    @staticmethod
    def post(agent, model="claude-haiku-5-5", used=None):
        return {"event": "PostToolUse", "agent_type": agent, "agent_id": "a1",
                "effort": None, "resolved_model": model, "models_used": used,
                "status": "completed"}

    @staticmethod
    def pre(agent, effort="high"):
        return {"event": "PreToolUse", "agent_type": agent, "agent_id": "a1",
                "effort": effort, "resolved_model": None, "models_used": None,
                "status": None}

    def finish_01(self):
        return self.ap("ticket", "01", "done", "--tests", "1/0",
                       "--commit", self.commit("T01"), "--placeholder", "R05")

    def assert_blocked(self, needle):
        code, out = self.finish_01()
        self.assertEqual(code, 2, out)
        self.assertIn(needle, out)
        tk = self.state()["tickets"][0]
        self.assertEqual(tk["status"], "in-progress")
        self.assertNotIn("attestation", tk)

    def test_strict_claude_done_blocked_without_attestation(self):
        agent = self.routed_ticket()
        self.assert_blocked("attestations.jsonl")
        # Malformed lines and another agent's evidence are not evidence either.
        self.attest("{", "[]", self.post("shopfloor-executor-02-priem"),
                    self.pre("shopfloor-executor-02-priem"))
        self.assert_blocked(agent)

    def test_strict_claude_done_blocked_on_wrong_model(self):
        agent = self.routed_ticket()
        self.attest(self.post(agent, "claude-sonnet-5-5"), self.pre(agent))
        self.assert_blocked("haiku")

    def test_strict_claude_done_blocked_when_models_used_has_other_model(self):
        agent = self.routed_ticket()
        self.attest(self.post(agent, used=["claude-haiku-5-5", "claude-sonnet-5-5"]),
                    self.pre(agent))
        self.assert_blocked("claude-sonnet-5-5")

    def test_strict_claude_done_blocked_on_wrong_effort(self):
        agent = self.routed_ticket()
        self.attest(self.post(agent), self.pre(agent, "low"))
        self.assert_blocked("effort")
        self.attest(self.post(agent), self.pre(agent), self.pre(agent, "low"))
        self.assert_blocked("low")

    def test_strict_claude_done_allowed_with_matching_attestation(self):
        agent = self.routed_ticket()
        # Route alias "haiku" matches the resolved full ID claude-haiku-5-5.
        self.attest(self.post(agent, used=["claude-haiku-5-5"]), self.pre(agent))
        code, out = self.finish_01()
        self.assertEqual(code, 0, out)
        tk = self.state()["tickets"][0]
        self.assertEqual(tk["status"], "done")
        self.assertEqual(tk["attestation"],
                         {"model": "claude-haiku-5-5", "effort": "high", "lines": 2})

    def test_strict_init_creates_key_and_marks_run_signed(self):
        self.routed_ticket()
        self.assertTrue(os.path.isfile(os.path.join(self.home, "gate.key")))
        st = self.state()
        self.assertIs(st["gateSigned"], True)
        self.assertEqual(len(st["tickets"][0]["routing"]["sig"]), 64)
        self.assertFalse(os.path.exists(os.path.join(self.a, "gate.key")))

    def test_signed_run_rejects_unsigned_attestation_line(self):
        agent = self.routed_ticket()
        lines = [self.post(agent), self.pre(agent)]
        with open(os.path.join(self.a, "attestations.jsonl"), "w", encoding="utf-8") as f:
            f.write("".join(json.dumps(x) + "\n" for x in lines))  # forged: no sig
        self.assert_blocked("нет строк агента")

    def test_signed_run_rejects_forged_routing_field(self):
        agent = self.routed_ticket()
        self.attest(self.post(agent), self.pre(agent))
        st = self.state()
        st["tickets"][0]["routing"]["reason"] = "forged"
        with open(os.path.join(self.a, "state.js"), "w", encoding="utf-8") as f:
            f.write("window.STATE = " + json.dumps(st))
        code, out = self.finish_01()
        self.assertNotEqual(code, 0)
        self.assertIn("подпись маршрута", out)

    def test_signed_run_without_key_stops_and_does_not_recreate_it(self):
        agent = self.routed_ticket()
        self.attest(self.post(agent), self.pre(agent))
        os.remove(os.path.join(self.home, "gate.key"))
        code, out = self.finish_01()
        self.assertNotEqual(code, 0)
        self.assertIn("нет ключа подписи, запусти init заново", out)
        self.assertFalse(os.path.exists(os.path.join(self.home, "gate.key")))

    def strip_signing(self, keep_mark=False):
        """What a Bash-capable executor can do to state.js without the key."""
        st = self.state()
        st["gateSigned"] = False
        if not keep_mark:
            st.pop("gateMark", None)
        st["tickets"][0]["routing"].pop("sig", None)
        with open(os.path.join(self.a, "state.js"), "w", encoding="utf-8") as f:
            f.write("window.STATE = " + json.dumps(st))

    # ── out-of-project run record (B02) ────────────────────────────────────
    def edit_state(self, **changes):
        st = self.state()
        st.update(changes)
        with open(os.path.join(self.a, "state.js"), "w", encoding="utf-8") as f:
            f.write("window.STATE = " + json.dumps(st))

    def record_file(self):
        digest = hashlib.sha256(os.path.normcase(os.path.realpath(self.root)).encode("utf-8")).hexdigest()
        return os.path.join(self.home, "runs", digest)

    def test_strict_init_writes_signed_record_outside_the_project(self):
        self.routed_ticket()
        record = json.loads(read(self.record_file()))
        st = self.state()
        self.assertEqual(record["run"], "%s|%s" % (st["slug"], st["startedAt"]))
        self.assertIs(record["finished"], False)
        self.assertTrue(gate_sign.verify(record, record["sig"]))
        self.assertFalse(os.path.exists(os.path.join(self.a, "runs")))

    def test_non_strict_init_and_sequential_switch_drop_the_record(self):
        self.init(strict=True)
        self.assertTrue(os.path.isfile(self.record_file()))
        self.assertEqual(self.ap("execution", "sequential-host")[0], 0)
        self.assertFalse(os.path.exists(self.record_file()))
        self.assertEqual(self.ap("tickets")[0], 0)  # the switched run is not read as forged
        self.assertEqual(self.ap("init", "--slug", "again", "--force", "--strict-routing")[0], 0)
        self.assertTrue(os.path.isfile(self.record_file()))
        self.assertEqual(self.ap("init", "--slug", "plain", "--force")[0], 0)
        self.assertFalse(os.path.exists(self.record_file()))

    def test_state_with_strict_switched_off_is_forged_when_the_record_says_signed(self):
        agent = self.routed_ticket()
        self.attest(self.post(agent), self.pre(agent))
        self.edit_state(strictRouting=False)  # keeps the mark and the route signature
        code, out = self.finish_01()
        self.assertNotEqual(code, 0)
        self.assertIn("маркер подписи", out)
        self.assertNotEqual(self.state()["tickets"][0]["status"], "done")

    def test_finished_state_without_a_finish_record_is_forged(self):
        agent = self.routed_ticket()
        self.attest(self.post(agent), self.pre(agent))
        self.edit_state(finishedAt="2026-11-03T00:00:00Z")
        code, out = self.finish_01()
        self.assertNotEqual(code, 0)
        self.assertIn("маркер подписи", out)

    def test_old_unsigned_run_is_not_stopped_by_a_key_made_for_another_project(self):
        agent = self.routed_ticket()
        self.attest(self.post(agent), self.pre(agent))
        self.strip_signing()  # a run from before signing: strict, no mark, no sig ...
        os.remove(self.record_file())  # ... and no record; the key exists (another project made it)
        self.assertTrue(os.path.isfile(os.path.join(self.home, "gate.key")))
        code, out = self.finish_01()
        self.assertEqual(code, 0, out)
        self.assertIn("без подписи гейтов", out)

    def test_moved_project_reads_as_unsigned_not_forged(self):
        agent = self.routed_ticket()
        self.attest(self.post(agent), self.pre(agent))
        os.rename(self.record_file(), os.path.join(self.home, "runs", "old-location"))
        code, out = self.finish_01()  # hash of the new root finds nothing
        self.assertEqual(code, 0, out)
        self.assertIn("без подписи гейтов", out)
        self.assertNotIn("маркер подписи", out)

    def test_run_stays_signed_after_the_wip_folder_is_renamed(self):
        agent = self.routed_ticket()
        self.attest(self.post(agent), self.pre(agent))
        old = self.state()["dir"]
        new = old[:-len("--wip")]
        os.rename(os.path.join(self.a, old), os.path.join(self.a, new))
        self.edit_state(dir=new)  # what `finish` does to the folder
        code, out = self.finish_01()
        self.assertEqual(code, 0, out)
        self.assertNotIn("без подписи гейтов", out)

    def test_strict_finish_and_reopen_keep_the_record_in_step(self):
        self.routed_ticket()
        self.attest_routes()
        self.assertEqual(self.finish_01()[0], 0)
        caps = os.path.join(self.a, "model-capabilities.json")
        self.assertEqual(self.ap("ticket", "02", "route", "--provider", "anthropic", "--model", "haiku",
                                 "--effort", "high", "--reason", "simple", "--capabilities", caps)[0], 0)
        self.assertEqual(self.ap("ticket", "02", "start")[0], 0)
        self.attest_routes()
        code, out = self.ap("ticket", "02", "done", "--tests", "5/0", "--commit", self.commit("T02"))
        self.assertEqual(code, 0, out)
        self.ap("stage", "spec")
        self.ap("coverage", "found=0", "fixed=0", "deferred=0")
        self.ap("check-plan")
        self.ap("tests", "5/0")
        self.ap("blind", "checked=4", "matched=4")
        self.git("add", "-A")
        self.git("-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "run")
        code, out = self.ap("finish", "--result", "готово")
        self.assertEqual(code, 0, out)
        self.assertIn("9-lessons.md", out)                          # подсказка про уроки после finish
        self.assertTrue(os.path.isfile(os.path.join(self.a, "profile.md")))
        self.assertFalse(self.state()["dir"].endswith("--wip"))
        self.assertIs(json.loads(read(self.record_file()))["finished"], True)
        self.assertEqual(gate_sign.run_status(self.state(), self.root), "signed")
        self.assertEqual(self.ap("reopen")[0], 0)
        self.assertIs(json.loads(read(self.record_file()))["finished"], False)
        self.assertEqual(gate_sign.run_status(self.state(), self.root), "signed")

    def test_legacy_run_without_mark_and_key_is_accepted_with_warning(self):
        agent = self.routed_ticket()
        self.attest(self.post(agent), self.pre(agent))
        self.strip_signing()
        os.remove(os.path.join(self.home, "gate.key"))  # no key on this machine: a pre-signing run
        code, out = self.finish_01()
        self.assertEqual(code, 0, out)
        self.assertIn("без подписи гейтов", out)

    def test_signed_run_cannot_be_downgraded_by_editing_state(self):
        agent = self.routed_ticket()
        self.attest(self.post(agent), self.pre(agent))
        self.strip_signing()  # gateSigned=false, marker and route sig removed, key still exists
        code, out = self.finish_01()
        self.assertNotEqual(code, 0)
        self.assertIn("маркер подписи", out)
        self.assertNotEqual(self.state()["tickets"][0]["status"], "done")

    def test_false_gate_flag_with_valid_marker_still_enforces_signatures(self):
        agent = self.routed_ticket()
        self.attest(self.post(agent), self.pre(agent))
        self.strip_signing(keep_mark=True)  # the route sig is gone, the marker is intact
        code, out = self.finish_01()
        self.assertNotEqual(code, 0)
        self.assertIn("подпись маршрута", out)

    def test_attestation_survives_ticket_republish(self):
        agent = self.routed_ticket()
        self.attest(self.post(agent), self.pre(agent))
        self.assertEqual(self.finish_01()[0], 0)
        # Any later call that re-publishes tickets from files must keep the evidence.
        self.assertEqual(self.ap("tickets")[0], 0)
        self.assertEqual(self.state()["tickets"][0]["attestation"],
                         {"model": "claude-haiku-5-5", "effort": "high", "lines": 2})

    def test_strict_claude_full_model_id_requires_exact_match(self):
        self.plan(strict=True)
        self.ap("tickets")
        full = "claude-haiku-5-5"
        caps = os.path.join(self.a, "model-capabilities.json")
        with open(caps, "w", encoding="utf-8") as target:
            json.dump({"provider": "anthropic", "model_selection": True,
                       "models": {full: ["low", "high"]}}, target)
        policy = os.path.join(self.a, "model-policy.json")
        with open(policy, "w", encoding="utf-8") as target:
            json.dump({"providers": {"anthropic": {
                "cheap_code": {"model": full, "effort": "high"}}}}, target)
        code, out = self.ap("ticket", "01", "route", "--provider", "anthropic",
                            "--model", full, "--effort", "high", "--reason", "full id",
                            "--capabilities", caps, "--policy", policy)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.ap("ticket", "01", "start")[0], 0)
        agent = self.state()["tickets"][0]["routing"]["agentType"]
        self.attest(self.post(agent, full + "-20261001"), self.pre(agent))
        self.assert_blocked(full)
        self.attest(self.post(agent, full), self.pre(agent))
        code, out = self.finish_01()
        self.assertEqual(code, 0, out)
        self.assertEqual(self.state()["tickets"][0]["attestation"]["model"], full)

    def test_model_only_route_ignores_effort_lines(self):
        agent = self.routed_ticket(enforced=False)
        self.attest(self.post(agent), self.pre(agent, "high"))
        code, out = self.finish_01()
        self.assertEqual(code, 0, out)
        tk = self.state()["tickets"][0]
        self.assertEqual(tk["status"], "done")
        self.assertEqual(tk["attestation"]["model"], "claude-haiku-5-5")

    def test_non_strict_run_unchanged(self):
        self.routed_ticket(strict=False)
        code, out = self.finish_01()
        self.assertEqual(code, 0, out)
        tk = self.state()["tickets"][0]
        self.assertEqual(tk["status"], "done")
        self.assertNotIn("attestation", tk)

    def test_openai_route_unchanged(self):
        self.routed_ticket(provider="openai")
        code, out = self.finish_01()
        self.assertEqual(code, 0, out)
        tk = self.state()["tickets"][0]
        self.assertEqual(tk["status"], "done")
        self.assertNotIn("attestation", tk)

    def test_route_custom_policy_is_applied_and_mutation_blocks_strict_start(self):
        self.plan(strict=True)
        self.ap("tickets")
        caps = os.path.join(self.a, "model-capabilities.json")
        with open(caps, "w", encoding="utf-8") as target:
            json.dump({"provider": "anthropic", "model_selection": True,
                       "models": {"haiku": ["low", "high", "medium"]}}, target)
        policy = os.path.join(self.a, "model-policy.json")
        with open(policy, "w", encoding="utf-8") as target:
            json.dump({"providers": {
                "anthropic": {"cheap_code": {"effort": "medium"}}}}, target)
        args = ("ticket", "01", "route", "--provider", "anthropic",
                "--model", "haiku", "--reason", "approved custom effort",
                "--capabilities", caps, "--policy", policy)
        code, output = self.ap(*args, "--effort", "high")
        self.assertNotEqual(code, 0)
        self.assertIn("не одобрены", output)
        code, output = self.ap(*args, "--effort", "medium")
        self.assertEqual(code, 0, output)
        route = self.state()["tickets"][0]["routing"]
        self.assertEqual(route["effort"], "medium")
        self.assertEqual(route["policyFile"], ".shopfloor/model-policy.json")
        self.assertEqual(len(route["policySha"]), 64)
        code, output = self.ap("ticket", "01", "start")
        self.assertEqual(code, 0, output)
        self.ap("ticket", "01", "reset")
        with open(policy, "w", encoding="utf-8") as target:
            json.dump({"providers": {
                "anthropic": {"cheap": {"effort": "low"}}}}, target)
        code, output = self.ap("ticket", "01", "start")
        self.assertNotEqual(code, 0)
        self.assertIn("строгая маршрутизация", output)
        self.assertEqual(self.state()["tickets"][0]["status"], "pending")

    def test_route_policy_outside_project_is_denied(self):
        self.plan(strict=True)
        self.ap("tickets")
        caps = os.path.join(self.a, "model-capabilities.json")
        with open(caps, "w", encoding="utf-8") as target:
            json.dump({"provider": "anthropic", "model_selection": True,
                       "models": {"haiku": ["low", "high"]}}, target)
        path = os.path.join(os.path.dirname(self.root), "external-policy.json")
        code, output = self.ap(
            "ticket", "01", "route", "--provider", "anthropic",
            "--model", "haiku", "--effort", "high",
            "--reason", "route", "--capabilities", caps,
            "--policy", path)
        self.assertNotEqual(code, 0)
        self.assertIn("внутри проекта", output)

    def test_route_rejects_unapproved_model_even_with_host_advertisement(self):
        self.plan()
        self.ap("tickets")
        caps = os.path.join(self.a, "model-capabilities.json")
        with open(caps, "w", encoding="utf-8") as target:
            json.dump({"provider": "anthropic", "model_selection": True,
                       "models": {"fable": ["high"], "haiku": ["low", "high"]}}, target)
        code, out = self.ap("ticket", "01", "route", "--provider", "anthropic",
                            "--model", "fable", "--effort", "high", "--reason", "default",
                            "--capabilities", caps)
        self.assertNotEqual(code, 0)
        self.assertIn("не одобрены", out)

    def test_usage_is_deduplicated_and_budget_blocks_new_work(self):
        self.plan()
        self.ap("tickets")
        params = ("usage", "01", "--call-id", "host:001",
                  "--input", "150", "--output", "20", "--source", "host-reported")
        code, out = self.ap(*params)
        self.assertEqual(code, 0, out)
        code, out = self.ap(*params)
        self.assertEqual(code, 0, out)
        events = self.state()["usageEvents"]
        self.assertEqual(len(events), 1)
        self.assertEqual((events[0]["input"], events[0]["output"]), (150, 20))
        code, out = self.ap("budget", "--tokens", "160")
        self.assertEqual(code, 0, out)
        code, out = self.ap("ticket", "01", "start")
        self.assertNotEqual(code, 0)
        self.assertIn("лимит известных токенов достигнут", out)

    def test_usage_rejects_conflicting_id_and_invalid_counts(self):
        self.plan()
        self.ap("tickets")
        code, out = self.ap("usage", "01", "--call-id", "call-001",
                            "--input", "13", "--output", "2", "--source", "manual")
        self.assertEqual(code, 0, out)
        code, out = self.ap("usage", "01", "--call-id", "call-001",
                            "--input", "20", "--output", "2", "--source", "manual")
        self.assertNotEqual(code, 0)
        self.assertIn("уже существует", out)
        code, out = self.ap("usage", "01", "--call-id", "call-002",
                            "--input", "-2", "--output", "3", "--source", "manual")
        self.assertNotEqual(code, 0)
        self.assertEqual(len(self.state()["usageEvents"]), 1)

    def test_set_cannot_override_protected_accounting_state(self):
        self.init()
        code, out = self.ap("set", "strictRouting=null")
        self.assertNotEqual(code, 0)
        self.assertIn("разрешены только", out)
        code, out = self.ap("set", "budgetTokens=1")
        self.assertNotEqual(code, 0)

    def test_retry_requires_diagnosed_cause_and_respects_limit(self):
        self.plan(strict=True)
        self.ap("tickets")
        code, out = self.ap("ticket", "01", "retry")
        self.assertNotEqual(code, 0)
        self.assertIn("подтверждённой модели", out)  # route required even for retry
        # The non-strict mode supports bounded, diagnosed retries for legacy projects.
        self.state()
        # Initialize a second test run with the legacy mode in a fresh instance below.

    def test_legacy_retry_is_capped_and_does_not_escalate_environment(self):
        self.plan()
        self.ap("tickets")
        code, out = self.ap("ticket", "01", "retry", "--cause", "environment")
        self.assertNotEqual(code, 0)
        self.assertIn("повтор не разрешён", out)
        code, out = self.ap("ticket", "01", "retry", "--cause", "tests")
        self.assertEqual(code, 0, out)
        code, out = self.ap("ticket", "01", "retry", "--cause", "tests")
        self.assertEqual(code, 0, out)
        code, out = self.ap("ticket", "01", "retry", "--cause", "tests")
        self.assertNotEqual(code, 0)
        self.assertIn("предел повторов", out)
        self.assertEqual(self.state()["tickets"][0]["retries"], 2)
        self.assertEqual(self.state()["tickets"][0]["retryAdvice"]["model"], "same")

    def test_recover_crash_after_git_worktree_add_before_state_save(self):
        self.plan(isolated=True)
        self.ap("tickets")
        self.git("add", ".gitignore")
        self.commit("baseline")
        result = subprocess.run(
            [sys.executable, os.path.join(self.a, "worktrees.py"), "create", "01",
             "--root", self.root], text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(self.state()["tickets"][0].get("worktree"))
        code, out = self.ap("worktree", "01", "recover")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.state()["tickets"][0]["worktree"]["status"], "prepared")
        code, out = self.ap("ticket", "01", "start")
        self.assertEqual(code, 0, out)

    def test_recover_crash_after_cherry_pick_before_state_save(self):
        self.plan(isolated=True)
        self.ap("tickets")
        self.git("add", ".gitignore")
        self.commit("baseline")
        self.git("config", "user.email", "t@t")
        self.git("config", "user.name", "t")
        code, out = self.ap("worktree", "01", "prepare")
        self.assertEqual(code, 0, out)
        code, out = self.ap("ticket", "01", "start")
        self.assertEqual(code, 0, out)
        wt = self.state()["tickets"][0]["worktree"]
        (os.makedirs(os.path.join(wt["cwd"], "src", "core"), exist_ok=True))
        with open(os.path.join(wt["cwd"], "src", "core", "recover.txt"), "w", encoding="utf-8") as f:
            f.write("safe after restart\n")
        self.git("-C", wt["cwd"], "add", "src/core/recover.txt")
        self.git("-C", wt["cwd"], "commit", "-qm", "T01 recover")
        # Simulate power loss: Git cherry-pick completed but ap.py state write did not.
        result = subprocess.run(
            [sys.executable, os.path.join(self.a, "worktrees.py"), "land", "01",
             "--root", self.root, "--base", wt["baseCommit"], "--zone", "src/core/"],
            text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.state()["tickets"][0]["worktree"]["status"], "prepared")
        code, out = self.ap("worktree", "01", "recover", "--tests", "4/0")
        self.assertEqual(code, 0, out)
        landed = self.state()["tickets"][0]["worktree"]["landedCommit"]
        self.assertEqual(self.state()["tickets"][0]["worktree"]["status"], "landed")
        code, out = self.ap("ticket", "01", "done", "--commit", landed[:12])
        self.assertEqual(code, 0, out)
        self.assertEqual(self.state()["tickets"][0]["status"], "done")

    def test_reset_refuses_unreleased_worktree(self):
        self.plan(isolated=True)
        self.ap("tickets")
        self.git("add", ".gitignore")
        self.commit("baseline")
        self.ap("worktree", "01", "prepare")
        code, out = self.ap("ticket", "01", "reset")
        self.assertNotEqual(code, 0)
        self.assertIn("освободи worktree", out)

    def test_ticket_cannot_be_started_twice(self):
        self.plan()
        self.ap("tickets")
        code, out = self.ap("ticket", "01", "start")
        self.assertEqual(code, 0, out)
        code, out = self.ap("ticket", "01", "start")
        self.assertNotEqual(code, 0)
        self.assertIn("только из pending", out)

    def test_recover_deleted_worktree_after_cleanup_crash(self):
        self.plan(isolated=True)
        self.ap("tickets")
        self.git("add", ".gitignore")
        self.commit("baseline")
        self.git("config", "user.email", "t@t")
        self.git("config", "user.name", "t")
        code, out = self.ap("worktree", "01", "prepare")
        self.assertEqual(code, 0, out)
        self.ap("ticket", "01", "start")
        wt = self.state()["tickets"][0]["worktree"]
        os.makedirs(os.path.join(wt["cwd"], "src", "core"), exist_ok=True)
        with open(os.path.join(wt["cwd"], "src", "core", "cleanup-proof.txt"), "w", encoding="utf-8") as f:
            f.write("proof\n")
        self.git("-C", wt["cwd"], "add", "src/core/cleanup-proof.txt")
        self.git("-C", wt["cwd"], "commit", "-qm", "T01 cleanup")
        code, out = self.ap("worktree", "01", "land", "--tests", "3/0")
        self.assertEqual(code, 0, out)
        landed = self.state()["tickets"][0]["worktree"]["landedCommit"]
        code, out = self.ap("ticket", "01", "done", "--commit", landed[:12])
        self.assertEqual(code, 0, out)
        # Simulate crash after deletion of Git worktree, before saving status.
        clean = subprocess.run([sys.executable, os.path.join(self.a, "worktrees.py"),
                                "remove", "01", "--root", self.root,
                                "--acknowledge-loss"], capture_output=True, text=True)
        self.assertEqual(clean.returncode, 0, clean.stdout + clean.stderr)
        self.assertEqual(self.state()["tickets"][0]["worktree"]["status"], "landed")
        code, out = self.ap("worktree", "01", "recover")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.state()["tickets"][0]["worktree"]["status"], "released")
        code, out = self.ap("worktree", "01", "release")
        self.assertEqual(code, 0, out)

    def test_plan_models_batch_preview_without_capabilities_never_attests_child(self):
        self.plan(strict=True)
        self.ap("tickets")
        code, payload = self.ap("plan-models", "--provider", "anthropic")
        self.assertEqual(code, 0, payload)
        plan = json.loads(payload)
        self.assertEqual(plan["status"], "advisory")
        self.assertEqual([t["ticket"] for t in plan["tickets"]], ["01", "02"])
        self.assertTrue(all(t["status"] == "blocked" for t in plan["tickets"]))
        for tk in self.state()["tickets"]:
            self.assertNotIn("routing", tk)
            self.assertEqual(tk["plannedRouting"]["status"], "blocked")
            self.assertIn(tk["plannedRouting"]["profile"], ("cheap", "balanced", "strong"))
        self.assertFalse(os.path.isdir(os.path.join(self.root, ".claude", "agents")))
        code, output = self.ap("ticket", "01", "start")
        self.assertNotEqual(code, 0, output)
        self.assertIn("строгая маршрутизация", output)

    def test_plan_models_preview_survives_ticket_republish_and_check_plan(self):
        self.plan(strict=True)
        self.ap("tickets")
        code, output = self.ap("plan-models", "--provider", "openai")
        self.assertEqual(code, 0, output)
        before = {t["id"]: t["plannedRouting"] for t in self.state()["tickets"]}
        self.assertTrue(all(not p["applied"] for p in before.values()))
        self.assertTrue(all(p["status"] == "blocked" for p in before.values()))
        for cmd in ("tickets", "check-plan", "tickets"):
            code, output = self.ap(cmd)
            self.assertEqual(code, 0, output)
            after = {t["id"]: t.get("plannedRouting")
                     for t in self.state()["tickets"]}
            self.assertEqual(after, before, "lost planning result on " + cmd)
            self.assertTrue(all("routing" not in t for t in self.state()["tickets"]))

        # A changed ticket must not inherit a cached recommendation.
        self.write("tickets/01-karkas.md", ticket(
            "01", "Changed password reset migration", "R01, R05", "—",
            ["src/core/"], 1, risk="высокий"))
        code, output = self.ap("tickets")
        self.assertEqual(code, 0, output)
        by_id = {t["id"]: t for t in self.state()["tickets"]}
        self.assertNotIn("plannedRouting", by_id["01"])
        self.assertEqual(by_id["02"]["plannedRouting"], before["02"])
        code, output = self.ap("plan-models", "--provider", "openai")
        self.assertEqual(code, 0, output)
        refreshed = {t["id"]: t["plannedRouting"] for t in self.state()["tickets"]}
        self.assertNotEqual(refreshed["01"]["fingerprint"], before["01"]["fingerprint"])
        self.assertEqual(refreshed["01"]["profile"], "strong")
        self.assertEqual(refreshed["02"], before["02"])

    def test_plan_models_applied_assignments_survive_check_plan(self):
        self.plan(strict=True)
        self.ap("tickets")
        self.ap("check-plan")
        cap = os.path.join(self.a, "model-capabilities.json")
        with open(cap, "w", encoding="utf-8") as stream:
            json.dump({"provider": "anthropic", "model_selection": True,
                       "models": {"haiku": ["low", "high"], "sonnet": ["medium", "high"]}}, stream)
        code, output = self.ap("plan-models", "--provider", "anthropic",
                               "--capabilities", cap, "--apply")
        self.assertEqual(code, 0, output)
        before = {t["id"]: (t["plannedRouting"], t["routing"])
                  for t in self.state()["tickets"]}
        for cmd in ("tickets", "check-plan"):
            code, output = self.ap(cmd)
            self.assertEqual(code, 0, output)
            for t in self.state()["tickets"]:
                self.assertEqual((t["plannedRouting"], t["routing"]), before[t["id"]])
                self.assertTrue(t["plannedRouting"]["applied"])
        # The saved route remains subject to strict profile integrity checks.
        code, output = self.ap("ticket", "01", "start")
        self.assertEqual(code, 0, output)

        # Rewriting a still-pending ticket invalidates both records, but does
        # not delete an older native file (which might belong to the owner).
        old_agent = os.path.join(self.root, before["02"][1]["agentFile"])
        self.assertTrue(os.path.isfile(old_agent))
        self.write("tickets/02-priem.md", ticket(
            "02", "Updated authentication migration", "R01.1, R02, A01", "01",
            ["src/bot/"], 2))
        code, output = self.ap("tickets")
        self.assertEqual(code, 0, output)
        refreshed = {t["id"]: t for t in self.state()["tickets"]}
        self.assertNotIn("plannedRouting", refreshed["02"])
        self.assertNotIn("routing", refreshed["02"])
        self.assertTrue(os.path.isfile(old_agent))
        self.assertEqual(refreshed["01"]["routing"], before["01"][1])

    def test_plan_models_apply_requires_current_g3_plan_contract(self):
        self.plan(strict=True)
        self.ap("tickets")
        cap = os.path.join(self.a, "model-capabilities.json")
        with open(cap, "w", encoding="utf-8") as out:
            json.dump({"provider": "anthropic", "model_selection": True,
                       "models": {"haiku": ["low", "high"], "sonnet": ["medium", "high"]}}, out)

        # Advisory is safe before check-plan, but materializing native profiles
        # must not bypass G3 even with a permissive synthetic capability file.
        code, preview = self.ap("plan-models", "--provider", "anthropic")
        self.assertEqual(code, 0, preview)
        code, denied = self.ap("plan-models", "--provider", "anthropic",
                               "--capabilities", cap, "--apply")
        self.assertNotEqual(code, 0, denied)
        self.assertIn("check-plan", denied)
        self.assertFalse(os.path.isdir(os.path.join(self.root, ".claude", "agents")))
        self.assertTrue(all(not t.get("routing") for t in self.state()["tickets"]))

        code, output = self.ap("check-plan")
        self.assertEqual(code, 0, output)
        self.assertTrue(self.state()["gates"]["G3"]["ok"])

        # Changing requirement wording is a real plan-contract change even
        # when both ticket files and their fingerprints remain unchanged.
        self.write("manifest.md", self.manifest().replace(
            "принимает заявки", "принимает заявки и проверяет права"))
        code, denied = self.ap("plan-models", "--provider", "anthropic",
                               "--capabilities", cap, "--apply")
        self.assertNotEqual(code, 0, denied)
        self.assertIn("check-plan", denied)
        self.assertFalse(os.path.isdir(os.path.join(self.root, ".claude", "agents")))
        self.assertTrue(all(not t.get("routing") for t in self.state()["tickets"]))

        code, output = self.ap("check-plan")
        self.assertEqual(code, 0, output)
        self.assertTrue(self.state()["gates"]["G3"]["ok"])

        # G3's finish contract intentionally excludes status columns, but
        # applying models must detect changes to validation inputs as well.
        original_validation = self.state()["planValidationDigest"]
        self.write("manifest.md", self.manifest().replace("in-ticket", "in-spec"))
        self.assertEqual(self.state()["planValidationDigest"], original_validation)
        code, denied = self.ap("plan-models", "--provider", "anthropic",
                               "--capabilities", cap, "--apply")
        self.assertNotEqual(code, 0, denied)
        self.assertIn("check-plan", denied)
        self.assertFalse(os.path.isdir(os.path.join(self.root, ".claude", "agents")))
        code, output = self.ap("check-plan")
        self.assertEqual(code, 0, output)
        self.assertTrue(self.state()["gates"]["G3"]["ok"])
        code, applied = self.ap("plan-models", "--provider", "anthropic",
                                "--capabilities", cap, "--apply")
        self.assertEqual(code, 0, applied)
        self.assertEqual(json.loads(applied)["status"], "applied")
        self.assertTrue(all(t.get("routing") for t in self.state()["tickets"]))

    def test_plan_models_apply_rejects_failed_g3_without_profiles(self):
        self.plan(strict=True)
        # Requirement R02 is no longer covered by any valid ticket.
        self.write("tickets/02-priem.md", ticket(
            "02", "Orphan requirement", "R99", "01", ["src/bot/"], 2))
        self.ap("tickets")
        code, output = self.ap("check-plan")
        self.assertNotEqual(code, 0, output)
        self.assertIn("R99", output)
        self.assertFalse(self.state()["gates"]["G3"]["ok"])
        self.assertNotIn("planValidationDigest", self.state())
        cap = os.path.join(self.a, "model-capabilities.json")
        with open(cap, "w", encoding="utf-8") as out:
            json.dump({"provider": "anthropic", "model_selection": True,
                       "models": {"haiku": ["low", "high"], "sonnet": ["medium", "high"]}}, out)
        code, output = self.ap("plan-models", "--provider", "anthropic",
                               "--capabilities", cap, "--apply")
        self.assertNotEqual(code, 0, output)
        self.assertIn("check-plan", output)
        self.assertTrue(all(not t.get("routing") for t in self.state()["tickets"]))
        self.assertFalse(os.path.isdir(os.path.join(self.root, ".claude", "agents")))

    def test_plan_models_applies_cheap_and_strong_routes_in_one_planning_call(self):
        self.plan(strict=True)
        # A security-sensitive task must use strong, not a naive low-cost route.
        self.write("tickets/02-priem.md", ticket(
            "02", "Password reset / authentication migration", "R01.1, R02, A01",
            "01", ["src/bot/"], 2, risk="высокий"))
        self.ap("tickets")
        self.ap("check-plan")
        caps = os.path.join(self.a, "model-capabilities.json")
        with open(caps, "w", encoding="utf-8") as out:
            json.dump({"provider": "anthropic", "model_selection": True,
                       "models": {"haiku": ["low", "high"], "sonnet": ["medium", "high"]}}, out)
        code, payload = self.ap("plan-models", "--provider", "anthropic",
                                "--capabilities", caps, "--apply")
        self.assertEqual(code, 0, payload)
        plan = json.loads(payload)
        self.assertEqual(plan["status"], "applied")
        self.assertEqual([t["model"] for t in plan["tickets"]], ["haiku", "sonnet"])
        self.assertEqual([t["effort"] for t in plan["tickets"]], ["high", "high"])
        self.assertEqual([t["profile"] for t in plan["tickets"]], ["cheap", "strong"])
        for tk in self.state()["tickets"]:
            route = tk["routing"]
            self.assertTrue(route["verified"])
            self.assertEqual(route["model"], tk["plannedRouting"]["model"])
            self.assertEqual(route["effort"], tk["plannedRouting"]["effort"])
            self.assertTrue(os.path.isfile(os.path.join(self.root, route["agentFile"])))
        code, output = self.ap("ticket", "01", "start")
        self.assertEqual(code, 0, output)
        self.assertEqual(self.state()["tickets"][0]["status"], "in-progress")

    def write_anthropic_caps(self):
        cap = os.path.join(self.a, "model-capabilities.json")
        with open(cap, "w", encoding="utf-8") as out:
            json.dump({"provider": "anthropic", "model_selection": True,
                       "models": {"haiku": ["low", "high"], "sonnet": ["medium", "high"]}}, out)
        return cap

    def test_plan_models_strict_claude_apply_registers_role_agents(self):
        # T16: Claude Code loads agents at session start, so Phase 4 must create
        # the reviewer, blind-acceptance and explorer profiles with the executors.
        import hashlib
        self.plan(strict=True)
        self.ap("tickets")
        self.ap("check-plan")
        cap = self.write_anthropic_caps()
        code, payload = self.ap("plan-models", "--provider", "anthropic",
                                "--capabilities", cap, "--apply")
        self.assertEqual(code, 0, payload)
        roles = self.state()["roleAgents"]
        self.assertEqual(json.loads(payload)["roleAgents"], roles)
        run_id = self.state()["dir"].replace("--wip", "")
        expected = {"reviewer": ("sonnet", "high"), "acceptance": ("sonnet", "medium"),
                    "explorer": ("haiku", "low")}
        self.assertEqual(sorted(roles), sorted(expected))
        sys.path.insert(0, self.a)
        shutil.copy(os.path.join(SKILL, "tools", "claude_agent_guard.py"), self.a)
        try:
            import claude_agent_guard
        finally:
            sys.path.remove(self.a)
        for role, (model, effort) in expected.items():
            with self.subTest(role=role):
                agent = roles[role]
                self.assertEqual(agent["agentType"], "shopfloor-%s-%s" % (role, run_id))
                self.assertEqual((agent["model"], agent["effort"]), (model, effort))
                with open(os.path.join(self.root, agent["agentFile"]), "rb") as f:
                    self.assertEqual(hashlib.sha256(f.read()).hexdigest(), agent["profileSha"])
                ok, why = claude_agent_guard.decision(
                    {"tool_name": "Agent", "tool_input": {"subagent_type": agent["agentType"]}},
                    self.root)
                self.assertTrue(ok, why)
        code, again = self.ap("plan-models", "--provider", "anthropic",
                              "--capabilities", cap, "--apply")
        self.assertEqual(code, 0, again)
        self.assertEqual(self.state()["roleAgents"], roles)

    def test_plan_models_role_agents_only_in_strict_runs(self):
        self.plan(strict=False)
        self.ap("tickets")
        self.ap("check-plan")
        cap = self.write_anthropic_caps()
        code, payload = self.ap("plan-models", "--provider", "anthropic",
                                "--capabilities", cap, "--apply")
        self.assertEqual(code, 0, payload)
        self.assertNotIn("roleAgents", self.state())
        # два профиля таска + четыре постоянных лёгких, которые пишет `init` обычного прогона; ролей прогона нет
        self.assertEqual(sorted(os.listdir(os.path.join(self.root, ".claude", "agents"))),
                         ["shopfloor-acceptance.md", "shopfloor-executor-01-karkas.md",
                          "shopfloor-executor-02-priem.md", "shopfloor-executor.md",
                          "shopfloor-explorer.md", "shopfloor-reviewer.md"])

    # ── strict Claude runs: one pre-registered repair executor for fix tickets (T17) ──
    def applied_strict_claude_plan(self):
        self.plan(strict=True)
        self.ap("tickets")
        self.ap("check-plan")
        cap = self.write_anthropic_caps()
        code, payload = self.ap("plan-models", "--provider", "anthropic",
                                "--capabilities", cap, "--apply")
        self.assertEqual(code, 0, payload)
        return cap, json.loads(payload)

    def fix_ticket(self, tid, cap):
        self.write("tickets/%s-branch-fix.md" % tid, ticket(
            tid, "Ремонт ветки", "R01", "—", ["src/core/"], 3, "да — ремонт ветки", "сильная"))
        self.assertEqual(self.ap("tickets")[0], 0)
        code, out = self.ap("ticket", tid, "route", "--provider", "anthropic",
                            "--reason", "fix-now", "--capabilities", cap)
        self.assertEqual(code, 0, out)

    def append_attest(self, *lines):
        with open(os.path.join(self.a, "attestations.jsonl"), "a", encoding="utf-8") as f:
            for line in lines:
                f.write(json.dumps(self.seal(line)) + "\n")

    def finish(self, tid):
        return self.ap("ticket", tid, "done", "--tests", "1/0", "--commit", self.commit(tid))

    def test_strict_claude_apply_registers_repair_executor_and_closes_plan(self):
        import hashlib
        _, payload = self.applied_strict_claude_plan()
        state = self.state()
        repair = state["repairAgent"]
        self.assertEqual(payload["repairAgent"], repair)
        run_id = state["dir"].replace("--wip", "")
        self.assertEqual(repair["agentType"], "shopfloor-executor-repair-" + run_id)
        self.assertEqual((repair["model"], repair["effort"]), ("sonnet", "high"))
        text = read(os.path.join(self.root, repair["agentFile"]))
        self.assertIn("tools: Read, Grep, Glob, Bash, Edit, Write\n", text)
        with open(os.path.join(self.root, repair["agentFile"]), "rb") as f:
            self.assertEqual(hashlib.sha256(f.read()).hexdigest(), repair["profileSha"])
        # T17: the Phase-4 stop leaves plan done and build pending.
        self.assertEqual(self.stage("plan")["status"], "done")
        self.assertEqual(self.stage("build")["status"], "pending")

    def test_fix_ticket_routes_to_repair_executor_without_new_profile(self):
        cap, _ = self.applied_strict_claude_plan()
        agents = os.path.join(self.root, ".claude", "agents")
        before = sorted(os.listdir(agents))
        self.fix_ticket("F1", cap)
        self.assertEqual(sorted(os.listdir(agents)), before)
        repair = self.state()["repairAgent"]
        route = next(t for t in self.state()["tickets"] if t["id"] == "F1")["routing"]
        for key in ("agentType", "agentFile", "profileSha", "model", "effort"):
            self.assertEqual(route[key], repair[key])
        self.assertTrue(route["verified"])
        # A mismatching model is refused, not silently replaced.
        code, out = self.ap("ticket", "F1", "route", "--provider", "anthropic",
                            "--model", "haiku", "--effort", "high", "--reason", "x",
                            "--capabilities", cap)
        self.assertNotEqual(code, 0, out)

    def test_repair_executor_evidence_is_attributed_per_fix_ticket(self):
        cap, _ = self.applied_strict_claude_plan()
        agent = self.state()["repairAgent"]["agentType"]
        good = (self.post(agent, "claude-sonnet-5-5"), self.pre(agent, "high"))
        self.fix_ticket("F1", cap)
        self.append_attest(*good)              # older than F1's start: not its evidence
        self.assertEqual(self.ap("ticket", "F1", "start")[0], 0)
        code, out = self.finish("F1")
        self.assertEqual(code, 2, out)
        self.append_attest(*good)
        code, out = self.finish("F1")
        self.assertEqual(code, 0, out)
        f1 = next(t for t in self.state()["tickets"] if t["id"] == "F1")
        self.assertEqual(f1["attestation"]["lines"], 2)
        # F2 on the same agent needs its own fresh evidence; F1's lines do not count.
        self.fix_ticket("F2", cap)
        self.assertEqual(self.ap("ticket", "F2", "start")[0], 0)
        code, out = self.finish("F2")
        self.assertEqual(code, 2, out)
        self.append_attest(*good)
        code, out = self.finish("F2")
        self.assertEqual(code, 0, out)

    def test_only_one_fix_ticket_runs_on_repair_executor(self):
        cap, _ = self.applied_strict_claude_plan()
        self.fix_ticket("F1", cap)
        self.fix_ticket("F2", cap)
        self.assertEqual(self.ap("ticket", "F1", "start")[0], 0)
        code, out = self.ap("ticket", "F2", "start")
        self.assertNotEqual(code, 0, out)
        self.assertEqual(next(t for t in self.state()["tickets"]
                              if t["id"] == "F2")["status"], "pending")

    def test_route_replaces_stale_advisory_planned_routing(self):
        # T16: an advisory `blocked` plan stayed beside the verified route.
        self.plan(strict=True)
        self.ap("tickets")
        code, out = self.ap("plan-models", "--provider", "anthropic")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.state()["tickets"][0]["plannedRouting"]["status"], "blocked")
        cap = self.write_anthropic_caps()
        code, out = self.ap("ticket", "01", "route", "--provider", "anthropic",
                            "--model", "haiku", "--effort", "high", "--reason", "simple",
                            "--capabilities", cap)
        self.assertEqual(code, 0, out)
        tk = self.state()["tickets"][0]
        self.assertTrue(tk["routing"]["verified"])
        self.assertNotIn("plannedRouting", tk)

    def test_plan_models_apply_twice_keeps_volume_maxturns(self):
        # Re-applying must regenerate the same executor profile, including
        # the brief-derived maxTurns (500 lines -> 60), without a content mismatch.
        self.plan(strict=True)
        self.write("tickets/01-karkas.md", ticket(
            "01", "Каркас", "R01, R05", "—", ["src/core/"], 1, "да — фундамент", "сильная"
        ).replace("## Критерии", "**Объём:** 500\n\n## Критерии", 1))
        self.ap("tickets")
        self.ap("check-plan")
        caps = os.path.join(self.a, "model-capabilities.json")
        with open(caps, "w", encoding="utf-8") as out:
            json.dump({"provider": "anthropic", "model_selection": True,
                       "models": {"haiku": ["low", "high"], "sonnet": ["medium", "high"]}}, out)
        for attempt in (1, 2):
            with self.subTest(attempt=attempt):
                code, output = self.ap("plan-models", "--provider", "anthropic",
                                       "--capabilities", caps, "--apply")
                self.assertEqual(code, 0, output)
                route = self.state()["tickets"][0]["routing"]
                text = read(os.path.join(self.root, route["agentFile"]))
                self.assertIn("maxTurns: 60\n", text)
                self.assertIn("color: blue\n", text)

    def verify_model_only_batch(self, provider, models, suffix, marker):
        self.plan(strict=True)
        self.ap("tickets")
        self.ap("check-plan")
        cap = os.path.join(self.a, "model-capabilities.json")
        with open(cap, "w", encoding="utf-8") as out:
            json.dump({"provider": provider, "model_selection": True,
                       "effort_selection": False, "models": models}, out)
        code, payload = self.ap("plan-models", "--provider", provider,
                                "--capabilities", cap, "--apply")
        self.assertEqual(code, 0, payload)
        proposal = json.loads(payload)["tickets"]
        self.assertTrue(all(p["effortEnforced"] is False for p in proposal))
        for task in self.state()["tickets"]:
            route = task["routing"]
            self.assertFalse(route["effortEnforced"])
            self.assertTrue(route["effort"])
            self.assertTrue(route["verified"])
            text = read(os.path.join(self.root, route["agentFile"]))
            self.assertTrue(route["agentFile"].endswith(suffix))
            self.assertNotIn(marker, text)
        if provider == "openai":  # Codex path unchanged: no Claude role profiles
            self.assertNotIn("roleAgents", self.state())
        code, output = self.ap("ticket", "01", "start")
        self.assertEqual(code, 0, output)

    def test_plan_models_batch_claude_model_only(self):
        self.verify_model_only_batch(
            "anthropic", {"haiku": [], "sonnet": []}, ".md", "effort:")

    def test_plan_models_batch_codex_model_only(self):
        self.verify_model_only_batch(
            "openai", {"gpt-6-luna": [], "gpt-6.1-sol": []},
            ".toml", "model_reasoning_effort =")

    def test_plan_models_apply_fail_closed_all_or_nothing_if_one_model_missing(self):
        self.plan(strict=True)
        self.write("tickets/02-priem.md", ticket(
            "02", "Password reset security and credential migration", "R01.1, R02, A01",
            "01", ["src/bot/"], 2))
        self.ap("tickets")
        self.ap("check-plan")
        cap = os.path.join(self.a, "model-capabilities.json")
        with open(cap, "w", encoding="utf-8") as out:
            json.dump({"provider": "anthropic", "model_selection": True,
                       "models": {"haiku": ["low", "high"]}}, out)
        code, output = self.ap("plan-models", "--provider", "anthropic",
                               "--capabilities", cap, "--apply")
        self.assertNotEqual(code, 0, output)
        self.assertIn("blocked", output)
        self.assertTrue(all(not t.get("routing") for t in self.state()["tickets"]))
        self.assertFalse(os.path.isdir(os.path.join(self.root, ".claude", "agents")))

    def test_plan_models_conflicting_agent_file_blocks_entire_batch(self):
        self.plan(strict=True)
        self.ap("tickets")
        self.ap("check-plan")
        cap = os.path.join(self.a, "model-capabilities.json")
        with open(cap, "w", encoding="utf-8") as out:
            json.dump({"provider": "anthropic", "model_selection": True,
                       "models": {"haiku": ["low", "high"], "sonnet": ["medium", "high"]}}, out)
        conflict = os.path.join(self.root, ".claude", "agents",
                                "shopfloor-executor-02-priem.md")
        os.makedirs(os.path.dirname(conflict), exist_ok=True)
        with open(conflict, "w", encoding="utf-8") as out:
            out.write("user-owned profile: do not overwrite")
        code, output = self.ap("plan-models", "--provider", "anthropic",
                               "--capabilities", cap, "--apply")
        self.assertNotEqual(code, 0, output)
        self.assertIn("профиль существует", output)
        self.assertFalse(os.path.exists(os.path.join(
            self.root, ".claude", "agents", "shopfloor-executor-01-karkas.md")))
        with open(conflict, encoding="utf-8") as profile_file:
            self.assertEqual(profile_file.read(),
                             "user-owned profile: do not overwrite")
        self.assertTrue(all("routing" not in t for t in self.state()["tickets"]))

    def test_plan_models_rejects_stale_ticket_or_sequential_host_or_no_cap_apply(self):
        self.plan(strict=True)
        self.ap("tickets")
        code, out = self.ap("plan-models", "--provider", "anthropic", "--apply")
        self.assertNotEqual(code, 0, out)
        self.write("tickets/01-karkas.md", ticket(
            "01", "Changed after tickets were published", "R01", "—", ["src/core/"], 1))
        code, out = self.ap("plan-models", "--provider", "anthropic")
        self.assertNotEqual(code, 0, out)
        self.assertIn("tickets", out.lower())
        self.assertFalse(any(t.get("plannedRouting") for t in self.state()["tickets"]))
        other = self.ap("init", "--slug", "repair-bot", "--title", "Бот",
                        "--skill-dir", SKILL, "--sequential-host", "--force")
        self.assertEqual(other[0], 0, other[1])
        self.write("tickets/01-karkas.md", ticket(
            "01", "A", "R01", "—", ["src/core/"], 1))
        self.ap("tickets")
        code, out = self.ap("plan-models", "--provider", "anthropic")
        self.assertNotEqual(code, 0, out)
        self.assertIn("sequential-host", out)

    def test_schedule_machine_readable_dependency_order(self):
        self.plan()
        self.ap("tickets")
        code, payload = self.ap("schedule", "--max-parallel", "2")
        self.assertEqual(code, 0, payload)
        plan = json.loads(payload)
        self.assertEqual([x["ticket"] for x in plan["selected"]], ["01"])
        self.assertEqual(plan["selected"][0]["action"], "start")
        self.assertEqual(plan["blocked"][0]["reason"], "dependencies")
        self.assertFalse(plan["automaticLaunch"])

    def test_controller_two_ticket_real_host_lifecycle_and_failed_test(self):
        """Two actual Git worktrees, trusted tests and one recoverable red."""
        self.plan(strict=True, isolated=True)
        self.ap("tickets")
        caps = os.path.join(self.a, "model-capabilities.json")
        with open(caps, "w", encoding="utf-8") as out:
            json.dump({"provider": "anthropic", "model_selection": True,
                       "models": {"haiku": ["low", "high"]}}, out)
        for tid in ("01", "02"):
            code, msg = self.ap("ticket", tid, "route", "--provider", "anthropic",
                                "--model", "haiku", "--effort", "high",
                                "--reason", "synthetic", "--capabilities", caps)
            self.assertEqual(code, 0, msg)
        self.attest_routes()
        self.git("config", "user.email", "test@example.invalid")
        self.git("config", "user.name", "Shopfloor Controller Test")
        os.makedirs(os.path.join(self.root, "src", "core"), exist_ok=True)
        os.makedirs(os.path.join(self.root, "src", "bot"), exist_ok=True)
        with open(os.path.join(self.root, "src", "core", "calc.py"), "w", encoding="utf-8") as f:
            f.write("def add(a,b): return a-b\n")
        with open(os.path.join(self.root, "src", "bot", "calc.py"), "w", encoding="utf-8") as f:
            f.write("def mul(a,b): return a+b\n")
        with open(os.path.join(self.root, "test_core.py"), "w", encoding="utf-8") as f:
            f.write("import unittest\nfrom src.core.calc import add\n"
                    "class Tests(unittest.TestCase):\n"
                    " def test_add(self): self.assertEqual(add(2,3),5)\n")
        with open(os.path.join(self.root, "test_bot.py"), "w", encoding="utf-8") as f:
            f.write("import unittest\nfrom src.bot.calc import mul\n"
                    "class Tests(unittest.TestCase):\n"
                    " def test_mul(self): self.assertEqual(mul(2,3),6)\n")
        self.git("add", "-A")
        self.commit("controller verified fixture")
        def drive(suite=None):
            cmd = [sys.executable, os.path.join(self.a, "controller.py")]
            if suite:
                cmd += ["--suite", suite]
            p = subprocess.run(cmd + ["--advance", "--root", self.root], cwd=self.root,
                               capture_output=True, text=True, encoding="utf-8",
                               errors="replace", timeout=60)
            try:
                obj = json.loads(p.stdout)
            except ValueError:
                self.fail("Controller invalid JSON: " + p.stdout + p.stderr)
            return p.returncode, obj
        code, first = drive()
        self.assertEqual((code, first["completed"]["action"]), (0, "prepare"), first)
        code, second = drive()
        self.assertEqual((code, second["completed"]["action"]), (0, "start"), second)
        code, blocked = drive()
        self.assertEqual(blocked["status"], "blocked", blocked)
        self.assertEqual(blocked["next"]["reason"], "await-separately-approved-pinned-worker")
        wt1 = self.state()["tickets"][0]["worktree"]["cwd"]
        with open(os.path.join(wt1, "src", "core", "calc.py"), "w", encoding="utf-8") as f:
            f.write("def add(a,b): return a+b\n")
        for expected in ("verify", "finalize", "land", "accept", "release"):
            code, result = drive("test_core.py")
            self.assertEqual(code, 0, result)
            self.assertEqual(result["completed"]["action"], expected, result)
            self.assertFalse(result["model_invoked"])
        self.assertEqual(self.state()["tickets"][0]["status"], "done")
        self.assertEqual(self.state()["tickets"][0]["worktree"]["status"], "released")
        for expected in ("prepare", "start"):
            code, obj = drive()
            self.assertEqual(code, 0, obj)
            self.assertEqual(obj["completed"]["action"], expected)
        wt2 = self.state()["tickets"][1]["worktree"]["cwd"]
        with open(os.path.join(wt2, "src", "bot", "calc.py"), "w", encoding="utf-8") as f:
            f.write("def mul(a,b): return a-b\n")
        code, failed = drive("test_bot.py")
        self.assertNotEqual(code, 0)
        self.assertEqual(failed["status"], "blocked")
        self.assertEqual(self.state()["tickets"][1]["status"], "in-progress")
        self.assertFalse(self.state()["tickets"][1].get("testEvidence"))
        with open(os.path.join(wt2, "src", "bot", "calc.py"), "w", encoding="utf-8") as f:
            f.write("def mul(a,b): return a*b\n")
        for expected in ("verify", "finalize", "land", "accept", "release"):
            code, result = drive("test_bot.py")
            self.assertEqual(code, 0, result)
            self.assertEqual(result["completed"]["action"], expected, result)
        self.assertTrue(all(t["status"] == "done" for t in self.state()["tickets"]))
        self.assertFalse(self.git("status", "--porcelain", "--", "src").stdout.strip())
        self.assertEqual((drive()[1])["status"], "blocked")

    def test_schedule_isolated_preparation_and_reservation(self):
        self.plan(isolated=True)
        self.ap("tickets")
        self.git("add", ".gitignore")
        self.commit("bootstrap")
        code, payload = self.ap("schedule")
        self.assertEqual(code, 0, payload)
        plan = json.loads(payload)
        self.assertEqual(plan["selected"][0]["action"], "prepare")
        self.ap("worktree", "01", "prepare")
        code, payload = self.ap("schedule")
        self.assertEqual(code, 0, payload)
        plan = json.loads(payload)
        self.assertEqual(plan["selected"][0]["action"], "start")
        self.assertEqual(plan["reserved"], 1)
        self.assertEqual(plan["selected"][0]["cwd"], self.state()["tickets"][0]["worktree"]["cwd"])

    def test_schedule_blocks_launch_after_recorded_token_threshold(self):
        self.plan()
        self.ap("tickets")
        self.ap("budget", "--tokens", "12")
        self.ap("usage", "01", "--call-id", "test-call-123",
                "--input", "10", "--output", "2", "--source", "manual")
        code, payload = self.ap("schedule")
        self.assertEqual(code, 0, payload)
        self.assertFalse(json.loads(payload)["selected"])
        self.assertIn("recorded-token-budget", [b["reason"] for b in json.loads(payload)["blocked"]])

    def test_strict_isolated_host_evidence_proves_unittest_and_unchanged_code(self):
        self.plan(strict=True, isolated=True)
        self.ap("tickets")
        caps = os.path.join(self.a, "model-capabilities.json")
        with open(caps, "w", encoding="utf-8") as out:
            json.dump({"provider": "anthropic", "model_selection": True,
                       "models": {"haiku": ["low", "high"]}}, out)
        code, out = self.ap("ticket", "01", "route", "--provider", "anthropic",
                            "--model", "haiku", "--effort", "high",
                            "--reason", "synthetic", "--capabilities", caps)
        self.assertEqual(code, 0, out)
        self.attest_routes()
        self.git("config", "user.email", "test@example.invalid")
        self.git("config", "user.name", "Shopfloor Test")
        os.makedirs(os.path.join(self.root, "src", "core"), exist_ok=True)
        with open(os.path.join(self.root, "src", "core", "calc.py"), "w", encoding="utf-8") as out:
            out.write("def add(a, b):\n    return a - b\n")
        with open(os.path.join(self.root, "test_calc.py"), "w", encoding="utf-8") as out:
            out.write("import unittest\nfrom src.core.calc import add\n"
                      "class CalcTest(unittest.TestCase):\n"
                      "    def test_add(self): self.assertEqual(add(2,3),5)\n")
        self.git("add", ".gitignore", "src/core/calc.py", "test_calc.py")
        self.commit("test baseline")
        code, out = self.ap("worktree", "01", "prepare")
        self.assertEqual(code, 0, out)
        self.ap("ticket", "01", "start")
        wt = self.state()["tickets"][0]["worktree"]
        dest = os.path.join(wt["cwd"], "src", "core", "calc.py")
        with open(dest, "w", encoding="utf-8") as out:
            out.write("def add(a, b):\n    return a + b\n")
        code, out = self.ap("worktree", "01", "finalize", "--tests", "1/0")
        self.assertNotEqual(code, 0)
        self.assertIn("host test evidence", out)
        code, out = self.ap("worktree", "01", "verify", "--suite", "test_calc.py")
        self.assertEqual(code, 0, out)
        proof = self.state()["tickets"][0]["testEvidence"]
        self.assertEqual((proof["passed"], proof["failed"]), (1, 0))
        with open(dest, "a", encoding="utf-8") as out_file:
            out_file.write("# changed since independent testing\n")
        code, out = self.ap("worktree", "01", "finalize")
        self.assertNotEqual(code, 0)
        self.assertIn("Source changed after tests", out)
        with open(dest, "w", encoding="utf-8") as out_file:
            out_file.write("def add(a, b):\n    return a + b\n")
        code, out = self.ap("worktree", "01", "finalize", "--tests", "99/0")
        self.assertNotEqual(code, 0)
        self.assertIn("не совпадают", out)
        code, out = self.ap("worktree", "01", "finalize")
        self.assertEqual(code, 0, out)
        code, out = self.ap("worktree", "01", "land", "--tests", "99/0")
        self.assertNotEqual(code, 0)
        code, out = self.ap("worktree", "01", "land")
        self.assertEqual(code, 0, out)
        commit = self.state()["tickets"][0]["worktree"]["landedCommit"]
        code, out = self.ap("ticket", "01", "done", "--commit", commit[:12])
        self.assertEqual(code, 0, out)
        code, out = self.ap("worktree", "01", "release")
        self.assertEqual(code, 0, out)

    @unittest.skipUnless(shutil.which("cargo"), "Cargo not installed on CI host")
    def test_sequential_host_accepts_real_baseline_cargo_suite(self):
        self.plan(sequential=True)
        self.ap("tickets")
        self.git("config", "user.email", "test@example.invalid")
        self.git("config", "user.name", "Shopfloor Cargo Test")
        src = os.path.join(self.root, "src", "core")
        os.makedirs(src, exist_ok=True)
        with open(os.path.join(src, "lib.rs"), "w", encoding="utf-8") as out:
            out.write("pub fn add(a: i32, b: i32) -> i32 { a - b }\n")
        with open(os.path.join(self.root, "Cargo.toml"), "w", encoding="utf-8") as out:
            out.write('[package]\nname="shopfloor_host_fixture"\nversion="0.1.0"\n'
                      'edition="2021"\n[lib]\npath="src/core/lib.rs"\n')
        tests = os.path.join(self.root, "tests")
        os.makedirs(tests, exist_ok=True)
        with open(os.path.join(tests, "smoke.rs"), "w", encoding="utf-8") as out:
            out.write("use shopfloor_host_fixture::add;\n"
                      "#[test]\nfn test_add() { assert_eq!(add(2,3),5); }\n")
        generate = subprocess.run(
            ["cargo", "generate-lockfile", "--offline",
             "--manifest-path", os.path.join(self.root, "Cargo.toml")],
            cwd=self.root, capture_output=True, text=True, timeout=30)
        self.assertEqual(generate.returncode, 0, generate.stderr)
        self.git("add", ".gitignore", "Cargo.toml", "Cargo.lock",
                 "src/core/lib.rs", "tests/smoke.rs")
        self.commit("standalone trusted cargo baseline")
        code, out = self.ap("worktree", "01", "prepare")
        self.assertEqual(code, 0, out)
        code, out = self.ap("ticket", "01", "start")
        self.assertEqual(code, 0, out)
        dest = os.path.join(self.state()["tickets"][0]["worktree"]["cwd"],
                            "src", "core", "lib.rs")
        with open(dest, "w", encoding="utf-8") as stream:
            stream.write("pub fn add(a: i32, b: i32) -> i32 { a + b }\n")
        code, out = self.ap("worktree", "01", "verify",
                            "--suite", "cargo:smoke", "--timeout", "120")
        self.assertEqual(code, 0, out)
        receipt = self.state()["tickets"][0]["testEvidence"]
        self.assertEqual((receipt["runner"], receipt["passed"]), ("cargo-test", 1))
        code, out = self.ap("worktree", "01", "finalize", "--tests", "99/0")
        self.assertNotEqual(code, 0, out)
        code, out = self.ap("worktree", "01", "finalize", "--tests", "1/0")
        self.assertEqual(code, 0, out)
        code, out = self.ap("worktree", "01", "land")
        self.assertEqual(code, 0, out)
        commit = self.state()["tickets"][0]["worktree"]["landedCommit"]
        code, out = self.ap("ticket", "01", "done", "--commit", commit[:12])
        self.assertEqual(code, 0, out)
        code, out = self.ap("worktree", "01", "release")
        self.assertEqual(code, 0, out)
        self.assertIn("a + b", read(os.path.join(src, "lib.rs")))

    def test_host_side_finalize_then_land_and_done(self):
        self.plan(isolated=True)
        self.ap("tickets")
        self.git("config", "user.name", "Shopfloor Test")
        self.git("config", "user.email", "test@example.invalid")
        self.git("add", ".gitignore")
        self.commit("bootstrap")
        code, out = self.ap("worktree", "01", "prepare")
        self.assertEqual(code, 0, out)
        self.ap("ticket", "01", "start")
        wt = self.state()["tickets"][0]["worktree"]
        src = os.path.join(wt["cwd"], "src", "core")
        os.makedirs(src, exist_ok=True)
        with open(os.path.join(src, "change.txt"), "w", encoding="utf-8") as stream:
            stream.write("sandboxed code edit\n")
        code, out = self.ap("worktree", "01", "finalize", "--tests", "2/0")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.state()["tickets"][0]["tests"]["passed"], 2)
        code, out = self.ap("worktree", "01", "land", "--tests", "2/0")
        self.assertEqual(code, 0, out)
        self.assertEqual(read(os.path.join(self.root, "src", "core", "change.txt")),
                         "sandboxed code edit\n")
        commit = self.state()["tickets"][0]["worktree"]["landedCommit"]
        code, out = self.ap("ticket", "01", "done", "--commit", commit[:12])
        self.assertEqual(code, 0, out)
        code, out = self.ap("worktree", "01", "release")
        self.assertEqual(code, 0, out)

    def prepared_isolated_ticket(self):
        self.plan(isolated=True)
        self.ap("tickets")
        self.git("config", "user.name", "Shopfloor Test")
        self.git("config", "user.email", "test@example.invalid")
        with open(os.path.join(self.root, "test_calc.py"), "w", encoding="utf-8") as f:
            f.write("import unittest\n"
                    "class Test(unittest.TestCase):\n"
                    " def test_ok(self): self.assertTrue(True)\n")
        self.git("add", ".gitignore", "test_calc.py")
        self.commit("bootstrap")
        self.assertEqual(self.ap("worktree", "01", "prepare")[0], 0)
        self.ap("ticket", "01", "start")
        wt = self.state()["tickets"][0]["worktree"]["cwd"]
        os.makedirs(os.path.join(wt, "src", "core"), exist_ok=True)
        with open(os.path.join(wt, "src", "core", "change.txt"), "w", encoding="utf-8") as f:
            f.write("edit\n")

    def test_land_without_verify_records_claimed_tests_and_debt(self):
        self.prepared_isolated_ticket()
        self.assertEqual(self.ap("worktree", "01", "finalize", "--tests", "5/0")[0], 0)
        code, out = self.ap("worktree", "01", "land", "--tests", "5/0")
        self.assertEqual(code, 0, out)
        self.assertIn("предупреждение", out)
        self.assertEqual(self.state()["tickets"][0]["testsSource"], "claimed")
        self.assertEqual(self.state()["debt"]["assumptions"],
                         ["тесты тикета 01 не перепроверены хостом"])

    def test_land_after_verify_on_the_committed_head_records_host_tests(self):
        self.prepared_isolated_ticket()
        self.assertEqual(self.ap("worktree", "01", "finalize", "--tests", "1/0")[0], 0)
        code, out = self.ap("worktree", "01", "verify", "--suite", "test_calc.py")
        self.assertEqual(code, 0, out)
        code, out = self.ap("worktree", "01", "land", "--tests", "1/0")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.state()["tickets"][0]["testsSource"], "host")
        self.assertEqual(self.state()["debt"]["assumptions"], [])

    def assert_claimed_with_debt(self, out):
        self.assertIn("предупреждение", out)
        self.assertEqual(self.state()["tickets"][0]["testsSource"], "claimed")
        self.assertEqual(self.state()["debt"]["assumptions"],
                         ["тесты тикета 01 не перепроверены хостом"])

    def test_stale_evidence_from_before_the_commit_is_only_claimed(self):
        self.prepared_isolated_ticket()
        self.assertEqual(self.ap("worktree", "01", "verify", "--suite", "test_calc.py")[0], 0)
        self.assertEqual(self.ap("worktree", "01", "finalize", "--tests", "1/0")[0], 0)   # new HEAD
        code, out = self.ap("worktree", "01", "land", "--tests", "1/0")
        self.assertEqual(code, 0, out)
        self.assert_claimed_with_debt(out)

    def test_evidence_is_stale_after_the_worktree_commit_is_amended(self):
        self.prepared_isolated_ticket()
        self.assertEqual(self.ap("worktree", "01", "finalize", "--tests", "1/0")[0], 0)
        self.assertEqual(self.ap("worktree", "01", "verify", "--suite", "test_calc.py")[0], 0)
        wt = self.state()["tickets"][0]["worktree"]["cwd"]
        with open(os.path.join(wt, "src", "core", "change.txt"), "w", encoding="utf-8") as f:
            f.write("edited after the host run")
        subprocess.run(["git", "-C", wt, "-c", "user.email=t@t", "-c", "user.name=t",
                        "commit", "-qa", "--amend", "--no-edit"], check=True, capture_output=True)
        code, out = self.ap("worktree", "01", "land", "--tests", "1/0")
        self.assertEqual(code, 0, out)
        self.assert_claimed_with_debt(out)

    def test_land_rejects_commit_outside_zone(self):
        self.prepared_isolated_ticket()
        wt = self.state()["tickets"][0]["worktree"]["cwd"]
        os.makedirs(os.path.join(wt, ".claude"), exist_ok=True)
        with open(os.path.join(wt, ".claude", "settings.json"), "w", encoding="utf-8") as f:
            f.write("{}")
        self.git("-C", wt, "add", "-f", ".")
        subprocess.run(["git", "-C", wt, "-c", "user.email=t@t", "-c", "user.name=t",
                        "commit", "-qm", "sneaky"], check=True)
        code, out = self.ap("worktree", "01", "land", "--tests", "1/0")
        self.assertNotEqual(code, 0, out)
        self.assertIn(".claude/settings.json", out)
        self.assertEqual(self.state()["tickets"][0]["worktree"]["status"], "prepared")

    def test_sequential_host_requires_real_host_tests_and_one_active_ticket(self):
        self.plan(sequential=True)
        self.assertTrue(self.state()["sequentialHost"])
        self.assertTrue(self.state()["isolateTickets"])
        self.assertFalse(self.state()["strictRouting"])
        self.ap("tickets")
        self.git("config", "user.name", "Shopfloor Sequential Fixture")
        self.git("config", "user.email", "test@example.invalid")
        os.makedirs(os.path.join(self.root, "src", "core"), exist_ok=True)
        with open(os.path.join(self.root, "src", "core", "calc.py"), "w", encoding="utf-8") as f:
            f.write("def add(a,b): return a-b\n")
        with open(os.path.join(self.root, "test_calc.py"), "w", encoding="utf-8") as f:
            f.write("import unittest\nfrom src.core.calc import add\n"
                    "class Test(unittest.TestCase):\n"
                    " def test_add(self): self.assertEqual(add(2,3), 5)\n")
        self.git("add", ".gitignore", "test_calc.py", "src/core/calc.py")
        self.commit("source and baseline test")
        code, out = self.ap("schedule", "--max-parallel", "2")
        self.assertNotEqual(code, 0, out)  # Never silently schedule two workers.
        code, out = self.ap("schedule", "--max-parallel", "1")
        self.assertEqual(code, 0, out)
        self.assertEqual(json.loads(out)["selected"][0]["action"], "prepare")
        self.assertFalse(json.loads(out)["automaticLaunch"])
        code, out = self.ap("worktree", "01", "prepare")
        self.assertEqual(code, 0, out)
        code, out = self.ap("worktree", "02", "prepare")
        self.assertNotEqual(code, 0, out)
        code, out = self.ap("ticket", "01", "route",
                            "--provider", "anthropic", "--model", "haiku")
        self.assertNotEqual(code, 0, out)  # No invented named agent.
        code, out = self.ap("ticket", "01", "start")
        self.assertEqual(code, 0, out)
        code, out = self.ap("ticket", "02", "start")
        self.assertNotEqual(code, 0, out)
        wt = self.state()["tickets"][0]["worktree"]["cwd"]
        dest = os.path.join(wt, "src", "core", "calc.py")
        with open(dest, "w", encoding="utf-8") as f:
            f.write("def add(a,b): return a+b\n")
        code, out = self.ap("worktree", "01", "finalize", "--tests", "999/0")
        self.assertNotEqual(code, 0, out)
        code, out = self.ap("worktree", "01", "verify", "--suite", "test_calc.py")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.state()["tickets"][0]["testEvidence"]["passed"], 1)
        with open(dest, "a", encoding="utf-8") as f:
            f.write("# tampered\n")
        code, out = self.ap("worktree", "01", "finalize")
        self.assertNotEqual(code, 0, out)
        with open(dest, "w", encoding="utf-8") as f:
            f.write("def add(a,b): return a+b\n")
        for step, args in (
            ("finalize", ()),
            ("land", ()),
        ):
            code, out = self.ap("worktree", "01", step, *args)
            self.assertEqual(code, 0, (step, out))
        commit = self.state()["tickets"][0]["worktree"]["landedCommit"]
        code, out = self.ap("ticket", "01", "done", "--tests", "999/0",
                            "--commit", commit[:12])
        self.assertNotEqual(code, 0, out)
        code, out = self.ap("ticket", "01", "done", "--commit", commit[:12])
        self.assertEqual(code, 0, out)
        code, out = self.ap("worktree", "01", "release")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.state()["tickets"][0]["status"], "done")
        self.assertFalse((self.state()["tickets"][0].get("routing") or {}).get("verified"))

    def test_sequential_host_rejects_incompatible_strict_routing(self):
        args = ("init", "--slug", "repair-bot", "--title", "Бот",
                "--skill-dir", SKILL, "--strict-routing", "--sequential-host")
        code, out = self.ap(*args)
        self.assertNotEqual(code, 0, out)
        self.assertIn("sequential-host", out)
        self.assertFalse(os.path.isfile(os.path.join(self.a, "state.js")))

    def test_isolated_ticket_full_lifecycle(self):
        self.plan(isolated=True)
        self.ap("tickets")
        self.git("add", ".gitignore")
        self.commit("checkpoint: before executor")
        code, out = self.ap("ticket", "01", "start")
        self.assertNotEqual(code, 0)
        self.assertIn("подготовь worktree", out)
        code, out = self.ap("worktree", "02", "prepare")
        self.assertNotEqual(code, 0)
        self.assertIn("зависимости", out)
        code, out = self.ap("worktree", "01", "prepare")
        self.assertEqual(code, 0, out)
        wt = self.state()["tickets"][0]["worktree"]
        self.assertTrue(os.path.isdir(wt["cwd"]))
        code, out = self.ap("ticket", "01", "start")
        self.assertEqual(code, 0, out)
        code, out = self.ap("ticket", "01", "done", "--tests", "3/0",
                            "--commit", wt["baseCommit"][:12])
        self.assertNotEqual(code, 0)
        self.assertIn("сначала интегрируй worktree", out)
        os.makedirs(os.path.join(wt["cwd"], "src", "core"), exist_ok=True)
        with open(os.path.join(wt["cwd"], "src", "core", "worker.txt"), "w", encoding="utf-8") as stream:
            stream.write("executor edit\n")
        self.git("-C", wt["cwd"], "add", "src/core/worker.txt")
        result = subprocess.run(
            ["git", "-C", wt["cwd"], "-c", "user.email=t@t", "-c", "user.name=t",
             "commit", "-qm", "T01: worker edit"],
            capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.git("config", "user.email", "t@t")
        self.git("config", "user.name", "t")
        code, out = self.ap("worktree", "01", "land", "--tests", "3/0")
        self.assertEqual(code, 0, out)
        wt = self.state()["tickets"][0]["worktree"]
        self.assertEqual(wt["status"], "landed")
        self.assertEqual(read(os.path.join(self.root, "src", "core", "worker.txt")), "executor edit\n")
        code, out = self.ap("ticket", "01", "done", "--commit", wt["landedCommit"][:12])
        self.assertEqual(code, 0, out)
        self.assertEqual(self.state()["tickets"][0]["status"], "done")
        code, out = self.ap("worktree", "01", "release")
        self.assertEqual(code, 0, out)
        self.assertFalse(os.path.isdir(wt["cwd"]))
        self.assertEqual(self.state()["tickets"][0]["worktree"]["status"], "released")

    def test_isolated_done_never_bypasses_preparation(self):
        self.plan(isolated=True)
        self.ap("tickets")
        sha = self.commit("T01")
        code, out = self.ap("ticket", "01", "done", "--tests", "3/0", "--commit", sha)
        self.assertNotEqual(code, 0)
        self.assertIn("требует интеграции worktree", out)

    def test_ticket_source_change_cannot_invalidate_live_worktree(self):
        self.plan(isolated=True)
        self.ap("tickets")
        self.git("add", ".gitignore")
        self.commit("checkpoint: worktree baseline")
        code, out = self.ap("worktree", "01", "prepare")
        self.assertEqual(code, 0, out)
        self.write("tickets/01-karkas.md",
                   ticket("01", "Other requirements", "R01, R05", "—", ["src/core/"], 1))
        code, out = self.ap("tickets")
        self.assertNotEqual(code, 0)
        self.assertIn("существующем worktree", out)

    def test_isolated_ticket_rejects_failed_tests_before_landing(self):
        self.plan(isolated=True)
        self.ap("tickets")
        self.git("add", ".gitignore")
        self.commit("checkpoint: before executor")
        self.ap("worktree", "01", "prepare")
        self.ap("ticket", "01", "start")
        code, out = self.ap("worktree", "01", "land", "--tests", "0/1")
        self.assertNotEqual(code, 0)
        self.assertIn("пройденные тесты", out)
        self.assertEqual(self.state()["tickets"][0]["worktree"]["status"], "prepared")

    def test_finish_blocks_unresolved_review_repair_even_after_done(self):
        self.ready_to_finish()
        self.assertEqual(self.ap("ticket", "01", "review")[0], 0)
        self.assertEqual(self.ap("ticket", "01", "repair", "--note",
                                 "BLOCKING: missing data isolation")[0], 0)
        # The previously accepted commit/tests can be reused; the repair
        # finding has not been demonstrated fixed or reviewed again.
        code, out = self.ap("ticket", "01", "done")
        self.assertNotEqual(code, 0, out)
        self.assertIn("блокирующ", out.lower())
        code, out = self.ap("finish", "--result", "unsafe complete")
        self.assertNotEqual(code, 0, out)
        self.assertIn("блокирующ", out.lower())
        self.assertIsNone(self.state()["finishedAt"])

    def test_branch_blocker_blocks_finish_until_explicit_resolution(self):
        self.ready_to_finish()
        code, out = self.ap("blocker", "open", "--note",
                            "Security review: access control bypass")
        self.assertEqual(code, 0, out)
        self.assertIn("B01", out)
        code, out = self.ap("finish", "--result", "premature")
        self.assertNotEqual(code, 0, out)
        self.assertIn("B01", out)
        sha = self.commit("Fix branch security finding")
        code, out = self.ap("blocker", "resolve", "--id", "B01",
                            "--commit", sha, "--tests", "12/0",
                            "--note", "Independent reviewer verified access control")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.state()["blockingFindings"][0]["status"], "resolved")
        code, out = self.ap("finish", "--result", "reviewed")
        self.assertEqual(code, 0, out)

    def test_blocker_resolution_requires_real_commit_tests_and_review(self):
        self.ready_to_finish()
        self.assertEqual(self.ap("blocker", "open", "--note",
                                 "Security: missing authorization")[0], 0)
        oldsha = self.git("rev-parse", "--short", "HEAD").stdout.strip()
        updated = self.commit("Fix previously blocked authorization")
        for args in (
            ("--commit", "badrev", "--tests", "1/0", "--note", "Independent reviewer verified"),
            ("--commit", oldsha, "--tests", "1/0", "--note", "Independent reviewer verified"),
            ("--commit", updated, "--tests", "0/1", "--note", "Independent reviewer verified"),
            ("--commit", updated, "--tests", "1/0", "--note", "short"),
            ("--commit", updated, "--note", "Independent reviewer verified"),
        ):
            code, _ = self.ap("blocker", "resolve", "--id", "B01", *args)
            self.assertNotEqual(code, 0)
            self.assertEqual(self.state()["blockingFindings"][0]["status"], "open")
        code, out = self.ap("blocker", "resolve", "--id", "B01",
                            "--commit", updated, "--tests", "3/0",
                            "--note", "Independent reviewer verified")
        self.assertEqual(code, 0, out)
        self.assertNotEqual(self.ap("blocker", "resolve", "--id", "B01",
                                    "--commit", updated, "--tests", "3/0",
                                    "--note", "Independent reviewer verified")[0], 0)

    def test_review_repair_needs_new_commit_and_explicit_recheck(self):
        self.ready_to_finish()
        old = self.state()["tickets"][0]["commit"]
        self.assertEqual(self.ap("ticket", "01", "repair", "--note",
                                 "BLOCKING: lost audit trail")[0], 0)
        code, out = self.ap("blocker", "resolve", "--id", "B01",
                            "--commit", old, "--tests", "5/0",
                            "--note", "Independent reviewer confirms audit trail")
        self.assertNotEqual(code, 0, out)
        self.assertIn("отличаться", out)
        existing_head = self.git("rev-parse", "--short", "HEAD").stdout.strip()
        code, out = self.ap("blocker", "resolve", "--id", "B01",
                            "--commit", existing_head, "--tests", "5/0",
                            "--note", "Independent reviewer confirms audited code")
        self.assertNotEqual(code, 0, out)  # A different *old* ticket's commit is not a fix.
        fresh = self.commit("Repair audited trail")
        code, out = self.ap("blocker", "resolve", "--id", "B01",
                            "--commit", fresh, "--tests", "5/0",
                            "--note", "Independent reviewer confirms audited code")
        self.assertEqual(code, 0, out)
        code, out = self.ap("ticket", "01", "done", "--commit", fresh)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.ap("finish", "--result", "audited")[0], 0)

    def test_resolved_blocker_cannot_be_accepted_on_old_ticket_commit(self):
        self.ready_to_finish()
        old = self.state()["tickets"][0]["commit"]
        self.assertEqual(self.ap("ticket", "01", "repair", "--note",
                                 "BLOCKING: incorrect visibility")[0], 0)
        newer = self.commit("Fix visibility")
        self.assertEqual(self.ap("blocker", "resolve", "--id", "B01",
                                 "--commit", newer, "--tests", "6/0", "--note",
                                 "Reviewer confirms corrected visibility")[0], 0)
        code, out = self.ap("ticket", "01", "done", "--commit", old)
        self.assertNotEqual(code, 0, out)
        self.assertIn("не включает", out)
        self.assertEqual(self.ap("ticket", "01", "done", "--commit", newer)[0], 0)

    def test_finish_rejects_resolved_blocker_after_history_rewrite(self):
        self.ready_to_finish()
        before = self.git("rev-parse", "--short", "HEAD").stdout.strip()
        self.assertEqual(self.ap("blocker", "open", "--note",
                                 "BLOCKING: change authorization")[0], 0)
        fix = self.commit("Authorization fix")
        self.assertEqual(self.ap("blocker", "resolve", "--id", "B01",
                                 "--commit", fix, "--tests", "6/0", "--note",
                                 "Reviewer confirms authorization correction")[0], 0)
        self.assertEqual(self.git("reset", "--soft", before).returncode, 0)
        code, out = self.ap("finish", "--result", "lost fix")
        self.assertNotEqual(code, 0, out)
        self.assertIn("B01", out)

    def test_legacy_repair_findings_without_ledger_block_finish(self):
        self.ready_to_finish()
        state = self.state()
        state["tickets"][0]["repairFindings"] = ["Legacy BLOCKING: missing validation"]
        state.pop("blockingFindings", None)
        with open(os.path.join(self.a, "state.js"), "w", encoding="utf-8") as f:
            f.write("window.STATE =\n" + json.dumps(state, ensure_ascii=False))
        code, out = self.ap("finish", "--result", "legacy false acceptance")
        self.assertNotEqual(code, 0, out)
        self.assertIn("старого ревью", out)

    def test_corrupt_blocker_ledger_blocks_finish(self):
        self.ready_to_finish()
        state = self.state()
        state["blockingFindings"] = {"B01": "hidden"}
        with open(os.path.join(self.a, "state.js"), "w", encoding="utf-8") as f:
            f.write("window.STATE =\n" + json.dumps(state, ensure_ascii=False))
        code, out = self.ap("finish", "--result", "corrupt")
        self.assertNotEqual(code, 0, out)
        self.assertIn("журнал", out)

    def test_nonblocking_concerns_remain_report_only(self):
        self.ready_to_finish()
        self.assertEqual(self.ap("add", "concerns",
                                 "style: indentation differs")[0], 0)
        self.assertEqual(self.ap("finish", "--result", "with notes")[0], 0)

    def test_finish_rejects_incomplete_work(self):
        self.plan()
        self.ap("tickets")
        code, out = self.ap("finish", "--result", "ложный успех")
        self.assertNotEqual(code, 0)
        self.assertIn("finish заблокирован", out)
        self.assertIsNone(self.state()["finishedAt"])

    def test_finish_requires_all_gates(self):
        self.plan()
        self.ap("tickets")
        self.ap("ticket", "01", "start")
        sha1 = self.commit("T01")
        self.ap("ticket", "01", "done", "--tests", "2/0", "--commit", sha1)
        self.ap("ticket", "02", "start")
        sha2 = self.commit("T02")
        self.ap("ticket", "02", "done", "--tests", "2/0", "--commit", sha2)
        code, out = self.ap("finish", "--result", "ложный успех")
        self.assertNotEqual(code, 0)
        # G1 идёт за манифестом: открытых строк нет, finish пересчитал его в зелёный сам
        self.assertIn("проверки G2, G3, G4", out)

    def test_ticket_done_rejects_failed_tests_and_invalid_commit(self):
        self.plan()
        self.ap("tickets")
        self.ap("ticket", "01", "start")
        c, out = self.ap("ticket", "01", "done", "--tests", "0/1", "--commit", "badc0de")
        self.assertNotEqual(c, 0)
        self.assertIn("без успешных тестов", out)
        c, out = self.ap("ticket", "01", "done", "--tests", "1/0", "--commit", "badc0de")
        self.assertNotEqual(c, 0)
        self.assertIn("существующий коммит", out)

    def test_review_rolls_back_requirement_status(self):
        self.plan()
        self.ap("tickets")
        self.ap("ticket", "01", "start")
        sha = self.commit("T01")
        self.ap("ticket", "01", "done", "--tests", "3/0",
                "--commit", sha, "--placeholder", "R05")
        self.assertIn("placeholder", self.manifest())
        self.ap("ticket", "01", "review")
        self.assertRegex(self.manifest(), r"\| R05 \|[^\n]*\| in-ticket \|")
        self.ap("ticket", "01", "done")
        self.assertRegex(self.manifest(), r"\| R05 \|[^\n]*\| placeholder \|")

    def test_plan_requires_rows_and_tickets(self):
        self.init()
        code, out = self.ap("check-plan")
        self.assertNotEqual(code, 0)
        self.assertIn("манифест отсутствует или пуст", out)
        self.assertIn("план пуст", out)
        self.assertFalse(self.state()["gates"]["G3"]["ok"])

    def test_changed_done_ticket_is_not_reset_silently_but_stops_publication(self):
        self.plan()
        self.ap("tickets")
        self.ap("ticket", "01", "start")
        sha = self.commit("T01")
        self.ap("ticket", "01", "done", "--tests", "3/0", "--commit", sha)
        self.write("tickets/01-karkas.md", ticket("01", "Новая версия", "R01, R05", "—", ["src/core/"], 1))
        code, out = self.ap("tickets")   # R01b: a done ticket is not reset silently
        self.assertNotEqual(code, 0)
        self.assertIn("accept-edit", out)
        t = {t["id"]: t for t in self.state()["tickets"]}["01"]
        self.assertEqual(t["status"], "done")
        self.assertRegex(self.manifest(), r"\| R05 \|[^\n]*\| done \|")

    def accepted_edit_with_worktree(self, wt_status):
        self.plan()
        self.ap("tickets")
        self.ap("ticket", "01", "start")
        sha = self.commit("T01")
        self.ap("ticket", "01", "done", "--tests", "3/0", "--commit", sha)
        s = self.state()
        s["tickets"][0]["worktree"] = {"status": wt_status}
        with open(os.path.join(self.a, "state.js"), "w", encoding="utf-8") as f:
            f.write("window.STATE =\n" + json.dumps(s, ensure_ascii=False))
        self.write("tickets/01-karkas.md", ticket("01", "Новая версия", "R01, R05", "—", ["src/core/"], 1))
        self.assertEqual(self.ap("ticket", "01", "accept-edit", "--note", "правка")[0], 0)
        return sha

    def test_accepted_edit_with_unreleased_worktree_stops_publication(self):
        sha = self.accepted_edit_with_worktree("landed")
        code, out = self.ap("tickets")
        self.assertNotEqual(code, 0, out)
        self.assertIn("worktree 01 land", out)
        self.assertIn("worktree 01 release", out)
        t = self.state()["tickets"][0]
        self.assertEqual((t["status"], t["commit"]), ("done", sha))

    def test_accepted_edit_with_released_worktree_publishes(self):
        self.accepted_edit_with_worktree("released")
        code, out = self.ap("tickets")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.state()["tickets"][0]["status"], "done")

    def test_finish_lands_the_run(self):
        self.ready_to_finish()
        code, out = self.ap("finish", "--result", "Бот принимает заявки")
        s = self.state()
        self.assertTrue(s["finishedAt"])
        self.assertFalse(s["dir"].endswith("--wip"))
        self.assertTrue(os.path.isdir(os.path.join(self.a, s["dir"])))
        self.assertTrue(all(x["status"] in ("done", "skipped") for x in s["stages"]))
        self.assertIn("| сдан | Бот принимает заявки |", read(os.path.join(self.a, "README.md")))
        self.assertEqual(s["result"], "Бот принимает заявки")
        self.assertNotIn("landedWith", s)       # без проблем оговорки нет
        self.assertIn("R", self.git("status", "--short").stdout)    # переименование через git mv

    def test_finish_rechecks_requirement_added_after_g3_even_if_marked_done(self):
        self.ready_to_finish()
        self.write("manifest.md", self.manifest() +
                   "| G01 | «новая функция» | done | — | T99 |\n")
        code, out = self.ap("finish", "--result", "необоснованная сдача")
        self.assertNotEqual(code, 0, out)
        self.assertIn("G3", out)
        self.assertIsNone(self.state()["finishedAt"])

    def test_finish_rechecks_ticket_edited_after_g3(self):
        self.ready_to_finish()
        self.write("tickets/01-karkas.md",
                   ticket("01", "Изменённые критерии", "R01, R05", "—",
                          ["src/core/"], 1, "да — фундамент", "сильная"))
        code, out = self.ap("finish", "--result", "устаревший план")
        self.assertNotEqual(code, 0, out)
        self.assertIsNone(self.state()["finishedAt"])

    def test_finish_rejects_changed_requirement_words_after_g3(self):
        self.ready_to_finish()
        self.write("manifest.md", self.manifest().replace(
            "«принимает заявки»", "«удаляет заявки»"))
        code, out = self.ap("finish", "--result", "устаревший бриф")
        self.assertNotEqual(code, 0, out)
        self.assertIn("измен", out.lower())
        self.assertIsNone(self.state()["finishedAt"])

    def test_rechecking_changed_plan_revokes_earlier_acceptance(self):
        self.ready_to_finish()
        self.write("manifest.md", self.manifest().replace(
            "«принимает заявки»", "«показывает чужие заявки»"))
        code, out = self.ap("check-plan")
        self.assertEqual(code, 0, out)
        self.assertIn("G3: трасса сходится", out)
        state = self.state()
        self.assertTrue(state["gates"]["G3"]["ok"])
        self.assertTrue(all(not state["gates"][g]["ok"] for g in ("G1", "G2", "G4")))
        self.assertIsNone(state["blind"])
        code, out = self.ap("finish", "--result", "устаревшая слепая приёмка")
        self.assertNotEqual(code, 0, out)
        self.assertIn("проверки G1, G2, G4", out)
        self.assertIsNone(self.state()["finishedAt"])

    def test_rechecking_unchanged_plan_preserves_valid_acceptance(self):
        self.ready_to_finish()
        before = self.state()["planContractDigest"]
        code, out = self.ap("check-plan")
        self.assertEqual(code, 0, out)
        state = self.state()
        self.assertEqual(state["planContractDigest"], before)
        self.assertTrue(all(state["gates"][g]["ok"] for g in ("G1", "G2", "G3", "G4")))
        code, out = self.ap("finish", "--result", "всё подтверждено")
        self.assertEqual(code, 0, out)

    def test_finish_detects_removed_redundant_completed_ticket(self):
        self.ready_to_finish()
        # Let T02 also cover R05, so removing T01 cannot be discovered merely
        # from the list of requirements that still have one remaining owner.
        self.write("tickets/02-priem.md",
                   ticket("02", "Приём", "R01, R02, R05, A01", "01",
                          ["src/bot/"], 2))
        code, out = self.ap("ticket", "02", "accept-edit", "--note", "R05 added")
        self.assertEqual(code, 0, out)
        code, out = self.ap("tickets")
        self.assertEqual(code, 0, out)
        self.assertEqual({t["id"]: t["status"] for t in self.state()["tickets"]}["02"], "done")
        code, out = self.ap("ticket", "02", "reset")
        self.assertEqual(code, 0, out)
        code, out = self.ap("ticket", "02", "start")
        self.assertEqual(code, 0, out)
        sha = self.commit("T02 revised")
        code, out = self.ap("ticket", "02", "done", "--tests", "5/0",
                            "--commit", sha)
        self.assertEqual(code, 0, out)
        code, out = self.ap("check-plan")
        self.assertEqual(code, 0, out)
        self.assertIn("G3: трасса сходится", out)
        # A changed plan deliberately revokes G1/G2/G4. Re-certify them
        # before testing *removal detection*, not that separate safety gate.
        for command in (("stage", "spec", "done"),
                        ("coverage", "found=0", "fixed=0", "deferred=0"),
                        ("blind", "checked=4", "matched=4")):
            code, out = self.ap(*command)
            self.assertEqual(code, 0, out)
        self.assertTrue(all(self.state()["gates"][g]["ok"]
                            for g in ("G1", "G2", "G3", "G4")))
        os.unlink(os.path.join(self.dir, "tickets", "01-karkas.md"))
        code, out = self.ap("finish", "--result", "удалённый таск")
        self.assertNotEqual(code, 0, out)
        self.assertIn("измен", out.lower())
        self.assertIsNone(self.state()["finishedAt"])

    def test_finish_rejects_done_ticket_after_git_history_rewrite(self):
        self.ready_to_finish()
        old_state = self.state()
        lost = old_state["tickets"][1]["commit"]
        kept = old_state["tickets"][0]["commit"]
        self.assertNotEqual(kept, lost)
        # Keep the state and working files intact; only HEAD ancestry changes.
        result = self.git("reset", "--soft", kept)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotEqual(self.git("merge-base", "--is-ancestor", lost, "HEAD").returncode, 0)
        code, out = self.ap("finish", "--result", "ложная сдача после rebase")
        self.assertNotEqual(code, 0)
        self.assertIn("коммиты сданных тасков отсутствуют", out)
        self.assertIn("02", out)
        after = self.state()
        self.assertIsNone(after["finishedAt"])
        self.assertEqual(after["tickets"][1]["status"], "done")
        self.assertEqual(after["dir"], old_state["dir"])
        self.assertEqual(after["stages"], old_state["stages"])
        self.assertNotIn("ложная сдача после rebase", read(os.path.join(self.a, "README.md")))

    # ── порт апстрима 2.2.2/2.2.3: лимиты, G1, слепая приёмка, finish с оговорками ──

    def failed_ticket(self):
        self.plan()
        self.ap("tickets")
        self.ap("ticket", "01", "start")
        self.ap("ticket", "01", "retry", "--cause", "tests")
        self.ap("ticket", "01", "repair", "--note", "ключ схемы — R01")
        self.assertEqual(self.ap("ticket", "01", "fail", "--note", "упал")[0], 0)

    def test_failed_ticket_returns_only_by_the_users_words(self):
        self.failed_ticket()
        for args in (["reset"], ["reset", "--by-user"], ["reset", "--by-user", "  "]):
            code, out = self.ap("ticket", "01", *args)
            self.assertNotEqual(code, 0, args)
            self.assertIn("упал — дальше решает пользователь", out)
            self.assertEqual(self.state()["tickets"][0]["status"], "failed")
        for args in (["start"], ["retry"], ["review"], ["repair", "--note", "x"],
                     ["done", "--tests", "3/0", "--commit", self.commit("T01")]):
            code, out = self.ap("ticket", "01", *args)
            self.assertNotEqual(code, 0, args)
            self.assertIn("упал — дальше решает пользователь", out)
            self.assertEqual(self.state()["tickets"][0]["status"], "failed")
        code, out = self.ap("ticket", "01", "reset", "--by-user", "да, попробуй ещё раз")
        self.assertEqual(code, 0, out)
        tk = self.state()["tickets"][0]
        self.assertEqual((tk["status"], tk["repairs"], tk["retries"]), ("pending", 0, 0))
        self.assertEqual(tk["reopenedByUser"], ["да, попробуй ещё раз"])
        entry = [e for e in self.state()["log"] if e["k"] == "ticket-reset"][-1]
        self.assertEqual((entry["reason"], entry["quote"]), ("by-user", "да, попробуй ещё раз"))
        # не упавший таск сбрасывается, как раньше
        self.ap("ticket", "02", "start")
        self.assertEqual(self.ap("ticket", "02", "reset")[0], 0)
        self.assertNotIn("reopenedByUser", self.state()["tickets"][1])

    def test_third_repair_and_third_retry_name_fail_and_the_user(self):
        self.plan()
        self.ap("tickets")
        for n in (1, 2):
            self.assertEqual(self.ap("ticket", "01", "repair", "--note", "замечание %d" % n)[0], 0)
            self.assertEqual(self.ap("ticket", "02", "retry", "--cause", "tests")[0], 0)
        code, out = self.ap("ticket", "01", "repair", "--note", "замечание 3")
        self.assertNotEqual(code, 0)
        self.assertIn("ticket 01 fail --note", out)
        self.assertIn("пользователю", out)
        code, out = self.ap("ticket", "02", "retry", "--cause", "tests")
        self.assertNotEqual(code, 0)
        self.assertIn("ticket 02 fail --note", out)
        self.assertIn("пользователю", out)
        t = {x["id"]: x for x in self.state()["tickets"]}
        self.assertEqual((t["01"]["repairs"], t["02"]["retries"]), (2, 2))

    def test_third_blind_round_is_refused_and_changes_nothing(self):
        self.ready_to_finish()                                  # круг 1: 4 из 4
        self.assertEqual(self.ap("blind", "checked=1", "matched=0", "--mismatch", "R02 — не видно")[0], 0)
        before = self.state()
        self.assertEqual((before["blindRounds"], before["gates"]["G4"]["ok"]), (2, False))
        code, out = self.ap("blind", "checked=4", "matched=4")
        self.assertNotEqual(code, 0)
        self.assertIn("add report", out)
        after = self.state()
        self.assertEqual(after["blindRounds"], 2)
        self.assertEqual(after["blind"], before["blind"])
        self.assertEqual(after["gates"]["G4"], before["gates"]["G4"])

    def round_two_refused(self, *r2):
        self.init()
        self.ap("blind", "checked=8", "matched=5", "--mismatch", "R01 — а", "--mismatch", "R02 — б",
                "--mismatch", "R03 — в")
        before = self.state()
        code, out = self.ap("blind", *r2)
        self.assertNotEqual(code, 0, out)
        self.assertEqual(self.state()["blindRounds"], 1)
        self.assertEqual(self.state()["blind"], before["blind"])
        self.assertFalse(self.state()["gates"]["G4"]["ok"])

    def test_round_two_with_zero_checked_cannot_go_green_over_open_mismatches(self):
        self.round_two_refused("checked=0", "matched=0")

    def test_round_two_checking_fewer_than_the_open_mismatches_is_refused(self):
        self.round_two_refused("checked=1", "matched=1")

    def test_blind_round_is_not_counted_when_the_call_fails(self):
        self.init()
        self.assertNotEqual(self.ap("blind", "checked=3", "matched=4")[0], 0)
        self.assertNotIn("blindRounds", self.state())

    def test_g1_follows_the_manifest_after_spec(self):
        self.plan()
        self.ap("stage", "spec", "done")
        self.assertTrue(self.state()["gates"]["G1"]["ok"])
        self.write("manifest.md", MANIFEST.replace("| R02 | «складывает в таблицу» | in-spec",
                                                   "| R02 | «складывает в таблицу» | open"))
        self.ap("add", "concerns", "любая записывающая команда")
        g = self.state()["gates"]["G1"]
        self.assertEqual((g["ok"], g["open"], g["total"]), (False, 1, 4))
        self.write("manifest.md", MANIFEST)
        self.ap("add", "concerns", "ещё одна")
        g = self.state()["gates"]["G1"]
        self.assertEqual((g["ok"], g["open"]), (True, 0))

    def test_done_without_commit_is_a_machine_failure_not_a_repair(self):
        self.plan()
        self.ap("tickets")
        self.ap("ticket", "01", "start")
        code, out = self.ap("ticket", "01", "done", "--tests", "3/0")
        self.assertNotEqual(code, 0)
        self.assertIn("сбой машины, не ремонт", out)
        self.assertIn("ticket 01 fail --note", out)
        self.assertEqual(self.state()["tickets"][0]["status"], "in-progress")

    def refused_then_landed(self, needle):
        """finish без --by-user отказывает по `needle` и называет команду; с цитатой сдаёт с оговоркой."""
        code, out = self.ap("finish", "--result", "итог")
        self.assertNotEqual(code, 0, out)
        self.assertIn(needle, out)
        self.assertIn('finish --result "…" --by-user', out)
        self.assertIsNone(self.state()["finishedAt"])
        self.assertNotIn("landedWith", self.state())
        code, out = self.ap("finish", "--result", "итог", "--by-user", "сдавай как есть")
        self.assertEqual(code, 0, out)
        s = self.state()
        self.assertTrue(s["finishedAt"])
        self.assertEqual(s["landedWith"]["byUser"], "сдавай как есть")
        self.assertTrue(any(needle in p for p in s["landedWith"]["problems"]), s["landedWith"])
        self.assertIn("| сдан с оговорками | итог |", read(os.path.join(self.a, "README.md")))
        self.assertIn("сдано с оговоркой", out)

    def test_finish_refuses_red_gate_unless_the_user_says_so(self):
        self.ready_to_finish()
        st = self.state()
        st["gates"]["G2"]["ok"] = False
        self.edit_state(gates=st["gates"])
        self.refused_then_landed("проверки G2")

    def test_finish_refuses_ticket_not_done_unless_the_user_says_so(self):
        self.ready_to_finish()
        self.ap("ticket", "02", "review")
        self.refused_then_landed("незавершённые таски: 02")

    def test_finish_refuses_done_ticket_without_commit_unless_the_user_says_so(self):
        self.ready_to_finish()
        st = self.state()
        del st["tickets"][0]["commit"]
        self.edit_state(tickets=st["tickets"])
        self.refused_then_landed("сданные таски без коммита: 01")

    def test_finish_refuses_commit_outside_head_unless_the_user_says_so(self):
        self.ready_to_finish()
        self.assertEqual(self.git("reset", "--soft", self.state()["tickets"][0]["commit"]).returncode, 0)
        self.refused_then_landed("коммиты сданных тасков отсутствуют в HEAD: 02")

    def test_finish_refuses_missing_tests_unless_the_user_says_so(self):
        self.ready_to_finish()
        self.edit_state(tests=None)
        self.refused_then_landed("нет успешного полного прогона тестов")

    def test_finish_open_blocker_ignores_by_user(self):
        self.ready_to_finish()
        self.ap("blocker", "open", "--note", "Security: обход доступа")
        code, out = self.ap("finish", "--result", "итог", "--by-user", "сдавай как есть")
        self.assertNotEqual(code, 0)
        self.assertIn("B01", out)
        self.assertIsNone(self.state()["finishedAt"])

    def test_finish_changed_plan_contract_ignores_by_user(self):
        self.ready_to_finish()
        self.write("manifest.md", self.manifest().replace("«принимает заявки»", "«удаляет заявки»"))
        code, out = self.ap("finish", "--result", "итог", "--by-user", "сдавай как есть")
        self.assertNotEqual(code, 0)
        self.assertIn("изменились после G3", out)
        self.assertIsNone(self.state()["finishedAt"])

    def test_finish_with_red_plan_check_ignores_by_user(self):
        self.ready_to_finish()
        self.write("manifest.md", self.manifest().replace("| placeholder |", "| bogus |", 1))
        code, out = self.ap("finish", "--result", "итог", "--by-user", "сдавай как есть")
        self.assertNotEqual(code, 0)
        self.assertIn("повторная G3 проверка плана не пройдена", out)
        self.assertIn("неизвестный статус", out)
        self.assertIsNone(self.state()["finishedAt"])

    def test_finish_with_forged_gate_record_ignores_by_user(self):
        self.ready_to_finish()
        gate_sign.ensure_key()                                  # ключ в SHOPFLOOR_HOME
        os.makedirs(os.path.dirname(self.record_file()), exist_ok=True)
        with open(self.record_file(), "w", encoding="utf-8") as f:
            f.write("не запись")
        self.edit_state(gateMark="forged-mark")
        code, out = self.ap("finish", "--result", "итог", "--by-user", "сдавай как есть")
        self.assertNotEqual(code, 0)
        self.assertIn("маркер подписи", out)
        self.assertIsNone(self.state()["finishedAt"])

    def test_blind_mismatches_after_two_rounds_are_a_caveat_not_a_block(self):
        self.ready_to_finish()
        self.ap("blind", "checked=1", "matched=0", "--mismatch", "R02 — не видно")       # круг 2 сводится с кругом 1: 3 из 4
        self.assertFalse(self.state()["gates"]["G4"]["ok"])
        code, out = self.ap("finish", "--result", "итог")          # без --by-user
        self.assertEqual(code, 0, out)
        s = self.state()
        self.assertTrue(any("слепая приёмка" in p for p in s["landedWith"]["problems"]))
        self.assertIsNone(s["landedWith"]["byUser"])
        self.assertIn("| сдан с оговорками | итог |", read(os.path.join(self.a, "README.md")))

    def test_git_check_reports_a_busy_index_lock_without_state(self):
        lock = os.path.join(self.root, ".git", "index.lock")
        open(lock, "w").close()
        code, out = self.ap("git-check")
        self.assertEqual(code, 2, out)
        self.assertIn("git не может писать здесь", out)
        os.remove(lock)
        code, out = self.ap("git-check")
        self.assertEqual(code, 0, out)
        self.assertIn("git: запись разрешена", out)
        self.assertFalse(os.path.exists(os.path.join(self.a, "state.js")))

    def test_git_check_looks_at_the_git_of_the_cwd_not_of_the_script_dir(self):
        # preflight runs the copy from the skill's tools/, which lies outside the user's repository
        outside = tempfile.mkdtemp(prefix="ap-skill-")
        self.addCleanup(shutil.rmtree, outside, ignore_errors=True)
        tools = os.path.join(outside, "tools")
        shutil.copytree(os.path.join(SKILL, "tools"), tools, ignore=shutil.ignore_patterns("__pycache__"))
        env = dict(os.environ, SHOPFLOOR_NO_UPDATE_CHECK="1", SHOPFLOOR_HOME=self.home)

        def check():
            r = subprocess.run([sys.executable, os.path.join(tools, "ap.py"), "git-check"],
                               capture_output=True, text=True, encoding="utf-8", errors="replace",
                               env=env, cwd=self.root)
            return r.returncode, r.stdout
        self.assertEqual(check(), (0, "git: запись разрешена\n"))
        lock = os.path.join(self.root, ".git", "index.lock")
        open(lock, "w").close()
        code, out = check()
        self.assertEqual(code, 2, out)
        self.assertIn("index.lock", out)

    def test_reopen_puts_wip_back(self):
        self.ready_to_finish()
        self.ap("finish", "--result", "готово")
        self.assertEqual(self.state()["blindRounds"], 1)
        self.ap("reopen")
        s = self.state()
        self.assertEqual(s["blindRounds"], 0)
        self.assertTrue(s["dir"].endswith("--wip"))
        self.assertIsNone(s["finishedAt"])
        self.assertEqual(self.stage("manifest")["status"], "active")
        self.assertEqual(self.stage("final")["status"], "pending")
        self.assertNotIn("finishedAt", self.stage("final"))

    # --- finish: общий журнал аттестаций и профили прогона (R16, R18) ---

    def ap_module(self):
        """ap.py из временного проекта в процессе теста: A и ROOT указывают на него, не на репозиторий."""
        spec = importlib.util.spec_from_file_location("ap_tmp", os.path.join(self.a, "ap.py"))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def shared_attestations(self):
        return os.path.join(self.a, "attestations.jsonl")

    def test_finish_moves_attestations_into_the_run_folder_and_appends_after_reopen(self):
        self.ready_to_finish()
        first = '{"ts": "1", "sig": "aa"}\n{"ts": "2", "sig": "bb"}\n'
        with open(self.shared_attestations(), "w", encoding="utf-8", newline="") as f:
            f.write(first)
        code, out = self.ap("finish", "--result", "готово")
        self.assertEqual(code, 0, out)
        moved = os.path.join(self.a, self.state()["dir"], "attestations.jsonl")
        self.assertEqual(read(moved), first)                      # строки (и подписи) не изменены
        self.assertEqual(read(self.shared_attestations()), "")    # общий файл начался заново
        self.assertEqual(self.ap_module().run_moves.attest_mark(self.a), 0)       # attestFrom нового таска — от нуля
        self.assertEqual(self.ap("reopen")[0], 0)
        second = '{"ts": "3", "sig": "cc"}\n'
        with open(self.shared_attestations(), "w", encoding="utf-8", newline="") as f:
            f.write(second)
        code, out = self.ap("finish", "--result", "ещё раз", "--by-user", "сдавай как есть")
        self.assertEqual(code, 0, out)
        moved = os.path.join(self.a, self.state()["dir"], "attestations.jsonl")
        self.assertEqual(read(moved), first + second)             # дописано, не затёрто
        self.assertEqual(read(self.shared_attestations()), "")

    def test_refused_finish_leaves_attestations_alone(self):
        self.plan()
        self.ap("tickets")
        with open(self.shared_attestations(), "w", encoding="utf-8", newline="") as f:
            f.write('{"ts": "1"}\n')
        code, _ = self.ap("finish", "--result", "рано")
        self.assertNotEqual(code, 0)
        self.assertEqual(read(self.shared_attestations()), '{"ts": "1"}\n')

    def test_attestation_move_failure_is_a_note_not_a_crash(self):
        self.init()
        with open(self.shared_attestations(), "w", encoding="utf-8") as f:
            f.write('{"ts": "1"}\n')
        module, folder = self.ap_module(), self.state()["dir"]
        with mock.patch("builtins.open", side_effect=PermissionError):
            note = module.run_life.archive_attestations(self.a, {"dir": folder})
        self.assertTrue(note.startswith("! "), note)
        self.assertEqual(read(self.shared_attestations()), '{"ts": "1"}\n')

    PERMANENT = ("shopfloor-executor", "shopfloor-reviewer", "shopfloor-acceptance", "shopfloor-explorer")

    def profile(self, name, folder=".claude/agents", ext=".md"):
        path = os.path.join(self.root, *folder.split("/"), name + ext)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write("profile\n")
        return path

    def profiles_fixture(self, claim=True):
        """Свои профили в state.js, постоянные, чужие, профили другого незавершённого прогона, сирота."""
        if claim:
            s = self.state()
            s["tickets"][0]["routing"] = {"agentType": "shopfloor-executor-01-mine",
                                          "agentFile": ".claude/agents/shopfloor-executor-01-mine.md"}
            s["tickets"][1]["escalatedFrom"] = {"agentType": "shopfloor-executor-02-shared"}
            s["roleAgents"] = {"reviewer": {"agentType": "shopfloor-reviewer-mine",
                                            "agentFile": ".claude/agents/shopfloor-reviewer-mine.md"}}
            s["repairAgent"] = {"agentType": "shopfloor-executor-fix-mine",
                                "agentFile": ".codex/agents/shopfloor-executor-fix-mine.toml"}
            s["opusAgents"] = {"reviewer": "shopfloor-reviewer-opus-mine",
                               "repair": "shopfloor-executor-01-link"}   # файл-ссылка, если ОС даёт её сделать
            with open(os.path.join(self.a, "state.js"), "w", encoding="utf-8") as f:
                f.write("window.STATE =\n" + json.dumps(s, ensure_ascii=False))
        other = os.path.join(self.a, "2026-01-01-other--wip")
        os.makedirs(other)
        with open(os.path.join(other, "state.js"), "w", encoding="utf-8") as f:
            f.write("window.STATE =\n" + json.dumps({
                "dir": "2026-01-01-other--wip", "finishedAt": None,
                "tickets": [{"id": "01", "routing": {"agentType": "shopfloor-executor-02-shared"}},
                            {"id": "02", "routing": {"agentType": "shopfloor-executor-09-theirs"}}]}))
        self.mine = [self.profile("shopfloor-executor-01-mine"), self.profile("shopfloor-reviewer-mine"),
                     self.profile("shopfloor-executor-fix-mine", ".codex/agents", ".toml"),
                     self.profile("shopfloor-reviewer-opus-mine"),
                     self.profile("shopfloor-executor-01-mine", ".codex/agents", ".toml")]
        self.kept = [self.profile(n) for n in self.PERMANENT] + [
            self.profile("shopfloor-executor-02-shared"), self.profile("shopfloor-executor-09-theirs"),
            self.profile("my-own-helper"), self.profile("notes", ext=".txt"),
            self.profile("shopfloor-mine"), self.profile("shopfloor-mine", ".codex/agents", ".toml")]   # чужое имя с префиксом
        self.orphan = self.profile("shopfloor-reviewer-orphan")
        self.link = None
        outside = os.path.join(self.root, "outside.md")
        with open(outside, "w", encoding="utf-8") as f:
            f.write("keep\n")
        link = os.path.join(self.root, ".claude", "agents", "shopfloor-executor-01-link.md")
        try:
            os.symlink(outside, link)
            self.link = link
            self.kept.append(outside)
        except (OSError, NotImplementedError):
            pass                                                # Windows без права на ссылки

    def test_finish_deletes_own_profiles_only(self):
        self.ready_to_finish()
        self.profiles_fixture()
        code, out = self.ap("finish", "--result", "готово")
        self.assertEqual(code, 0, out)
        self.assertIn("профили прогона удалены", out)
        for path in self.mine:
            self.assertFalse(os.path.exists(path), path)
        for path in self.kept + [self.orphan]:
            self.assertTrue(os.path.exists(path), path)          # постоянные, чужие, чужого прогона, сирота
        if self.link:
            self.assertTrue(os.path.islink(self.link))

    def test_prune_without_apply_deletes_nothing_and_apply_keeps_unfinished_runs(self):
        self.ready_to_finish()
        self.profiles_fixture()
        everything = self.mine + self.kept + [self.orphan]
        code, out = self.ap("agents", "prune")
        self.assertEqual(code, 0, out)
        self.assertIn("shopfloor-reviewer-orphan.md", out)
        self.assertNotIn("shopfloor-executor-01-mine.md", out)    # прогон ещё идёт — его профили держатся
        self.assertTrue(all(os.path.exists(p) for p in everything))
        code, out = self.ap("agents", "prune", "--apply")
        self.assertEqual(code, 0, out)
        self.assertFalse(os.path.exists(self.orphan))
        self.assertTrue(all(os.path.exists(p) for p in self.mine + self.kept))
        self.ap("finish", "--result", "готово")                   # после сдачи его профили — тоже мусор
        self.profile("shopfloor-reviewer-orphan")
        code, out = self.ap("agents", "prune", "--apply")
        self.assertEqual(code, 0, out)
        self.assertFalse(os.path.exists(os.path.join(self.root, ".claude", "agents", "shopfloor-reviewer-orphan.md")))
        self.assertTrue(all(os.path.exists(p) for p in self.kept))

    def test_profile_delete_failure_is_a_note_not_a_crash(self):
        self.ready_to_finish()
        self.profiles_fixture()
        module = self.ap_module()
        with mock.patch.object(module.os, "unlink", side_effect=PermissionError):
            notes = module.remove_run_profiles(self.state())
        self.assertTrue(notes and all(n.startswith("! ") for n in notes), notes)
        self.assertTrue(all(os.path.exists(p) for p in self.mine + self.kept))

    def test_commits_flags_a_done_ticket_whose_commit_left_history(self):
        self.plan()
        self.ap("tickets")
        commit = lambda m: self.git("-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", m)
        commit("T01")
        kept = self.git("rev-parse", "--short", "HEAD").stdout.strip()
        commit("T02")
        lost = self.git("rev-parse", "--short", "HEAD").stdout.strip()
        self.ap("ticket", "01", "done", "--tests", "1/0", "--commit", kept)
        self.ap("ticket", "02", "done", "--tests", "1/0", "--commit", lost)
        events = len(self.state()["log"])
        code, out = self.ap("commits")
        self.assertIn("коммиты сданных тасков на месте", out)
        self.git("reset", "-q", "--hard", kept)
        code, out = self.ap("commits")
        self.assertEqual(code, 0, out)
        self.assertIn("! таск 02: коммита %s нет в истории" % lost, out)
        self.assertNotIn("таск 01", out)
        self.assertEqual(self.state()["tickets"][1]["status"], "done")   # сбрасывает оркестратор
        self.assertEqual(len(self.state()["log"]), events)               # проверка — не событие

    # ── журнал прогона (run-log.jsonl) ──────────────────────────────────────

    def journal(self):
        path = os.path.join(self.a, "run-log.jsonl")
        if not os.path.isfile(path):
            return []
        return [json.loads(x) for x in read(path).splitlines()]

    def full_sequence(self, tag="СЕКРЕТНАЯ-ЗАМЕТКА"):
        """Каждое событие, что пишет журнал; возвращает (коды, отпечатки тасков, ok шлюзов)."""
        self.plan()
        steps = [("tickets",), ("stage", "spec"), ("coverage", "found=0", "fixed=0", "deferred=0"),
                 ("check-plan",), ("ticket", "01", "start"), ("ticket", "01", "retry"),
                 ("ticket", "01", "repair", "--note", tag), ("ticket", "01", "review"),
                 ("ticket", "01", "fail", "--note", tag),
                 ("ticket", "01", "reset", "--by-user", "попробуй ещё раз"), ("ticket", "01", "start"),
                 ("tests", "5/0", "--seconds", "12"), ("blind", "checked=1", "matched=1"),
                 ("ask", "stop", "--note", tag), ("answered",)]

        def run(*step):
            code, out = self.ap(*step)
            if code:                                          # мигает: без вывода причину не узнать
                sys.stderr.write("\nap.py %s → %d\n%s\n" % (" ".join(step), code, out))
            return code
        codes = [run(*step) for step in steps]
        sha = self.commit("T01")
        codes.append(run("blocker", "resolve", "--id", "B01", "--commit", sha, "--tests", "3/0",
                         "--note", "Независимый перезапуск подтверждает правку"))
        codes.append(run("ticket", "01", "done", "--tests", "3/0", "--commit", sha))
        state = self.state()
        return (codes, {t["id"]: t["fingerprint"] for t in state["tickets"]},
                {g: v["ok"] for g, v in state["gates"].items()})

    def test_run_log_gets_a_line_for_every_event_kind(self):
        codes, _, _ = self.full_sequence()
        self.assertEqual(codes, [0] * len(codes))
        rows = self.journal()
        self.assertEqual({r["run"] for r in rows}, {self.state()["dir"]})
        self.assertTrue({"phase", "ticket", "gate", "tests", "wait"} <= {r["k"] for r in rows})
        self.assertEqual({r["act"] for r in rows if r["k"] == "ticket"},
                         {"start", "retry", "repair", "review", "fail", "done"})
        self.assertIn(("spec", "start"), [(r["id"], r["act"]) for r in rows if r["k"] == "phase"])
        self.assertTrue({"G2", "G3", "G4"} <= {r["g"] for r in rows if r["k"] == "gate"})
        timed = [r for r in rows if r["k"] == "tests" and r.get("seconds") == 12]
        self.assertEqual([(r["passed"], r["failed"], r["source"]) for r in timed], [(5, 0, "manual")])
        self.assertEqual([r["act"] for r in rows if r["k"] == "wait"], ["start", "end"])

    def test_run_log_holds_no_machine_path_and_no_note_text(self):
        self.full_sequence(tag="СЕКРЕТНАЯ-ЗАМЕТКА")
        raw = read(os.path.join(self.a, "run-log.jsonl"))
        self.assertNotIn("СЕКРЕТНАЯ-ЗАМЕТКА", raw)
        self.assertNotIn("Каркас", raw)                        # названия тасков
        values = "\n".join(str(v) for r in self.journal() for v in r.values())   # без JSON-экранирования
        for p in (r"[A-Za-z]:\\Users\\(?!<|demo\\|user\\|example\\)[A-Za-z0-9_.-]+\\",   # test_no_machine_data
                  r"/(?:home|Users)/(?!<|demo/|user/|example/)[a-z0-9_.-]+/"):
            self.assertIsNone(re.search(p, values, re.I), p)
        self.assertNotIn(os.path.basename(self.root), raw)

    def test_resets_land_in_run_log_with_reason(self):
        self.plan()
        self.ap("tickets")
        self.ap("check-plan")
        self.ap("ticket", "01", "start")
        self.write("tickets/01-karkas.md", ticket("01", "Каркас 2", "R01, R05", "—", ["src/core/"], 1))
        self.assertEqual(self.ap("tickets")[0], 0)             # несданный изменённый таск → pending
        self.assertEqual(self.ap("ticket", "02", "reset")[0], 0)
        self.write("tickets/02-priem.md", ticket("02", "Приём", "R01.1, R02, A01", "01", ["src/other/"], 2))
        self.ap("check-plan")                                   # контракт плана сменился → шлюзы сброшены
        resets = [r for r in self.journal() if r["k"] == "reset"]
        self.assertTrue(all(r.get("reason") for r in resets), resets)
        pairs = [(r["what"], r["id"], r["reason"]) for r in resets]
        self.assertIn(("ticket", "01", "ticket-edited"), pairs)
        self.assertIn(("ticket", "02", "manual"), pairs)
        self.assertIn(("gate", "G2", "plan-changed"), pairs)

    def test_failing_run_log_changes_nothing_in_commands_or_state(self):
        clean = self.full_sequence()
        other = Run("test_tickets_publish_and_move_rows_in_ticket")
        other.setUp()
        self.addCleanup(other.tearDown)
        os.mkdir(os.path.join(other.a, "run-log.jsonl"))        # запись журнала падает
        self.assertEqual(other.full_sequence(), clean)
        self.assertTrue(os.path.isdir(os.path.join(other.a, "run-log.jsonl")))

    def test_report_run_prints_sections_and_share_hides_project_data(self):
        self.full_sequence()
        code, out = self.ap("report-run")
        self.assertEqual(code, 0, out)
        for word in ("Фазы", "Таски", "Простои", "Токены", self.state()["dir"], "01"):
            self.assertIn(word, out)
        code, shared = self.ap("report-run", "--share")
        self.assertEqual(code, 0, shared)
        for word in ("Фазы", "Таски", "Простои", "Токены"):
            self.assertIn(word, shared)
        self.assertNotIn(self.state()["dir"], shared)
        self.assertNotIn("repair-bot", shared)
        self.assertIsNone(re.search(r"\d{4}-\d{2}-\d{2}", shared))
        self.assertIsNone(re.search(r"\d\d:\d\d:\d\d", shared))

    def test_report_run_with_empty_log_and_without_state_is_one_line(self):
        code, out = self.ap("report-run")                       # ни state.js, ни журнала
        self.assertEqual(code, 0, out)
        self.assertEqual(len(out.strip().splitlines()), 1)
        self.init()
        code, out = self.ap("report-run", "--share")
        self.assertEqual((code, len(out.strip().splitlines())), (0, 1))

    def drop_run_log(self):
        os.remove(os.path.join(self.a, "run_log.py"))

    def ap_stderr(self, *args):
        env = dict(os.environ, SHOPFLOOR_NO_UPDATE_CHECK="1", SHOPFLOOR_HOME=self.home)
        r = subprocess.run([sys.executable, os.path.join(self.a, "ap.py")] + list(args) + ["--no-serve"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, cwd=self.root)
        return r.returncode, r.stdout, r.stderr

    def test_missing_run_log_module_warns_once_and_changes_nothing(self):
        with_module = self.ap_stderr("tests", "1/0")
        self.assertEqual(with_module[2], "")
        self.drop_run_log()
        code, out, err = self.ap_stderr("tests", "1/0")
        self.assertEqual((code, out), with_module[:2])
        self.assertEqual(err.strip().splitlines(), ["run_log.py не найден, журнал не пишется"])

    def test_broken_run_log_module_names_the_error_type(self):
        with open(os.path.join(self.a, "run_log.py"), "w", encoding="utf-8") as f:
            f.write("raise ValueError('x')\n")
        code, out, err = self.ap_stderr("tests", "1/0")
        self.assertEqual(err.strip().splitlines(), ["run_log.py не импортируется (ValueError), журнал не пишется"])

    def test_report_run_without_module_says_unavailable_not_empty(self):
        self.drop_run_log()
        code, out, _ = self.ap_stderr("report-run")
        self.assertEqual(code, 0)
        self.assertIn("журнал недоступен: run_log.py не найден, журнал не пишется", out)
        self.assertNotIn("пуст", out)
        code, out, _ = self.ap_stderr("report-run")
        self.assertEqual(code, 0)

    def test_report_run_with_module_and_no_records_says_empty(self):
        code, out, err = self.ap_stderr("report-run")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("журнал прогона пуст", out)

    def write_journal(self, *lines):
        with open(os.path.join(self.a, "run-log.jsonl"), "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")

    def test_report_run_survives_hand_broken_rows_and_counts_them(self):
        ok = json.dumps({"t": "2026-01-01T10:00:00+00:00", "run": "r1", "k": "ticket", "id": "01", "act": "start"})
        self.write_journal(ok, '{"k": "ticket", "run": "r1", "id',
                           json.dumps({"k": "ticket", "run": "r1", "id": ["01"], "act": "start"}),
                           json.dumps({"k": "ticket", "run": "r1", "id": "02", "act": "fail", "cause": {"a": 1}}),
                           json.dumps({"k": "mystery", "run": "r1"}))
        for args in (("report-run",), ("report-run", "--share")):
            code, out, err = self.ap_stderr(*args)
            self.assertEqual(code, 0, err)
            self.assertIn("пропущено испорченных строк: 4", out)

    def test_report_run_uses_last_row_with_a_run_and_ignores_rows_without(self):
        row = lambda **f: json.dumps(dict({"t": "2026-01-01T10:00:00+00:00", "k": "ticket", "act": "start"}, **f))
        self.write_journal(row(run="old-run", id="01"), row(run="new-run", id="02"),
                           json.dumps({"k": "executor", "agent_type": "shopfloor-executor-x", "turns": 9}))
        code, out, _ = self.ap_stderr("report-run")
        self.assertEqual(code, 0)
        self.assertIn("new-run", out)
        self.assertNotIn("old-run", out)
        self.assertNotIn("shopfloor-executor-x", out)

    def test_report_run_without_any_run_name_is_one_line(self):
        self.write_journal(json.dumps({"k": "ticket", "id": "01", "act": "start"}))
        code, out, _ = self.ap_stderr("report-run")
        self.assertEqual((code, out.strip()), (0, "в журнале нет записей с номером прогона"))

    def test_init_ignores_run_log_in_git(self):
        self.init()
        self.assertIn(".shopfloor/run-log*.jsonl", read(os.path.join(self.root, ".gitignore")).splitlines())

    # ── Opus: propose / approve / status и plan-models (подтверждение пользователя) ──

    def opus_plan(self, strict=True, mark="opus — просил владелец"):
        """План из двух тасков, у таска 02 пометка `Модель: opus`; G3 пройден."""
        self.plan(strict=strict)
        self.write("tickets/02-priem.md", ticket(
            "02", "Приём", "R01.1, R02, A01", "01", ["src/bot/"], 2, model=mark))
        self.ap("tickets")
        self.assertEqual(self.ap("check-plan")[0], 0)

    def write_opus_caps(self):
        cap = os.path.join(self.a, "model-capabilities.json")
        with open(cap, "w", encoding="utf-8") as out:
            json.dump({"provider": "anthropic", "model_selection": True,
                       "models": {"haiku": ["low", "high"], "sonnet": ["medium", "high"], "opus": ["high"]}}, out)
        return cap

    def apply_models(self, cap):
        code, payload = self.ap("plan-models", "--provider", "anthropic", "--capabilities", cap, "--apply")
        self.assertEqual(code, 0, payload)
        return json.loads(payload)

    def test_opus_propose_lists_marked_and_risky_pending_tickets_and_writes_nothing(self):
        self.plan()
        self.write("tickets/01-karkas.md", ticket(
            "01", "Password reset migration", "R01, R05", "—", ["src/core/"], 1, risk="высокий"))
        self.write("tickets/02-priem.md", ticket(
            "02", "Приём", "R01.1, R02, A01", "01", ["src/bot/"], 2, model="Opus — гонка записи"))
        self.write("tickets/03-teksty.md", ticket("03", "Тексты", "R02", "01", ["docs/"], 2, model="opusplan"))
        self.ap("tickets")
        before = read(os.path.join(self.a, "state.js"))
        code, out = self.ap("opus", "propose")
        self.assertEqual(code, 0, out)
        self.assertIn("01 · Password reset migration", out)
        self.assertIn("высокий риск", out)
        self.assertIn("02 · Приём", out)
        self.assertIn("пометка в файле таска: «Opus — гонка записи»", out)
        self.assertNotIn("03 ·", out)                       # opusplan — не opus
        self.assertEqual(out.count("дороже Sonnet-таска, не измерено"), 2)
        self.assertEqual(read(os.path.join(self.a, "state.js")), before)

    def test_opus_propose_without_candidates_says_so(self):
        self.plan()
        self.ap("tickets")
        code, out = self.ap("opus", "propose")
        self.assertEqual(code, 0, out)
        self.assertIn("Кандидатов на Opus нет", out)

    def test_opus_approve_refuses_without_words_ids_or_valid_roles(self):
        self.opus_plan(strict=False)
        cases = [(("--tickets", "02"), "--by-user"),
                 (("--tickets", "02", "--by-user", "  "), "--by-user"),
                 (("--by-user", "да"), "--tickets"),
                 (("--tickets", "99", "--by-user", "да"), "99"),
                 (("--roles", "executor", "--by-user", "да"), "executor")]
        for args, needle in cases:
            with self.subTest(args=args):
                code, out = self.ap("opus", "approve", *args)
                self.assertNotEqual(code, 0, out)
                self.assertIn(needle, out)
                self.assertNotIn("opusApproval", self.state())

    def test_opus_approve_signs_extends_and_keeps_every_quote(self):
        self.opus_plan(strict=True)
        code, out = self.ap("opus", "approve", "--tickets", "02", "--by-user", "да, Opus для приёма")
        self.assertEqual(code, 0, out)
        approval = self.state()["opusApproval"]
        self.assertEqual((approval["tickets"], approval["roles"]), (["02"], []))
        self.assertEqual([q["quote"] for q in approval["quotes"]], ["да, Opus для приёма"])
        self.assertIn("at", approval["quotes"][0])
        st = self.state()
        run = "%s|%s" % (st["slug"], st["startedAt"])
        self.assertTrue(gate_sign.verify({"tickets": ["02"], "roles": [], "run": run}, approval["sig"]))
        self.assertFalse(gate_sign.verify({"tickets": ["02"], "roles": []}, approval["sig"]))   # без run подпись не та
        code, out = self.ap("opus", "approve", "--tickets", "01", "--roles", "reviewer,repair",
                            "--by-user", "и ревью с ремонтом тоже")
        self.assertEqual(code, 0, out)
        approval = self.state()["opusApproval"]
        self.assertEqual((approval["tickets"], approval["roles"]), (["02", "01"], ["reviewer", "repair"]))
        self.assertEqual([q["quote"] for q in approval["quotes"]], ["да, Opus для приёма", "и ревью с ремонтом тоже"])
        self.assertTrue(gate_sign.verify({"tickets": ["02", "01"], "roles": ["reviewer", "repair"], "run": run},
                                         approval["sig"]))
        self.assertFalse(gate_sign.verify({"tickets": ["02"], "roles": [], "run": run}, approval["sig"]))

    def test_opus_approve_does_not_launder_an_edited_approval_in_a_strict_run(self):
        self.opus_plan(strict=True)
        self.assertEqual(self.ap("opus", "approve", "--tickets", "02", "--by-user", "да, приём")[0], 0)
        signed = self.state()["opusApproval"]
        # state.js правят без ключа: лишний таск и роль, подпись прежняя
        self.edit_state(opusApproval=dict(signed, tickets=["02", "01"], roles=["repair"]))
        code, out = self.ap("opus", "approve", "--roles", "reviewer", "--by-user", "и ревью")
        self.assertNotEqual(code, 0, out)
        self.assertIn("подпись подтверждения Opus", out)
        approval = self.state()["opusApproval"]
        self.assertEqual((approval["tickets"], approval["roles"], approval["sig"]), (["02", "01"], ["repair"], signed["sig"]))
        self.assertEqual(len(approval["quotes"]), 1)

    def test_opus_approve_of_roles_warns_while_there_are_no_opus_profiles(self):
        self.opus_plan(strict=False)
        code, out = self.ap("opus", "approve", "--tickets", "02", "--by-user", "да")
        self.assertEqual(code, 0, out)
        self.assertNotIn("!", out)                              # только таски: профили не нужны
        code, out = self.ap("opus", "approve", "--roles", "repair", "--by-user", "и ремонт")
        self.assertEqual(code, 0, out)
        self.assertRegex(out, r"(?m)^\s*! .*opusAgents")
        self.assertNotIn("не назначает", out)                   # Opus-ремонт `ticket F route` теперь назначается
        self.edit_state(opusAgents={"reviewer": "r", "repair": "p"})
        code, out = self.ap("opus", "approve", "--roles", "reviewer", "--by-user", "и ревью")
        self.assertEqual(code, 0, out)
        self.assertNotIn("opusAgents", out)

    def test_opus_approve_in_a_run_without_a_key_has_null_sig(self):
        self.opus_plan(strict=False)
        self.assertFalse(os.path.exists(gate_sign.key_path()))
        code, out = self.ap("opus", "approve", "--tickets", "02", "--by-user", "да")
        self.assertEqual(code, 0, out)
        self.assertIsNone(self.state()["opusApproval"]["sig"])
        self.assertIn("подпись: нет", self.ap("opus", "status")[1])

    def test_opus_approve_in_a_strict_run_refuses_when_it_cannot_sign(self):
        self.opus_plan(strict=True)
        os.unlink(gate_sign.key_path())
        code, out = self.ap("opus", "approve", "--tickets", "02", "--by-user", "да")
        self.assertNotEqual(code, 0, out)
        self.assertIn("ключ", out)
        self.assertNotIn("opusApproval", self.state())

    TOKEN = "sk-" + "A1b2C3d4E5f6G7h8I9j0"

    def assert_token_nowhere(self, *outputs):
        """Ключ не попал ни в вывод, ни в один файл .shopfloor (state.js, журналы)."""
        for folder, _, names in os.walk(self.a):
            for name in names:
                with open(os.path.join(folder, name), "rb") as stream:
                    self.assertNotIn(self.TOKEN.encode(), stream.read(), name)
        for out in outputs:
            self.assertNotIn(self.TOKEN, out)

    def test_opus_approve_cuts_a_key_out_of_the_quote_everywhere(self):
        self.opus_plan(strict=False)
        code, out = self.ap("opus", "approve", "--tickets", "02", "--by-user", "да, мой ключ " + self.TOKEN)
        self.assertEqual(code, 0, out)
        self.assertIn("не сохранил", out)
        self.assertEqual(self.state()["opusApproval"]["quotes"][0]["quote"], "да, мой ключ [REDACTED:API_KEY]")
        self.assert_token_nowhere(out, self.ap("opus", "status")[1])

    def test_by_user_words_of_reset_and_finish_are_cleaned_of_keys_too(self):
        self.failed_ticket()
        code, out = self.ap("ticket", "01", "reset", "--by-user", "продолжай, ключ " + self.TOKEN)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.state()["tickets"][0]["reopenedByUser"], ["продолжай, ключ [REDACTED:API_KEY]"])
        self.assert_token_nowhere(out)

    def test_by_user_words_of_finish_are_cleaned_of_keys(self):
        self.ready_to_finish()
        self.edit_state(tests=None)
        code, out = self.ap("finish", "--result", "итог", "--by-user", "сдавай, ключ " + self.TOKEN)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.state()["landedWith"]["byUser"], "сдавай, ключ [REDACTED:API_KEY]")
        self.assert_token_nowhere(out)

    def test_opus_status_prints_tickets_roles_and_quotes_or_says_it_is_off(self):
        self.opus_plan(strict=False)
        self.assertIn("Opus не включён", self.ap("opus", "status")[1])
        self.ap("opus", "approve", "--tickets", "02", "--roles", "repair", "--by-user", "да, только ремонт и приём")
        code, out = self.ap("opus", "status")
        self.assertEqual(code, 0, out)
        for needle in ("таски: 02", "роли: repair", "«да, только ремонт и приём»"):
            self.assertIn(needle, out)

    def test_opus_commands_never_change_the_manifest(self):
        self.opus_plan(strict=False)
        manifest, rows = self.manifest(), self.state()["reqList"]
        for args in (("propose",), ("approve", "--tickets", "02", "--by-user", "да, R03 можно снять"), ("status",)):
            self.assertEqual(self.ap("opus", *args)[0], 0)
        self.assertEqual(self.manifest(), manifest)
        self.assertEqual(self.state()["reqList"], rows)

    def test_plan_models_ignores_the_opus_mark_without_approval(self):
        self.opus_plan(strict=True)
        cap = self.write_opus_caps()
        plan = self.apply_models(cap)
        self.assertEqual([t["model"] for t in plan["tickets"]], ["haiku", "haiku"])
        state = self.state()
        self.assertNotIn("opusAgents", state)
        self.assertNotIn("opusApproval", state)
        self.assertNotIn("opusAgents", plan)
        self.assertFalse([n for n in os.listdir(os.path.join(self.root, ".claude", "agents")) if "opus" in n])

    def test_plan_models_routes_only_approved_tickets_to_opus_and_adds_pinned_profiles(self):
        import claude_agent_guard
        self.opus_plan(strict=True)
        cap = self.write_opus_caps()
        self.assertEqual(self.ap("opus", "approve", "--tickets", "02", "--by-user", "да, приём на Opus")[0], 0)
        plan = self.apply_models(cap)
        self.assertEqual([(t["ticket"], t["model"], t["effort"]) for t in plan["tickets"]],
                         [("01", "haiku", "high"), ("02", "opus", "high")])
        state = self.state()
        by_id = {t["id"]: t for t in state["tickets"]}
        self.assertIn("premium tier", by_id["02"]["routing"]["reason"])
        self.assertNotIn("premium", by_id["01"]["routing"]["reason"])
        run_id = state["dir"].replace("--wip", "")
        agents = {"reviewer": "shopfloor-reviewer-opus-" + run_id, "repair": "shopfloor-executor-repair-opus-" + run_id}
        self.assertEqual(state["opusAgents"], agents)
        for name in agents.values():
            profile = read(os.path.join(self.root, ".claude", "agents", name + ".md"))
            self.assertRegex(profile, r"(?m)^model: opus$")
            self.assertRegex(profile, r"(?m)^effort: high$")
        run = "%s|%s" % (state["slug"], state["startedAt"])
        self.assertTrue(gate_sign.verify({"opusAgents": agents, "run": run}, state["opusApproval"]["agentsSig"]))
        # охранник допускает opus-профиль только по подписанному подтверждению с нужной ролью
        launch = {"tool_name": "Agent", "tool_input": {"subagent_type": agents["reviewer"]}}
        self.assertFalse(claude_agent_guard.decision(launch, self.root)[0])
        self.assertTrue(claude_agent_guard.opus_approved(state, by_id["02"]["routing"]["agentType"]))
        self.assertFalse(claude_agent_guard.opus_approved(state, by_id["01"]["routing"]["agentType"]))
        self.assertEqual(self.ap("opus", "approve", "--roles", "reviewer", "--by-user", "и ревью ветки")[0], 0)
        ok, why = claude_agent_guard.decision(launch, self.root)
        self.assertTrue(ok, why)

    def test_plan_models_refuses_a_forged_opus_approval_in_a_strict_run(self):
        self.opus_plan(strict=True)
        cap = self.write_opus_caps()
        self.edit_state(opusApproval={"tickets": ["02"], "roles": [], "quotes": [], "sig": "0" * 64})
        code, out = self.ap("plan-models", "--provider", "anthropic", "--capabilities", cap, "--apply")
        self.assertNotEqual(code, 0, out)
        self.assertIn("подпись подтверждения Opus", out)
        self.assertTrue(all(not t.get("routing") for t in self.state()["tickets"]))
        self.assertFalse(os.path.isdir(os.path.join(self.root, ".claude", "agents")))

    # ── Opus без ручных шагов: подпись с run, Opus-ремонтник, agent-for, upgrade-tools, гейты ──

    def approved_opus_run(self, roles="repair,reviewer"):
        """Строгий прогон: пользователь подтвердил роли, plan-models --apply создал opusAgents и agentsSig."""
        self.opus_plan(strict=True)
        cap = self.write_opus_caps()
        self.assertEqual(self.ap("opus", "approve", "--roles", roles, "--by-user", "да, Opus для ремонта и ревью")[0], 0)
        self.apply_models(cap)
        return cap

    def route_of(self, tid):
        return next(t for t in self.state()["tickets"] if t["id"] == tid)["routing"]

    def test_opus_sig_is_bound_to_the_run(self):
        self.opus_plan(strict=True)
        self.assertEqual(self.ap("opus", "approve", "--tickets", "02", "--by-user", "да")[0], 0)
        self.assertIn("подпись: верна", self.ap("opus", "status")[1])
        for field, other in (("startedAt", "2020-01-01T00:00:00+00:00"), ("slug", "other-bot")):
            with self.subTest(field=field):
                original = self.state()[field]
                self.edit_state(**{field: other})            # то же подтверждение, но «из другого прогона»
                self.assertIn("НЕ СХОДИТСЯ", self.ap("opus", "status")[1])
                code, out = self.ap("opus", "approve", "--roles", "reviewer", "--by-user", "и ревью")
                self.assertNotEqual(code, 0, out)
                self.assertIn("подпись подтверждения Opus", out)
                self.edit_state(**{field: original})

    def test_opus_signature_is_checked_in_a_non_strict_run_with_a_key(self):
        gate_sign.ensure_key()
        self.opus_plan(strict=False)
        self.assertEqual(self.ap("opus", "approve", "--tickets", "02", "--by-user", "да")[0], 0)
        approval = self.state()["opusApproval"]
        self.assertIsNotNone(approval["sig"])
        self.assertIn("подпись: верна", self.ap("opus", "status")[1])
        self.edit_state(opusApproval=dict(approval, tickets=["02", "01"]))        # правка без ключа
        self.assertIn("НЕ СХОДИТСЯ", self.ap("opus", "status")[1])
        for args in (("opus", "approve", "--roles", "reviewer", "--by-user", "и ревью"),
                     ("plan-models", "--provider", "anthropic")):
            with self.subTest(args=args[0]):
                code, out = self.ap(*args)
                self.assertNotEqual(code, 0, out)
                self.assertIn("подпись подтверждения Opus", out)

    def test_fix_ticket_routes_to_the_opus_repairer_when_repair_is_approved(self):
        import claude_agent_guard
        cap = self.approved_opus_run()
        agents = self.state()["opusAgents"]
        self.fix_ticket("F1", cap)
        route = self.route_of("F1")
        self.assertEqual((route["agentType"], route["model"], route["effort"], route["effortEnforced"], route["verified"]),
                         (agents["repair"], "opus", "high", True, True))
        self.assertTrue(gate_sign.verify(gate_sign.routing_payload("F1", route), route["sig"]))
        self.assertEqual(self.ap("ticket", "F1", "start")[0], 0)
        ok, why = claude_agent_guard.decision(
            {"tool_name": "Agent", "tool_input": {"subagent_type": agents["repair"]}}, self.root)
        self.assertTrue(ok, why)

    def test_fix_ticket_keeps_the_plain_repairer_without_a_signed_repair_approval(self):
        self.opus_plan(strict=True)
        cap = self.write_opus_caps()
        self.assertEqual(self.ap("opus", "approve", "--roles", "reviewer", "--by-user", "да, только ревью")[0], 0)
        self.apply_models(cap)                      # профили Opus есть, но роли repair нет
        plain = self.state()["repairAgent"]["agentType"]
        self.assertIn("repair", self.state()["opusAgents"])
        self.fix_ticket("F1", cap)
        self.assertEqual(self.route_of("F1")["agentType"], plain)
        self.assertEqual(self.ap("opus", "approve", "--roles", "repair", "--by-user", "и ремонт")[0], 0)
        approval = self.state()["opusApproval"]
        self.edit_state(opusApproval=dict(approval, agentsSig="0" * 64))        # список профилей подделан
        self.fix_ticket("F2", cap)
        self.assertEqual(self.route_of("F2")["agentType"], plain)

    def test_agent_for_names_the_opus_profile_for_an_approved_role_and_a_big_diff(self):
        self.approved_opus_run()
        state = self.state()
        agents, plain_reviewer = state["opusAgents"], state["roleAgents"]["reviewer"]["agentType"]
        before = read(os.path.join(self.a, "state.js"))

        def asked(*args):
            code, out = self.ap("agent-for", *args)
            self.assertEqual(code, 0, out)
            return out.strip()

        self.assertEqual(asked("reviewer", "--diff-lines", "3001"), agents["reviewer"])
        self.assertEqual(asked("reviewer", "--diff-lines", "3000"), plain_reviewer)
        self.assertEqual(asked("reviewer"), plain_reviewer)
        self.assertEqual(asked("repair"), agents["repair"])
        self.assertEqual(read(os.path.join(self.a, "state.js")), before)

    def test_agent_for_gives_plain_profiles_without_approval(self):
        self.applied_strict_claude_plan()
        state = self.state()
        code, out = self.ap("agent-for", "reviewer", "--diff-lines", "99999")
        self.assertEqual((code, out.strip()), (0, state["roleAgents"]["reviewer"]["agentType"]))
        code, out = self.ap("agent-for", "repair")
        self.assertEqual((code, out.strip()), (0, state["repairAgent"]["agentType"]))
        self.assertNotEqual(self.ap("agent-for", "executor")[0], 0)

    def test_agent_for_ignores_a_role_the_user_did_not_approve(self):
        self.approved_opus_run(roles="reviewer")
        state = self.state()
        self.assertEqual(self.ap("agent-for", "repair")[1].strip(), state["repairAgent"]["agentType"])
        self.assertEqual(self.ap("agent-for", "reviewer", "--diff-lines", "4000")[1].strip(),
                         state["opusAgents"]["reviewer"])

    def test_fable_is_refused_even_with_an_opus_approval(self):
        import model_router
        for name in ("fable", "claude-fable-1", "opus/fable"):
            with self.subTest(name=name):
                self.assertFalse(model_router.is_allowed_subagent_model(name, premium_ok=True))
        self.assertTrue(model_router.is_allowed_subagent_model("opus", premium_ok=True))
        self.assertFalse(model_router.is_allowed_subagent_model("opus"))

    def fake_skill(self):
        """Копия tools навыка, которую можно «обновить» в тесте."""
        base = tempfile.mkdtemp(prefix="ap-skill-")
        self.addCleanup(shutil.rmtree, base, ignore_errors=True)
        shutil.copytree(os.path.join(SKILL, "tools"), os.path.join(base, "tools"),
                        ignore=shutil.ignore_patterns("__pycache__"))
        return base

    def bump(self, skill, *names):
        for name in names:
            with open(os.path.join(skill, "tools", name), "a", encoding="utf-8", newline="\n") as f:
                f.write("\n# новая версия\n")

    def test_upgrade_tools_copies_differing_and_new_files(self):
        skill = self.fake_skill()
        self.init()
        self.edit_state(skillDir=skill)
        self.bump(skill, "ap.py", "retry_policy.py", "claude_attest.py")      # claude_attest.py в .shopfloor/ нет
        code, out = self.ap("upgrade-tools")
        self.assertEqual(code, 0, out)
        self.assertIn("retry_policy.py", out)
        self.assertIn("ap.py", out)
        self.assertIn("claude_attest.py", out)
        for name in ("ap.py", "retry_policy.py", "claude_attest.py"):
            self.assertTrue(read(os.path.join(self.a, name)).endswith("# новая версия\n"), name)
        self.assertIn("уже совпадают", self.ap("upgrade-tools")[1])

    def test_upgrade_tools_does_nothing_while_a_ticket_is_in_work(self):
        skill = self.fake_skill()
        self.plan()
        self.ap("tickets")
        self.edit_state(skillDir=skill)
        self.assertEqual(self.ap("ticket", "01", "start")[0], 0)
        self.bump(skill, "retry_policy.py")
        mine = os.path.join(self.a, "retry_policy.py")
        code, out = self.ap("upgrade-tools")
        self.assertNotEqual(code, 0, out)
        self.assertIn("в работе", out)
        self.assertEqual(self.ap("stage", "build")[0], 0)                     # stage тоже молчит и не трогает
        self.assertFalse(read(mine).endswith("# новая версия\n"))
        self.assertEqual(self.ap("ticket", "01", "reset")[0], 0)
        code, out = self.ap("stage", "build")
        self.assertEqual(code, 0, out)
        self.assertIn("инструменты обновлены из навыка: retry_policy.py", out)
        self.assertTrue(read(mine).endswith("# новая версия\n"))

    def test_signed_run_upgrades_only_from_the_skill_dir_pinned_at_init(self):
        skill = self.fake_skill()
        code, out = self.ap("init", "--slug", "repair-bot", "--title", "Бот", "--skill-dir", skill, "--strict-routing")
        self.assertEqual(code, 0, out)
        self.dir = os.path.join(self.a, self.state()["dir"])
        names = ("ap.py", "gate_sign.py", "claude_agent_guard.py")
        evil = self.fake_skill()
        self.bump(evil, *names)
        before = {n: read(os.path.join(self.a, n)) for n in names if os.path.isfile(os.path.join(self.a, n))}
        self.edit_state(skillDir=evil)                          # правка state.js подменяет источник
        code, out = self.ap("stage", "build")
        self.assertEqual(code, 0, out)
        self.assertIn("инструменты не обновлены", out)
        self.assertNotEqual(self.ap("upgrade-tools")[0], 0)
        for n, text in before.items():
            self.assertEqual(read(os.path.join(self.a, n)), text, n)
        self.edit_state(skillDir=skill)                         # зафиксированный init каталог по-прежнему работает
        self.bump(skill, "retry_policy.py")
        code, out = self.ap("stage", "build")
        self.assertEqual(code, 0, out)
        self.assertIn("инструменты обновлены из навыка: retry_policy.py", out)

    def test_failed_write_in_the_middle_of_an_upgrade_leaves_ap_py_and_modules_untouched(self):
        skill = self.fake_skill()
        self.init()
        self.edit_state(skillDir=skill)
        self.bump(skill, "ap.py", "model_router.py", "retry_policy.py")
        os.mkdir(os.path.join(self.a, "retry_policy.py.new"))   # запись retry_policy.py упадёт с OSError
        names = ("ap.py", "model_router.py", "retry_policy.py")
        before = {n: read(os.path.join(self.a, n)) for n in names}
        code, out = self.ap("stage", "build")
        self.assertEqual(code, 0, out)
        self.assertIn("инструменты не обновлены", out)
        for n in names:
            self.assertEqual(read(os.path.join(self.a, n)), before[n], n)

    def test_init_upgrades_the_run_folder_and_replaces_ap_py_at_the_end(self):
        skill = self.fake_skill()
        self.bump(skill, "ap.py", "model_router.py")
        code, out = self.ap("init", "--slug", "repair-bot", "--title", "Бот", "--skill-dir", skill)
        self.assertEqual(code, 0, out)
        self.assertRegex(out, r"инструменты обновлены из навыка: ap\.py,.* model_router\.py")      # и новые файлы навыка
        for name in ("ap.py", "model_router.py"):
            self.assertTrue(read(os.path.join(self.a, name)).endswith("# новая версия\n"), name)
        self.assertEqual(self.ap("opus", "status")[1].strip(), "Opus не включён")      # новая копия работает

    def accepted_plan(self):
        """Верный план и принятые G1/G2/G4 + слепая приёмка."""
        self.plan()
        self.ap("tickets")
        self.assertEqual(self.ap("check-plan")[0], 0)
        gates = dict(self.state()["gates"], **{g: {"ok": True, "at": "2026-01-01T00:00:00+00:00"} for g in ("G1", "G2", "G4")})
        self.edit_state(gates=gates, blind={"checked": 3, "matched": 3, "mismatches": []})

    def test_check_plan_after_a_fix_ticket_keeps_the_gates_and_blind_result(self):
        self.accepted_plan()
        digest = self.state()["planContractDigest"]
        self.write("tickets/F1-branch-fix.md", ticket("F1", "Ремонт ветки", "R01", "—", ["src/core/"], 3))
        self.assertEqual(self.ap("tickets")[0], 0)
        code, out = self.ap("check-plan")
        self.assertEqual(code, 0, out)
        state = self.state()
        self.assertEqual(state["planContractDigest"], digest)
        self.assertTrue(all(state["gates"][g]["ok"] for g in ("G1", "G2", "G3", "G4")), state["gates"])
        self.assertEqual(state["blind"]["matched"], 3)

    def test_check_plan_after_editing_an_ordinary_ticket_resets_the_gates(self):
        self.accepted_plan()
        self.write("tickets/02-priem.md", ticket("02", "Приём иначе", "R01.1, R02, A01", "01", ["src/bot/"], 2))
        self.assertEqual(self.ap("tickets")[0], 0)
        self.assertEqual(self.ap("check-plan")[0], 0)
        state = self.state()
        for g in ("G1", "G2", "G4"):
            self.assertEqual((state["gates"][g]["ok"], state["gates"][g].get("reason")), (False, "plan-changed"))
        self.assertIsNone(state["blind"])


class Wave2Docs(unittest.TestCase):
    def doc(self, *parts):
        return read(os.path.join(os.path.dirname(HERE), *parts))

    def test_changelog_has_unreleased_entry_for_wave2(self):
        text = self.doc("CHANGELOG.md")
        unreleased = text[text.index("## Unreleased"):text.index("## 2.7.0")]
        for r in ("R22", "R22a", "R22b", "R22c"):
            self.assertRegex(unreleased, r"\*\*" + r + r"\b")

    def test_bash_hook_failure_documented(self):
        text = self.doc("docs", "shopfloor", "claude-code.md")
        section = text[text.index("### Bash hook failure"):]
        for needle in ("onFailure", "block", "ap.py", ".claude/settings.json",
                       "owner", "$(...)", "eval", "git.exe"):
            self.assertIn(needle, section)


class Pure(unittest.TestCase):
    """Функции без процесса: опознание своего сервера и версия навыка."""

    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("ap", AP)
        cls.m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.m)

    def test_is_ours(self):
        a = self.m.A
        self.assertTrue(self.m.is_ours("/usr/bin/python3 -m http.server 8000 --bind 127.0.0.1 --directory %s" % a))
        self.assertFalse(self.m.is_ours("python3 -m http.server 8000 --directory %s2" % a))
        self.assertFalse(self.m.is_ours("node http-server --directory %s" % a))

    def test_version(self):
        self.assertEqual(self.m._version('---\nname: x\nmetadata:\n  version: "2.0.1"\n---\nversion: 9'), (2, 0, 1))
        self.assertIsNone(self.m._version("---\nname: x\n---\nversion: 3\n"))

    def save_with_replace(self, replace):
        from unittest import mock
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "state.js")
            with mock.patch.object(self.m, "A", d), \
                    mock.patch.object(self.m.state_io, "WINDOWS", True), \
                    mock.patch.object(self.m.state_io.time, "sleep"), \
                    mock.patch.object(self.m.state_io.os, "replace", replace):
                try:
                    self.m.save({"rev": 4})
                    err = None
                except SystemExit as e:
                    err = e
            return err, sorted(os.listdir(d)), (read(path) if os.path.exists(path) else None)

    def test_save_survives_two_winerror_5(self):
        real, calls = os.replace, []

        def flaky(src, dst):
            calls.append(1)
            if len(calls) <= 2:
                exc = PermissionError(13, "denied")
                exc.winerror = 5
                raise exc
            real(src, dst)

        err, files, text = self.save_with_replace(flaky)
        self.assertIsNone(err)
        self.assertEqual(files, ["state.js"])
        self.assertIn('"rev": 5', text)

    def test_save_permanent_lock_dies_cleanly_without_tmp(self):
        def locked(src, dst):
            exc = PermissionError(13, "denied")
            exc.winerror = 32
            raise exc

        err, files, text = self.save_with_replace(locked)
        self.assertEqual(err.code, 1)
        self.assertEqual(files, [])

    def test_skill_declares_a_version(self):
        text = read(os.path.join(SKILL, "SKILL.md"))
        self.assertIsNotNone(self.m._version(text))


if __name__ == "__main__":
    unittest.main()
