#!/usr/bin/env python3
"""Optional Claude Code PreToolUse guard for Shopfloor strict subagent routes.

Install with a project-local hook matching Agent|Task. Claude's SubagentStart
hook cannot block a launch; this runs BEFORE tool execution instead.
"""
import fnmatch
import hashlib
import json
import os
import posixpath
from pathlib import Path
import re
import shlex
import sys

import gate_sign
import state_io
from model_router import is_allowed_subagent_model, is_opus_model


def opus_approved(state, name):
    """True when the user's signed opusApproval covers agent `name`, else False.

    Covers an executor whose every route belongs to an approved ticket, the run's opus
    reviewer (role `reviewer`) or opus repair executor (role `repair`). The signature is
    checked with gate_sign.verify and is bound to this run (slug|startedAt), so an approval
    copied from another run fails; a run without a key never has a valid approval. A name taken
    from `opusAgents` additionally needs a valid `agentsSig`; the ticket route does not.
    """
    approval = state.get("opusApproval")
    if not isinstance(approval, dict):
        return False
    tickets, roles = approval.get("tickets"), approval.get("roles")
    if not isinstance(tickets, list) or not isinstance(roles, list):
        return False
    run = gate_sign._run_id(state)
    if not gate_sign.verify({"tickets": tickets, "roles": roles, "run": run}, approval.get("sig")):
        return False
    agents = state.get("opusAgents")  # the role must also fit the agent kind
    if isinstance(agents, dict) and any(
            role in roles and agents.get(role) == name and name.startswith(tuple(p + kind for p in state_io.PREFIXES))
            for role, kind in (("reviewer", "reviewer-"), ("repair", "executor-"))
    ) and gate_sign.verify({"opusAgents": agents, "run": run}, approval.get("agentsSig")):
        return True
    if not name.startswith(tuple(p + "executor-" for p in state_io.PREFIXES)):
        return False
    # Every ticket that routes to this profile must be approved, not just one of them:
    # the later route match could otherwise settle on an unapproved sibling.
    ids = [t.get("id") for t in state.get("tickets", []) if isinstance(t, dict)
           and isinstance(t.get("routing"), dict) and t["routing"].get("agentType") == name]
    return bool(ids) and all(i in tickets for i in ids)


def read_state(root):
    path = Path(root) / state_io.FOLDER / "state.js"
    try:
        return state_io.read_state_file(path)
    except state_io.StateError:
        return None


def parse_frontmatter(path):
    try:
        value = path.read_text(encoding="utf-8")
    except OSError:
        return {}
    if not value.startswith("---\n"):
        return {}
    header = value.split("\n---", 1)[0]
    fields = {}
    for line in header.splitlines()[1:]:
        if ": " in line:
            key, val = line.split(": ", 1)
            fields[key] = val
    return fields


WRITE_TOOLS = ("Write", "Edit", "MultiEdit", "NotebookEdit")


def is_protected(target, root):
    """Run files an executor must not rewrite: state, attestations, capabilities, Claude config."""
    real_root = os.path.normcase(os.path.realpath(root))
    path = os.path.normcase(os.path.realpath(os.path.join(root, target)))
    if os.path.commonpath((path, real_root)) != real_root:
        return False
    # casefold: .Shopfloor and .SHOPFLOOR are the same folder on macOS and Windows
    parts = path[len(real_root):].strip("\\/").replace("\\", "/").casefold().split("/")
    if parts[0] in state_io.FOLDERS:
        # top-level .py files are the verifiers themselves (ap, guard, gate_sign, ...)
        return len(parts) == 2 and (parts[1] in (
            "state.js", "attestations.jsonl", "model-capabilities.json")
            or parts[1].endswith(".py"))
    if parts[0] == ".claude" and len(parts) > 1:
        return (parts[1] == "agents" and len(parts) > 2) or (
            len(parts) == 2 and fnmatch.fnmatch(parts[1], "settings*.json"))
    return False


