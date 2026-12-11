#!/usr/bin/env python3
"""Deterministic helpers for the /pipeline skill.

  pipeline.py preflight [--workspace PATH] [--new TASK] [--scope FILE ...]
                                           check workspace; --workspace opts into non-Git mode
  pipeline.py diff-guard [BASE] [--expect-sha SHA]
                                           out-of-scope files, weakened checks, diff fingerprint
  pipeline.py hook                         Stop hook (JSON on stdin)

Exit codes: 0 ok, 1 findings (diff-guard), 3 blocked.
"""
import fnmatch
import difflib
import hashlib
import json
import os
import re
import shutil
import subprocess
import stat
import sys
import tempfile
import time
import uuid

STATE_DIR = ".pipeline"
LEGACY_STATE = os.path.join(".cursor", "pipeline", "state.json")
MARKERS = (rb"<command-name>/pipeline", rb"skills/pipeline\n", "Using /pipeline –".encode())
SLUG = re.compile(r"[^A-Za-z0-9._-]+")
NO_PROGRESS_BLOCKS = 2      # consecutive blocks without any progress
BLOCKS_PER_PHASE = 6        # hard cap per session and phase
GIT = ["git", "-c", "core.quotePath=false"]


def git(args, cwd, timeout=30):
    try:
        r = subprocess.run([*GIT, *args], cwd=cwd, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def toplevel(cwd):
    return git(["rev-parse", "--show-toplevel"], cwd)


def main_root(cwd):
    """Main checkout root, also inside a linked worktree; falls back to toplevel (submodules)."""
    common = git(["rev-parse", "--path-format=absolute", "--git-common-dir"], cwd)
    if common and os.path.basename(common) == ".git":
        return os.path.dirname(common)
    return toplevel(cwd)


def is_tracked(root, path):
    rel = os.path.relpath(path, root)
    return bool(git(["ls-files", "--", rel], root))


def find_state(cwd, legacy=False):
    """State of the run that owns cwd: own worktree first, then the main checkout.
    The 1.0 path (.cursor/pipeline) is read only on request: it may belong to a live 1.0 session."""
    top, root = toplevel(cwd), main_root(cwd)
    if not root:
        return non_git_state(cwd)
    candidates = []
    for base in dict.fromkeys(p for p in (top, root) if p):
        candidates.append((base, os.path.join(base, STATE_DIR, "state.json")))
    if legacy:
        candidates.append((root, os.path.join(root, LEGACY_STATE)))
    for base, p in candidates:
        if os.path.exists(p) and not is_tracked(base, p):
            try:
                with open(p, encoding="utf-8") as f:
                    return json.load(f), p, root
            except (OSError, ValueError):
                return None, p, root
    return None, os.path.join(root, STATE_DIR, "state.json"), root


def non_git_state(cwd):
    """Only the explicitly reserved, exact workspace root owns a non-Git run."""
    root = os.path.realpath(cwd)
    directory = non_git_state_dir(root)
    path = os.path.join(directory, "state.json")
    try:
        if os.path.realpath(directory) != directory or not stat.S_ISREG(os.lstat(path).st_mode):
            return None, None, None
        info = os.stat(directory)
        if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) & 0o077:
            return None, None, None
        with open(path, encoding="utf-8") as f:
            st = json.load(f)
        if (isinstance(st, dict) and st.get("mode") == "non-git"
                and st.get("workspace") == root
                and re.fullmatch(r"[a-f0-9]{32}", str(st.get("run_id", "")))):
            return st, path, root
    except (OSError, ValueError):
        pass
    return None, None, None


# ---------------------------------------------------------------- preflight

def verify_candidates(root, non_git=False):
    out = []
    def safe(p):
        return not non_git or os.path.realpath(p) == p

    mk = os.path.join(root, "Makefile")
    if safe(mk) and os.path.isfile(mk):
        text = open(mk, encoding="utf-8", errors="replace").read()
        targets = re.findall(r"^([A-Za-z0-9_./-]+):(?!=)", text, re.M)
        out += [f"make {t}" for t in targets if re.search(r"ci|check|test|lint|verify|e2e", t)]
    pkg = os.path.join(root, "package.json")
    if safe(pkg) and os.path.isfile(pkg):
        try:
            scripts = json.load(open(pkg, encoding="utf-8")).get("scripts", {})
            out += [f"npm run {k}" for k in scripts if re.search(r"ci|check|test|lint|typecheck|e2e", k)]
        except ValueError:
            pass
    wf = os.path.join(root, ".github", "workflows")
    if safe(wf) and os.path.isdir(wf):
        out += [f"ci: .github/workflows/{n}" for n in sorted(os.listdir(wf)) if n.endswith((".yml", ".yaml"))]
    return out


