"""Joe's little noises. They are calculated here, so there are no sound files, and they are quiet.

  /sounds on   or   /sounds off
"""
import array
import math
import os
import pathlib
import random
import wave

from cat import config_file
from music import Gst
from system import state_dir

RATE, LOUD = 22050, 0.4
LENGTHS = {"purr": 1.6, "grumble": 0.55, "yawn": 1.5, "munch": 0.8, "knock": 0.5, "hiss": 0.5}


def shape(name, t, length, noise):
    """How far the speaker is from its middle at a moment, about -1 to 1. noise is a soft random value."""
    part = t / length
    fade = min(1, 12 * part, 8 * (1 - part))
    if name == "purr":  # breath, cut into about 25 beats a second
        beat = max(0, math.sin(2 * math.pi * 25 * t)) ** 2
        return fade * beat * (2.2 * noise + 0.35 * math.sin(2 * math.pi * 75 * t)) * (0.7 + 0.3 * math.sin(2 * math.pi * part))
    if name in ("grumble", "yawn"):
        if name == "grumble":
            wave_at = 2 * math.pi * (190 * t - 90 * t * t)  # falls
            rough = 0.75 + 0.25 * math.sin(2 * math.pi * 28 * t)
        else:
            wave_at = 2 * math.pi * (330 * t + 260 * (t * t / 2 - t ** 3 / (3 * length)) - 60 * t * t)  # up, then slowly down
            rough = 1
        voice = sum(math.sin(n * wave_at) / n ** 1.6 for n in range(1, 6))
        return 0.45 * fade * rough * voice + 0.12 * fade * noise
    if name == "munch":  # four bites
        bite = (t * 5) % 1
        return 1.8 * noise * math.exp(-9 * bite) * fade
    if name == "knock":  # two knocks on the door
        since = t if t < 0.2 else t - 0.2
        return 0.9 * math.exp(-28 * since) * math.sin(2 * math.pi * 170 * since) * min(1, 200 * since + 0.02) * fade ** 0.2
    return 1.1 * noise * math.sin(math.pi * part)  # hiss


def make(name):
    """The whole sound as 16 bit numbers. The same every time."""
    chance, soft, length, made = random.Random(name), 0.0, LENGTHS[name], array.array("h")
    keep = 0.55 if name == "hiss" else 0.9  # how dull the noise is
    for i in range(int(RATE * length)):
        soft = keep * soft + (1 - keep) * chance.uniform(-1, 1) * 1.6
        made.append(int(32767 * LOUD * max(-1, min(1, shape(name, i / RATE, length, soft)))))
    return made


def path(name):
    place = os.path.join(state_dir(), f"sound-{name}.wav")
    if not os.path.exists(place):
        with wave.open(place + ".tmp", "wb") as f:
            f.setnchannels(1), f.setsampwidth(2), f.setframerate(RATE)
            f.writeframes(make(name).tobytes())
        os.replace(place + ".tmp", place)
    return place


def allowed():
    try:
        with open(config_file("sounds"), encoding="utf-8") as f:
            return f.read().strip() != "off"
    except OSError:
        return True


def switch(on=None):
    on = not allowed() if on is None else on
    place = config_file("sounds")
    os.makedirs(os.path.dirname(place), exist_ok=True)
    with open(place, "w", encoding="utf-8") as f:
        f.write("on" if on else "off")
    return "I have my voice back. You'll regret it." if on else "Fine. I'll suffer in silence."


class Sounds:
    def __init__(self):
        Gst and Gst.init(None)
        self.pipe = Gst and Gst.ElementFactory.make("playbin", "joe-noises")
        if self.pipe:
            self.pipe.set_property("flags", 2)

    def play(self, name):
        if not self.pipe or not allowed():
            return
        try:
            place = pathlib.Path(path(name)).as_uri()
        except OSError:
            return
        self.pipe.set_state(Gst.State.NULL)
        self.pipe.set_property("uri", place)
        self.pipe.set_state(Gst.State.PLAYING)

    def stop(self):
        if self.pipe:
            self.pipe.set_state(Gst.State.NULL)
