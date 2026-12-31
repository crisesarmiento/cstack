# Changelog

All notable changes to cstack are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- Prompt template `templates/PROMPT.md` with a Delegation section: no subagents by default; split only independent parts, naming each part, why it is independent and how results are merged, so the owner approves the split with the prompt; diagnose shared-cause symptoms first in one agent. Linked from the README adoption steps.
- Session hygiene: `rules/session-hygiene.md` (run manifest `.agents/run-manifest`, shutdown of only what the manifest lists after checking start time and command, and the closing line `Quedó corriendo: nada` or `Quedó corriendo: X (por qué)`), the read-only `scripts/session-leftovers` check (never kills or modifies anything; exit 0, 1 or 2) with isolated fixture tests run in CI on Linux and macOS, `.agents/run-manifest` in `.gitignore`, and the check as a preflight precondition in spec 0003 §4.1 (result kept in `--preflight-ref`; spec 0003 is still a proposal) ([#51](https://github.com/crisesarmiento/cstack/issues/51)).
- Worktree credential rule in the agent permission rules: a Git worktree
  separates working directories and branches, not credentials, environment
  variables or shared CLI authentication, and it does not relax rule 1, which
  requires explicit human approval for every push and every merge. Rule text
  only; the README and the context template say the same
  ([#49](https://github.com/crisesarmiento/cstack/issues/49)).
- Design for the bot-team playbook: proposal only, documentation, no implementation. Adds spec 0005, which defines the `playbook/` structure, the rule format with its four enforcement values (`architecture`, `ci`, `test`, `written`), the pull request and changelog policy, and the contract of `checks/check-playbook-format.py` ([#40](https://github.com/crisesarmiento/cstack/issues/40)).
- Design for the privacy guard in CI for the bot-team playbook: proposal only, documentation, no implementation. Adds spec 0006, which extends `checks/check-no-personal-paths.py` with generic patterns (blocking in `playbook/`, warning elsewhere, keeping the current personal-path block across the repository) and an optional local denylist kept outside the repository ([#41](https://github.com/crisesarmiento/cstack/issues/41)).
- Design for `oc-check`, a tool that verifies OpenCode/oh-my-opencode-slim presets against a manifest: proposal only, documentation, no implementation. Adds spec 0004, including its provider and billing policy (§4.1, the user's local `billing.yaml` declaration), a one-line reference in spec 0003 §5.1, and aligns the spec 0003 §2 provider policy with spec 0004 §4.1 ([#38](https://github.com/crisesarmiento/cstack/issues/38)).
- Mechanical CI checks for personal paths in tracked files and pinned consumer
  skill locks, contents, modes and relative symlinks, with offline regression
  fixtures and documented local commands
  ([#21](https://github.com/crisesarmiento/cstack/issues/21)).
- Writeup of the v0.1.0-pilot.1 results in Londinium (D-199), including later
  runs and the remaining validation gaps
  ([#8](https://github.com/crisesarmiento/cstack/issues/8)).
- Third-party skill install rule: official repository only, pin to a tag
  or commit SHA, read `SKILL.md` and bundled scripts before installing,
  agents propose and a human approves, and record the source and pin
  ([#22](https://github.com/crisesarmiento/cstack/issues/22)).
- Design for a shared code-agent launcher (`cstack-launch` CLI and
  `launch-agent` skill): proposal only, documentation, no implementation
  ([#25](https://github.com/crisesarmiento/cstack/issues/25)).
- Temporary OpenCode TUI launch step (2.2.7 through at least 2.4.3):
  verify agent and model before sending the prompt
  ([#27](https://github.com/crisesarmiento/cstack/issues/27)).

### Changed

- `correct` now requires merging rather than rebasing an already-pushed branch
  when integration is authorized, plus a PR evidence checklist covering commands,
  exit codes, results, linked issues, UI screenshots when applicable, matching
  local/remote head SHAs, and validation of new data/configuration keys
  ([#21](https://github.com/crisesarmiento/cstack/issues/21)).
  The integration authorization is reverted by #33; the PR evidence checklist
  is retained.

### Fixed

- `correct` no longer authorizes merging when a separate task permits it,
  following spec 0002. A mechanical CI check rejects skill instructions or
  conditional authorizations to merge, with offline regression fixtures
  ([#33](https://github.com/crisesarmiento/cstack/issues/33)).

## [0.1.1] - 2026-11-22

### Added

- Agent-agnostic shell permission rules: exact-command allows without wildcards,
  interactive verification, dated OpenCode evidence and explicit consumer
  responsibilities; no automated permission enforcement yet
  ([#10](https://github.com/crisesarmiento/cstack/issues/10)).
- Agent-agnostic rule that only the orchestrator runs verification; delegated
  specialists change code and report back, with Londinium pilot evidence and
  no automated enforcement
  ([#12](https://github.com/crisesarmiento/cstack/issues/12)).
- Context template line: open pull requests ready for review, never as drafts,
  because reviews run once when the PR opens
  ([#14](https://github.com/crisesarmiento/cstack/issues/14)).

### Changed

- Promoted `VERSION`, `cstack.json` and the install examples to `0.1.1`
  ([#16](https://github.com/crisesarmiento/cstack/issues/16)).

## [0.1.0] - 2026-11-21

### Added

- One checklist containing the eight implementation principles adapted from
  pstack 0.15.46, with applicability and concrete failure signals.
- Cost and model policy with preset, CI and bot enforcement responsibilities.
- An oh-my-opencode-slim 3.0.7 preset template with role intent, additive skill
  grants and project-filled model placeholders.
- A short project context template and relative `CLAUDE.md -> AGENTS.md` guidance.
- A pinned POSIX installer, relative Claude skill links and a version/tag/commit
  lock file, with dependency-free CI coverage.

### Changed

- Promoted `VERSION` and `cstack.json` from the pilot to `0.1.0`.
- Documented both pinned install paths, consumer adoption and the remaining
  pilot validation gaps from [#8](https://github.com/crisesarmiento/cstack/issues/8).

## [0.1.0-pilot.1] - 2026-11-21

Pre-release for the first pilot run. It is not the full v0.1.0 described in
[#1](https://github.com/crisesarmiento/cstack/issues/1): principles, cost rules,
presets and the installer are still missing.

### Added

- `correct` skill: find recurring repository mistakes and prevent them
  structurally ([#6](https://github.com/crisesarmiento/cstack/pull/6)).
- `sharpen` skill: make a task prompt deeper, not longer
  ([#6](https://github.com/crisesarmiento/cstack/pull/6)).
- `verify-template` skill: generate a project's own `verify-<app>` skill, with
  an illustrative feature map example
  ([#6](https://github.com/crisesarmiento/cstack/pull/6)).
- CI check that fails if any file under `skills/` names a model or model vendor
  ([#6](https://github.com/crisesarmiento/cstack/pull/6)).
- MIT license and attribution to pstack 0.15.46
  ([#5](https://github.com/crisesarmiento/cstack/pull/5)).
- Specs 0001 (structure and versioning) and 0002 (first skills).

[Unreleased]: https://github.com/crisesarmiento/cstack/compare/v0.1.1...HEAD
[0.1.1]: https://github.com/crisesarmiento/cstack/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/crisesarmiento/cstack/compare/v0.1.0-pilot.1...v0.1.0
[0.1.0-pilot.1]: https://github.com/crisesarmiento/cstack/releases/tag/v0.1.0-pilot.1
