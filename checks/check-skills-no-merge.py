"""Fail if a tracked file under skills/ instructs or authorizes merging.

docs/specs/0002-first-skills.md (section 1, Safety) is canonical: "No skill
merges, pushes to a default branch or deploys; it stops at a local commit or a
proposed change." This check keeps the skills tree consistent with that rule.

Detection is conservative and sentence-based:

- Wrapped lines of one paragraph are joined before searching, because the
  offending paragraph of a5b0b20 was itself wrapped ("... merge, never rebase
  a branch that / has already been pushed."). Each hit reports the physical
  line where it appears.
- Mentions: merge/merges/merged/merging, mergea/mergeá/mergear and close
  Spanish imperative forms, gh pr merge, git merge. A mention is exempt only
  if a negation (never, do/does not, don't, cannot/can't, must not,
  no skill(s), Spanish nunca/no) appears earlier in the same sentence, so a
  negation in another sentence, or after the mention ("merge, never rebase"),
  never exempts it. Sentences end at . ! ? ; :.
- Conditional authorizations fail even when the sentence also carries a
  negation: a sentence with a merge mention plus a conditional
  (if/when/si/cuando) and an authorization word (authoriz*/permit*/Spanish
  autoriz*), or a sentence that conditionally authorizes integration at all
  (conditional + authorization word + integration, in any order, or the
  verbatim Spanish "si una tarea lo autoriza") even without a merge token.

Known limits, accepted on purpose: keyword matching has no grammar, so rare
phrasings (non-conditional declaratives, Spanish subjunctives) may be missed
and benign descriptions may be flagged for human review; no line is exempted
wholesale, so "merge" used for anything else under skills/ would still fail.

Fail closed: git failures, no tracked files under skills/, a tracked file
missing from the working copy, symlinked parents, symlinks, submodules and
sensitive paths (never read) all fail the check, as does non-UTF-8 text.
Scan the working copies of Git-tracked files under skills/, including
references/, like check-no-personal-paths.py.
"""

import argparse
import os
from pathlib import Path
import re
import stat
import sys

from mechanical_common import CheckError, git, sensitive


MERGE = re.compile(
    r"\bmerg(?:e|es|ed|ing)\b"
    r"|\bmerge(?:[áa](?:s|n|lo|la|le|se|mos)?|r(?:lo|la|le|se|ron)?)\b"
    r"|gh\s+pr\s+merge|git\s+merge",
    re.IGNORECASE,
)
NEGATION = re.compile(
    r"\bnever\b|\bnunca\b|\bdo(?:es)?\s+not\b|\bdon['’]t\b"
    r"|\bcan(?:not|['’]t)\b|\bmust\s+not\b|\bno\s+skills?\b|\bno\b",
    re.IGNORECASE,
)
CONDITIONAL = re.compile(r"\b(?:if|when|si|cuando)\b", re.IGNORECASE)
AUTHORIZING = re.compile(r"\b(?:authoriz\w*|autoriz\w*|permit\w*)\b", re.IGNORECASE)
INTEGRATION = re.compile(
    r"\b(?:integration(?:s)?|integraci(?:[óo]n(?:es)?))\b", re.IGNORECASE
)
SPANISH_TASK_AUTH = re.compile(r"\bsi\s+una\s+tarea\s+lo\s+autoriza\b", re.IGNORECASE)
SENTENCE_END = re.compile(r"[.!?;:](?=\s|$)")


def line_of(spans, offset):
    """Map an offset in the joined paragraph to its physical line number."""
    number = spans[0][1]
    for start, candidate in spans:
        if start > offset:
            break
        number = candidate
    return number


def scan(text):
    """Return sorted line numbers whose sentences instruct merging."""
    flagged = set()
    paragraph = []
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if line:
            paragraph.append((number, line))
        elif paragraph:
            scan_paragraph(paragraph, flagged)
            paragraph = []
    if paragraph:
        scan_paragraph(paragraph, flagged)
    return sorted(flagged)