def publish_new_state(candidate, state_path, top, non_git=False):
    """Reserve a free path, or archive a finished run before replacing it."""
    if not non_git and is_tracked(top, state_path):
        return False
    try:
        os.link(candidate, state_path)
        return True
    except FileExistsError:
        pass

    if os.path.islink(state_path):
        return False
    try:
        import fcntl
    except ImportError:
        return False  # no safe in-place rollover on this platform; use another worktree

    with open(state_path, "rb") as previous:
        fcntl.flock(previous, fcntl.LOCK_EX)
        original = os.fstat(previous.fileno())
        if not os.path.samestat(original, os.lstat(state_path)):
            return False  # another starter replaced the state while this process waited
        raw = previous.read()
        try:
            state = json.loads(raw)
        except (UnicodeError, ValueError):
            return False
        if not isinstance(state, dict) or state.get("phase") != "done":
            return False
        if non_git and (state.get("mode") != "non-git" or state.get("workspace") != top):
            return False

        name = SLUG.sub("-", str(state.get("task") or "run"))[:60]
        digest = hashlib.sha256(raw).hexdigest()[:16]
        archive = os.path.join(os.path.dirname(state_path), "archive")
        if non_git and os.path.islink(archive):
            return False
        os.makedirs(archive, exist_ok=True)
        saved = os.path.join(archive, f"state-{name}-{original.st_ino:x}-{digest}.json")
        try:
            os.link(state_path, saved)
        except FileExistsError:
            # A restart can see the backup already linked before a previous interruption.
            if not os.path.samefile(state_path, saved):
                raise FileExistsError(f"archive path already occupied: {saved}")
        os.replace(candidate, state_path)
        print(f"OK archived_state={saved}")
        return True


def preflight(cwd, new_task=None):
    blocked, ok = [], []
    top = toplevel(cwd)
    if not top:
        print(f"BLOCKED not a git repository: {cwd} → cd into the project repo, or explicitly select the authorized non-Git project with --workspace PATH")
        return 3
    root = main_root(cwd) or top
    ok.append(f"root={root}")
    if top != root:
        ok.append(f"worktree={top}")
    sid = (os.environ.get("PIPELINE_SESSION_ID")
           or os.environ.get("CLAUDE_CODE_SESSION_ID")
           or os.environ.get("CODEX_THREAD_ID"))
    ok.append(f"session={sid or 'unknown'} (write the id or null to state.session)")

    # New tasks own this checkout. Existing 1.1 runs may still live in main.
    if new_task is None:
        _, state_path, _ = find_state(cwd)
    else:
        state_path = os.path.join(top, STATE_DIR, "state.json")
        if top != root:
            parent, parent_path, _ = find_state(root)
            if not isinstance(parent, dict):
                try:
                    os.stat(parent_path)
                except FileNotFoundError:
                    unreadable = False
                except OSError:
                    unreadable = True
                else:
                    unreadable = not is_tracked(root, parent_path)
                if unreadable:
                    print(f"BLOCKED unreadable parent state: {parent_path} → check the file and its access")
                    return 3
            elif parent.get("phase") != "done":
                worktree = parent.get("worktree")
                if isinstance(worktree, str) and worktree and (
                    os.path.realpath(os.path.join(root, worktree)) == os.path.realpath(top)
                ):
                    print(f"BLOCKED checkout belongs to the run in {parent_path} → use a separate worktree")
                    return 3
    d = os.path.dirname(state_path)
    try:
        os.makedirs(d, exist_ok=True)
        gi = os.path.join(d, ".gitignore")
        if not os.path.exists(gi):
            with open(gi, "w") as f:
                f.write("*\n")
        with tempfile.TemporaryDirectory(dir=d) as probe:
            if new_task is not None:
                candidate = os.path.join(probe, "state.json")
                with open(candidate, "w", encoding="utf-8") as initial:
                    json.dump({"task": new_task, "run_id": uuid.uuid4().hex,
                               "session": sid, "phase": "preflight"}, initial)
                if not publish_new_state(candidate, state_path, top):
                    print(f"BLOCKED existing state: {state_path} → inspect its task and phase; "
                          "resume that run or retry --new in a separate worktree")
                    return 3
        ok.append(f"state_dir={d}")
    except OSError as e:
        blocked.append(f"cannot write {d}: {e.strerror} → use an authorized writable checkout")

    legacy = os.path.join(root, LEGACY_STATE)
    if os.path.exists(legacy) and (new_task is not None or not os.path.exists(state_path)):
        ok.append(f"legacy_state={legacy} (a /pipeline 1.0 run: do not move or resume it unless the user says so; new task → own worktree and state)")

    ok.append(f"branch={git(['rev-parse', '--abbrev-ref', 'HEAD'], top)}")
    upstream = git(["rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}"], top)
    ok.append(f"upstream={upstream or 'none'}")
    base = git(["symbolic-ref", "--short", "refs/remotes/origin/HEAD"], root)
    if not base:
        for b in ("origin/main", "origin/master", "main", "master"):
            if git(["rev-parse", "--verify", "--quiet", b], root):
                base = f"{b} (guessed: origin/HEAD not set)"
                break
    ok.append(f"base={base or 'unknown → ruling: pick the branch PRs go to'}")
    ok.append(f"dirty={'yes' if git(['status', '--porcelain'], top) else 'no'}")

    remote = git(["remote", "get-url", "origin"], root)
    if remote:
        reach = git(["ls-remote", "--exit-code", "origin", "HEAD"], root, timeout=15)
        ok.append("remote=ok" if reach is not None else
                  "remote=unreachable (fetch/push will fail: ask for network or auth now if the run must push)")
        if "github.com" in remote:
            if not shutil.which("gh"):
                ok.append("gh=missing (PR step will need it)")
            else:
                r = subprocess.run(["gh", "auth", "status"], capture_output=True, text=True)
                ok.append("gh=ok" if r.returncode == 0 else "gh=not-authenticated (PR step will need `gh auth login`)")
    else:
        ok.append("remote=none")

    for c in verify_candidates(root):
        ok.append(f"verify_candidate={c}")
    for line in ok:
        print("OK", line)
    for line in blocked:
        print("BLOCKED", line)
    return 3 if blocked else 0


