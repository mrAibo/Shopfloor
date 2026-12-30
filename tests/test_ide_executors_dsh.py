"""Исполнитель DSH (spec «Исполнитель DSH»): запуск, разбор событий, ключ, остановка — на поддельном dsh.
Настоящие dsh, claude и codex не ищутся и не запускаются; ключ — выдуманная строка."""
import hashlib
import os
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import ide_fakes

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ide"))
sys.path.insert(0, str(ROOT / "skills" / "shopfloor" / "tools"))
import claude_stream  # noqa: E402
import executors  # noqa: E402
import land_guard  # noqa: E402
import permits  # noqa: E402
from executors import dsh  # noqa: E402

RUN = "demo|2026-12-25T10:00:00"
KEY = "ds-test-" + "Zq7mX4pA2b" * 3
MARK = "[REDACTED:DEEPSEEK_API_KEY]"
COMMAND = ["headless", "--json", "--permission-mode", "workspace-write", "--approval-policy", "never", "-"]
FINAL = {"final": "completed"}
SAY = {"say": "STATUS: DONE\nFILES: a.py"}


def step_end(inp=3, out=4):
    return {"step_end": {"inputTokens": inp, "outputTokens": out}}


class Case(unittest.TestCase):
    def setUp(self):
        self.top = ide_fakes.isolate(self)
        self.project = self.top / "project"
        self.project.mkdir()
        self.permits = permits.Permits(self.top / "shopfloor" / "ide" / "p", RUN)
        self.permits.grant("build", runs=20, minutes=60, tokens=10**9, usd=10, hours=2)
        self.fake = ide_fakes.FakeDsh(self.top / "bin")
        os.environ["DEEPSEEK_API_KEY"] = KEY               # вернёт isolate вместе со всем окружением
        self.lines = []

    def executor(self, find=None):
        return executors.get("dsh", find=find or self.fake.find)

    def task(self, **more):
        return executors.Task(**dict({"prompt": "Сделай таск 01.", "root": str(self.project), "model": "sonnet",
                                      "effort": "medium"}, **more))

    def take(self):
        return self.permits.take("build", priced=False)

    def run_task(self, task=None, launch=None, stop=None, feed=None, **plan):
        if plan:
            self.fake.scenario(**plan)
        return self.executor().run(task or self.task(), launch or self.take(), None, feed or self.lines.append,
                                   stop or threading.Event())

    def refused(self, error, call):
        """Отказ до старта: подделка не вызывалась совсем."""
        with self.assertRaises(error):
            call()
        self.assertEqual(self.fake.calls(), [])

    def dead(self):
        """Сама подделка и её потомок убиты."""
        for row in self.fake.calls("child") + [r for r in self.fake.sessions()]:
            self.assertTrue(ide_fakes.dies(row.get("child") or row["pid"]), row)

    def fresh_project(self, name):
        folder = self.top / name
        folder.mkdir()
        return folder


class Registry(unittest.TestCase):
    def test_the_registry_knows_dsh_and_the_provider_picks_the_executor(self):
        self.assertIs(executors.REGISTRY["dsh"], executors.Dsh)
        self.assertIsInstance(executors.get("dsh", find=lambda name: None), executors.Dsh)
        self.assertEqual((executors.Dsh.name, executors.Dsh.priced), ("dsh", False))
        self.assertTrue(executors.Claude.priced)
        for provider, kind in (("deepseek", executors.Dsh), ("anthropic", executors.Claude), (None, executors.Claude)):
            self.assertIs(type(executors.for_provider(provider, find=lambda name: None)), kind, provider)

    def test_an_unknown_provider_is_refused_and_the_known_ones_are_named(self):
        with self.assertRaises(executors.ExecutorError) as caught:
            executors.for_provider("openai")
        for word in ("openai", "anthropic", "deepseek"):
            self.assertIn(word, str(caught.exception))
        with self.assertRaises(executors.ExecutorError):
            executors.for_provider(["deepseek"])

    def test_the_provider_gets_the_finder_of_the_caller(self):
        found = executors.for_provider("deepseek", find=lambda name: "/x/" + name)
        self.assertEqual(found.find("dsh"), "/x/dsh")


