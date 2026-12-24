#!/usr/bin/env python3
"""Conservative Git worktree isolation for parallel Shopfloor executors.

One detached worktree per ticket, optional single-commit cherry-pick landing.
Never reset or force-remove a dirty worktree.
"""
import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

import state_io


class WorktreeError(RuntimeError):
    pass


def git(root, *args, check=True):
    run = subprocess.run(["git", "-C", str(root), *args],
                         capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check and run.returncode:
        raise WorktreeError(run.stderr.strip() or "Git failed: " + " ".join(args))
    return run


def repository(root):
    root = Path(root).resolve()
    top = Path(git(root, "rev-parse", "--show-toplevel").stdout.strip()).resolve()
    if top != root:
        raise WorktreeError("Root must be a Git worktree root (not a subdirectory)")
    return root


def safe_target(root, ticket):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,31}", ticket):
        raise WorktreeError("Ticket ID must be 1–32 safe characters")
    parent = root / state_io.FOLDER / "worktrees"
    target = parent / ("T" + ticket)
    # Do not compare resolve() to the raw Windows path: canonical casing and
    # drive normalization differ even for ordinary non-linked directories.
    for entry in (parent.parent, parent, target):
        if entry.is_symlink() or (getattr(entry, "is_junction", lambda: False)()):
            raise WorktreeError("Worktree path may not contain a symlink or junction")
    if parent.exists() and not parent.resolve().is_relative_to(Path(root).resolve()):
        raise WorktreeError("Worktree directory escapes repository")
    return target


def source_dirty(root):
    """Track user source modifications, excluding only the Shopfloor runtime ledger."""
    return bool(git(root, "status", "--porcelain", "--untracked-files=all",
                    "--", ".", ":(exclude)" + state_io.FOLDER).stdout.strip())


LOCKS = ("package-lock.json", "pnpm-lock.yaml", "yarn.lock")


def link_deps(root, worktree):
    """Копия `node_modules` в worktree, если lock-файлы совпали побайтно (Linux: reflink, macOS: clone).
    → `copied` | `skipped: <причина>`; ошибка копирования — `skipped`, остаётся прежний путь. На Windows не трогает."""
    if sys.platform == "win32":
        return "skipped: windows"                      # прежний путь: зависимости ставит исполнитель сам
    src, dst = Path(root) / "node_modules", Path(worktree) / "node_modules"
    if not src.is_dir():
        return "skipped: нет node_modules в основной копии"
    locks = [n for n in LOCKS if (Path(root) / n).is_file()]
    if not locks:
        return "skipped: нет lock-файла"
    try:
        if any(not (Path(worktree) / n).is_file() or (Path(root) / n).read_bytes() != (Path(worktree) / n).read_bytes()
               for n in locks):
            return "skipped: lock-файлы не совпали"
        if dst.exists():
            return "skipped: node_modules уже есть"
    except OSError as exc:
        return "skipped: lock-файлы не прочитаны (%s)" % type(exc).__name__
    cmd = ["cp", "-c", "-R"] if sys.platform == "darwin" else ["cp", "--reflink=auto", "-r"]
    try:
        done = subprocess.run(cmd + [str(src), str(dst)], capture_output=True, timeout=600)
        if done.returncode:
            raise OSError("cp: код %d" % done.returncode)
    except (OSError, subprocess.SubprocessError) as exc:
        shutil.rmtree(dst, ignore_errors=True)         # недокопированное не оставляем (dst до cp не было)
        return "skipped: копирование не удалось (%s)" % type(exc).__name__
    return "copied"


