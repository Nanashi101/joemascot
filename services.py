"""What desktop Joe knows about: the weather, the music that is playing, the to-do list and the pomodoro."""
import datetime
import json
import os
import random
import re
import threading
import urllib.request

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

from cat import NAME  # noqa: E402
from me import ME  # noqa: E402
from system import LINUX  # noqa: E402


def in_background(work, done):
    """Run work() without freezing Joe, then hand its result (None if it failed) to done()."""
    def job():
        try:
            result = work()
        except Exception:  # offline, a player that just closed, and so on
            result = None
        GLib.idle_add(lambda: done(result) and False)
    threading.Thread(target=job, daemon=True).start()


# --- weather ------------------------------------------------------------------
CITY = ME["city"]
WEATHER_URL = (f"https://api.open-meteo.com/v1/forecast?latitude={ME['latitude']}&longitude={ME['longitude']}"
               "&current=temperature_2m,weather_code,is_day&daily=temperature_2m_max,temperature_2m_min"
               "&timezone=auto&forecast_days=1")


def describe_weather(code, is_day):
    """A kind, used to notice changes, and how Joe says it."""
    if code <= 1:
        return ("sun", "it's sunny") if is_day else ("clear", "the sky is clear")
    if code == 2:
        return "cloud", "it's partly cloudy"
    if code in (45, 48):
        return "fog", "it's foggy"
    if 51 <= code <= 57:
        return "rain", "it's drizzling"
    if 61 <= code <= 67 or 80 <= code <= 82:
        return "rain", "it's raining"
    if 71 <= code <= 77 or code in (85, 86):
        return "snow", "it's snowing"
    if code >= 95:
        return "storm", "there's a thunderstorm"
    return "cloud", "it's cloudy"


def get_weather():
    with urllib.request.urlopen(WEATHER_URL, timeout=10) as reply:
        data = json.load(reply)
    now, day = data["current"], data["daily"]
    kind, words = describe_weather(now["weather_code"], now["is_day"])
    return {"kind": kind, "words": words, "now": round(now["temperature_2m"]),
            "low": round(day["temperature_2m_min"][0]), "high": round(day["temperature_2m_max"][0])}


# --- music --------------------------------------------------------------------
PLAYER = "org.mpris.MediaPlayer2"
own = None  # Joe's own player. Only Linux lets him control the others too


def call(name, path, interface, method, args=None):
    bus = Gio.bus_get_sync(Gio.BusType.SESSION)
    reply = bus.call_sync(name, path, interface, method, args, None, Gio.DBusCallFlags.NO_AUTO_START, 500)
    return reply.unpack()


