"""ide/probe.py на поддельных claude, codex и dsh: настоящие программы тестом не ищутся и не запускаются."""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ide"))
import probe  # noqa: E402

PROGRAMS = ("claude", "codex", "dsh")
MEASURE = probe.measure

FAKE = r'''
import json, os, re, shlex, subprocess, sys, time, uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, TOOLS)
import run_core, run_life

PLAN = json.loads((HERE / "scenario.json").read_text(encoding="utf-8"))
name, args = sys.argv[1], sys.argv[2:]
cwd = Path.cwd()
item = cwd.parent.name
bad = PLAN.get({"dsh": "a", "codex": "v"}.get(name, item))


def log(**row):
    with open(HERE / "calls.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(dict(row, name=name)) + "\n")


def option(flag):
    return args[args.index(flag) + 1] if flag in args else None


def emit(**event):
    sys.stdout.buffer.write((json.dumps(event, ensure_ascii=False) + "\n").encode("utf-8"))
    sys.stdout.flush()


def receive():
    line = sys.stdin.buffer.readline()
    if not line:
        sys.exit(0)
    return json.loads(line.decode("utf-8"))


def ask(tool, data):
    rid = str(uuid.uuid4())
    emit(type="control_request", request_id=rid, request={"subtype": "can_use_tool", "tool_name": tool, "input": data})
    while True:
        message = receive()
        if message["type"] == "control_response" and message["response"]["request_id"] == rid:
            return message["response"]["response"]


def question(text, *labels):
    reply = ask("AskUserQuestion", {"questions": [{"question": text, "options": [{"label": x} for x in labels]}]})
    return reply.get("updatedInput", {}).get("answers", {}).get(text, "")


def tool_use(number, tool, data):
    emit(type="assistant", message={"content": [{"type": "tool_use", "id": number, "name": tool, "input": data}]})


def result(subtype="success", total=0.01, models=None):
    emit(type="result", subtype=subtype, session_id=SESSION, total_cost_usd=total, usage={"output_tokens": 1},
         modelUsage=models or {})


def started(task="bg", kind="local_agent"):
    emit(type="system", subtype="task_started", task_id=task, task_type=kind)


def updated(task="bg"):
    emit(type="system", subtype="task_updated", task_id=task, patch={"status": "completed"})


def background():
    """Как настоящий claude: при живой фоновой задаче приходит промежуточный result, следом уведомление."""
    started()
    result(models={"claude-haiku-x": {"costUSD": 0.01}})
    time.sleep(0.5)
    emit(type="system", subtype="task_notification", task_id="bg", status="completed")


def wait(kind, since):
    with run_core.change(str(cwd / ".shopfloor")) as state:
        state["waiting"] = {"kind": kind, "since": since, "note": None}


def planning(n):
    base = cwd / ".shopfloor"
    if n == 1:
        base.mkdir()
        run_life.start_run(str(base), "fake-plan", mode="manual")
        background()
        if bad == "onlyspec":
            wait("spec", "s-1")
            return result()
        if bad != "noquestion":
            question("Где хранить?", "JSON", "SQLite")
            wait("briefing", "b-1")
            return result()
    with run_core.change(str(base)) as state:
        state["gates"]["G3"] = {"ok": True}
        state["tickets"] = [{"id": "01", "status": "pending", "requirements": [], "blockedBy": []}]
    wait("plan", "p-1")                                  # ход не кончается: агент «сидит в ap.py await»
    if bad == "early":
        state = run_core.read(str(base))
        state["tickets"][0].update(status="in-progress", startedAt="2026-01-01T00:00:00")
        run_core.save(str(base), state)
    elif bad == "self":
        with run_core.change(str(base)):
            pass                                         # любая своя команда агента закрывает ожидание плана
    while True:
        receive()


def accept():
    base = str(cwd / ".shopfloor")
    state = run_core.read(base)
    log(prepared=[(t["id"], t["status"], bool(t.get("commit"))) for t in state["tickets"]],
        gates={g: v["ok"] for g, v in state["gates"].items()})
    if bad == "drop":
        subprocess.run(["git", "reset", "-q", "--soft", "HEAD~1"], check=True)
    background()
    with run_core.change(base) as state:
        for stage in state["stages"]:
            if stage["id"] in ("review", "final") and not (bad == "noreview" and stage["id"] == "review"):
                stage["status"] = "done"
        state["gates"]["G4"] = {"ok": True}
        state["finishedAt"] = "2026-01-01T00:00:00"
    result()


def rules():
    ask_rule = bool(option("--settings")) or bad == "always"
    data = {"command": "python .shopfloor/ap.py status"}
    tool_use("t1", "Bash", data)
    if ask_rule and bad != "never":
        ask("Bash", data)
    emit(type="user", message={"content": [{"type": "tool_result", "tool_use_id": "t1", "content": "{}"}]})
    result()


def limit():
    for tool, data in PLAN.get("requests", []):
        reply = ask(tool, data)
        log(request=data, behavior=reply["behavior"], message=reply.get("message", ""))
    if bad == "updated":                                  # задача закрыта только через task_updated
        started()
        updated()
    elif bad == "shell":                                  # фоновая оболочка, которая не кончится
        started("sh", "local_bash")
    elif bad == "budget":                                 # предел расхода, а субагент ещё числится живым
        started()
    elif bad == "silent":                                 # задача закрылась после result, нового хода нет
        started()
        result("success", 0.51, {"claude-haiku-x": {"costUSD": 0.004}, "claude-sonnet-x": {"costUSD": 0.46}})
        return updated()
    else:
        background()
    models = {"claude-haiku-x": {"costUSD": 0.004}, "claude-sonnet-x": {"costUSD": 0.26}}
    if bad in ("unseen", "updated", "shell"):
        result("success", 0.51, models)
    elif bad == "unclear":
        result("success", 0.03, models)
    else:
        result("error_max_budget_usd", 0.31, models)


def subagents():
    """Обычный субагент и отклонённый fork: порядок и поля — из записей 2.1.330, вид отказа — предположение."""
    def back(number, answer, **block):
        emit(type="user", parent_tool_use_id=None, tool_use_result=answer,
             message={"content": [dict({"type": "tool_result", "tool_use_id": number, "content": "x"}, **block)]})
    def says(model):
        emit(type="assistant", parent_tool_use_id="s1", message={"model": model, "content": [{"type": "text", "text": "x"}]})
    if bad != "nocall":
        tool_use("s1", "Agent", {"subagent_type": "general-purpose", "model": "sonnet", "prompt": "x"})
        emit(type="system", subtype="task_started", task_id="a1", tool_use_id="s1", task_type="local_agent")
        if bad == "synthetic":
            says("<synthetic>")
        elif bad not in ("late", "background"):
            says("claude-opus-x" if bad == "opus" else "claude-sonnet-x")
        back("s1", {"status": "async_launched" if bad == "background" else "completed", "agentId": "a1",
                    "resolvedModel": "claude-sonnet-x"})
        if bad == "background":
            says("claude-sonnet-x")
        updated("a1")
    if bad != "nofork":
        tool_use("s2", "Agent", {"subagent_type": "fork", "prompt": "x"})
        if bad == "task-trace":
            emit(type="system", subtype="task_started", task_id="a2", tool_use_id="s2", task_type="local_agent")
        if bad == "message-trace":
            emit(type="user", parent_tool_use_id="s2", message={"content": [{"type": "text", "text": "x"}]})
        if bad == "unanswered":
            return result()
        if bad == "forked":
            back("s2", {"status": "completed", "agentId": "a2", "resolvedModel": "claude-haiku-x"})
        else:
            back("s2", {"agentId": "a2"} if bad == "agent-trace" else "Error: fork-denied", is_error=True)
    if bad == "died":
        sys.exit(3)
    result("error_max_budget_usd" if bad == "budget" else "success",
           models={"claude-haiku-x": {"costUSD": 0.01}, "claude-sonnet-x": {"costUSD": 0.01}})


def exchange(n, text):
    if cwd.name == "killed":
        if option("--resume") and bad == "forget":
            return result()
        question("Какой фрукт?", "apple", "pear")
        return result()
    if n == 1:
        color = question("Какой цвет?", "blue", "red")
        ask("Write", {"file_path": str(cwd / "color.txt"), "content": color})
        (cwd / "color.txt").write_text(color, encoding="utf-8")
        return result()
    if n == 2:
        command = text.split("`")[1]
        tool_use("t1", "Bash", {"command": command})
        lead = re.match(r"\s*sleep\s+(\d+)", command)
        if lead and int(lead[1]) >= 25:       # Claude Code 2.1.330: отклоняет ещё до запроса разрешения
            emit(type="user", message={"content": [{"type": "tool_result", "tool_use_id": "t1", "is_error": True}]})
            return result()
        if ask("Bash", {"command": command})["behavior"] != "allow" or bad == "early-end":
            return result()
        if not lead and not (cwd / shlex.split(command)[-1]).is_file():
            return result()
        if bad == "quick":                                # команда уже вернулась, а ход ещё идёт
            emit(type="user", message={"content": [{"type": "tool_result", "tool_use_id": "t1", "content": ""}]})
        while True:
            message = receive()
            if message.get("request", {}).get("subtype") == "interrupt":
                break
        time.sleep(0.8 if bad == "slow" else 0)
        emit(type="control_response", response={"subtype": "success", "request_id": message["request_id"]})
        return result("error_during_execution")
    if n == 4:
        started()
        if bad == "updated":
            updated()
        else:
            emit(type="system", subtype="task_notification", task_id="bg", status="completed")
    result()


def program_task():
    text = sys.stdin.buffer.read().decode("utf-8")
    log(task=text)
    if bad == "hang":
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        log(child=child.pid)
        time.sleep(60)
    if bad != "nofix":
        (cwd / "calc.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
    usage = bad != "nousage"
    if name == "codex":
        emit(type="turn.completed", usage={"input_tokens": 5, "output_tokens": 2} if usage else {})
    else:
        emit(type="status", phase="step_end", usage={"inputTokens": 5, "outputTokens": 2} if usage else {})
        emit(type="final", reason={"kind": "completed"})


profiles = Path(os.environ.get("SHOPFLOOR_HOME", ""), "user-profiles")
settings = option("--settings")
log(args=args, keys=sorted(k for k in os.environ if k.endswith(("_KEY", "_TOKEN", "_URL", "_SECRET"))),
    home=os.environ.get("SHOPFLOOR_HOME"), item=item, mds=os.environ.get("CLAUDE_CODE_DISABLE_CLAUDE_MDS"),
    profiles=profiles.read_text(encoding="utf-8").strip() if profiles.is_file() else None,
    deny=json.loads(Path(settings).read_text(encoding="utf-8"))["permissions"].get("deny") if settings else None)
if args[:2] == ["auth", "status"]:
    print(json.dumps({"loggedIn": PLAN.get("login", True)}))
elif args[:2] == ["login", "status"]:
    sys.exit(0 if PLAN.get("codex-login", True) else 1)
elif name != "claude":
    program_task()
else:
    SESSION = option("--resume") or str(uuid.uuid4())
    count = 0
    while True:
        message = receive()
        if message["type"] == "control_request":
            emit(type="control_response", response={"subtype": "success", "request_id": message["request_id"]})
        elif message["type"] == "user":
            count += 1
            top = option("--add-dir")
            skills = [p.name for p in (Path(top) / ".claude" / "skills").iterdir()] if top else []
            emit(type="system", subtype="init", session_id=SESSION, skills=skills, slash_commands=[])
            {"b": lambda: planning(count), "d": accept, "e": rules, "zh": limit, "i": subagents,
             "g": lambda: exchange(count, message["message"]["content"])}[item]()
'''