class Parts(unittest.TestCase):
    """`usage` и `outcome` по готовым событиям, без запуска."""

    END = {"type": "status", "phase": "step_end", "usage": {"inputTokens": 1, "outputTokens": 2}}
    FINAL = {"type": "final", "reason": {"kind": "completed"}}

    def test_usage_of_an_event_is_its_tokens_and_never_dollars(self):
        adapter = dsh.Dsh()
        self.assertEqual(adapter.usage(self.END), permits.Usage(3, None))
        self.assertEqual(adapter.usage(dict(self.END, usage=None)), permits.Usage(None, None))
        cached = {"inputTokens": 1, "outputTokens": 2, "cacheReadTokens": 100, "cacheWriteTokens": 10, "reasoningTokens": 2}
        self.assertEqual(adapter.usage(dict(self.END, usage=cached)).tokens, 113)        # рассуждения уже в `outputTokens`
        self.assertIsNone(adapter.usage(dict(self.END, usage=dict(cached, cacheReadTokens="много"))).tokens)
        for event in (self.FINAL, {"type": "status", "phase": "start"}, {}):
            self.assertIsNone(adapter.usage(event))

    def test_the_outcome_by_the_code_and_the_events(self):
        adapter = dsh.Dsh()
        for events, code, ended in (([self.END, self.FINAL], 0, "done"), ([self.END, self.FINAL], 1, "crash"),
                                    ([self.END], 0, "crash"), ([], 0, "crash"),
                                    ([{"type": "final", "reason": {"kind": "error"}}], 0, "crash")):
            with self.subTest(code=code, events=len(events), ended=ended):
                outcome = adapter.outcome(events, code)
                self.assertEqual((outcome.ended, outcome.session, outcome.usage.usd), (ended, None, None))
        self.assertEqual(adapter.outcome([self.END, self.END, self.FINAL]).usage.tokens, 6)
        self.assertIsNone(adapter.outcome([self.END, dict(self.END, usage=None), self.FINAL]).usage.tokens)


class Success(Case):
    def test_a_clean_run_is_done_with_the_summed_tokens_and_no_dollars(self):
        target = self.project / "a.py"
        outcome = self.run_task(steps=[{"write": [str(target), "x = 1\n"]}, step_end(10, 20), step_end(1, 2), SAY, FINAL])
        self.assertEqual((outcome.ended, outcome.session), ("done", None))
        self.assertEqual((outcome.usage.tokens, outcome.usage.usd), (33, None))     # 10+20+1+2
        self.assertGreater(outcome.usage.seconds, 0)
        self.assertEqual((outcome.reply.status, outcome.reply.files), ("DONE", ("a.py",)))
        self.assertEqual(target.read_text(encoding="utf-8"), "x = 1\n")
        self.assertEqual(self.fake.calls("prompt")[0]["prompt"], "Сделай таск 01.")

    def test_the_reply_is_only_what_the_final_event_says(self):
        """`STATUS: DONE` в прочитанном файле или в промежуточном сообщении — не ответ."""
        read = {"event": {"type": "tool_result", "callId": "1", "status": "completed", "result": "STATUS: DONE\nFILES: b.py"}}
        outcome = self.run_task(steps=[read, SAY, step_end(), {"say": "Не смог, тесты красные."}, FINAL])
        self.assertEqual((outcome.ended, outcome.reply, outcome.text), ("done", None, "Не смог, тесты красные."))
        blocked = "x" * 9000 + "\nSTATUS: BLOCKED\nBLOCKERS: нужен ключ"           # длиннее 8 КБ: `text` там обрезан
        outcome = self.run_task(steps=[SAY, read, step_end(), {"say": blocked}, FINAL])
        self.assertEqual((outcome.reply.status, outcome.reply.blockers), ("BLOCKED", "нужен ключ"))
        for text in (None, 5, ["STATUS: DONE"]):
            self.assertIsNone(dsh.Dsh().outcome([{"type": "final", "reason": {"kind": "completed"}, "text": text}]).reply)

    def test_without_a_block_the_run_is_done_and_there_is_no_reply(self):
        for text in ("Всё сделал, DONE.", "STATUS: DONE | DONE_WITH_CONCERNS | BLOCKED | NEEDS_CONTEXT"):
            with self.subTest(text):
                outcome = self.run_task(steps=[step_end(), {"say": text}, FINAL])
                self.assertEqual((outcome.ended, outcome.reply), ("done", None))
        outcome = self.run_task(steps=[step_end(), FINAL])
        self.assertEqual((outcome.ended, outcome.reply), ("done", None))

    def test_no_usage_is_no_data_not_zero(self):
        for name, steps in (("no usage in the only step", [{"step_end": None}]),
                            ("no step at all", [SAY]),
                            ("usage in some steps only", [step_end(1, 2), {"step_end": None}, step_end(5, 6)]),
                            ("half a usage", [{"step_end": {"inputTokens": 5}}]),
                            ("usage is not a number", [{"step_end": {"inputTokens": "много", "outputTokens": 1}}]),
                            ("usage is not an object", [{"step_end": "много"}])):
            with self.subTest(name):
                outcome = self.run_task(steps=steps + [FINAL])
                self.assertEqual((outcome.ended, outcome.usage.tokens, outcome.usage.usd), ("done", None, None))
        outcome = self.run_task(steps=[step_end(0, 0), FINAL])
        self.assertEqual(outcome.usage.tokens, 0)                    # нуль, который DSH сообщил, — не «нет данных»

    def test_lines_that_are_not_events_are_ignored(self):
        outcome = self.run_task(steps=[{"raw": "не json"}, {"raw": "[1, 2]"}, {"raw": '"STATUS: BLOCKED"'}, {"raw": ""},
                                       {"raw": "{broken"}, step_end(1, 2), SAY, FINAL])
        self.assertEqual((outcome.ended, outcome.usage.tokens, outcome.reply.status), ("done", 3, "DONE"))

    def test_the_feed_has_a_line_per_step_and_no_raw_events(self):
        self.run_task(steps=[step_end(10, 20), {"step_end": None}, SAY, FINAL])
        steps = [line for line in self.lines if "шаг завершён" in line]
        self.assertEqual(len(steps), 2)
        self.assertIn("30", steps[0])
        self.assertIn("нет данных", steps[1])
        for line in self.lines:
            for bad in ("{", "step_end", "inputTokens", "STATUS"):
                self.assertNotIn(bad, line)

    def test_a_priced_launch_runs_the_same_way(self):
        outcome = self.run_task(launch=self.permits.take("build"))
        self.assertEqual((outcome.ended, outcome.usage.tokens, outcome.usage.usd), ("done", 7, None))


