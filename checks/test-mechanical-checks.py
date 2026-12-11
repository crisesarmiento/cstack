"""Focused offline tests for the three mechanical CI checks."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from mechanical_common import CheckError, git, sensitive


ROOT = Path(__file__).resolve().parent.parent
CHECKS = ROOT / "checks"


def require(condition, message):
    if not condition:
        raise CheckError(message)


def run_check(name, *args, expected=0, diagnostic=None, hidden=(), env=None):
    result = subprocess.run(
        [sys.executable, "-B", str(CHECKS / f"{name}.py"), *args],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    require(not any(item in result.stdout for item in hidden), f"{name}: output leaked fixture content")
    require(
        result.returncode == expected,
        f"{name}: got exit {result.returncode}, expected {expected}",
    )
    if diagnostic is not None:
        require(diagnostic.encode() in result.stdout, f"{name}: missing diagnostic: {diagnostic}")
    print(f"{name}: exit {result.returncode} ({diagnostic or 'OK'})")


def test_paths(tmp):
    project = tmp / "path fixture"
    git(tmp, "init", "-q", str(project))
    linux = b"/" + b"home/fixture-user/project"
    mac = b"/" + b"Users/fixture-user/project"
    unicode_home = ("/" + "Users/María Pérez/project").encode()
    (project / "not-tracked.txt").write_bytes(linux)
    (project / "linux.txt").write_bytes(b"ordinary line\n")
    (project / "mac.txt").write_bytes(b"ordinary line\n")
    benign_names = ("key.py", "token.test.js", "secret.md")
    for name in benign_names:
        (project / name).write_bytes(b"ordinary line\n")
    git(project, "add", "--", "linux.txt", "mac.txt", *benign_names)
    args = ("--repo", str(project))
    run_check("check-no-personal-paths", *args)

    for name in benign_names:
        (project / name).write_bytes(linux + b"\n")
        run_check(
            "check-no-personal-paths", *args, expected=1,
            diagnostic=f"'{name}':1: absolute home path", hidden=(linux,),
        )
        (project / name).write_bytes(b"ordinary line\n")

    (project / "linux.txt").write_bytes(b"ordinary line\n" + linux + b"\n")
    run_check(
        "check-no-personal-paths", *args, expected=1,
        diagnostic="'linux.txt':2: absolute home path", hidden=(linux,),
    )
    (project / "linux.txt").write_bytes(b"ordinary line\n")
    (project / "mac.txt").write_bytes(mac + b"\n")
    run_check(
        "check-no-personal-paths", *args, expected=1,
        diagnostic="'mac.txt':1: absolute home path", hidden=(mac,),
    )
    (project / "mac.txt").write_bytes(unicode_home + b"\n")
    run_check(
        "check-no-personal-paths", *args, expected=1,
        diagnostic="'mac.txt':1: absolute home path", hidden=(unicode_home,),
    )
    (project / "mac.txt").write_bytes(b"ordinary line\n")

    for name in (
        "nested/.env.local", "nested/auth.json", "nested/service.json",
        "nested/.ssh/config", "nested/client.pem", "nested/secrets/config",
        "nested/api-key.json.bak",
    ):
        require(sensitive(name), f"expected sensitive path classification for fixture: {name}")

    credential = "token.json"
    (project / credential).write_bytes(linux + b"\n")
    git(project, "add", "--", credential)
    run_check(
        "check-no-personal-paths", *args, expected=1,
        diagnostic="sensitive tracked path (not read)",
        hidden=(credential.encode(), linux, b"absolute home path"),
    )
    run_check("check-no-personal-paths", "--repo", str(ROOT), diagnostic="check-no-personal-paths: OK")


def test_skills(tmp):
    source = tmp / "pinned source"
    project = tmp / "consumer project"
    project.mkdir()
    commit = git(ROOT, "rev-parse", "--verify", "HEAD^{commit}").decode().strip()
    object_format = git(ROOT, "rev-parse", "--show-object-format").decode().strip()
    objects = os.fsdecode(
        git(ROOT, "rev-parse", "--path-format=absolute", "--git-path", "objects").rstrip(b"\n")
    )
    # Use the real HEAD objects read-only. The fixture has its own Git
    # metadata and tag, no remote and no checkout of the producer tree.
    quoted_objects = '"' + objects.replace("\\", "\\\\").replace('"', '\\"') + '"'
    env = {
        **os.environ,
        "GIT_ALTERNATE_OBJECT_DIRECTORIES": quoted_objects,
        "GIT_ALLOW_PROTOCOL": "",
        "GIT_NO_LAZY_FETCH": "1",
    }
    git(tmp, "init", "-q", f"--object-format={object_format}", str(source), env=env)
    tag = "v0.0.0-ci"
    git(source, "tag", "--no-sign", tag, commit, env=env)
    paths = git(source, "ls-tree", "-r", "-t", "--name-only", "-z", commit, "--", "skills/", env=env)
    require(
        not any(sensitive(os.fsdecode(path)) for path in paths.split(b"\0")),
        "skills tree contains a sensitive path (not read)",
    )
    install_dir = source / "install"
    install_dir.mkdir()
    installer = install_dir / "cstack-install"
    installer.write_bytes(git(source, "show", f"{commit}:install/cstack-install", env=env))

    agents = project / ".agents/skills"
    claude = project / ".claude/skills"
    claude.mkdir(parents=True)
    unrelated = agents / "verify-ci-consumer"
    unrelated.mkdir(parents=True)
    (unrelated / "SKILL.md").write_text("Consumer-owned skill\n", encoding="utf-8")
    (claude / unrelated.name).symlink_to(f"../../.agents/skills/{unrelated.name}")

    result = subprocess.run(
        ["sh", str(installer), "--version", tag, "--project", str(project)],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    require(result.returncode == 0, f"isolated cstack-install: got exit {result.returncode}, expected 0")
    print("isolated cstack-install at producer HEAD: exit 0")
    require(not (agents / "verify-template").exists(), "installer copied verify-template")
    require(not (claude / "verify-template").is_symlink(), "installer linked verify-template")
    require(
        (unrelated / "SKILL.md").read_text(encoding="utf-8") == "Consumer-owned skill\n"
        and os.readlink(claude / unrelated.name) == f"../../.agents/skills/{unrelated.name}",
        "installer modified an unrelated skill",
    )
    vendored = sorted(path.name for path in agents.iterdir() if path != unrelated)
    require(bool(vendored), "installer did not install any cstack skill")
    skill = vendored[0]
    args = ("--source", str(source), "--project", str(project))
    name = "check-skills-lock"
    run_check(name, *args, env=env)

    content = agents / skill / "SKILL.md"
    original = content.read_bytes()
    content.write_bytes(original + b"\nFixture drift\n")
    run_check(name, *args, expected=1, diagnostic=f".agents/skills/{skill}: content or file modes differ", env=env)
    content.write_bytes(original)

    link = claude / skill
    original_target = os.readlink(link)
    link.unlink()
    link.symlink_to(f"../../.agents/skills/{unrelated.name}")
    run_check(name, *args, expected=1, diagnostic=f".claude/skills/{skill}: expected relative symlink", env=env)
    link.unlink()
    link.symlink_to(original_target)

    lock = project / ".opencode/cstack.lock.json"
    original_lock = lock.read_bytes()
    lock.write_text(json.dumps({**json.loads(original_lock), "commit": "0" * len(commit)}), encoding="utf-8")
    run_check(name, *args, expected=1, diagnostic="cstack.lock.json: commit does not match the local tag", env=env)
    lock.unlink()
    run_check(name, *args, expected=1, diagnostic="cstack.lock.json: expected a regular lock file", env=env)
    lock.write_bytes(original_lock)
    run_check(name, *args, env=env)


def test_merge(tmp):
    project = tmp / "merge fixture"
    git(tmp, "init", "-q", str(project))
    args = ("--repo", str(project))

    def stage(name, content):
        path = project / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
        git(project, "add", "--", name)

    def rewrite(name, content):
        (project / name).write_bytes(
            content if isinstance(content, bytes) else content.encode("utf-8")
        )

    def unstage(name):
        git(project, "update-index", "--force-remove", "--", name)
        path = project / name
        if path.is_symlink() or path.is_file():
            path.unlink()

    def expect_fail(diagnostic, hidden=()):
        run_check("check-skills-no-merge", *args, expected=1, diagnostic=diagnostic, hidden=hidden)

    # The exact paragraph dropped from skills/correct/SKILL.md in #33, kept
    # on its two wrapped lines: the mention must flag line 3, not line 4.
    stage(
        "skills/correct/SKILL.md",
        "Stop there: do not open a PR, merge, push, or deploy.\n"
        "\n"
        "If a separate task authorizes integration: merge, never rebase a branch that\n"
        "has already been pushed.\n",
    )
    expect_fail(
        "'skills/correct/SKILL.md':3: skill instructs or authorizes merging",
        hidden=(b"If a separate task authorizes integration", b"has already been pushed"),
    )
    rewrite("skills/correct/SKILL.md", "Stop there: do not open a PR, merge, push, or deploy.\n")

    # A mention wrapped onto the second line reports that physical line.
    stage("skills/wrapped/SKILL.md", "You may\nmerge the branch.\n")
    expect_fail(
        "'skills/wrapped/SKILL.md':2: skill instructs or authorizes merging",
        hidden=(b"merge the branch",),
    )
    rewrite("skills/wrapped/SKILL.md", "You may propose the change.\n")

    stage("skills/gh/SKILL.md", "Then run `gh pr merge`.\n")
    expect_fail(
        "'skills/gh/SKILL.md':1: skill instructs or authorizes merging",
        hidden=(b"gh pr merge",),
    )
    rewrite("skills/gh/SKILL.md", "Then report the PR link.\n")

    stage("skills/spanish/SKILL.md", "Mergeá la PR.\n")
    expect_fail(
        "'skills/spanish/SKILL.md':1: skill instructs or authorizes merging",
        hidden=("Mergeá la PR".encode("utf-8"),),
    )
    rewrite("skills/spanish/SKILL.md", "Nunca mergea la PR.\n")

    stage("skills/spanish-task/SKILL.md", "Si una tarea lo autoriza, continuá.\n")
    expect_fail(
        "'skills/spanish-task/SKILL.md':1: skill instructs or authorizes merging",
        hidden=(b"Si una tarea lo autoriza",),
    )
    rewrite("skills/spanish-task/SKILL.md", "El humano decide si continúa.\n")

    stage("skills/conditional/SKILL.md", "If integration is authorized, merge the branch.\n")
    expect_fail(
        "'skills/conditional/SKILL.md':1: skill instructs or authorizes merging",
        hidden=(b"If integration is authorized", b"merge the branch"),
    )
    rewrite("skills/conditional/SKILL.md", "If integration comes up, stop at the local commit.\n")

    # A conditional authorization of integration fails with no merge token.
    stage("skills/no-token/SKILL.md", "When integration is authorized, proceed with the release.\n")
    expect_fail(
        "'skills/no-token/SKILL.md':1: skill instructs or authorizes merging",
        hidden=(b"When integration is authorized", b"proceed with the release"),
    )
    rewrite("skills/no-token/SKILL.md", "Integration stays with the human.\n")

    reference = "skills/verify-template/references/feature-map-example/merge-note.md"
    stage(reference, "Merge the feature map into the default branch.\n")
    expect_fail(
        f"'{reference}':1: skill instructs or authorizes merging",
        hidden=(b"Merge the feature map",),
    )
    rewrite(reference, "Describe the feature map.\n")

    # A negation in another sentence never exempts a later mention.
    stage("skills/loop/SKILL.md", "Never merge. Merge the branch after review.\n")
    expect_fail(
        "'skills/loop/SKILL.md':1: skill instructs or authorizes merging",
        hidden=(b"Merge the branch after review",),
    )
    rewrite("skills/loop/SKILL.md", "Never merge.\n")

    stage("skills/gone/SKILL.md", "Propose changes only.\n")
    (project / "skills/gone/SKILL.md").unlink()
    expect_fail("'skills/gone/SKILL.md': tracked file missing from the working copy")
    rewrite("skills/gone/SKILL.md", "Propose changes only.\n")

    (project / "skills/linked").mkdir(parents=True)
    (project / "skills/linked/SKILL.md").symlink_to("../correct/SKILL.md")
    git(project, "add", "--", "skills/linked/SKILL.md")
    expect_fail("'skills/linked/SKILL.md': symlink in the skills tree (not read)")
    unstage("skills/linked/SKILL.md")
    (project / "skills/linked").rmdir()

    vendor = (
        git(project, "ls-files", "--stage", "--", "skills/correct/SKILL.md").split(b" ")[1]
    ).decode("ascii")
    git(
        project, "update-index", "--add", "--cacheinfo",
        f"160000,{vendor},skills/vendor",
    )
    expect_fail("'skills/vendor': tracked submodule under skills/ (not read)")
    unstage("skills/vendor")

    require(
        sensitive("skills/secrets.txt"),
        "expected sensitive path classification for fixture: skills/secrets.txt",
    )
    stage("skills/secrets.txt", b"ordinary line\n")
    expect_fail("sensitive tracked path (not read)")
    unstage("skills/secrets.txt")

    run_check(
        "check-skills-no-merge", "--repo", str(tmp / "not a repo"), expected=1,
        diagnostic="check-skills-no-merge: git rev-parse failed",
    )
    empty = tmp / "empty repo"
    git(tmp, "init", "-q", str(empty))
    (empty / "README.md").write_bytes(b"ordinary line\n")
    git(empty, "add", "--", "README.md")
    run_check(
        "check-skills-no-merge", "--repo", str(empty), expected=1,
        diagnostic="check-skills-no-merge: no tracked files under skills/",
    )

    stage(
        "skills/passes/SKILL.md",
        "Stop there: do not open a PR, merge, push, or deploy.\n"
        "\n"
        "Never merge, push to a default branch, or deploy.\n"
        "\n"
        "Propose only; do not commit, merge, push, or deploy.\n"
        "\n"
        "No skill merges, pushes to a default branch or deploys\n",
    )
    run_check("check-skills-no-merge", *args, diagnostic="check-skills-no-merge: OK")
    run_check("check-skills-no-merge", "--repo", str(ROOT), diagnostic="check-skills-no-merge: OK")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("check", choices=("paths", "skills", "merge"))
    args = parser.parse_args()
    try:
        with TemporaryDirectory(prefix="cstack-mechanical-") as tmp:
            {"paths": test_paths, "skills": test_skills, "merge": test_merge}[args.check](Path(tmp))
    except (CheckError, OSError) as exc:
        detail = str(exc) if isinstance(exc, CheckError) else "could not prepare or inspect a fixture"
        print(detail, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
