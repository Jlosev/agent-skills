---
updated: 2026-12-28
---

# Publishing portable skills

This repository distributes reusable packages under `skills/<name>/`. Start with [README.md](README.md). Check the current branch, upstream and diff before preparing a release. Only publish changes the maintainer has authorized.

## Before every public push, PR or merge

Run these checks in a full Git checkout on macOS or Linux with Python 3.9+ and Bash. The scanner uses POSIX file descriptors and checks for common indicators, including home paths, email addresses, private hosts and tokens. It rejects symlinks, binary files and nested skill entry points. Review ignored files separately if you plan to include them in an archive.

1. Start from the latest public base. Transfer only the intended changes and tests. Review the entire outgoing history, including filenames, commit messages, author and committer addresses. Use the public account and a verified no-reply address. Never copy a working profile, private rule set or session log.
2. Inspect all files in changed packages, including examples, tests, fixtures, hidden files and generated output. Remove personal identifiers, contact details, real project data, internal hosts, credentials and machine-specific settings. Use synthetic examples. Keep public attribution and required license notices. If a secret ever entered history, stop and notify the maintainer privately.
3. Check portability manually. Resolve resources relative to the installed package, list required tools, document optional integrations and fallbacks, and preserve the user's permission boundaries. Personal workflow preferences must be opt-in. Test a clean copy outside this checkout with an empty home directory and spaces in the install path.
4. Review each changed SKILL.md with prompt-engineer and its quality guide. Require grade A or B and resolve all critical and major findings. Run the package tests and the checks below. A scanner cannot determine whether an example reveals private context or whether a workflow works for other people.
5. Check both the index and working tree before committing. After committing, repeat against the freshly fetched public base, inspect each outgoing commit and verify the exact revision to be pushed. Stop on any unresolved finding. Recheck after changes. Never bypass hooks or force-push.

```sh
python3 -m unittest discover -s tests
python3 scripts/check_public.py --base origin/main
git diff --check origin/main
```

## Maintenance

Track pending work in [docs/backlog.md](docs/backlog.md). Record significant experiments and decisions in `docs/research-journal.md` when needed. Keep private operational notes out of this repository.
