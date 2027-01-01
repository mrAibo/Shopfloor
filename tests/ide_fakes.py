"""Поддельные программы и отдельный «дом» для тестов IDE: настоящие claude, codex и dsh не ищутся и не запускаются."""
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path
from unittest import mock

PROGRAMS = ("claude", "codex", "dsh")


def isolate(case):
    """Своя временная папка, свои HOME, git и SHOPFLOOR_HOME, в PATH только поддельные программы и git → папка."""
    real_which = shutil.which
    git = os.path.dirname(real_which("git"))
    top = Path(os.path.realpath(tempfile.mkdtemp(prefix="ide test ")))       # пробел в пути — нарочно
    case.addCleanup(shutil.rmtree, top, True)
    for name in ("bin", "home", "tmp"):
        (top / name).mkdir()

    def which(name, *args, **kwargs):
        found = real_which(name, *args, **kwargs)
        if Path(name).stem.lower() in PROGRAMS and found:
            case.assertTrue(Path(os.path.realpath(found)).is_relative_to(top), "тест нашёл настоящую программу")
        return found
    env = mock.patch.dict(os.environ, {
        "HOME": str(top / "home"), "USERPROFILE": str(top / "home"), "SHOPFLOOR_HOME": str(top / "shopfloor"),
        "GIT_CONFIG_GLOBAL": str(top / "home" / ".gitconfig"), "PATH": str(top / "bin") + os.pathsep + git})
    env.start()
    case.addCleanup(env.stop)                                 # вернёт и всё, что убрано ниже и в самом тесте
    for name in list(os.environ):
        if (name.upper().startswith(("ANTHROPIC_", "OPENAI_", "DEEPSEEK_", "CLAUDE_CODE_", "CLAUDECODE"))
                or name.upper().endswith(("_KEY", "_TOKEN", "_SECRET", "_URL", "_PROXY"))):
            del os.environ[name]
    for patch in (mock.patch.object(shutil, "which", which), mock.patch.object(tempfile, "tempdir", str(top / "tmp"))):
        patch.start()
        case.addCleanup(patch.stop)
    return top


def no_review(case):
    """Окно без ревью, приёмки и сдачи: тесты посадки и страницы кончаются последним таском; всё это — в test_ide_review."""
    import review
    for name, value in (("point", lambda e: None), ("land_run", lambda e: False), ("due", lambda e, state: False), ("EXTRA", 0)):
        patch = mock.patch.object(review, name, value)
        patch.start()
        case.addCleanup(patch.stop)


def install(folder, name, script):
    """Обёртка `name` рядом со сценарием `script`, запускающая его этим же Python → путь."""
    if os.name == "nt":
        path = folder / (name + ".cmd")
        path.write_text('@"%s" "%%~dp0%s" %%*\n' % (sys.executable, script.name), encoding="utf-8")
    else:
        path = folder / name
        path.write_text('#!/bin/sh\nexec "%s" "%s" "$@"\n' % (sys.executable, script), encoding="utf-8")
        path.chmod(0o755)
    return str(path)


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


def dies(pid):
    for _ in range(50):
        if not alive(pid):
            return True
        time.sleep(0.1)
    return False