class Crash(Case):
    def test_a_nonzero_code_is_a_crash_with_the_words_and_without_a_secret(self):
        for name, steps in (("words only", [{"stderr": "fake failure sk-abcdefgh12345678"}, {"exit": 1}]),
                            ("a clean stream and code 1", [step_end(1, 2), SAY, FINAL,
                                                           {"stderr": "fake failure sk-abcdefgh12345678"}, {"exit": 1}])):
            with self.subTest(name):
                outcome = self.run_task(steps=steps)
                self.assertEqual((outcome.ended, outcome.reply), ("crash", None))
                self.assertIn("fake failure", outcome.text)
                self.assertIn("кодом 1", outcome.text)
                self.assertNotIn("sk-abcdefgh", outcome.text)
        self.assertEqual(outcome.usage.tokens, 3)                      # расход из уже пришедших шагов не теряется

    def test_a_stream_that_stops_without_final_is_a_crash_with_code_0_and_with_code_1(self):
        for code in (0, 1):
            for steps in ([step_end(1, 2)], [], [step_end(1, 2), SAY]):
                with self.subTest(code=code, steps=len(steps)):
                    outcome = self.run_task(steps=steps + [{"exit": code}])
                    self.assertEqual((outcome.ended, outcome.reply), ("crash", None))
                    self.assertTrue(outcome.text)

    def test_a_final_that_is_not_completed_is_a_crash_that_names_the_kind(self):
        outcome = self.run_task(steps=[step_end(1, 2), SAY, {"final": "max_turns"}])
        self.assertEqual((outcome.ended, outcome.reply, outcome.usage.tokens), ("crash", None, 3))
        self.assertIn("max_turns", outcome.text)
        outcome = self.run_task(steps=[{"final": None}])                # у final нет reason.kind
        self.assertEqual(outcome.ended, "crash")

    def test_a_program_that_cannot_start_is_a_crash_not_a_traceback(self):
        launch = self.take()
        with mock.patch.object(claude_stream, "Child", side_effect=OSError("нет файла")):
            outcome = self.run_task(launch=launch)
        self.assertEqual(outcome.ended, "crash")
        self.assertIn("нет файла", outcome.text)
        self.assertTrue(launch.used)


