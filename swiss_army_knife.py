#!/usr/bin/env python3
"""Kali Swiss Army Knife — a GUI toolbox for the Kali toolset.

Reads the toolbox catalog (default: /trinity/knowledge/toolbox/catalog.json,
falling back to the catalog.json bundled beside this script) and gives you
a category browser + search for every tool in it.

Clicking a tool opens its use panel: the exact command, an arguments
field, and buttons to Run it, show its --help, or read its man page —
all inside this window. Terminal tools run in the built-in console with
live output and an input line for interactive tools; nothing pops out
to a separate terminal. Graphical tools still launch as their own
window.

Version: read from the VERSION file beside this script (single source
of truth); falls back to the constant below.
"""

import json
import os
import re
import shlex
import subprocess
import sys

FALLBACK_VERSION = "1.1.0"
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


def base_command(exec_str):
    parts = shlex.split(clean_exec(exec_str))
    return parts[0] if parts else ""


def launch_detached(tool):
    cmd = clean_exec(tool.get("exec", ""))
    if not cmd:
        return False, "this entry has no command"
    try:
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

    from PySide6.QtCore import QProcess, Qt, QTimer
    from PySide6.QtGui import QFont
    from PySide6.QtWidgets import (
        QApplication,
        QHBoxLayout,
        QLabel,
        QLineEdit,
        QListWidget,
        QListWidgetItem,
        QMainWindow,
        QPlainTextEdit,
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
    win.resize(1120, 740)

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

    right_split = QSplitter(Qt.Orientation.Vertical)
    tool_list = QListWidget()
    right_split.addWidget(tool_list)

    use_panel = QWidget()
    use_layout = QVBoxLayout(use_panel)
    use_layout.setContentsMargins(4, 4, 4, 4)

    detail = QLabel("Select a tool to see how to use it.")
    detail.setWordWrap(True)
    use_layout.addWidget(detail)

    args_row = QHBoxLayout()
    args_label = QLabel("Arguments:")
    args_edit = QLineEdit()
    args_edit.setPlaceholderText("e.g. -sV 192.168.1.1   (added to the command when you Run)")
    args_row.addWidget(args_label)
    args_row.addWidget(args_edit)
    use_layout.addLayout(args_row)

    btn_row = QHBoxLayout()
    run_btn = QPushButton("Run")
    help_btn = QPushButton("Help (--help)")
    man_btn = QPushButton("Manual (man)")
    stop_btn = QPushButton("Stop")
    clear_btn = QPushButton("Clear console")
    for b in (run_btn, help_btn, man_btn, stop_btn, clear_btn):
        b.setEnabled(False)
        btn_row.addWidget(b)
    use_layout.addLayout(btn_row)

    console = QPlainTextEdit()
    console.setReadOnly(True)
    console.setMaximumBlockCount(5000)
    console.setFont(QFont("Monospace", 10))
    console.setPlaceholderText(
        "Tool output appears here. Terminal tools run inside this window — "
        "no separate terminal opens."
    )
    use_layout.addWidget(console)

    input_row = QHBoxLayout()
    input_label = QLabel("Send to tool:")
    input_edit = QLineEdit()
    input_edit.setPlaceholderText("Type here and press Enter to send input to a running interactive tool")
    input_edit.setEnabled(False)
    input_row.addWidget(input_label)
    input_row.addWidget(input_edit)
    use_layout.addLayout(input_row)

    right_split.addWidget(use_panel)
    right_split.setSizes([220, 420])
    right_layout.addWidget(right_split)
    splitter.addWidget(right)
    splitter.setSizes([290, 830])
    root.addWidget(splitter)

    status = QStatusBar()
    status.showMessage(
        f"{len(tools)} tools · {len(categories)} categories · catalog: {catalog_path()}"
    )
    win.setStatusBar(status)
    win.setCentralWidget(central)

    state = {"category": None, "tool": None}
    proc = QProcess(win)
    proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
    help_timer = QTimer(win)
    help_timer.setSingleShot(True)

    def console_write(text):
        console.moveCursor(console.textCursor().MoveOperation.End)
        console.insertPlainText(text)
        console.ensureCursorVisible()

    def set_running(running):
        run_btn.setEnabled(not running and state["tool"] is not None)
        help_btn.setEnabled(not running and state["tool"] is not None)
        man_btn.setEnabled(not running and state["tool"] is not None)
        stop_btn.setEnabled(running)
        input_edit.setEnabled(running)

    def start_in_console(command_line, label, timeout_s=0):
        if proc.state() != QProcess.ProcessState.NotRunning:
            return
        console_write(f"\n$ {command_line}\n")
        status.showMessage(f"Running: {label}")
        proc.start("bash", ["-c", command_line])
        if not proc.waitForStarted(3000):
            console_write("[failed to start]\n")
            status.showMessage(f"Failed to start: {label}")
            return
        set_running(True)
        if timeout_s:
            help_timer.start(timeout_s * 1000)

    def on_ready_read():
        data = bytes(proc.readAll()).decode("utf-8", errors="replace")
        if data:
            console_write(data)

    def on_finished(exit_code, _status):
        help_timer.stop()
        console_write(f"\n[finished — exit code {exit_code}]\n")
        status.showMessage(f"Finished (exit code {exit_code})")
        set_running(False)

    def on_help_timeout():
        if proc.state() != QProcess.ProcessState.NotRunning:
            proc.terminate()
            console_write("\n[stopped — the tool did not answer in time]\n")

    proc.readyRead.connect(on_ready_read)
    proc.finished.connect(on_finished)
    help_timer.timeout.connect(on_help_timeout)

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
        run_btn.setEnabled(False)
        help_btn.setEnabled(False)
        man_btn.setEnabled(False)
        detail.setText("Select a tool to see how to use it.")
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
            run_btn.setEnabled(False)
            help_btn.setEnabled(False)
            man_btn.setEnabled(False)
            return
        t = item.data(Qt.ItemDataRole.UserRole)
        state["tool"] = t
        cmd = clean_exec(t.get("exec", ""))
        if t.get("terminal"):
            kind = "runs in the console below"
        else:
            kind = "graphical — Run opens it as its own window"
        detail.setText(
            f"<b>{t.get('name', '?')}</b> · {pretty_category(t.get('category', ''))} · {kind}<br>"
            f"<code>{cmd}</code><br>"
            f"Help shows the tool's own options; Manual opens its man page — both in the console."
        )
        if proc.state() == QProcess.ProcessState.NotRunning:
            run_btn.setEnabled(True)
            help_btn.setEnabled(True)
            man_btn.setEnabled(True)

    def do_run():
        t = state["tool"]
        if t is None:
            return
        if not t.get("terminal"):
            ok, info = launch_detached(t)
            if ok:
                console_write(f"\nLaunched {t.get('name')} as its own window: {info}\n")
                status.showMessage(f"Launched {t.get('name')}")
            else:
                console_write(f"\nLaunch failed for {t.get('name')}: {info}\n")
                status.showMessage(f"Launch failed: {t.get('name')}")
            return
        cmd = clean_exec(t.get("exec", ""))
        extra = args_edit.text().strip()
        full = f"{cmd} {extra}" if extra else cmd
        start_in_console(full, t.get("name", "tool"))

    def do_help():
        t = state["tool"]
        if t is None:
            return
        cmd = clean_exec(t.get("exec", ""))
        start_in_console(
            f"{cmd} --help 2>&1 | head -n 200", f"{t.get('name')} --help", timeout_s=10
        )

    def do_man():
        t = state["tool"]
        if t is None:
            return
        base = base_command(t.get("exec", ""))
        start_in_console(
            f"MANWIDTH=100 man {shlex.quote(base)} 2>/dev/null | col -b | head -n 300",
            f"man {base}",
            timeout_s=10,
        )

    def do_stop():
        if proc.state() != QProcess.ProcessState.NotRunning:
            proc.terminate()
            QTimer.singleShot(2000, lambda: proc.state() != QProcess.ProcessState.NotRunning and proc.kill())
            console_write("\n[stopped by user]\n")

    def do_send_input():
        if proc.state() != QProcess.ProcessState.NotRunning:
            line = input_edit.text()
            proc.write((line + "\n").encode("utf-8"))
            console_write(line + "\n")
            input_edit.clear()

    cat_list.currentRowChanged.connect(lambda _row: on_category_changed())
    tool_list.currentRowChanged.connect(lambda _row: on_tool_changed())
    tool_list.itemDoubleClicked.connect(lambda _item: do_run())
    run_btn.clicked.connect(do_run)
    help_btn.clicked.connect(do_help)
    man_btn.clicked.connect(do_man)
    stop_btn.clicked.connect(do_stop)
    clear_btn.clicked.connect(console.clear)
    clear_btn.setEnabled(True)
    args_edit.returnPressed.connect(do_run)
    input_edit.returnPressed.connect(do_send_input)
    search.textChanged.connect(lambda _text: refresh_tools())

    refresh_tools()
    win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
