#!/usr/bin/env python3
"""Commits Joe's own code and sends it to GitHub when it has changed. Joe does this every ten minutes,
but only in a copy where you switched it on: git config joe.autosave true

The repository is public, so it is careful. It waits until nothing has changed for five minutes and the tests
pass. It stops when a line looks like a password, a key, an email address or something about you.
New files are only sent if they are Python files. Others wait for you: git add <file>.
"""
import os
import re
import subprocess
import sys
import time

from history import run
from me import ME
from system import LINUX, WINDOWS
from system import lock as hold

HERE = os.path.dirname(os.path.abspath(__file__))
QUIET = 5 * 60  # seconds without a change: you are probably done
SECRET = re.compile(r"tvly-\w{8}|gh[pousr]_\w{16}|github_pat_\w{16}|sk-[\w-]{20}|AKIA\w{16}|-----BEGIN [A-Z ]*PRIVATE KEY|"
                    r"(?:password|secret|api_?key|token)\s*[=:]\s*[\"'][^\"'\s]{8,}[\"']|"
                    r"\b[\w.+-]+@[\w-]+\.(?:com|net|org|ma|fr|edu|io)\b", re.IGNORECASE)


def private_words():
    """What must never be sent: your name, city, home folder and search key."""
    words = [os.path.expanduser("~")] + [ME[key] for key in ("name", "city") if ME[key] not in ("friend", "Rabat")]
    try:
        with open(os.path.expanduser("~/.config/joemascot/search-key"), encoding="utf-8") as f:
            words.append(f.read().strip())
    except OSError:
        pass
    return [word.lower() for word in words if len(word) > 2]


def problem(changes, private=()):
    """The file with the first added line that shouldn't be public, or ""."""
    name = ""
    for line in changes.splitlines():
        if line.startswith("+++ "):
            name = line[6:] if line.startswith("+++ b/") else name
        elif line.startswith("+") and (SECRET.search(line) or any(word in line.lower() for word in private)):
            return name or "a file"
    return ""


def tests_pass(folder):
    try:
        run(*() if WINDOWS else ("nice",), sys.executable, "-W", "ignore", "-m", "unittest", "-q", "test_desktop", "test_people",
            *("test_hook",) if LINUX else (), folder=folder, seconds=120)
        return True
    except subprocess.SubprocessError:
        return False


def wanted(folder=HERE):
    """Is this a copy that its owner works on?"""
    try:
        return run("git", "config", "--default", "false", "--get", "joe.autosave", folder=folder) == "true"
    except (OSError, subprocess.SubprocessError):
        return False


def save(folder=HERE, now=None):
    """"sent", "nothing new", "later", "off", or a problem in words."""
    git = os.path.join(folder, ".git")
    if not os.path.isdir(git):
        return "off"

    def ask(*command):
        return run("git", *command, folder=folder, seconds=120)
    if ask("config", "--default", "false", "--get", "joe.autosave") != "true":
        return "off"
    with open(os.path.join(git, "joe.lock"), "w") as lock:
        hold(lock)
        if ask("branch", "--show-current") != "main" or any(
                os.path.exists(os.path.join(git, busy)) for busy in ("index.lock", "MERGE_HEAD", "rebase-merge", "rebase-apply")):
            return "later"  # you are in the middle of something
        new = [n for n in ask("ls-files", "--others", "--exclude-standard").splitlines() if n.endswith(".py") and "/" not in n]
        changed = ask("diff", "--name-only", "HEAD").splitlines() + new
        waiting = ask("rev-list", "HEAD", "--not", "--remotes=origin")
        if not changed and not waiting:
            return "nothing new"
        times = [os.path.getmtime(os.path.join(folder, n)) for n in changed if os.path.exists(os.path.join(folder, n))]
        if times and (now or time.time()) - max(times) < QUIET:
            return "later"
        if changed:
            if not tests_pass(folder):
                return "my code has changed but a test fails, so I didn't send it to GitHub."
            before = ask("write-tree")
            ask("add", "-u")
            ask("add", "--", *new) if new else None
        found = problem(ask("diff", "--cached", "HEAD") + "\n" + ask("log", "-p", "--format=", "HEAD", "--not", "--remotes=origin"),
                        private_words())
        if found:
            ask("read-tree", before) if changed else None  # as it was
            return f"{found} has something private in it, so I didn't send my code to GitHub."
        if changed:
            names = ", ".join(changed[:3]) + (f" and {len(changed) - 3} more" if len(changed) > 3 else "")
            ask("commit", "-q", "-m", f"Update {names}")
        try:
            ask("push", "-q", "origin", "main")
            return "sent"
        except subprocess.SubprocessError:
            return "I committed my code here, but couldn't send it to GitHub. I'll try again later."


if __name__ == "__main__":
    print(save())
