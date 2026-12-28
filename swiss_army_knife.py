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

Every launch is logged to knife.log beside this script: tool, full
command, start/finish, exit code, duration, and the tail of the output,
so a tool that misbehaves leaves evidence instead of a shrug.

    python3 swiss_army_knife.py            the GUI
    python3 swiss_army_knife.py --check    catalog self-check, no display
    python3 swiss_army_knife.py --selftest battery-test the run process
                                           against a spread of tools and
                                           report what actually works

Version: read from the VERSION file beside this script (single source
of truth); falls back to the constant below.
"""

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from datetime import datetime

FALLBACK_VERSION = "1.2.1"
HERE = os.path.dirname(os.path.abspath(__file__))
LIVE_CATALOG = "/trinity/knowledge/toolbox/catalog.json"
BUNDLED_CATALOG = os.path.join(HERE, "catalog.json")
LOG_PATH = os.path.join(HERE, "knife.log")
# The fixed system tool dirs. Availability checks and child processes
# use these explicitly: many Kali tools live in /sbin or /usr/sbin,
# and whether those dirs are on PATH depends on how this app happened
# to be launched (desktop icon vs SSH shell gave different answers —
# v1.2.0 wrongly reported 14 installed tools as missing that way).
SYSTEM_DIRS = [
    "/usr/local/sbin",
    "/usr/local/bin",
    "/usr/sbin",
    "/usr/bin",
    "/sbin",
    "/bin",
]
FULL_PATH = ":".join(SYSTEM_DIRS)


def log_event(kind, message):
    stamp = datetime.now().isoformat(timespec="seconds")
    line = f"{stamp} [{kind}] {message}\n"
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(line)
    except OSError:
        pass
    return line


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


def tool_available(tool):
    """Is this entry's command actually on this machine? Kali's menu
    ships .desktop entries for tools whose packages were never
    installed; those entries faceplant with 'command not found'.
    Checks the fixed system dirs, not just the inherited PATH, so the
    answer is the same no matter how the app was launched."""
    base = base_command(tool.get("exec", ""))
    if not base:
        return False
    if base.startswith("/"):
        return os.access(base, os.X_OK)
    dirs = SYSTEM_DIRS + os.environ.get("PATH", "").split(os.pathsep)
    return any(os.access(os.path.join(d, base), os.X_OK) for d in dirs if d)


def launch_detached(tool):
    cmd = clean_exec(tool.get("exec", ""))
    if not cmd:
        return False, "this entry has no command"
    env = dict(os.environ)
    env["PATH"] = FULL_PATH + os.pathsep + env.get("PATH", "")
    try:
        subprocess.Popen(
            shlex.split(cmd),
            start_new_session=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env=env,
        )
        log_event("LAUNCH", f"detached {tool.get('name')}: {cmd}")
        return True, cmd
    except OSError as exc:
        log_event("FAIL", f"detached {tool.get('name')}: {exc}")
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


SELFTEST_MAJORS = [
    "nmap", "sqlmap", "hydra", "john", "hashcat", "aircrack-ng",
    "binwalk", "whatweb", "gobuster", "nikto", "wpscan", "msfconsole",
    "searchsploit", "enum4linux", "smbclient", "responder",
]


def run_selftest():
    """Drive the same QProcess run path the GUI uses against a spread
    of catalog tools (--help and --version probes, stdin closed, 10s
    timeout each) and log a verdict per tool."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QCoreApplication, QEventLoop, QProcess, QTimer

    app = QCoreApplication(sys.argv)
    tools, _categories = load_catalog()
    terminal_tools = [t for t in tools if t.get("terminal")]
    terminal_tools.sort(key=lambda t: t.get("name", "").lower())

    sample = []
    seen = set()
    step = max(1, len(terminal_tools) // 12)
    for t in terminal_tools[::step][:12]:
        sample.append(t)
        seen.add(t.get("name"))
    by_name = {t.get("name"): t for t in terminal_tools}
    for name in SELFTEST_MAJORS:
        if name in by_name and name not in seen:
            sample.append(by_name[name])
            seen.add(name)

    log_event("SELFTEST", f"start: {len(sample)} tools x (--help, --version)")
    results = []

    def probe(tool, flag):
        cmd = clean_exec(tool.get("exec", ""))
        full = f"export PATH={FULL_PATH}:$PATH; {cmd} {flag} 2>&1 | head -n 200"
        proc = QProcess()
        proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        started = time.monotonic()
        proc.start("bash", ["-c", full])
        if not proc.waitForStarted(3000):
            return ("FAIL", full, -1, 0, "failed to start")
        proc.closeWriteChannel()
        timed_out = False
        if not proc.waitForFinished(10000):
            timed_out = True
            proc.kill()
            proc.waitForFinished(2000)
        ms = int((time.monotonic() - started) * 1000)
        out = bytes(proc.readAll()).decode("utf-8", errors="replace")
        code = proc.exitCode()
        low = out.lower()
        if timed_out:
            verdict, note = "FAIL", "timeout after 10s"
        elif "command not found" in low:
            verdict, note = "MISS", "binary not installed on this machine"
        elif "invalid option" in low or "unrecognized option" in low or "unknown option" in low:
            verdict, note = "FLAG", "tool answered but rejects this flag (its help uses a different one)"
        elif out.strip():
            verdict, note = "OK", out.strip().splitlines()[0][:100]
        else:
            verdict, note = "FAIL", f"no output (exit {code})"
        log_event(
            "SELFTEST",
            f"{verdict} {tool.get('name')} {flag}: exit={code} {ms}ms — {note}",
        )
        print(f"{verdict:4} {tool.get('name'):16} {flag:9} exit={code} {ms}ms — {note}")
        return (verdict, full, code, ms, note)

    for tool in sample:
        for flag in ("--help", "--version"):
            results.append(probe(tool, flag))

    ok = sum(1 for r in results if r[0] == "OK")
    miss = sum(1 for r in results if r[0] == "MISS")
    flag = sum(1 for r in results if r[0] == "FLAG")
    fail = sum(1 for r in results if r[0] == "FAIL")
    log_event(
        "SELFTEST",
        f"done: OK={ok} MISS(not installed)={miss} FLAG(wrong flag)={flag} FAIL={fail} of {len(results)}",
    )
    print(
        f"\nSELFTEST: {ok} OK · {miss} not-installed · {flag} wrong-flag · "
        f"{fail} failed — of {len(results)} probes. Full log: {LOG_PATH}"
    )
    return 0 if fail == 0 else 1


def main():
    if "--check" in sys.argv:
        return run_check()
    if "--selftest" in sys.argv:
        return run_selftest()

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
    for t in tools:
        t["available"] = tool_available(t)
    missing = [t["name"] for t in tools if not t["available"]]
    log_event(
        "START",
        f"v{app_version()} catalog={catalog_path()} "
        f"tools={len(tools)} categories={len(categories)} "
        f"not-installed={len(missing)}: {', '.join(missing)}",
    )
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
    clear_btn.setEnabled(True)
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

    state = {"category": None, "tool": None, "started": 0.0, "label": "", "output_tail": []}
    proc = QProcess(win)
    proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
    help_timer = QTimer(win)
    help_timer.setSingleShot(True)

    def console_write(text):
        console.moveCursor(console.textCursor().MoveOperation.End)
        console.insertPlainText(text)
        console.ensureCursorVisible()
        for line in text.splitlines():
            state["output_tail"].append(line)
        state["output_tail"] = state["output_tail"][-5:]

    def set_running(running):
        t = state["tool"]
        run_btn.setEnabled(
            not running and t is not None and t.get("available", True)
        )
        help_btn.setEnabled(not running and t is not None)
        man_btn.setEnabled(not running and t is not None)
        stop_btn.setEnabled(running)
        input_edit.setEnabled(running)

    def start_in_console(command_line, label, timeout_s=0, close_stdin=False):
        if proc.state() != QProcess.ProcessState.NotRunning:
            return
        state["started"] = time.monotonic()
        state["label"] = label
        state["output_tail"] = []
        log_event("LAUNCH", f"{label}: {command_line}")
        console_write(f"\n$ {command_line}\n")
        status.showMessage(f"Running: {label}")
        proc.start("bash", ["-c", f"export PATH={FULL_PATH}:$PATH; {command_line}"])
        if not proc.waitForStarted(3000):
            log_event("FAIL", f"{label}: failed to start")
            console_write("[failed to start]\n")
            status.showMessage(f"Failed to start: {label}")
            return
        if close_stdin:
            proc.closeWriteChannel()
        set_running(True)
        if timeout_s:
            help_timer.start(timeout_s * 1000)

    def on_ready_read():
        data = bytes(proc.readAll()).decode("utf-8", errors="replace")
        if data:
            console_write(data)

    def on_finished(exit_code, _status):
        help_timer.stop()
        ms = int((time.monotonic() - state["started"]) * 1000)
        tail = " | ".join(state["output_tail"])
        log_event(
            "FINISH",
            f"{state['label']}: exit={exit_code} {ms}ms tail: {tail[:300]}",
        )
        console_write(f"\n[finished — exit code {exit_code}]\n")
        status.showMessage(f"Finished (exit code {exit_code})")
        set_running(False)

    def on_help_timeout():
        if proc.state() != QProcess.ProcessState.NotRunning:
            log_event("TIMEOUT", f"{state['label']}: no answer in time, terminated")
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
            text = f"{name} — {comment}" if comment else name
            if not t.get("available", True):
                text += "  [not installed]"
            item.setText(text)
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
        if t.get("available", True):
            note = "Help shows the tool's own options; Manual opens its man page — both in the console."
        else:
            note = (
                "<b>Not installed on this machine.</b> Kali's menu ships this "
                "entry, but the program itself was never installed — Run is "
                "disabled. Help and Manual will show whatever exists."
            )
        detail.setText(
            f"<b>{t.get('name', '?')}</b> · {pretty_category(t.get('category', ''))} · {kind}<br>"
            f"<code>{cmd}</code><br>{note}"
        )
        if proc.state() == QProcess.ProcessState.NotRunning:
            run_btn.setEnabled(t.get("available", True))
            help_btn.setEnabled(True)
            man_btn.setEnabled(True)

    def do_run():
        t = state["tool"]
        if t is None:
            return
        if not t.get("available", True):
            console_write(
                f"\n{t.get('name')} is not installed on this machine — nothing to run.\n"
            )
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
        chain = (
            f"out=$({cmd} --help 2>&1); "
            "printf '%s\\n' \"$out\" | head -n 200; "
            "if printf '%s' \"$out\" | grep -qiE 'invalid option|unknown option|unrecognized option'; "
            f"then echo; echo '--- --help not accepted; trying -h ---'; {cmd} -h 2>&1 | head -n 200; fi"
        )
        start_in_console(
            chain,
            f"{t.get('name')} --help",
            timeout_s=10,
            close_stdin=True,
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
            close_stdin=True,
        )

    def do_stop():
        if proc.state() != QProcess.ProcessState.NotRunning:
            log_event("STOP", f"{state['label']}: stopped by user")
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
    args_edit.returnPressed.connect(do_run)
    input_edit.returnPressed.connect(do_send_input)
    search.textChanged.connect(lambda _text: refresh_tools())

    refresh_tools()
    win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
