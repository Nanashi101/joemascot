#!/usr/bin/env python3
"""Tells Joe what Claude Code is doing.

  python3 hook.py install      connect Joe to Claude Code's settings (makes a backup)
  python3 hook.py uninstall    disconnect him again

With no argument it is the hook itself: it reads one event from stdin and updates a
small file per session. It always exits 0, so it can't block Claude. The only thing it
ever prints is your answer, when you click Allow or Deny on Joe.
"""
import contextlib
import sys

if sys.platform != "linux":
    sys.exit("Terminal Joe only works on Linux.")
import fcntl  # noqa: E402
import glob
import json
import os
import re
import shlex
import shutil
import sys
import time

EVENTS = {  # event: matcher
    "SessionStart": None,
    "UserPromptSubmit": None,
    "PreToolUse": "AskUserQuestion|ExitPlanMode",
    "PermissionRequest": None,
    "PostToolUse": None,
    "PostToolUseFailure": None,
    "Stop": None,
    "StopFailure": None,
    "Interrupt": None,
    "SessionEnd": None,
}
MARK = "joemascot-hook"
TERMINAL_ONLY = ("AskUserQuestion", "ExitPlanMode")  # these need more than a yes or no
WAIT = 590  # seconds Joe's buttons stay up; Claude Code stops the hook at 600


def state_dir():
    base = os.environ.get("XDG_RUNTIME_DIR") or os.path.expanduser("~/.cache")
    path = os.path.join(base, "joemascot")
    os.makedirs(path, mode=0o700, exist_ok=True)
    return path


# --- the hook -----------------------------------------------------------------
def describe(tool, given):
    """Everything Claude is asking for, so nothing is approved unseen."""
    if tool == "AskUserQuestion":
        return "Claude has a question"
    if tool == "ExitPlanMode":
        return "the plan is ready to review"
    lines = [str(given.get("command", ""))] if tool == "Bash" else [tool]
    quiet = ("command", "description", "timeout") if tool == "Bash" else ()
    lines += [f"{name}: {value}" for name, value in given.items() if name not in quiet]
    text = "\n".join(lines).strip().replace("\t", "    ")
    # Spell out invisible characters: they could make a command look like another one.
    return "".join(c if c.isprintable() or c == "\n" else ascii(c)[1:-1] for c in text)[:5000]


def update(session, event, now):
    """Apply one Claude Code event to a session's saved state."""
    name = event.get("hook_event_name")
    tool = event.get("tool_name", "")
    given = event.get("tool_input")
    given = given if isinstance(given, dict) else {}
    # A permission request has no id, so match it to its result by agent, tool and command.
    key = [event.get("agent_id") or "", tool, str(given.get("command") or "")[:300]]

    if name == "SessionStart":
        if event.get("source") != "compact":  # compacting happens in the middle of a turn
            session.update(status="idle", asks=[], started=now)
    elif name == "UserPromptSubmit":
        session.update(status="working", since=now, asks=[])
    elif name in ("PermissionRequest", "PreToolUse"):
        answerable = event.get("ask_id", "")
        if answerable or all(ask["key"] != key for ask in session["asks"]):
            session["asks"].append({"key": key, "text": describe(tool, given), "id": answerable, "at": now})
    elif name in ("PostToolUse", "PostToolUseFailure"):
        session["asks"] = [ask for ask in session["asks"] if ask["key"] != key]
        if not event.get("agent_id") and session["status"] != "working":
            session.update(status="working", since=now)
    elif name in ("Stop", "StopFailure"):
        session.update(status="idle", asks=[], ended=now, error=name == "StopFailure")
    elif name == "Interrupt":
        session.update(status="idle", asks=[])


def session_path(event, folder):
    return os.path.join(folder, re.sub(r"[^\w-]", "_", str(event["session_id"])) + ".json")


def read(path):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def write(path, session):
    with open(path + ".tmp", "w") as f:
        json.dump(session, f)
    os.replace(path + ".tmp", path)


