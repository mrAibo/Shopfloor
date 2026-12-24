# Claude Code support in Shopfloor 2.4.0

**Qualification level (2.4.0):** strict routing is live-qualified on a Claude subscription in the desktop app (T13, T14) and in the terminal CLI in headless mode (T15); see [claude-qualification.md](claude-qualification.md). Agent profiles and the PreToolUse guard are also covered by offline Python/subprocess tests. Not live-tested: parallel tickets in a shared tree (use `--isolated-tickets`).

## Why Claude Code is a good target

Claude Code project agents live in `.claude/agents/<name>.md`. Relevant frontmatter:
- `model`: `sonnet`, `opus`, `haiku`, `fable`, a full model ID, or `inherit`.
- `effort`: `low`, `medium`, `high`, `xhigh`, `max` (available levels depend on the model).
- Effort precedence: `CLAUDE_CODE_EFFORT_LEVEL` > per-invocation `effort` (v2.1.292+) > frontmatter > session.
- Model precedence: per-invocation `model` > frontmatter > `CLAUDE_CODE_SUBAGENT_MODEL` > main model. `CLAUDE_CODE_SUBAGENT_MODEL_FORCE=1` ignores frontmatter; an `availableModels` allowlist can substitute a model.
- `/tasks` shows model and effort per running subagent (v2.1.242+).

Shopfloor already writes those profiles from one Phase-4 `plan-models --provider anthropic` pass, choosing models by ticket complexity and risk. Tiers: cheap_read haiku/low (scout; `cheap` is its old name) · cheap_code haiku/high (executor of a mechanical ticket) · balanced sonnet/medium · strong sonnet/high · critical sonnet/xhigh (risk >= 10 and algorithm >= 20). Opus and Fable are not used as subagents by default. **Opus is a confirmed route:** after `ap.py opus approve --by-user "<quote>"` (signed with the gate key in strict runs) `plan-models --apply` also registers `shopfloor-reviewer-opus-<run>` and `shopfloor-executor-repair-opus-<run>` (model `opus`, effort `high`) and writes `opusAgents`; the guard lets an Opus profile start only when the signatures are valid and the ticket and role match the approval: `opusApproval.sig` is an HMAC over `{tickets, roles, run}` and `opusApproval.agentsSig` over `{opusAgents, run}`, with `run = <slug>|<startedAt>`, so an approval or a profile list from another run does not pass; the guard checks `agentsSig` whenever the name comes from `opusAgents`, and without the key there is no approval. The Opus repair profile is admitted like `repairAgent`: only for the fix ticket `F<n>` that is `in-progress` or `repair`. `ap.py ticket F<n> route` assigns it by itself when the `repair` role is approved; `ap.py agent-for reviewer|repair [--diff-lines N]` prints the agent to call (the Opus reviewer only for the `reviewer` role and a diff over 3000 lines, else the usual profile); `ap.py opus status` shows «подпись: верна / НЕ СХОДИТСЯ / нет ключа». Approving Opus and landing with caveats (`--by-user`) remain the user's words only. Fable stays closed in every spelling. Opus costs more than a Sonnet ticket; the saving or loss is not measured.

Tool rules per role (field names are case-sensitive; Claude Code silently ignores misspelled fields):
- executor: `tools: Read, Grep, Glob, Bash, Edit, Write`.
- reviewer and acceptance: `tools: Read, Grep, Glob, Bash` plus `disallowedTools: Edit, Write, Agent`, so they can run tests or install and run the project without edit rights. Acceptance also sets `omitClaudeMd: true` (blind acceptance, no project memory).
- explorer: read-only (`Read, Grep, Glob`).