def create(root, ticket, base="HEAD"):
    root = repository(root)
    target = safe_target(root, ticket)
    if source_dirty(root):
        raise WorktreeError("Commit or restore source changes (including .gitignore) before preparing an isolated ticket")
    if target.exists():
        raise WorktreeError("Worktree already exists: " + str(target))
    if git(root, "check-ignore", "-q", str(target), check=False).returncode != 0:
        raise WorktreeError("Add .shopfloor/worktrees/ to .gitignore before creating worktrees")
    if base != "HEAD" and not re.fullmatch(r"[0-9a-fA-F]{7,40}", base):
        raise WorktreeError("Base must be HEAD or a commit SHA")
    sha = git(root, "rev-parse", "--verify", base + "^{commit}").stdout.strip()
    target.parent.mkdir(parents=True, exist_ok=True)
    git(root, "worktree", "add", "--detach", str(target), sha)
    return {"ticket": ticket, "cwd": str(target), "baseCommit": sha,
            "status": "created", "landing": "not-applied"}


def status(root, ticket):
    root = repository(root)
    target = safe_target(root, ticket)
    if not target.is_dir():
        return {"ticket": ticket, "status": "missing"}
    head = git(target, "rev-parse", "HEAD").stdout.strip()
    return {"ticket": ticket, "cwd": str(target), "status": "present",
            "commit": head, "dirty": bool(git(target, "status", "--porcelain").stdout.strip())}


def source_commit(root, ticket, base):
    """Return the sole executor commit, rejecting diverged or dirty worktrees."""
    root = repository(root)
    target = safe_target(root, ticket)
    if not target.is_dir():
        raise WorktreeError("Worktree missing")
    if not re.fullmatch(r"[0-9a-fA-F]{7,40}", base):
        raise WorktreeError("A known base commit SHA is required")
    base_sha = git(root, "rev-parse", "--verify", base + "^{commit}").stdout.strip()
    head = git(target, "rev-parse", "HEAD").stdout.strip()
    if git(target, "status", "--porcelain").stdout.strip():
        raise WorktreeError("Executor worktree has uncommitted changes")
    count = git(root, "rev-list", "--count", base_sha + ".." + head).stdout.strip()
    if count != "1" or git(target, "rev-parse", head + "^").stdout.strip() != base_sha:
        raise WorktreeError("Executor must have exactly one commit directly on its base")
    return head


def patch_id(root, sha):
    diff = git(root, "show", "--pretty=format:", "--binary", sha).stdout
    result = subprocess.run(["git", "-C", str(root), "patch-id", "--stable"],
                            input=diff, capture_output=True, text=True, encoding="utf-8")
    if result.returncode or not result.stdout.strip():
        raise WorktreeError("Cannot compare source and integrated commit patches")
    return result.stdout.split()[0]


def find_landing(root, source):
    """Detect a previous cherry-pick after a crash, requiring matching Git patch."""
    marker = "(cherry picked from commit %s)" % source
    hits = git(root, "log", "HEAD", "--format=%H", "--fixed-strings",
               "--grep=" + marker, "--max-count=8").stdout.splitlines()
    valid = []
    for commit in hits:
        message = git(root, "show", "-s", "--format=%B", commit).stdout
        if marker not in message.splitlines():
            continue
        if patch_id(root, commit) == patch_id(root, source):
            valid.append(commit)
    if len(valid) > 1:
        raise WorktreeError("Ambiguous landing: multiple matching cherry-picks; inspect manually")
    return valid[0] if valid else None


def interrupted_cherry_pick(root):
    """Detect a Git sequencer left behind by abrupt termination."""
    return git(root, "rev-parse", "-q", "--verify", "CHERRY_PICK_HEAD",
               check=False).returncode == 0


def recover(root, ticket, base):
    """Read-only Git recovery: do not cherry-pick or amend anything."""
    root = repository(root)
    if interrupted_cherry_pick(root):
        raise WorktreeError("Git cherry-pick is interrupted; inspect Git status and decide --continue or --abort manually")
    source = source_commit(root, ticket, base)
    found = find_landing(root, source)
    return {"ticket": ticket, "status": "landed" if found else "not-landed",
            "sourceCommit": source, "landedCommit": found}