# --------------------------------------------------------------- diff-guard

TEST_PATH = re.compile(r"(^|/)(tests?|__tests__|spec|specs|e2e|testing)(/|$)|"
                       r"(_test|\.test|\.spec|_spec|Test|Tests|IT)\.[A-Za-z]+$|(^|/)test_[^/]+$")
SKIP_IN_TESTS = re.compile(
    r"\.skip\(|\.only\(|\bxit\(|\bxdescribe\(|\bit\.todo\(|@pytest\.mark\.(skip|xfail)|pytest\.skip\(|"
    r"\bt\.Skip\(|@Disabled|@Ignore\b|unittest\.skip|#\[ignore\]|\bskip\s*\(\s*\)")
SUPPRESS_ANY = re.compile(
    r"eslint-disable|@ts-ignore|@ts-expect-error|#\s*noqa|type:\s*ignore|//\s*nolint|#\[allow\(|"
    r"@SuppressWarnings|--passWithNoTests|continue-on-error:\s*true|\|\|\s*true\b")
ASSERT = re.compile(r"\bassert\w*!?\s*\(|\bassert\b|self\.assert\w+|\bexpect\s*\(|\.should\b|"
                    r"\bassertThat\b|\bt\.(Error|Fatal)\w*\(|\brequire\.\w+\(|\bXCTAssert\w*")
SNAPSHOT = re.compile(r"__snapshots__/|\.snap$|(^|/)golden/|\.golden$")
CI_PATH = re.compile(r"(^|/)\.github/workflows/|(^|/)\.gitlab-ci|(^|/)\.circleci/|(^|/)Makefile$|"
                     r"(^|/)(pytest\.ini|tox\.ini|setup\.cfg|pyproject\.toml|package\.json|tsconfig[^/]*\.json|"
                     r"jest\.config[^/]*|vitest\.config[^/]*|playwright\.config[^/]*|\.eslintrc[^/]*|eslint\.config[^/]*|"
                     r"ruff\.toml|\.pre-commit-config\.yaml)$")


