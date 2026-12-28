#!/usr/bin/env python3
"""Check public files locally. Run from the repository root before publishing."""
import argparse
from functools import lru_cache
import os
from pathlib import Path
import re
import stat
import subprocess
import sys


RULES = {
    "home path": r"/(?:Users|home|root)/[\w.-]|[a-z]:[\\/]+Users[\\/]+[\w.-]",
    "private address": (r"(?<![\d.])(?:10\.\d{1,3}|192\.168|172\.(?:1[6-9]|2\d|3[01]))\."
                        r"\d{1,3}\.\d{1,3}(?!\d|\.\d)|(?<![\w.])[\w-]+\.(?:lan|local|internal|corp)\b"
                        r"|\b(?:f[cd][a-f0-9]{2}|fe80):[a-f0-9:]*:"),
    "email": (r"(?<!\\)[\w.+%-]@(?!github\.com:)(?!(?:example\.(?:com|org|net)|users\.noreply\.github\.com)"
              r"(?![\w-]|\.[\w-]))[\w-]+(?:\.[\w-]+)+"),
    "secret": (r"-----BEGIN [A-Z ]*PRIVATE KEY-----|(?:gh[pousr]_|github_pat_|sk-|xox[baprs]-)[\w-]{16,}"
               r"|(?:AKIA|ASIA)[A-Z0-9]{16}|\b\d{7,12}:[\w-]{30,}"
               r"|://[^/\s:]+:[^/\s@]+@|\bBearer\s+[\w.~-]{12,}"
               r"""|(?:password|passwd|secret|token|api[_-]?key)["']?\s*[:=]\s*["']?[\w./+~-]{6,}"""),
}
PATTERNS = [(label, re.compile(rule, re.I)) for label, rule in RULES.items()]
PERSONAL = re.compile(
    r"(?i)(?:^|/)(?:\.(?:ssh|aws|gnupg|codex|claude|cursor|agents|config|pipeline|idea|vscode)"
    r"|\.env(?:\.[^/]*)?|\.netrc|\.npmrc|\.pypirc|\.DS_Store|\.gitconfig|id_(?:rsa|ed25519)|credentials(?:\.json)?"
    r"|[^/]+\.(?:pem|p12|pfx|key|local)(?:\.[^/]*)?)(?:/|$)"
)


def git(*args):
    return subprocess.check_output(
        ["git", "--no-replace-objects", *args], stderr=subprocess.DEVNULL,
        env=dict(os.environ, GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL=""),
    )


def findings(data):
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return ["non-UTF-8"]
    if re.search(r"[\x00-\x08\x0e-\x1f]", text):
        return ["binary"]
    return [f"{label} line {text.count(chr(10), 0, match.start()) + 1}"
            for label, pattern in PATTERNS if (match := pattern.search(text))]


@lru_cache(maxsize=None)
def blob(oid):
    return findings(git("cat-file", "blob", oid))


def worktree(path):
    # Reject symlinks in every component, including replaced tracked directories.
    fd = os.open(".", os.O_RDONLY)
    try:
        for part in path.parts[:-1]:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = child
        if not stat.S_ISREG(os.stat(path.name, dir_fd=fd, follow_symlinks=False).st_mode):
            return ["symlink or non-file"]
        with os.fdopen(os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=fd), "rb") as f:
            return findings(f.read())
    except FileNotFoundError:
        return []  # Tracked deletions are still checked in the index.
    except OSError:
        return ["unreadable or symlink"]
    finally:
        os.close(fd)


def scan(source, records):
    failed = False
    for entry in records.split(b"\0"):
        if not entry:
            continue
        if source == "worktree":
            raw = entry
        else:
            meta, raw = entry.split(b"\t", 1)
            if source != "index":
                mode, _, oid = meta.split()
            else:
                mode, oid, stage = meta.split()
                if stage != b"0":
                    raise ValueError("unmerged index")
        name = raw.decode("utf-8")
        path = Path(name)
        if path.is_absolute() or ".." in path.parts:
            raise ValueError("bad path")
        problems = findings(raw)
        if PERSONAL.search(name):
            problems.append("personal configuration")
        redact = bool(problems)
        if path.name.lower() == "skill.md" and not re.fullmatch(r"skills/[^/]+/SKILL\.md", name):
            problems.append("unexpected SKILL.md")
        if source == "worktree":
            problems.extend(worktree(path))
        elif mode in (b"100644", b"100755"):
            problems.extend(blob(oid))
        else:
            problems.append("symlink or non-file")
        if problems:
            # Paths can themselves contain personal data or terminal escapes.
            label = "[redacted]" if redact else ascii(name)
            print(f"{source} {label}: {', '.join(problems)}")
            failed = True
    return failed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", help="also check every local commit in BASE..HEAD")
    args = parser.parse_args()
    if git("rev-parse", "--show-prefix") != b"\n":
        raise ValueError("not at repository root")
    failed = scan("index", git("ls-files", "-z", "--stage"))
    failed |= scan("worktree", git("ls-files", "-z", "--cached", "--others", "--exclude-standard"))
    if args.base is not None:
        base = git("rev-parse", "--verify", "--end-of-options", args.base + "^{commit}").strip()
        for rev in git("rev-list", base + b"..HEAD").decode().splitlines():
            source = "commit " + rev[:12]
            data = git("show", "-s", "--format=%an <%ae>%n%cn <%ce>%n%B", rev)
            for problem in findings(data):
                print(f"{source} metadata: {problem}")
                failed = True
            failed |= scan(source, git("ls-tree", "-rz", rev))
    if not failed:
        print("Public check passed.")
    return int(failed)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, subprocess.CalledProcessError):
        sys.exit("Public check failed. Check the repository root, index, objects and base ref.")
