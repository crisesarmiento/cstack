# Spec: shared code-agent launcher (`cstack-launch`)

- **Date:** 2026-12-01 (America/Cordoba)
- **Issue:** [#25](https://github.com/crisesarmiento/cstack/issues/25) (original design); [#27](https://github.com/crisesarmiento/cstack/issues/27) (OpenCode TUI startup-race workaround); [#51](https://github.com/crisesarmiento/cstack/issues/51) (session leftovers check as a preflight precondition)
- **Status:** proposal, not implemented. This pull request adds documentation only. Nothing is built, installed or launched here.
- **Authors:** Tuner (tools) and Lead (engineering flow)

## 1. What it is

A shared CLI (`cstack-launch`) plus a skill (`launch-agent`) that every bot uses, with **one configuration file per project**.

It takes a prompt that is already approved and already saved (that save is outside the launcher), checks its integrity and the owner's explicit OK, copies it to `prompts.dir`, creates the branch and worktree in Orca, launches the agent, verifies the result and leaves evidence. After it has verified that the session is `working`, the skill moves the ticket to "in progress".

It never:

- launches without the owner's OK on that exact prompt (sha256 plus an approval record that expires after 24 hours);
- merges, `git push`es to the base branch, pushes to the prompt store, or force-pushes;
- loads more than one config file per run, or mixes projects or clients;
- stores or reads secrets;
- chooses paid models or Grok on its own;
- installs or edits OpenCode or Orca configuration;
- creates directories outside its own state folder (it does not create `prompts.dir`);
- moves the ticket to "in review" or "done", opens pull requests, or reviews them;
- stops, kills or signals any process, or deletes a run manifest, including when the session leftovers check (§4.1) finds something: it stops and asks the person.

The owner decides and orders each merge, one at a time. One ticket = one worktree = one branch = one pull request.

## 2. Agents, models and machines

v1 agents: OpenCode via Orca. The agent id (`opencode` or another shim) and the binary name (`orca` / `orca-ide`) are **per-machine config values**. Step 5 fails (exit 12) if that id does not appear in `orca agent installed --json`. Other agents (Codex, Claude, and so on) are out of scope for v1.

Model: by default **`--model` is not passed**. It is passed only if the project config sets `agent.model` (and optionally `agent.effort`). While §5.1 is in force, an OpenCode TUI launch never passes `--model`, even if the config names one. Policy, checked by `lint` and again just before launch:

- Grok never joins automatic chains.
- Provider policy: the launcher's pre-launch check applies the same policy as `oc-check`, defined in [spec 0004 §4.1](0004-oc-check.md#41-provider-and-billing-policy), which is its single source of truth. By default ([rule 1](../../rules/cost-and-models.md)) only OpenRouter and NVIDIA routes verified free and recorded in the evidenced allowlist are allowed; a `:free` suffix is not evidence that a route is free. Providers the user declared in `~/.config/cstack/billing.yaml` are allowed according to their type (`subscription` or `paid-accepted`). cstack's shipped presets and CI are unchanged.
- An API key or a catalog entry does not authorize spending.
- An empty `policy.model_allowlist` means the default model only.

Default surface: `terminal` (`--surface` exists in Orca 1.4.284). The launcher records what Orca reports; it does not assume the requested surface was used.

Typical machine roles:

- One machine is the control plane and runs work projects (`scope = work-*`).
- Another runs personal projects (`scope = personal`).
- Operating a personal project from the control plane requires `orca.host = "environment:<name>"` and **Tailscale only**. If the address cannot be determined, the run fails closed. Until that environment exists, the personal config does not list the control-plane machine in `allowed_machines`.

`orca.bin` and `agent.id` have no global default: they come from that project's file.

## 3. Isolation and schema

One file per project, outside the consumer repos and outside cstack:

- config: `~/.config/cstack-launch/<scope>/<project>.toml`
- state: `~/.local/state/cstack-launch/<scope>/<project>/<TICKET>.json`

The command is always invoked with `--config <path>`. No `include`/`extends`, no global defaults, no directory scanning. `lint` rejects secrets (key names and credential-shaped values), references to another `project` in `flow` or `tracker`, and an `origin` that does not match `allowed_remote_prefix` **after normalizing SSH and HTTPS** (host, owner and repo are compared; `git@host:org/repo.git` is equivalent to `https://host/org/repo.git`).

The only examples that belong in this repository are the two generic ones below. Real configs stay on the machine that uses them.

### 3.1 Personal example

`~/.config/cstack-launch/personal/example-personal.toml`

```toml
schema = 1
scope  = "personal"
project = "example-personal"

[isolation]
allowed_remote_prefix = "git@github.com:example-org/"
allowed_roots = ["~/Projects/example-personal", "~/orca", "~/.local/state/cstack-launch/personal"]
allowed_machines = ["linux-workstation"]

[repo]
path        = "~/Projects/example-personal"
base_branch = "develop"
orca_repo_id = "path:~/Projects/example-personal"    # "id:<repoId>" is also accepted
branch_pattern = "{type}/{issue}-{slug}"             # e.g. feat/12-short-name; in this personal example, never "feature/"
worktree_pattern = "{issue}-{slug}"                  # e.g. 12-short-name

[orca]
bin  = "orca-ide"                                    # per-machine value
host = "local"
worktrees_root = "~/orca/workspaces/example-personal"
min_version = "1.4.284"
setup = "inherit"

[agent]
id = "opencode"                                      # per-machine value
surface = "terminal"

[policy]
model_allowlist = []
require_no_merge_clause = true

[prompts]
dir  = "~/orca/workspaces/example-personal"          # configurable; must already exist. The launcher does not create it.
name = "example-personal-{issue}-prompt.md"

[vault]
enabled = false                                      # a typical personal project does not use a prompt store

[flow]
issue_source = "github"
type_map = { feature = "feat", bug = "fix", chore = "chore", test = "test", docs = "docs", refactor = "refactor" }
slug_rule = "^[a-z0-9]+(-[a-z0-9]+)*$"               # lowercase ASCII, digits, hyphens; max 40
approver = "owner"
approval_channels = ["widget", "chat"]
approval_ttl_h = 24
pr_base = "develop"
pr_draft = false                                     # lint rejects true
merge_method = "squash"                              # informational; the launcher never merges
merge_by = "owner"                                   # lint rejects any other value
re_review_owner = "Lead"
ci_gate = "CI green on the same head commit"
preconditions = ["issue-open", "ready-label", "decision-taken", "no-open-pr"]
[flow.reviewers]
code = "Reviewer"

[tracker]
kind = "github"
on_launch = "link+transition"
project_owner = "example-org"
project_number = 1
status_field = "Status"
status_on_launch = "In Progress"
resolve_ids = true
```

### 3.2 Work example (generic client)

`~/.config/cstack-launch/work-example/example-app.toml`

```toml
schema = 1
scope  = "work-example"
project = "example-app"

[isolation]
allowed_remote_prefix = "git@example.com:example-client/"
allowed_roots = ["~/Projects/example-app", "~/orca", "~/.local/state/cstack-launch/work-example"]
allowed_machines = ["laptop"]

[repo]
path        = "~/Projects/example-app"
base_branch = "development"
orca_repo_id = "path:~/Projects/example-app"
branch_pattern = "feature/{ticket}-{slug}"
worktree_pattern = "{branch}-wt"

[orca]
bin  = "TO BE CONFIRMED"                             # per-machine value; do not assume a name
host = "local"
worktrees_root = "~/orca/workspaces/example-app"
min_version = "1.4.284"
setup = "inherit"

[agent]
id = "opencode"                                      # the real id is set in that machine's config
surface = "terminal"

[policy]
model_allowlist = []
require_no_merge_clause = true

[prompts]
dir  = "~/orca/workspaces/example-app"               # configurable; must already exist
name = "{ticket}-prompt-opencode.md"

[vault]
enabled = true
mode    = "verify"                                   # read-only: commit and push are a prior step
path    = "~/Projects/example-vault"
subdir  = "prompts"
branch  = "main"                                     # never the code repo's base branch

[flow]
issue_source = "jira"
slug_rule = "^[a-z0-9]+(-[a-z0-9]+)*$"
approver = "owner"
approval_channels = ["widget", "chat"]
approval_ttl_h = 24
pr_base = "development"
pr_draft = false
merge_by = "owner"
[flow.reviewers]
code = "Reviewer"

[tracker]
kind = "jira"
on_launch = "link+transition"
project_key = "PROJ"
status_field = "Status"
status_on_launch = "In Progress"
```

Branch and worktree names are **per project**. The bot that requests the launch builds `{type}` (via `type_map`) and `{slug}`; the script only validates them (`slug_rule`: `a-z`, digits, hyphens, maximum 40, no leading or trailing hyphen). `{issue}` is the issue number; `{ticket}` is the work-tracker key. A pull request without an issue does not go through this launcher.

## 4. Interface and approval

```
cstack-launch lint   --config <toml>
cstack-launch plan   --config <toml> --ticket <T> --slug <s> [--type <type>]
cstack-launch run    --config <toml> --ticket <T> --slug <s> [--type <type>]
                     --approved-sha256 <hex> --approval-ref "<record>"
                     [--preflight-ref "<evidence>"] [--tracker-ack "<evidence>"]
                     [--resume] [--dry-run]
cstack-launch status --config <toml> --ticket <T>
```

`lint`, `plan` and `status` are read-only. `plan` prints the sha256, sha12, branch, worktree, agent, model and the preconditions as a checklist.

`--approval-ref` format (`run` validates it; exit 20 on failure):

```
ok=owner; channel=widget; date=2026-12-01T16:55-03:00; ticket=example-personal#12;
sha12=ab12cd34ef56; branch=feat/12-short-name; base=develop; agent=opencode; model=default;
relay=Lead; quote="A: yes, launch it"
```

Rules: `ok` equals `flow.approver`; `channel` is in `flow.approval_channels`; `sha12` is a prefix of the real sha256; `ticket` matches; `quote` is non-empty; `date` is not in the future and is no older than `approval_ttl_h` (24 hours); `branch` / `base` / `agent` / `model` match what is about to run. A different hash for the same ticket requires a new OK (exit 21).

`--preflight-ref` stores in the ledger the evidence of preconditions the skill already ran, including the session leftovers check of §4.1; the script **does not** re-check them. `--tracker-ack` closes the tracker step on `--resume` when the skill has already executed it and re-read the ticket.

**v1 limit:** the script cannot prove that the owner wrote the OK. The control is the verbatim quote in the ledger, the hash and the 24-hour window, which can be audited against the chat. A later version could ask for a confirmation in the owner's terminal, or a signature; that is a separate decision. Private keys would not be read.

### 4.1 Preflight precondition: session leftovers check

Issue [#51](https://github.com/crisesarmiento/cstack/issues/51). Before the first `run`, the skill runs [`scripts/session-leftovers`](../../scripts/session-leftovers) from the project repository. It is read-only: it sends no signal to any process, and it does not write or delete anything. Rules, categories, thresholds and exit codes: [session hygiene rules](../../rules/session-hygiene.md).

- Exit `0`: the precondition passes. `--preflight-ref` records it, for example `session-leftovers: exit=0; date=2026-12-30T14:40-03:00; worktree=<path>; idle_hours=4`.
- Exit `1` (leftovers found) or `2` (the check could not complete): the launcher **stops and asks the person**. It never stops a process, deletes a manifest or cleans up by itself, and an exit `2` is never treated as a pass.
- After the person answers, either they clean up and the skill re-runs the check until exit `0`, or they explicitly accept the leftovers. In that case `--preflight-ref` records the exit code and the quote, for example `session-leftovers: exit=1; accepted-by=owner; quote="<verbatim>"`. The ledger keeps what the person decided; the launcher does not decide.
- The script does not re-check this evidence (see above). Delivery: L4 (§6).

## 5. Steps (summary)

Each step has a pre-check (against live state), an action and a post-check. If the post-check fails, the run stops: it does not retry on its own, and it deletes nothing.

0. Config, isolation, policy, slug. `prompts.dir` must already exist.
1. Prompt sha256 plus `approval_ref` validation.
2. If `vault.enabled`: only `mode = "verify"` (read the remote blob). Typical personal projects leave this off. Commit and push are a **prior step**, done by whoever stores the prompt, never by the launcher.
3. Copy to `prompts.dir` if the destination is missing or already has the same hash.
4. `git fetch` of the base branch; store `base_sha`.
5. Orca reachable, version at least the minimum, agent installed, and Tailscale for a non-local host.
6. Idempotency: existing branch / worktree / session → create, resume, `noop`, or stop.
7. Create the worktree and start the agent. For the OpenCode TUI, follow §5.1: launch with no `--prompt` and no `--model`; send the approved prompt only after a read-only check that agent and model match the preset. On GitHub projects, also `--issue <n>`. Other agents keep the previous shape: `worktree create` with `--branch`, `--base-branch`, `--no-parent`, `--agent`, `--surface`, `--prompt <text>` (not a file path), and no `--model` unless the config sets one.
8. Worktree HEAD equals `base_sha`, requested branch, session `working`.
9. The script only records the Orca comment (and `--issue` on GitHub) and emits a **tracker plan**. The skill executes that plan through the bot's connector: always on launch, only after `working`, and only moving the status field to "in progress". Then `run --resume --tracker-ack`. If this fails, the agent is already launched: it is not launched again.

`--prompt` is text (confirmed in Orca 1.4.284). System limits, not live-tested: Linux `MAX_ARG_STRLEN` is 128 KiB per argument; macOS uses `ARG_MAX` (typically 1 MiB for argv + environment). An 11–17 KB prompt fits. `lint` warns above about 100 KB. The on-machine test belongs in the dry-run pilot, with approval. For the OpenCode TUI, the prompt is not passed at process start; see §5.1.

### 5.1 Temporary: verify agent and model before sending the prompt (OpenCode 2.2.7 through at least 2.4.3)

When `oc-check` exists ([spec 0004](0004-oc-check.md), [#38](https://github.com/crisesarmiento/cstack/issues/38)), it runs before this verification; §5.1 remains the second check on the session already created.

OpenCode 2.2.7 through at least 2.4.3 has a known TUI startup race ([anomalyco/opencode#63192](https://github.com/anomalyco/opencode/issues/63192), also reported from Orca-hosted terminals in [#64057](https://github.com/anomalyco/opencode/issues/64057)). When the TUI is started with `--prompt`, it can create the session before plugins have finished loading agents and providers. `agent.list` then holds only the built-ins, so the TUI falls back to `build` and the first available model (often a free catalog model). The session's agent and model are fixed at creation and are not corrected when the full list arrives. The configuration is not at fault: `default_agent` and the preset resolve correctly once the server has settled. A fix is proposed in [pull request #63256](https://github.com/anomalyco/opencode/pull/63256) and is not merged as of 2026-12-01. OpenCode 2.4.3 does not list a fix in its changelog, so every machine on those versions is exposed.

Until a released OpenCode version contains that fix, a v1 OpenCode TUI launch (a new worktree or an agent in an existing one) follows this sequence. This step is temporary. It is removed, with the owner's OK, once a released OpenCode version includes the fix.

1. Launch the OpenCode TUI **without `--prompt` and without `--model`**. For a new worktree, `worktree create` still takes `--branch`, `--base-branch`, `--no-parent`, `--agent`, `--surface` and, on GitHub projects, `--issue`; it does not take `--prompt` or `--model`. For an existing worktree, use `agent launch` with the same restriction. The full-screen TUI in OpenCode v2 does not accept `--agent` (see [anomalyco/opencode#53728](https://github.com/anomalyco/opencode/issues/53728)), so the launcher cannot pin the agent on the command line.

   `--model` must not be passed even if `agent.model` is set. Orca's model-selection path starts a throwaway server, takes the first primary agent in that (possibly still partial) list, and writes the chosen model onto it through `OPENCODE_CONFIG_CONTENT`. That can pin the model onto `build` and bypass the preset.

2. Check read-only that the agent and model match the project's preset (the configured `default_agent`, typically `orchestrator`, and that agent's model). Two checks, polled for a short window after launch (the server needs a couple of seconds to finish loading):

   - `sqlite3 -readonly` on the OpenCode database (its path is a per-machine config value; the default is `~/.local/share/opencode/opencode.db`), reading `agent` and `model` from `session_v2` where `directory` equals the worktree path and `time_created` is greater than the launch time, newest first.
   - The live terminal screen (for example `orca terminal read --screen`), which shows the agent and model in the TUI footer.

   The session row may only appear when the first prompt is sent. If no row exists yet, rely on the screen and re-check the row after step 3. If `session_v2` or the expected columns (`directory`, `time_created`, `agent`, `model`) do not exist, treat the check as **not confirmed** and fail closed (exit 54): do not treat a missing schema as a pass.

3. Only when those checks show the expected agent and the preset's model, re-hash the prompt text that is about to be sent and compare it to `approval_ref` (the same sha256 already checked in step 1). If they do not match, abort (exit 21): do not send. If they match, send that exact text (for example `orca terminal send --text … --enter`). A later retry uses this same approved text. Then re-read `session_v2`: the first assistant message must use the same agent and model. If the row was missing before the prompt, this is the first time it can be confirmed.

4. If the agent is the built-in `build`, or the model is any model other than the preset's, do not send the prompt. Close **only that new tab**, confirm the OpenCode process for that worktree has exited, and retry with `orca agent launch` on the **existing** worktree (never another `worktree create`), at most three attempts in total. A failed attempt may leave an empty session row; it is left alone. After the third failure the run **fails closed** (exit 54) and reports: it does not fall back to `build`, does not send the prompt, and does not keep retrying.

This does not change model policy (§2). It does not install or edit OpenCode or Orca configuration.

Idempotency: one ledger per ticket, plus re-checking the real world. A rerun detects an existing worktree or session and does `noop`, resumes, or stops (exit 41/42). It never deletes, never overwrites a file that has a different hash, and never resends the prompt because of silence. `plan` / `--dry-run` write nothing.

Exit codes:

| Code | Meaning |
| --- | --- |
| 0 | OK |
| 10 | config |
| 11 | isolation |
| 12 | model or agent policy |
| 20 / 21 | approval or hash |
| 30 | vault verify |
| 31 | copy |
| 40 | fetch |
| 41 | collision |
| 42 | unknown state |
| 50 | Orca / Tailscale |
| 51 | create |
| 52 / 53 | post-check |
| 54 | agent or model not confirmed (OpenCode TUI, after three attempts) |
| 60 | tracker (agent already launched) |
| 70 | forbidden-operation guard |

## 6. Where it lives

This design lives in **cstack**, under three conditions: (1) first an issue and a **docs-only** pull request; (2) in that pull request, only generic examples like those in §3 — no real config, no client names; (3) implementation later, and only if the owner asks for it by ticket, installed from an **exact tag**, with no third-party dependencies (Python, standard library only).

Pins: Orca and OpenCode by exact version on each machine (`min_version` 1.4.284); the launcher installs nothing; any future third-party piece is pinned to a tag or SHA of the official repository.

Delivery plan (small issues, each with a ready pull request):

- L0 — this docs issue and pull request
- L1 — schema and `lint`
- L2 — `approval_ref`
- L3 — branch/worktree names and slug
- L4 — preflight, including the read-only session leftovers check as a precondition (§4.1); its result is stored in `--preflight-ref`
- L5 — skill and tracker
- L6 — ship the §3 generic example TOML files in the repo as lint fixtures; L0 only documents them. Real configs stay local
- L7 — dry-run pilot (includes a `--prompt` size-ceiling test, with machine approval)
- L8 — real pilot on a small ticket
- L9 — optional: terminal confirmation or signature

## 7. Still to confirm

- Orca binary name on the Mac, and whether `opencode2` is still installed there.
- Exact JSON field names of a launch, and the `working` session state, in orca-ide 1.4.284 (these are observed in the dry-run pilot).
- How `orca environment list --json` reports the address used for the Tailscale check.
- The real `--prompt` size ceiling on the machines (same test, with approval).
- A work project's intended merge method, when the project has not documented it yet.

Flags already confirmed in Orca 1.4.284 (on a Linux workstation, read-only): `--branch`, `--surface`, `--model`, `--effort`, `--prompt` as text, `--repo path:…`, `--issue`, and `worktree set --workspace-status` with `todo`, `in-progress`, `in-review`, `completed`.