@contextlib.contextmanager
def locked(folder):
    """Tools can finish at the same moment, so only one hook writes at a time."""
    with open(os.path.join(folder, "lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def handle(event, folder, pid, now):
    path = session_path(event, folder)
    with locked(folder):
        if event.get("hook_event_name") == "SessionEnd":
            if os.path.exists(path):
                os.remove(path)
            return
        session = {"status": "idle", "started": now, "since": now, "asks": [], "ended": 0, "error": False, **read(path)}
        update(session, event, now)
        session["pid"] = pid
        # You just pressed Enter there, so Joe can see which terminal tab this chat is in.
        # Background news also arrives as a prompt, but starts with a tag.
        if event.get("hook_event_name") in ("SessionStart", "UserPromptSubmit") and not str(event.get("prompt") or "").startswith("<"):
            session["typed"] = now
        project = os.environ.get("CLAUDE_PROJECT_DIR") or event.get("cwd") or ""
        session["project"] = os.path.basename(project.rstrip("/"))
        write(path, session)


# --- usage limits -------------------------------------------------------------
def save_usage(limits, folder):
    """Keep the newest numbers. Claude Code only gives them to the status line."""
    path = os.path.join(folder, "usage")
    with locked(folder):
        usage = read(path)
        for name in ("five_hour", "seven_day"):
            new, old = (limits or {}).get(name), usage.get(name)
            if not new or "used_percentage" not in new or "resets_at" not in new:
                continue
            if old and abs(old["resets_at"] - new["resets_at"]) < 600:
                # Same window: a quiet session may still report an older, lower number.
                new = max(old, new, key=lambda w: w["used_percentage"])
            elif old and old["resets_at"] > new["resets_at"]:
                continue
            usage[name] = {key: new[key] for key in ("used_percentage", "resets_at")}
        write(path, usage)


# --- waiting for Allow or Deny ------------------------------------------------
def joe_running(folder):
    """Joe holds this lock for as long as he runs."""
    try:
        with open(os.path.join(folder, "joe.lock")) as lock:
            fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
        return False
    except FileNotFoundError:
        return False
    except OSError:
        return True


def start_joe():
    """Bring Claude's Joe up. He leaves by himself when the last session ends."""
    import subprocess  # only needed here, and the hook should stay fast
    script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "joe.py")
    nothing = subprocess.DEVNULL
    subprocess.Popen(["/usr/bin/python3", script], stdin=nothing, stdout=nothing, stderr=nothing,
                     cwd=os.path.expanduser("~"), start_new_session=True)


def started(command, pid):
    """Is Claude Code already running this command? Then it was approved in the terminal."""
    plain = str.maketrans("", "", "'\"\\ \n\t")
    # Claude Code runs commands as: zsh -c "... eval 'the command' && pwd -P ..."
    wanted = re.compile("eval" + re.escape(command.translate(plain)) + r"(</dev/null)?&&pwd-P")
    for path in glob.glob(f"/proc/{pid}/task/*/children"):
        try:
            with open(path) as f:
                children = f.read().split()
        except OSError:
            continue
        for child in children:
            try:
                with open(f"/proc/{child}/cmdline", errors="replace") as f:
                    if wanted.search(f.read().replace("\0", "").translate(plain)):
                        return True
            except OSError:
                pass
    return False


def settle(path, folder, ask_id, remove):
    """Take the request away, or leave it for the terminal without buttons."""
    with locked(folder):
        session = read(path)
        if not session:
            return
        if remove:
            session["asks"] = [ask for ask in session["asks"] if ask.get("id") != ask_id]
        for ask in session["asks"]:
            if ask.get("id") == ask_id:
                ask["id"] = ""
        write(path, session)


def wait_for_answer(event, folder, pid, seconds=WAIT):
    """"allow" or "deny" from Joe, or None if it was answered elsewhere or not at all.

    The terminal shows its own prompt meanwhile, and whichever answers first wins."""
    path, ask_id = session_path(event, folder), event["ask_id"]
    answer = os.path.join(folder, ask_id + ".answer")
    given = event.get("tool_input") or {}
    command = str(given.get("command") or "") if event.get("tool_name") == "Bash" else ""
    end = time.monotonic() + seconds
    while time.monotonic() < end and joe_running(folder) and os.path.exists(f"/proc/{pid}"):
        if os.path.exists(answer):
            with open(answer) as f:
                decision = f.read()
            os.remove(answer)
            settle(path, folder, ask_id, remove=True)
            return decision if decision in ("allow", "deny") else None
        if all(ask.get("id") != ask_id for ask in read(path).get("asks", [])):
            return None
        if command and started(command, pid):
            settle(path, folder, ask_id, remove=True)
            return None
        time.sleep(0.15)
    settle(path, folder, ask_id, remove=False)
    return None


def reply(decision):
    chosen = {"behavior": decision}
    if decision == "deny":
        chosen["message"] = "The user denied this. Ask before trying it another way."
    return json.dumps({"hookSpecificOutput": {"hookEventName": "PermissionRequest", "decision": chosen}})


# --- install and uninstall ----------------------------------------------------
def settings_path():
    folder = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")
    return os.path.realpath(os.path.join(folder, "settings.json"))


def command():
    script = shlex.quote(os.path.abspath(__file__))
    # If this folder is moved or deleted, the hook quietly does nothing.
    return f"[ -f {script} ] || exit 0; exec /usr/bin/python3 -I -S {script} # {MARK}"


def status_line_parts():
    """What goes around the user's own status line command, which still gets the same input."""
    script = shlex.quote(os.path.abspath(__file__))
    before = (f"joe=$(cat); [ -f {script} ] && printf '%s' \"$joe\" | "
              f"/usr/bin/python3 -I -S {script} usage >/dev/null 2>&1; printf '%s' \"$joe\" | {{\n")
    return before, f"\n}} # {MARK}"


def unwrap(command):
    if command.startswith("joe=$(cat); ") and command.endswith(f"\n}} # {MARK}"):
        return command.split("\n", 1)[1].rsplit("\n", 1)[0]
    return command


def without_joe(hooks):
    """The same hooks with only Joe's taken out."""
    kept = {}
    for event, groups in hooks.items():
        left = []
        for group in groups:
            others = [h for h in group.get("hooks", []) if MARK not in str(h.get("command", ""))]
            if len(others) == len(group.get("hooks", [])):
                left.append(group)
            elif others:
                left.append({**group, "hooks": others})
        if left or not groups:
            kept[event] = left
    return kept


def change_settings(add):
    path = settings_path()
    settings, backup = {}, None
    if os.path.exists(path):
        with open(path) as f:
            settings = json.load(f)  # a broken file stops here, untouched
    before = json.dumps(settings)
    hooks = without_joe(settings.get("hooks", {}))
    if add:
        for event, matcher in EVENTS.items():
            group = {"matcher": matcher} if matcher else {}
            group["hooks"] = [{"type": "command", "command": command(),
                               "timeout": 600 if event == "PermissionRequest" else 5}]
            hooks.setdefault(event, []).append(group)
    line = settings.get("statusLine")
    if isinstance(line, dict) and line.get("command"):
        own = unwrap(line["command"])
        before_it, after_it = status_line_parts()
        line["command"] = before_it + own + after_it if add else own
    if hooks:
        settings["hooks"] = hooks
    else:
        settings.pop("hooks", None)
    if json.dumps(settings) == before:
        return path, None
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path):
        backup = f"{path}.joemascot-{time.strftime('%Y%m%d-%H%M%S')}"
        shutil.copy2(path, backup)
    temporary = path + ".joemascot-tmp"
    with open(temporary, "w") as f:
        json.dump(settings, f, indent=2, ensure_ascii=False)
        f.write("\n")
    if backup:
        shutil.copymode(path, temporary)
    os.replace(temporary, path)
    return path, backup