class Timing(Case):
    """Остановка и время: пределы короткие, поэтому класс идёт без соседей по загрузке."""

    serial = True

    def stopper(self, stop):
        def feed(line):
            self.lines.append(line)
            if "шаг завершён" in line:
                stop.set()
        return feed

    def test_stop_kills_the_program_and_its_child_and_keeps_the_tokens_that_came(self):
        stop = threading.Event()
        self.fake.scenario(steps=[{"child": True}, step_end(1, 2), {"deaf": True}])
        began = time.monotonic()
        outcome = self.executor().run(self.task(), self.take(), None, self.stopper(stop), stop)
        self.assertEqual((outcome.ended, outcome.reply, outcome.usage.tokens, outcome.usage.usd),
                         ("stopped", None, 3, None))
        self.assertLess(time.monotonic() - began, 30)
        self.dead()

    def test_stop_before_the_start_runs_nothing(self):
        stop = threading.Event()
        stop.set()
        launch = self.take()
        self.assertEqual(self.run_task(launch=launch, stop=stop).ended, "stopped")
        self.assertEqual(self.fake.calls(), [])
        self.assertFalse(launch.used)

    def test_the_time_limit_ends_the_run_and_leaves_no_process(self):
        self.fake.scenario(steps=[{"child": True}, step_end(1, 2), {"deaf": True}])
        with mock.patch.object(dsh, "TIME_LIMIT", 3):
            outcome = self.executor().run(self.task(), self.take(), None, None, threading.Event())
        self.assertEqual((outcome.ended, outcome.reply, outcome.usage.tokens), ("timeout", None, 3))
        self.dead()

    def test_the_time_left_of_the_permit_limits_the_run(self):
        self.permits.grant("build", runs=2, minutes=0.05, tokens=100, usd=1, hours=1)        # 3 секунды
        outcome = self.run_task(steps=[{"child": True}, {"deaf": True}])
        self.assertEqual(outcome.ended, "timeout")
        self.dead()

    def test_ctrl_c_in_the_middle_of_the_run_stops_it(self):
        def feed(line):
            if "шаг завершён" in line:
                raise KeyboardInterrupt()
        self.fake.scenario(steps=[{"child": True}, step_end(1, 2), {"deaf": True}])
        outcome = self.executor().run(self.task(), self.take(), None, feed, threading.Event())
        self.assertEqual(outcome.ended, "stopped")
        self.dead()

    def test_a_program_that_closes_its_output_and_does_not_exit_is_killed(self):
        self.fake.scenario(steps=[step_end(1, 2), FINAL, {"close_out": True}, {"deaf": True}])    # без потомка: он держал бы вывод
        began = time.monotonic()
        with mock.patch.object(dsh, "CLOSE_WAIT", 1), mock.patch.object(dsh, "TIME_LIMIT", 6):
            outcome = self.executor().run(self.task(), self.take(), None, None, threading.Event())
        # под Windows обёртка `.cmd` держит трубу открытой, и тот же застой виден как время
        self.assertEqual(outcome.ended, "timeout" if os.name == "nt" else "crash", outcome.text)
        self.assertEqual((outcome.reply, outcome.usage.tokens), (None, 3))
        self.assertLess(time.monotonic() - began, 30)
        self.dead()


