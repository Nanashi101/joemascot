#!/usr/bin/env python3
"""Claude's Joe: shows what Claude Code is doing, and leaves when Claude Code does.

He is only visible while you are in the terminal tab that Claude Code runs in.

  python3 hook.py install         connect him to Claude Code, which then starts him
  python3 joe.py --demo           cycle through the states without Claude Code
  python3 joe.py --state ask      hold one state (idle, working, ask, done, sleep)
"""
import argparse
import glob
import os
import time

from cat import NAME, STATES, Cat, Gio, GLib, only_one, run
from focus import Focus, in_terminal
from hook import TERMINAL_ONLY, read, state_dir

DEMO = [("idle", 5), ("working", 6), ("ask", 6), ("done", 3), ("sleep", 8)]
DONE_FOR, ERROR_FOR = 4, 10  # how long the news stays up
LOOK_EVERY = 250  # milliseconds between looks at which window is in front
JUST_NOW = 3  # seconds after Enter in which you are surely still in that tab
LEAVE_AFTER = 3  # seconds without any session; /clear ends one and starts another
DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def read_sessions(folder):
    """Every Claude Code session that is still running in an open terminal."""
    sessions = [{**read(path), "file": path} for path in glob.glob(os.path.join(folder, "*.json"))]
    return [s for s in sessions if "pid" in s and in_terminal(s["pid"])]


class Places:
    """Which terminal tab each session is in: the one in front when you press Enter there."""

    def __init__(self, focus):
        self.focus, self.tabs, self.seen = focus, {}, {}

    def visible(self, sessions, now):
        """Are you looking at one of the sessions? Also yes when the terminal can't tell."""
        yes = False
        for session in sessions:
            front, name, typed = self.focus.front(session["pid"]), session["file"], session.get("typed", 0)
            if front and typed != self.seen.get(name) and now - typed < JUST_NOW:
                self.tabs[name] = front
            self.seen[name] = typed
            yes = yes or front is None or bool(front) and self.tabs.get(name, front) == front
        return yes


def usage_text(now):
    """The 5-hour and weekly limits, one per line."""
    usage, lines = read(os.path.join(state_dir(), "usage")), []
    for key, name in (("five_hour", "5 hours"), ("seven_day", "week   ")):
        window = usage.get(key)
        if window and window["resets_at"] > now:
            at = time.localtime(window["resets_at"])
            day = "" if window["resets_at"] - now < 86400 else DAYS[at.tm_wday] + " "
            lines.append(f"{name} {window['used_percentage']:3.0f}%  resets {day}{at.tm_hour:02}:{at.tm_min:02}")
    return "\n".join(lines) or "Usage shows after Claude's next reply"


def clock(seconds):
    minutes, seconds = divmod(max(0, int(seconds)), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02}:{seconds:02}" if hours else f"{minutes}:{seconds:02}"


def chat_time(sessions, now):
    """How long each chat has been open, the oldest first."""
    chats = sorted((s.get("started", s["since"]), s["project"]) for s in sessions)
    if len(chats) == 1:
        return f"chat open for {clock(now - chats[0][0])}"
    return "\n".join(f"chat in {project} open for {clock(now - start)}" for start, project in chats)


def summary(sessions, now):
    """What Joe should show for all sessions: state, text, project, start, request id."""
    def show(state, session, text, ask_id=""):
        return state, text, session["project"], session["since"], ask_id

    def where(session):
        return f" in {session['project']}" if len(sessions) > 1 else ""

    asks = [(ask["at"], i, ask) for i, session in enumerate(sessions) for ask in session["asks"]]
    if asks:
        _, i, ask = min(asks, key=lambda a: a[:2])  # the one that has waited longest
        if ask["key"][1] in TERMINAL_ONLY:
            text = f"{NAME}, {ask['text']}{where(sessions[i])}"
        else:
            text = f"{NAME}, Claude{where(sessions[i])} asks:\n{ask['text']}"
        return show("ask", sessions[i], text, ask["id"])
    for session in sorted(sessions, key=lambda s: -s["ended"]):
        if session["status"] == "idle" and now - session["ended"] < (ERROR_FOR if session["error"] else DONE_FOR):
            if session["error"]:
                return show("ask", session, f"{NAME}, Claude{where(session)} stopped on an error")
            return show("done", session, f"Done{where(session)}, {NAME}!")
    for session in sorted(sessions, key=lambda s: -s["since"]):
        if session["status"] == "working":
            return show("working", session, "")
    return "idle", "", "", now, ""


