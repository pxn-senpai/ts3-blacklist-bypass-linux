#!/usr/bin/env python3
"""TS3 Blacklist Bypass - one-click Linux desktop app.

The GUI adds the TeamSpeak 3 blacklist domains to /etc/hosts (after a backup)
and clears the TeamSpeak 3 client cache.  The system asks for the admin
password through pkexec.  The same file also works as a command line helper:

    sudo ts3-bypass-gui --apply --user "$USER"
    sudo ts3-bypass-gui --restore --user "$USER"
    ts3-bypass-gui --status

Based on: https://github.com/AsmrCodeZ-YT/Teamspeak-Client-Blacklist-Bypass-Python
"""

from __future__ import annotations

import argparse
import json
import os
import pwd
import queue
import shutil
import subprocess
import sys
import threading
from datetime import datetime
from pathlib import Path

APP_NAME = "TS3 Blacklist Bypass"
APP_VERSION = "1.0.0"
SCRIPT_PATH = Path(__file__).resolve()

HOSTS_PATH = Path("/etc/hosts")
CACHE_SUBPATH = Path(".ts3client") / "cache"
HOSTS_ENTRIES = (
    "0.0.0.0 blacklist2.teamspeak.com",
    "0.0.0.0 blacklist.teamspeak.com",
)
BACKUP_SUFFIX = ".bak"

# tkinter is loaded only when the GUI starts, so the helper works without it.
tk = None
messagebox = None

# ---------------------------------------------------------------------------
# Core logic (no GUI imports here)
# ---------------------------------------------------------------------------


def normalize_line(line: str) -> str:
    """Collapse runs of whitespace so host file lines compare reliably."""
    return " ".join(line.split())


def _hosts_state_from_text(text: str, entries=HOSTS_ENTRIES):
    seen = {normalize_line(line) for line in text.splitlines()}
    present = [entry for entry in entries if normalize_line(entry) in seen]
    missing = [entry for entry in entries if normalize_line(entry) not in seen]
    return present, missing


def get_hosts_state(hosts_path=HOSTS_PATH, entries=HOSTS_ENTRIES):
    text = Path(hosts_path).read_text(encoding="utf-8", errors="replace")
    present, missing = _hosts_state_from_text(text, entries)
    return {"present": present, "missing": missing, "active": bool(present) and not missing}


def backup_hosts(hosts_path) -> Path:
    hosts_path = Path(hosts_path)
    backup = Path(str(hosts_path) + BACKUP_SUFFIX)
    shutil.copy2(hosts_path, backup)
    return backup


def add_hosts_entries(hosts_path=HOSTS_PATH, entries=HOSTS_ENTRIES):
    """Append the missing bypass entries.  Returns a result dict."""
    hosts_path = Path(hosts_path)
    content = hosts_path.read_text(encoding="utf-8")
    present, missing = _hosts_state_from_text(content, entries)
    if not missing:
        return {"added": [], "already": present, "backup": None}

    backup = backup_hosts(hosts_path)
    prefix = "" if (not content or content.endswith("\n")) else "\n"
    with open(hosts_path, "a", encoding="utf-8") as handle:
        if prefix:
            handle.write(prefix)
        for line in missing:
            handle.write(line + "\n")
    return {"added": missing, "already": present, "backup": str(backup)}


def remove_hosts_entries(hosts_path=HOSTS_PATH, entries=HOSTS_ENTRIES):
    """Remove the bypass entries and keep every other line unchanged."""
    hosts_path = Path(hosts_path)
    content = hosts_path.read_text(encoding="utf-8")
    targets = {normalize_line(entry) for entry in entries}
    original_lines = content.splitlines(keepends=True)
    kept_lines = []
    removed = []
    for line in original_lines:
        key = normalize_line(line)
        if key in targets:
            removed.append(key)
        else:
            kept_lines.append(line)
    if not removed:
        return {"removed": [], "backup": None}

    backup = backup_hosts(hosts_path)
    tmp_path = hosts_path.with_name(hosts_path.name + ".ts3bypass.tmp")
    with open(tmp_path, "w", encoding="utf-8") as handle:
        handle.writelines(kept_lines)
    shutil.copymode(hosts_path, tmp_path)
    os.replace(tmp_path, hosts_path)
    return {"removed": removed, "backup": str(backup)}