class Key(Case):
    def probe(self, root):
        return self.executor().probe(str(root))

    def test_without_a_key_nothing_is_started_and_the_words_say_where_to_put_it(self):
        del os.environ["DEEPSEEK_API_KEY"]
        for number, (name, make) in enumerate((
                ("no file", lambda p: None),
                ("empty value", lambda p: (p / ".env").write_text("DEEPSEEK_API_KEY=\n", encoding="utf-8")),
                ("blank value", lambda p: (p / ".env").write_text("DEEPSEEK_API_KEY=   \n", encoding="utf-8")),
                ("empty quotes", lambda p: (p / ".env").write_text("DEEPSEEK_API_KEY=''\n", encoding="utf-8")),
                ("commented out", lambda p: (p / ".env").write_text("# DEEPSEEK_API_KEY=%s\n" % KEY, encoding="utf-8")),
                ("other name", lambda p: (p / ".env").write_text("OTHER_API_KEY=%s\n" % KEY, encoding="utf-8")),
                ("a folder named .env", lambda p: (p / ".env").mkdir()),
                ("only in a subfolder", lambda p: ((p / "sub").mkdir(), (p / "sub" / ".env").write_text(
                    "DEEPSEEK_API_KEY=%s\n" % KEY, encoding="utf-8"))))):
            with self.subTest(name):
                root = self.fresh_project("p%d" % number)
                make(root)
                self.assertIsNone(dsh.key_source(str(root)))
                self.assertIn("DEEPSEEK_API_KEY", self.probe(root).problem)
                launch = self.take()
                with self.assertRaises(executors.ExecutorError) as caught:
                    self.run_task(self.task(root=str(root)), launch=launch)
                self.assertIn("DEEPSEEK_API_KEY", str(caught.exception))
                self.assertEqual(self.fake.sessions(), [])               # запуск не начинался (`--version` можно)
                self.assertFalse(launch.used)
        os.environ["DEEPSEEK_API_KEY"] = ""
        self.assertIsNone(dsh.key_source(str(self.project)))
        os.environ["DEEPSEEK_API_KEY"] = "  "
        self.assertIsNone(dsh.key_source(str(self.project)))

    def test_the_source_is_named_and_the_value_is_nowhere_in_the_probe(self):
        for name, content in (("plain", "DEEPSEEK_API_KEY=%s\n"), ("export and double quotes", 'export DEEPSEEK_API_KEY="%s"\n'),
                              ("single quotes", "DEEPSEEK_API_KEY='%s'\n"), ("spaces", "  DEEPSEEK_API_KEY = %s  \n"),
                              ("crlf and other lines", "A=1\r\nexport DEEPSEEK_API_KEY=%s\r\nB=2\r\n"),
                              ("comment after the value", "DEEPSEEK_API_KEY=%s # мой ключ\n"),
                              ("bom", "\ufeffDEEPSEEK_API_KEY=%s\n")):
            with self.subTest(name):
                os.environ.pop("DEEPSEEK_API_KEY", None)
                root = self.fresh_project("f" + str(abs(hash(name))))
                (root / ".env").write_bytes((content % KEY).encode("utf-8"))
                self.assertEqual(dsh.key_source(str(root)), "dotenv")
                info = self.probe(root)
                self.assertIsNone(info.problem)
                self.assertIn("из файла .env проекта", info.auth)
                self.assertNotIn(KEY, repr(info))
        os.environ["DEEPSEEK_API_KEY"] = KEY
        info = self.probe(self.project)
        self.assertIn("из окружения", info.auth)
        self.assertNotIn(KEY, repr(info))
        self.assertEqual(dsh.key_source(str(self.project)), "env")

    def test_the_environment_wins_and_an_empty_one_falls_back_to_the_file(self):
        (self.project / ".env").write_text("DEEPSEEK_API_KEY=%s\n" % (KEY + "-file"), encoding="utf-8")
        self.assertEqual(dsh.key_source(str(self.project)), "env")
        self.assertEqual(dsh.key_source(str(self.project), {"DEEPSEEK_API_KEY": ""}), "dotenv")
        self.assertEqual(dsh.key_source(str(self.project), {}), "dotenv")
        self.assertIsNone(dsh.key_source(str(self.top), {}))

    def test_a_dotenv_that_is_a_link_is_not_read(self):
        real = self.top / "elsewhere.env"
        real.write_text("DEEPSEEK_API_KEY=%s\n" % KEY, encoding="utf-8")
        try:
            os.symlink(real, self.project / ".env")
        except (OSError, NotImplementedError):
            return                                           # Windows без права на ссылки: проверять нечем
        self.assertIsNone(dsh.key_source(str(self.project), {}))

    def test_the_value_is_nowhere_in_what_comes_out_even_when_the_program_prints_it(self):
        text = "STATUS: DONE\nFILES: a.py\nCONCERNS: ключ " + KEY
        for where in ("env", "dotenv"):
            with self.subTest(where):
                if where == "dotenv":
                    os.environ.pop("DEEPSEEK_API_KEY", None)
                    (self.project / ".env").write_text("DEEPSEEK_API_KEY=%s\n" % KEY, encoding="utf-8")
                self.lines.clear()
                done = self.run_task(steps=[{"leak": KEY}, step_end(1, 2), {"say": text}, {"stderr": "warn " + KEY}, FINAL])
                crash = self.run_task(steps=[{"leak": KEY}, {"exit": 1}])
                shown = "\n".join(self.lines + [done.text, crash.text, repr(done.reply), repr(done.usage)])
                self.assertEqual((done.ended, crash.ended), ("done", "crash"))
                self.assertNotIn(KEY, shown)
                self.assertNotIn(KEY[:20], shown)
                self.assertIn(MARK, crash.text)                  # заменён самим ключом, а не общей маской
                self.assertIn(MARK, done.reply.concerns)

    def test_the_program_gets_only_the_deepseek_key(self):
        os.environ.update({"ANTHROPIC_API_KEY": "fake-0001", "ANTHROPIC_BASE_URL": "http://router.invalid",
                           "OPENAI_API_KEY": "fake-0002", "GITHUB_TOKEN": "fake-0003", "MY_SECRET": "fake-0004",
                           "CLAUDECODE": "1", "CLAUDE_CODE_USE_VERTEX": "1", "SHOPFLOOR_HOME": str(self.top / "home")})
        self.run_task()
        session, = self.fake.sessions()
        self.assertEqual(session["env"], ["CLAUDE_CODE_DISABLE_ADVISOR_TOOL", "DEEPSEEK_API_KEY"])
        self.assertEqual((session["bytecode"], session["ci"]), ("1", "1"))
        for call in self.fake.calls("args"):                     # версия узнаётся и вовсе без ключа
            if call["args"] == ["--version"]:
                self.assertNotIn("DEEPSEEK_API_KEY", call["env"])

    def test_a_key_that_is_only_in_the_file_is_not_put_into_the_environment(self):
        del os.environ["DEEPSEEK_API_KEY"]
        (self.project / ".env").write_text("DEEPSEEK_API_KEY=%s\n" % KEY, encoding="utf-8")
        self.assertEqual(self.run_task().ended, "done")
        self.assertNotIn("DEEPSEEK_API_KEY", self.fake.sessions()[0]["env"])

    def test_an_empty_variable_is_not_handed_over_to_hide_the_file(self):
        os.environ["DEEPSEEK_API_KEY"] = ""
        (self.project / ".env").write_text("DEEPSEEK_API_KEY=%s\n" % KEY, encoding="utf-8")
        self.assertEqual(self.run_task().ended, "done")
        self.assertNotIn("DEEPSEEK_API_KEY", self.fake.sessions()[0]["env"])

    def test_the_other_programs_and_the_check_of_the_landing_do_not_get_the_key(self):
        env, removed = land_guard.clean_env()
        self.assertNotIn("DEEPSEEK_API_KEY", env)
        self.assertIn("DEEPSEEK_API_KEY", removed)
        self.assertNotIn("DEEPSEEK_API_KEY", claude_stream.child_env())
        self.assertNotIn("DEEPSEEK_API_KEY", claude_stream.child_env(("CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_API_KEY")))