def norm_glob(g, top):
    g = g.strip()
    if os.path.isabs(g):
        g = os.path.relpath(g, top)
    while g.startswith("./"):
        g = g[2:]
    return g


def in_scope(path, globs):
    for g in globs:
        if not g:
            continue
        if path == g or path.startswith(g.rstrip("/") + "/"):
            return True
        variants = {g, g.replace("**/", ""), g.replace("/**", "")}
        if any(fnmatch.fnmatchcase(path, v) for v in variants):
            return True
        if g.endswith("/**") and path.startswith(g[:-3] + "/"):
            return True
    return False


ARTIFACT = re.compile(r"(^|/)(__pycache__|\.pytest_cache|\.mypy_cache|\.ruff_cache|node_modules|\.tox|\.venv|"
                      r"\.DS_Store|htmlcov|\.coverage|\.next|\.turbo|\.pipeline)(/|$)|\.py[co]$")


# ------------------------------------------------------------ non-Git mode
MAX_WORKSPACE_BYTES = 256 * 1024 * 1024
MAX_WORKSPACE_FILES = 10000


def digest(data):
    return hashlib.sha256(data).hexdigest()


def non_git_state_dir(root):
    state_home = os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state")
    parent = os.path.realpath(state_home)
    return os.path.join(parent, "pipeline", "workspaces", digest(root.encode()))


def manifest_bytes(manifest):
    return json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode()


