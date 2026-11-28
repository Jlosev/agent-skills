#!/usr/bin/env bash
# Usage: lint_metrics.sh <path-to-md>
set -euo pipefail
FILE="${1:?file required}"
PYTHON_HELPER="$(dirname "$0")/lint_metrics.py"

if [[ ! -f "$FILE" || ! -r "$FILE" ]]; then
  printf 'lint_metrics: target is not a readable file: %s\n' "$FILE" >&2
  exit 1
fi
if [[ ! -f "$PYTHON_HELPER" || ! -r "$PYTHON_HELPER" ]]; then
  printf 'lint_metrics: Python helper is not a readable file: %s\n' "$PYTHON_HELPER" >&2
  exit 1
fi

# Code 1 means no matches. Higher exit codes indicate an error.
grep_metric() {
  local flags=$1 pattern=$2
  local exit_code=0
  grep "$flags" -e "$pattern" -- "$FILE" || exit_code=$?
  [[ "$exit_code" -le 1 ]] || return "$exit_code"
}

# Collect every metric before printing the report.
PYTHON_METRICS=$(python3 "$PYTHON_HELPER" "$FILE")
LINE_COUNT=$(wc -l < "$FILE" | tr -d ' ')
MUST_COUNT=$(grep_metric -ciE 'IMPORTANT|YOU MUST|\bMUST\b')
SECTIONS=$(grep_metric -E '^## (Hard Stop Rules|Definition of Done|Команды проверки|Check commands|Scope|Gotchas|Алгоритм|Algorithm|Пример|Example|Examples|Preconditions|Предусловия)')
AGENT_SPECIFIC=$(grep_metric -ciE 'Claude Code|Codex only|Cursor only|/skill-creator')
SKILL_DEPS=$(grep_metric -ciE 'сначала (вызови|запусти|используй).*(skill|/skill-)')
# Phrases skills.sh security audits flag: privilege escalation, bypassing user review, installing third-party skills.
AUDIT_TELLS=$(grep_metric -ciE 'full permission|elevated permission|\bsudo\b|no approval|(do not|don.t) (wait|stop) for (approval|ok)|without (asking|approval)|npx skills add [a-z0-9_.-]+/|outside the sandbox|dangerouslyDisableSandbox|вне песочницы|полными правами|не жди (подтверждения|«?ок)')
HAS_EXAMPLE=$(grep_metric -cE '^## Пример|^## Example|^## Examples')
HAS_PRECONDITIONS=$(grep_metric -cE '^## Preconditions|^## Предусловия')

echo "=== lint_metrics: $FILE ==="
echo "lines: $LINE_COUNT"
echo "must_count: $MUST_COUNT"
echo "sections:"
if [[ -n "$SECTIONS" ]]; then
  printf '%s\n' "$SECTIONS"
fi
echo "agent_specific: $AGENT_SPECIFIC"
echo "skill_deps: $SKILL_DEPS"
echo "audit_tells: $AUDIT_TELLS"
echo "has_example_section: $HAS_EXAMPLE"
echo "has_preconditions: $HAS_PRECONDITIONS"
printf '%s\n' "$PYTHON_METRICS"
