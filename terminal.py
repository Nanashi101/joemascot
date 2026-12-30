#!/usr/bin/env python3
"""Talk to Joe from the terminal. The chats are the same ones as in his big window.

  askjoe                      start talking
  askjoe "a question"         one answer, then stop

While talking:
  /web_search <question>      look it up online     /file <path>   add a file
  /wiki or /tavily <question> use this engine once    /engine      switch engine
  /write <text or question>   help with writing     /papers <topic>  find real papers
  /music <name>  /music-play  /music-pause  /music-forward  /music-previous
  /memory                     what Joe knows about you
  /personality on or off      his remarks
  /learned                    what Joe learned from your chats
  /library                    list your books
  /new                        start a new chat      /chats         list the chats
  /open <number>              continue a chat       /quit          stop (or Ctrl+D)
  Ctrl+C stops an answer.
"""
import datetime
import os
import re
try:
    import readline  # noqa: F401  arrow keys and history while typing
except ImportError:
    pass  # Windows does this itself
import sys

from gi.repository import GLib

import web
from assistant import PAUSE, POMODORO, Assistant, Notes, agenda, reminder
from chat import Chats, Talk, read_file, tidy
from desktop import data_file
from library import Library
from memory import COMMAND as MEMORY
from memory import Memory
from music import ask_joe
import personality
import reckon
from reflect import Learned, remembered
from services import Todo

GREY, BOLD, OFF = ("\033[90m", "\033[1m", "\033[0m") if sys.stdout.isatty() else ("", "", "")


def safe(words):
    """Answers can quote websites and files, so leave out codes that would control the terminal."""
    return "".join(c for c in words if c.isprintable() or c in "\n\t")