def regular_bytes(path, limit=MAX_WORKSPACE_BYTES):
    """Read a bounded regular file, without following a symlink or blocking on a FIFO."""
    if os.path.realpath(path) != path:
        raise ValueError(f"symlink in file path: {path}")
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as f:
        before = os.fstat(f.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_size > limit:
            raise ValueError(f"not a regular file within workspace size limit: {path}")
        data = f.read(before.st_size + 1)
        after = os.fstat(f.fileno())
        if len(data) > limit or len(data) != before.st_size or before.st_mtime_ns != after.st_mtime_ns:
            raise ValueError(f"file changed during scan or exceeded size limit: {path}")
        return data, stat.S_IMODE(before.st_mode)


def scan_workspace(root, backup=None, targets=None):
    """Snapshot project files, skipping known build artefacts; never traverse symlinks."""
    manifest, total = {}, 0

    def record(rel, path):
        nonlocal total
        if os.path.islink(path):
            manifest[rel] = {"link": os.readlink(path)}
        else:
            data, mode = regular_bytes(path, MAX_WORKSPACE_BYTES - total)
            total += len(data)
            manifest[rel] = {"sha": digest(data), "mode": mode}
            if backup is not None:
                dest = os.path.join(backup, rel)
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                with open(dest, "xb") as f:
                    f.write(data)
        if len(manifest) > MAX_WORKSPACE_FILES:
            raise ValueError("workspace exceeds file-count limit")

    if targets is not None:
        for rel in targets:
            path = os.path.join(root, rel)
            parent = os.path.dirname(path)
            if os.path.realpath(parent) != parent or os.path.islink(path):
                raise ValueError(f"targeted scope cannot contain symlinks: {rel}")
            while parent != root:
                if os.path.lexists(os.path.join(parent, ".git")):
                    raise ValueError(f"target is inside nested Git workspace: {rel}")
                parent = os.path.dirname(parent)
            if os.path.lexists(path):
                record(rel, path)
        return manifest

    def fail(exc):
        raise exc

    for directory, dirs, files in os.walk(root, onerror=fail, followlinks=False):
        if os.path.realpath(directory) != directory:
            raise ValueError(f"directory changed during scan: {directory}")
        for name in dirs[:] + files:
            path = os.path.join(directory, name)
            rel = os.path.relpath(path, root)
            if name == ".git":
                raise ValueError(f"nested Git workspace: {rel}")
            if ARTIFACT.search(rel):
                if name in dirs:
                    dirs.remove(name)
                continue
            if os.path.islink(path):
                if name in dirs:
                    dirs.remove(name)
                record(rel, path)
            elif name in files:
                record(rel, path)
    return manifest


def checked_baseline(st, root):
    run_dir = os.path.join(non_git_state_dir(root), "runs", st["run_id"])
    raw, _ = regular_bytes(os.path.join(run_dir, "manifest.json"))
    if digest(raw) != st.get("baseline_sha"):
        raise ValueError("baseline manifest missing or changed")
    saved = json.loads(raw)
    if saved["targets"] != st.get("targets"):
        raise ValueError("targeted file list changed since baseline")
    baseline = saved["files"]
    backup = os.path.join(run_dir, "baseline")
    for rel, meta in baseline.items():
        if "sha" in meta:
            data, _ = regular_bytes(os.path.join(backup, rel))
            if digest(data) != meta["sha"]:
                raise ValueError(f"baseline backup changed: {rel}")
    return baseline, backup


def normalize_targets(targets):
    if targets is None:
        return None
    files = set()
    for path in targets:
        rel = os.path.normpath(path)
        if (os.path.isabs(path) or rel in (".", "..") or rel.startswith("../")
                or ".git" in rel.split(os.sep) or ARTIFACT.search(rel)
                or any(c in rel for c in "*?[]")):
            raise ValueError(f"target must be an exact project-relative file, not an ignored path or glob: {path}")
        files.add(rel)
    if not files or len(files) > MAX_WORKSPACE_FILES:
        raise ValueError("targeted scope must contain 1–10000 exact file paths")
    return sorted(files)


def preflight_non_git(cwd, workspace, new_task, targets=None):
    root = os.path.realpath(workspace)
    home = os.path.realpath(os.path.expanduser("~"))
    try:
        if (not os.path.isabs(workspace) or root != os.path.realpath(cwd)
                or os.path.commonpath([root, home]) == root or not os.path.isdir(root)):
            raise ValueError("use the absolute path of the named project as the current directory, not home or an ancestor")
        # Refuse Git, even a broken repository for which rev-parse failed.
        ancestor = root
        while True:
            if os.path.lexists(os.path.join(ancestor, ".git")):
                raise ValueError("workspace is inside Git; use ordinary preflight")
            parent = os.path.dirname(ancestor)
            if parent == ancestor:
                break
            ancestor = parent
        if toplevel(root):
            raise ValueError("workspace is inside Git; use ordinary preflight")
        sid = (os.environ.get("PIPELINE_SESSION_ID")
               or os.environ.get("CLAUDE_CODE_SESSION_ID")
               or os.environ.get("CODEX_THREAD_ID"))
        directory = non_git_state_dir(root)
        path = os.path.join(directory, "state.json")
        if os.path.realpath(directory) != directory or os.path.commonpath([directory, root]) == root:
            raise ValueError("state must be in a non-symlinked local directory outside the workspace")
        if os.path.exists(directory) and (os.stat(directory).st_uid != os.getuid()
                                         or stat.S_IMODE(os.stat(directory).st_mode) & 0o077):
            raise ValueError("state directory must be private to the current user (0700)")
        if new_task is None:
            if targets is not None:
                raise ValueError("--scope is only for starting a run; resume uses its saved targets")
            st, _, _ = non_git_state(root)
            if not st:
                raise ValueError("no existing non-Git run; use --new TASK")
            checked_baseline(st, root)
        else:
            targets = normalize_targets(targets)
            if os.path.lexists(path):
                previous, _, _ = non_git_state(root)
                if not previous or previous.get("phase") != "done":
                    raise ValueError("existing state: resume its run or use another authorized workspace")
            os.makedirs(directory, mode=0o700, exist_ok=True)
            runs = os.path.join(directory, "runs")
            if os.path.islink(runs):
                raise ValueError("symlinked backups directory")
            os.makedirs(runs, mode=0o700, exist_ok=True)
            run_id = uuid.uuid4().hex
            run_dir = os.path.join(runs, run_id)
            os.mkdir(run_dir, mode=0o700)
            claimed = False
            try:
                backup = os.path.join(run_dir, "baseline")
                os.mkdir(backup, mode=0o700)
                baseline = scan_workspace(root, backup, targets)
                raw = manifest_bytes({"files": baseline, "targets": targets})
                with open(os.path.join(run_dir, "manifest.json"), "xb") as f:
                    f.write(raw)
                if scan_workspace(root, targets=targets) != baseline:
                    raise ValueError("workspace changed while taking baseline; retry in a quiet workspace")
                st = {"task": new_task, "run_id": run_id, "session": sid, "phase": "preflight",
                      "mode": "non-git", "workspace": root, "baseline_sha": digest(raw), "targets": targets}
                if targets is not None:
                    st["scope"] = targets
                with tempfile.TemporaryDirectory(dir=directory) as probe:
                    candidate = os.path.join(probe, "state.json")
                    with open(candidate, "w", encoding="utf-8") as f:
                        json.dump(st, f)
                    claimed = publish_new_state(candidate, path, root, non_git=True)
                if not claimed:
                    raise ValueError("existing state: another run owns this workspace")
            finally:
                if not claimed:
                    shutil.rmtree(run_dir)
        print("OK mode=non-git")
        print(f"OK root={root}")
        print(f"OK state_dir={directory}")
        print(f"OK session={sid or 'unknown'} (write the id or null to state.session)")
        print(f"OK baseline={os.path.join(directory, 'runs', st['run_id'], 'baseline')}")
        print(f"OK coverage={'targeted (only declared files; out-of-scope detection incomplete)' if st.get('targets') is not None else 'workspace'}")
        for cmd in verify_candidates(root, non_git=True):
            print(f"OK verify_candidate={cmd}")
        return 0
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"BLOCKED non-Git preflight: {exc}")
        return 3