def forged_run(state, root):
    """Reason to deny when state.js disagrees with the signed record outside the project, else None.

    Checked before any "no active strict run" shortcut: a forged `strictRouting: false`
    or `finishedAt` is exactly how a downgrade would look.
    """
    if gate_sign.run_status(state, root) != "forged":
        return None
    if gate_sign.load_key() is None:
        return gate_sign.MISSING_KEY_MESSAGE
    return "Run signature marker missing or invalid"


def write_decision(payload, root):
    args = payload.get("tool_input")
    target = args.get("file_path") or args.get("notebook_path") if isinstance(args, dict) else None
    if not isinstance(target, str) or not target:
        return True, "No file target"
    # A subagent gets the same fence as its Bash (manifest, tickets, ~/.shopfloor); the main session
    # keeps the short list: it edits manifest.md itself.
    subagent = bool(payload.get("agent_id") or payload.get("agent_type"))
    try:
        protected = (subagent and _is_protected_word(target)) or is_protected(target, root)
    except ValueError:  # other drive on Windows: certainly outside the project
        return True, "Outside project"
    if not protected:
        return True, "Not a protected file"
    if not (Path(root) / state_io.FOLDER / "state.js").exists():
        return True, "No Shopfloor run"
    state = read_state(root)
    if state is None:
        return False, "Existing Shopfloor state is unreadable or malformed"
    forged = forged_run(state, root)
    if forged:
        return False, forged
    if state.get("strictRouting") and not state.get("finishedAt"):
        return False, "Shopfloor run files are protected in strict runs"
    return True, "No active strict run"


GIT_OPTS_WITH_VALUE = ("-C", "-c", "--git-dir", "--work-tree", "--namespace")


def split_unquoted(command):
    """Split on ; & | and newlines that sit outside '...' and "..." (a backslash escapes)."""
    parts, buf, quote, i = [], [], None, 0
    while i < len(command):
        c = command[i]
        if c == "\\" and quote != "'" and i + 1 < len(command):
            buf.append(command[i:i + 2])
            i += 2
            continue
        if quote:
            quote = None if c == quote else quote
        elif c == "#" and (not buf or buf[-1] in (" ", "\t")):  # an escaped "\ " is a 2-char entry
            i = command.find("\n", i)  # comment: no quote opens inside it
            i = len(command) if i < 0 else i
            continue
        elif c in "'\"":
            quote = c
        elif c in ";&|\n":
            parts.append("".join(buf))
            buf = []
            i += 1
            continue
        buf.append(c)
        i += 1
    return parts + ["".join(buf)]


GIT_NAMES = ("git", "git.exe")
SHELL_NAMES = ("bash", "sh", "zsh", "dash")
SHELL_MAX_DEPTH = 3  # bash -c wrappers unwrapped before the innermost command is checked
WHOLE_TREE = (".", "./")


def command_name(word):
    """Name of a program word: `/usr/bin/git`, `C:/x/Git.EXE` -> `git`, `git.exe`."""
    return re.split(r"[\\/]", word)[-1].lower()


def git_denial(args):
    """Reason to deny one git invocation (args after the `git` word), else None."""
    rest = args
    while rest and rest[0].startswith("-"):
        rest = rest[2:] if rest[0] in GIT_OPTS_WITH_VALUE else rest[1:]
    sub = rest[0] if rest else ""
    if (sub in ("stash", "reset")
            or (sub == "checkout" and ("--" in rest or any(a in WHOLE_TREE for a in rest)))
            or (sub == "restore" and any(a in WHOLE_TREE for a in rest))):
        return "git %s is forbidden for Shopfloor subagents (shared worktree index)" % sub
    # -f / --force in any short cluster (-fd, -df, -xdf); -n and --dry-run stay allowed
    if sub == "clean" and any(a == "--force" or (a.startswith("-") and not a.startswith("--")
                                                 and "f" in a) for a in rest[1:]):
        return "git clean --force is forbidden for Shopfloor subagents (deletes untracked work)"
    return None