Claude Code documentation: [Custom subagents](https://code.claude.com/docs/en/sub-agents), [Model configuration](https://code.claude.com/docs/en/model-config).

## Installation and subscription prerequisites (owner-operated)

1. Claude Code is **not** the general Claude Desktop chat application. Install Claude Code from the [official setup instructions](https://code.claude.com/docs/en/setup), e.g. `winget install Anthropic.ClaudeCode` on Windows, only if authorized. Verify `claude --version`.
2. Sign in via `claude` using the separate **Claude Pro or Max (or organization) subscription**. A ChatGPT/Codex Plus subscription **does not include Claude Code inference**. Avoid Claude Console API-key login. If `ANTHROPIC_API_KEY` is set, Claude Code can use it **instead of** the subscription and incur API charges. Decline extra **usage credits** when your plan limit is reached. Consult [Anthropic's subscription billing instructions](https://support.claude.com/en/articles/11145838-use-claude-code-with-your-pro-or-max-plan).
3. Confirm the Shopfloor skill is reachable from `~/.claude/skills/shopfloor/SKILL.md`. On <HOST> the existing Junction points to the source checkout; do not reinstall the skill or overwrite global Claude settings.
4. Before starting any *new* run, confirm from the **actual Claude Code host** that the chosen models and effort levels are available and the agent can run under the subscription. Do not invent a `model-capabilities.json` just to enable `--apply`.

## New strict Claude Code run (after live host qualification)

In the project, prepare Shopfloor through the normal phases. After `tickets` and **successful `check-plan`**:

```powershell
py -3 .shopfloor/ap.py plan-models --provider anthropic
# Read-only recommendation; status may be blocked until actual host capability discovery.
```

If live host **model and named-agent** support is independently established and represented in a verified project-local capability catalog (effort support is optional, with `effort_selection:false` when not enforceable), the owner may approve:

```powershell
py -3 .shopfloor/ap.py plan-models --provider anthropic --capabilities .shopfloor/model-capabilities.json --apply
py -3 .shopfloor/claude_agent_guard.py --install-hook --root .
py -3 .shopfloor/claude_attest.py --install-hook --root .
```

In a strict run the same `--apply` also writes the run's role profiles — `shopfloor-reviewer-<run>` (strong), `shopfloor-acceptance-<run>` (balanced) and `shopfloor-explorer-<run>` (cheap), recorded in `state.js` → `roleAgents` — so point and branch review, blind acceptance and read-only readers never borrow an executor profile. Phase 4 does all of this at its end and then **requires a new session** before the build (next paragraph).

**Agents load at session start.** Claude Code reads `.claude/agents/` and the project hooks when a session starts. A profile written later in that session answers `Agent type not found` (T16, Claude Code 2.1.302: the first agent file in a new `.claude/agents/` directory); the current Claude Code documentation says new files in a directory that already existed are picked up within seconds, but Shopfloor does not rely on it. Strict routing forbids falling back to `general-purpose`, so a strict run registers every profile and both hooks at the end of Phase 4 and stops: the owner opens a new chat in the project folder (Sonnet is cheaper) and types `/shopfloor`; the run resumes at the build (`phases/0-resume.md`). In autonomous modes this is a stop too. Fix tickets the whole-branch review creates (`F1`, `F2`, …) need no restart: the same `--apply` registers one repair executor per run, `shopfloor-executor-repair-<run>` (strong, executor tools; `state.js` → `repairAgent`), `ticket F1 route` assigns it instead of writing a new profile, and the ticket file carries the brief. The guard admits it only for the one fix ticket that is `in-progress` or `repair` (`ticket start` refuses a second one), and the strict `done` gate reads only the attestation lines appended after that ticket's `start` (`attestFrom`), so one fix ticket never passes on another's evidence. Only a run planned before this rule, or one whose repair profile was deleted, still needs the restart. `--apply` in a strict run also marks the `plan` stage done, so the state reads plan done / build pending at the stop.

The generated project-local `.claude/agents/*.md` always pin `model` and restricted `tools`; they pin `effort` **only when the host advertises enforceable effort selection**. With a verified model-only catalog (`effort_selection:false`), the effort recommendation stays advisory and no profile effort field is written. The optional `PreToolUse` guard refuses unapproved agent types, modified profile hashes, **model** overrides and globally forced `CLAUDE_CODE_SUBAGENT_MODEL_FORCE`. It additionally refuses conflicting per-call/environment **effort** only for routes that declare `effortEnforced:true`. Model-only mode never claims effort enforcement.

**Forks in strict runs:** `--install-hook` also adds `"Agent(fork)"` to `permissions.deny`, and the guard denies any Agent call without an `shopfloor-…` name, so Claude cannot fork on its own. A fork **you** start with `/subtask` or `/fork` is not an Agent call: the guard does not see it and no attestation is written. Do not fork while strict tickets are in progress. See `claude-fork-policy.md`.

**Gate signatures and protected files (strict runs):** (wherever this page says `.shopfloor/` or `~/.shopfloor/` is closed to a subagent, the older `.autopilot/` and `~/.autopilot/` are closed the same way, ADR 0037) `init --strict-routing` creates a random key in `~/.shopfloor/gate.key` (or `$SHOPFLOOR_HOME/gate.key`, mode 0600), outside the project, and marks the run with a signed marker `gateMark` (HMAC over `slug|startedAt`, so renaming the run folder at `finish` does not break it; `gateSigned: true` in `state.js` is only an informational flag for people and `init` — no check trusts it). The key belongs to the machine, but the fact that a run started signed belongs to the project: `init --strict-routing` also writes a signed record to `~/.shopfloor/runs/<sha256 of the project's real path>` (or `$SHOPFLOOR_HOME/runs/…`); `finish` and `reopen` update it, a non-strict `init` or `execution sequential-host` removes it. `ap.py` and the guard read that record first: a record that `state.js` disagrees with (strict switched off, marker removed, `finishedAt` without a finish record) is a stop (forged), never a warning; no record means an unsigned run, so a key made for project B never stops an old unsigned run in project A. A project that was moved or renamed has no record under its new path and reads as unsigned (not forged) until you `init` again. The route (with `profileSha`), every `attestations.jsonl` line and the host test evidence carry an HMAC-SHA256 signature; the guard and the strict `ticket done` gate verify it, so editing `state.js` or `attestations.jsonl` by hand no longer passes. A signed run with no key stops with "нет ключа подписи, запусти init заново или восстанови ~/.shopfloor/gate.key"; the key is never recreated silently. Runs started before signing, and runs with no record, are accepted with a warning; a run whose record exists but whose `state.js` does not match it is a downgrade (state.js edited without the key) and the guard and `ticket done` stop with "маркер подписи ... отсутствует или неверен". The guard checks this before any "no active strict run" shortcut. The guard also denies Write/Edit/MultiEdit/NotebookEdit on `.shopfloor/state.js`, `.shopfloor/attestations.jsonl`, `.shopfloor/model-capabilities.json`, `.claude/settings*.json` and `.claude/agents/*` and the verifier scripts `.shopfloor/*.py` while a strict run is unfinished (`--install-hook` adds the second matcher). The tools in `.shopfloor/` are refreshed from `skillDir/tools/` by `ap.py init`, by every `ap.py stage <id>` (both only when no ticket is `in-progress`/`review`/`repair`) and by hand with `ap.py upgrade-tools`; this is `ap.py` copying files, not a Write/Edit by the agent, so the `.shopfloor/*.py` protection stays. **Key storage on Windows:** `gate.key` is wrapped with DPAPI (`ctypes`, `CryptProtectData`; the file holds a block with the prefix `dpapi:`), so the file alone is useless on another account or machine; an old plain key is read and rewritten protected by `init --strict-routing`; if DPAPI fails, the key stays a plain file and one warning is printed. Elsewhere the file is as before (mode 0600). A `dpapi:` block is never used as the key bytes: a block that cannot be unwrapped here (another Windows account or machine, another OS) and a plain file that is not exactly 32 bytes are reported as an unreadable key, `sign` stops with that message and `init` does not replace the file — restore the old key or delete it and run `init` again (old signatures then stop verifying). Tool copies that predate the DPAPI format would read the block as bytes, so upgrade `.shopfloor/*.py` together with `ap.py upgrade-tools`. **Bash boundary:** `bash_gate` in `claude_agent_guard.py` denies a subagent any Bash command whose arguments write to, delete, copy, move or `cd` into `.shopfloor/`, `~/.shopfloor/` or `.claude/agents/` (`cp`, `mv`, `rm`, redirects and the like), on every OS; the path is normalized first (quotes, `..`, backslashes, `--opt=PATH`), and `sh -c`, `cmd /c`, `powershell -Command`, `find -exec` and option-taking wrappers are looked into. **Boundary:** the signature and the record protect against editing project files, not against a process that can read your home folder: Bash with access to the home folder can read the key (on Windows only as the same user, through DPAPI) and rewrite or delete the record; a command built at runtime or hidden in a script is not caught. The hook does not see writes made through Bash (`echo >`, `sed -i`, scripts), so an executor with Bash can still change those files; the signed checks then reject the forged content, but the file edit itself is not prevented.

**Worktrees in strict runs:** ticket worktrees are created and landed by Shopfloor itself. The guard denies Agent calls that pass `isolation` and `shopfloor-*` profiles that declare it; no `WorktreeCreate` hook is installed (see `claude-worktree-hook.md`). An owner-started `--worktree` session is outside this rule.

**Important runtime limitations:** agents and hooks load at session start (above). In newer Claude Code versions, an Agent invocation can override frontmatter `model` / `effort`; `CLAUDE_CODE_EFFORT_LEVEL` overrides even both; a forced model override can ignore pinned profiles; organization allowlists may substitute another model. The guard is an additional protection, **not** evidence of the effective spawned model. The owner must check `/tasks` while an agent is running (where available), the agent identity, cwd and actual tool activity before calling the path qualified.

Claude Code's own `isolation: worktree` starts from the default branch by default; it is **not automatically the same worktree** as a Shopfloor prepared ticket. Do not silently combine the two. Keep the ticket restricted to its explicitly approved Shopfloor worktree.

**No paid API tests authorized:** If real subscription-only execution cannot be established, stop at advisory planning; use `--sequential-host` for the Codex limited release or test the Claude side manually after appropriate account authorization. Never bypass `spend_guard`.

## Current status

| Component | Evidence |
|---|---|
| Ticket model/effort selection | Offline algorithm + synthetic catalog tests |
| Claude custom agents / YAML frontmatter | Generated and tested offline; documented officially |
| PreToolUse strict guard | Offline and subprocess tests; live in desktop app (T13, T14) and headless CLI (T15) |
| Effective Claude Code subagent model / effort | Observed live via hook attestation (`resolvedModel`, `effort.level`) and enforced by the strict `done` gate (T13–T15) |
| Subscription charge boundary | Runs used subscription OAuth with no API key; OTel `cost.usage` is an estimate, not a charge (T13) |

Native Claude Code E2E is qualified for strict routing; see the limits in [claude-qualification.md](claude-qualification.md).

## Advisor tool and the model guard

The advisor is a **server-side tool**, not an `Agent` call. Subagents **inherit** the `advisorModel` setting, and `is_allowed_subagent_model` **does not see** it, so a configured advisor can bring a model the route never approved. In a strict run `phases/0-preflight.md` warns when `advisorModel` is set (user, project or local settings) and offers `CLAUDE_CODE_DISABLE_ADVISOR_TOOL=1` for the duration of the build.

**`finish` clean-up:** the lines of `.shopfloor/attestations.jsonl` move unchanged (signatures stay valid) into `<run folder>/attestations.jsonl` (a second `finish` after `reopen` appends) and the shared file starts empty; the run's own `shopfloor-*` profiles are deleted from `.claude/agents/` and `.codex/agents/` (never the four permanent ones, other files, symlinks or profiles an unfinished run still names). `ap.py agents prune [--apply]` does the same for leftovers of old runs; without `--apply` it only prints the list.

**Open question R04b:** are advisor calls visible in `.shopfloor/attestations.jsonl`? Not answered; do not assume. Live check: enable the advisor, run a disposable strict run with one ticket, then read `attestations.jsonl` and the subagent transcript for advisor entries and record what is there.

## Executor Bash guard

`claude_agent_guard.py` also hooks `Bash`: in an unfinished strict run it rejects `git stash`, `git reset` and `git checkout -- <paths>` in **subagent** Bash calls (it parses `git -C <path>`, `;`, `&&`, `|`); `git commit --only <files>` passes, and the main session is untouched. **Limit:** a command hidden in a script, `eval` or `$(...)` is not caught. `claude-version` (`ap.py claude-version`) checks the host version: minimum 2.1.295, warning below 2.1.311.

### Bash hook failure (R22b)

The `Bash` entry that `install_hook` writes to `.claude/settings.json` has `"onFailure": "block"`: if the hook crashes or times out, Claude Code denies the call. For the `Bash` matcher this means **every Bash command of the project is blocked, including `ap.py`**, until the hook works again. To lift it, delete the hook entry with `"matcher": "Bash"` from `hooks.PreToolUse` in `.claude/settings.json` (or fix the hook, e.g. the interpreter path). The hook behaviour is not changed by Shopfloor and changes only by the owner's decision.

What the guard parses (`bash_decision`): the command name `git`, `git.exe`, `<path>/git`, `<path>/git.exe` (any case); `bash|sh|zsh|dash [-flags] -c "<string>"` (the string is parsed by the same rule, depth up to 3); `git -C <path>`, `;`, `&&`, `|`. It rejects `stash`, `reset`, `checkout --`, `checkout .`, `restore .` and `clean` with `-f`/`--force` (also `-fd`, `-df`, `-xdf`). **Limit:** a command hidden in `$(...)`, `eval` or a script is still not caught, and unquoted backslash paths are not understood (shlex).

## Live probe (T08, 2026-10-29)

Disposable strict run, one ticket routed `anthropic / haiku / low`, guard (T02) and attestation hooks (T06) installed, gate (T07) active.
Host: Claude desktop app (Code tab) with bundled Claude Code 2.1.309 (the CLI on PATH was 2.1.302), Claude Pro subscription.

1. **Foreground.** The desktop app launched every `Agent` call asynchronously, even without `run_in_background`; there is no observable foreground mode on this host. `PostToolUse` still carried `tool_response.resolvedModel` = `claude-haiku-5-5` with `status: "async_launched"`. Every tool call inside the subagent produced a `PreToolUse` line with `effort.level` = `low`. `modelsUsed` was never present; `effort` is absent on `PostToolUse`/`SubagentStop`.
2. **Background.** Same evidence shape as (1): `async_launched`, `resolvedModel` set. The subagent transcript is `~/.claude/projects/<project>/<session>/subagents/agent-<agentId>.jsonl`; assistant entries carry `message.model` (`claude-haiku-5-5`) and top-level `requestedModel`, `effort`, `perTurnEffort` (`low`). The `output_file` returned by the Agent tool stayed empty. `claude_attest.py` does not yet record `agent_transcript_path`.
3. **Fork.** In the desktop app `/subtask` creates a separate forked session, not an `Agent`/`Task` tool call. The `PreToolUse` guard did not fire and nothing was blocked; no attestation lines were written. **Strict mode cannot see or block `/subtask` on this host.**
4. **`CLAUDE_CODE_FORK_SUBAGENT=0`.** No observable change: two `Agent` calls in one message still ran in parallel (both `PostToolUse` in the same second, interleaved subagent lines), still `async_launched`.
5. **Versions.** See host line above.

**T07 gate end-to-end:** after the subagent fixed the bug, `ap.py ticket 01 done` exited 0 and stored `attestation: {model: claude-haiku-5-5, effort: low, lines: 7}`. Async launches do not block the gate, because `resolvedModel` is present.

Raw sanitized JSONL evidence stays with the owner; it is not tracked.

**Windows / Git Bash, headless:** Git Bash rewrites a leading `/` in arguments into a Windows path, so `claude -p "/shopfloor audit"` arrives as `C:/Program Files/Git/shopfloor audit` and the skill is never invoked. Prefix the command with `MSYS_NO_PATHCONV=1` (e.g. `MSYS_NO_PATHCONV=1 claude -p "/shopfloor audit" --model sonnet …`) or run it from PowerShell/cmd. Typing `/shopfloor` inside an interactive chat is not affected.

## Ordinary run: four light profiles

A run without `--strict-routing` gets four permanent profiles in `.claude/agents/` from `ap.py init`: `shopfloor-executor`, `shopfloor-reviewer`, `shopfloor-acceptance`, `shopfloor-explorer`. They have short tool lists and no `model`, `effort` or task path, so a subagent should start near 10K tokens instead of 72K (the strict profiles measured 7–13K, the light ones are not measured yet: `docs/shopfloor/measuring-cost.md`); the model and effort come from the call, so a call always passes them. Claude Code lists a profile only from the next chat: in the first chat «Agent type not found» is answered with `general-purpose` and one line to the user. `ap.py agents install-user --by-user "<words>"` puts the same four files in the Claude Code settings folder (`$CLAUDE_CONFIG_DIR` or `~/.claude`) once, with the user's yes; `--decline` remembers a no. The strict run is unchanged. When the main chat grows past 150000 tokens (`SHOPFLOOR_CONTEXT_HINT`, `0` turns it off), `init` and `stage build|review|final` print one `↑` line: `/shopfloor` in a new chat continues from the same place.
