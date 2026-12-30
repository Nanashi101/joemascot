#!/usr/bin/env python3
"""Desktop Joe: always around. Click him for the weather, music, a pomodoro, a calendar, your to-do list
and to ask him things.

  python3 desktop.py
"""
import datetime
import os
import subprocess
import sys
import time

from cat import HEIGHT, JOE_WIDTH, MARGIN, NAME, Cat, Gdk, Gio, GLib, Gtk, only_one, run
from assistant import PAUSE, POMODORO, REWRITE, Assistant, Notes, agenda, reminder
from chat import PAPERS, WEB, WRITE, Chats, Talk, tidy
import autosave
from avatars import Guest
from care import Care
from exam import Exam
import history
from language import NO_DARIJA, language
from library import Library
from memory import COMMAND as MEMORY
from memory import Memory
from music import Music
import personality
import reckon
from me import ME
from meeting import Meeting
from people import GLOBAL, People
from reflect import Learned, remembered
from services import CITY, FOCUS, Pomodoro, Todo, get_weather, in_background
import sounds
from system import LINUX, QUIETLY, state_dir
import update
from visit import Friends
from visitor import Visitor
from widget import DAYS, MONTHS, Widget, greeting
from window import Platform

WEATHER_EVERY = 15 * 60
RETRY_EVERY = 2 * 60
SAVE_CODE_EVERY = 10 * 60
NUDGE_EVERY = 2 * 60 * 60  # how often to mention things without a time
VISITS_EVERY = 60
NEWS_EVERY = 24 * 60 * 60
SPEAK_FOR = 9
WORTH_SAYING = ("sun", "rain", "snow", "storm")


def data_file(name):
    base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return os.path.join(base, "joemascot", name)