def main():
    if sys.argv[1:] == ["usage"]:
        save_usage(json.load(sys.stdin).get("rate_limits"), state_dir())
        return
    if len(sys.argv) > 1:
        if sys.argv[1:] not in (["install"], ["uninstall"]):
            sys.exit(__doc__)
        path, backup = change_settings(add=sys.argv[1] == "install")
        print(f"{'Joe connected in' if sys.argv[1] == 'install' else 'Joe removed from'} {path}")
        print(f"Backup: {backup}" if backup else "Nothing to back up or change.")
        return
    try:
        event, folder, pid = json.load(sys.stdin), state_dir(), os.getppid()
        event["ask_id"] = ""
        if (event.get("hook_event_name") == "PermissionRequest" and event.get("tool_name") not in TERMINAL_ONLY
                and joe_running(folder)):
            event["ask_id"] = os.urandom(8).hex()
        handle(event, folder, pid, time.time())
        if (event.get("hook_event_name") == "SessionStart" and event.get("source") != "compact"
                and os.environ.get("DISPLAY") and not joe_running(folder)):
            start_joe()
        decision = wait_for_answer(event, folder, pid) if event["ask_id"] else None
        if decision:
            print(reply(decision))
    except Exception:
        pass  # Joe missing an event is better than Claude Code being interrupted


if __name__ == "__main__":
    main()