FAKE_CLAUDE = r'''
import json, os, re, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLAN = json.loads((HERE / "scenario.json").read_text(encoding="utf-8"))
args = sys.argv[1:]
SESSION = "fake-session-1"


def log(**row):
    for _ in range(400):                                  # две подделки сразу затирали строки друг друга: Windows дописывает не атомарно
        try:
            os.mkdir(HERE / "calls.lock")
            break
        except OSError:
            time.sleep(0.005)
    try:
        with open(HERE / "calls.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")
    finally:
        try:
            os.rmdir(HERE / "calls.lock")                 # осталась от убитой подделки — уберёт следующая
        except OSError:
            pass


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


log(args=args, cwd=os.getcwd(), mds=os.environ.get("CLAUDE_CODE_DISABLE_CLAUDE_MDS"),
    advisor=os.environ.get("CLAUDE_CODE_DISABLE_ADVISOR_TOOL"), bytecode=os.environ.get("PYTHONDONTWRITEBYTECODE"),
    bash=[os.environ.get("BASH_DEFAULT_TIMEOUT_MS"), os.environ.get("BASH_MAX_TIMEOUT_MS")],
    env=sorted(k.upper() for k in os.environ
               if k.upper().endswith(("_KEY", "_TOKEN", "_URL", "_SECRET", "SHOPFLOOR_HOME"))
               or k.upper().startswith(("ANTHROPIC_", "CLAUDE_CODE_", "CLAUDECODE"))))
if args == ["--version"]:
    print(PLAN.get("version", "2.1.330 (Claude Code)"))
    sys.exit(0)
if args == ["auth", "status"]:
    out = PLAN.get("auth", {"loggedIn": True, "authMethod": "api_key", "email": "someone@example.invalid"})   # вход по ключу
    print(out if isinstance(out, str) else json.dumps(out))
    sys.exit(0)

settings, hook = {}, None
if option("--settings"):
    settings = json.loads(Path(option("--settings")).read_text(encoding="utf-8"))
    hook = settings["hooks"]["PreToolUse"][0]["hooks"][0]
    log(settings=settings, scene=json.loads(Path(hook["args"][-1]).read_text(encoding="utf-8")),
        folder=str(Path(option("--settings")).parent))
message = receive()
emit(type="control_response", response={"subtype": "success", "request_id": message["request_id"]})
message = receive()
prompt = message["message"]["content"]
log(prompt=prompt)
emit(type="system", subtype="init", session_id=SESSION, model=PLAN.get("init_model", option("--model")))
steps = PLAN.get("steps", [{"result": {}}])
ticket = re.match(r"Таск (\w+)\.", prompt)
if ticket and ticket[1] in PLAN.get("tickets", {}):        # сценарии таска по порядку его запусков; дальше — последний
    queue = PLAN["tickets"][ticket[1]]
    rows = [json.loads(x) for x in (HERE / "calls.jsonl").read_text(encoding="utf-8").splitlines()]
    turn = sum(r.get("prompt", "").startswith("Таск %s." % ticket[1]) for r in rows) - 1
    steps = queue[min(turn, len(queue) - 1)]
asked = 0
for step in steps:
    (kind, value), = step.items()
    if kind == "write":
        path = Path(value[0])
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(value[1].encode("utf-8"))
    elif kind == "append":
        with open(value[0], "a", encoding="utf-8", newline="\n") as f:
            f.write(value[1])
    elif kind == "chmod":
        for path in value:
            os.chmod(path, 0o755)
    elif kind == "remove":
        os.unlink(value)
    elif kind == "git":
        subprocess.run(["git", *value], check=True, capture_output=True)
    elif kind == "ask":
        asked += 1
        rid = "r%d" % asked
        emit(type="control_request", request_id=rid,
             request={"subtype": "can_use_tool", "tool_name": value[0], "input": value[1]})
        while True:
            message = receive()
            if message["type"] == "control_response" and message["response"]["request_id"] == rid:
                break
        log(asked=value[0], input=value[1], reply=message["response"]["response"])
    elif kind == "hook":                                  # как Claude Code: PreToolUse до вызова инструмента
        event = {"hook_event_name": "PreToolUse", "tool_name": value[0], "tool_input": value[1], "cwd": os.getcwd()}
        done = subprocess.run([hook["command"], *hook["args"]], input=json.dumps(event).encode(), capture_output=True)
        verdict = json.loads(done.stdout)["hookSpecificOutput"]["permissionDecision"] if done.stdout.strip() else None
        log(hook=value[1], verdict=verdict, code=done.returncode)
    elif kind == "say":
        emit(type="assistant", message={"id": "m-say", "content": [{"type": "text", "text": value}]})
    elif kind == "assistant":
        emit(type="assistant", message=value)
    elif kind == "child":
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        log(child=child.pid)
    elif kind == "system":
        emit(type="system", **value)
    elif kind == "rate":                                   # лимит подписки, как шлёт Claude Code
        emit(type="rate_limit_event", rate_limit_info=value, uuid="u1", session_id=SESSION)
    elif kind == "sleep":
        time.sleep(value)
    elif kind == "deaf":                                  # не слушает и остановку
        time.sleep(60)
    elif kind == "interrupt":
        while True:
            message = receive()
            if message.get("request", {}).get("subtype") == "interrupt":
                break
        log(interrupted=True)
        emit(type="control_response", response={"subtype": "success", "request_id": message["request_id"]})
        emit(type="result", **dict({"subtype": "error_during_execution", "is_error": True, "session_id": SESSION}, **value))
    elif kind == "result":
        event = {"subtype": "success", "is_error": False, "session_id": SESSION, "total_cost_usd": 0.5,
                 "result": "STATUS: DONE\nFILES: a.py", "usage": {"input_tokens": 3, "output_tokens": 4,
                                                                    "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0}}
        event.update(value)
        emit(type="result", **{k: v for k, v in event.items() if v is not None})
    elif kind == "exit":
        sys.stderr.write("fake failure sk-abcdefgh12345678\n")
        sys.exit(value)
while True:
    receive()
'''


class FakeClaude:
    def __init__(self, folder):
        script = folder / "fake_claude.py"
        script.write_text(FAKE_CLAUDE, encoding="utf-8")
        self.folder, self.path = folder, install(folder, "claude", script)
        self.scenario()

    def scenario(self, **plan):
        (self.folder / "scenario.json").write_text(json.dumps(plan), encoding="utf-8")
        (self.folder / "calls.jsonl").write_text("", encoding="utf-8")

    def calls(self, key=None):
        rows = [json.loads(x) for x in (self.folder / "calls.jsonl").read_text(encoding="utf-8").splitlines()]
        return rows if key is None else [r for r in rows if key in r]

    def sessions(self):
        return [r for r in self.calls("args") if "-p" in r["args"]]

    def find(self, name):
        return self.path if name == "claude" else None