PROTECTED_ROOTS = (".git", ".claude") + state_io.FOLDERS


def changed_paths(cwd):
    """Every path a worker changed in `cwd`: diff, staged diff and untracked files.

    --no-renames turns a rename into delete+add, so BOTH the old and the new path
    are checked against the zone (a rename out of the zone cannot hide the source).
    """
    commands = (("diff", "--name-only", "--no-renames", "-z"),
                ("diff", "--cached", "--name-only", "--no-renames", "-z"),
                ("ls-files", "--others", "--exclude-standard", "-z"))
    return sorted({name for cmd in commands for name in
                   git(cwd, *cmd).stdout.split("\0") if name})


def _allowed_zones(zones):
    if not isinstance(zones, list) or not zones:
        raise WorktreeError("Ticket must declare an exact code zone")
    allowed = []
    for zone in zones:
        if not isinstance(zone, str):
            raise WorktreeError("Invalid zone type")
        value = zone.replace("\\", "/")
        parts = value.rstrip("/").split("/")
        if (not value or value.startswith("/") or
                any(p in ("", ".", "..") for p in parts) or
                any(c in value for c in "*?[]:\0") or value == ".git" or
                value.startswith(".git/")):  # .github/ is a legitimate zone
            raise WorktreeError("Unsafe or wildcard code zone: " + zone)
        allowed.append((value.rstrip("/"), value.endswith("/")))
    return allowed


def check_paths_in_zones(paths, zones):
    """Raise WorktreeError unless every path is in a zone and outside .git/.claude and both run folders."""
    allowed = _allowed_zones(zones)
    for name in paths:
        normalized = name.replace("\\", "/")
        pieces = normalized.split("/")
        if (not normalized or normalized.startswith("/") or
                any(p in ("", ".", "..") for p in pieces) or
                pieces[0].casefold() in PROTECTED_ROOTS):
            raise WorktreeError("Unsafe worker path: " + normalized)
        if not any(normalized == prefix or
                   (is_dir and normalized.startswith(prefix + "/"))
                   for prefix, is_dir in allowed):
            raise WorktreeError("Worker changed file outside declared zone: " + normalized)


def finalize(root, ticket, base, zones, passed, failed):
    """Host-owned Git commit after independently confirmed tests.

    Designed for sandboxed model workers that cannot write shared .git/worktrees.
    Never stages a file outside declared zones, never deletes untracked files,
    never runs tests on behalf of the user, and never silently modifies main.
    """
    root = repository(root)
    target = safe_target(root, ticket)
    if type(passed) is not int or passed < 1 or type(failed) is not int or failed != 0:
        raise WorktreeError("Independent successful test results N/0 are required")
    _allowed_zones(zones)
    if source_dirty(root):
        raise WorktreeError("Primary source checkout must be clean before finalization")
    if not target.is_dir() or target.is_symlink():
        raise WorktreeError("Executor worktree missing or redirected")
    expected = git(root, "rev-parse", "--verify", base + "^{commit}").stdout.strip()
    if git(target, "rev-parse", "HEAD").stdout.strip() != expected:
        raise WorktreeError("Executor HEAD already differs from planned base")
    if git(target, "rev-parse", "-q", "--verify", "MERGE_HEAD", check=False).returncode == 0:
        raise WorktreeError("Worktree has an unresolved Git merge")
    if git(target, "diff", "--check").returncode:
        raise WorktreeError("Worker diff contains whitespace errors")
    paths = changed_paths(target)
    if not paths:
        raise WorktreeError("No changed worker files to finalize")
    check_paths_in_zones(paths, zones)
    for name in paths:
        path = target / name.replace("\\", "/")
        if path.is_symlink() or (path.exists() and
                                not path.resolve().is_relative_to(target.resolve())):
            raise WorktreeError("Changed file escapes worktree")
    git(target, "add", "--", *paths)
    result = git(target, "commit", "-m", "Shopfloor " + ticket + ": validated worker changes",
                 check=False)
    if result.returncode:
        raise WorktreeError("Git commit failed; staged changes preserved for inspection")
    source = source_commit(root, ticket, expected)
    return {"ticket": ticket, "status": "finalized", "sourceCommit": source,
            "files": paths, "tests": {"passed": passed, "failed": failed}}


