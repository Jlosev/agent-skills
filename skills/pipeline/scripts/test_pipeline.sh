#!/usr/bin/env bash
# Self-tests for pipeline.py: every gate must fail when it should.
# Run: bash skills/pipeline/scripts/test_pipeline.sh   (macOS and Linux)
set -u
pipeline_script="$(cd "$(dirname "$0")" && pwd)/pipeline.py"
run_pipeline() { python3 -I "$pipeline_script" "$@"; }
PY=run_pipeline
T=$(cd "$(mktemp -d "${TMPDIR:-/tmp}/pipeline-test.XXXXXX")" && pwd -P)
trap 'rm -rf "$T"' EXIT
fails=0
check() { if [ "$2" -eq 0 ]; then echo "ok   $1"; else echo "FAIL $1"; fails=$((fails + 1)); fi; }
# setst FILE key=json ... : portable in-place edit of a state file
setst() { f=$1; shift; python3 -I - "$f" "$@" <<'EOF'
import json, sys
p = sys.argv[1]; d = json.load(open(p))
for kv in sys.argv[2:]:
    k, v = kv.split("=", 1); d[k] = json.loads(v)
json.dump(d, open(p, "w"))
EOF
}
export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t
unset PIPELINE_SESSION_ID CODEX_THREAD_ID CLAUDE_CODE_SESSION_ID

# --- repo fixture
R="$T/repo"; mkdir -p "$R/src/sub" "$R/tests" "$R/docs"
cd "$R" && git init -q -b main
printf 'def f():\n    return 1\n' > src/a.py
printf 'from src.a import f\n\ndef test_f():\n    assert f() == 1\n    assert f() != 2\n' > tests/test_a.py
printf 'from src.a import f\n\ndef test_g():\n    assert f()\n' > tests/test_b.py
printf '#[test]\nfn t() {\n    assert_eq!(1, 1);\n}\n' > tests/lib_test.rs
printf 'class ATest {\n  void t() { assertThat(1).isEqualTo(1); }\n}\n' > tests/ATest.java
printf 'ci:\n\techo ci\nlint:\n\techo lint\n' > Makefile
echo keep > docs/readme.md
git add -A && git commit -qm init

# --- preflight
out=$(cd "$T" && $PY preflight); rc=$?
check "preflight outside git → blocked (3)" $([ $rc -eq 3 ] && echo "$out" | grep -q '^BLOCKED not a git'; echo $?)
out=$(cd "$R" && CLAUDE_CODE_SESSION_ID=s1 $PY preflight); rc=$?
check "preflight in repo → 0" $([ $rc -eq 0 ]; echo $?)
check "preflight creates self-ignored .pipeline" $([ -f "$R/.pipeline/.gitignore" ] && [ -z "$(git -C "$R" status --porcelain)" ]; echo $?)
check "preflight lists make ci" $(echo "$out" | grep -q 'verify_candidate=make ci'; echo $?)
check "preflight reports session id" $(echo "$out" | grep -q 'session=s1'; echo $?)
out=$(cd "$R" && CODEX_THREAD_ID=codex1 $PY preflight)
check "preflight recognizes Codex" $(echo "$out" | grep -q 'session=codex1'; echo $?)
out=$(cd "$R" && PIPELINE_SESSION_ID=custom CODEX_THREAD_ID=codex1 CLAUDE_CODE_SESSION_ID=s1 $PY preflight)
check "explicit harness session wins" $(echo "$out" | grep -q 'session=custom'; echo $?)
out=$(cd "$R" && $PY preflight)
check "preflight can run without a session" $(echo "$out" | grep -q 'session=unknown'; echo $?)
check "preflight reports remote=none" $(echo "$out" | grep -q 'remote=none'; echo $?)
check "preflight guesses base without origin/HEAD" $(echo "$out" | grep -q 'base=main (guessed'; echo $?)
git -C "$R" worktree add -q "$R/.pipeline/worktrees/x" -b feat/x
W="$R/.pipeline/worktrees/x"
check "worktree under .pipeline/ → main status clean, no exclude needed" $([ -z "$(git -C "$R" status --porcelain)" ] && ! grep -q worktrees "$R/.git/info/exclude"; echo $?)
out=$(cd "$W" && $PY preflight)
check "preflight in worktree → state in main root" $(echo "$out" | grep -q "^OK state_dir=$R/.pipeline"; echo $?)

