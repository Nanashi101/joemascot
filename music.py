"""Joe plays the songs in your music folder. Other programs see him as a normal music player."""
import difflib
import os
import random
import pathlib
import re
import unicodedata

import gi

from gi.repository import Gio, GLib

try:
    gi.require_version("Gst", "1.0")
    from gi.repository import Gst
except (ImportError, ValueError):  # not installed: everything else still works
    Gst = None

import services  # noqa: E402
from services import PLAYER, control_music, get_music, in_background  # noqa: E402
from system import LINUX  # noqa: E402

KINDS = (".mp3", ".flac", ".ogg", ".opus", ".wav", ".m4a", ".aac", ".wma")
NAME, PATH = PLAYER + ".joemascot", "/org/mpris/MediaPlayer2"
COMMAND = re.compile(r"^\s*/music(?:-(play|pause|forward|next|previous|back|stop))?(?:\s+(.*))?$", re.IGNORECASE | re.DOTALL)
HELP = ("/music lists your songs, /music and a name plays one.\n"
        "/music-play  /music-pause  /music-forward  /music-previous  /music-stop")
XML = f"""<node>
<interface name="{PLAYER}"><method name="Raise"/><method name="Quit"/>
 <property name="Identity" type="s" access="read"/><property name="CanQuit" type="b" access="read"/>
 <property name="CanRaise" type="b" access="read"/><property name="HasTrackList" type="b" access="read"/>
 <property name="SupportedUriSchemes" type="as" access="read"/><property name="SupportedMimeTypes" type="as" access="read"/>
</interface>
<interface name="{PLAYER}.Player"><method name="Next"/><method name="Previous"/><method name="Pause"/><method name="PlayPause"/>
 <method name="Stop"/><method name="Play"/>
 <property name="PlaybackStatus" type="s" access="read"/><property name="Metadata" type="a{{sv}}" access="read"/>
 <property name="CanGoNext" type="b" access="read"/><property name="CanGoPrevious" type="b" access="read"/>
 <property name="CanPlay" type="b" access="read"/><property name="CanPause" type="b" access="read"/>
 <property name="CanSeek" type="b" access="read"/><property name="CanControl" type="b" access="read"/>
</interface>
<interface name="org.joemascot.Music"><method name="Command"><arg type="s" direction="in"/><arg type="s" direction="out"/></method>
</interface></node>"""


def folder():
    return GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_MUSIC) or os.path.expanduser("~/Music")


def simple(text):
    """Without accents, capitals and signs, so that "beyonce" finds "Beyoncé"."""
    text = unicodedata.normalize("NFKD", text).casefold()
    return " ".join("".join(c if c.isalnum() else " " for c in text if not unicodedata.combining(c)).split())


def title(path):
    return re.sub(r"[_\s]+", " ", os.path.splitext(os.path.basename(path))[0]).strip()


def songs(place):
    found = [os.path.join(base, name) for base, _, names in os.walk(place) for name in names
             if name.lower().endswith(KINDS) and not name.startswith(".")]
    return sorted(found, key=lambda path: simple(title(path)))


def find(wanted, paths, place):
    """Songs whose name or folder has all the words, else the closest names."""
    asked = simple(wanted)
    names = {path: simple(os.path.splitext(os.path.relpath(path, place))[0]) for path in paths}
    hits = [p for p in paths if all(word in names[p] for word in asked.split())]
    hits.sort(key=lambda p: not simple(title(p)).startswith(asked))
    if hits or not asked:
        return hits
    near = difflib.get_close_matches(asked, [simple(title(p)) for p in paths], 3, 0.6)
    return [p for p in paths if simple(title(p)) in near]