def shell_command(args):
    """The string after `-c` in `bash [-flags] -c "<string>"`, or None when no -c is given."""
    j = 0
    while j < len(args) and args[j].startswith("-") and not args[j].startswith("--"):
        if args[j] in ("-o", "+o"):  # option with a value
            j += 2
            continue
        if "c" in args[j][1:]:
            return args[j + 1] if j + 1 < len(args) else ""
        j += 1
    return None


# Run files and the key store are off limits to a subagent's shell on any OS: no write, delete,
# copy or move may name them, and `cd` may not enter them.
WRITE_VERBS = frozenset((
    "cp", "mv", "rm", "rmdir", "ln", "tee", "touch", "mkdir", "install", "dd", "truncate", "shred",
    "chmod", "chown", "rsync", "unlink", "patch", "del", "erase", "copy", "move", "ren", "rename",
    "xcopy", "robocopy", "rd", "md", "remove-item", "copy-item", "move-item", "set-content",
    "add-content", "out-file", "new-item", "rename-item", "set-itemproperty",
    # PowerShell aliases of the cmdlets above
    "ri", "mi", "cpi", "ni", "sc", "ac", "rni", "sp"))
# git subcommands that write the worktree or index: a protected path among their arguments is a write
GIT_WRITE_SUBS = frozenset(("rm", "mv", "restore", "checkout", "clean"))
CD_VERBS = frozenset(("cd", "chdir", "pushd", "set-location", "sl"))
# Wrappers that run the next command; the value is their options that take a value.
WRAPPERS = {"sudo": ("-u", "-g", "-h", "-p", "-C", "-r", "-t", "-U", "-D"), "doas": ("-u", "-C"),
            "env": ("-u", "-C", "-S"), "command": (), "nohup": (), "time": (), "exec": (),
            "nice": ("-n",), "xargs": ("-n", "-I", "-P", "-L", "-s", "-d", "-E", "-a"),
            "timeout": ("-s", "-k", "--signal", "--kill-after"), "stdbuf": ("-i", "-o", "-e"),
            "busybox": ()}
# Wrappers that take that many plain words (timeout DURATION) before the command
WRAPPER_POSITIONAL = {"timeout": 1}
# Words after which a new command starts (shell keywords and block openers); `if`/`while`... also
# take a command as their condition.
KEYWORDS = frozenset(("then", "do", "else", "elif", "if", "while", "until", "!", "{", "(", "&", "&&", "||", "|"))
EXEC_OPTS = ("-exec", "-execdir", "-ok", "-okdir")
VAR_ASSIGN = re.compile(r"[A-Za-z_]\w*=.*")
CMD_C_RE = re.compile(r"(?:^|[\s\"'/\\])cmd(?:\.exe)?[\"']?\s+(?:/\S+\s+)*?/{1,2}[ck]\s+(.*)$", re.I | re.S)
PS_C_RE = re.compile(r"(?:^|[\s\"'/\\])(?:powershell|pwsh)(?:\.exe)?[\"']?\s+(?:\S+\s+)*?-c(?:ommand)?\s+(.*)$",
                     re.I | re.S)
DENY_WRITE = "writes to or cd into .shopfloor/, .autopilot/ (in the project or in the home folder) and .claude/agents/ are forbidden for Shopfloor subagents"