def non_git_findings(root, st, baseline, backup, current, names):
    scope = [norm_glob(g, root) for g in (st.get("scope") or [])]
    arts = st.get("artifacts") or {}
    allowed = scope + [norm_glob(arts.get(k) or "", root) for k in ("plan", "spec")]
    findings = [] if scope else ["no_scope state.scope is empty → copy file paths from the plan into state.scope"]
    for name in sorted(names):
        if scope and not in_scope(name, allowed):
            findings.append(f"out_of_scope {name}")
        before, after = baseline.get(name, {}), current.get(name, {})
        if "link" in before or "link" in after:
            findings.append(f"symlink_changed {name}")
            continue
        if SNAPSHOT.search(name):
            findings.append(f"snapshot_changed {name}")
        if CI_PATH.search(name):
            findings.append(f"ci_config_changed {name}")
        old = regular_bytes(os.path.join(backup, name))[0] if before else b""
        new = regular_bytes(os.path.join(root, name))[0] if after else b""
        if after and digest(new) != after["sha"]:
            raise ValueError(f"file changed during review: {name}")
        try:
            if len(old) + len(new) > 2 * 1024 * 1024:
                findings.append(f"large_file_review_required {name}")
                continue
            old_lines, new_lines = old.decode().splitlines(), new.decode().splitlines()
        except UnicodeError:
            continue  # binary data still participates in scope and freshness
        is_test = bool(TEST_PATH.search(name))
        removed = added = 0
        for op, i, j, k, l in difflib.SequenceMatcher(None, old_lines, new_lines).get_opcodes():
            if op == "equal":
                continue
            for body in new_lines[k:l]:
                if (is_test and SKIP_IN_TESTS.search(body)) or SUPPRESS_ANY.search(body):
                    findings.append(f"weakened_check {name}: {body.strip()[:120]}")
                added += int(is_test and bool(ASSERT.search(body)))
            removed += sum(int(is_test and bool(ASSERT.search(body))) for body in old_lines[i:j])
        if removed > added:
            findings.append(f"assertions_removed {name}: -{removed} +{added}")
    return findings


def diff_guard_non_git(root, st, base, expect_sha):
    try:
        if base:
            raise ValueError("non-Git runs use their saved baseline; omit BASE")
        baseline, backup = checked_baseline(st, root)
        scope = [norm_glob(g, root) for g in (st.get("scope") or [])]
        if any(g in (".", "..") or g.startswith("../") or ARTIFACT.search(g) for g in scope):
            raise ValueError("state.scope includes an ignored or outside path")
        targets = st.get("targets")
        if targets is not None:
            allowed = set(targets)
            if any(g not in allowed for g in scope):
                raise ValueError("state.scope extends outside the targeted baseline")
            print("OK coverage=targeted (only declared files; out-of-scope detection incomplete)")
        current = scan_workspace(root, targets=targets)
        names = {n for n in baseline.keys() | current.keys() if baseline.get(n) != current.get(n)}
        sha = digest(manifest_bytes({"baseline": st["baseline_sha"], "current": current}))[:16]
        findings = non_git_findings(root, st, baseline, backup, current, names)
        print(f"BASE baseline {st['baseline_sha'][:12]}")
        print(f"TREE {root}")
        print(f"DIFF_SHA {sha} files={len(names)}")
        if expect_sha and expect_sha != sha:
            print(f"BLOCKED stale verify: state.verify.diff_sha={expect_sha} ≠ {sha} → rerun verify.cmd and record the new sha")
            return 3
        for name in sorted(names):
            print("CHANGED", name)
        for finding in findings:
            print("FINDING", finding)
        if not findings:
            print("OK no findings")
        if expect_sha:
            print("OK fresh: files unchanged since verify")
            return 0
        return 1 if findings else 0
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"BLOCKED non-Git diff-guard: {exc}")
        return 3