class Music:
    def __init__(self, place=None):
        Gst and Gst.init(None)
        self.place, self.queue, self.at, self.playing, self.failed = place or folder(), [], 0, False, 0
        self.tags, self.bus, self.pipe = {}, None, Gst and Gst.ElementFactory.make("playbin", None)
        if self.pipe:
            self.pipe.set_property("flags", 2)  # sound only, no window for the cover
            watch = self.pipe.get_bus()
            watch.add_signal_watch()
            watch.connect("message::eos", lambda *_: self.step(1))
            watch.connect("message::error", self.on_error)
            watch.connect("message::tag", self.on_tag)
        services.own = self
        LINUX and Gio.bus_own_name(Gio.BusType.SESSION, NAME, Gio.BusNameOwnerFlags.DO_NOT_QUEUE, self.on_bus, None, None)

    # --- playing --------------------------------------------------------------
    def start(self):
        self.tags, self.playing = {}, True
        self.pipe.set_state(Gst.State.NULL)
        self.pipe.set_property("uri", pathlib.Path(self.queue[self.at]).absolute().as_uri())
        self.pipe.set_state(Gst.State.PLAYING)
        self.changed()

    def step(self, by):
        if self.queue:
            self.at = (self.at + by) % len(self.queue)
            self.start()

    def pause(self, on=None):
        self.playing = not self.playing if on is None else not on
        self.pipe.set_state(Gst.State.PLAYING if self.playing else Gst.State.PAUSED)
        self.changed()

    def stop(self):
        self.queue, self.playing = [], False
        if self.pipe:
            self.pipe.set_state(Gst.State.NULL)
        self.changed()

    def on_error(self, *_):
        self.failed += 1
        if self.failed < 5:  # one broken file is skipped, a broken sound system is not retried forever
            self.step(1)
        else:
            self.stop()

    def on_tag(self, _bus, message):
        self.failed, tags, before = 0, message.parse_tag(), dict(self.tags)
        for name in ("title", "artist", "album"):
            ok, value = tags.get_string(name)
            if ok and value.strip():
                self.tags[name] = value.strip()
        if self.tags != before:
            self.changed()

    # --- commands -------------------------------------------------------------
    def command(self, line):
        """What a /music command did, or None if it isn't one. Call it from the main thread."""
        asked = COMMAND.match(line)
        if not asked:
            return HELP if line.strip().lower().startswith("/music") else None
        action, wanted = (asked[1] or "").lower(), (asked[2] or "").strip()
        if not self.pipe:
            return "The sound system GStreamer is missing."
        if wanted and action in ("", "play"):
            return self.play(wanted)
        if not action:
            return self.list()
        other = {} if self.queue and self.playing else get_music(skip=NAME)
        if other and (other["playing"] or not self.queue):  # a browser or another player
            method = {"play": "Play", "pause": "Pause", "stop": "Pause", "forward": "Next", "next": "Next"}.get(action, "Previous")
            in_background(lambda: control_music(other["player"], method), lambda _: None)
            return f"{method}: {other['title']}"
        if not self.queue:
            return self.play("") if action == "play" else "Nothing is playing. Try /music-play"
        if action == "stop":
            self.stop()
            return "Stopped."
        if action in ("play", "pause"):
            self.pause(action == "pause")
            return f"{'Paused' if action == 'pause' else 'Playing'}: {title(self.queue[self.at])}"
        self.step(1 if action in ("forward", "next") else -1)
        return f"Playing: {title(self.queue[self.at])}"

    def play(self, wanted):
        """The songs that fit, then all the others in a random order."""
        every = songs(self.place)
        if not every:
            return f"I found no songs in {self.place}"
        hits = []
        if wanted.isdecimal() and 0 < int(wanted) <= len(every):
            hits = [every[int(wanted) - 1]]
        elif wanted:
            hits = find(wanted, every, self.place)
            if not hits:
                return f"I found no song like \"{wanted}\". /music lists them all."
        rest = [path for path in every if path not in hits]
        random.shuffle(rest)
        self.queue, self.at, self.failed = hits + rest, 0, 0
        other = get_music(skip=NAME)
        if other and other["playing"]:  # not two songs at once
            in_background(lambda: control_music(other["player"], "Pause"), lambda _: None)
        self.start()
        more = f"\nThen {len(hits) - 1} more that fit." if len(hits) > 1 else ""
        return f"Playing: {title(self.queue[0])}{more}"

    def list(self):
        every = songs(self.place)
        if not every:
            return f"I found no songs in {self.place}"
        now = f"Now playing: {title(self.queue[self.at])}\n\n" if self.queue and self.playing else ""
        return now + "\n".join(f"{i}  {title(p)}" for i, p in enumerate(every, 1)) + "\n\nPlay one with /music and its number or name."

    def about(self):
        """What the small window shows where Joe can only see his own music."""
        if not self.queue:
            return {}
        return {"player": NAME, "playing": self.playing, "title": self.tags.get("title") or title(self.queue[self.at]),
                "artist": self.tags.get("artist", ""), "next": True, "previous": True}

    def control(self, action):
        if self.queue:
            self.pause() if action == "PlayPause" else self.step(1 if action == "Next" else -1)
        return False

    # --- being a music player for the desktop ---------------------------------
    def properties(self):
        song = {}
        if self.queue:
            song = {"mpris:trackid": GLib.Variant("o", f"/org/joemascot/song/{self.at}"),
                    "xesam:title": GLib.Variant("s", self.tags.get("title") or title(self.queue[self.at])),
                    "xesam:artist": GLib.Variant("as", [self.tags["artist"]] if "artist" in self.tags else [])}
        have = GLib.Variant("b", bool(self.queue))
        return {"PlaybackStatus": GLib.Variant("s", "Playing" if self.playing else "Paused" if self.queue else "Stopped"),
                "Metadata": GLib.Variant("a{sv}", song), "CanGoNext": have, "CanGoPrevious": have, "CanPlay": have,
                "CanPause": have, "CanSeek": GLib.Variant("b", False), "CanControl": GLib.Variant("b", True)}

    def on_bus(self, bus, _name):
        self.bus = bus
        about = {"Identity": GLib.Variant("s", "Joe"), "SupportedUriSchemes": GLib.Variant("as", []),
                 "SupportedMimeTypes": GLib.Variant("as", [])}

        def read(_bus, _sender, _path, _interface, name):
            return self.properties().get(name) or about.get(name) or GLib.Variant("b", False)
        for interface in Gio.DBusNodeInfo.new_for_xml(XML).interfaces:
            bus.register_object(PATH, interface, self.on_call, read, None)

    def on_call(self, _bus, _sender, _path, _interface, method, given, reply):
        answer = None
        if method == "Command":
            answer = GLib.Variant("(s)", (self.command(given.unpack()[0]) or HELP,))
        elif method == "Stop":
            self.stop()
        elif self.queue and method in ("Next", "Previous"):
            self.step(1 if method == "Next" else -1)
        elif self.queue and method in ("Play", "Pause", "PlayPause"):
            self.pause({"Play": False, "Pause": True}.get(method))
        reply.return_value(answer)

    def changed(self):
        if self.bus:
            self.bus.emit_signal(None, PATH, "org.freedesktop.DBus.Properties", "PropertiesChanged",
                                 GLib.Variant("(sa{sv}as)", (PLAYER + ".Player", self.properties(), [])))


def ask_joe(line):
    """For the terminal: desktop Joe is the one who plays."""
    if not LINUX:
        return "Music only works in the window on this computer."
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        return bus.call_sync(NAME, PATH, "org.joemascot.Music", "Command", GLib.Variant("(s)", (line,)), None,
                             Gio.DBusCallFlags.NO_AUTO_START, 5000).unpack()[0]
    except GLib.Error:
        return "Desktop Joe plays the music, and he isn't running."