def scan_paragraph(lines, flagged):
    """Scan one paragraph, joining its wrapped lines for searching."""
    joined = ""
    spans = []
    for number, line in lines:
        if joined:
            joined += " "
        spans.append((len(joined), number))
        joined += line
    start = 0
    boundaries = [match.end() for match in SENTENCE_END.finditer(joined)]
    for end in [*boundaries, len(joined)]:
        scan_sentence(joined, spans, start, end, flagged)
        start = end


def scan_sentence(joined, spans, start, end, flagged):
    fragment = joined[start:end]
    if not fragment.strip():
        return
    conditional = CONDITIONAL.search(fragment)
    authorizing = AUTHORIZING.search(fragment)
    integration = INTEGRATION.search(fragment)
    spanish_auth = SPANISH_TASK_AUTH.search(fragment)
    authorized_merge = bool(conditional and authorizing)
    if conditional and authorizing and integration:
        # Conditionally authorizing integration violates the spec with or
        # without a merge token in the sentence.
        first = min(m.start() for m in (conditional, authorizing, integration))
        flagged.add(line_of(spans, start + first))
    elif spanish_auth:
        flagged.add(line_of(spans, start + spanish_auth.start()))
    for mention in MERGE.finditer(fragment):
        offset = start + mention.start()
        if authorized_merge or not NEGATION.search(fragment[: mention.start()]):
            # Directly instructed, or authorized by the sentence; a negation
            # elsewhere in an authorizing sentence does not make it safe.
            flagged.add(line_of(spans, offset))


def read_skill(project, relative):
    """Read one tracked skill file, failing closed on anything unexpected."""
    path = project / relative
    parent = project
    for part in Path(relative).parts[:-1]:
        parent /= part
        if parent.is_symlink():
            raise CheckError("cannot scan through a symlinked parent directory")
    try:
        mode = path.lstat().st_mode
    except FileNotFoundError:
        raise CheckError("tracked file missing from the working copy") from None
    if stat.S_ISLNK(mode):
        # Never follow a symlink, only fail on it.
        raise CheckError("symlink in the skills tree (not read)")
    if not stat.S_ISREG(mode):
        raise CheckError("expected a regular file")
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        raise CheckError("not valid UTF-8 text") from None


def check(project):
    root = Path(os.fsdecode(git(project, "rev-parse", "--show-toplevel").rstrip(b"\n")))
    tracked = git(root, "ls-files", "--stage", "-z").split(b"\0")
    failed = False
    scanned = 0
    seen = set()
    for entry in filter(None, tracked):
        metadata, raw_path = entry.split(b"\t", 1)
        if raw_path in seen:
            continue
        seen.add(raw_path)
        relative = os.fsdecode(raw_path)
        if not relative.startswith("skills/"):
            continue
        scanned += 1
        if sensitive(relative):
            print("check-skills-no-merge: sensitive tracked path (not read)", file=sys.stderr)
            failed = True
            continue
        try:
            mode = metadata.split(b" ", 1)[0]
            if mode == b"160000":
                # A submodule is not a readable file.
                raise CheckError("tracked submodule under skills/ (not read)")
            if mode == b"120000":
                raise CheckError("symlink in the skills tree (not read)")
            if mode not in (b"100644", b"100755"):
                raise CheckError("unexpected git file mode")
            for number in scan(read_skill(root, relative)):
                print(
                    f"{ascii(relative)}:{number}: skill instructs or authorizes merging",
                    file=sys.stderr,
                )
                failed = True
        except (CheckError, OSError) as exc:
            detail = str(exc) if isinstance(exc, CheckError) else "could not read tracked path"
            print(f"{ascii(relative)}: {detail}", file=sys.stderr)
            failed = True
    if not scanned:
        raise CheckError("no tracked files under skills/ (expected a skills tree)")
    if not failed:
        print(f"check-skills-no-merge: OK ({scanned} files)")
    return int(failed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    args = parser.parse_args()
    try:
        return check(args.repo)
    except (CheckError, OSError) as exc:
        detail = str(exc) if isinstance(exc, CheckError) else "could not inspect the skills tree"
        print(f"check-skills-no-merge: {detail}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