class Joe(Cat):
    def __init__(self, hold=None, demo=False):
        self.message, self.ask_id, self.project = "", "", os.path.basename(os.getcwd())
        self.hold, self.demo, self.step = hold, demo, 0
        self.sessions = []
        super().__init__()
        self.set_title("joemascot")
        if demo or hold:
            self.sleepy = False
            self.set_state(hold or "idle")
        if demo:
            self.demo_timer = GLib.timeout_add_seconds(DEMO[0][1], self.next_demo)
        elif not hold:
            self.watch()

    # --- Claude Code ----------------------------------------------------------
    def watch(self):
        self.shown = None
        self.last_seen = time.monotonic() + 7  # a little patience at the start
        self.monitor = Gio.File.new_for_path(state_dir()).monitor_directory(Gio.FileMonitorFlags.WATCH_MOVES)
        self.monitor.set_rate_limit(100)
        self.monitor.connect("changed", lambda *_: self.sync())
        # The file monitor brings the news; this notices time passing and closed terminals.
        GLib.timeout_add_seconds(1, self.sync)
        self.places = Places(Focus())
        self.hide()
        self.sync()
        self.look_around()
        GLib.timeout_add(LOOK_EVERY, self.look_around)

    def look_around(self):
        """Be there in Claude's terminal tab, and out of the way everywhere else."""
        here = self.places.visible(self.sessions, time.time())
        if here and not self.get_visible():
            self.asked_at = time.monotonic()  # no accidental click on a button that just appeared
            self.show()
            self.place(self.joe_x, self.joe_y)
        elif not here and self.get_visible() and not self.drag:
            self.hover = None
            self.hide()
            self.update_panel()
        return True

    def sync(self):
        sessions = self.sessions = read_sessions(state_dir())
        if sessions:
            self.last_seen = max(self.last_seen, time.monotonic())
        elif time.monotonic() - self.last_seen > LEAVE_AFTER:
            self.destroy()
            return False
        shown = summary(sessions, time.time())
        news = shown[:3] + shown[4:]  # the start time alone is not news
        if news != self.shown:
            self.shown = news
            state, self.message, self.project, since, self.ask_id = shown
            self.asked_at = time.monotonic()
            self.set_state(state, since)
        elif self.hover == "joe":
            self.update_panel()  # keeps the chat time moving
        return True

    def content(self):
        if self.demo or self.hold:
            return {"ask": (f"{NAME}, Claude asks:\nnpm install", ("Deny", "Allow")),
                    "done": (f"Done, {NAME}!", ())}.get(self.state, ("", ()))
        now = time.time()
        if self.state in ("ask", "done"):
            return self.message, ("Deny", "Allow") if self.ask_id else ()
        if self.hover == "joe" and self.state == "working":
            return (f"{NAME}, working on {self.project}  {clock(now - self.since)}\n"
                    f"{chat_time(self.sessions, now)}\n{usage_text(now)}"), ()
        if self.hover == "joe" and self.state == "idle":
            return f"{NAME}, {chat_time(self.sessions, now)}\n{usage_text(now)}", ()
        return "", ()

    def clicked(self, target):
        if target in ("Deny", "Allow") and self.ask_id:
            self.answer(target.lower())
        if self.demo:
            GLib.source_remove(self.demo_timer)
            self.next_demo()

    def answer(self, decision):
        """Hand the decision to the hook that is waiting for it."""
        path = os.path.join(state_dir(), self.ask_id + ".answer")
        with open(path + ".tmp", "w") as f:
            f.write(decision)
        os.replace(path + ".tmp", path)
        self.ask_id = ""
        self.update_panel()

    def next_demo(self):
        self.step = (self.step + 1) % len(DEMO)
        state, seconds = DEMO[self.step]
        self.set_state(state)
        self.demo_timer = GLib.timeout_add_seconds(seconds, self.next_demo)
        return False


def main():
    parser = argparse.ArgumentParser(description="Claude's Joe.")
    parser.add_argument("--demo", action="store_true", help="cycle through the states without Claude Code")
    parser.add_argument("--state", choices=STATES, help="hold one state")
    args = parser.parse_args()
    lock = None if args.demo or args.state else only_one(os.path.join(state_dir(), "joe.lock"))
    run(Joe(args.state, args.demo))
    del lock


if __name__ == "__main__":
    main()
