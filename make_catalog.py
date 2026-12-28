#!/usr/bin/env python3
"""Build catalog.json for the Kali Swiss Army Knife from this machine's
own .desktop files.

Scans /usr/share/applications and ~/.local/share/applications for
applications that carry a Kali category, and writes catalog.json in
the format swiss_army_knife.py reads:

    {"count": N, "categories": [...], "tools": [
        {"name": ..., "comment": ..., "exec": ..., "terminal": bool,
         "icon": ..., "category": ..., "desktop": ...},
        ...
    ]}

Run it once after installing (and again whenever you add or remove
Kali tools):

    python3 make_catalog.py
"""

import configparser
import json
import os
import sys

SEARCH_DIRS = [
    "/usr/share/applications",
    os.path.expanduser("~/.local/share/applications"),
]
OUTPUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "catalog.json")


def parse_desktop(path):
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    parser.optionxform = str
    try:
        parser.read(path, encoding="utf-8")
    except (configparser.Error, UnicodeDecodeError, OSError):
        return None
    if "Desktop Entry" not in parser:
        return None
    entry = parser["Desktop Entry"]
    if entry.get("Type", "Application") != "Application":
        return None
    if entry.get("NoDisplay", "false").lower() == "true":
        return None
    categories_raw = entry.get("Categories", "")
    categories = [c.strip() for c in categories_raw.split(";") if c.strip()]
    kali_cats = [c for c in categories if "kali" in c.lower()]
    if not kali_cats:
        return None
    # Prefer the most specific (longest) Kali category as the tool's home.
    category = sorted(kali_cats, key=len)[-1].lower()
    name = entry.get("Name", "").strip()
    exec_line = entry.get("Exec", "").strip()
    if not name or not exec_line:
        return None
    return {
        "name": name,
        "comment": entry.get("Comment", "").strip(),
        "exec": exec_line,
        "terminal": entry.get("Terminal", "false").lower() == "true",
        "icon": entry.get("Icon", "").strip(),
        "category": category,
        "desktop": os.path.basename(path),
    }


def main():
    tools = []
    seen = set()
    for directory in SEARCH_DIRS:
        if not os.path.isdir(directory):
            continue
        for fname in sorted(os.listdir(directory)):
            if not fname.endswith(".desktop"):
                continue
            tool = parse_desktop(os.path.join(directory, fname))
            if tool is None:
                continue
            key = (tool["name"], tool["exec"])
            if key in seen:
                continue
            seen.add(key)
            tools.append(tool)
    tools.sort(key=lambda t: (t["category"], t["name"].lower()))
    catalog = {
        "count": len(tools),
        "categories": sorted({t["category"] for t in tools}),
        "tools": tools,
    }
    with open(OUTPUT, "w", encoding="utf-8") as f:
        json.dump(catalog, f, indent=2)
    print(f"wrote {OUTPUT}: {catalog['count']} tools, "
          f"{len(catalog['categories'])} categories")
    return 0


if __name__ == "__main__":
    sys.exit(main())
