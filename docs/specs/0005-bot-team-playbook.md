# Spec: bot-team playbook, rule format and change policy

- **Date:** 2026-12-18 (America/Cordoba)
- **Issue:** [#40](https://github.com/crisesarmiento/cstack/issues/40) (A of the bot-team playbook series: A [#40](https://github.com/crisesarmiento/cstack/issues/40), B [#41](https://github.com/crisesarmiento/cstack/issues/41), C [#42](https://github.com/crisesarmiento/cstack/issues/42), D [#43](https://github.com/crisesarmiento/cstack/issues/43))
- **Status:** scope and decisions approved by the repository owner on 2026-12-18, not implemented. This pull request adds documentation only. Nothing is built or installed here.
- **Decision:** [cstack #40, decision comment](https://github.com/crisesarmiento/cstack/issues/40#issuecomment-7846714704) (2026-12-18 13:32 ART)
- **Authors:** product owner proposal, written by the engineering lead

## 1. What it is

A versioned **bot-team playbook** inside cstack: a map of the rules a team of bots learns (rules, audits, evals, findings), installable and usable by anyone, while staying the owner's own tool.

This spec covers issue A: the playbook structure, the rule format (samwise style), the pull request and changelog policy, and the contract of a mechanical format check, `checks/check-playbook-format.py`. It adds no rules. The first rules arrive in the pilot batch ([#43](https://github.com/crisesarmiento/cstack/issues/43)).

Each rule records four things: **the rule**, **why** it exists, **anonymized evidence**, and **what enforces it**.

## 2. Why

- Without a fixed, validated format, every rule is written differently and anonymized evidence depends on whoever writes it.
- cstack already uses almost this style in [`rules/agent-permissions.md`](../../rules/agent-permissions.md): rule 3 has **Why**, **Evidence**, **What cstack enforces** and **What the adopter must do**, and the file has an "Evidence and limits" view. The playbook reuses that style.
- [`CHANGELOG.md`](../../CHANGELOG.md) already follows Keep a Changelog and semantic versioning, with a link to the issue. The playbook reuses it to justify each rule change.
- The format is fixed before anything is migrated.

## 3. Decisions

Decided by the repository owner on 2026-12-18 and recorded in the [decision comment on #40](https://github.com/crisesarmiento/cstack/issues/40#issuecomment-7846714704):

1. **Location:** `playbook/`, separate from `rules/`. `rules/` stays the set of rules for coding agents, linked from the README and the `AGENTS.md` template.
2. **Language:** the playbook is written in English, like the rest of cstack. There is no bilingual validator. Issues and each account's local layer use the language of that team.
3. **Earlier mentions and scope of #41:** existing mentions of the owner's own pilot project stay. The new privacy patterns block in `playbook/` and only warn in earlier files, without lowering the current personal-path block (`/home` and `/Users` prefixes) across the whole repository. Specified in the privacy guard spec for #41.
4. **Denylist:** local only for now, outside the repository. Specified in the privacy guard spec for #41.
5. **Version:** the playbook follows the same `vX.Y.Z` version as cstack, with a single pin per account.

## 4. Structure

```
playbook/
  README.md                 # what it is, how to read it, how an account pins it, the three layers
  RULE-FORMAT.md            # rule format, pull request and changelog policy, anonymization checklist
  INDEX.md                  # map: id, title, area, enforcement, status
  CHANGELOG.md              # rule history (added, changed, retired) with the reason
  templates/
    rule.md                 # empty rule template
    local-layer.md          # local-layer template for a team account (no real data; content in #42)
  rules/
    BT-001-<slug>.md        # filled in #43
```

Three layers:

| Layer | Where it lives | What it holds | Who changes it |
| --- | --- | --- | --- |
| Generic playbook | `cstack/playbook/` (public) | Anonymized rules, format, local-layer template | Pull request to cstack, with changelog and reason; merge only with the owner's OK |
| Local layer per account | A skill or file of that account, outside cstack | Roster, ids, note locations, ticket tools, repositories, named cases, and the pin to a cstack version | The account |
| Log | A notes location outside cstack | Date, reason and a link to the rule or pull request in cstack; it does not copy the rule | Whoever keeps that log |

Direction rule: the local layer **points to** the playbook; the playbook **never** points to a local layer and never names an account.

The installer (`install/cstack-install`) does not change. Today it copies only skills and writes the lock; `rules/` is adopted by hand. How a bot-team account reads a pinned playbook is defined by [#42](https://github.com/crisesarmiento/cstack/issues/42).

## 5. Rule format

### 5.1 Frontmatter

```yaml
---
id: BT-001
title: <short title>
status: active        # active | deprecated | superseded
since: vX.Y.Z         # the cstack version in which the rule was added
enforcement: written  # architecture | ci | test | written
supersedes: []
---
```

- `id`: `BT-` followed by three digits. Unique. Never reused.
- `status`: `active`, `deprecated` or `superseded`.
- `since`: a cstack version `vMAJOR.MINOR.PATCH`, the same version line as cstack (decision 5).
- `enforcement`: exactly one of the four mechanisms in §5.3.
- `supersedes`: list of ids this rule replaces; empty if none.
- `superseded_by`: optional. One id, `BT-NNN`, naming the rule that replaces this one.
  - Required when `status: superseded`.
  - Not allowed when `status` is `active` or `deprecated`.
  - The id must exist as a rule in `playbook/rules/`, and must not be the rule itself.
  - No cycles: following `superseded_by` from rule to rule never returns to a rule already visited (for example, `BT-001` -> `BT-002` -> `BT-001`).
  - The chain ends in a rule with `status: active`. The target may be `superseded` itself, as long as following its own `superseded_by` reaches an `active` rule; a chain that ends in a `deprecated` rule fails.
  - The example above shows an `active` rule, so it omits `superseded_by`. The key is omitted unless `status: superseded`, and `playbook/templates/rule.md` does not include it in its default block either.

The frontmatter is this small flat subset. Seven keys are allowed in total: `id`, `title`, `status`, `since`, `enforcement`, `supersedes` and `superseded_by`. The check reads only these keys and rejects unknown keys.

### 5.2 Sections

Required sections, in this order, with these exact English headings:

1. **Rule**: one or two imperative sentences.
2. **Why**: the risk it avoids.
3. **Evidence**: anonymized. What happened, without names of clients, projects, tickets, people, bots or accounts. A relative date or a month is allowed; a link to a private repository or ticket is never allowed.
4. **What enforces it**: one of the four mechanisms, and an honest statement when nothing automated enforces it today, as [`rules/agent-permissions.md`](../../rules/agent-permissions.md) already does.

Optional section, after the required ones:

5. **What stays in the local layer**: what each account must fill in, for example "the name of the account's router".

Shape example (invented, only to show the format):

> **Rule.** Before reporting the state of a run, read its final report.
> **Why.** An indirect trace does not prove how it ended.
> **Evidence.** A run was reported as finished because its directory was clean; the final report showed it had stopped halfway.
> **What enforces it.** Written rule in the playbook; the local layer may add a check.

### 5.3 Enforcement mechanisms

| Value | Meaning |
| --- | --- |
| `architecture` | The design makes the violation impossible or unnecessary. |
| `ci` | A CI check or lint rejects the violation. |
| `test` | A test fails when the rule is broken. |
| `written` | Only the written rule; nothing automated today. The rule says so. |

Issue [#40](https://github.com/crisesarmiento/cstack/issues/40) listed `lint` as a fifth value; this spec folds `lint` into `ci`, so the enum stays closed at four values (`architecture`, `ci`, `test`, `written`).

## 6. Pull request and changelog policy

- Every playbook change goes through a pull request, opened ready for review (never draft), and is merged only with the owner's OK.
- Any added, changed, retired or superseded rule gets an entry in `playbook/CHANGELOG.md` with the reason and a link to the pull request or issue. The root `CHANGELOG.md` records the playbook change as well.
- A retired rule is not deleted: it stays with `status: deprecated` or `status: superseded`, so its id is never reused.
- A `superseded` rule names the rule that replaces it in `superseded_by` (§5.1), so an account pinned to an older version is not left without guidance.
- `playbook/RULE-FORMAT.md` carries the anonymization checklist for reviewers: check by hand for proper names of people, clients, projects and accounts, because no generic pattern detects them (see the privacy guard spec for #41).
- Cost and model rules already in [`rules/cost-and-models.md`](../../rules/cost-and-models.md) are not duplicated; the playbook links to them.

## 7. Contract of `checks/check-playbook-format.py`

### 7.1 Interface

```
python3 -B checks/check-playbook-format.py [--repo PATH] [--base REF]
```

- `--repo`: repository to check (default: current directory).
- `--base`: optional git ref. When given, the check compares `playbook/rules/` with that ref to require a `playbook/CHANGELOG.md` entry for changed rules (§7.3). Without it, that requirement is left to the pull request checklist.
- Python standard library only, offline, no dependencies.

### 7.2 What it validates

The check exits 1 if any of these holds:

- a rule is missing a required section, or a section is empty;
- sections are in a different order;
- `id` is not `BT-NNN`, or is repeated;
- the file name does not start with the rule's id;
- `status` or `enforcement` has a value that is not allowed, a required frontmatter key is missing, or an unknown key is present;
- a rule is not listed in `playbook/INDEX.md`, or `INDEX.md` lists an id with no file;
- `status: superseded` without `superseded_by`, `superseded_by` present when `status` is not `superseded`, or `superseded_by` naming an id that does not exist in `playbook/rules/` or the rule itself;
- the `superseded_by` links form a cycle, or a `superseded_by` chain ends in a rule whose `status` is `deprecated` instead of `active`;
- a rule file that existed in `--base` is deleted.

### 7.3 Changelog requirement

When `--base` is given and a rule in `playbook/rules/` was added, changed, retired or superseded since that ref, `playbook/CHANGELOG.md` must have changed too and mention each changed rule id. If this cannot be checked mechanically in some case, the pull request checklist covers it, and the check says which case it skipped.

### 7.4 Exit codes

| Exit | Meaning |
| --- | --- |
| 0 | Format valid. |
| 1 | At least one format error, or the repository could not be read. |

This matches the other mechanical checks, which exit 0 or 1.

### 7.5 Diagnostics

- One line per error on standard error: `<file>:<line>: <error>`, with the file path shown as `ascii()`, as `check-no-personal-paths.py` does.
- Sections in the wrong order: the message states the expected order.
- The diagnostic never prints file contents beyond the heading or key involved.
- Success: one line, `check-playbook-format: OK`.
- If `playbook/` does not exist yet, the check exits 0 with a line saying the playbook is absent.

### 7.6 CI integration

- A new step in [`.github/workflows/mechanical-checks.yml`](../../.github/workflows/mechanical-checks.yml) runs the check and its fixtures through `checks/test-mechanical-checks.py playbook`, the same way the existing `paths`, `skills` and `merge` suites run.
- On pull requests, the suite passes the pull request base as `--base`.

## 8. Acceptance criteria

Each criterion becomes at least one test; CI runs them on every pull request.

- **A1** `playbook/` exists with the files of §4 (`rules/` may be empty) and `playbook/README.md` explains the three layers and the direction rule.
- **A2** `playbook/RULE-FORMAT.md` defines the frontmatter, the 4 required sections, the optional section, and the allowed values of `status` and `enforcement` (the four mechanisms of §5.3).
- **A3** The check exits 1 for each failure in §7.2.
- **A4** A changed rule without a `playbook/CHANGELOG.md` entry with reason and link fails with `--base`, or is caught by the pull request checklist where it cannot be mechanical.
- **A5** Ids are not reused: a deleted rule file fails against `--base`; retired rules stay as `deprecated` or `superseded`.
- **A6** The check runs in `mechanical-checks.yml`, offline, standard library only, and diagnostics show file and line.
- **A7** Fixtures: one valid rule and one fixture per failure.
- **A8** Root `CHANGELOG.md` entry. "Doc = code": README, CHANGELOG, `RULE-FORMAT.md` and the check state the same rules, headings and exit codes, with a comparison table in the pull request.
- **A9** The playbook is in English; section headings are the English ones of §5.2 only.
- **A10** The installer is unchanged, and someone who installs cstack today notices nothing.

## 9. Edge cases

- Sections in another order: fails with a message that states the expected order.
- A `superseded` rule without `superseded_by`: fails.
- `superseded_by` on a rule whose `status` is not `superseded`: fails.
- `superseded_by` pointing to an id with no file in `playbook/rules/`, or to the rule itself: fails.
- A `superseded_by` cycle (`BT-001` -> `BT-002` -> `BT-001`): fails with exit 1.
- A `superseded_by` chain that ends in a `deprecated` rule: fails with exit 1. A chain that passes through another `superseded` rule and ends in an `active` rule: valid.
- A rule mixing a generic part and a local part (for example, naming the router): split in two; the generic part goes to the playbook and the local part to the local layer. This is a review matter, covered by the checklist.
- Evidence that only makes sense with the name of the case: rewritten by pattern, not by case. Review matter.
- An empty `playbook/rules/`: valid.
- `playbook/` absent (before this issue is implemented): the check exits 0 and says so.

## 10. Verification

- The check's fixtures in CI, one valid and one per failure.
- Review that the format in the check matches `playbook/RULE-FORMAT.md`.
- "Doc = code" table in the pull request.

## 11. Delivery

One issue, one branch, one small pull request per slice, opened ready for review. Suggested slices:

1. `playbook/` structure, `README.md`, `RULE-FORMAT.md`, `INDEX.md`, `CHANGELOG.md` and templates.
2. `checks/check-playbook-format.py`, fixtures and the `mechanical-checks.yml` step.

Pull requests use `Refs #40`; only the last one uses `Closes #40`.

## 12. Out of scope (non-goals)

- Migrating rules ([#43](https://github.com/crisesarmiento/cstack/issues/43)).
- The privacy guard ([#41](https://github.com/crisesarmiento/cstack/issues/41)).
- The local-layer contract ([#42](https://github.com/crisesarmiento/cstack/issues/42)).
- Changing the installer.
- A bilingual validator.

## 13. Dependencies and order

- A (#40) and B (#41) can go in parallel.
- C (#42) comes after A.
- D (#43) comes last and needs A, B and C.

## 14. Open questions

None. The open questions of the proposal (location, language, earlier mentions, denylist, version) were decided on 2026-12-18 (§3).
