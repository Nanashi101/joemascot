#!/usr/bin/env python3
"""Puts Joe among your apps, with his face as the icon.

  python3 launcher.py      add him, or update him after moving this folder

It writes joemascot.desktop to ~/.local/share/applications and icons to ~/.local/share/icons.
Delete those to take him out again.
"""
import os
import shutil
import subprocess

import cairo

from face import Portrait

SIZES = (48, 64, 128, 256, 512)
APP = """[Desktop Entry]
Type=Application
Name=Joe
GenericName=Desktop cat
Comment=Chat, music, weather, calendar, pomodoro and to-do list
Exec=/usr/bin/python3 "{script}"
Icon=joemascot
Terminal=false
Categories=Utility;
Keywords=joe;joemascot;cat;mascot;chat;ai;assistant;pomodoro;todo;
StartupWMClass=Joemascot
StartupNotify=false
"""


def draw(surface, size):
    """Joe's head in the middle of a square. He is about 58 wide and 51 high, standing on y=88."""
    cr = cairo.Context(surface)
    cr.scale(size / 62, size / 62)
    cr.translate(1, 31 - 62.5)
    Portrait().draw_joe(cr)


def install():
    data = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    icons = os.path.join(data, "icons", "hicolor")
    for size in SIZES:
        folder = os.path.join(icons, f"{size}x{size}", "apps")
        os.makedirs(folder, exist_ok=True)
        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
        draw(surface, size)
        surface.write_to_png(os.path.join(folder, "joemascot.png"))
    apps = os.path.join(data, "applications")
    os.makedirs(apps, exist_ok=True)
    path = os.path.join(apps, "joemascot.desktop")
    with open(path, "w") as f:
        f.write(APP.format(script=os.path.join(os.path.dirname(os.path.abspath(__file__)), "desktop.py")))
    if shutil.which("update-desktop-database"):
        subprocess.run(["update-desktop-database", apps], check=False)
    os.utime(icons)  # tells the desktop to look for new icons
    return path


if __name__ == "__main__":
    print("Joe is among your apps now:", install())