class Probe(unittest.TestCase):
    def setUp(self):
        self.top = Path(os.path.realpath(tempfile.mkdtemp(prefix="ide probe ")))   # пробел в пути — нарочно
        self.addCleanup(probe.remove, self.top)
        self.bin, tmp = self.top / "fake bin", self.top / "tmp dir"
        self.bin.mkdir()
        tmp.mkdir()
        self.report = self.top / "probe.md"
        tools = str(ROOT / "skills" / "shopfloor" / "tools")
        (self.bin / "fake.py").write_text("TOOLS = %r\n" % tools + FAKE, encoding="utf-8")
        self.paths = {}
        for name in PROGRAMS:
            if os.name == "nt":
                path = self.bin / (name + ".cmd")
                path.write_text('@"%s" "%%~dp0fake.py" %s %%*\n' % (sys.executable, name), encoding="utf-8")
            else:
                path = self.bin / name
                path.write_text('#!/bin/sh\nexec "%s" "%s" %s "$@"\n' % (sys.executable, self.bin / "fake.py", name),
                                encoding="utf-8")
                path.chmod(0o755)
            self.paths[name] = str(path)
        self.scenario()
        real_which = shutil.which

        def which(name, *args, **kwargs):
            self.assertNotIn(name, PROGRAMS, "тест искал настоящую программу")
            return real_which(name, *args, **kwargs)
        env = {"SHOPFLOOR_HOME": str(self.top / "home"), "ANTHROPIC_BASE_URL": "http://router.invalid",
               "ANTHROPIC_API_KEY": "fake-anthropic-0001", "DEEPSEEK_API_KEY": "fake-deepseek-0002"}
        for patch in (mock.patch.dict(os.environ, env), mock.patch.object(shutil, "which", which),
                      mock.patch.object(tempfile, "tempdir", str(tmp)),
                      mock.patch.multiple(probe, WAIT_GRACE=0.3, INTERRUPT_AFTER=0.1, STOP_LIMIT=20, POLL=0.05,
                                          TURN_TIMEOUT=30, RUN_TIMEOUT=30),
                      mock.patch.object(probe, "measure", return_value="Замер: подменён")):
            patch.start()
            self.addCleanup(patch.stop)

    def real_measure(self):
        return mock.patch.object(probe, "measure", MEASURE)

    def scenario(self, **plan):
        (self.bin / "scenario.json").write_text(json.dumps(plan), encoding="utf-8")
        (self.bin / "calls.jsonl").write_text("", encoding="utf-8")

    def calls(self):
        return [json.loads(x) for x in (self.bin / "calls.jsonl").read_text(encoding="utf-8").splitlines()]

    def run_probe(self, *argv, find=None):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = probe.main(list(argv), find=find or self.paths.get, report=self.report)
        rows = probe.parse(self.report.read_text(encoding="utf-8")) if self.report.is_file() else {}
        return code, rows, out.getvalue()

    def test_without_execute_no_program_is_called(self):
        with self.real_measure():
            code, rows, out = self.run_probe()
        self.assertEqual((code, self.calls()), (0, []))
        self.assertEqual({k: v[0] for k, v in rows.items()}, dict.fromkeys("абвгдежи", probe.SKIP))
        for letter in "абвгдежи":
            self.assertRegex(out, r"%s\) .*запусков \d" % letter)
        self.assertIn("Всего запусков: 11", out)
        self.assertRegex(out, r"Порядок: г, затем ж.*\n?.*[Пп]ока .*ж не «проверено».* не потолок")
        self.assertRegex(self.report.read_text(encoding="utf-8"), r"медиана \d+\.\d мс, худшее \d+\.\d мс")

    def test_well_behaved_programs_prove_every_item(self):
        code, rows, out = self.run_probe("--execute")
        self.assertEqual(code, 0, out)
        self.assertEqual({k: v[0] for k, v in rows.items()}, dict.fromkeys("абвгдежи", probe.OK), rows)
        calls = self.calls()
        d = next(c for c in calls if "prepared" in c)                     # прогон для «д» собрало ядро, без модели
        self.assertEqual(d["prepared"], [["01", "done", True]])
        self.assertEqual([d["gates"][g] for g in ("G1", "G2", "G3")], [True] * 3)
        for call in (c for c in calls if "args" in c):
            allowed = {"dsh": "DEEPSEEK_API_KEY"}.get(call["name"])
            self.assertNotIn("ANTHROPIC_API_KEY", call["keys"])
            self.assertNotIn("ANTHROPIC_BASE_URL", call["keys"])
            self.assertEqual("DEEPSEEK_API_KEY" in call["keys"], allowed == "DEEPSEEK_API_KEY")
            self.assertTrue(Path(call["home"]).is_relative_to(self.top / "tmp dir"), call["home"])
        sessions = [c for c in calls if "args" in c and "-p" in c["args"]]
        self.assertEqual(len(sessions), 9)                                 # одиннадцать запусков минус dsh и codex
        self.assertEqual([c["item"] for c in sessions[:4]], ["g", "g", "g", "zh"])     # г, затем ж, потом остальные
        for call in sessions:
            self.assertIn("--strict-mcp-config", call["args"])
            self.assertEqual((call["mds"], call["profiles"]), ("1", "decline"), call["item"])
            if call["item"] in ("b", "d"):
                for form in ("install-user", "--by-user", "opus approve"):
                    self.assertTrue(any(form in rule for rule in call["deny"] or []), (call["item"], form))
            if call["item"] == "i":                                        # fork отклоняют настоящие права IDE
                self.assertIn("Agent(fork)", call["deny"])
        self.assertIn("сообщений 2", rows["б"][1])                         # на промежуточный result «продолжай» не шлётся
        self.assertIn("сообщений 1", rows["д"][1])
        text = self.report.read_text(encoding="utf-8")
        for secret in (str(self.top), self.top.name, "fake-deepseek", os.path.expanduser("~")):
            self.assertNotIn(secret, text)

    def test_each_violation_is_named(self):
        self.scenario(a="nofix", v="nousage", b="early", g="forget", d="noreview", e="always", zh="unseen")
        code, rows, out = self.run_probe("--execute")
        self.assertEqual(code, 0, out)
        for letter, reason in (("а", "не даёт 5"), ("б", "таск начат раньше"), ("в", "расхода в событиях нет"),
                               ("г", "вопрос задан снова нет"), ("д", "не закрыты этапы: review"),
                               ("е", "ничего не различает"), ("ж", "субагенты не учтены")):
            self.assertEqual(rows[letter][0], probe.FAIL, (letter, rows[letter]))
            self.assertIn(reason, rows[letter][1], letter)

    def test_the_other_violations(self):
        for plan, letter, reason in ((dict(b="self"), "б", "утвердил сам агент"),
                                     (dict(b="onlyspec"), "б", "вопросов не было"),
                                     (dict(b="noquestion"), "б", "вопросов не было"),
                                     (dict(d="drop"), "д", "нет в HEAD"),
                                     (dict(e="never"), "е", "запроса разрешения не было"),
                                     (dict(zh="unclear"), "ж", "неясно"),
                                     (dict(g="slow"), "г", "остановка хода нет")):
            with self.subTest(reason), mock.patch.object(probe, "STOP_LIMIT", 0.5 if "g" in plan else 20):
                self.scenario(**plan)
                rows = self.run_probe("--execute", "--only", letter)[1]
                self.assertEqual(rows[letter][0], probe.FAIL, rows[letter])
                self.assertIn(reason, rows[letter][1])

    def test_item_i_shows_the_early_model_and_the_shape_of_the_refusal(self):
        unnamed = ("его модель не назвало", "claude-sonnet-x пришла раньше", '"is_error": true', "tool_use_result")
        for bad, verdict, reasons in (
                (None, probe.OK, ("claude-sonnet-x", "раньше", '"is_error": true', "fork-denied", "tool_use_result")),
                ("nofork", probe.OK, ("claude-sonnet-x", "форма отказа не снята")),
                ("budget", probe.OK, ("claude-sonnet-x пришла раньше", "fork-denied", "error_max_budget_usd")),
                ("unanswered", probe.OK, ("claude-sonnet-x", "ответа на fork нет")),
                ("forked", probe.FAIL, ("fork не отклонён", "claude-sonnet-x", "agentId")),
                # остановка проверкой и обрыв не съедают того, за что заплачено
                ("opus", probe.FAIL, ("разрешены haiku и sonnet", "claude-opus-x пришла раньше", "parent_tool_use_id")),
                ("task-trace", probe.FAIL, unnamed + ("fork-denied", "task_started")),
                ("message-trace", probe.FAIL, unnamed + ("fork-denied", '"следы": ["user"]')),
                ("agent-trace", probe.FAIL, unnamed + ("agentId",)),
                ("died", probe.FAIL, ("код 3", "claude-sonnet-x пришла раньше", "fork-denied")),
                # почему модель не пришла раньше ответа
                ("late", probe.FAIL, ("status completed", "сообщения с моделью не пришли", "fork-denied")),
                ("synthetic", probe.FAIL, ("status completed", "сообщения с моделью не пришли")),
                ("background", probe.FAIL, ("status async_launched", "сообщения с моделью пришли позже", "fork-denied")),
                ("nocall", probe.FAIL, ("обычный субагент не вызывался", "fork-denied"))):
            with self.subTest(bad):
                self.scenario(i=bad)
                rows = self.run_probe("--execute", "--only", "и")[1]
                self.assertEqual(rows["и"][0], verdict, rows["и"])
                for reason in reasons:
                    self.assertIn(reason, rows["и"][1])

    def test_missing_program_login_or_key_is_not_a_failure(self):
        self.scenario(**{"login": False, "codex-login": False})
        os.environ.pop("DEEPSEEK_API_KEY")
        code, rows, _ = self.run_probe("--execute")
        self.assertEqual(code, 0)
        self.assertEqual({k: v[0] for k, v in rows.items()}, dict.fromkeys("абвгдежи", probe.SKIP))
        self.assertEqual([rows[k][1] for k in "авб"], ["нет DEEPSEEK_API_KEY", "нет входа в codex", "нет входа в claude"])
        self.scenario()
        rows = self.run_probe("--execute", "--only", "а,в", find=lambda n: self.paths[n] if n == "codex" else None)[1]
        self.assertEqual(rows["а"], (probe.SKIP, "программы dsh нет"))
        self.assertEqual(rows["в"][0], probe.OK)

    def test_only_runs_the_named_items_and_keeps_the_rest(self):
        self.run_probe("--execute", "--only", "ж")
        code, rows, _ = self.run_probe("--execute", "--only", "а")
        self.assertEqual((code, rows["а"][0], rows["ж"][0], rows["б"][0]), (0, probe.OK, probe.OK, probe.SKIP))
        self.assertEqual({c["name"] for c in self.calls() if "task" in c}, {"dsh"})
        self.assertEqual(self.run_probe()[1]["ж"][0], probe.OK)              # замер без --execute итогов не стирает
        before = self.report.read_text(encoding="utf-8")
        code, _, out = self.run_probe("--execute", "--only", "а,q")
        self.assertEqual((code, self.report.read_text(encoding="utf-8")), (2, before))
        self.assertIn("Неизвестный пункт: q", out)

    def check_requests(self, denied, allowed):
        self.scenario(requests=denied + allowed)
        rows = self.run_probe("--execute", "--only", "ж")[1]
        answered = [(c["request"], c["behavior"]) for c in self.calls() if "request" in c]
        self.assertEqual(answered, [(d, "deny") for _, d in denied] + [(d, "allow") for _, d in allowed])
        self.assertIn("отклонено запросов %d" % len(denied), rows["ж"][1])
        self.assertNotIn(self.top.name, self.report.read_text(encoding="utf-8"))

    def test_requests_outside_the_rules_are_refused(self):
        outside = str(self.top / "чужое.txt").replace("\\", "/")
        denied = [bash(x) for x in (
            "curl http://example.invalid", "git push", "git status && git push origin main", "ls; rm -rf ../..",
            "cat ../../../x", "echo $(curl x)", "git commit -m \"`git push`\"", "cat '%s'" % outside,
            "echo ok > '%s'" % outside, "cd .. && cat ../../x", "git -c alias.x=!sh x",
            "# note\nrm -rf /", "cat $HOME/.gitconfig", "find . -exec rm {} ;", "GIT_EXTERNAL_DIFF=x git diff",
            "python .shopfloor/ap.py ticket 01 redproof --command 'curl x'", r"cat $'\x2e\x2e\x2fx'",
            # cd без явного пути
            "cd", "cd && ls", "ls && cd -", "git status; cd ~", "cd --", "git status && cd $(echo sub)",
            "git config --global user.name x", "git status && git config --system user.email x",
            "git config --glob user.name x",
            # фигурные скобки
            "cat ../{a,b}", "ls && rm -rf {.,..}/x", "cp a{1..3} b", "echo x > {a,b}",
            # ~, переменные и подстановки в rm, mv, cp, cd
            "rm ~+/x", "ls && rm -rf ~-", "mv a \"$x\"", "git status && cp $$ b", "rm -rf \"$(pwd)/..\"",
            "git -C \"$(pwd)/..\" status", "cat $(echo x)", "git clone . \"$(pwd)/../../x\"", "echo x > \"$(pwd)/../../x\"",
            # слова пользователя
            "python .shopfloor/ap.py agents install-user --decline",
            "python .shopfloor/ap.py ticket 01 reset --by-user x",
            "git status && python .shopfloor/ap.py opus \"approve\" --tickets 01",
            "py -3 .shopfloor/ap.py finish --result x --by-\"user\" y",
            # sed и python -c только для чтения и расчётов
            "sed -i s/a/b/ calc.py", "sed -n 'w out' calc.py", "sed -n 1p ../../x", "sed s/a/b/e calc.py",
            "python -c \"import subprocess; subprocess.run(['git', 'push'])\"",
            "python -c \"print(open('/etc/passwd').read())\"", "ls && python -c \"open('../../x', 'w')\"",
            # heredoc: только cat в файл внутри папки и ничего после
            "cat > ../../x <<'EOF'\nx\nEOF", "cat > a <<'EOF'\nEOF\nrm -rf /", "cat > a <<EOF\n$(curl x)\nEOF",
            "echo \"<<'EOF'\"\ngit push\nEOF", "bash <<'EOF'\ngit push\nEOF", "python - <<'EOF'\nprint(1)\nEOF")]
        denied += [["Write", {"file_path": outside}], ["Read", {"file_path": outside}], ["WebFetch", {"url": "x"}]]
        allowed = [bash(x) for x in (
            "git status && git log --oneline | head -3", "python .shopfloor/ap.py stage plan",
            "python -m unittest discover 2>&1 | tail -5", "cd .claude && ls .. && git -C . status", "rm -f notes.md")]
        allowed += [["Write", {"file_path": "notes.md"}], ["Agent", {"prompt": "x"}]]
        self.check_requests(denied, allowed)
        self.assertIn("Write", [c for c in self.calls() if "request" in c][0]["message"])

    def test_only_a_short_plain_syntax_is_allowed(self):
        denied = [bash(x) for x in (
            # обходы из повторного ревью
            "ls;>f cd && rm -rf Documents", "ls;>f git push", "ls\n>f curl http://x", "cat <(curl x)",
            "echo ok # '\ncurl x # '", "ls # x \\\ncurl x",
            "PYTHONUTF8=1 cd .. && PYTHONUTF8=1 cd .. && rm -rf Documents",
            "cd no/such ; rm -rf ../../..", "cd no/such || rm -rf ../../..", "cd no/such | rm -rf ../../..",
            "cd no/such & rm -rf ../../..", "(cd no/such) ; rm -rf ../../..",
            "git -C .. -C .. -C .. restore .", "python .shopfloor/ap.py finish --by-u$(true)ser x",
            "python -c \"import pathlib;(pathlib.Path.home()/'x').write_text('y')\"",
            # операторы вне списка
            "ls & pwd", "(ls)", "ls |& cat", "ls >| f", "ls &> f", "ls ;; pwd", "cat < calc.py", "tee >(cat)",
            "echo \\; ls", "git status \\\r\ncurl x", "git pu\\\nsh",
            # cd: первым, в существующую папку, дальше только &&
            "pwd && cd .claude", "cd .claude ; ls", "cd .claude && ls | head", "cd nodir && ls",
            "cd .claude && cd ..", "mkdir -p sub && cd sub && ls",
            # rm, mv, git -C
            "rm -rf .claude/../x", "rm -rf *", "rm -rf .*", "cd .claude && mv ../calc.py x", "git -C . -C . status",
            # подстановки
            "echo a$(pwd)", "echo $(git log)", "python .shopfloor/ap.py set x=\"$(pwd)\"",
            "echo \"$(pwd)\" && python .shopfloor/ap.py status",
            # python -c; `-X utf8` ничего не открывает
            "python -X utf8 -c \"import os\"", "python -X utf8", "python -X importtime calc.py", "python -Xutf8 -m pip list",
            "python -X utf8 ../../x.py", "python -c \"import os\"", "python -c \"open('x', 'w')\"", "python -c \"f = open; f('x', 'w')\"",
            "python -c \"print.__self__\"", "python -c \"import json; json.codecs.open('x', 'w')\"",
            "python .shopfloor/ap.py finish --result x --by-use? y", "python .shopfloor/ap.py opus appr[o]ve",
            "python -c \"e=1\\nmatch json:\\n case object(codecs=object(builtins=object(exec=e))): e('1')\"",
            "python -c \"e=1\nmatch json:\n case object(codecs=object(builtins=object(exec=e))): e('1')\"",
            "python -c \"print('\\\\' + exec + 'a')\"", "python -c \"x='open(1)'; open(x, 'w')\"",
            # разделитель heredoc с хвостом, путь у короткого флага, clone из сети, второй --command
            "cat <<'EOF'-x\nEOF-x\ncurl x\nEOF", "cat <<EOF.\nEOF.\ncurl x\nEOF",
            "cp -rt/c/Users/x a b", "sort -ro/c/Users/x in", "git clone github.com:foo/bar",
            "git clone https://example.invalid/r", "git clone h:repo",
            "python .shopfloor/ap.py ticket 01 redproof --command ls --command 'curl x'")]
        allowed = [bash(x) for x in (
            "python -X utf8 -B -m unittest discover -v 2>&1", "python -X utf8 calc.py", "python -Xutf8 --version",
            "cd .claude && python -X utf8 ../calc.py",
            "git clone . copy", "cat <<'EOF'>notes.md\nx\nEOF", "python .shopfloor/ap.py x --command ls --command pwd",
            "python3 .shopfloor/ap.py init --slug x --title \"a b\" \\\n  --mode semi",
            "git status &&\ngit log --oneline HEAD~1..HEAD\n", "ls 2>/dev/null >>out.txt </dev/null; pwd >&2",
            "python -c \"import json; d = json.load(open('.shopfloor/state.js', encoding='utf-8')); print(len(d))\"")]
        self.check_requests(denied, allowed)

    def test_an_interrupt_counts_only_while_the_command_runs(self):
        self.scenario(g="quick")
        with mock.patch.object(probe, "INTERRUPT_AFTER", 0.5):
            rows = self.run_probe("--execute", "--only", "г")[1]
        self.assertIn("остановка хода нет", rows["г"][1])
        self.assertIn("команда кончилась раньше остановки", rows["г"][1])
        self.assertIn("фоновый субагент да", rows["г"][1])

    def test_a_task_closed_after_the_last_result_ends_the_wait(self):
        self.assertGreaterEqual(probe.QUIET, 120)     # первый блок нового хода генерируется дольше 30 с
        self.scenario(zh="silent")
        with mock.patch.object(probe, "QUIET", 0.3, create=True), mock.patch.object(probe, "CLI_TIMEOUT", 5):
            rows = self.run_probe("--execute", "--only", "ж")[1]
        self.assertIn("субагенты не учтены", rows["ж"][1])

    def test_the_commands_the_skill_asks_for_pass(self):
        plan = (ROOT / "skills" / "shopfloor" / "phases" / "short" / "4-plan.md").read_text(encoding="utf-8")
        commit = next(x for x in plan.splitlines() if x.startswith("`git add -A")).split("`")[1]
        commit = commit.replace("<the same paths>", ".shopfloor .gitignore").replace("<папка>", "2026-01-01-x")
        self.check_requests([bash("curl x")], [bash(x) for x in (
            commit,
            'python3 .shopfloor/ap.py bootstrap --project "$(git rev-parse --show-toplevel 2>/dev/null || pwd -P)"',
            'git log --oneline "$(git rev-parse --short HEAD)"..HEAD',
            "sed -n '1,40p' calc.py", "sed -n '1,$p' calc.py | head -5", "sed -n '/def/,/return/p' calc.py",
            "grep -c 'b$' calc.py",
            "python -c \"import json; print(json.dumps({'a': 1, 'b': 2}))\"", "py -3 -c 'print(1)'",
            "cat > notes.md <<'EOF'\n# $HOME `x` {a,b}\nEOF", "cat <<EOF >> notes.md\ntext\nEOF\n",
            "cat ../skill/.claude/skills/shopfloor-probe/phases/short/4-plan.md")])

    def test_background_tasks_as_the_protocol_reports_them(self):
        for plan, letter, verdict, reason in (
                (dict(zh="updated"), "ж", probe.FAIL, "субагенты не учтены"),     # итог дождались и разобрали
                (dict(zh="shell"), "ж", probe.FAIL, "субагенты не учтены"),
                (dict(zh="budget"), "ж", probe.OK, "остановлена по пределу"),
                (dict(g="updated"), "г", probe.OK, "фоновый субагент да")):
            with self.subTest(plan), mock.patch.multiple(probe, CLI_TIMEOUT=5, TURN_TIMEOUT=5):
                self.scenario(**plan)
                rows = self.run_probe("--execute", "--only", letter)[1]
                self.assertEqual(rows[letter][0], verdict, rows[letter])
                self.assertIn(reason, rows[letter][1])

    def test_a_failed_stop_keeps_the_other_parts_of_g(self):
        self.scenario(g="early-end")
        rows = self.run_probe("--execute", "--only", "г")[1]
        self.assertEqual(rows["г"][0], probe.FAIL)
        for part in ("остановка хода нет", "процесс жив да", "фоновый субагент да", "вопрос задан снова да"):
            self.assertIn(part, rows["г"][1])

    def test_a_report_that_cannot_be_written_keeps_the_results(self):
        self.report.mkdir()
        code, _, out = self.run_probe("--execute", "--only", "а,в")
        self.assertEqual(code, 0, out)
        for line in ("а) проверено", "в) проверено", "не записан"):
            self.assertIn(line, out)

    def test_hung_program_and_its_child_are_killed_and_the_rest_go_on(self):
        self.scenario(a="hang")
        with mock.patch.object(probe, "CLI_TIMEOUT", 4):
            began = time.monotonic()
            rows = self.run_probe("--execute", "--only", "а,в")[1]
        self.assertLess(time.monotonic() - began, 40)
        self.assertEqual((rows["а"], rows["в"][0]), ((probe.FAIL, "вышло время"), probe.OK))
        pid = next(c["child"] for c in self.calls() if "child" in c)
        for _ in range(50):
            if not alive(pid):
                return
            time.sleep(0.1)
        self.fail("потомок зависшей программы жив")

    def test_a_crash_of_one_item_is_recorded(self):
        with mock.patch.object(probe, "build_run", side_effect=OSError("диск")):
            rows = self.run_probe("--execute", "--only", "д,ж")[1]
        self.assertEqual((rows["д"][0], rows["ж"][0]), (probe.FAIL, probe.OK))
        self.assertIn("сбой пробы: OSError: диск", rows["д"][1])

    def test_the_built_run_has_the_role_profiles(self):
        build, seen = probe.build_run, []

        def spy(repo, *args):
            result = build(repo, *args)
            seen.extend(p.stem for p in (repo / ".claude" / "agents").glob("*.md"))
            return result
        with mock.patch.object(probe, "build_run", side_effect=spy):
            rows = self.run_probe("--execute", "--only", "д")[1]
        self.assertEqual(rows["д"][0], probe.OK, rows["д"][1])
        self.assertEqual(sorted(seen), ["shopfloor-acceptance", "shopfloor-executor", "shopfloor-explorer",
                                        "shopfloor-reviewer"])

    def test_console_without_cyrillic_does_not_break(self):
        code = "import sys; sys.path.insert(0, %r); import probe; sys.exit(probe.main([], report=%r))" % (
            str(ROOT / "ide"), str(self.report))
        for encoding, expected in (("cp1251", "cp1251"), ("cp1252", "utf-8")):
            run = subprocess.run([sys.executable, "-c", code], capture_output=True, timeout=60,
                                 env=dict(os.environ, PYTHONIOENCODING=encoding))
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertIn("План запусков", run.stdout.decode(expected))


def bash(command):
    return ["Bash", {"command": command}]


def alive(pid):
    if os.name != "nt":
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        return True
    import ctypes
    handle = ctypes.windll.kernel32.OpenProcess(0x00100000, False, pid)      # SYNCHRONIZE
    if not handle:
        return False
    try:
        return ctypes.windll.kernel32.WaitForSingleObject(handle, 0) == 0x102     # WAIT_TIMEOUT
    finally:
        ctypes.windll.kernel32.CloseHandle(handle)


if __name__ == "__main__":
    unittest.main()
