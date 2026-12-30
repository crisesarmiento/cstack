# Session hygiene rules

- **Status:** rule text from [issue #51](https://github.com/crisesarmiento/cstack/issues/51).
  The read-only checker [`scripts/session-leftovers`](../scripts/session-leftovers)
  is shipped; everything else here is rule text that no tool enforces.
- **Scope:** any coding agent that starts long-lived processes: development
  servers, bundlers and their workers, watchers, emulators, simulators and
  other agent sessions. OpenCode in Orca is the observed case; other launchers
  and agents follow the same rules.

## Why

Finishing an agent's turn does not stop the processes it started. Neither the
launcher nor the worktree manager stops the session's process group, some
processes detach from the terminal, and nobody owns the shutdown. Observed
leftovers: a bundler with nine workers from another worktree, an old
`opencode --auto` session, four iOS simulators, and an `opencode --auto`
outside the worktree manager still alive after about 10.5 hours. An end-to-end
run on that state failed (4/13) and passed (13/13) after a cold start. **That
the leftovers caused the failures is not proven.**

## Run manifest

Each worktree has at most one manifest: `.agents/run-manifest`, relative to the
worktree root. It is local state and is never committed.

Format: UTF-8, JSON Lines, one entry per line, blank lines ignored.

```json
{"pid": 48213, "start": "2026-12-30T14:31:07Z", "command": "node node_modules/.bin/vite --port 5173", "worktree": "/work/app-wt-12", "purpose": "dev server for the e2e run"}
```

| Field | Rule |
| --- | --- |
| `pid` | Positive integer. |
| `start` | The process start time in UTC, `YYYY-MM-DDTHH:MM:SSZ`, computed as now minus `ps -o etime=`. |
| `command` | Exactly the output of `ps -ww -o args= -p <pid>`. Never put secrets in a command line. |
| `worktree` | Absolute path of the worktree root that started it. A relative path makes the manifest invalid (rule 3). |
| `purpose` | Short free text: why the process exists. |
| `keep` | Optional boolean, default `false`. `true` marks a process left running on purpose (rule 4). |

Start times match when they differ by at most **5 seconds** (`ps` has
one-second resolution). The command must match exactly.

## Rules

### 1. Register every long-lived process

Right after starting a process that outlives a single command, append one entry
to the worktree's manifest. Register each worker or child you know of; do not
rely on a parent's shutdown to stop them. Short commands that exit on their own
are not registered.

### 2. Shut down only what the manifest lists, after verifying identity

At the end of the task, stop only processes listed in **your own worktree's**
manifest. Before signalling any entry, read the live process and compare:

1. the PID exists;
2. its start time matches the entry (within 5 seconds);
3. its command equals the entry's `command`.

Only when all three match, stop that exact PID (`SIGTERM`, wait about 10
seconds, then `SIGKILL` if it is still the same process). If the PID is gone,
drop the entry. If the PID exists but the start time or command differs, the
PID was **recycled**: never signal it, and report it. Never discover and stop
processes that are not in the manifest, never signal a process group or a
process by name, and never stop a process that belongs to another worktree,
active or deleted, or to another session in the same repository.

When every entry is handled, delete your own manifest file. Keep the entries of
anything you did not stop.

### 3. A manifest you cannot trust stops everything

If the manifest cannot be read, is not valid UTF-8, or has an entry that does
not match the format, report it and shut nothing down. Do not repair or delete
it: a person decides.

### 4. A server left on purpose is reported, not stopped

A server the person asked to keep running stays up. Keep its entry in the
manifest with `"keep": true` and say so in the report (rule 6).

### 5. Processes without a manifest entry are only listed

An emulator or simulator the person opened by hand, a process from another
worktree, an old agent session, or an occupied development port is never
stopped by the agent. It is listed in the report and the person decides.

### 6. Close the report

The final report ends with exactly one of these lines (kept in Spanish on
purpose, because the report is read by the person):

- `Quedó corriendo: nada`
- `Quedó corriendo: X (por qué)`, with one `X (por qué)` per remaining process:
  PID, short command, and the reason (left on purpose, recycled PID, unreadable
  manifest, not mine).

### 7. A crash leaves the manifest

If the agent stops before closing, its manifest stays. The next preflight
reports it, and the person decides what to do with it.

### 8. Check before you launch

Before starting a new session, run `scripts/session-leftovers` (read-only). If
it exits with a code other than `0`, stop and ask the person; never clean up on
your own. When a launcher is used, this check is a precondition of the
launcher's preflight; see
[spec 0003 §4.1](../docs/specs/0003-code-agent-launcher.md#41-preflight-precondition-session-leftovers-check).

## The checker: `scripts/session-leftovers`

Python 3 standard library and system tools (`ps`, `git`, `ss` or `lsof`,
`uname`, and `xcrun` on macOS). Linux and macOS. **Strictly read-only**: it
sends no signal to any process (not even signal 0), and it does not write,
delete or modify any file, including manifests. It prints leftovers and exits.

```sh
scripts/session-leftovers [--worktree PATH] [--idle-hours N] [--ports P1,P2,...] [--ignore-pid PID]
```

| Exit code | Meaning |
| --- | --- |
| `0` | Nothing found. |
| `1` | Leftovers found. Output lists each as a `FINDING category=...` line. |
| `2` | The check could not complete (usage error, not a Git worktree, or a required tool failed) and found nothing. A failed check is never a pass. |

What it lists, by `category`:

| Category | What | Rule |
| --- | --- | --- |
| `manifest` | Every entry of `.agents/run-manifest` in this and every other worktree of the repository (`git worktree list`), with a `state`: `alive-match` (same PID, start time and command), `pid-reused` (PID exists but start time or command differs), `gone` (no such PID), or `corrupt` (the file cannot be trusted). `scope` is `current` or `other`. | A manifest that is still there is a leftover or an active session; either way it is listed. |
| `other-worktree` | Processes whose command line names the path of another worktree (longest path wins; `scope=other` for an existing worktree, `scope=deleted` for one that no longer exists). | Listed only. |
| `opencode-idle` | `opencode` sessions idle for **N hours or more**. Matched command lines: `opencode` or `opencode2`, with or without a directory, or `node` / `bun` (leading flags allowed; `bun run` allowed) followed directly by a script named `opencode` or `opencode2`, optionally ending in `.js`, `.mjs` or `.cjs`, such as `node opencode`, `bun run /opt/x/opencode` or `node /opt/x/opencode.js`. A launcher flag that takes a value (for example `--import x`) is not parsed, so such a session is not matched. | See below. |
| `port` | A process listening on a development port. | Listed only. |
| `bundler` | `node`, `bun`, `deno`, `npm`, `npx`, `yarn` or `pnpm` processes running Metro, React Native, Expo, Vite, webpack, `next dev`, `nodemon`, `jest-worker` or a `--watch` flag. | Listed only. |
| `emulator` | `emulator` or `qemu-system-*` started with `-avd` or an `@name`. | Listed only. |
| `simulator` | macOS only: booted devices from `xcrun simctl list devices booted`, and the Simulator app. On Linux this check is skipped, without error, and `SKIP simulators (not macOS)` is printed. | Listed only. |

Thresholds and names (the README states the same):

| Item | Value |
| --- | --- |
| Idle threshold **N** | **4 hours** (`--idle-hours`). A chosen threshold, below the observed 10.5-hour case; it was not measured. |
| Idle time | Now minus the later of the process start and the last modification of its terminal device. A process without a terminal counts from its start. This is a proxy for activity, not a measurement. |
| Development ports | 3000, 3001, 4200, 5173, 8081, 19000, 19001, 19002 (`--ports` replaces the list). |
| Start-time tolerance | 5 seconds. |
| Manifest path | `.agents/run-manifest` |

**The active session is not hidden by guesswork.** Only the checker's own
process, its parent chain (the shell and the agent that ran it), and PIDs passed
explicitly with `--ignore-pid` are left out of the process categories. Nothing
is excluded by name, path or worktree, so a real leftover in the same worktree,
including another `opencode`, is still listed. Ports and manifests are never
excluded.

**Command lines are redacted.** Values after secret-like words (`token`,
`secret`, `password`, `key`, `auth`, `cookie`, and similar), bearer tokens,
credentials in URLs and well-known token shapes print as `[REDACTED]`, and each
command is cut at 200 characters. This is best effort: do not put secrets in
command lines.

## What cstack enforces and what the adopter must do

**What cstack enforces.** The checker is read-only and CI-tested on Linux and
macOS with synthetic fixtures (`scripts/test-session-leftovers.py`). No hook,
launcher or runtime guard registers processes, runs the shutdown, or stops an
agent that skips the manifest. Rules 1 to 7 are rule text only.

**What the adopter must do.**

- State the rules in the project's `AGENTS.md` and the orchestrator's prompt.
- Add `.agents/run-manifest` to the project's `.gitignore`. Never commit it.
- Run `scripts/session-leftovers` before starting a session, and stop and ask
  when it exits non-zero.
- Tell agents to close each report with the line in rule 6.