class Command(Case):
    def test_the_command_is_exactly_the_probe_one_without_dirs_models_or_effort(self):
        self.run_task(self.task(add_dir=str(self.top), model="opus", effort="max", session="abc-123"))
        session, = self.fake.sessions()
        self.assertEqual(session["args"], COMMAND)
        self.assertTrue(os.path.samefile(session["cwd"], self.project))
        self.assertEqual(self.executor().command(self.task()), [self.fake.path, *COMMAND])
        self.assertEqual(self.executor().command(self.task(), path="/x/dsh")[0], "/x/dsh")

    def test_a_task_of_a_megabyte_arrives_whole_and_the_run_does_not_hang(self):
        prompt = "Таск 01. " + "ж" * 700_000                      # около 1,4 МБ в UTF-8
        began = time.monotonic()
        outcome = self.run_task(self.task(prompt=prompt), early_lines=300)    # вывод раньше, чем прочитан вход
        self.assertEqual(outcome.ended, "done", outcome.text)
        row, = self.fake.calls("prompt_sha")
        self.assertEqual((row["prompt_len"], row["prompt_sha"]), (len(prompt), hashlib.sha256(prompt.encode()).hexdigest()))
        self.assertLess(time.monotonic() - began, 60)


class Probing(Case):
    def test_the_working_version_does_not_warn_and_nothing_is_chosen_by_the_program(self):
        info = self.executor().probe(str(self.project))
        self.assertEqual((info.problem, info.warnings, info.version), (None, (), "0.2.2-rc.1"))
        self.assertEqual((info.models, info.efforts, info.billing), ((), (), "key"))
        self.assertEqual(info.path, self.fake.path)
        self.assertTrue(info.auth)
        self.assertEqual(dsh.Dsh.VERIFIED, "0.2.2-rc.1")

    def test_another_or_unknown_version_warns_and_does_not_refuse(self):
        for text, version in (("dsh 0.3.0\n", "0.3.0"), ("0.2.2", "0.2.2"), ("dsh version 1.0.0-beta.2 (build 5)", "1.0.0-beta.2"),
                              ("что-то новое", None), ("", None)):
            with self.subTest(text):
                self.fake.scenario(version=text)
                info = self.executor().probe(str(self.project))
                self.assertEqual((info.problem, info.version), (None, version))
                self.assertEqual(len(info.warnings), 1)
                self.assertIn("0.2.2-rc.1", info.warnings[0])
                self.assertIn(version or "не определена", info.warnings[0])
        self.fake.scenario(version_exit=2)                       # `--version` не поддержан
        info = self.executor().probe(str(self.project))
        self.assertEqual((info.problem, info.version, len(info.warnings)), (None, None, 1))
        self.lines.clear()
        self.assertEqual(self.run_task(version="dsh 0.3.0").ended, "done")
        self.assertIn("0.3.0", " ".join(self.lines))

    def test_without_the_program_the_words_say_so(self):
        info = self.executor(find=lambda name: None).probe(str(self.project))
        self.assertIn("dsh", info.problem)
        self.assertIsNone(info.path)

    def test_a_dsh_inside_the_project_is_never_run(self):
        inner = self.project / "node_modules" / ".bin"
        inner.mkdir(parents=True)
        planted = ide_fakes.FakeDsh(inner)
        info = self.executor(find=planted.find).probe(str(self.project))
        self.assertIn("внутри проекта", info.problem)
        with self.assertRaises(executors.ExecutorError):
            self.executor(find=planted.find).run(self.task(), self.take(), None, None, threading.Event())
        self.assertEqual(planted.calls(), [])