def untracked(top):
    """Untracked files without build artefacts (a run of tests must not look like a scope breach)."""
    out = (git(["ls-files", "--others", "--exclude-standard"], top) or "").splitlines()
    return [n for n in out if n and not ARTIFACT.search(n)]


def diff_fingerprint(top, mb, names):
    h = hashlib.sha256()
    h.update((git(["diff", "--no-renames", "--binary", mb], top) or "").encode())
    for n in sorted(untracked(top)):
        h.update(n.encode())
        h.update((git(["hash-object", "--", n], top) or "missing").encode())
    return h.hexdigest()[:16]


def diff_guard(cwd, base, expect_sha):
    st, _, root = find_state(cwd)
    st = st or {}
    top = toplevel(cwd)
    if not top:
        if st.get("mode") == "non-git":
            return diff_guard_non_git(root, st, base, expect_sha)
        print("BLOCKED not a git repository")
        return 3
    wt = st.get("worktree")
    if wt and top == root:  # run from the main checkout → check the run's worktree
        cand = wt if os.path.isabs(wt) else os.path.join(root, wt)
        if os.path.isdir(cand):
            top = toplevel(cand) or top
    base = base or (st.get("base") or "origin/main").split(" ")[0]
    mb = git(["merge-base", base, "HEAD"], top)
    if not mb:
        print(f"BLOCKED unknown base {base} → git fetch, or pass BASE")
        return 3

    names = set((git(["diff", "--no-renames", "--name-only", mb], top) or "").splitlines())
    names |= set(untracked(top))
    names.discard("")
    patch = git(["diff", "--no-renames", "-U0", mb], top) or ""

    findings = []
    scope = [norm_glob(g, top) for g in (st.get("scope") or [])]
    if scope:
        arts = st.get("artifacts") or {}
        allowed = scope + [norm_glob(arts.get(k) or "", top) for k in ("plan", "spec")]
        findings += [f"out_of_scope {n}" for n in sorted(names) if not in_scope(n, allowed)]
    else:
        findings.append("no_scope state.scope is empty → copy file paths from the plan into state.scope")

    cur, added, removed = None, {}, {}
    for line in patch.splitlines():
        if line.startswith("diff --git"):
            cur = None
            continue
        if line.startswith("--- "):
            cur = line[6:] if line.startswith("--- a/") else cur
            continue
        if line.startswith("+++ "):
            if line.startswith("+++ b/"):
                cur = line[6:]
            continue
        if cur is None or not line[:1] in "+-":
            continue
        body = line[1:]
        is_test = bool(TEST_PATH.search(cur))
        if line.startswith("+"):
            if (is_test and SKIP_IN_TESTS.search(body)) or SUPPRESS_ANY.search(body):
                findings.append(f"weakened_check {cur}: {body.strip()[:120]}")
        if is_test and ASSERT.search(body):
            bucket = added if line.startswith("+") else removed
            bucket[cur] = bucket.get(cur, 0) + 1
    for f, n in sorted(removed.items()):
        if n > added.get(f, 0):
            findings.append(f"assertions_removed {f}: -{n} +{added.get(f, 0)}")
    for n in sorted(names):
        if SNAPSHOT.search(n):
            findings.append(f"snapshot_changed {n}")
        if CI_PATH.search(n):
            findings.append(f"ci_config_changed {n}")

    sha = diff_fingerprint(top, mb, names)
    print(f"BASE {base} {mb[:12]}")
    print(f"TREE {top}")
    print(f"DIFF_SHA {sha} files={len(names)}")
    if expect_sha and expect_sha != sha:
        print(f"BLOCKED stale verify: state.verify.diff_sha={expect_sha} ≠ {sha} → rerun verify.cmd and record the new sha")
        return 3
    for f in findings:
        print("FINDING", f)
    if not findings:
        print("OK no findings")
    if expect_sha:  # freshness mode: findings were already judged at verify time
        print("OK fresh: code unchanged since verify")
        return 0
    return 1 if findings else 0