def _is_protected_word(word):
    """True when the word, as a path, is or lies inside .shopfloor or the older .autopilot, or is .claude/agents.

    Normalized first: backslashes, `//`, `./`, trailing dots, quotes, case; `a/..` counts as `a`
    (checked with and without collapsing `..`). `--opt=PATH`, `-Opt:PATH` and `-tPATH` are looked
    at by their value too.
    """
    candidates = [word]
    if "=" in word:
        candidates.append(word.split("=", 1)[1])
    if word.startswith("-"):
        if ":" in word:
            candidates.append(word.split(":", 1)[1])
        if not word.startswith("--") and len(word) > 2:
            candidates.append(word[2:])
    for value in candidates:
        # a trailing `)` `}` `;` closes a subshell or block: `(rm -rf .shopfloor)`
        path = re.sub(r"/{2,}", "/", value.replace(chr(92), "/").strip("\"'").rstrip(");}").strip("\"'").casefold())
        for spelling in (path, posixpath.normpath(path)):
            parts = [p.rstrip(". ") for p in spelling.split("/")]
            if any(f in parts for f in state_io.FOLDERS) or re.search("(?:shopfloor|autopilot)_home", spelling) or any(
                    a == ".claude" and b == "agents" for a, b in zip(parts, parts[1:])):
                return True
    return False


def redirect_targets(part):
    """Words that follow a `>` / `>>` outside quotes (a `>` inside a quoted string is text).

    A quote opens only at the start of a word, so an apostrophe inside one (`don't`) and an
    escaped quote do not swallow the rest; a missed quote can only cause a refusal, never a pass.
    """
    targets, quote, i = [], None, 0
    while i < len(part):
        c = part[i]
        if c == chr(92) and quote != "'":
            i += 2
            continue
        if quote:
            quote = None if c == quote else quote
        elif c in "'\"" and (i == 0 or part[i - 1] in " \t=;&|(<>"):
            quote = c
        elif c == ">":
            j = i + 1
            while j < len(part) and part[j] in "> \t":
                j += 1
            end = j
            while end < len(part) and part[end] not in " \t;&|<>":
                end += 1
            targets.append(part[j:end])
            i = end
            continue
        i += 1
    return targets


def command_positions(words):
    """Indexes of the words that are command names: the first one and every one after a keyword or
    opener (`then do else if ! { (`, `;`-ended word, `find -exec`), skipping VAR=val and the
    wrappers (sudo, env, nohup, xargs ...) with their options and option values."""
    found, expect, wrapper, i, plain = [], True, None, 0, 0
    while i < len(words):
        word = words[i]
        bare = word.lstrip("({") if len(word) > 1 else word
        if wrapper:
            if bare.startswith("-"):
                i += 2 if bare in WRAPPERS[wrapper] else 1
                continue
            if plain and not VAR_ASSIGN.fullmatch(bare):
                plain -= 1
                i += 1
                continue
            if not VAR_ASSIGN.fullmatch(bare):
                wrapper, expect = None, True
        if expect:
            if bare == "" or bare in KEYWORDS or VAR_ASSIGN.fullmatch(bare):
                i += 1
                continue
            found.append(i)
            expect = False
            name = command_name(bare).removesuffix(".exe")
            wrapper = name if name in WRAPPERS else None
            plain = WRAPPER_POSITIONAL.get(name, 0)
        elif word in KEYWORDS or word in EXEC_OPTS or word.startswith(("{", "(")) or word.endswith(";"):
            expect = True
        i += 1
    return found


def mask_quotes(part):
    """`part` with the blanks inside quoted strings and heredoc bodies made opaque (NUL).

    The raw word pass splits on whitespace and would read `then copy .shopfloor/x` inside a commit
    message as a command. `$(...)` inside double quotes is not parsed (known,
    accepted limitation: `bash_gate` does not resolve substitutions). An unclosed quote
    masks nothing, so the unpaired-quote forms keep being refused.
    """
    out, stack, i, n = [], ["u"], 0, len(part)
    while i < n:
        c, mode, two = part[i], stack[-1], part[i:i + 2]
        if c == "\\" and mode != "s" and i + 1 < n:
            out.append(c + ("\x00" if mode == "d" and part[i + 1].isspace() else part[i + 1]))
            i += 2
            continue
        if mode == "s":
            if c == "'":
                stack.pop()
        elif mode == "d" and c == '"':
            stack.pop()
        elif two == "$(" and mode != "s":
            stack.append("c")
            out.append(two)
            i += 2
            continue
        elif mode != "d":
            if c == "'":
                stack.append("s")
            elif c == '"':
                stack.append("d")
            elif c == ")" and mode == "c":
                stack.pop()
            elif two == "<<" and part[i + 2:i + 3] != "<":
                head = HEREDOC_RE.match(part, i)
                end = head and re.compile(r"\n[ \t]*%s[ \t]*(?:\n|$)" % re.escape(head.group(2))).search(part, head.end() - 1)
                if end:
                    out.append(part[i:head.end()] + re.sub(r"\s", "\x00", part[head.end():end.start()]))
                    i = end.start()
                    continue
        out.append("\x00" if c.isspace() and mode in "sd" else c)
        i += 1
    return "".join(out) if stack == ["u"] else part


