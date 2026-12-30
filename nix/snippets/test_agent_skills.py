"""Every agent skill must have a header that agents can read.

Usage: test_agent_skills.py <agent-skills dir>

The last step feeds in a header with the YAML mistake that shipped once and
must see it rejected.
"""

import sys
from pathlib import Path

import yaml

BROKEN = "---\nname: devil\ndescription: One reply of critique: every charge has a fix.\n---\n"


def problem(folder, text):
    parts = text.split("---\n", 2)
    if len(parts) < 3 or parts[0]:
        return "does not start with a --- header block"
    try:
        header = yaml.safe_load(parts[1])
    except yaml.YAMLError as e:
        return f"header is not valid YAML (quote the value?): {' '.join(str(e).split())}"
    if not isinstance(header, dict):
        return "header is not a list of keys"
    if header.get("name") != folder:
        return f"name is {header.get('name')!r}, but the folder is {folder!r}"
    description = header.get("description")
    if not isinstance(description, str) or not description.strip():
        return "description is missing or not text"
    return None


def main(root):
    folders = sorted(p for p in Path(root).iterdir() if p.is_dir())
    if not folders:
        sys.exit(f"FAIL: test setup broken: no skills in {root}")
    failures = []
    for folder in folders:
        file = folder / "SKILL.md"
        found = problem(folder.name, file.read_text()) if file.is_file() else "has no SKILL.md"
        if found:
            failures.append(f"FAIL: agent-skills/{folder.name}/SKILL.md: {found}")
    if failures:
        sys.exit("\n".join(failures))
    if not problem("devil", BROKEN):
        sys.exit("FAIL: the test no longer notices a broken header")
    print(f"ok: {len(folders)} skills have a valid header; a broken header was noticed")


if __name__ == "__main__":
    main(sys.argv[1])