def describe_cache(cache_dir):
    cache_dir = Path(cache_dir)
    if not cache_dir.exists():
        return {"exists": False, "files": 0, "bytes": 0}
    files = 0
    total = 0
    for root, _dirs, names in os.walk(cache_dir):
        for name in names:
            files += 1
            try:
                total += os.path.getsize(os.path.join(root, name))
            except OSError:
                pass
    return {"exists": True, "files": files, "bytes": total}


def clear_cache(cache_dir):
    cache_dir = Path(cache_dir)
    if cache_dir.is_symlink() or cache_dir.is_file():
        cache_dir.unlink()
        return {"existed": True, "cleared": True, "files": 0, "bytes": 0}
    if not cache_dir.exists():
        return {"existed": False, "cleared": False, "files": 0, "bytes": 0}
    info = describe_cache(cache_dir)
    shutil.rmtree(cache_dir)
    return {"existed": True, "cleared": True, "files": info["files"], "bytes": info["bytes"]}


def resolve_user(username=None):
    """Return (name, home) for the given user, or for the invoking user."""
    if username:
        entry = pwd.getpwnam(username)
        return entry.pw_name, Path(entry.pw_dir)
    if os.geteuid() == 0 and os.environ.get("SUDO_USER"):
        try:
            entry = pwd.getpwnam(os.environ["SUDO_USER"])
            return entry.pw_name, Path(entry.pw_dir)
        except KeyError:
            pass
    entry = pwd.getpwuid(os.geteuid())
    return entry.pw_name, Path(entry.pw_dir)


def apply_bypass(hosts_path, cache_dir):
    """One-click action: add hosts entries and clear the TS3 cache."""
    errors = []
    hosts_result = None
    cache_result = None
    try:
        hosts_result = add_hosts_entries(hosts_path)
    except Exception as exc:  # noqa: BLE001 - report every failure to the user
        errors.append(f"Hosts update failed: {exc}")
    try:
        cache_result = clear_cache(cache_dir)
    except Exception as exc:  # noqa: BLE001
        errors.append(f"Cache clean failed: {exc}")
    return {
        "ok": not errors,
        "action": "apply",
        "hosts": hosts_result,
        "cache": cache_result,
        "errors": errors,
    }


def restore_bypass(hosts_path):
    errors = []
    hosts_result = None
    try:
        hosts_result = remove_hosts_entries(hosts_path)
    except Exception as exc:  # noqa: BLE001
        errors.append(f"Hosts restore failed: {exc}")
    return {
        "ok": not errors,
        "action": "restore",
        "hosts": hosts_result,
        "cache": None,
        "errors": errors,
    }


def collect_status(hosts_path=HOSTS_PATH, cache_dir=None):
    result = {"hosts_path": str(hosts_path), "cache_dir": str(cache_dir) if cache_dir else ""}
    try:
        state = get_hosts_state(hosts_path)
        result.update(
            {
                "hosts_ok": True,
                "hosts_present": state["present"],
                "hosts_missing": state["missing"],
            }
        )
    except Exception as exc:  # noqa: BLE001
        result.update(
            {
                "hosts_ok": False,
                "hosts_present": [],
                "hosts_missing": list(HOSTS_ENTRIES),
                "hosts_error": str(exc),
            }
        )
    cache = describe_cache(cache_dir) if cache_dir else {"exists": False, "files": 0, "bytes": 0}
    result["cache_exists"] = cache["exists"]
    result["cache_files"] = cache["files"]
    result["cache_bytes"] = cache["bytes"]
    return result