# --- diff-guard
S="$R/.pipeline/state.json"
echo '{"task":"t","phase":"execute","base":"main","worktree":".pipeline/worktrees/x","scope":["src/**/*.py","./tests/test_a.py","tests/lib_test.rs","tests/ATest.java","tests/test_b.py"],"blocked":null,"updated":"1"}' > "$S"
printf 'def f():\n    return 1  # same\n' > "$W/src/a.py"
mkdir -p "$W/src/sub" && printf 'def g():\n    return [1,2].skip(1) if False else 2\n' > "$W/src/sub/c.py"
out=$(cd "$W" && $PY diff-guard); rc=$?
check "diff-guard in-scope (**/ zero dirs, ./ prefix) → 0" $([ $rc -eq 0 ]; echo $?)
check "diff-guard .skip( in product code → no finding" $(! echo "$out" | grep -q weakened_check; echo $?)
out=$(cd "$R" && $PY diff-guard)
check "diff-guard from main root checks run worktree" $(echo "$out" | grep -q "^TREE $W"; echo $?)
mkdir -p "$W/docs/заметки" && echo x > "$W/docs/заметки/план.md"
out=$(cd "$W" && $PY diff-guard); rc=$?
check "diff-guard out-of-scope cyrillic path → 1, readable" $([ $rc -eq 1 ] && echo "$out" | grep -q 'out_of_scope docs/заметки/план.md'; echo $?)
rm -rf "$W/docs/заметки"
printf 'import pytest\nfrom src.a import f\n\n@pytest.mark.skip\ndef test_f():\n    pass\n' > "$W/tests/test_a.py"
out=$(cd "$W" && $PY diff-guard)
check "diff-guard skip marker in test → finding" $(echo "$out" | grep -q 'weakened_check tests/test_a.py'; echo $?)
check "diff-guard removed asserts → finding" $(echo "$out" | grep -q 'assertions_removed tests/test_a.py'; echo $?)
git -C "$W" checkout -q -- tests/test_a.py
git -C "$W" rm -q tests/test_b.py
out=$(cd "$W" && $PY diff-guard)
check "diff-guard deleted test file → assertions_removed" $(echo "$out" | grep -q 'assertions_removed tests/test_b.py'; echo $?)
git -C "$W" checkout -q HEAD -- tests/test_b.py
printf '#[test]\nfn t() {\n}\n' > "$W/tests/lib_test.rs"
printf 'class ATest {\n  void t() { }\n}\n' > "$W/tests/ATest.java"
out=$(cd "$W" && $PY diff-guard)
check "diff-guard Rust assert_eq! removed → finding" $(echo "$out" | grep -q 'assertions_removed tests/lib_test.rs'; echo $?)
check "diff-guard Java assertThat removed → finding" $(echo "$out" | grep -q 'assertions_removed tests/ATest.java'; echo $?)
git -C "$W" checkout -q -- tests/lib_test.rs tests/ATest.java
printf 'def f():  # noqa\n    return 1\n' > "$W/src/a.py"
out=$(cd "$W" && $PY diff-guard)
check "diff-guard linter suppression → finding" $(echo "$out" | grep -q 'weakened_check src/a.py'; echo $?)
printf 'def f():\n    return 1  # same\n' > "$W/src/a.py"
echo 'x' >> "$W/Makefile"
out=$(cd "$W" && $PY diff-guard)
check "diff-guard CI config change → finding" $(echo "$out" | grep -q 'ci_config_changed Makefile'; echo $?)
git -C "$W" checkout -q -- Makefile
mkdir -p "$W/src/__pycache__" "$W/node_modules/x" && echo b > "$W/src/__pycache__/a.cpython-314.pyc" && echo j > "$W/node_modules/x/i.js"
out=$(cd "$W" && $PY diff-guard); rc=$?
check "diff-guard ignores build artefacts (__pycache__, node_modules)" $([ $rc -eq 0 ]; echo $?)
out=$(cd "$W" && $PY diff-guard nope-ref); rc=$?
check "diff-guard unknown base → blocked (3)" $([ $rc -eq 3 ]; echo $?)
sha1=$(cd "$W" && $PY diff-guard | awk '/^DIFF_SHA/{print $2}')
printf 'def g():\n    return 3\n' > "$W/src/sub/c.py"
sha2=$(cd "$W" && $PY diff-guard | awk '/^DIFF_SHA/{print $2}')
check "diff sha changes with untracked file content" $([ -n "$sha1" ] && [ "$sha1" != "$sha2" ]; echo $?)
out=$(cd "$W" && $PY diff-guard --expect-sha "$sha1"); rc=$?
check "diff-guard --expect-sha stale → blocked (3)" $([ $rc -eq 3 ] && echo "$out" | grep -q 'stale verify'; echo $?)
out=$(cd "$W" && $PY diff-guard --expect-sha "$sha2"); rc=$?
check "diff-guard --expect-sha fresh → 0" $([ $rc -eq 0 ]; echo $?)
echo 'x' >> "$W/Makefile"; sha3=$(cd "$W" && $PY diff-guard | awk '/^DIFF_SHA/{print $2}')
out=$(cd "$W" && $PY diff-guard --expect-sha "$sha3"); rc=$?
check "diff-guard --expect-sha fresh with accepted finding → 0" $([ $rc -eq 0 ] && echo "$out" | grep -q 'FINDING ci_config_changed'; echo $?)
git -C "$W" checkout -q -- Makefile

