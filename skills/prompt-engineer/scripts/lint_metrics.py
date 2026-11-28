#!/usr/bin/env python3
"""Description and dependency metrics for lint_metrics.sh. Usage: lint_metrics.py <path-to-md>"""
import os
import re
import sys

path = sys.argv[1]
text = open(path, encoding="utf-8").read()
root = os.path.dirname(os.path.abspath(path))
cited = set(re.findall(r"(?<![A-Za-z0-9_./-])(?:references|scripts|phases)/[A-Za-z0-9_./-]+\.[A-Za-z0-9]+", text))
missing = [rel for rel in sorted(cited) if not os.path.isfile(os.path.join(root, rel))]
print("missing_deps:", ", ".join(missing) if missing else "none")
m = re.match(r"^---\n(.*?)\n---", text, re.S)
if not m:
    print("colon_in_description: N/A")
    print("description_chars: N/A")
    sys.exit()
frontmatter = m.group(1)
desc = re.search(r"^description:[ \t]*([^\n]*)", frontmatter, re.M)
if not desc or not desc.group(1).strip():
    print("colon_in_description: N/A")
    print("description_chars: N/A")
else:
    raw = desc.group(1)
    # Block headers can include indentation, chomping and a comment.
    if re.fullmatch(r"[>|](?:[1-9][-+]?|[-+][1-9]?)?(?:[ \t]+#.*)?", raw.rstrip()):
        block_lines = []
        for line in frontmatter[desc.end() + 1:].splitlines():
            if line and not line.startswith((" ", "\t")):
                break
            block_lines.append(line)
        raw = "\n".join(block_lines)
    folded = " ".join(line.strip() for line in raw.splitlines() if line.strip()).strip("'\"")
    body = folded.replace("http://", "").replace("https://", "")
    print("colon_in_description:", "yes" if ":" in body else "no")
    n = len(folded)
    level = "critical" if n > 1024 else "major" if n > 400 else "ok"
    print(f"description_chars: {n} ({level}; limit 400, hard 1024)")
