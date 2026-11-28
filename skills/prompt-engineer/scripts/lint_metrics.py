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


def description_metrics(frontmatter):
    description = re.search(r"^description:[ \t]*([^\n]*)", frontmatter, re.M)
    if description is None or not description.group(1).strip():
        return None, None

    raw = description.group(1).strip()
    continuation = []
    for line in frontmatter[description.end() + 1:].splitlines():
        if line and not line.startswith((" ", "\t")):
            break
        continuation.append(line)

    block_header = re.fullmatch(r"([>|])([1-9][-+]?|[-+][1-9]?)?(?:[ \t]+#.*)?", raw)
    if block_header:
        value = "\n".join(continuation).strip("\n")
        lines = value.splitlines()
        indents = {len(line) - len(line.lstrip(" ")) for line in lines}
        simple_folded = (
            block_header.group(1) == ">"
            and block_header.group(2) in (None, "-", "+")
            and len(indents) == 1
            and all(line.strip() and line == line.rstrip() for line in lines)
        )
        if simple_folded:
            return value, len(" ".join(line.lstrip(" ") for line in lines))
        return value, None

    # Let the reviewer evaluate scalar forms that need YAML decoding.
    if (
        any(line.strip() for line in continuation)
        or re.search(r"(?:^|[ \t])#", raw)
        or raw.startswith((">", "|", "&", "*", "!", "[", "{"))
    ):
        return None, None
    if raw.startswith(("'", '"')):
        quote = raw[0]
        value = raw[1:-1]
        if not raw.endswith(quote) or quote in value or (quote == '"' and "\\" in value):
            return None, None
        raw = value
    return raw, len(raw)


frontmatter_match = re.match(r"^---\n(.*?)\n---", text, re.S)
value, length = description_metrics(frontmatter_match.group(1) if frontmatter_match else "")
if value is None:
    print("colon_in_description: N/A")
else:
    body = value.replace("http://", "").replace("https://", "")
    print("colon_in_description:", "yes" if ":" in body else "no")
if length is None:
    print("description_chars: N/A")
else:
    level = "critical" if length > 1024 else "major" if length > 400 else "ok"
    print(f"description_chars: {length} ({level}; limit 400, hard 1024)")