def land(root, ticket, base, zones, start_head=None, active_zones=None):
    """Cherry-pick exactly one clean, detached commit; leave main unchanged on conflict.

    The commit may touch only the ticket zones, never .git/.claude or a run folder.
    """
    root = repository(root)
    if interrupted_cherry_pick(root):
        raise WorktreeError("Git cherry-pick is interrupted; resolve or abort manually before landing")
    source = source_commit(root, ticket, base)
    existing = find_landing(root, source)
    if existing:
        return {"ticket": ticket, "status": "landed", "sourceCommit": source,
                "landedCommit": existing, "recovered": True}
    if source_dirty(root):
        raise WorktreeError("Main source checkout must be clean before landing")
    names = git(root, "diff-tree", "--no-commit-id", "--name-only", "-r", "--no-renames",
                "-z", source).stdout.split("\0")
    check_paths_in_zones([n for n in names if n], zones)
    try:
        import land_check
    except ImportError:
        land_check = None
    if land_check:                                    # та же проверка, что у `ap.py ticket NN land`, до cherry-pick
        report = land_check.preflight(str(root), start_head or base, base, list(zones), ticket, active_zones or {})
        if land_check.problems(report, ticket):
            raise WorktreeError("; ".join(land_check.problems(report, ticket)))
    commit = git(root, "cherry-pick", "-x", source, check=False)
    if commit.returncode:
        git(root, "cherry-pick", "--abort", check=False)
        details = (commit.stderr or commit.stdout or "unknown Git error").strip()[:900]
        raise WorktreeError("Landing failed; cherry-pick aborted: " + details)
    return {"ticket": ticket, "status": "landed", "sourceCommit": source,
            "landedCommit": git(root, "rev-parse", "HEAD").stdout.strip(),
            "recovered": False}

def remove(root, ticket, acknowledge_loss=False):
    root = repository(root)
    target = safe_target(root, ticket)
    if not target.is_dir():
        raise WorktreeError("Worktree missing")
    if git(target, "status", "--porcelain").stdout.strip():
        raise WorktreeError("Refusing to remove a worktree with uncommitted files")
    head = git(target, "rev-parse", "HEAD").stdout.strip()
    if not acknowledge_loss and git(root, "merge-base", "--is-ancestor", head, "HEAD", check=False).returncode:
        raise WorktreeError("Worktree commit is not an ancestor of main; acknowledge lost refs explicitly")
    git(root, "worktree", "remove", str(target))
    return {"ticket": ticket, "status": "removed"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["create", "status", "land", "recover", "remove"])
    parser.add_argument("ticket")
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--base", default="HEAD",
                        help="Base commit. Required (as SHA) for land.")
    parser.add_argument("--zone", action="append", default=[],
                        help="Ticket zone (repeat); required for land.")
    parser.add_argument("--acknowledge-loss", action="store_true")
    args = parser.parse_args()
    try:
        if args.action == "create":
            value = create(args.root, args.ticket, args.base)
        elif args.action == "status":
            value = status(args.root, args.ticket)
        elif args.action == "land":
            value = land(args.root, args.ticket, args.base, args.zone)
        elif args.action == "recover":
            value = recover(args.root, args.ticket, args.base)
        else:
            value = remove(args.root, args.ticket, args.acknowledge_loss)
        print(json.dumps(value, ensure_ascii=False, indent=2))
        return 0
    except (WorktreeError, OSError) as e:
        print(json.dumps({"status": "blocked", "error": str(e)}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    sys.exit(main())