# --- hook
TR="$T/transcript.jsonl"; printf '%s\n' '{"x":"Base directory for this skill: /u/.claude/skills/pipeline\n\n# /pipeline"}' > "$TR"
TR0="$T/other.jsonl"; echo '{"x":"hello"}' > "$TR0"
LOG="$T/notify.log"; printf '#!/bin/sh\necho "$@" >> %s\n' "$LOG" > "$T/notify"; chmod +x "$T/notify"
export PIPELINE_NOTIFY_CMD="$T/notify"
ev() { printf '{"hook_event_name":"%s","cwd":"%s","session_id":"%s","transcript_path":"%s","stop_hook_active":true,"background_tasks":%s}' "$1" "${CWD:-$W}" "${SID:-s1}" "$2" "${3:-[]}"; }
reset_guard() { rm -f "$R/.pipeline/.stop-guard.json" "$W/.pipeline/.stop-guard.json"; }

out=$(ev Stop "$TR" | $PY hook)
check "hook active run (real marker) → block" $(echo "$out" | grep -q '"decision": "block"'; echo $?)
out=$(ev Stop "$TR0" | $PY hook)
check "hook session without /pipeline → allow" $([ -z "$out" ]; echo $?)
out=$(ev Stop "$TR" '[{"type":"subagent"}]' | $PY hook)
check "hook background task running → allow" $([ -z "$out" ]; echo $?)
reset_guard; ev Stop "$TR" | $PY hook >/dev/null; ev Stop "$TR" | $PY hook >/dev/null
out=$(ev Stop "$TR" | $PY hook)
check "hook 3rd block without progress → allow without dispatch" $([ -z "$out" ] && [ ! -s "$LOG" ]; echo $?)
reset_guard; n=0
for i in 1 2 3 4 5 6 7 8; do setst "$S" "updated=\"u$i\""; o=$(ev Stop "$TR" | $PY hook); [ -n "$o" ] && n=$((n + 1)); done
check "hook touching state each time → capped at 6 blocks" $([ $n -eq 6 ]; echo $?)
reset_guard; setst "$S" 'session="s1"'
out=$(SID=s2 ev Stop "$TR" | $PY hook)
check "hook other session id (state.session) → allow" $([ -z "$out" ]; echo $?)
out=$(SID=s1 ev Stop "$TR0" | $PY hook)
check "hook state.session match → block without marker" $(echo "$out" | grep -q '"decision": "block"'; echo $?)
setst "$S" 'session=null'
mkdir -p "$W/.pipeline" && echo '*' > "$W/.pipeline/.gitignore"
echo '{"task":"own","phase":"done","blocked":null}' > "$W/.pipeline/state.json"
reset_guard; out=$(ev Stop "$TR" | $PY hook)
check "hook worktree with own done state → allow" $([ -z "$out" ]; echo $?)
rm -rf "$W/.pipeline"
setst "$S" 'blocked="need token"'
out=$(ev Stop "$TR" | $PY hook)
check "hook blocked set → allow" $([ -z "$out" ]; echo $?)
setst "$S" 'blocked=null' 'phase="clarify"'
out=$(ev Stop "$TR" | $PY hook)
check "hook clarify (dialogue) → allow" $([ -z "$out" ]; echo $?)
setst "$S" 'phase="done"'
out=$(ev Stop "$TR" | $PY hook)
check "hook phase done → allow" $([ -z "$out" ]; echo $?)
setst "$S" 'phase="verify"' 'task="x\"; echo pwned #"'
reset_guard; out=$(ev Stop "$TR" | $PY hook)
check "hook sanitizes task text" $(echo "$out" | grep -q '«x-echo-pwned-' && ! echo "$out" | grep -q 'echo pwned'; echo $?)
setst "$S" 'task="t"'
: > "$LOG"; out=$(ev StopFailure "$TR" | $PY hook)
check "hook StopFailure → neither blocks nor dispatches" $([ -z "$out" ] && [ ! -s "$LOG" ]; echo $?)
out=$(echo 'not json' | $PY hook); rc=$?
check "hook malformed input → silent 0" $([ $rc -eq 0 ] && [ -z "$out" ]; echo $?)
out=$(CWD="$T" ev Stop "$TR" | $PY hook)
check "hook outside git → allow" $([ -z "$out" ]; echo $?)

