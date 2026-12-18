# Spec: privacy guard in CI for the bot-team playbook

- **Date:** 2026-12-18 (America/Cordoba)
- **Issue:** [#41](https://github.com/crisesarmiento/cstack/issues/41) (B of the bot-team playbook series: A [#40](https://github.com/crisesarmiento/cstack/issues/40), B [#41](https://github.com/crisesarmiento/cstack/issues/41), C [#42](https://github.com/crisesarmiento/cstack/issues/42), D [#43](https://github.com/crisesarmiento/cstack/issues/43))
- **Status:** scope and decisions approved by the repository owner on 2026-12-18, not implemented. This pull request adds documentation only. Nothing is built or installed here.
- **Decision:** [cstack #40, decision comment](https://github.com/crisesarmiento/cstack/issues/40#issuecomment-7846714704) (2026-12-18 13:32 ART)
- **Authors:** product owner proposal, written by the engineering lead

## 1. What it is

An extension of [`checks/check-no-personal-paths.py`](../../checks/check-no-personal-paths.py) (or a sibling check in the same workflow) that blocks personal and client data in `playbook/`, using **only generic patterns** in the repository and an **optional local denylist that is never committed**.

## 2. Why

cstack is **public** and installable by anyone. **If the guard listed the names of the owner's clients, projects or accounts in order to block them, the check itself would publish them.** So the list of concrete names must live outside the repository.

Today `check-no-personal-paths.py` finds absolute home paths (under `/home` and `/Users`) in tracked files and symlink text, and rejects sensitive file names without reading them. Its diagnostics show file and line, never content. The new guard **extends** it and reuses [`checks/mechanical_common.py`](../../checks/mechanical_common.py); it does not duplicate it.

## 3. Decisions

Decided by the repository owner on 2026-12-18 and recorded in the [decision comment on #40](https://github.com/crisesarmiento/cstack/issues/40#issuecomment-7846714704):

1. **Location:** the playbook lives in `playbook/`, separate from `rules/`.
2. **Language:** the playbook is in English; issues and local layers use each team's language.
3. **Earlier mentions and scope:** existing mentions of the owner's own pilot project stay. The new generic patterns **block** in `playbook/` and **warn** in earlier files, **without lowering** the current personal-path block (`/home` and `/Users` prefixes), which stays a failure across the whole repository.
4. **Denylist:** local only for now, at a path outside the repository given by an environment variable or a flag (for example `~/.config/cstack/privacy-denylist.txt`). If that file ever becomes tracked, CI fails. A pull request checklist item is added. No GitHub Actions secret.
5. **Version:** the playbook follows the same `vX.Y.Z` version as cstack.

## 4. Design

### 4.1 Generic patterns, versioned in the repository

These patterns reveal nobody:

| Kind | Pattern | Notes |
| --- | --- | --- |
| Email | `local@domain` with a real-looking domain | Allowed: reserved example domains `example.com`, `example.invalid`, `users.noreply.github.com`, and `git@github.com`. |
| Ticket-like key | `[A-Z][A-Z0-9]{1,9}-[0-9]+` | Allowed technical terms (`UTF-8`, `SHA-256`, `ISO-8601`, `RFC-2119`, `HTTP-2`, and the rest of an explicit list) and the placeholder `PROJ-123`; also `KEY-0000` (preset fixture). Public issue references such as `owner/repo#123` are not tickets. |
| UUID | `8-4-4-4-12` hex | Ids of bots or chats. |
| Home path | the current HOME_PATH regular expression | Keeps its current behaviour and scope (§4.4). |
| `~/...` path | tilde path inside `playbook/` | Only in `playbook/`. |
| Internal or private URL | hosts ending in `.local`, `.internal`, `.corp`, `.lan`, or private IP addresses | |
| Webhook URL | the shapes listed in §4.1.1 | The diagnostic names the kind only. |

### 4.1.1 Webhook URL shapes (first slice)

In the first slice the check matches these shapes. The examples are synthetic: every token is a placeholder, and none is a real value.

| Service | Shape | Synthetic example |
| --- | --- | --- |
| Slack incoming webhooks | `hooks.slack.com/services/` followed by three path segments | `https://hooks.slack.com/services/<SEGMENT>/<SEGMENT>/<TOKEN>` |
| Discord webhooks | `discord.com/api/webhooks/` or `discordapp.com/api/webhooks/`, followed by an id and a token | `https://discord.com/api/webhooks/<ID>/<TOKEN>` |
| Microsoft Teams incoming webhooks | a host ending in `.webhook.office.com`, followed by a path | `https://<TENANT>.webhook.office.com/webhookb2/<ID>/IncomingWebhook/<TOKEN>/<ID>` |
| Generic webhook path | a path segment `webhook` or `webhooks` followed by a long token segment (at least 16 characters of letters, digits, `-` or `_`) | `https://example.com/webhooks/<LONG-TOKEN>` |

- A URL matches regardless of scheme casing; host matching is case-insensitive.
- The shapes match by host and path structure, so the synthetic examples above, whose tokens are placeholders, have that structure too. They appear only in this spec, outside `playbook/`, where a match is a warning, not a failure.
- Other webhook forms are not matched in the first slice; adding one is a change to this list, with its fixture.

### 4.2 Local denylist, outside the repository

- A plain text file, one term per line, outside the checkout. Example location: `~/.config/cstack/privacy-denylist.txt`.
- Located by an environment variable (for example `CSTACK_PRIVACY_DENYLIST`) or a flag (for example `--denylist PATH`). The flag wins over the variable.
- Run by the maintainer on their machine. It is never versioned, and it is not stored as a GitHub Actions secret (decision 4).
- Matching is case-insensitive, on whole words where the term is a word.
- The denylist file is never printed, copied into the repository, or written to logs.

### 4.3 Tracked denylist

- If a file with the denylist name (by default `privacy-denylist.txt`) is tracked anywhere in the repository, the check fails.
- If the configured denylist path resolves inside the repository and that file is tracked, the check fails.
- This blocks the case where someone adds the denylist "so that CI can use it".

### 4.4 Scope and modes

| Where | Existing home-path block | New generic patterns | Local denylist |
| --- | --- | --- | --- |
| `playbook/` | blocks (as today) | **blocks** | **blocks** when configured |
| Rest of the repository | **blocks, unchanged, across the whole repository** | warns only | not applied |

Warnings do not change the exit code. They are printed with the same diagnostic format, prefixed `warning:`.

### 4.5 Diagnostics without leaking

- Format: `<file>:<line>: <kind>`, for example `playbook/rules/BT-001-example.md:12: possible ticket key`, or `...: matches local denylist, entry 3`.
- Never the matched text, and never the denylist term.
- File paths are shown as `ascii()`, as today. A file path is not printed if the path itself is the finding; in that case the diagnostic says "file name" and gives the kind.
- Missing denylist: the check runs the generic patterns and prints one line saying the local denylist was not configured.

### 4.6 Pull request checklist

`playbook/RULE-FORMAT.md` (from [#40](https://github.com/crisesarmiento/cstack/issues/40)) gets a checklist item for pull requests that touch `playbook/`:

- [ ] Reviewed by hand for proper names of people, clients, projects, bots and accounts.
- [ ] The local denylist was run on the maintainer's machine, or the pull request says it was not.
- [ ] No denylist file is part of the change.

## 5. Interface and exit codes

```
python3 -B checks/check-no-personal-paths.py [--repo PATH] [--denylist PATH]
```

| Exit | Meaning |
| --- | --- |
| 0 | No blocking finding. Warnings may have been printed. |
| 1 | At least one blocking finding (as today), a tracked denylist file, an unreadable denylist path that was configured, or the repository could not be read. |

A configured denylist path that does not exist or cannot be read fails closed (exit 1) with a diagnostic that names the problem, not the content. No denylist configured at all is not an error (§4.5).

## 6. Coordination with #30, #31 and #32

These open issues touch the same check. This spec **coordinates** with them and does **not** absorb them without a decision:

- [#30](https://github.com/crisesarmiento/cstack/issues/30): `/home/<user>` at end of line, inside file names, and Windows paths are not detected. If #30 is fixed first, this guard starts from that state. Otherwise the home-path pattern stays as it is today, and the guard does not change it.
- [#31](https://github.com/crisesarmiento/cstack/issues/31): the local check reads the working copy instead of the index. The guard keeps whatever behaviour the check has when it is implemented.
- [#32](https://github.com/crisesarmiento/cstack/issues/32): `token.env` and `secrets.sh` are not treated as sensitive. The guard reuses the sensitive-file handling of `mechanical_common.py` as it is.

## 7. Acceptance criteria

Each criterion becomes at least one test; CI runs them on every pull request.

- **P1** A personal email, a ticket-like key, a UUID or an internal URL inside `playbook/` fails CI, with file, line and kind, without showing the content.
- **P2** Allowed technical terms and example emails do not fail.
- **P3** With the local denylist configured, a denylist term inside `playbook/` fails the check, and the message does not show the term.
- **P4** Without a local denylist, the check still runs the generic patterns and says the denylist was not configured.
- **P5** If the local denylist file is tracked in git, the check fails.
- **P6** `git grep` on `master` and on the pull request history finds no client or project names in the check, its fixtures or its documentation. Fixtures use invented names.
- **P7** Fixtures for each pattern, each allowed term and the local denylist.
- **P8** Does not duplicate `check-no-personal-paths.py`: reuses `mechanical_common.py` and its sensitive-file handling.
- **P9** README and CHANGELOG describe exactly what is detected and what is not ("doc = code", with a table in the pull request).
- **P10** The existing home-path block still fails across the whole repository, including outside `playbook/`.
- **P11** New generic patterns outside `playbook/` print a warning and exit 0 when nothing else fails.
- **P12** Existing mentions of the owner's own pilot project are unchanged.

## 8. Test cases

| Case | Expected |
| --- | --- |
| Personal email in `playbook/` | exit 1, kind "email", no content |
| `someone@example.com`, `git@github.com` in `playbook/` | exit 0 |
| Ticket-like key in `playbook/` | exit 1, kind "possible ticket key" |
| `UTF-8`, `SHA-256`, `PROJ-123`, `KEY-0000` in `playbook/` | exit 0 |
| `owner/repo#123` in `playbook/` | exit 0 |
| UUID in `playbook/` | exit 1, kind "UUID" |
| `~/notes/...` in `playbook/` | exit 1, kind "tilde path" |
| Internal host or private IP URL in `playbook/` | exit 1, kind "internal URL" |
| Slack, Discord, Teams or generic webhook URL (§4.1.1) in `playbook/` | exit 1, kind "webhook URL" |
| Webhook documentation page without a token, such as `https://example.com/webhooks` | exit 0 |
| Any new generic pattern outside `playbook/` | warning, exit 0 |
| An absolute home path under `/home` or `/Users` anywhere | exit 1, as today |
| Denylist term in `playbook/`, denylist configured by env | exit 1, "matches local denylist, entry N", term not printed |
| Same, denylist configured by flag | same result; flag wins over env |
| No denylist configured | exit 0 if nothing else fails, one "not configured" line |
| Configured denylist path missing or unreadable | exit 1, problem named, no content |
| `privacy-denylist.txt` tracked | exit 1 |
| Denylist term that appears in a diagnostic test | test asserts the term is absent from the output (existing `hidden` support in `checks/test-mechanical-checks.py`) |

All fixtures use invented names and reserved example domains.

## 9. Edge cases

- **The local denylist leaked by the pull request itself:** someone adds the denylist "so that CI can use it". P5 blocks it.
- **CI logs:** GitHub masks secrets, but not if they are transformed. That is one reason the denylist is not a secret, and the diagnostic never prints the term.
- **Pull requests from forks:** they run only the generic patterns, and the checklist covers the rest.
- **False positives:** `UTF-8`, `HTTP-2`, `SHA-256`, `KEY-0000` (preset fixture) and `PROJ-123` (placeholder in spec 0004) already appear in the repository and look like ticket keys. The allowed list must be explicit, which is why blocking starts only in `playbook/`.
- **Public issue references** such as `owner/repo#123`: not tickets, must not fail.
- **Hashed or encoded names in the list:** no hashes of short names in the repository; they can be tested by dictionary.
- **Anonymized evidence that is too vague:** not a CI problem; the pull request review covers it.
- **History:** if data entered and was deleted later, it stays in history. Cleaning history is out of scope; the guard prevents new entries.

## 10. Verification

- Fixtures in CI, through the `paths` suite of `checks/test-mechanical-checks.py` or a new suite in the same file.
- A control `git grep` in the pull request for client and project names, using a local list that is not committed.
- "Doc = code" table in the pull request.

## 11. Delivery

One issue, one branch, one small pull request per slice, opened ready for review. Suggested slices:

1. Generic patterns in `playbook/` (block) and elsewhere (warn), keeping the home-path block unchanged.
2. Local denylist, tracked-denylist failure, and the pull request checklist item.

Pull requests use `Refs #41`; only the last one uses `Closes #41`.

## 12. Out of scope (non-goals)

- Rewriting existing mentions outside `playbook/`.
- Cleaning history.
- Resolving [#30](https://github.com/crisesarmiento/cstack/issues/30), [#31](https://github.com/crisesarmiento/cstack/issues/31) and [#32](https://github.com/crisesarmiento/cstack/issues/32).
- A GitHub Actions secret for the denylist.
- Detecting proper names by pattern; the checklist covers them.

## 13. Dependencies and order

- A (#40) and B (#41) can go in parallel.
- B coordinates with #30, #31 and #32.
- D (#43) comes last and needs B green.

## 14. Open questions

None blocking. The open questions of the proposal that affected this issue (earlier mentions, denylist location) were decided on 2026-12-18 (§3).