def get_music(last=None, skip=None):
    """The player to control: one that is playing, else the last one used, else any."""
    if not LINUX:
        return own.about() if own and not skip else {}
    names = call("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "ListNames")[0]
    found = []
    for name in names:
        if not name.startswith(PLAYER + ".") or name.endswith(".playerctld") or name == skip:
            continue
        try:
            info = call(name, "/org/mpris/MediaPlayer2", "org.freedesktop.DBus.Properties", "GetAll",
                        GLib.Variant("(s)", (PLAYER + ".Player",)))[0]
        except GLib.Error:
            continue
        song = info.get("Metadata") or {}
        if info.get("PlaybackStatus") == "Stopped" and not song.get("xesam:title"):
            continue  # open, but nothing to play
        artist = song.get("xesam:artist") or []
        found.append({"player": name, "playing": info.get("PlaybackStatus") == "Playing",
                      "title": str(song.get("xesam:title") or "Untitled"),
                      "artist": ", ".join(artist) if isinstance(artist, (list, tuple)) else str(artist),
                      "next": bool(info.get("CanGoNext")), "previous": bool(info.get("CanGoPrevious"))})
    return max(found, key=lambda m: (m["playing"], m["player"] == last), default={})


def control_music(player, action):
    """action is PlayPause, Next or Previous."""
    if not LINUX:
        GLib.idle_add(own.control, action)
        return True
    call(player, "/org/mpris/MediaPlayer2", PLAYER + ".Player", action)
    return True


# --- to-do list ---------------------------------------------------------------
CLOCK = re.compile(r"(?:^|\s)(?:at\s+|@)?([01]?\d|2[0-3])[:h]([0-5]\d)(?=\s|$)", re.IGNORECASE)
MORNING = datetime.time(9)  # when to remind of something that only has a day


def parse(line, day, now):
    """Split "call mom 18:30" into its text and when to remind, on the chosen day."""
    line, when = " ".join(line.split())[:120], None
    clock = CLOCK.search(line)
    if clock:
        when = datetime.datetime.combine(day, datetime.time(int(clock[1]), int(clock[2])))
        if when <= now and day == now.date():
            when += datetime.timedelta(days=1)  # that time has passed, so it means tomorrow
        line = " ".join((line[:clock.start()] + " " + line[clock.end():]).split())
    elif day != now.date():
        when = datetime.datetime.combine(day, MORNING)
    return line, when.timestamp() if when else None


class Todo:
    def __init__(self, path):
        self.path, self.items, self.on_done = path, [], lambda: None
        try:
            with open(path, encoding="utf-8") as f:
                self.items = json.load(f)
        except FileNotFoundError:
            pass
        except ValueError:
            os.replace(path, path + ".broken")  # keep it, someone may want to rescue it

    def save(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path + ".tmp", "w", encoding="utf-8") as f:
            json.dump(self.items, f, indent=1, ensure_ascii=False)
        os.replace(self.path + ".tmp", self.path)

    def add(self, line, day, now):
        text, at = parse(line, day, now)
        if text:
            self.items.append({"text": text, "at": at, "done": False})
            self.save()
        return bool(text)

    def put(self, text, when):
        self.items.append({"text": text, "at": when.timestamp() if when else None, "done": False})
        self.save()

    def toggle(self, item):
        item["done"] = not item["done"]
        self.save()
        if item["done"]:
            self.on_done()

    def remove(self, item):
        self.items = [other for other in self.items if other is not item]
        self.save()

    def later(self, item, now, minutes=10):
        item["at"] = now + minutes * 60
        self.save()

    def open(self):
        """What is left, soonest first, things without a time at the end."""
        return sorted((i for i in self.items if not i["done"]), key=lambda i: (i["at"] is None, i["at"] or 0))

    def due(self, now):
        return [i for i in self.open() if i["at"] is not None and i["at"] <= now]


# --- pomodoro -----------------------------------------------------------------
FOCUS, REST = (25, 30, 35, 40, 45, 60), (5, 10, 15)  # minutes to choose from
SAVE_EVERY = 30
STARTS = ("Small steps still move you forward.", "Begin. The rest gets easier.", "One thing at a time. This one.",
          "Future you is already grateful.", "Focus now, scroll later.", "You don't need motivation, just a start.",
          "Hard things get easier by doing them.", "Phone away. Let's go.")
WINS = ("That's how it's done!", "Proud of you.", "Discipline looks good on you.", "One more brick in the wall.",
        "You showed up. It counts.", "Slow is fine. Stopping isn't.", "Look at you go!")
QUITS = ("Loser!", "Quitter!", "Weak!", "Pathetic. Even I nap longer.", "Loser! The chair barely got warm.",
         "Booo! My litter box has more focus.")


class Pomodoro:
    """A work and break timer that remembers where it was. It comes back paused after Joe was away."""

    def __init__(self, path=None):
        self.path, self.focus, self.rest = path, FOCUS[0], REST[0]
        self.phase, self.left, self.end = "work", FOCUS[0] * 60, None  # end is set while running
        self.days = {}  # date: [rounds, minutes]
        self.line, self.seen, self.saved, self.on_quit = "", 0, 0, lambda: None
        try:
            with open(path or os.devnull, encoding="utf-8") as f:
                old = json.load(f)
            days = {str(day): [int(rounds), int(minutes)] for day, (rounds, minutes) in old["days"].items()}
            if old["focus"] in FOCUS and old["rest"] in REST and old["phase"] in ("work", "rest"):
                self.focus, self.rest, self.phase = old["focus"], old["rest"], old["phase"]
                self.left = min(max(1, int(old["left"])), self.length())
            self.days = days
        except FileNotFoundError:
            pass
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            if path and os.path.exists(path):
                os.replace(path, path + ".broken")

    def save(self, now):
        self.saved = now
        if not self.path:
            return
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(self.path + ".tmp", "w", encoding="utf-8") as f:
                json.dump({"focus": self.focus, "rest": self.rest, "phase": self.phase,
                           "left": self.remaining(now), "days": self.days}, f, indent=1)
            os.replace(self.path + ".tmp", self.path)
        except OSError:
            pass  # a full disk must not stop the timer

    def length(self):
        return (self.focus if self.phase == "work" else self.rest) * 60

    def running(self):
        return self.end is not None

    def remaining(self, now):
        return max(0, round(self.end - now)) if self.running() else self.left

    def started(self, now):
        return self.running() or self.left < self.length()

    def label(self, now):
        rounds = self.days.get(str(datetime.date.fromtimestamp(now)), [0, 0])[0]
        return ("Focus" if self.phase == "work" else "Break") + (f", {rounds} today" if rounds else "")

    def speak(self, lines, before=""):
        self.line = before + random.choice([line for line in lines if not self.line.endswith(line)])
        return self.line

    def choose(self, now, focus=None, rest=None):
        """New lengths. A round that has already started keeps the one it has."""
        fresh = not self.started(now)
        self.focus, self.rest = focus or self.focus, rest or self.rest
        if fresh:
            self.left = self.length()
        elif self.phase == "rest":  # so that a shorter break isn't "more than all of it"
            self.left = min(self.left, self.length())
        self.save(now)

    def toggle(self, now):
        if self.running():
            self.left, self.end = self.remaining(now), None
        else:
            if self.phase == "work" and not self.started(now):
                self.speak(STARTS)
            self.seen, self.end = now, now + self.left
        self.save(now)

    def reset(self, now):
        """Back to a fresh focus round. Joe has opinions about giving up in the middle of one."""
        if self.phase == "work" and self.started(now):
            minutes = (self.length() - self.remaining(now)) // 60
            self.speak(QUITS, f"{minutes} of {self.focus} minutes, {NAME}? ")
            self.on_quit()
        else:
            self.line = ""
        self.phase, self.left, self.end = "work", self.focus * 60, None
        self.save(now)

    def tick(self, now):
        """Once a second. Returns what Joe should say when a round or a break ends, or None."""
        if not self.running():
            return None
        if now - self.seen > 60:
            self.end += now - self.seen  # the laptop slept, and that is not focusing
        self.seen = now
        if self.remaining(now) > 0:
            if now - self.saved >= SAVE_EVERY:
                self.save(now)
            return None
        if self.phase == "work":
            day = self.days.setdefault(str(datetime.date.fromtimestamp(now)), [0, 0])
            day[0] += 1
            day[1] += self.focus
            self.phase = "rest"
            self.speak(WINS, f"{self.focus} minutes done, {NAME}! Rest {self.rest}. ")
        else:
            self.phase = "work"
            self.speak(STARTS, f"Break over, {NAME}. ")
        self.left = self.length()
        self.end = now + self.left  # the next one starts right away
        self.save(now)
        return self.line