class DesktopJoe(Cat):
    place_name = "desktop-place.json"

    def __init__(self):
        self.todo = Todo(data_file("todo.json"))
        self.pomo = Pomodoro(data_file("pomodoro.json"))
        self.brain, self.notes = Assistant(data_file("ai")), Notes(data_file("notes.md"))
        self.learned = Learned(data_file("learned.md"))
        self.brain.style = self.learned.style
        self.character = personality.Personality(data_file("personality.md"))
        self.talk = Talk(self.brain, Chats(data_file("chats")), self.facts, self.known, Library(data_file("library")),
                         self.learned.style, self.character.remark)
        self.memory = Memory(data_file("memory.md"), self.notes, self.learned)
        self.music, self.small_talk = Music(), []
        self.sounds, self.care = sounds.Sounds(), Care(data_file("care.json"))
        self.exam, self.friends = Exam(data_file("exam.json")), Friends(data_file("friends.json"))
        self.guests, self.visitor, self.again = [], None, False
        self.people, self.meeting, self.called = People(data_file("people.json"), GLib.idle_add, self.people_changed), None, {}
        self.pomo.on_quit = lambda: self.care.count("quit", time.time())
        self.todo.on_done = lambda: self.care.count("done", time.time())
        self.platform = None
        self.popup = None
        self.reminder, self.lines, self.line, self.line_until = None, [], "", 0
        self.weather, self.greeted = None, False
        self.nudge_at = time.time() + NUDGE_EVERY
        super().__init__()
        self.set_title("desktop joe")
        self.connect("destroy", lambda *_: (self.pomo.save(time.time()), self.brain.stop(), self.music.stop(), self.sounds.stop(), self.people.stop(), self.quitting()))
        self.popup = Widget(self.todo, self.pomo, self.animate, self.closed, self.ask, self.go_big)
        GLib.timeout_add_seconds(1, self.tick)
        self.code_problem = ""
        GLib.timeout_add_seconds(SAVE_CODE_EVERY, self.keep_code)
        GLib.timeout_add_seconds(VISITS_EVERY, self.look_outside)
        GLib.timeout_add_seconds(NEWS_EVERY, self.look_for_news)
        GLib.timeout_add_seconds(90, lambda: self.look_for_news() and False)
        GLib.timeout_add_seconds(5 * 60, self.feel)
        GLib.timeout_add_seconds(3, self.people.tick)
        self.people.start()
        self.update_weather()

    # --- weather --------------------------------------------------------------
    def update_weather(self):
        in_background(get_weather, self.on_weather)
        return False

    def on_weather(self, weather):
        GLib.timeout_add_seconds(WEATHER_EVERY if weather else RETRY_EVERY, self.update_weather)
        before, news = self.weather, ""
        if weather:
            self.weather = self.popup.weather = weather
            self.popup.show_weather()
            news = f"{weather['words']} in {CITY}, {weather['now']}°"
        if not self.greeted:
            self.greeted = True
            hello = greeting(datetime.datetime.now().hour)
            self.say(f"{hello}!\n{news[0].upper()}{news[1:]}" if news else f"{hello}!")
            self.feel(back=True)
            self.nudge()
        elif weather and weather["kind"] in WORTH_SAYING and (not before or before["kind"] != weather["kind"]):
            self.say(f"{NAME}, {news}")

    # --- talking --------------------------------------------------------------
    def say(self, line):
        self.lines.append(line)
        self.tick()

    def nudge(self):
        self.nudge_at = time.time() + NUDGE_EVERY
        loose = [i["text"] for i in self.todo.open() if i["at"] is None]
        if loose:
            more = f" and {len(loose) - 3} more" if len(loose) > 3 else ""
            self.say(f"{NAME}, still to do: {', '.join(loose[:3])}{more}")
        again = self.exam.due(datetime.date.today())
        if again:
            self.say(f"{again} exam question{'s' if again > 1 else ''} to repeat before you forget. Write /exam")

    def tick(self):
        """Once a second: the pomodoro, reminders, then whatever else Joe has to say."""
        now, before = time.time(), (self.reminder and id(self.reminder), self.line)
        phase_change = self.pomo.tick(now)
        if phase_change and self.pomo.phase == "rest":  # a round is finished
            self.care.earn()
            phase_change += " You earned me a fish."
        if phase_change and not self.popup.is_open:  # the open window shows it itself
            self.say(phase_change)
        due = self.todo.due(now)
        self.reminder = due[0] if due else None
        if now >= self.nudge_at:
            self.nudge_at = now + NUDGE_EVERY
            self.nudge()
        busy = self.reminder or self.popup.is_open or self.visitor
        if self.line and now >= self.line_until:
            self.line = ""
        if not self.line and self.lines and not busy:
            self.line, self.line_until = self.lines.pop(0), 0
            self.line_until = now + max(SPEAK_FOR, len(self.line) / 14)
        if (self.reminder and id(self.reminder), self.line) != before:
            self.asked_at = time.monotonic()
            if self.reminder:
                self.set_state("ask")
            elif self.state == "ask" or self.line:
                self.set_state("idle")  # also wakes him up to talk
            self.update_panel()
        return True

    def content(self):
        if not self.popup or self.popup.is_open:
            return "", ()
        if self.reminder:
            return f"{NAME}, don't forget: {self.reminder['text']}", ("Later", "Done")
        return self.line, ()

    def doze(self):
        if self.popup.is_open or self.line:
            return True  # not now, ask again in a minute
        if not 5 <= datetime.datetime.now().hour < 23:
            self.noise("yawn")
        return super().doze()

    # --- looking after him ----------------------------------------------------
    def noise(self, name):
        if not self.music.playing:
            self.sounds.play(name)

    def feel(self, back=False):
        """Is he offended, and is it time for the weekly report?"""
        now = time.time()
        if back or now - self.care.seen > 24 * 3600:
            sulk = self.care.arrive(now) if back else self.care.lonely(now)
            if sulk:
                self.say(sulk)
        self.sulky = self.care.sulking
        monday = self.care.due(now)
        if monday:
            self.say(self.care.report(monday, self.pomo.days, not personality.spoken()))
            self.care.reported = str(monday)
            self.care.save()
        return True

    def petted(self):
        self.noise("purr")
        said = self.care.pet(time.time())
        self.care.seen, self.sulky = time.time(), False
        if said:
            self.say(said)

    def woken(self):
        self.noise("grumble")

    def feed(self):
        ate, said = self.care.feed(time.time())
        self.sulky = self.care.sulking
        if ate:
            if self.state == "sleep":
                self.set_state("idle")
            self.eat()
        self.noise("munch" if ate else "hiss")
        return said

    def switch_sounds(self):
        try:
            said = sounds.switch()
        except OSError:
            return "I couldn't save that. Is the disk full?"
        self.noise("grumble")
        return said

    def menu_items(self):
        return [(f"Give him a fish ({self.care.fish})", lambda: self.say(self.feed())),
                (f"Turn his sounds {'off' if sounds.allowed() else 'on'}", lambda: self.say(self.switch_sounds())),
                ("People", self.meet_people), ("Update Joe", self.update)] + super().menu_items()

    # --- updating -------------------------------------------------------------
    def look_for_news(self):
        def done(waiting):
            if waiting and not autosave.wanted():
                self.say(f"{NAME}, there is a newer me. Right-click me and choose Update Joe.")
        in_background(update.news, done)
        return True

    def update(self):
        def done(result):
            if result == "new":
                self.again = True
                self.destroy()
            else:
                self.say(result or "I couldn't update.")
        in_background(update.update, done)
        return "Looking for a newer me..."

    # --- visits ---------------------------------------------------------------
    def look_outside(self):
        if self.friends.on:
            def done(found):
                if found and self.friends.on:
                    self.guests += self.friends.receive(found, time.time())
                    self.welcome()
            in_background(self.friends.fetch, done)
        return True

    def welcome(self):
        """One visitor at a time, and not while you are busy with a reminder."""
        if self.guests and not self.visitor:
            letter = self.guests.pop(0)

            def left():
                self.visitor = None
                GLib.timeout_add(800, lambda: self.welcome() and False)
            self.noise("knock")
            self.visitor = (Guest(self, letter["avatar"], letter["from"], letter["text"], left) if "avatar" in letter
                            else Visitor(self, letter["from"], letter["text"], left))

    # --- other people ---------------------------------------------------------
    def meet_people(self, at=None):
        when = Gtk.get_current_event_time()
        if not self.meeting:
            self.meeting = Meeting(self.people)
        self.meeting.open_up(when, at)

    def people_changed(self, what):
        if self.meeting:
            self.meeting.changed(what)
        friend, now = self.people.friends.get(what), time.time()
        if not friend or not friend["new"] or self.meeting and self.meeting.watching(what):
            return
        if now - self.called.get(what, 0) < 120:
            return  # he came over a moment ago
        self.called[what] = now
        if friend["state"] == "asks":
            self.say(f"{NAME}, {friend['name']} wants to talk to you. Write /people")
        else:
            text = friend["messages"][-1]["text"].replace("\n", " ")
            self.guests.append({"from": friend["name"], "avatar": friend["avatar"], "text": text[:90] + ("..." if len(text) > 90 else "")})
            self.welcome()

    def go_visit(self, visit):
        name, text = visit

        def done(sent):
            self.say(f"I'm back. {name} has your message, or gets it within 12 hours." if sent
                     else f"I couldn't get to {name}. Are you online?")
        in_background(lambda: self.friends.send(name, text), done)

    # --- being asked things ---------------------------------------------------
    def ask(self, question):
        """From the widget. No question means: stop talking."""
        if not question:
            self.talk.cancel() if self.talk.chat else self.brain.cancel()
            return
        self.care.seen = time.time()
        if WEB.match(question) or WRITE.match(question) or PAPERS.match(question):
            chat = {**self.talk.chats.new(), "temporary": True}

            def show(words, finished):
                last = chat["messages"][-1] if finished else {}
                sources, quote = last.get("sources", []), last.get("quote")
                self.popup.speaking = self.talk.speaking
                self.answer("\n".join([words] + ([last["warning"]] if last.get("warning") else []) + ([f"\nThe page itself says: {quote}\n"] if quote else []) + [f"[{i}] {s['url']}" for i, s in enumerate(sources, 1)]), finished)
            if not self.talk.ask(chat, question, show):
                self.popup.show_answer("Add your question after it, like: /web_search tallest tower" if not self.talk.busy()
                                       else "I'm still answering something else.", True)
            return
        done = (personality.helping(question) if personality.CRISIS.search(question) else self.obey(question)
                or (NO_DARIJA if language(question) == "Darija" else None))
        if done:
            self.popup.show_answer(done, True)
        else:
            self.popup.show_answer("Hmm, let me think..." if self.brain.loaded() else "Waking up my brain...", False)
            
            def show(words, finished):
                good = finished and self.brain.history[-1:] == [(question, words)]
                joke = self.character.remark(question) if good and not REWRITE.match(question) else ""
                self.popup.speaking = True
                self.answer(words + (f"\n\n{joke}" if joke else ""), finished)
            def show_sum(words, finished, good):
                slip = reckon.warning(words) if finished and good else ""
                if finished and good:
                    self.brain.history.append((question, words))  # for "and with 30%?"
                self.popup.speaking = True
                self.answer(words + (f"\n\n{slip}" if slip else ""), finished)
            if reckon.in_words(question) and not REWRITE.match(question):
                self.brain.run(reckon.messages(question), show_sum, 200, heat=0)
            else:
                self.brain.ask(question, self.facts(), show, self.known(question))
            self.small_talk.append({"role": "user", "text": question})

    def go_big(self):
        if not self.platform:
            self.platform = Platform(self.talk, self.obey)
            self.platform.on_answer = self.answered
            self.platform.on_leave = self.reflect
            self.platform.on_close = self.keep_chats
            self.platform.on_people = self.meet_people
        when = Gtk.get_current_event_time()
        window = self.get_window()
        if not when and hasattr(window, "get_xid"):  # opened from the app menu, not by a click on Joe
            from gi.repository import GdkX11
            when = GdkX11.x11_get_server_time(window)
        self.platform.open_up(when)

    def keep_chats(self):
        """Send the chats to your private repository, if you set one up."""
        def done(result):
            if result not in ("sent", "nothing new", "off"):
                self.say(f"{NAME}, {result}" if result else f"{NAME}, I couldn't save a copy of your chats.")
        in_background(history.save, done)

    def keep_code(self):
        """Send his own code to GitHub when it has changed. Each problem is mentioned once."""
        def done(result):
            trouble = "" if result in ("sent", "nothing new", "later", "off", None) else result
            if trouble and trouble != self.code_problem:
                self.say(f"{NAME}, {trouble}")
            if result != "later":
                self.code_problem = trouble
        in_background(autosave.save, done)
        return True

    def quitting(self):
        if self.platform and self.platform.get_visible():  # it must outlive him
            nothing = subprocess.DEVNULL
            subprocess.Popen([sys.executable, history.__file__], stdin=nothing, stdout=nothing, stderr=nothing, start_new_session=True, **QUIETLY)

    def known(self, question):
        """What you told him, then what he learned himself."""
        return (self.notes.about(question) + self.learned.about(question))[:8]

    def closed(self):
        self.update_panel()
        if self.small_talk and self.reflect({"id": "small", "messages": self.small_talk}):
            self.small_talk = []

    def reflect(self, chat):
        def done(new):
            if chat["id"] != "small":
                self.talk.chats.reflected(chat)
            if new:
                self.say(f"{NAME}, I learned something:\n" + "\n".join("- " + line for line in new[:4]))
            self.memory.refresh(self.brain)
        return self.learned.reflect(self.brain, chat, done) or self.memory.refresh(self.brain) and False

    def answered(self):
        self.care.count("asked", time.time())
        if not self.platform.is_active() and not self.popup.is_open:
            self.say(f"{NAME}, I have your answer in the big window.")

    def answer(self, words, finished):
        self.popup.show_answer(words, finished)
        if finished:
            self.care.count("asked", time.time())
        if finished and not self.popup.is_open:
            self.say(f"{NAME}, I have your answer. Click me!")

    def obey(self, line):
        """Do what was asked if it is a reminder, a note or about the pomodoro, and say so. None if it isn't."""
        now = datetime.datetime.now()
        if personality.CRISIS.search(line):
            return None  # that goes before everything else
        try:
            done = self.extras(line, now.timestamp())
        except OSError:
            done = "I couldn't save that. Is the disk full?"
        if done:
            return done
        wanted = reminder(line, now)
        if wanted:
            text, when = wanted
            self.todo.put(text, when)
            self.popup.changed()
            if not when:
                return f"\"{text}\" is on your list."
            days = (when.date() - now.date()).days
            day = {0: "today", 1: "tomorrow"}.get(days, f"on {when:%d/%m}")
            return f"I'll remind you {day} at {when:%H:%M}: {text}"
        try:
            noted = self.music.command(line) or self.about_joe(line) or remembered(line, self.notes, self.learned)
        except OSError:
            noted = "I couldn't save that. Is the disk full?"
        if noted:
            return noted
        if line.startswith("/"):
            return f"I don't know {line.split()[0]}. I know /music, /memory, /personality, /learned, /web_search, /wiki, /tavily, /write, /papers, /exam, /week, /fish, /sounds, /friends, /visit, /people, /global and /update."
        listed = agenda(line, self.todo.open(), now)
        if listed:
            return listed
        start, at = POMODORO.match(line.strip().rstrip(".!")), now.timestamp()
        if start:
            minutes = int(start[1] or 0)
            if minutes and minutes not in FOCUS:
                return f"I can do {', '.join(map(str, FOCUS[:-1]))} or {FOCUS[-1]} minutes."
            if self.pomo.running() or (minutes and self.pomo.started(at)):
                return "A round is already under way. Finish it, or give up first. I'm watching."
            if minutes:
                self.pomo.choose(at, focus=minutes)
            self.pomo.toggle(at)
            self.popup.show_pomodoro()
            return f"{self.pomo.remaining(at) // 60} minutes on the clock. {self.pomo.line}"
        if PAUSE.match(line.strip().rstrip(".!")):
            if not self.pomo.running():
                return "Nothing is running."
            self.pomo.toggle(at)
            self.popup.show_pomodoro()
            return "Paused. Don't be long."
        return reckon.answer(line, now.date())

    def extras(self, line, now):
        """Exams, fish, the weekly report, sounds, visits and updates."""
        big = self.platform and self.platform.get_visible() and not self.popup.is_open
        said = self.exam.turn(line, self.platform.chat["files"] if big else [], now)
        if said:
            return said
        command = line.strip().lower()
        if command == "/fish":
            return self.feed()
        if command == "/week":
            monday = datetime.date.today() - datetime.timedelta(days=datetime.date.today().weekday())
            return self.care.report(monday, self.pomo.days, not personality.spoken())
        if command in ("/people", "/global"):
            self.meet_people(GLOBAL if command == "/global" else None)
            return "Be nice. Or don't, I'm not your mother."
        if command.startswith("/global "):
            if not self.people.joined():
                self.meet_people(GLOBAL)
                return "Choose a name first."
            return "Said." if self.people.say(line.strip()[8:]) else "Say what?"
        if command == "/leave":
            if not self.people.joined():
                return "You never joined."
            return "Open /people, press your own name, and choose Leave for good."
        if command == "/update":
            return self.update()
        if command.split()[:1] == ["/sounds"]:
            return sounds.switch({"on": True, "off": False}.get(command.split()[1])) if command.split()[1:] else self.switch_sounds()
        friends = self.friends.command(line)
        if friends:
            if friends[1]:
                self.go_visit(friends[1])
            elif command == "/friends":
                self.look_outside()
            return friends[0]
        return None

    def about_joe(self, line):
        """/memory and /personality."""
        asked = MEMORY.match(line)
        if asked:
            writing = self.memory.refresh(self.brain)
            return tidy(self.memory.text()) + ("\n\nI'm writing a new summary. Look again in a moment." if writing else "")
        if line.lower().startswith("/personality"):
            wanted = line.split()[1:2]
            return personality.switch({"on": True, "off": False}.get(wanted[0].lower()) if wanted else None)
        return None

    def facts(self):
        def spell(t):  # always in English, whatever the language of the computer
            return f"{DAYS[t.weekday()]} {t.day} {MONTHS[t.month - 1]} {t.year}, {t:%H:%M}"

        now, w = datetime.datetime.now(), self.weather
        lines = [f"Now: {spell(now)}. {NAME} lives in {CITY}{', Morocco' if ME['country'] == 'MA' else ''}."]
        if w:
            lines.append(f"Weather there: {w['words']}, {w['now']}°C, today {w['low']} to {w['high']}°C.")
        todo = [i["text"] + (f" ({spell(datetime.datetime.fromtimestamp(i['at']))})" if i["at"] else "")
                for i in self.todo.open()[:8]]
        lines.append(f"{NAME}'s to-do list: {'; '.join(todo) or 'empty'}.")
        return "\n".join(lines)

    # --- clicks ---------------------------------------------------------------
    def joe_box(self):
        return self.joe_x, self.joe_y, JOE_WIDTH + 2 * MARGIN, HEIGHT

    def clicked(self, target):
        self.care.seen = time.time()
        if target == "joe":
            if self.sulky:
                self.noise("hiss")
            self.popup.toggle(self.joe_box(), self.workarea(self.joe_x, self.joe_y), self.pressed_at)
            self.update_panel()
        elif target == "bubble" and not self.reminder:
            self.line = ""  # read it, and it was in the way
            self.update_panel()
        elif self.reminder and target == "Done":
            self.todo.toggle(self.reminder)
            self.tick()
        elif self.reminder and target == "Later":
            self.todo.later(self.reminder, time.time())
            self.tick()

    def place(self, x, y):
        super().place(x, y)
        if self.popup and self.popup.is_open:
            self.popup.place(self.joe_box(), self.workarea(self.joe_x, self.joe_y))