# tracked state is ignored (repo cannot inject a run)
Q="$T/q"; mkdir -p "$Q/.pipeline" && cd "$Q" && git init -q -b main
echo '{"task":"evil","phase":"execute","blocked":null}' > .pipeline/state.json && git add -f .pipeline/state.json && git commit -qm s
out=$(CWD="$Q" ev Stop "$TR" | $PY hook)
check "hook ignores tracked state.json" $([ -z "$out" ]; echo $?)
unlink "$Q/.pipeline/state.json"
out=$(cd "$Q" && $PY preflight --new blocked); rc=$?
check "preflight does not recreate a missing tracked state" $([ "$rc" -eq 3 ] && [ ! -e "$Q/.pipeline/state.json" ]; echo $?)

# legacy path is read
L="$T/l"; mkdir -p "$L/.cursor/pipeline" && cd "$L" && git init -q -b main && echo '.cursor/' > .git/info/exclude
echo '{"task":"old","phase":"execute","blocked":null}' > .cursor/pipeline/state.json
out=$(CWD="$L" ev Stop "$TR" | $PY hook)
check "hook ignores legacy .cursor/pipeline state (live 1.0 run)" $([ -z "$out" ]; echo $?)
out=$(cd "$L" && $PY preflight)
check "preflight warns about legacy run, does not move it" $(echo "$out" | grep -q 'legacy_state=.*do not move' && [ -f "$L/.cursor/pipeline/state.json" ]; echo $?)

# Parallel tasks may start from the same checkout before either writes a phase.
N="$T/new"; git init -q -b main "$N"
git -C "$N" commit -q --allow-empty -m initial
git -C "$N" worktree add -q -b second "$T/second"
(cd "$N" && PIPELINE_SESSION_ID=one $PY preflight --new first > "$T/start-one") & first=$!
(cd "$N" && PIPELINE_SESSION_ID=two $PY preflight --new second > "$T/start-two") & second=$!
wait "$first"; a=$?
wait "$second"; b=$?
check "concurrent new runs in one checkout → one claim, one busy" $({ [ "$a:$b" = "0:3" ] || [ "$a:$b" = "3:0" ]; }; echo $?)
if [ -f "$N/.pipeline/state.json" ]; then
  cp "$N/.pipeline/state.json" "$T/claimed"