class Terminal:
    def __init__(self):
        self.brain = Assistant(data_file("ai"), "ai-terminal.sock", borrow="ai.sock")
        self.chats, self.notes = Chats(data_file("chats")), Notes(data_file("notes.md"))
        self.learned = Learned(data_file("learned.md"))
        self.talk = Talk(self.brain, self.chats, lambda: f"Today is {datetime.date.today():%Y-%m-%d}.", lambda q: (self.notes.about(q) + self.learned.about(q))[:8],
                         Library(data_file("library")), self.learned.style,
                         personality.Personality(data_file("personality.md")).remark)
        self.memory = Memory(data_file("memory.md"), self.notes, self.learned)
        self.chat = self.chats.new()

    def command(self, line):
        """What a command or something Joe does himself gives back, or None for the model."""
        name, _, rest = line.partition(" ")
        if name.startswith("/music"):
            return ask_joe(line)
        if MEMORY.match(line):
            return tidy(self.memory.text())
        if name == "/personality":
            return personality.switch({"on": True, "off": False}.get(rest.strip().lower()))
        if name == "/learned":
            return remembered(line, self.notes, self.learned)
        if name == "/new":
            self.reflect()
            self.chat = self.chats.new()
            return "A fresh start."
        if name == "/chats":
            return "\n".join(f"{i}  {c['title']}" for i, c in enumerate(self.chats.all()[:30], 1)) or "No chats yet."
        if name == "/open":
            chats = self.chats.all()
            if not rest.isdecimal() or not 0 < int(rest) <= len(chats):
                return "Which number? See /chats"
            self.reflect()
            self.chat = chats[int(rest) - 1]
            return "\n".join([f"{self.chat['title']}"] + [f"{'You' if m['role'] == 'user' else 'Joe'}: {m['text']}"
                                                       for m in self.chat["messages"][-4:]])
        if name == "/file":
            try:
                found, words = read_file(os.path.expanduser(rest.strip().strip("'\"")), tell=lambda words: print(f"{GREY}{words}{OFF}"))
            except ValueError as problem:
                return str(problem)
            self.chat["files"] = [f for f in self.chat["files"] if f["name"] != found] + [{"name": found, "text": words}]
            return f"Got {found}. Ask me about it."
        if name == "/engine":
            wanted = rest.strip().lower()
            return web.switch(wanted if wanted in ("wikipedia", "tavily") else None)
        if name == "/library":
            return "\n".join(self.talk.library.names() + [f"Add files here: {self.talk.library.folder}"])
        if re.match(r"/(web(_?search)?|wiki(pedia)?|tavily|write?|papers?)$", name):
            return None if rest.strip() else "Add your text or question after it."
        if name.startswith("/"):
            return __doc__.split("While talking:\n")[1].rstrip()
        now = datetime.datetime.now()
        if reminder(line, now) or POMODORO.match(line) or PAUSE.match(line):
            return "I do reminders and the pomodoro on the desktop: click me there."
        try:
            return (remembered(line, self.notes, self.learned) or agenda(line, Todo(data_file("todo.json")).open(), now)
                    or reckon.answer(line, now.date()))
        except OSError:
            return "I couldn't save that. Is the disk full?"

    def reflect(self):
        """Think about the chat you leave. Ctrl+C skips it."""
        loop, chat = GLib.MainLoop(), self.chat

        def done(new):
            self.talk.chats.reflected(chat)
            for line in new:
                print(f"{GREY}I learned: {safe(line)}{OFF}")
            GLib.idle_add(loop.quit)
        if self.learned.reflect(self.brain, chat, done):
            limit = GLib.timeout_add_seconds(12, loop.quit)
            try:
                loop.run()
            except KeyboardInterrupt:
                pass
            GLib.source_remove(limit) if GLib.main_context_default().find_source_by_id(limit) else None
            self.brain.cancel()

    def ask(self, line):
        loop, shown = GLib.MainLoop(), [""]

        def show(words, finished):
            words = safe(words)
            waiting = words.endswith("...") and not finished and len(words) < 40
            if not waiting:
                if words.startswith(shown[0]):
                    print(words[len(shown[0]):], end="", flush=True)
                else:
                    print("\n" + words, end="", flush=True)
                shown[0] = words
            elif sys.stdout.isatty():
                print(f"{GREY}{words}{OFF}", flush=True)
            if finished:
                print()
                loop.quit()

        if not self.talk.ask(self.chat, line, lambda words, finished: GLib.idle_add(lambda: show(words, finished) and False)):
            print("Ask me something.")
            return
        try:
            loop.run()
        except KeyboardInterrupt:
            self.talk.show = lambda *_: None
            self.talk.cancel()
            print(" (stopped)")
        last = self.chat["messages"][-1]
        if last.get("joke"):
            print(f"{GREY}{safe(last['joke'])}{OFF}")
        if last.get("warning"):
            print(f"{BOLD}{safe(last['warning'])}{OFF}")
        if last.get("remark"):
            print(f"{GREY}{last['remark']}{OFF}")
        if last.get("quote"):
            print(f"{GREY}The page itself says: {safe(last['quote'])}{OFF}")
        for number, source in enumerate(last.get("sources", []), 1):
            print(f"{GREY}[{number}] {safe(source['title'])}  {safe(source['url'])}{OFF}")

    def handle(self, line):
        done = self.command(line)
        if done is None:
            self.ask(line)
        else:
            print(safe(done))

    def run(self):
        print(f"{BOLD}Joe{OFF}  {GREY}/help shows the commands, Ctrl+D leaves{OFF}")
        while True:
            try:
                line = input("\nyou> ").strip()
            except KeyboardInterrupt:
                print()
                continue
            except EOFError:
                print()
                return
            if line in ("/quit", "/exit"):
                return
            if line:
                self.handle(line)


def main():
    if sys.argv[1:] in (["-h"], ["--help"]):
        print(__doc__.strip())
        return
    joe = Terminal()
    try:
        joe.handle(" ".join(sys.argv[1:])) if sys.argv[1:] else joe.run()
        joe.reflect()
    finally:
        joe.brain.stop()


if __name__ == "__main__":
    main()
