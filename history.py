#!/usr/bin/env python3
"""Keeps your chats in a private GitHub repository: one readable page per chat, saved when you close the chat window.

  python3 history.py setup     create the private repository, once
  python3 history.py           save now

The pages are in ~/.local/share/joemascot/history. Of files you added, only the names are kept.
Nothing is sent unless GitHub says that the repository is private.
"""
import json
import os
import re
import subprocess
import sys
import time

from system import QUIETLY
from system import lock as hold

REPOSITORY = "joemascot-chats"
README = """# Chats with Joe

Saved by [Joe](https://github.com/{owner}/joemascot) each time the chat window closes. One page per chat, in `chats/`.
Of files that were added to a chat, only the names are here.
"""


def base():
    return os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "joemascot")


def run(*command, folder=None, seconds=60):
    """The output of a command that never asks for anything. Fails with CalledProcessError."""
    return subprocess.run(command, cwd=folder, timeout=seconds, check=True, capture_output=True, text=True, stdin=subprocess.DEVNULL,
                          env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GH_PROMPT_DISABLED": "1"}, **QUIETLY).stdout.strip()


def started(chat):
    """The id of a chat is the moment it was made."""
    try:
        return time.localtime(int(chat["id"]) / 1e9)
    except (ValueError, OverflowError, OSError):
        return time.localtime(0)


def file_name(chat):
    title = re.sub(r"[^\w]+", "-", chat["title"]).strip("-")[:50] or "chat"
    return f"{time.strftime('%Y-%m-%d', started(chat))}-{title}-{re.sub(r'[^0-9A-Za-z]', '', chat['id'])[-6:]}.md"


def page(chat):
    lines = [f"# {' '.join(chat['title'].split())}", "", time.strftime("*%d/%m/%Y %H:%M*", started(chat))]
    if chat["files"]:
        lines += ["", "Files: " + ", ".join(f["name"] for f in chat["files"])]
    for message in chat["messages"]:
        lines += ["", "### " + ("You" if message["role"] == "user" else "Joe"), "", message["text"]]
        lines += ["", f"*{message['joke']}*"] if message.get("joke") else []
        lines += ["", f"**{message['warning']}**"] if message.get("warning") else []
        sources = [f"{i}. [{s['title']}]({s['url']})" for i, s in enumerate(message.get("sources", []), 1)]
        lines += [""] + sources if sources else []
    return "\n".join(lines) + "\n"


def read_chats(folder):
    found = []
    for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else ():
        try:
            with open(os.path.join(folder, name), encoding="utf-8") as f:
                chat = json.load(f)
            if name.endswith(".json") and chat["messages"]:
                found.append((file_name(chat), page(chat)))
        except (OSError, ValueError, KeyError, TypeError):
            pass  # half written, or not a chat
    return dict(found)


def write(pages, folder):
    """Make the folder hold exactly these pages."""
    os.makedirs(folder, exist_ok=True)
    for name in os.listdir(folder):
        if name.endswith(".md") and name not in pages:
            os.remove(os.path.join(folder, name))
    for name, text in pages.items():
        with open(os.path.join(folder, name), "w", encoding="utf-8") as f:
            f.write(text)


def private(address):
    return json.loads(run("gh", "repo", "view", address, "--json", "isPrivate"))["isPrivate"] is True


def save(chats=None, history=None):
    """Commit what changed and send it. "sent", "nothing new", "off" without a repository, or what went wrong."""
    history = history or os.path.join(base(), "history")
    if not os.path.isdir(os.path.join(history, ".git")):
        return "off"
    with open(os.path.join(history, ".git", "joe.lock"), "w") as lock:
        hold(lock)  # you may close the window twice in a row
        write(read_chats(chats or os.path.join(base(), "chats")), os.path.join(history, "chats"))
        run("git", "add", "-A", folder=history)
        changed = run("git", "diff", "--cached", "--name-only", folder=history).splitlines()
        if changed:
            run("git", "commit", "-q", "-m", f"Save {len(changed)} chat{'s' if len(changed) > 1 else ''}", folder=history)
        try:
            waiting = run("git", "rev-list", "HEAD", "--not", "--remotes=origin", folder=history)
            if not waiting:
                return "nothing new"
            if not private(run("git", "remote", "get-url", "origin", folder=history)):
                return "The chat repository on GitHub is public, so I didn't send your chats."
            run("git", "push", "-q", "origin", "HEAD:main", folder=history, seconds=120)
            return "sent"
        except (OSError, ValueError, KeyError, subprocess.SubprocessError):
            return "I saved your chats here, but couldn't reach GitHub. I'll try again next time."


def setup():
    history = os.path.join(base(), "history")
    os.makedirs(history, mode=0o700, exist_ok=True)
    if not os.path.isdir(os.path.join(history, ".git")):
        owner = run("gh", "api", "user", "--jq", ".login")
        run("gh", "repo", "create", REPOSITORY, "--private", "--description", "My chats with Joe")
        run("git", "init", "-q", "-b", "main", folder=history)
        run("git", "remote", "add", "origin", f"https://github.com/{owner}/{REPOSITORY}.git", folder=history)
        with open(os.path.join(history, "README.md"), "w", encoding="utf-8") as f:
            f.write(README.format(owner=owner))
    return save()


if __name__ == "__main__":
    print(setup() if sys.argv[1:] == ["setup"] else save())