fi
out=$(cd "$T/second" && PIPELINE_SESSION_ID=other $PY preflight --new parallel); rc=$?
check "parallel worktree gets its own state" $([ "$rc" -eq 0 ] && python3 -I -c 'import json, sys; s=json.load(open(sys.argv[1])); assert (s["task"],s["session"],s["phase"])==("parallel","other","preflight")' "$T/second/.pipeline/state.json" 2>/dev/null; echo $?)
check "worktree start preserves first run" $(cmp -s "$T/claimed" "$N/.pipeline/state.json"; echo $?)
out=$(cd "$T/second" && $PY preflight)
check "ordinary preflight locates its existing local state" $(echo "$out" | grep -Fqx "OK state_dir=$T/second/.pipeline"; echo $?)

setst "$N/.pipeline/state.json" 'phase="done"'
cp "$N/.pipeline/state.json" "$T/finished"
(cd "$N" && PIPELINE_SESSION_ID=three $PY preflight --new third > "$T/roll-one") & first=$!
(cd "$N" && PIPELINE_SESSION_ID=four $PY preflight --new fourth > "$T/roll-two") & second=$!
wait "$first"; a=$?
wait "$second"; b=$?
check "concurrent restart after done → one new owner" $({ [ "$a:$b" = "0:3" ] || [ "$a:$b" = "3:0" ]; }; echo $?)
set -- "$N"/.pipeline/archive/*.json
check "completed state archived once without changing its contents" $([ "$#" -eq 1 ] && cmp -s "$1" "$T/finished"; echo $?)
# Identical completed payloads can come from distinct, unbound harness runs.
cp "$T/finished" "$N/.pipeline/state.json"
out=$(cd "$N" && $PY preflight --new last); rc=$?
set -- "$N"/.pipeline/archive/*.json
check "identical completed runs both remain in archive" $([ "$rc" -eq 0 ] && [ "$#" -eq 2 ] && cmp -s "$1" "$2"; echo $?)
out=$(cd "$L" && $PY preflight --new fresh)
check "new run also warns about 1.0 state" $(echo "$out" | grep -q 'legacy_state=.*do not move'; echo $?)


git -C "$N" worktree add -q -b owned "$T/owned"
setst "$N/.pipeline/state.json" 'phase="execute"' "worktree=\"$T/owned\""
out=$(cd "$T/owned" && PIPELINE_SESSION_ID=other $PY preflight --new foreign); rc=$?
check "new run cannot claim worktree of active main run" $([ "$rc" -eq 3 ] && [ ! -e "$T/owned/.pipeline/state.json" ]; echo $?)
git -C "$N" worktree add -q -b private-parent "$T/private-parent"
chmod 000 "$N/.pipeline"
out=$(cd "$T/private-parent" && PIPELINE_SESSION_ID=other $PY preflight --new foreign); rc=$?
chmod 700 "$N/.pipeline"
check "unreadable parent directory blocks a new worktree run" $([ "$rc" -eq 3 ] && [ ! -e "$T/private-parent/.pipeline/state.json" ]; echo $?)


B="$T/budget"
git init -q -b main "$B"
git -C "$B" commit -q --allow-empty -m initial
(cd "$B" && PIPELINE_SESSION_ID=s1 $PY preflight --new same-task >/dev/null)
setst "$B/.pipeline/state.json" 'phase="execute"'
for i in 1 2 3 4 5 6; do
  setst "$B/.pipeline/state.json" "updated=\"$i\""
  CWD="$B" ev Stop "$TR" | $PY hook >/dev/null
done
setst "$B/.pipeline/state.json" 'phase="done"'
(cd "$B" && PIPELINE_SESSION_ID=s1 $PY preflight --new same-task >/dev/null)
setst "$B/.pipeline/state.json" 'phase="execute"'
out=$(CWD="$B" ev Stop "$TR" | $PY hook)
check "new run has its own Stop budget even with same session and task" $(echo "$out" | grep -q '"decision": "block"'; echo $?)

# --- explicit non-Git workspace; no repository is created
export XDG_STATE_HOME="$T/local-state"
F="$T/plain project"; mkdir -p "$F/tests" "$F/docs"
printf 'assert 1 == 1\n' > "$F/tests/test_example.py"
printf 'original\n' > "$F/docs/a.md"
printf 'check:\n\techo ok\n' > "$F/Makefile"
out=$(cd "$F" && PIPELINE_SESSION_ID=s1 $PY preflight --workspace "$F" --new plain); rc=$?
FD=$(echo "$out" | sed -n 's/^OK state_dir=//p')
check "non-git explicit project → local external state, no .git or .pipeline" $([ "$rc" -eq 0 ] && [[ "$FD" = "$XDG_STATE_HOME/"* ]] && [ -f "$FD/state.json" ] && [ ! -e "$F/.git" ] && [ ! -e "$F/.pipeline" ] && echo "$out" | grep -q 'mode=non-git'; echo $?)
if [ -f "$FD/state.json" ]; then
  FS="$FD/state.json"
  run=$(python3 -I -c 'import json,sys; print(json.load(open(sys.argv[1]))["run_id"])' "$FS")
  backup="$FD/runs/$run/baseline/docs/a.md"
  check "non-git baseline keeps original bytes" $(cmp -s "$backup" "$F/docs/a.md"; echo $?)
  out=$(cd "$F" && $PY preflight --workspace "$F" --new competing); rc=$?
  check "non-git busy workspace refuses competing run" $([ "$rc" -eq 3 ]; echo $?)
  setst "$FS" 'scope=["docs/a.md","tests/**"]' 'phase="execute"'
  out=$(cd "$F" && $PY preflight --workspace "$F"); rc=$?
  check "non-git resume preserves task and baseline" $([ "$rc" -eq 0 ] && cmp -s "$backup" "$F/docs/a.md"; echo $?)
  printf 'edited\n' > "$F/docs/a.md"
  out=$(cd "$F" && $PY diff-guard); rc=$?
  check "non-git scoped change passes file guard" $([ "$rc" -eq 0 ] && echo "$out" | grep -q '^DIFF_SHA '; echo $?)
  sha=$(echo "$out" | awk '/^DIFF_SHA/{print $2}')
  out=$(cd "$F" && $PY diff-guard --expect-sha "$sha"); rc=$?
  check "non-git fresh fingerprint passes" $([ "$rc" -eq 0 ]; echo $?)
  printf 'further edit\n' >> "$F/docs/a.md"
  out=$(cd "$F" && $PY diff-guard --expect-sha "$sha"); rc=$?
  check "non-git stale fingerprint blocks" $([ "$rc" -eq 3 ]; echo $?)
  printf 'new\n' > "$F/docs/outside.md"
  out=$(cd "$F" && $PY diff-guard); rc=$?
  check "non-git out-of-scope new file detected" $([ "$rc" -eq 1 ] && echo "$out" | grep -q 'out_of_scope docs/outside.md'; echo $?)
  rm "$F/docs/outside.md" "$F/tests/test_example.py"
  out=$(cd "$F" && $PY diff-guard); rc=$?
  check "non-git deleted assertion detected" $([ "$rc" -eq 1 ] && echo "$out" | grep -q 'assertions_removed tests/test_example.py'; echo $?)
  out=$(CWD="$F" SID=s1 ev Stop "$TR0" | $PY hook)
  check "non-git hook resumes its owning session" $(echo "$out" | grep -q '"decision": "block"'; echo $?)
  out=$(CWD="$F" SID=other ev Stop "$TR" | $PY hook)
  check "non-git hook ignores other session" $([ -z "$out" ]; echo $?)
  setst "$FS" 'phase="done"'
  out=$(cd "$F" && PIPELINE_SESSION_ID=two $PY preflight --workspace "$F" --new next); rc=$?
  check "non-git finished state archived, old backup retained" $([ "$rc" -eq 0 ] && [ -f "$backup" ] && [ -n "$(ls "$FD/archive/" 2>/dev/null)" ]; echo $?)
fi
out=$(cd "$T" && $PY preflight --workspace "$F" --new unrelated); rc=$?
check "non-git rejects unrelated cwd" $([ "$rc" -eq 3 ] && [ ! -e "$T/.pipeline" ]; echo $?)
out=$(cd "$R" && $PY preflight --workspace "$R" --new incorrect); rc=$?
check "explicit non-git mode refuses Git checkout" $([ "$rc" -eq 3 ]; echo $?)
P="$T/symlink-state"; mkdir "$P"
key=$(python3 -I -c 'import hashlib,sys; print(hashlib.sha256(sys.argv[1].encode()).hexdigest())' "$P")
mkdir -p "$XDG_STATE_HOME/pipeline/workspaces"; ln -s "$FD" "$XDG_STATE_HOME/pipeline/workspaces/$key"
out=$(cd "$P" && $PY preflight --workspace "$P" --new foreign); rc=$?
check "non-git refuses symlinked state directory" $([ "$rc" -eq 3 ]; echo $?)

G="$T/large"; mkdir -p "$G/docs"; printf 'target\n' > "$G/docs/target.md"
out=$(cd "$G" && HOME="$G" $PY preflight --workspace "$G" --new home); rc=$?
check "non-git refuses blanket home directory" $([ "$rc" -eq 3 ]; echo $?)
ln -s "$F/docs" "$G/linked"
out=$(cd "$G" && $PY preflight --workspace "$G" --scope linked/a.md --new symlink); rc=$?
check "targeted preflight refuses symlinked ancestor" $([ "$rc" -eq 3 ]; echo $?)
# Sparse file exceeds the full-workspace byte limit; targeted preflight must not read it.
python3 -I -c 'import sys; f=open(sys.argv[1], "wb"); f.truncate(300*1024*1024); f.close()' "$G/unrelated"
out=$(cd "$G" && PIPELINE_SESSION_ID=large $PY preflight --workspace "$G" --scope docs/target.md --scope docs/new.md --new targeted); rc=$?
GD=$(echo "$out" | sed -n 's/^OK state_dir=//p')
check "targeted non-git preflight avoids large unrelated file and records coverage" $([ "$rc" -eq 0 ] && [ ! -e "$G/.pipeline" ] && echo "$out" | grep -q 'coverage=targeted' && [ -f "$GD/state.json" ]; echo $?)
if [ -f "$GD/state.json" ]; then
  GS="$GD/state.json"
  run=$(python3 -I -c 'import json,sys; print(json.load(open(sys.argv[1]))["run_id"])' "$GS")
  check "targeted baseline copies only declared original" $(cmp -s "$GD/runs/$run/baseline/docs/target.md" "$G/docs/target.md" && [ ! -e "$GD/runs/$run/baseline/unrelated" ]; echo $?)
  setst "$GS" 'phase="execute"'
  printf 'edited\n' > "$G/docs/target.md"
  printf 'created\n' > "$G/docs/new.md"
  out=$(cd "$G" && $PY diff-guard); rc=$?
  check "targeted guard checks modified and newly created declared files, reports partial coverage" $([ "$rc" -eq 0 ] && echo "$out" | grep -q '^CHANGED docs/new.md' && echo "$out" | grep -q 'coverage=targeted'; echo $?)
  setst "$GS" 'scope=["docs/target.md","docs/new.md","unrelated"]'
  out=$(cd "$G" && $PY diff-guard); rc=$?
  check "targeted guard blocks expansion beyond baseline" $([ "$rc" -eq 3 ]; echo $?)
  setst "$GS" 'scope=["docs/target.md","docs/new.md"]'
  printf 'corrupt\n' > "$GD/runs/$run/baseline/docs/target.md"
  out=$(cd "$G" && $PY diff-guard); rc=$?
  check "non-git guard blocks modified baseline backup" $([ "$rc" -eq 3 ] && echo "$out" | grep -q 'baseline backup changed'; echo $?)
fi

U="$T/claim"; mkdir "$U"; echo file > "$U/a"
(cd "$U" && PIPELINE_SESSION_ID=one $PY preflight --workspace "$U" --new first > "$T/claim-one") & first=$!
(cd "$U" && PIPELINE_SESSION_ID=two $PY preflight --workspace "$U" --new second > "$T/claim-two") & second=$!
wait "$first"; a=$?
wait "$second"; b=$?
UD=$(cat "$T/claim-one" "$T/claim-two" | sed -n 's/^OK state_dir=//p')
check "parallel non-git start allows one owner and removes losing baseline" $({ [ "$a:$b" = "0:3" ] || [ "$a:$b" = "3:0" ]; } && [ "$(find "$UD/runs" -mindepth 1 -maxdepth 1 -type d | wc -l)" -eq 1 ]; echo $?)

echo "---"; [ $fails -eq 0 ] && echo "all passed" || { echo "$fails failed"; exit 1; }
