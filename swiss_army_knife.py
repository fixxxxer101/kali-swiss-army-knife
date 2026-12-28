#!/usr/bin/env python3
"""Kali Swiss Army Knife — a GUI toolbox for the Kali toolset on Trinity.

Reads the toolbox catalog (default: /trinity/knowledge/toolbox/catalog.json,
falling back to the catalog.json bundled beside this script) and gives Clint
a category browser + search + one-click launcher for every tool in it.

Terminal tools are launched in qterminal and the window stays open after
the tool exits, so output is never lost. GUI tools launch detached.

Version: read from the VERSION file beside this script (single source of
truth); falls back to the constant below.
"""

import json
import os
import re
import shlex
import subprocess
import sys

FALLBACK_VERSION = "1.0.0"
HERE = os.path.dirname(os.path.abspath(__file__))
LIVE_CATALOG = "/trinity/knowledge/toolbox/catalog.json"
BUNDLED_CATALOG = os.path.join(HERE, "catalog.json")


def app_version():
    try:
        with open(os.path.join(HERE, "VERSION"), encoding="utf-8") as f:
            return f.read().strip() or FALLBACK_VERSION
    except OSError:
        return FALLBACK_VERSION


def catalog_path():
    return LIVE_CATALOG if os.path.exists(LIVE_CATALOG) else BUNDLED_CATALOG


def load_catalog(path=None):
    with open(path or catalog_path(), encoding="utf-8") as f:
        data = json.load(f)
    tools = data.get("tools", [])
    categories = sorted({t.get("category", "uncategorized") for t in tools})
    return tools, categories


def pretty_category(slug):
    name = slug
    if name.startswith("kali-"):
        name = name[len("kali-"):]
    return name.replace("-", " ").title()


def clean_exec(exec_str):
    """Strip .desktop field codes (%f, %U, %i, ...) from an Exec line."""
    cleaned = re.sub(r"%[a-zA-Z]", "", exec_str or "")
    return " ".join(cleaned.split())


def launch(tool):
    cmd = clean_exec(tool.get("exec", ""))
    if not cmd:
        return False, "this entry has no command"
    try:
        if tool.get("terminal"):
            script = (
                cmd
                + '; echo; echo "--- tool exited (code $?) ---"; '
                + 'read -r -p "Press Enter to close this window " _'
            )
            subprocess.Popen(
                ["qterminal", "-e", "bash", "-c", script],
                start_new_session=True,
            )
        else:
            subprocess.Popen(
                shlex.split(cmd),
                start_new_session=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        return True, cmd
    except OSError as exc:
        return False, str(exc)


def run_check():
    path = catalog_path()
    tools, categories = load_catalog(path)
    term = sum(1 for t in tools if t.get("terminal"))
    print(f"catalog: {path}")
    print(f"tools: {len(tools)}  categories: {len(categories)}  terminal: {term}")
    sample = tools[0]
    print(f"sample: {sample['name']} -> {clean_exec(sample['exec'])!r}")
    assert len(tools) > 0 and len(categories) > 0
    print("CHECK OK")
    return 0


def main():
    if "--check" in sys.argv:
        return run_check()

    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import (
        QApplication,
        QHBoxLayout,
        QLabel,
        QLineEdit,
        QListWidget,
        QListWidgetItem,
        QMainWindow,
        QPushButton,
        QSplitter,
        QStatusBar,
        QVBoxLayout,
        QWidget,
    )

    tools, categories = load_catalog()
    by_category = {}
    for t in tools:
        by_category.setdefault(t.get("category", "uncategorized"), []).append(t)
    for lst in by_category.values():
        lst.sort(key=lambda t: t.get("name", "").lower())

    app = QApplication(sys.argv)
    win = QMainWindow()
    win.setWindowTitle(f"Kali Swiss Army Knife v{app_version()}")
    win.resize(980, 620)

    central = QWidget()
    root = QVBoxLayout(central)

    search = QLineEdit()
    search.setPlaceholderText("Search tools by name or description…")
    root.addWidget(search)

    splitter = QSplitter(Qt.Orientation.Horizontal)

    cat_list = QListWidget()
    all_item = QListWidgetItem(f"All Tools ({len(tools)})")
    all_item.setData(Qt.ItemDataRole.UserRole, None)
    cat_list.addItem(all_item)
    for cat in categories:
        item = QListWidgetItem(f"{pretty_category(cat)} ({len(by_category[cat])})")
        item.setData(Qt.ItemDataRole.UserRole, cat)
        cat_list.addItem(item)
    cat_list.setCurrentRow(0)
    splitter.addWidget(cat_list)

    right = QWidget()
    right_layout = QVBoxLayout(right)
    right_layout.setContentsMargins(0, 0, 0, 0)
    tool_list = QListWidget()
    right_layout.addWidget(tool_list)

    detail = QLabel("Select a tool to see its command.")
    detail.setWordWrap(True)
    right_layout.addWidget(detail)

    launch_btn = QPushButton("Launch")
    launch_btn.setEnabled(False)
    right_layout.addWidget(launch_btn)
    splitter.addWidget(right)
    splitter.setSizes([300, 680])
    root.addWidget(splitter)

    status = QStatusBar()
    status.showMessage(
        f"{len(tools)} tools · {len(categories)} categories · catalog: {catalog_path()}"
    )
    win.setStatusBar(status)
    win.setCentralWidget(central)

    state = {"category": None, "tool": None}

    def current_tools():
        if state["category"] is None:
            pool = tools
        else:
            pool = by_category.get(state["category"], [])
        needle = search.text().strip().lower()
        if needle:
            pool = [
                t
                for t in pool
                if needle in t.get("name", "").lower()
                or needle in t.get("comment", "").lower()
            ]
        return sorted(pool, key=lambda t: t.get("name", "").lower())

    def refresh_tools():
        tool_list.clear()
        state["tool"] = None
        launch_btn.setEnabled(False)
        detail.setText("Select a tool to see its command.")
        for t in current_tools():
            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, t)
            name = t.get("name", "?")
            comment = t.get("comment", "")
            item.setText(f"{name} — {comment}" if comment else name)
            tool_list.addItem(item)

    def on_category_changed():
        item = cat_list.currentItem()
        state["category"] = item.data(Qt.ItemDataRole.UserRole) if item else None
        refresh_tools()

    def on_tool_changed():
        item = tool_list.currentItem()
        if item is None:
            state["tool"] = None
            launch_btn.setEnabled(False)
            return
        t = item.data(Qt.ItemDataRole.UserRole)
        state["tool"] = t
        kind = "terminal" if t.get("terminal") else "window"
        detail.setText(
            f"<b>{t.get('name', '?')}</b> · {pretty_category(t.get('category', ''))} · {kind}<br>"
            f"<code>{clean_exec(t.get('exec', ''))}</code>"
        )
        launch_btn.setEnabled(True)

    def do_launch():
        t = state["tool"]
        if t is None:
            return
        ok, info = launch(t)
        if ok:
            status.showMessage(f"Launched {t.get('name')}: {info}")
        else:
            status.showMessage(f"Launch failed for {t.get('name')}: {info}")

    cat_list.currentRowChanged.connect(lambda _row: on_category_changed())
    tool_list.currentRowChanged.connect(lambda _row: on_tool_changed())
    tool_list.itemDoubleClicked.connect(lambda _item: do_launch())
    launch_btn.clicked.connect(do_launch)
    search.textChanged.connect(lambda _text: refresh_tools())

    refresh_tools()
    win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