HEREDOC_RE = re.compile(r"<<-?\s*(['\"]?)([A-Za-z_]\w*)\1[^\n]*\n")


def protected_path_denial(part, words):
    """Reason to deny when one command part writes to .shopfloor/, ~/.shopfloor/ or .claude/agents/.

    A write is a WRITE_VERBS command (or `sed -i`, `find -delete / -exec <write>`) in command
    position with a protected path among its arguments, a `cd` into one, or a `>` / `>>` redirect to
    one. Words that merely mention a path (`grep copy .shopfloor/ap.py`, a commit message) do not count.
    shortcut: globs (`~/.auto*`), variables (`$D/x`) and code in `python -c` are not seen; the hook
    runs before the shell expands anything.
    """
    # shlex eats Windows backslashes (`C:\x\.shopfloor` -> `C:x.shopfloor`): look at the raw words too
    for ws in (list(words), mask_quotes(part).replace(chr(92), "/").split()):
        for i in command_positions(ws):
            name, args = command_name(ws[i].lstrip("({")).removesuffix(".exe"), ws[i + 1:]
            writes = name in WRITE_VERBS or name in CD_VERBS or (
                name == "sed" and any(a.startswith("-i") or a == "--in-place" for a in args)) or (
                name == "find" and ("-delete" in args or any(
                    command_name(b) in WRITE_VERBS for a, b in zip(args, args[1:]) if a in EXEC_OPTS)))
            if name in GIT_NAMES:
                rest = args
                while rest and rest[0].startswith("-"):
                    rest = rest[2:] if rest[0] in GIT_OPTS_WITH_VALUE else rest[1:]
                writes = bool(rest) and rest[0] in GIT_WRITE_SUBS
            if writes and any(_is_protected_word(a) for a in args):
                return DENY_WRITE
    if any(_is_protected_word(t) for t in redirect_targets(part)):
        return DENY_WRITE
    return None


def windows_shell_command(part):
    """The command string of `cmd /c ...` or `powershell|pwsh -Command ...` in one part, else None."""
    found = CMD_C_RE.search(part) or PS_C_RE.search(part)
    if not found:
        return None
    inner = found.group(1).strip()
    return inner[1:-1] if len(inner) > 1 and inner[0] in "'\"" and inner[-1] == inner[0] else inner


def _denial(command, depth):
    for part in split_unquoted(command if isinstance(command, str) else ""):
        try:
            words = shlex.split(part)
        except ValueError:
            words = part.split()
        why = protected_path_denial(part, words)
        if why:
            return why
        inner = windows_shell_command(part) if depth < SHELL_MAX_DEPTH else None
        if inner:
            why = _denial(inner, depth + 1)
            if why:
                return why
        for i, word in enumerate(words):
            name = command_name(word)
            if name in GIT_NAMES:
                why = git_denial(words[i + 1:])
            elif name in SHELL_NAMES and depth < SHELL_MAX_DEPTH:
                inner = shell_command(words[i + 1:])
                why = _denial(inner, depth + 1) if inner is not None else None
            else:
                continue
            if why:
                return why
    return None