# --------------------------------------------------------------------- hook

def transcript_runs_pipeline(path):
    if not path:
        return False
    try:
        with open(os.path.expanduser(path), "rb") as f:
            data = f.read()
    except OSError:
        return False
    return any(m in data for m in MARKERS)


def owns_run(st, ev):
    """Session binding: state.session if recorded, else the transcript shows a /pipeline invocation."""
    if st.get("session"):
        return st["session"] == ev.get("session_id")
    if st.get("mode") == "non-git":
        return False  # no Git tracking guard; require a session binding
    return transcript_runs_pipeline(ev.get("transcript_path"))


def hook(raw):
    try:
        ev = json.loads(raw or "{}")
    except ValueError:
        return 0
    if ev.get("hook_event_name") != "Stop":
        return 0
    cwd = ev.get("cwd") or os.getcwd()
    st, path, root = find_state(cwd)
    if not st or st.get("phase") in (None, "done") or st.get("blocked"):
        return 0
    if not owns_run(st, ev):
        return 0
    task = SLUG.sub("-", str(st.get("task", "run")))[:60] or "run"
    phase = SLUG.sub("-", str(st.get("phase")))[:20]

    if ev.get("background_tasks") or phase == "clarify":
        return 0  # waiting for background work / brainstorming dialogue with the user

    guard_path = os.path.join(os.path.dirname(path), ".stop-guard.json")
    try:
        guards = json.load(open(guard_path))
    except (OSError, ValueError):
        guards = {}
    sid = str(ev.get("session_id"))
    g = guards.get(sid, {})
    head = None if st.get("mode") == "non-git" else git(["rev-parse", "HEAD"], cwd)
    mark = [st.get("updated"), head]
    run_id = st.get("run_id")
    if g.get("phase") != phase or g.get("run_id") != run_id:
        g = {"phase": phase, "run_id": run_id, "in_phase": 0, "noprog": 0, "mark": None}
    g["noprog"] = g["noprog"] + 1 if g.get("mark") == mark else 1
    g["in_phase"] += 1
    g["mark"], g["at"] = mark, int(time.time())
    guards[sid] = g
    try:
        with open(guard_path, "w") as f:
            json.dump(guards, f)
    except OSError:
        pass
    if g["noprog"] > NO_PROGRESS_BLOCKS or g["in_phase"] > BLOCKS_PER_PHASE:
        return 0
    print(json.dumps({
        "decision": "block",
        "reason": (f"/pipeline «{task}» не закончен, фаза {phase}. Продолжай по {path}. "
                   f"Ждёшь ответа пользователя или он просил паузу — запиши причину в state.blocked и закончи ход. "
                   f"Ждёшь долгую команду — запусти её фоново."),
    }, ensure_ascii=False))
    return 0


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    cmd, rest = argv[1], argv[2:]
    if cmd == "preflight":
        if "--workspace" in rest:
            i = rest.index("--workspace")
            if i + 1 >= len(rest):
                return 2
            workspace = rest[i + 1]
            rest = rest[:i] + rest[i + 2:]
            targets = None
            while "--scope" in rest:
                i = rest.index("--scope")
                if i + 1 >= len(rest):
                    return 2
                targets = (targets or []) + [rest[i + 1]]
                rest = rest[:i] + rest[i + 2:]
            if not rest:
                return preflight_non_git(os.getcwd(), workspace, None, targets)
            if len(rest) == 2 and rest[0] == "--new" and rest[1].strip():
                return preflight_non_git(os.getcwd(), workspace, rest[1], targets)
            return 2
        if not rest:
            return preflight(os.getcwd())
        if len(rest) == 2 and rest[0] == "--new" and rest[1].strip():
            return preflight(os.getcwd(), rest[1])
        print("usage: pipeline.py preflight [--new TASK] [--workspace PATH] [--scope FILE ...]", file=sys.stderr)
        return 2
    if cmd == "diff-guard":
        expect = None
        if "--expect-sha" in rest:
            i = rest.index("--expect-sha")
            expect = rest[i + 1] if i + 1 < len(rest) else ""
            rest = rest[:i] + rest[i + 2:]
        return diff_guard(os.getcwd(), rest[0] if rest else None, expect)
    if cmd == "hook":
        try:
            return hook(sys.stdin.read())
        except Exception:  # a hook must never break the session
            return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
