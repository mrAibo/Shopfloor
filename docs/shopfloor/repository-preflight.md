# Project-independent, read-only Git preflight

Shopfloor provides a non-mutating repository diagnostic. Use it before creating an
isolated ticket worktree, especially when attaching Shopfloor to **any existing
project**. It is not a migration tool and does not change project source.

```powershell
py -3 C:\path\to\Shopfloor\skills\shopfloor\tools\repo_doctor.py --root C:\path\to\project
```

Or, from the Shopfloor checkout, invoke `py -3 skills/shopfloor/tools/repo_doctor.py --root <repository-root>`.

The command produces JSON (exit 0 for basic Git readiness, exit 2 when blocked)
and does **not** create state, run tests, start agents, stage changes, stash,
reset, clean, commit or modify `.gitignore`. It reports only aggregate
staged/unstaged/untracked/conflict counts, never filenames or contents.

It checks that you selected the exact Git root, a valid base commit exists,
source files (excluding the Shopfloor runtime ledger) are clean, the isolated
worktree location is ignored by Git and no redirecting symlink/junction occupies
the default worktree path.

The `can_prepare_worktree` result checks basic prerequisites only: it is **not**
permission to prepare a particular ticket, proof of a healthy build, or a
guarantee that a particular worktree name is available. `worktrees.create`
performs its own final checks.

For a blocked source checkout, **review the changes yourself** and decide
which files belong in a scoped commit; Shopfloor must never stage all files,
discard untracked data or quietly switch the source baseline. In a repository
with no first commit, make a deliberately reviewed initial baseline first.

The standalone diagnostic never executes language-specific test scripts.
For trusted strict ticket acceptance, the published `v2.3.0` supports pinned
Python unittest only. Post-release `main` also offers a **limited offline Cargo
integration-test verifier** for standalone dependency-free Rust crates: see
[Cargo verification](trusted-cargo-tests.md). Detecting `Cargo.toml`,
`package.json` or `go.mod` does not itself prove the project is supported.
JavaScript/TypeScript, Go, complex Cargo workspaces and arbitrary test
commands remain unverified; lint and build success do not attest acceptance.

This facility belongs to Shopfloor itself; no other product's work plan or
application-specific requirements are imported by running it.