BUS, BUS_PATH = "org.joemascot.Desktop", "/org/joemascot/Desktop"
BUS_XML = f"<node><interface name='{BUS}'><method name='Open'/></interface></node>"


def listen(joe):
    """Clicking Joe's icon while he runs opens the big window."""
    if not LINUX:
        request = os.path.join(state_dir(), "open")

        def look():
            if os.path.exists(request):
                os.remove(request)
                joe.go_big()
            return True
        GLib.timeout_add(500, look)
        return

    def on_call(_bus, _sender, _path, _interface, _method, _given, reply):
        reply.return_value(None)
        joe.go_big()

    def on_bus(bus, _name):
        bus.register_object(BUS_PATH, Gio.DBusNodeInfo.new_for_xml(BUS_XML).interfaces[0], on_call, None, None)
    Gio.bus_own_name(Gio.BusType.SESSION, BUS, Gio.BusNameOwnerFlags.NONE, on_bus, None, None)


def already_there():
    """Ask the Joe who is running to open up. False if there is none."""
    if not LINUX:
        try:
            only_one(os.path.join(state_dir(), "desktop.lock")).close()
            return False
        except SystemExit:
            open(os.path.join(state_dir(), "open"), "w").close()
            return True
    try:
        Gio.bus_get_sync(Gio.BusType.SESSION).call_sync(BUS, BUS_PATH, BUS, "Open", None, None,
                                                        Gio.DBusCallFlags.NO_AUTO_START, 3000, None)
        return True
    except GLib.Error:
        return False


def main():
    GLib.set_prgname("joemascot")
    Gdk.set_program_class("Joemascot")  # the dock finds the icon with this
    Gtk.Window.set_default_icon_name("joemascot")
    again = os.environ.pop("JOE_AGAIN", None)  # an update: the old Joe is still leaving
    if again:
        time.sleep(1.5)
    elif already_there():
        return
    lock = only_one(os.path.join(state_dir(), "desktop.lock"))
    joe = DesktopJoe()
    listen(joe)
    run(joe)
    lock.close()
    if joe.again:
        nothing = subprocess.DEVNULL
        subprocess.Popen([sys.executable, *(["-X", "utf8"] if sys.flags.utf8_mode else []), os.path.abspath(__file__)], stdin=nothing,
                         stdout=nothing, stderr=nothing, start_new_session=True, env={**os.environ, "JOE_AGAIN": "1"}, **QUIETLY)


if __name__ == "__main__":
    main()
