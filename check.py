#!/usr/bin/env python3
"""Checks that Joe works on this computer. It opens his windows for a moment and asks him one question.

  python3 check.py            add a folder to keep pictures of the windows
"""
import os
import platform
import sys
import tempfile
import time

import cairo

import services
from chat import read_file
from desktop import DesktopJoe, GLib, Gtk
from spelling import Dictionaries
from system import free_memory, threads, total_memory

results = []


def report(name, good, more=""):
    results.append(bool(good))
    print("ok     " if good else "PROBLEM", name, more, flush=True)


def wait(until, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end and not until():
        while Gtk.events_pending():
            Gtk.main_iteration()
        time.sleep(0.02)
    return until()


def picture(window, name):
    if len(sys.argv) > 1:
        w, h = window.get_allocated_width(), window.get_allocated_height()
        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
        window.draw(cairo.Context(surface))
        surface.write_to_png(os.path.join(sys.argv[1], name + ".png"))


def read_a_scan():
    """Draw a page, and let him read the picture."""
    surface = cairo.ImageSurface(cairo.FORMAT_RGB24, 900, 300)
    cr = cairo.Context(surface)
    cr.set_source_rgb(1, 1, 1), cr.paint(), cr.set_source_rgb(0, 0, 0)
    cr.set_font_size(44)
    for i, words in enumerate(("Joe can read this page.", "The library opens at nine.")):
        cr.move_to(60, 100 + 80 * i), cr.show_text(words)
    with tempfile.TemporaryDirectory() as place:
        path = os.path.join(place, "scan.png")
        surface.write_to_png(path)
        try:
            text = " ".join(read_file(path)[1].split())
        except ValueError as problem:
            return False, str(problem)
    return "library opens at nine" in text, text


def main():
    print(platform.platform(), platform.machine(), "Python", platform.python_version())
    print(f"{total_memory()} MB of memory, {free_memory()} MB free, {os.cpu_count()} cores, he uses {threads()}")
    joe = DesktopJoe()
    report("Joe appears", wait(lambda: joe.get_mapped(), 5))
    joe.say("Hello. This is a test.")
    report("he can speak", wait(lambda: joe.bubble.get_mapped(), 5))
    picture(joe, "joe"), picture(joe.bubble, "bubble")
    report("weather", wait(lambda: joe.weather, 15), str(joe.weather))
    report("music", joe.music.pipe, "GStreamer is ready" if joe.music.pipe else "GStreamer is missing")
    words = Dictionaries()
    report("spelling", words.lib and words.get("English") and not words.right("wrogn", "English") and words.right("wrong", "English"))
    joe.popup.toggle(joe.joe_box(), joe.workarea(joe.joe_x, joe.joe_y))
    report("small window", wait(lambda: joe.popup.get_mapped(), 5))
    wait(lambda: False, 1)
    picture(joe.popup, "small")
    joe.go_big()
    report("big window", wait(lambda: joe.platform.get_mapped(), 5))
    wait(lambda: False, 1)
    picture(joe.platform, "big")
    report("he reads scans", *read_a_scan())
    problem = joe.brain.problem()
    report("the AI is installed", not problem, problem or "")
    if not problem:
        heard, began = [], time.monotonic()
        joe.brain.ask("What is the capital of France?", "", lambda text, done: done and heard.append(text))
        wait(lambda: heard, 120)
        report("he answers", heard and "Paris" in heard[0], f"in {time.monotonic() - began:.0f} s: {heard[0] if heard else 'nothing'}")
        process = joe.brain.process
        joe.brain.stop()
        report("the AI stops", process and process.poll() is not None)
    if services.own:
        services.own.stop()
    print("Everything works." if all(results) else f"{results.count(False)} of {len(results)} checks failed.", flush=True)
    os._exit(0 if all(results) else 1)


if __name__ == "__main__":
    GLib.timeout_add_seconds(240, lambda: (print("PROBLEM it took too long"), os._exit(1)))
    main()