class Refusals(Case):
    def test_without_a_launch_or_with_a_wrong_one_nothing_starts(self):
        adapter = self.executor()
        forged = permits.Launch("0" * 32, "build", None, 600)
        for launch in (None, forged, ("x", "build", None, 600)):
            self.refused(permits.PermitError, lambda: adapter.run(self.task(), launch, None, None, threading.Event()))
        launch = self.take()
        self.assertEqual(adapter.run(self.task(), launch, None, None, threading.Event()).ended, "done")
        self.fake.scenario()
        self.refused(permits.PermitError, lambda: adapter.run(self.task(), launch, None, None, threading.Event()))
        closed = self.take()
        self.permits.close(closed, None, priced=False)
        self.refused(permits.PermitError, lambda: adapter.run(self.task(), closed, None, None, threading.Event()))

    def test_a_launch_of_another_kind_and_a_role_that_is_not_the_executor_do_not_start(self):
        self.permits.grant("plan", runs=2, minutes=5, tokens=100, usd=1, hours=1)
        adapter = self.executor()
        self.refused(permits.PermitError, lambda: adapter.run(self.task(), self.permits.take("plan", priced=False), None,
                                                              None, threading.Event()))
        for role in ("planner", "review", "acceptance", "странная"):
            self.refused((permits.PermitError, executors.ExecutorError),
                         lambda: adapter.run(self.task(role=role), self.take(), None, None, threading.Event()))

    def test_without_a_key_the_launch_stays_unused_and_the_permit_is_not_spent_for_good(self):
        del os.environ["DEEPSEEK_API_KEY"]
        launch = self.take()
        with self.assertRaises(executors.ExecutorError):
            self.executor().run(self.task(), launch, None, None, threading.Event())
        self.assertFalse(launch.used)


class Money(Case):
    def test_a_run_of_dsh_takes_no_dollars_even_when_the_sum_is_gone_and_even_when_it_crashes(self):
        self.permits.close(self.permits.take("build"), permits.Usage(1, 10.0, 1))          # сумма кончилась
        with self.assertRaises(permits.PermitError):
            self.permits.take("build")
        for steps, ended in ((None, "done"), ([step_end(5, 6), {"exit": 1}], "crash")):
            launch = self.take()
            outcome = self.run_task(launch=launch, **({} if steps is None else {"steps": steps}))
            self.assertEqual((outcome.ended, outcome.usage.usd), (ended, None))
            self.assertIsNone(self.permits.close(launch, outcome.usage, priced=False))
            self.assertEqual((self.permits.held(), self.permits.left("build")["usd"]), (0, 0))
        self.assertEqual(self.permits.left("build")["tokens"], 10**9 - 1 - 7 - 11)


if __name__ == "__main__":
    unittest.main()
