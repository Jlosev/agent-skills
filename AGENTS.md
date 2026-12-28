---
updated: 2026-12-28
---

# Publishing portable skills

This repository distributes reusable packages under `skills/<name>/`. Start with [README.md](README.md). Check the current branch, upstream and diff before preparing a release. Only publish changes the maintainer has authorized.

## Publish through pull requests

Every change to `main` goes through a pull request, including documentation, fixes and release updates. Never push directly to `main`. A request to publish to `main` specifies the destination. It does not waive review.

1. Fetch `origin/main`, create a topic branch and run the checks below before pushing that branch.
2. Open a PR targeting `main`. Write the title and description in English. Name the affected skills and versions when applicable. Explain what changed, why it matters, any migration steps, and which checks passed or were skipped. Review the title and body for private information before posting.
3. Keep the description current. Review the final diff yourself and run the checks below. If the head or base changes, review the new diff and repeat the checks.
4. For a PR you opened on the maintainer’s behalf in this repository, squash-merge the reviewed revision through GitHub as soon as all required checks pass. No separate confirmation is needed. Respect branch protections. Leave drafts, external contributions and PRs explicitly held for review open.
5. Verify the merge on `main` and report the PR link and merge commit. If a check fails or a conflict remains, keep the PR open and report what blocked the merge.

[Merged pull requests](https://github.com/Jlosev/agent-skills/pulls?q=is%3Apr+is%3Amerged) are the public change history. Do not maintain a separate changelog. When documenting a previously published change, link its original diff and distinguish it from the new changes under review.

## Before every public push, PR or merge

Run these checks in a full Git checkout on macOS or Linux with Python 3.9+ and Bash. The scanner uses POSIX file descriptors and checks for common indicators, including home paths, email addresses, private hosts and tokens. It rejects symlinks, binary files and nested skill entry points. Review ignored files separately if you plan to include them in an archive.

1. Start from the latest public base. Transfer only the intended changes and tests. Review the entire outgoing history, including filenames, commit messages, author and committer addresses. Use the public account and a verified no-reply address. Never copy a working profile, private rule set or session log.
2. Inspect all files in changed packages, including examples, tests, fixtures, hidden files and generated output. Remove personal identifiers, contact details, real project data, internal hosts, credentials and machine-specific settings. Use synthetic examples. Keep public attribution and required license notices. If a secret ever entered history, stop and notify the maintainer privately.
3. Check portability manually. Resolve resources relative to the installed package, list required tools, document optional integrations and fallbacks, and preserve the user's permission boundaries. Personal workflow preferences must be opt-in. Test a clean copy outside this checkout with an empty home directory and spaces in the install path.
4. For each changed package, review its SKILL.md with [prompt-engineer](skills/prompt-engineer/SKILL.md) and its [quality guide](skills/prompt-engineer/references/quality-guide.md). Require grade A or B and resolve all critical and major findings. Run the package tests and the checks below. A scanner cannot determine whether an example reveals private context or whether a workflow works for other people.
5. Check both the index and working tree before committing. After committing, repeat against the freshly fetched public base, inspect each outgoing commit and verify the exact revision to be pushed. Stop on any unresolved finding. Recheck after changes. Never bypass hooks or force-push.

```sh
python3 -m unittest discover -s tests
python3 scripts/check_public.py --base origin/main
git diff --check origin/main
```

## Maintenance

Track pending work in [docs/backlog.md](docs/backlog.md). Record significant experiments and decisions in `docs/research-journal.md` when needed. Keep private operational notes out of this repository.
