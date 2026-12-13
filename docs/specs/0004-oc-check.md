# Spec: `oc-check`, OpenCode preset verification against a manifest

- **Date:** 2026-12-13 (America/Cordoba)
- **Issue:** [#38](https://github.com/crisesarmiento/cstack/issues/38)
- **Status:** design C approved on 2026-12-13, not implemented. This pull request adds documentation only. Nothing is built, installed or launched here.
- **Authors:** product owner, reviewed by the repository owner

## 1. What it is

A small tool, `oc-check`, with these parts and a single source of truth:

1. **Manifest** (`manifest.toml`): the only file edited by hand for presets and projects. It declares machines, presets, task-type variants, projects and allowed providers. The user's billing declaration, `~/.config/cstack/billing.yaml` (outside this repository), is also edited by hand (§4.1).
2. **Generator** (`oc-check render`): produces, from the manifest, the `presets`/`preset` section of `~/.config/opencode/oh-my-opencode-slim.json` and the per-project `.opencode/oh-my-opencode-slim.json` pointers. By default it only shows the diff. It writes only with `--apply`, and always with a backup.
3. **Launch check** (`oc-check <dir> [task-type]`): validates that the generated files match the manifest and that `opencode debug agents` in that directory matches what is allowed. If not, it exits non-zero and the bot does not launch. If it matches, it writes one line to the log.
4. **Restart guard** (`oc-check restart-guard`): before the OpenCode service is restarted, it lists sessions and refuses if any is active.
5. **Optional extras**: `oc-check drift` compares preset and sha across machines. The jsonl log feeds the dashboard and the metrics (§6).

Ground rule: `oc-check` **never restarts anything and never launches anything**. It validates and writes its own log. Only `render --apply` writes config, and only with the owner's OK.

## 2. Why

- A wrongly resolved preset costs a whole round of work, and nobody sees it: the TUI sidebar shows the new preset while the service keeps running with the old models.
- Today the preset lives in three places (global json, per-project pointers, dashboard) and is edited by hand on each machine, so they drift apart. With the manifest there is a single copy to edit.
- The owner approves every config change: the generator shows the diff and does not apply it without the flag.
- Restarting the service cuts sessions, and CPU usage does not tell whether work is running. The rule needs to enforce itself rather than live as a warning in a profile.
- Without data on real usage, decisions cannot be made per project. The log gives cost per closed issue, retries, red CI and reverts (§6).

## 3. Where it lives

**The tool lives in cstack, as a new spec `docs/specs/0004-oc-check.md`. The manifest lives in a separate private repository. It is not a ticket inside spec 0003.**

Why not under spec 0003:

- Spec 0003 §1 says the launcher **never installs or edits OpenCode configuration**, loads **one configuration file per project**, with no `include` and no global defaults, and does not mix projects or clients. The generator and the single manifest break all three. Putting it there would force a change to the launcher contract.
- What they share: the launcher must call `oc-check` before sending the prompt. Spec 0003 §5.1 (verify agent and model with `sqlite` and the screen) gains, in the docs pull request, one line saying that `oc-check` runs first, and that §5.1 remains the second check on the session already created. It is a reference, not a merge.
- Same conventions as spec 0003 §6: issue and **docs-only** pull request first, installation by **exact tag**, Python standard library only, generic examples in the repository.

Why the manifest lives in a private repository and not in cstack:

- cstack is **public**. The manifest names client projects, paths and users per machine. cstack also has a check that rejects personal paths ([#30](https://github.com/crisesarmiento/cstack/issues/30)).
- It must be a git repository (history, `revision`, rollback with `git revert`). Decision: the real manifest lives in a **private, local git repository with no push**; pushing it anywhere is the owner's decision. cstack ships only a **generic example manifest** as a test fixture.
- It never stores secrets: `lint` rejects key names and values shaped like credentials.

Format: **TOML** (as in spec 0003; `tomllib` is in the standard library). A general YAML parser would need a third-party dependency, and the cstack rule is no third-party dependencies; `oc-check` parses only the small flat subset of YAML that `billing.yaml` needs, with the standard library, and rejects anything else as malformed (exit 10; §4.1). If the Python on the macOS machine lacks `tomllib` (3.11+), the owner decides (see §10).

## 4. Manifest

One versioned file: `schema = 1` (format; the tool refuses to read a higher one) and `revision` (an integer that increases on every change). The shape is indicative; the implementation fixes the exact names.

```toml
schema = 1
revision = 1

[machines.omarchy]            # machine names and users are examples: the real ones live only in the private repo
os = "linux"
user = "<user>"
slim_config = "~/.config/opencode/oh-my-opencode-slim.json"
service_match = ["opencode serve --service"]
[machines.mac]
os = "macos"
user = "<user>"
slim_config = "~/.config/opencode/oh-my-opencode-slim.json"
service_match = ["opencode-cli serve", "opencode serve --service"]

[presets.default-2026-12-13]
primary_agent = "orchestrator"
[presets.default-2026-12-13.roles.orchestrator]
model = "FILL_IN_VERIFIED_FREE_MODEL_ID"   # scalar only, no arrays (fallback chains); placeholder, not a real model id
skills_add = ["correct", "sharpen"]         # additive grants only; never skills = ["*"]
# ... oracle, fixer, explorer, designer; also orchestratorPrompt per role if present

# Task-type variants: PATCHES over the project's base preset, not full presets.
[variants.diseno]
description = "raises only the designer"
[variants.diseno.roles.designer]
model = "FILL_IN_VERIFIED_FREE_MODEL_ID"   # scalar only; placeholder, not a real model id

[variants.mecanico]
description = "everything cheaper"
# explicit patch per role, no magic

[variants.investigacion]
description = "the synthesis role must resolve to a specific verified-free route"
[variants.investigacion.require]
"<synthesis role>" = "FILL_IN_VERIFIED_FREE_MODEL_ID"   # placeholder; the role is confirmed by the owner (§10)

[projects.<project>]
paths = ["~/Projects/<project>", "~/orca/workspaces/<project>"]   # includes worktrees
preset = "default-2026-12-13"
allowed_providers = ["openrouter", "nvidia"]   # only providers the cost rules allow
free_routes = []                    # evidenced verified-free allowlist entries (openrouter/… or nvidia/…), with pricing URL, date and quote
deny = ["grok/*", "xai/*"]          # Grok never; plus per-project patterns
variants = ["diseno", "mecanico"]   # which variants are allowed in this project
machines = ["omarchy", "mac"]
```

Manifest rules:

- Only **2 or 3 variants**. `lint` fails if there are more than 3. There is no project × task matrix: a variant is a patch over *that* project's base preset.
- A variant only touches `model` (a single scalar route) and additive skill grants (`skills_add`) of roles that already exist. It never sets model arrays or `skills`. It adds no providers outside the project's `allowed_providers`.
- The generator materializes each used combination as a derived preset named `<base>--<variant>` inside the global json. Project pointers point to the base. A variant's pointer lives in the ticket's **worktree** (one ticket = one worktree), ignored through `.git/info/exclude`.
- Hard policy that `lint` and `check` always apply, following [`rules/cost-and-models.md`](../../rules/cost-and-models.md): Grok/xAI never; by default, only `openrouter/…` and `nvidia/…` routes listed in the evidenced verified-free allowlist (`free_routes`); naming is never evidence, so a `:free` suffix or any slug pattern is not treated as free; an API key or a catalog entry does not authorize spending. The manifest and the presets `render` generates keep rule 1 unchanged: scalar `model`, no model arrays, no paid fallback. A route from another provider is accepted by `check` only when the user declared that provider in their local billing declaration (§4.1); `lint` of the manifest itself stays on the default.
- No secrets: `lint` rejects keys such as `token`, `key`, `authorization` and values shaped like credentials. The tool never reads `auth.json`, `service.json`, `.env`, keys or tokens, and never prints Authorization headers.

### 4.1 Provider and billing policy

This policy applies to any user of `oc-check`. Decided by the owner on 2026-12-13 and recorded in [cstack #38](https://github.com/crisesarmiento/cstack/issues/38#issuecomment-7680567125).

1. **Default: rule 1, unchanged.** The default is [`rules/cost-and-models.md`](../../rules/cost-and-models.md) rule 1 exactly as written: only routes verified free at adoption time. Rule 1 keeps governing cstack's shipped presets and the `preset-policy` CI check. `billing.yaml` never relaxes rule 1 for shipped presets or CI. `rules/cost-and-models.md` intentionally does not describe the local `billing.yaml` exception, because rule 1 governs automatic chains in shipped presets and CI, which `billing.yaml` never relaxes (B9). This section is the single source of truth for the provider policy, which the launcher's pre-launch check also applies (spec 0003 §2).
2. **Per-user declaration.** The user declares providers in `~/.config/cstack/billing.yaml`, outside this repository and outside any project. It holds no secrets: only a provider name and a type, `subscription` or `paid-accepted`. It is a per-user local declaration, evaluated by `oc-check check` and by the launcher's pre-launch check (spec 0003 §2), which applies this same policy. Generic example:

   ```yaml
   # ~/.config/cstack/billing.yaml — generic example, no secrets
   providers:
     openai: subscription
     anthropic: paid-accepted
   ```

3. **`paid-accepted` is explicit.** When any entry of any role's chain uses a provider declared `paid-accepted`, `oc-check` prints one warning line on every launch saying that this chain costs money. The check still passes (exit 0) if everything else matches.
4. **Whole chain.** `oc-check` validates the whole chain of every role: the primary model and each fallback. A provider that is neither declared in `billing.yaml` nor a verified-free route stops the check with exit 12 (provider or policy). If a user's local preset has a chain, every entry is validated. This does not change rule 1 for shipped presets, where model arrays stay rejected.
5. **Missing file (decided).** If `billing.yaml` is missing, `oc-check` stops with exit 12, prints the path `~/.config/cstack/billing.yaml` and the exact line to paste, for example `providers: {}` (the strict default), and never asks interactively. This applies even when every route in the chain is verified free: an explicit declaration is always required, so the user's billing choice is recorded rather than assumed.
6. **The declaration is the user's word.** `oc-check` does not verify it, because it never reads `auth.json`. If you declare `subscription` and use a paid key, the check does not protect you.

Other rules that still apply: Grok/xAI is never allowed, declared or not (rule 3). `deny` patterns in the manifest still apply. A project's `allowed_providers` in the manifest lists the default providers; for `check`, it is extended by the providers that user declared in `billing.yaml`. Only declared providers outside the verified-free routes are accepted; nothing is inferred from a route name (rule 2).

Format note: `billing.yaml` is YAML by this decision. `oc-check` parses only the small flat subset of YAML it needs (comments, a `providers` mapping, and `name: type` lines) with the standard library, and rejects anything else as malformed with exit 10 (B6). See §10, question 7.

## 5. Interface

```
oc-check lint          --manifest <toml>
oc-check render        --manifest <toml> --machine <m> [--project <p>] [--task <variant>] [--apply] [--prune] [--accept-hand-edits]
oc-check <dir> [task-type] [--launcher <bot>] [--issue <id>] [--manifest <toml>]   # shortcut for: oc-check check
oc-check restart-guard [--override --reason "<text>"] [--manifest <toml>]
oc-check drift         --manifest <toml> [--against <other-machine-file>]
oc-check rollback      --file <path> [--apply]
oc-check report        [--since <date>] [--project <p>]      # read-only; outputs JSON for the dashboard
```

Exit codes (the implementation may adjust the numbers but must document them): 0 ok · 2 pending diff (`render` without `--apply`) · 10 manifest or config (including a malformed `billing.yaml`) · 11 the directory belongs to no project · 12 provider or policy · 13 the primary agent is not `orchestrator` · 14 model differs from the expected one · 15 generated file or pointer does not match the manifest · 16 could not determine (`debug agents` failed, timed out or the format is not recognized) · 20 restart-guard: there are active sessions · 21 invalid override · 30 render: unaccepted hand edits · 31 render: would remove a preset still referenced · 40 drift.

## 6. Acceptance criteria

Each one is verifiable by a test or by a command with observable output.

**Manifest**

- **M1.** `lint` exits 10 if a required field is missing, there is an unknown key, `schema` is higher than supported, there are more than 3 variants, or a variant references a role that does not exist.
- **M2.** `lint` rejects secrets (key names and values shaped like credentials), any Grok/xAI model, any model array, any route outside `openrouter/…` and `nvidia/…`, and any OpenRouter or NVIDIA route that is not in the evidenced `free_routes` allowlist. A `:free` suffix does not make a route acceptable. `lint` checks the manifest against the default (rule 1); the user's `billing.yaml` is evaluated by `check` (and by the launcher's pre-launch check, spec 0003 §2), never by `lint` (§4.1).
- **M3.** `lint` rejects a preset or variant that uses a provider outside `allowed_providers` of any project that uses it.
- **M4.** `revision` is required and cannot decrease relative to the stored state; if it decreases, `lint` fails with exit 10 (manifest or config).
- **M5.** A project declares the machines where it applies; rendering for another machine writes nothing for that project.

**Launch check** (`oc-check <dir> [task-type]`)

- **C1.** Resolves the project from the real path of the directory (worktrees included, with `realpath`). A directory that belongs to no project exits 11. There is no default preset.
- **C2.** The task type is optional; if missing, the base preset applies. A variant the project does not allow exits 12 (provider or policy) with a clear message. The **combination** of project + task type is validated.
- **C3.** Runs `opencode debug agents` in that directory, with its own timeout (the macOS machine has no `timeout` command). If it fails, times out or the format is not recognized, it exits 16. There is no fallback to reading only the files.
- **C4.** Exits 13 if the primary agent is not the expected one (`orchestrator`, never `build`).
- **C5.** Exits 12 if any model of any role comes from a provider that is not allowed, is in `deny`, or breaks the hard policy. It lists role, model and rule. "Allowed" follows §4.1: a verified-free route, or a provider the user declared in `billing.yaml`. The whole chain of every role is validated (B3).
- **C6.** Exits 14 if the primary model of any role differs from the one expected for that project and variant. The message shows expected vs. resolved.
- **C7.** Exits 15 if the pointer nearest to the directory or the generated global json does not match what the manifest would render (compares normalized content, not formatting).
- **C8.** If the pointer changed after the service cached that directory, `debug agents` shows the old models and the check exits 14. The message suggests restarting the service **after restart-guard**. It restarts nothing.
- **C9.** A research-type variant validates the manifest's `require` rule (the synthesis role resolves to the route the manifest requires). Otherwise it exits 14.
- **C10.** Runs `debug agents` and changes no config file. It only writes the log.
- **C11.** On success it prints one short line (project, variant, preset, models per role) and exits 0.

**Provider and billing declaration** (§4.1; `check`)

- **B1.** With no declared providers (`providers: {}`), only verified-free routes pass, exactly as rule 1.
- **B2.** `check` reads `~/.config/cstack/billing.yaml`. If it is missing, it exits 12, prints that path and the exact line to paste (for example `providers: {}`), and never prompts. A test checks that stdin is not read.
- **B3.** `check` validates the primary model and every fallback of every role. An undeclared provider that is not a verified-free route, in the primary or in any fallback position, exits 12 and names the role, the position (primary or fallback index) and the provider.
- **B4.** A provider declared `subscription` or `paid-accepted` is accepted for that user's local presets. A type other than those two exits 12 and names the provider and the invalid type.
- **B5.** If any chain entry uses a `paid-accepted` provider, `check` prints exactly one warning line per launch saying the chain costs money, and exits 0 if everything else matches. `subscription` alone prints no cost warning.
- **B6.** A malformed `billing.yaml` (syntax error, a top-level key other than `providers`, `providers` not a mapping, duplicate provider, or a value that is not a string) exits 10 (manifest or config) with a message naming the problem. It never falls back to the default.
- **B7.** `billing.yaml` with secrets (keys such as `token`, `key`, `authorization`, or credential-shaped values) exits 10. `check` never reads `auth.json` to confirm a declaration.
- **B8.** Grok/xAI stays rejected with exit 12 even if declared in `billing.yaml`.
- **B9.** The billing declaration changes nothing for cstack's shipped presets or the `preset-policy` CI check, which keep rule 1 unchanged.

**Restart guard** (`oc-check restart-guard`)

- **R1.** Discovers the `serve` processes according to the machine's `service_match` (Linux, and both on the macOS machine) and lists the TUIs and sessions attached to each one, with directory, session id and last activity.
- **R2.** Does not use CPU as a signal. A session is **active** if it has an open turn or a running tool, or wrote something in the last 30 minutes (configurable). If a session's state cannot be determined, it counts as active.
- **R3.** With any active session it exits 20 and lists which ones. It never restarts anything: it only allows (0) or refuses.
- **R4.** It can only be bypassed with `--override --reason "<text>"`. Without a reason it exits 21. The override is logged with the reason.
- **R5.** With only attached, inactive sessions, it exits 0 but lists them (see §10, question 3).
- **R6.** Read-only: it does not read `service.json` or `auth.json`. To learn the state it uses `ps`, the OpenCode CLI and `sqlite3 -readonly` on `opencode.db`.
- **R7.** Works on Linux and macOS without `timeout` or external dependencies.

**Generator** (`oc-check render`)

- **G1.** Without `--apply` it shows the unified diff per file and writes nothing. It exits 2 if there are differences and 0 if there are none.
- **G2.** It replaces only the `presets` and `preset` keys of the global json. **All other keys are kept** with their value and order, including any Slim adds in the future.
- **G3.** Idempotent: running it twice in a row with `--apply` produces **zero diff** the second time and creates no other backup.
- **G4.** With `--apply` it first writes a backup next to the file (`.bak-oc-check-<date>`) and writes atomically (temporary file and `rename`). If the backup fails, it does not write.
- **G5.** Hand edits: it stores in its state (`~/.local/state/oc-check/`) the sha and a copy of what it last rendered. If the current file differs from that, it **first shows those edits** (diff between what was rendered and what is there) and exits 30. It continues only with `--accept-hand-edits` after showing them. With no previous state, it treats the file as hand-edited and shows the full diff.
- **G6.** Presets that are in the file and not in the manifest: it lists them as "extra" and **does not delete them** unless `--prune` is given. It never removes a preset that a known pointer still references (for example `sol-default-2026-11-22` in a project's worktree): it exits 31.
- **G7.** Pointers: it creates or updates `.opencode/oh-my-opencode-slim.json` with `{"preset": "..."}` and adds `.opencode/` to the worktree's `.git/info/exclude` (without duplicating the line). It writes nothing outside the project paths in the manifest.
- **G8.** Variants: it generates the derived preset `<base>--<variant>` by applying the patch over the project's base. The result is a complete, valid preset. A variant applies only to projects that allow it.
- **G9.** Per-machine differences: paths, user and `service_match` come from `[machines.*]`. If `$USER` does not match the manifest's user for `--machine`, it refuses.
- **G10.** If the global json has comments or a format the generator cannot rewrite without losing them, it refuses and says so (it does not lose them silently). The real format is confirmed with the captured file.
- **G11.** `rollback --file <path>` shows the diff against the latest backup and, with `--apply`, restores it (also atomically). It never deletes backups.
- **G12.** No command restarts the service. On apply it prints the reminder: restart only after `restart-guard`.

**Drift** (optional, last slice)

- **D1.** `drift` compares active preset, sha of `presets` and manifest `revision` between this machine's state and another's (exported file or path reachable over Tailscale). If they differ, it exits 40 and shows which keys.
- **D2.** Read-only. It ignores path and user differences declared per machine in the manifest.

**Log**

- **L1.** Each run of `check`, `restart-guard`, `render --apply` and `rollback --apply` appends **one** JSON line (success, failure or override). The line is written with a single `write` in append mode, so two concurrent processes do not interleave it.
- **L2.** Schema (`schema = 1`); all fields present, `null` if not applicable:
  - `ts` (RFC 3339 with offset), `machine`, `event` (`check` | `restart-guard` | `render` | `rollback` | `drift`), `result` (`ok` | `fail` | `override`), `exit_code`, `reason` (short code and text), `launcher` (bot or `manual`), `dir`, `project`, `task_type`.
  - `issue`: `{"tracker": "github" | "jira", "id": "<n or key>"}` or `null` if unknown. Jira uses keys like `PROJ-123`.
  - `preset` (resolved), `preset_sha`, `manifest_revision`, `manifest_sha`, `opencode_version`, `slim_version`, `agent_primary`, `models` (per role: the resolved model and the full validated chain, primary plus fallbacks), `duration_ms`, `override_reason`.
- **L3.** Location: `$XDG_STATE_HOME/oc-check/` or `~/.local/state/oc-check/`, one file per month (`log-YYYY-MM.jsonl`), directory 0700 and files 0600. Append-only; the tool never edits or deletes lines.
- **L4.** The log contains no prompts, no config file contents, no secrets and no headers. `reason` is sanitized. A test verifies this with a token-like string in the environment.
- **L5.** If the log cannot be written, `check` **fails** (nothing is launched without a trace) with a clear message. `restart-guard` only warns in that case.
- **L6.** Each line carries `machine` so a future collector can join the files from the machines without overwriting them. How they are collected is out of scope.
- **L7.** `oc-check report` reads the log and returns JSON for the dashboard without depending on anyone filling it in by hand.
- **L8.** If the directory is not related to an issue, `issue` is `null` and the line is still accepted. It tries to infer it from `--issue` and, if missing, from the worktree name following the project's pattern (no guessing: if there is no pattern, `null`).

**Metrics** (depend on the log; computed in `report`, last slice)

- **K1.** **Cost per closed issue**, not per merged PR (splitting work into more PRs does not improve it). Numerator: cost of **all** sessions attributed to the issue (any PR, retry or discard), taken from `opencode.db` read-only and cross-referenced with the log lines (`dir`, `issue`, times). Denominator: issues closed in the period, according to the tracker. Sessions without an issue are reported separately, not distributed.
- **K2.** **Retries** per issue: successful launches for the same issue beyond the first, plus `check` failures counted separately.
- **K3.** **Red CI** per issue: failed CI runs on the issue's PRs (read with `gh`). **Reverts** per project: revert commits or PRs whose target belongs to that issue's PRs.
- **K4.** All metrics are reported **per project** and per task type. When data is missing (for example no issue), the field says "no data", not zero.
- **K5.** The **issue value (1 to 3) is set by the owner**, never by a bot. `oc-check` does not write it, does not infer it, and the log schema has no field for it.

**Tests and delivery**

- **T1.** Parser tests use **real captured outputs** of `opencode debug agents` on the Linux machine (2.4.5) and the macOS machine (2.5.1), sanitized and without secrets. If the format is not recognized, the test fails.
- **T2.** Render and guard tests use temporary directories; none touches the real config or real processes.
- **T3.** Python standard library only; minimum version confirmed against both machines.
- **T4.** Docs match code: README, CHANGELOG and messages state the same rules, texts and numbers.

## 7. Edge cases (product)

- **Cached service:** changing the pointer does not change what runs until a restart. The check detects it (C8) and points to the guard; it does not restart.
- **TUI closed with an old session:** closing the Orca tab does not stop the session (`POST /session/<id>/abort` returned 405). The guard lists sessions by process and by database, not by tab.
- **Two services on the macOS machine** (the one from OpenCode.app and the one from `~/.opencode/bin`): both are listed. Restarting one can cut sessions of the other.
- **Retired but still referenced preset** (old worktree pointer): it is not deleted (G6).
- **Variant changed with an open session in the same directory:** the service caches per directory. A variant is set when the worktree is created, before the first session. Changing it later requires a restart, and therefore the guard.
- **Nearest pointer wins:** a pointer in a subdirectory overrides the project's. The tool reports which one won.
- **macOS without `timeout`, different Python, paths with spaces, `~` vs absolute path, symlinks:** all covered with `realpath` and tests.
- **Two bots launching at once:** atomic append to the log and no shared state that can be overwritten.
- **Slim touches the global json** (for example a new key in a future version): it is kept (G2).
- **`debug agents` output changes with a new version:** it fails with 16, it does not pass by mistake. Slim 3.0.9 and future OpenCode versions require recapturing fixtures.
- **Manifest with a machine that does not exist or a disconnected machine:** `drift` and `render` warn and continue with the others.
- **A frequent override** is a sign that the rule is wrong: `report` counts overrides by reason.
- **Missing `billing.yaml`:** `check` stops with exit 12 and prints the path and the line to paste; it never asks (B2).
- **Unknown billing type** (for example `free` or `paid`): exit 12 (B4).
- **Undeclared provider in a fallback:** the primary is fine but a fallback uses an undeclared, non-free provider; exit 12, naming the fallback position (B3).
- **`paid-accepted` in the chain:** one warning line per launch; the launch is not blocked by the warning (B5).
- **Malformed `billing.yaml`:** exit 10, no fallback to the default (B6).
- **Declared `subscription` with a paid key:** not detected; the declaration is the user's word (§4.1 point 6).
- **Possible improvements:** automatic `drift` when a TUI starts, a `cstack-launch` hook that calls `oc-check` on its own, and a dashboard notice when a project has gone days without checks.

## 8. Delivery in small slices (each ends in a PR ready for review)

One parent issue and one slice per PR, in this order:

- **P0** docs: `docs/specs/0004-oc-check.md`, the reference line in spec 0003 §5.1 and the generic example manifest. No code.
- **P1** capture real outputs on both machines (with the owner's OK) and sanitized fixtures.
- **P2** manifest schema and `lint`.
- **P3** `check`, the billing declaration (§4.1) and the log.
- **P4** `restart-guard`.
- **P5** `render` (diff, backup, apply, rollback, variants).
- **P6** `drift`.
- **P7** `report` and metrics.

## 9. Out of scope

- Restarting the service, launching agents, opening PRs, merging, or changing a model on its own.
- Choosing models or deciding presets (the owner decides; the product owner proposes).
- **The issue value (1 to 3): set by the owner, never by a bot.**
- Collecting logs across machines and the dashboard design (the dashboard reads the log or `report`; it is built separately).
- Other agents (Codex, Claude Code) and plugins other than Slim.
- Reading provider quota or cost through an API.
- A full project × task-type matrix: at most 3 variants.
- Phase 2 (§11): not implemented with this issue.

## 10. Open questions

1. **Variants:** confirm the three variants (`diseno`, `mecanico`, `investigacion`). Phase-based names such as `explore-plan`, `implement` and `review-fix` were left out because they are phases, not patches over the preset.
2. **Research:** which role does the synthesis, the orchestrator or the oracle? That is where a specific verified-free route is required.
3. **Attached, inactive sessions only** (no turn and no write in 30 minutes): should the guard let them through with a warning, or block them too? Warning is recommended, so the override does not become routine.
4. **Python on the macOS machine:** if it lacks `tomllib`, TOML with a fixed minimum version, or JSON for the manifest? TOML with a fixed minimum is recommended.
5. **Manifest repository:** private and local, with no remote and no push; its location is decided in [#38](https://github.com/crisesarmiento/cstack/issues/38).
6. Failed launches also write a log line, so error and retry rates are available; logging only successes is the alternative.
7. **`billing.yaml` format:** YAML needs a parser, and cstack uses the standard library only. Options: accept only the small subset `oc-check` needs with a minimal standard-library reader (recommended), or use TOML (`billing.toml`) like the manifest.

## 11. Phase 2 (do not implement yet)

**Optional `design-variant` label on the issue**, for design exceptions.

- A domain expert sets it only when needed: the UI reviewer on UI issues, the 3D reviewer on 3D issues.
- It chooses among **at most 2 design variants per project**, those the manifest declares for that project. **Without the label, the project's base variant applies.**
- The owner can change it on the issue; what the owner sets takes precedence.
- `oc-check` validates that the label is a declared variant allowed for the project (otherwise it exits 12, provider or policy). The log adds `design_variant` and `chosen_by` (expert, owner or base), to know who chose what.
- **Start condition:** it starts only when the baseline measurement and the comparison of the candidate designer models show that the choice matters.
- **Exit condition:** if after a few issues it does not beat the base variant, it is removed (label, validation and log fields).
- It changes nothing above: the v1 log schema does not reserve these fields, and no bot reads the label until the owner approves this phase.
