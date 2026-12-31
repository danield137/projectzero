# Contributing

Thanks for your interest in Project Zero! This document covers the architecture, code style, and quality gates to follow when contributing.

## Getting Started

```bash
git clone https://github.com/danield137/projectzero.git
cd projectzero
uv sync --all-groups
```

## Project Structure

This is a **uv workspace** monorepo with two packages:

- **`packages/tigen/`** (`tigen`) — standalone ECS simulation engine
- **`packages/zero/`** (`projectzero`) — the life simulation built on tigen

The dependency is one-way: `zero → tigen`. The engine has no knowledge of the simulation.

## Architecture (ECS)

The codebase follows the **Entity Component System** pattern:

- **Entities** — unique integer identifiers, nothing more. The ID of a removed entity is never used again.
- **Components** — pure data (`slots=True` dataclasses). No logic. Single responsibility.
- **Systems** — all logic lives here. Stateless. Batch processing via `update(time)`.

## Coding Style

| Rule | Convention |
|------|-----------|
| Formatter | Ruff (120 line length) |
| Imports | StdLib → Third-party → Project (absolute imports, sorted by isort) |
| Naming | `PascalCase` classes, `snake_case` functions/vars |
| Docstrings | Google-style. No top-level module docstrings. |
| Type hints | Strict, Python 3.13+ syntax |

### Performance Guidelines

- **Hot paths** (main loop): prioritize speed over readability. Use NumPy if needed. No defensive `None` checks — crash or sanitize upstream. Avoid O(N) lookups inside loops.
- **Non-hot paths**: prioritize readability.

### Design Principles

- Avoid circular references
- Avoid dynamic attribute patching
- Design data structures as if a borrow checker exists (Rust-transferable patterns)
- If a design isn't clear-cut, present at least 3 options with pros/cons

## Quality Gates

Before submitting changes, make sure everything passes:

```bash
# Format
make format

# Lint + type check
make check

# Tests
make test
```

All three must pass cleanly.

Every pull request runs the same checks, plus tigen's tests on Python 3.14, a short simulation run, and a speed comparison with `main`. The comparison fails if a benchmark needs over 10% more CPU time. To run it yourself:

```bash
git worktree add ../main $(git merge-base HEAD origin/main)
(cd ../main && uv sync --all-groups)
uv run python -m perf.compare ../main
git worktree remove --force ../main
```

## Testing

- **Framework**: pytest
- **Structure**: Arrange → Act → Assert
- **Rule**: Prefer adding tests to existing files over creating new ones
- **Debugging**: Assume the test is broken before assuming the code is

## Releasing tigen

1. Raise the version in a pull request, and merge it:

   ```bash
   uv version --package tigen --bump minor  # or patch
   ```

2. About a minute later, once the checks have passed, the [Release run](https://github.com/danield137/projectzero/actions/workflows/release.yml) waits for Daniel's approval: open it, click **Review deployments**, then **Approve and deploy**. A version on PyPI can't be replaced, so this is the last chance to stop.
3. The run publishes the package to [PyPI](https://pypi.org/project/tigen/) and tags the commit, for example `v0.6.0`.

Merging anything else doesn't release anything.

If a release doesn't finish:

- **Something was down:** choose **Re-run failed jobs**. The release continues where it stopped. If the package isn't on PyPI yet, it asks for approval again.
- **It fails again, or the checks found a real problem:** merge a new version, together with the fix if it needs one.
- **You don't want to publish it:** click **Reject**. If you change your mind within 30 days, choose **Re-run failed jobs**. After that, it takes a new version.

An unfinished release has a branch, for example `unfinished-release-v0.6.0-1a2b3c4`. Only delete it if you won't finish that release.

PyPI knows this setup by two names: the file `release.yml` and the environment `pypi`. If you rename either one, change it in [tigen's settings on PyPI](https://pypi.org/manage/project/tigen/settings/publishing/) too. The [decision record](docs/adr/release/2026-12-29-publish-tigen-from-github.md) explains why it works this way.

## Roadmap

See [ROADMAP.md](ROADMAP.md) for the milestone plan. If you're looking for something to work on, the current milestone and any unchecked items there are fair game.