FAKE_DSH = r'''
import hashlib, json, os, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLAN = json.loads((HERE / "dsh_scenario.json").read_text(encoding="utf-8"))
args = sys.argv[1:]


def log(**row):
    for _ in range(400):                                  # как у поддельного claude: дописывают несколько процессов
        try:
            os.mkdir(HERE / "dsh_calls.lock")
            break
        except OSError:
            time.sleep(0.005)
    try:
        with open(HERE / "dsh_calls.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")
    finally:
        try:
            os.rmdir(HERE / "dsh_calls.lock")
        except OSError:
            pass


def put(stream, text):
    stream.buffer.write(text.encode("utf-8"))
    stream.flush()


def emit(**event):
    put(sys.stdout, json.dumps(event, ensure_ascii=False) + "\n")


# в журнал — только имена переменных, значений нет
log(args=args, pid=os.getpid(), cwd=os.getcwd(), bytecode=os.environ.get("PYTHONDONTWRITEBYTECODE"),
    ci=os.environ.get("CI"),
    env=sorted(k.upper() for k in os.environ
               if k.upper().endswith(("_KEY", "_TOKEN", "_URL", "_SECRET", "SHOPFLOOR_HOME"))
               or k.upper().startswith(("ANTHROPIC_", "OPENAI_", "DEEPSEEK_", "CLAUDE_CODE_", "CLAUDECODE"))))
if args == ["--version"]:
    if PLAN.get("version_exit"):
        put(sys.stderr, "version failed\n")
        sys.exit(PLAN["version_exit"])
    print(PLAN.get("version", "dsh 0.2.2-rc.1"))
    sys.exit(0)

for number in range(PLAN.get("early_lines", 0)):          # вывод раньше, чем прочитан вход: синхронная запись зависла бы
    emit(type="status", phase="log", note="x" * 1000, n=number)
data = sys.stdin.buffer.read()
prompt = data.decode("utf-8")
log(prompt=prompt if len(prompt) <= 2000 else None, prompt_len=len(prompt), prompt_sha=hashlib.sha256(data).hexdigest())
steps = PLAN.get("steps", [{"step_end": {"inputTokens": 3, "outputTokens": 4}},
                           {"say": "STATUS: DONE\nFILES: a.py"}, {"final": "completed"}])
said = ""
for step in steps:
    (kind, value), = step.items()
    if kind == "write":
        path = Path(value[0])
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(value[1].encode("utf-8"))
    elif kind == "remove":
        os.unlink(value)
    elif kind == "step_end":                              # value — расход или None: события без `usage`
        emit(**dict({"type": "status", "phase": "step_end"}, **({"usage": value} if value is not None else {})))
    elif kind == "say":                                   # сообщение модели; последнее повторит `final`
        said = value
        emit(type="text", text=value)
    elif kind == "final":                                 # как у DSH: в `text` — ответ целиком
        emit(type="final", reason={"kind": value} if value else {}, text=said)
    elif kind == "event":
        emit(**value)
    elif kind == "raw":
        put(sys.stdout, value + "\n")
    elif kind == "stderr":
        put(sys.stderr, value + "\n")
    elif kind == "leak":                                  # печатает «ключ» и в поток событий, и в stderr
        emit(type="message", message={"content": [{"type": "text", "text": "key is " + value}]})
        put(sys.stderr, "auth failed for " + value + "\n")
    elif kind == "child":
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        log(child=child.pid)
    elif kind == "close_out":                             # вывод закрыт, а сама программа жива
        sys.stdout.close()
        os.close(1)
    elif kind == "sleep":
        time.sleep(value)
    elif kind == "deaf":
        time.sleep(60)
    elif kind == "exit":
        sys.exit(value)
'''


class FakeDsh:
    """Поддельный `dsh`: сценарий — `steps` в JSON, в журнале вызовов только имена переменных окружения."""

    def __init__(self, folder):
        script = folder / "fake_dsh.py"
        script.write_text(FAKE_DSH, encoding="utf-8")
        self.folder, self.path = folder, install(folder, "dsh", script)
        self.scenario()

    def scenario(self, **plan):
        (self.folder / "dsh_scenario.json").write_text(json.dumps(plan), encoding="utf-8")
        (self.folder / "dsh_calls.jsonl").write_text("", encoding="utf-8")

    def calls(self, key=None):
        rows = [json.loads(x) for x in (self.folder / "dsh_calls.jsonl").read_text(encoding="utf-8").splitlines()]
        return rows if key is None else [r for r in rows if key in r]

    def sessions(self):
        return [r for r in self.calls("args") if "headless" in r["args"]]

    def find(self, name):
        return self.path if name == "dsh" else None


FAKES = {"claude": FakeClaude, "dsh": FakeDsh}      # новый адаптер в реестре обязан добавить сюда свою подделку