def bash_decision(command):
    """Pure check of one Bash command: deny git stash / reset / checkout -- / restore . / clean -f.

    Also denies writes (cp, mv, rm, redirects, ...) naming .shopfloor/, ~/.shopfloor/ or .claude/agents/.
    Splits on ; && || | & and newlines outside quotes; program names match by file name
    (git, git.exe, any path, any case); `bash|sh|zsh|dash -c "<string>"` is checked recursively.
    shortcut: a command hidden in a script, `eval` or `$(...)` is not seen; documented in
    docs/shopfloor/claude-code.md.
    Принятое ограничение (не чиним): `>|`, `case…esac`, `find -exec sh -c`, `perl -pi` и тела heredoc.
    """
    why = _denial(command, 0)
    if why:
        return False, why
    return True, "Command allowed"


def bash_gate(payload, root):
    if not (payload.get("agent_id") or payload.get("agent_type")):
        return True, "Main session"
    if not (Path(root) / state_io.FOLDER / "state.js").exists():
        return True, "No Shopfloor run"
    state = read_state(root)
    if state is None:
        return True, "No readable Shopfloor state"
    forged = forged_run(state, root)
    if forged:
        return False, forged
    if not state.get("strictRouting") or state.get("finishedAt"):
        return True, "No active strict run"
    args = payload.get("tool_input")
    return bash_decision(args.get("command") if isinstance(args, dict) else "")