def run_helper(action, user=None, hosts_path=None, cache_dir=None):
    """Run apply/restore.  Must be called as root (directly or through pkexec)."""
    username, home = resolve_user(user)
    hpath = Path(hosts_path) if hosts_path else HOSTS_PATH
    cdir = Path(cache_dir) if cache_dir else home / CACHE_SUBPATH
    if os.geteuid() != 0:
        return {
            "ok": False,
            "action": action,
            "user": username,
            "hosts_path": str(hpath),
            "cache_dir": str(cdir),
            "hosts": None,
            "cache": None,
            "errors": ["Admin rights are required. Start the app normally and confirm the password."],
        }
    if action == "apply":
        result = apply_bypass(hpath, cdir)
    else:
        result = restore_bypass(hpath)
    result.update({"user": username, "hosts_path": str(hpath), "cache_dir": str(cdir)})
    return result


def print_human(result):
    print(f"{APP_NAME} {APP_VERSION}")
    print(f"Action: {result.get('action')}")
    if result.get("user"):
        print(f"User: {result['user']}")
    if result.get("hosts_path"):
        print(f"Hosts file: {result['hosts_path']}")
    for err in result.get("errors") or []:
        print(f"ERROR: {err}")
    hosts = result.get("hosts")
    if hosts:
        if hosts.get("backup"):
            print(f"Backup: {hosts['backup']}")
        for line in hosts.get("added") or []:
            print(f"Added: {line}")
        for line in hosts.get("already") or []:
            print(f"Already present: {line}")
        for line in hosts.get("removed") or []:
            print(f"Removed: {line}")
        if result.get("action") == "apply" and not hosts.get("added"):
            print("No new hosts entries were needed.")
        if result.get("action") == "restore":
            if not hosts.get("removed"):
                print("No bypass entries were found.")
    cache = result.get("cache")
    if cache:
        if cache.get("cleared"):
            print(f"Cache cleared: {result.get('cache_dir')} ({cache.get('files', 0)} files)")
        else:
            print(f"Cache folder not found: {result.get('cache_dir')}")
    if result.get("ok"):
        print("Done. Restart TeamSpeak 3 to apply the change.")


# ---------------------------------------------------------------------------
# GUI
# ---------------------------------------------------------------------------

BG = "#0f172a"
CARD = "#1e293b"
BORDER = "#334155"
TEXT = "#f8fafc"
MUTED = "#94a3b8"
DIM = "#64748b"
ACCENT = "#14b8a6"
ACCENT_HOVER = "#0d9488"
ACCENT_ACTIVE = "#0f766e"
ACCENT_TEXT = "#5eead4"
DISABLED_BG = "#334155"
LOG_BG = "#0b1220"
LOG_TEXT = "#cbd5e1"
OK = "#34d399"
WARN = "#fbbf24"
ERR = "#f87171"
INFO_BLUE = "#38bdf8"
CACHE_EMPTY_DOT = "#475569"


def shorten_home(path, home) -> str:
    path_text = str(path)
    home_text = str(home).rstrip("/")
    if home_text and path_text.startswith(home_text):
        return "~" + path_text[len(home_text):]
    return path_text


