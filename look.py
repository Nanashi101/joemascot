"""The colours of the chat: light, dark, or dark by itself when the sun is down where you live."""
import datetime
import math
import os

import me

MODES = ("auto", "dark", "light")
SAYS = {"auto": "Dark when the sun is down, light during the day.", "dark": "Always dark.", "light": "Always light."}
# A lamp somewhere below: warm in the middle, darker towards the edges.
CSS = b"""
.joe.dark { background-color: #1B1A1E; background-image: radial-gradient(circle at 60% 100%, #3A2B1F 0%, #241F20 38%, #1B1A1E 72%); }
.joe.dark * { color: #E9E3D8; }
.joe.dark .muted, .joe.dark .muted label { color: #A49D92; }
.joe.dark .side { border-right-color: #3B3735; }
.joe.dark .foot { border-top-color: #3B3735; }
.joe.dark .top { border-bottom-color: #3B3735; }
.joe.dark .mine { background: rgba(255, 214, 160, 0.10); }
.joe.dark button:hover, .joe.dark button:focus { border-color: #EE9A3A; }
.joe.dark .foot button, .joe.dark .top button { border-color: #5A534D; }
.joe.dark .foot button:hover, .joe.dark .foot button:focus, .joe.dark .top button:hover { border-color: #EE9A3A; }
.joe.dark button.chosen { background: #3A3330; }
.joe.dark button.main { background: #EE9A3A; }
.joe.dark button.main label, .joe.dark button.main image, .joe.dark button.main:hover label { color: #17181A; }
.joe.dark button:checked, .joe.dark button.today { background: #EE9A3A; }
.joe.dark button:checked label, .joe.dark button.today label { color: #17181A; }
.joe.dark textview, .joe.dark textview text { background: transparent; color: #F3EDE2; caret-color: #EE9A3A; }
.joe.dark .box { background: #141316; border-color: #5A534D; }
.joe.dark entry { border-bottom-color: #5A534D; caret-color: #EE9A3A; }
.joe.dark selection, .joe.dark entry selection, .joe.dark textview text selection { background: #EE9A3A; color: #17181A; }
.joe.dark .keys button { background: #2A2729; border-color: #5A534D; }
.joe.dark .keys button:hover, .joe.dark .keys button:checked, .joe.dark .keys button.today { background: #EE9A3A; }
.joe.dark .keys button:hover label, .joe.dark .keys button:checked label { color: #17181A; }
.joe.dark .warning { background: #8E2F29; color: #FFFFFF; }
.joe.dark .joke { color: #F0B36A; }
.joe.dark .late { background: #7A5310; }
.joe.dark button.link label { color: #8FB8F0; }
"""


def choice_file():
    return os.path.join(os.path.dirname(me.FILE), "look")


def chosen():
    try:
        with open(choice_file(), encoding="utf-8") as f:
            name = f.read().strip()
    except OSError:
        name = ""
    return name if name in MODES else "light"


def switch():
    """The next one of the three. Returns what to tell you."""
    name = MODES[(MODES.index(chosen()) + 1) % len(MODES)]
    os.makedirs(os.path.dirname(choice_file()), exist_ok=True)
    with open(choice_file(), "w", encoding="utf-8") as f:
        f.write(name)
    return SAYS[name]


def sun_is_down(latitude, longitude, now):
    """now has a time zone. Right to a few minutes, also in summer and close to the poles."""
    now = now.astimezone(datetime.timezone.utc)
    day = now.timetuple().tm_yday + (now.hour - 12) / 24
    year = 2 * math.pi * (day - 81) / 365
    tilt = math.radians(23.44) * math.sin(year)
    minutes = 9.87 * math.sin(2 * year) - 7.53 * math.cos(year) - 1.5 * math.sin(year)  # a sundial against a clock
    hour = math.radians(15 * (now.hour + now.minute / 60 + minutes / 60 - 12) + longitude)
    place = math.radians(latitude)
    height = math.asin(math.sin(place) * math.sin(tilt) + math.cos(place) * math.cos(tilt) * math.cos(hour))
    return math.degrees(height) < -0.83


def is_dark(now=None):
    name = chosen()
    if name == "auto":
        return sun_is_down(me.ME["latitude"], me.ME["longitude"], now or datetime.datetime.now(datetime.timezone.utc))
    return name == "dark"