def decision(payload, root):
    if not isinstance(payload, dict):
        return False, "Malformed Claude hook payload"
    if payload.get("tool_name") in WRITE_TOOLS:
        return write_decision(payload, root)
    if payload.get("tool_name") == "Bash":
        return bash_gate(payload, root)
    if payload.get("tool_name") not in ("Agent", "Task"):
        return True, "Not an agent invocation"
    state_file = Path(root) / state_io.FOLDER / "state.js"
    if state_file.is_symlink():
        return False, "Shopfloor state may not be redirected"
    # No run is a legitimate non-Shopfloor Claude project. An existing but
    # unreadable/malformed run is NOT proof that strict routing is disabled.
    if not state_file.exists():
        return True, "No Shopfloor run"
    state = read_state(root)
    if state is None:
        return False, "Existing Shopfloor state is unreadable or malformed"
    if not isinstance(state.get("tickets"), list):
        return False, "Existing Shopfloor state has no valid ticket ledger"
    strict = state.get("strictRouting")
    if strict is not None and not isinstance(strict, bool):
        return False, "Shopfloor strictRouting flag is malformed"
    forged = forged_run(state, root)
    if forged:
        return False, forged
    # Opt-in safeguard, active only during strict Shopfloor flights.
    if not strict or state.get("finishedAt"):
        return True, "No active strict run"
    args = payload.get("tool_input")
    if not isinstance(args, dict):
        return False, "Missing subagent tool input"
    name = args.get("subagent_type")
    if not isinstance(name, str) or not re.fullmatch(
            r"(?:shopfloor|autopilot)-(executor|reviewer|explorer|acceptance)-[a-z0-9-]{1,58}", name):
        return False, "Only explicitly configured Shopfloor agents are allowed"
    root = Path(root).resolve()
    agent = root / ".claude" / "agents" / (name + ".md")
    if not agent.is_file() or not str(agent.resolve()).startswith(str(root) + os.sep):
        return False, "Shopfloor agent profile missing or outside project"
    fields = parse_frontmatter(agent)
    if fields.get("name") != name:
        return False, "Agent profile name mismatch"
    # Shopfloor owns ticket worktrees (T12 option B); Claude's isolation would bypass them.
    if fields.get("isolation") or args.get("isolation"):
        return False, "Claude worktree isolation is not allowed in strict runs"
    model, effort = fields.get("model"), fields.get("effort")
    if not model or model == "inherit":
        return False, "Agent model must be pinned"
    if not is_allowed_subagent_model(
            model, premium_ok=is_opus_model(model) and opus_approved(state, name)):
        return False, "Premium or non-allowlisted subagent models are blocked by strict policy"
    # Claude Code resolves these variables after reading the profile.
    # In particular a forced model can silently ignore a pinned profile,
    # while the effort variable takes precedence over both frontmatter and
    # the per-invocation value. Refuse ambiguous strict routing.
    forced = os.environ.get("CLAUDE_CODE_SUBAGENT_MODEL_FORCE", "").strip().lower()
    if forced not in ("", "0", "false", "off"):
        return False, "Global Claude subagent model FORCE overrides pinned routes"
    if args.get("model") is not None and args["model"] != model:
        return False, "Explicit model overrides pinned profile"
    caps_file = root / state_io.FOLDER / "model-capabilities.json"
    try:
        caps = json.loads(caps_file.read_text(encoding="utf-8"))
        advertised = caps.get("models")
        if (caps.get("provider") != "anthropic"
                or caps.get("model_selection") is not True
                or type(caps.get("effort_selection", True)) is not bool
                or not isinstance(advertised, dict)
                or not isinstance(advertised.get(model), list)):
            return False, "Host has not advertised this model"
        effort_enforced = caps.get("effort_selection", True)
        if effort_enforced:
            if (not effort or effort not in advertised[model]):
                return False, "Host has not advertised this model/effort"
            env_effort = os.environ.get("CLAUDE_CODE_EFFORT_LEVEL", "").strip()
            if env_effort and env_effort != effort:
                return False, "Claude effort environment override conflicts with pinned route"
            if args.get("effort") is not None and args["effort"] != effort:
                return False, "Explicit effort overrides pinned profile"
        elif effort is not None:
            return False, "Advisory effort must not be pinned in profile"
    except (OSError, ValueError, AttributeError, TypeError):
        return False, "Host capability advertisement missing/invalid"
    if name.startswith(tuple(p + "executor-" for p in state_io.PREFIXES)):
        tickets = state.get("tickets") or []
        repair = state.get("repairAgent")
        opus_agents = state.get("opusAgents")
        if (isinstance(repair, dict) and repair.get("agentType") == name) or (
                isinstance(opus_agents, dict) and opus_agents.get("repair") == name):
            # The run's repair executor (plain or opus) serves fix tickets one at a time:
            # only the one fix ticket (F<n>) being built or repaired right now may call it.
            tickets = [t for t in tickets if isinstance(t, dict)
                       and re.fullmatch(r"F\d+", str(t.get("id")))
                       and t.get("status") in ("in-progress", "repair")]
        known = [(t.get("id"), t.get("routing") or {}) for t in tickets]
        matching = [r for _, r in known if r.get("agentType") == name and
                    r.get("verified") and r.get("provider") == "anthropic" and
                    r.get("model") == model and
                    r.get("effortEnforced", True) is effort_enforced and
                    (not effort_enforced or r.get("effort") == effort)]
        if len(matching) != 1:
            return False, "Executor does not match an approved Shopfloor task"
        status = gate_sign.run_status(state, root)
        if status != "unsigned":
            if gate_sign.load_key() is None:
                return False, gate_sign.MISSING_KEY_MESSAGE
            if status != "signed":
                return False, "Run signature marker missing or invalid"
            tid = next(i for i, r in known if r is matching[0])
            if not gate_sign.verify(gate_sign.routing_payload(tid, matching[0]),
                                    matching[0].get("sig")):
                return False, "Route signature missing or invalid"
        with agent.open("rb") as f:
            digest = hashlib.sha256(f.read()).hexdigest()
        if digest != matching[0].get("profileSha"):
            return False, "Agent profile changed since route approval"
    return True, ("Approved pinned model and effort" if effort_enforced
                  else "Approved pinned model; effort unverified/advisory")


def project_root(payload):
    """Prefer Claude's project dir; never trust an arbitrary cwd silently."""
    env = os.environ.get("CLAUDE_PROJECT_DIR", "").strip()
    if env:
        return env
    cwd = payload.get("cwd") if isinstance(payload, dict) else None
    return cwd if isinstance(cwd, str) and cwd else os.getcwd()


