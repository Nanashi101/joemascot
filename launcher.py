#!/usr/bin/env python3
"""Puts Joe among your apps, with his face as the icon.

  python3 launcher.py      add him, or update him after moving this folder

Linux: ~/.local/share/applications/joemascot.desktop, and icons in ~/.local/share/icons
Windows: "Joe" in the Start menu and on the desktop
macOS: Joe.app in the Applications folder of your home folder
Delete those to take him out again.
"""
import io
import os
import shutil
import struct
import subprocess
import sys

import cairo

from face import Portrait
from system import MAC, QUIETLY, WINDOWS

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


def png(size):
    surface, out = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size), io.BytesIO()
    draw(surface, size)
    surface.write_to_png(out)
    return out.getvalue()


def script():
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "desktop.py")


def install():
    return install_windows() if WINDOWS else install_mac() if MAC else install_linux()


def install_windows():
    pictures = [(size, png(size)) for size in (16, 32, 48, 256)]
    head, body, at = struct.pack("<HHH", 0, 1, len(pictures)), b"", 6 + 16 * len(pictures)
    for size, data in pictures:
        head += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(data), at + len(body))
        body += data
    folder = os.path.join(os.path.expanduser("~"), ".local", "share", "joemascot")
    os.makedirs(folder, exist_ok=True)
    icon = os.path.join(folder, "joe.ico")
    with open(icon, "wb") as f:
        f.write(head + body)
    values = {"JOE_PYTHON": os.path.join(os.path.dirname(sys.executable), "pythonw.exe"), "JOE_SCRIPT": script(), "JOE_ICON": icon}
    make = """$ErrorActionPreference = 'Stop'
foreach ($place in 'Programs', 'Desktop') {
  $path = Join-Path ([Environment]::GetFolderPath($place)) 'Joe.lnk'
  $link = (New-Object -ComObject WScript.Shell).CreateShortcut($path)
  $link.TargetPath = $env:JOE_PYTHON -replace '/', '\\'
  $link.Arguments = '-X utf8 "' + $env:JOE_SCRIPT + '"'
  $link.WorkingDirectory = Split-Path $env:JOE_SCRIPT
  $link.IconLocation = $env:JOE_ICON -replace '/', '\\'
  $link.Save()
}"""
    subprocess.run(["powershell", "-NoProfile", "-Command", make], check=True, env={**os.environ, **values}, **QUIETLY)
    return "Joe, in the Start menu and on the desktop"


PLIST = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleName</key><string>Joe</string><key>CFBundleIdentifier</key><string>org.joemascot.Desktop</string>
<key>CFBundleExecutable</key><string>joe</string><key>CFBundleIconFile</key><string>joe</string>
<key>CFBundlePackageType</key><string>APPL</string><key>CFBundleVersion</key><string>1</string>
</dict></plist>
"""


def install_mac():
    app = os.path.expanduser("~/Applications/Joe.app")
    for part in ("MacOS", "Resources"):
        os.makedirs(os.path.join(app, "Contents", part), exist_ok=True)
    parts = b"".join(kind + struct.pack(">I", len(data) + 8) + data
                     for kind, data in ((b"ic07", png(128)), (b"ic08", png(256)), (b"ic09", png(512))))
    with open(os.path.join(app, "Contents", "Resources", "joe.icns"), "wb") as f:
        f.write(b"icns" + struct.pack(">I", len(parts) + 8) + parts)
    with open(os.path.join(app, "Contents", "Info.plist"), "w", encoding="utf-8") as f:
        f.write(PLIST)
    start = os.path.join(app, "Contents", "MacOS", "joe")
    with open(start, "w", encoding="utf-8") as f:
        f.write(f'#!/bin/sh\nexport PATH="/opt/homebrew/bin:$PATH"\nexec "{sys.executable}" "{script()}"\n')
    os.chmod(start, 0o755)
    return app


def install_linux():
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
    with open(path, "w", encoding="utf-8") as f:
        f.write(APP.format(script=script()))
    if shutil.which("update-desktop-database"):
        subprocess.run(["update-desktop-database", apps], check=False)
    os.utime(icons)  # tells the desktop to look for new icons
    return path


if __name__ == "__main__":
    print("Joe is among your apps now:", install())