class BypassApp:
    def __init__(self, root, ui_family: str, mono_family: str):
        self.root = root
        self.ui_family = ui_family
        self.mono_family = mono_family
        self.busy = False
        self.results: "queue.Queue[dict]" = queue.Queue()
        self.username, self.home = resolve_user()
        self.hosts_path = HOSTS_PATH
        self.cache_dir = self.home / CACHE_SUBPATH

        self.root.title(APP_NAME)
        self.root.configure(bg=BG)
        width, height = 620, 600
        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        pos_x = max(0, (screen_w - width) // 2)
        pos_y = max(0, (screen_h - height) // 3)
        self.root.geometry(f"{width}x{height}+{pos_x}+{pos_y}")
        self.root.minsize(540, 540)

        self._build_ui()
        self._log("Ready. Press Enable Bypass to start.", "info")
        self.refresh_status()

    # -- layout -----------------------------------------------------------

    def _build_ui(self):
        outer = tk.Frame(self.root, bg=BG)
        outer.pack(fill="both", expand=True, padx=24, pady=(18, 16))

        header = tk.Frame(outer, bg=BG)
        header.pack(fill="x")
        icon = tk.Canvas(header, width=48, height=48, bg=BG, highlightthickness=0)
        icon.pack(side="left")
        points = [
            10, 0, 38, 0, 48, 0, 48, 10,
            48, 38, 48, 48, 38, 48, 10, 48,
            0, 48, 0, 38, 0, 10, 0, 0,
        ]
        icon.create_polygon(points, smooth=True, fill=ACCENT, outline="")
        icon.create_polygon(29, 8, 14, 27, 22, 27, 18, 40, 34, 21, 26, 21, fill="#ffffff", outline="")

        titles = tk.Frame(header, bg=BG)
        titles.pack(side="left", padx=(14, 0))
        tk.Label(
            titles, text=APP_NAME, font=(self.ui_family, 17, "bold"), bg=BG, fg=TEXT, anchor="w"
        ).pack(fill="x")
        tk.Label(
            titles,
            text="Fix TeamSpeak 3 blacklist errors and clear its cache in one click.",
            font=(self.ui_family, 9),
            bg=BG,
            fg=MUTED,
            anchor="w",
        ).pack(fill="x", pady=(2, 0))

        self._build_status_card(outer)
        self._build_buttons(outer)
        self._build_log(outer)

        footer = tk.Frame(outer, bg=BG)
        footer.pack(fill="x", pady=(10, 0))
        tk.Label(footer, text=f"Version {APP_VERSION}", font=(self.ui_family, 8), bg=BG, fg=DIM).pack(
            side="left"
        )
        tk.Label(
            footer,
            text="The system asks for your admin password.",
            font=(self.ui_family, 8),
            bg=BG,
            fg=DIM,
        ).pack(side="right")

    def _build_status_card(self, parent):
        card = tk.Frame(parent, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        card.pack(fill="x", pady=(18, 0))
        inner = tk.Frame(card, bg=CARD)
        inner.pack(fill="x", padx=16, pady=12)
        inner.columnconfigure(1, weight=1)

        self.hosts_dot = tk.Label(inner, text="\u25cf", font=(self.ui_family, 11), bg=CARD, fg=MUTED)
        self.hosts_dot.grid(row=0, column=0, sticky="w", padx=(0, 8))
        tk.Label(
            inner, text="Hosts entries", font=(self.ui_family, 10, "bold"), bg=CARD, fg=TEXT
        ).grid(row=0, column=1, sticky="w")
        self.hosts_value = tk.Label(
            inner, text="Checking...", font=(self.ui_family, 9, "bold"), bg=CARD, fg=MUTED
        )
        self.hosts_value.grid(row=0, column=2, sticky="e")

        self.cache_dot = tk.Label(inner, text="\u25cf", font=(self.ui_family, 11), bg=CARD, fg=MUTED)
        self.cache_dot.grid(row=1, column=0, sticky="w", padx=(0, 8), pady=(6, 0))
        tk.Label(
            inner, text="TeamSpeak 3 cache", font=(self.ui_family, 10, "bold"), bg=CARD, fg=TEXT
        ).grid(row=1, column=1, sticky="w", pady=(6, 0))
        self.cache_value = tk.Label(
            inner, text="Checking...", font=(self.ui_family, 9, "bold"), bg=CARD, fg=MUTED
        )
        self.cache_value.grid(row=1, column=2, sticky="e", pady=(6, 0))

        self.cache_path_label = tk.Label(
            inner, text="", font=(self.ui_family, 8), bg=CARD, fg=MUTED, anchor="w"
        )
        self.cache_path_label.grid(row=2, column=0, columnspan=3, sticky="w", pady=(8, 0))

    def _build_buttons(self, parent):
        self.apply_btn = tk.Button(
            parent,
            text="Enable Bypass",
            command=lambda: self.start_action("apply"),
            bg=ACCENT,
            fg="#ffffff",
            activebackground=ACCENT_ACTIVE,
            activeforeground="#ffffff",
            disabledforeground=MUTED,
            relief="flat",
            bd=0,
            highlightthickness=0,
            font=(self.ui_family, 14, "bold"),
            cursor="hand2",
            pady=12,
        )
        self.apply_btn.pack(fill="x", pady=(18, 8))
        self.apply_btn.bind("<Enter>", lambda _e: self._hover(True))
        self.apply_btn.bind("<Leave>", lambda _e: self._hover(False))

        self.restore_btn = tk.Button(
            parent,
            text="Remove Bypass Entries",
            command=lambda: self.start_action("restore"),
            bg=CARD,
            fg=LOG_TEXT,
            activebackground=BORDER,
            activeforeground=TEXT,
            disabledforeground=DIM,
            relief="flat",
            bd=0,
            highlightthickness=1,
            highlightbackground=BORDER,
            font=(self.ui_family, 10),
            cursor="hand2",
            pady=7,
        )
        self.restore_btn.pack(fill="x")

    def _build_log(self, parent):
        wrap = tk.Frame(parent, bg=LOG_BG, highlightbackground=BORDER, highlightthickness=1)
        wrap.pack(fill="both", expand=True, pady=(16, 0))
        self.log_text = tk.Text(
            wrap,
            bg=LOG_BG,
            fg=LOG_TEXT,
            relief="flat",
            bd=0,
            highlightthickness=0,
            font=(self.mono_family, 9),
            wrap="word",
            padx=12,
            pady=10,
            height=8,
            state="disabled",
            cursor="arrow",
            selectbackground=BORDER,
        )
        self.log_text.pack(fill="both", expand=True)
        self.log_text.tag_configure("info", foreground=LOG_TEXT)
        self.log_text.tag_configure("muted", foreground=MUTED)
        self.log_text.tag_configure("ok", foreground=OK)
        self.log_text.tag_configure("warn", foreground=WARN)
        self.log_text.tag_configure("err", foreground=ERR)
        self.log_text.tag_configure("accent", foreground=ACCENT_TEXT)

    # -- ui helpers -------------------------------------------------------

    def _log(self, message: str, tag: str = "info"):
        stamp = datetime.now().strftime("%H:%M:%S")
        self.log_text.config(state="normal")
        self.log_text.insert("end", f"{stamp}  {message}\n", tag)
        self.log_text.see("end")
        self.log_text.config(state="disabled")

    def _hover(self, active: bool):
        if self.busy:
            return
        self.apply_btn.config(bg=ACCENT_HOVER if active else ACCENT)

    def set_busy(self, busy: bool):
        self.busy = busy
        if busy:
            self.apply_btn.config(state="disabled", bg=DISABLED_BG, fg=MUTED, text="Working...")
            self.restore_btn.config(state="disabled", cursor="arrow")
        else:
            self.apply_btn.config(state="normal", bg=ACCENT, fg="#ffffff", text="Enable Bypass")
            self.apply_btn.config(cursor="hand2")
            self.restore_btn.config(state="normal", cursor="hand2")

    def refresh_status(self):
        status = collect_status(self.hosts_path, self.cache_dir)
        present = len(status["hosts_present"])
        total = len(HOSTS_ENTRIES)
        if present == total:
            text, color = "Active", OK
        elif present == 0:
            text, color = "Not applied", MUTED
        else:
            text, color = f"Partial ({present}/{total})", WARN
        self.hosts_dot.config(fg=color)
        self.hosts_value.config(text=text, fg=color)

        if status["cache_exists"]:
            files = status["cache_files"]
            suffix = "" if files == 1 else "s"
            self.cache_dot.config(fg=INFO_BLUE)
            self.cache_value.config(text=f"Present ({files} file{suffix})", fg=TEXT)
        else:
            self.cache_dot.config(fg=CACHE_EMPTY_DOT)
            self.cache_value.config(text="Empty", fg=MUTED)

        path_text = shorten_home(self.cache_dir, self.home)
        self.cache_path_label.config(text=f"Cache folder: {path_text}")

    # -- actions ----------------------------------------------------------

    def start_action(self, action: str):
        if self.busy:
            return
        self.set_busy(True)
        if os.geteuid() == 0:
            self._log(f"Running {action} as admin...", "info")
        else:
            self._log("Requesting admin access...", "info")
        worker = threading.Thread(target=self._worker, args=(action,), daemon=True)
        worker.start()
        self.root.after(80, self._poll_results)

    def _worker(self, action: str):
        try:
            result = self._execute(action)
        except Exception as exc:  # noqa: BLE001
            result = {
                "ok": False,
                "action": action,
                "hosts": None,
                "cache": None,
                "errors": [str(exc)],
            }
        self.results.put(result)

    def _execute(self, action: str):
        if os.geteuid() == 0:
            return run_helper(action, self.username, str(self.hosts_path), str(self.cache_dir))

        pkexec = shutil.which("pkexec")
        if not pkexec:
            return self._failure(
                action,
                "pkexec is not installed. Install polkit, or run in a terminal: "
                f'sudo ts3-bypass-gui --{action} --user "{self.username}"',
            )
        command = [
            pkexec,
            sys.executable,
            str(SCRIPT_PATH),
            f"--{action}",
            "--user",
            self.username,
            "--json",
        ]
        try:
            proc = subprocess.run(command, capture_output=True, text=True, timeout=600)
        except FileNotFoundError:
            return self._failure(action, "pkexec was not found. Install polkit and try again.")
        except subprocess.TimeoutExpired:
            return self._failure(action, "The admin request timed out. Try again.")

        payload = None
        for line in reversed(proc.stdout.splitlines()):
            candidate = line.strip()
            if candidate.startswith("{"):
                try:
                    payload = json.loads(candidate)
                except json.JSONDecodeError:
                    payload = None
                break
        if isinstance(payload, dict) and "ok" in payload:
            payload.setdefault("action", action)
            return payload

        stderr_tail = (proc.stderr or "").strip().splitlines()
        detail = stderr_tail[-1] if stderr_tail else f"exit code {proc.returncode}"
        if proc.returncode == 126:
            return self._failure(action, "Admin authentication was canceled.")
        if proc.returncode == 127:
            return self._failure(
                action,
                "Admin access was denied (no polkit agent or pkexec blocked). "
                "Try again, or run in a terminal: "
                f'sudo ts3-bypass-gui --{action} --user "{self.username}"',
            )
        return self._failure(action, f"Admin action failed: {detail}")

    @staticmethod
    def _failure(action: str, message: str):
        return {
            "ok": False,
            "action": action,
            "hosts": None,
            "cache": None,
            "errors": [message],
        }

    def _poll_results(self):
        try:
            result = self.results.get_nowait()
        except queue.Empty:
            self.root.after(80, self._poll_results)
            return
        self._handle_result(result)

    def _handle_result(self, result: dict):
        action = result.get("action", "apply")
        self.set_busy(False)
        self.refresh_status()
        ok = bool(result.get("ok"))
        errors = result.get("errors") or []
        hosts_path = result.get("hosts_path") or str(self.hosts_path)
        cache_dir = result.get("cache_dir") or str(self.cache_dir)
        hosts = result.get("hosts") or {}
        cache = result.get("cache")

        if action == "restore":
            removed = hosts.get("removed") or []
            if removed:
                if hosts.get("backup"):
                    self._log(f"Backup saved: {hosts['backup']}", "muted")
                self._log(f"Removed {len(removed)} bypass entries from {hosts_path}.", "ok")
                self._log("Done. Restart TeamSpeak 3 to apply.", "accent")
            elif ok:
                self._log(f"No bypass entries found in {hosts_path}. Nothing to remove.", "warn")
        else:
            if hosts:
                if hosts.get("backup"):
                    self._log(f"Backup saved: {hosts['backup']}", "muted")
                added = hosts.get("added") or []
                if added:
                    self._log(f"Added {len(added)} bypass entries to {hosts_path}.", "ok")
                else:
                    self._log(f"Bypass entries are already in {hosts_path}.", "info")
            if cache:
                if cache.get("cleared"):
                    files = cache.get("files", 0)
                    self._log(f"Cache cleared: {cache_dir} ({files} files).", "ok")
                elif ok:
                    self._log(f"Cache folder not found: {cache_dir}", "warn")
            if ok:
                self._log("Done. Restart TeamSpeak 3 to connect.", "accent")

        for message in errors:
            self._log(message, "err")
        if not ok:
            detail = "\n".join(errors) if errors else "The action failed."
            messagebox.showerror(APP_NAME, detail, parent=self.root)


def pick_family(available, candidates, fallback="TkDefaultFont") -> str:
    for name in candidates:
        if name in available:
            return name
    return fallback


def run_gui() -> int:
    global tk, messagebox
    try:
        import tkinter as tk_module
        from tkinter import font as tkfont
        from tkinter import messagebox as messagebox_module
    except ImportError:
        print(
            "tkinter is not installed. On Debian/Ubuntu run: sudo apt install python3-tk",
            file=sys.stderr,
        )
        return 1

    tk = tk_module
    messagebox = messagebox_module

    try:
        root = tk.Tk()
    except tk.TclError as exc:
        print(f"Cannot open a window: {exc}", file=sys.stderr)
        return 1

    available = set(tkfont.families(root))
    ui_family = pick_family(
        available,
        ["Inter", "Cantarell", "Ubuntu", "DejaVu Sans", "Liberation Sans", "Noto Sans"],
    )
    mono_family = pick_family(
        available,
        ["JetBrains Mono", "DejaVu Sans Mono", "Liberation Mono", "Ubuntu Mono", "Noto Sans Mono"],
        fallback="TkFixedFont",
    )

    BypassApp(root, ui_family, mono_family)
    root.mainloop()
    return 0


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def build_parser():
    parser = argparse.ArgumentParser(
        prog="ts3-bypass-gui",
        description="One-click TeamSpeak 3 blacklist bypass and cache cleaner.",
    )
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument(
        "--apply",
        action="store_true",
        help="Add the hosts bypass entries and clear the TS3 cache (needs root).",
    )
    actions.add_argument(
        "--restore",
        action="store_true",
        help="Remove the hosts bypass entries (needs root).",
    )
    actions.add_argument(
        "--status",
        action="store_true",
        help="Print the current state as JSON (no root needed).",
    )
    parser.add_argument(
        "--user",
        help="Linux user whose TeamSpeak 3 cache is cleared (default: the invoking user).",
    )
    parser.add_argument("--json", action="store_true", help="Print the result as JSON.")
    parser.add_argument("--version", action="version", version=f"{APP_NAME} {APP_VERSION}")
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)

    if args.status:
        _username, home = resolve_user(args.user)
        status = collect_status(HOSTS_PATH, home / CACHE_SUBPATH)
        print(json.dumps(status))
        return 0

    if args.apply or args.restore:
        action = "apply" if args.apply else "restore"
        result = run_helper(action, args.user)
        if args.json:
            print(json.dumps(result))
        else:
            print_human(result)
        return 0 if result["ok"] else 1

    return run_gui()


if __name__ == "__main__":
    sys.exit(main())