def install_hook(root):
    """Opt-in install: merge a project hook, preserving unrelated Claude settings."""
    root = Path(root).resolve()
    settings = root / ".claude" / "settings.json"
    if not root.is_dir():
        raise ValueError("Project root missing")
    settings.parent.mkdir(parents=True, exist_ok=True)
    if not str(settings.resolve()).startswith(str(root) + os.sep):
        raise ValueError("Settings path escapes project")
    try:
        content = json.loads(settings.read_text(encoding="utf-8"))
    except FileNotFoundError:
        content = {}
    if not isinstance(content, dict):
        raise ValueError("settings.json must be an object")
    hooks = content.setdefault("hooks", {})
    if not isinstance(hooks, dict):
        raise ValueError("hooks must be an object")
    current = hooks.setdefault("PreToolUse", [])
    if not isinstance(current, list):
        raise ValueError("hooks.PreToolUse must be a list")
    interpreter = str(Path(sys.executable).resolve())
    hook = {"matcher": "Agent|Task", "hooks": [{
        "type": "command",
        "command": interpreter,                      # exec form: no shell, no PATH lookup
        "args": ["${CLAUDE_PROJECT_DIR}/%s/claude_agent_guard.py" % state_io.FOLDER],
        "onFailure": "block",                        # hook crash/timeout = deny (v2.1.295+)
    }]}
    permissions = content.setdefault("permissions", {})
    if not isinstance(permissions, dict):
        raise ValueError("permissions must be an object")
    deny = permissions.setdefault("deny", [])
    if not isinstance(deny, list):
        raise ValueError("permissions.deny must be a list")
    # Settings-level layer for Claude-started forks, independent of this hook.
    fork_denied = "Agent(fork)" in deny
    write_hook = dict(hook, matcher="|".join(WRITE_TOOLS))
    bash_hook = dict(hook, matcher="Bash")
    if hook in current and write_hook in current and bash_hook in current and fork_denied:
        return settings, False
    if not fork_denied:
        deny.append("Agent(fork)")

    def outdated(entry):
        # Legacy relative/bare-python hook, or ours with another interpreter.
        inner = entry.get("hooks") if isinstance(entry, dict) else None
        return isinstance(inner, list) and any(
            isinstance(h, dict) and (
                h.get("command") in ["python %s/claude_agent_guard.py" % f for f in state_io.FOLDERS]
                or h.get("args") in [["${CLAUDE_PROJECT_DIR}/%s/claude_agent_guard.py" % f] for f in state_io.FOLDERS])
            for h in inner)
    current[:] = [e for e in current if not outdated(e)]
    current.extend((hook, write_hook, bash_hook))
    temp = settings.with_suffix(".json.tmp")
    try:
        with temp.open("x", encoding="utf-8") as writer:
            json.dump(content, writer, ensure_ascii=False, indent=2)
            writer.write("\n")
        os.replace(temp, settings)
    finally:
        if temp.exists():
            temp.unlink()
    return settings, True


def main():
    if "--install-hook" in sys.argv:
        try:
            ix = sys.argv.index("--root")
            project = Path(sys.argv[ix + 1])
        except (IndexError, ValueError):
            project = Path.cwd()
        try:
            path, changed = install_hook(project)
        except (OSError, ValueError) as e:
            print("Shopfloor guard installation blocked: " + str(e), file=sys.stderr)
            return 2
        print(json.dumps({"hook": str(path), "installed": changed}, ensure_ascii=False))
        return 0
    try:
        payload = json.load(sys.stdin)
    except (ValueError, TypeError):
        print("Shopfloor guard: invalid hook JSON", file=sys.stderr)
        return 2
    ok, why = decision(payload, project_root(payload))
    if not ok:
        print("Shopfloor guard: " + why, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
