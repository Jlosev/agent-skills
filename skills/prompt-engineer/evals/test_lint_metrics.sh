#!/usr/bin/env bash
set -euo pipefail

skill_dir=$(cd "$(dirname "$0")/.." && pwd)
lint="$skill_dir/scripts/lint_metrics.sh"
tmp=$(mktemp -d "${TMPDIR:-/tmp}/prompt-engineer-metrics.XXXXXX")
trap 'rm -rf -- "$tmp"' EXIT
target="$tmp/Downloads with spaces/SKILL.md"
mkdir -p "$(dirname "$target")" "$tmp/isolated"
cp "$skill_dir/evals/fixtures/wall-of-text/SKILL.md.in" "$target"
cp "$lint" "$tmp/isolated/lint_metrics.sh"
printf '\377\n' > "$tmp/invalid-utf8.md"

python3 - "$skill_dir" <<'PYTHON'
import json
import sys
from pathlib import Path

root = Path(sys.argv[1])
entries = list(root.rglob("SKILL.md"))
assert entries == [root / "SKILL.md"], entries
for case in json.loads((root / "evals/evals.json").read_text())["evals"]:
    for item in case["files"]:
        prefix = "skills/prompt-engineer/"
        assert item.startswith(prefix), item
        path = root / item[len(prefix):]
        assert path.is_file(), item
        if path.name == "SKILL.md.in" and "fixtures/" in case["prompt"]:
            assert item in case["prompt"], case["name"]
PYTHON

assert_failure() {
  local scenario=$1
  shift
  if bash "$@" > "$tmp/stdout" 2> "$tmp/stderr"; then
    printf '%s\n' "Expected failure for $scenario" >&2
    return 1
  fi
  if [[ -s "$tmp/stdout" || ! -s "$tmp/stderr" ]]; then
    printf '%s\n' "Expected a diagnostic and no metrics for $scenario" >&2
    return 1
  fi
}

assert_failure 'missing input' "$lint" "$tmp/missing.md"
assert_failure 'missing Python helper' "$tmp/isolated/lint_metrics.sh" "$target"
assert_failure 'invalid UTF-8' "$lint" "$tmp/invalid-utf8.md"

mkdir "$tmp/failing-tools"
cat > "$tmp/failing-tools/grep" <<'GREP'
#!/usr/bin/env bash
printf '%s\n' 'Synthetic grep failure' >&2
exit 2
GREP
chmod +x "$tmp/failing-tools/grep"
PATH="$tmp/failing-tools:$PATH" assert_failure 'grep error' "$lint" "$target"

for block_header in '>' '> # comment' '>2' '|2-' '>-2 # comment'; do
  cat > "$tmp/description.md" <<MARKDOWN
---
description: $block_header
  First paragraph.

  Later: value.
metadata:
  scope: public
---
MARKDOWN
  bash "$lint" "$tmp/description.md" > "$tmp/stdout"
  if ! grep -q '^colon_in_description: yes$' "$tmp/stdout" ||
     ! grep -q '^description_chars: N/A$' "$tmp/stdout"; then
    printf 'Unexpected description metrics for block header %s\n' "$block_header" >&2
    exit 1
  fi
done

for scalar_form in multiline comment; do
  if [[ "$scalar_form" == multiline ]]; then
    printf '%s\n' '---' 'description: "First line' '  Later: value."' '---' > "$tmp/description.md"
  else
    printf '%s\n' '---' 'description: First paragraph # Note: reviewers only' '---' > "$tmp/description.md"
  fi
  bash "$lint" "$tmp/description.md" > "$tmp/stdout"
  grep -q '^colon_in_description: N/A$' "$tmp/stdout"
  grep -q '^description_chars: N/A$' "$tmp/stdout"
done

bash "$lint" "$target" > "$tmp/stdout"
grep -q '^lines: [0-9]' "$tmp/stdout"
grep -q '^description_chars: [0-9]' "$tmp/stdout"
printf '%s\n' 'Passed: missing input, missing helper, invalid UTF-8, grep error, YAML descriptions, and valid input outside skills/'
