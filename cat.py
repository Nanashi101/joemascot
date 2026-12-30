"""The cat both Joes are made of: drawing, moods, sleeping, the message panel and dragging.

He is fan art of Nyanko-sensei from "Natsume's Book of Friends" by Yuki Midorikawa.
"""
import json
import math
import os
import signal
import sys
import time

# GNOME on Wayland doesn't let an app place itself or stay on top; XWayland does.
if sys.platform == "linux":
    os.environ.setdefault("GDK_BACKEND", "x11")

import cairo
import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gdk, Gio, GLib, Gtk, Pango, PangoCairo  # noqa: E402

from me import ME  # noqa: E402
from system import FONT as MONO  # noqa: E402
from system import LINUX, WINDOWS, lock  # noqa: E402


def rgb(value):
    return tuple(int(value[i:i + 2], 16) / 255 for i in (1, 3, 5))


NAME = ME["name"]  # what Joe calls you

BODY, INK, MUTED, AMBER = map(rgb, ("#FBF9F4", "#17181A", "#8B8D91", "#FFB224"))
ORANGE, GREY, RED, PINK, BLUE = map(rgb, ("#EE9A3A", "#8A8A8C", "#D5433B", "#F0A0A0", "#BFE0F0"))
FONT = f"{MONO} 13px"

WIDTH, HEIGHT = 480, 96
MARGIN, GAP, RADIUS = 8, 8, 4
JOE_WIDTH = 60
PANEL_HEIGHT = 36
FLOOR = HEIGHT - MARGIN
TEXT_WIDTH = WIDTH - 2 * MARGIN - JOE_WIDTH - GAP - 24
MAX_LINES = 13
BUTTON_DELAY = 0.5  # ignore clicks aimed at whatever was there before

# stretch: how tall Joe sits. alert: amber ring and wide eyes. lid: 0 is asleep.
STATES = {
    "idle": {"stretch": 0.96, "alert": 0, "lid": 1},
    "working": {"stretch": 1, "alert": 0, "lid": 1},
    "ask": {"stretch": 1.08, "alert": 1, "lid": 1},
    "done": {"stretch": 1, "alert": 0, "lid": 1},
    "sleep": {"stretch": 0.9, "alert": 0, "lid": 0},
}
ZZZ = 18  # room above a sleeping Joe
SLEEP_AFTER = 60  # quiet seconds before Joe dozes off
STROKE = 110  # how far the mouse goes back and forth over his head before he counts it as petting
EATS_FOR = 1.6
SCARE = 0.9  # how long waking up is a shock
SCAN = (-4, -1, 1, 4)  # eyes step along a line, then jump back, like reading


class Tween:
    """A value that eases to its target."""

    def __init__(self, value):
        self.start = self.target = value
        self.began, self.length = 0.0, 0.0

    def to(self, target, length=0.18):
        if target != self.target:
            self.start, self.target = self.value, target
            self.began, self.length = time.monotonic(), length

    @property
    def moving(self):
        return time.monotonic() - self.began < self.length

    @property
    def value(self):
        if not self.moving:
            return self.target
        t = (time.monotonic() - self.began) / self.length
        return self.start + (self.target - self.start) * (1 - (1 - t) ** 3)


def config_file(name):
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(base, "joemascot", name)


def box(cr, x, y, w, h):
    r = RADIUS
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


def head_path(cr):
    """Joe's outline on a 100 x 92 grid, chin at the bottom."""
    cr.move_to(50, 92)
    cr.curve_to(18, 92, 4, 80, 5, 60)
    cr.curve_to(6, 46, 9, 36, 14, 28)
    cr.curve_to(13, 19, 13, 11, 15, 4)
    cr.curve_to(22, 7, 29, 11, 34, 16)
    cr.curve_to(44, 13, 56, 13, 66, 16)
    cr.curve_to(71, 11, 78, 7, 85, 4)
    cr.curve_to(87, 11, 87, 19, 86, 28)
    cr.curve_to(91, 36, 94, 46, 95, 60)
    cr.curve_to(96, 80, 82, 92, 50, 92)
    cr.close_path()


def head_region(left, tall):
    """The pixels Joe's head covers in his window, without the empty space around it."""
    surface = cairo.ImageSurface(cairo.FORMAT_A1, WIDTH, HEIGHT)
    cr = cairo.Context(surface)
    size = JOE_WIDTH / 100
    cr.translate(left + JOE_WIDTH / 2, FLOOR)
    cr.scale(size * tall ** -0.5, size * tall)
    cr.translate(-50, -92)
    head_path(cr)
    cr.fill_preserve()
    cr.set_line_width(5)
    cr.stroke()
    return Gdk.cairo_region_create_from_surface(surface)


def clear(window):
    """A window that is see-through where nothing is drawn."""
    window.set_app_paintable(True)
    visual = window.get_screen().get_rgba_visual()
    if visual:
        window.set_visual(visual)


class Cat(Gtk.Window):
    """Subclasses say what the panel shows (content) and what a click does (clicked)."""
    place_name = "place.json"
    patch = ORANGE, GREY  # on his forehead
    sulky = False
    default_place = None  # x and y, or None for the bottom left corner

    # GNOME lets nothing that lies behind a window be clicked, not even behind its see-through parts.
    # So Joe and his bubble each get their own window, only as big as what you see. Everything is still
    # drawn on one canvas, WIDTH wide, that starts at origin(). Each window shows its own part of it.

    def __init__(self):
        # A popup stays above other windows and never takes keyboard focus.
        super().__init__(type=Gtk.WindowType.POPUP)
        self.set_title("joemascot")
        clear(self)
        self.bubble = Gtk.Window(type=Gtk.WindowType.POPUP)
        self.bubble.set_title("joemascot")
        clear(self.bubble)
        self.view = self.bubble_view = None  # x, y, width and height on the canvas
        self.placed = {}

        self.animate = Gtk.Settings.get_default().get_property("gtk-enable-animations")
        self.stretch, self.alert, self.lid = Tween(0.96), Tween(0), Tween(1)
        self.look, self.look_y, self.panel = Tween(0), Tween(0), Tween(0)
        self.hop_began = self.scared_at = self.asked_at = self.fed_at = self.pet_until = -9.0
        self.stroke = [0, 0, 0, 0, 0.0]  # last x, direction, distance, turns, when
        self.state, self.since = "idle", time.time()
        self.text, self.buttons = "", ()
        self.hover = None
        self.drag = None
        self.flipped = False
        self.frame = self.loop = self.sleep_timer = 0
        self.sleepy = True
        self.asked, self.retry_at = False, 0.0
        self.shape = None  # (where, how tall), region

        for window in (self, self.bubble):
            window.add_events(
                Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK
                | Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK)
            window.connect("draw", self.on_draw)
            window.connect("button-press-event", self.on_press)
            window.connect("button-release-event", self.on_release)
            window.connect("motion-notify-event", self.on_motion)
            window.connect("leave-notify-event", self.on_leave)
        self.connect("hide", lambda *_: self.bubble.hide())
        self.connect("show", lambda *_: self.fit())
        self.connect("destroy", lambda *_: (self.bubble.destroy(), self.gone()))

        area = self.workarea(0, 0, primary=True)
        try:
            with open(config_file(self.place_name), encoding="utf-8") as f:
                x, y = json.load(f)
            self.place(x, y)
        except (OSError, ValueError, TypeError):
            self.place(*self.default_place or (area.x + 16, area.y + area.height - HEIGHT - 8))
        self.show_all()
        self.set_state("idle")

    # --- for the subclasses ---------------------------------------------------
    def content(self):
        """The panel's text and the names of its buttons. No text means no panel."""
        return "", ()

    def gone(self):
        """His window was closed."""
        Gtk.main_quit()

    def menu_items(self):
        """What a right click offers: [(words, what to do)]"""
        return [("Quit Joe", self.destroy)]

    def petted(self):
        """Somebody strokes his head."""

    def woken(self):
        """The mouse woke him up."""

    def clicked(self, target):
        """Joe ("joe"), one of the buttons or the rest of the bubble ("bubble") was clicked."""

    # --- where Joe is ---------------------------------------------------------
    def workarea(self, x, y, primary=False):
        display = self.get_display()
        monitor = display.get_primary_monitor() if primary else None
        return (monitor or display.get_monitor_at_point(x, y)).get_workarea()

    def place(self, x, y):
        """Put Joe's left edge at x. The panel opens toward the wider side."""
        area = self.workarea(x, y)
        x = max(area.x, min(x, area.x + area.width - JOE_WIDTH - 2 * MARGIN))
        y = max(area.y, min(y, area.y + area.height - HEIGHT))
        self.joe_x, self.joe_y = x, y
        self.flipped = x > area.x + area.width / 2
        self.refresh()

    def origin(self):
        """Where the canvas starts on the screen."""
        return int(self.joe_x - (WIDTH - JOE_WIDTH - 2 * MARGIN if self.flipped else 0)), int(self.joe_y)

    def views(self):
        """The parts of the canvas that Joe and his bubble need now."""
        middle = self.slot() + JOE_WIDTH // 2
        if self.hopping() or self.scare() is not None:  # for less than a second
            mine = (middle - 50, -12, 100, HEIGHT + 12)
        else:
            tall = max(self.stretch.value, self.stretch.target)
            above = ZZZ if self.state == "sleep" or self.happy() else 0
            edge = 5 if self.alert.value > 0.01 or self.alert.target else 2
            top = int(FLOOR - 53 * tall - edge) - above
            half = 28 + edge + (2 if self.state == "sleep" else 0)  # he nods
            mine = (middle - half, top, 2 * half, FLOOR + edge - top)
        if not self.text or not (self.panel.target or self.panel.value > 0.01):
            return mine, None
        x, y, w, h = self.parts()["panel"]
        return mine, (int(x), int(y), math.ceil(w), math.ceil(h))

    def fit(self):
        """Make both windows exactly as big as what they show."""
        self.view, self.bubble_view = self.views()
        left, top = self.origin()
        for window, view in ((self, self.view), (self.bubble, self.bubble_view)):
            if view:
                x, y, w, h = view
                spot = (left + x, top + y, w, h)
                if self.placed.get(window) != spot:
                    self.placed[window] = spot
                    window.set_size_request(w, h)
                    window.resize(w, h)
                    window.move(*spot[:2])
        if self.bubble_view and self.get_visible():
            self.bubble.show()
        else:
            self.bubble.hide()

    def remember_place(self):
        path = config_file(self.place_name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump([int(self.joe_x), int(self.joe_y)], f)

    def slot(self):
        """Left edge of Joe inside the window."""
        return WIDTH - MARGIN - JOE_WIDTH if self.flipped else MARGIN

    # --- states ---------------------------------------------------------------
    def set_state(self, state, since=None):
        if self.state == "sleep" != state and self.animate:
            self.scared_at = time.monotonic()
        self.state, self.since = state, since or time.time()
        length = 0.18 if self.animate else 0
        for name, target in STATES[state].items():
            getattr(self, name).to(target, length)
        self.look.to(0, length)
        self.look_y.to(0, length)
        if state == "done" and self.animate:
            self.hop_began = time.monotonic()
        for timer in ("loop", "sleep_timer"):
            if getattr(self, timer):
                GLib.source_remove(getattr(self, timer))
                setattr(self, timer, 0)
        if state == "working":
            self.scan_step = 0
            self.loop = GLib.timeout_add(420, self.scan)
        elif state in ("idle", "ask"):
            self.loop = GLib.timeout_add(100, self.follow)
        elif state == "sleep" and self.animate:
            self.loop = GLib.timeout_add(100, self.breathe)
        if state == "idle" and self.sleepy:
            self.sleep_timer = GLib.timeout_add_seconds(SLEEP_AFTER, self.doze)
        self.update_panel()

    def doze(self):
        self.sleep_timer = 0
        self.set_state("sleep")
        return False

    def breathe(self):
        self.queue_draw()
        return True

    def scan(self):
        if self.animate:
            self.scan_step = (self.scan_step + 1) % len(SCAN)
            self.look.to(SCAN[self.scan_step], 0.12)
        if self.panel.target:
            self.update_panel()  # keeps the elapsed time moving
        self.refresh()
        return True

    # --- following the mouse --------------------------------------------------
    def follow(self):
        """Look at the pointer. On GNOME Wayland only the shell knows where it is."""
        if self.asked or time.monotonic() < self.retry_at:
            return True
        if not LINUX:
            self.look_at(*self.get_display().get_default_seat().get_pointer().get_position()[1:])
            return True
        self.asked = True
        bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        bus.call("org.gnome.Shell", "/org/joemascot/Pointer", "org.joemascot.Pointer", "Get", None,
                 GLib.VariantType("(ii)"), Gio.DBusCallFlags.NO_AUTO_START, 500, None, self.on_pointer)
        return True

    def on_pointer(self, bus, result):
        self.asked = False
        try:
            x, y = bus.call_finish(result).unpack()
        except GLib.Error:
            self.retry_at = time.monotonic() + 5  # the extension is off or not installed
            return
        self.look_at(x, y)

    def look_at(self, x, y):
        if self.state not in ("idle", "ask"):
            return
        left, top = self.origin()
        dx = x - (left + self.slot() + JOE_WIDTH / 2)
        dy = y - (top + FLOOR - 22)
        far = max(math.hypot(dx, dy), 1)
        reach = min(1, far / 150)  # small glances when the pointer is close
        if self.sulky:
            dx = -dx  # he won't look at you
        look, look_y = round(5 * reach * dx / far, 1), round(4 * reach * dy / far, 1)
        if (look, look_y) != (self.look.target, self.look_y.target):
            self.look.to(look, 0.12 if self.animate else 0)
            self.look_y.to(look_y, 0.12 if self.animate else 0)
            self.refresh()

    def update_panel(self):
        text, buttons = self.content()
        if text:
            self.text, self.buttons = text, buttons
            if buttons and self.wrapped().get_line_count() > MAX_LINES:
                # Never offer a button for something that can't be read in full.
                self.text, self.buttons = f"{NAME}, this one is long: read it in the terminal", ()
        self.panel.to(1 if text else 0, 0.15 if self.animate else 0)
        self.refresh()

    # --- layout ---------------------------------------------------------------
    def label(self, text):
        layout = self.create_pango_layout(text)
        layout.set_font_description(Pango.FontDescription(FONT))
        return layout

    def wrapped(self):
        """The whole text, on as many lines as it needs."""
        layout = self.label(self.text)
        layout.set_width(TEXT_WIDTH * Pango.SCALE)
        layout.set_wrap(Pango.WrapMode.WORD_CHAR)
        layout.set_auto_dir(False)
        return layout

    def parts(self):
        """Rectangles for the panel, its text and its buttons."""
        sizes = {n: self.label(n).get_pixel_size()[0] + 24 for n in self.buttons}
        row = sum(sizes.values())
        text_width, text_height = self.label(self.text).get_pixel_size()
        if "\n" in self.text or text_width > TEXT_WIDTH - row:
            text_width, text_height = self.wrapped().get_pixel_size()  # buttons go below
            width = 24 + max(text_width, row)
            height = text_height + (12 + PANEL_HEIGHT if row else 20)
            text_box = text_height + 20
        else:
            width, height = 24 + text_width + row, PANEL_HEIGHT
            text_box = height
        x = self.slot() - GAP - width if self.flipped else self.slot() + JOE_WIDTH + GAP
        y = FLOOR - 4 - height
        y += max(0, self.workarea(self.joe_x, self.joe_y).y - (self.joe_y + y))  # stay on screen
        found = {"panel": (x, y, width, height), "text": (x + 12, y, text_width, text_box)}
        x += width - row
        for name, size in sizes.items():
            found[name] = (x, y + height - PANEL_HEIGHT, size, PANEL_HEIGHT)
            x += size
        return found

    def head(self):
        key = self.slot(), self.stretch.target
        if not self.shape or self.shape[0] != key:
            self.shape = key, head_region(*key)
        return self.shape[1]

    def hit(self, x, y):
        if self.head().contains_point(int(x), int(y)):
            return "joe"
        if self.panel.target:
            for name in self.buttons:
                bx, by, bw, bh = self.parts()[name]
                if bx <= x < bx + bw and by <= y < by + bh:
                    return name
            bx, by, bw, bh = self.parts()["panel"]
            if bx <= x < bx + bw and by <= y < by + bh:
                return "bubble"
        return None

    # --- drawing --------------------------------------------------------------
    def refresh(self):
        """Redraw, and let clicks through beside Joe's head where that is possible."""
        self.fit()
        region = self.head().copy()
        region.translate(-self.view[0], -self.view[1])
        self.input_shape_combine_region(region)
        self.queue_draw()
        self.bubble.queue_draw()
        if not self.frame:
            self.frame = GLib.timeout_add(16, self.on_frame)

    def hopping(self):
        return time.monotonic() - self.hop_began < 0.4

    def on_frame(self):
        moving = any(t.moving for t in (self.stretch, self.alert, self.lid, self.look, self.look_y, self.panel))
        moving = moving or self.hopping() or self.scare() is not None or self.happy() or self.eating() is not None
        self.fit()  # after that, so the last frame is the resting size
        self.queue_draw()
        self.bubble.queue_draw()
        if moving:
            return True
        self.frame = 0  # nothing is moving, so stop drawing
        return False

    def on_draw(self, window, cr):
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        view = self.view if window is self else self.bubble_view
        if not view:
            return True
        cr.translate(-view[0], -view[1])
        if window is not self:
            if self.panel.value > 0.01 and self.text:
                cr.push_group()
                self.draw_panel(cr)
                cr.pop_group_to_source()
                cr.paint_with_alpha(self.panel.value)
            return True
        self.draw_joe(cr)
        if self.eating() is not None:
            self.draw_fish(cr, self.eating())
        if self.state == "sleep":
            self.draw_zzz(cr)
        elif self.happy():
            self.draw_hearts(cr)
        elif self.scare() is not None:
            t = self.scare()
            side = -1 if self.flipped else 1
            self.draw_letter(cr, "!", 22, self.slot() + JOE_WIDTH / 2 + side * 34, 2, min(1, 3 * (1 - t)))
        return True

    def draw_panel(self, cr):
        parts = self.parts()
        box(cr, *parts["panel"])
        cr.set_source_rgb(*INK)
        cr.fill()
        x, y, _, h = parts["text"]
        layout = self.wrapped()
        cr.move_to(x, y + (h - layout.get_pixel_size()[1]) / 2)
        cr.set_source_rgb(*BODY)
        PangoCairo.show_layout(cr, layout)
        for name in self.buttons:
            x, y, w, h = parts[name]
            color = BODY if self.hover == name else MUTED
            if name == self.buttons[-1]:  # the last one is the main one
                box(cr, x + 4, y + 4, w - 8, h - 8)
                cr.set_source_rgb(*(AMBER if self.hover == name else BODY))
                cr.fill()
                color = INK
            layout = self.label(name)
            tw, th = layout.get_pixel_size()
            cr.move_to(x + (w - tw) / 2, y + (h - th) / 2)
            cr.set_source_rgb(*color)
            PangoCairo.show_layout(cr, layout)

    # The parts that make Joe look like Joe. avatars.py has others.
    def outline(self, cr):
        head_path(cr)

    def draw_coat(self, cr):
        head_path(cr)
        cr.set_source_rgb(*BODY)
        cr.fill()

        # Forehead patch: orange on the left, grey on the right.
        cr.save()
        head_path(cr)
        cr.clip()
        for color, left in zip(self.patch, (28, 50)):
            cr.save()
            cr.rectangle(left, 0, 22, 60)
            cr.clip()
            cr.move_to(33, 8)
            cr.curve_to(28, 26, 28, 43, 40, 44)
            cr.curve_to(46, 45, 54, 45, 60, 44)
            cr.curve_to(72, 43, 72, 26, 67, 8)
            cr.close_path()
            cr.set_source_rgb(*color)
            cr.fill()
            cr.restore()
        cr.restore()

    def draw_cheek(self, cr):
        """His whiskers on one side, x measured from the middle of the face."""
        cr.set_source_rgb(*RED)
        cr.set_line_width(2.4)
        for x1, y1, x2, y2 in ((37, 62, 40, 57), (35, 69, 41, 67), (33, 75, 38, 77)):
            cr.move_to(x1, y1)
            cr.line_to(x2, y2)
            cr.stroke()

    def draw_joe(self, cr):
        t = (time.monotonic() - self.hop_began) / 0.36
        hop = 10 * math.sin(math.pi * t) if 0 <= t < 1 else 0
        tall = self.stretch.value
        breath = self.breath()
        tall *= 1 + 0.03 * breath
        scare, shake = self.scare(), 0
        if scare is not None:  # jump, stretch and tremble
            hop = 12 * math.sin(math.pi * min(1, scare * 2.5))
            tall *= 1 + 0.1 * (1 - scare)
            shake = 2.5 * math.sin(75 * scare) * (1 - scare)
        size = JOE_WIDTH / 100
        cr.save()
        cr.translate(self.slot() + JOE_WIDTH / 2 + shake, FLOOR - hop)
        if self.state == "sleep":
            cr.rotate(0.06 * self.breath(7.2))  # nodding off
        cr.scale(size * tall ** -0.5, size * tall)  # taller is thinner
        cr.translate(-50, -92)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)

        alert = self.alert.value
        if alert > 0.01:
            self.outline(cr)
            cr.set_source_rgba(*AMBER, alert)
            cr.set_line_width(12)
            cr.stroke()
        self.draw_coat(cr)
        self.outline(cr)
        cr.set_source_rgb(*INK)
        cr.set_line_width(2.6)
        cr.stroke()

        for side in (-1, 1):  # draw one half, then its mirror image
            cr.save()
            cr.translate(50, 0)
            cr.scale(side, 1)
            cr.save()
            cr.translate(0.5 * self.look.value * side, self.look_y.value)  # the face turns a little too
            self.draw_eye(cr, side)
            cr.restore()
            self.draw_cheek(cr)
            cr.restore()
        cr.translate(0.5 * self.look.value, 0.7 * self.look_y.value)
        self.draw_mouth(cr)
        if self.state == "sleep":
            self.draw_bubble(cr, 5 + 3 * (1 + breath))
        elif scare is not None and scare < 0.3:
            self.draw_pop(cr, scare / 0.3)
        cr.restore()

    def scare(self):
        """How far through the shock of waking up Joe is, 0 to 1, or None."""
        t = (time.monotonic() - self.scared_at) / SCARE
        return t if 0 <= t < 1 else None

    def draw_pop(self, cr, t):
        """What is left of the bubble: drops flying outward."""
        x, y = 50 + (-14 if self.flipped else 14), 75
        for i in range(8):
            angle = 2 * math.pi * i / 8
            for color, width in ((INK, 5), (BLUE, 2.4)):
                cr.move_to(x + (8 + 12 * t) * math.cos(angle), y + (8 + 12 * t) * math.sin(angle))
                cr.line_to(x + (12 + 14 * t) * math.cos(angle), y + (12 + 14 * t) * math.sin(angle))
                cr.set_source_rgba(*color, 1 - t * t)
                cr.set_line_width(width)
                cr.stroke()

    def breath(self, seconds=3.6):
        """A slow wave from -1 to 1 while Joe sleeps, 0 otherwise."""
        if self.state != "sleep" or not self.animate:
            return 0
        return math.sin(2 * math.pi * (time.time() - self.since) / seconds)

    def draw_bubble(self, cr, r):
        """The sleeping bubble: it grows and shrinks with each breath."""
        side = -1 if self.flipped else 1
        x, y = 50 + side * (3 + r), 71 + 0.4 * r
        cr.arc(x, y, r, 0, 2 * math.pi)
        cr.set_source_rgba(*BLUE, 0.9)
        cr.fill_preserve()
        cr.set_source_rgb(*INK)
        cr.set_line_width(1.8)
        cr.stroke()
        cr.arc(x, y, r * 0.6, math.pi, 1.5 * math.pi)
        cr.set_source_rgb(1, 1, 1)
        cr.stroke()

    def draw_zzz(self, cr):
        side = -1 if self.flipped else 1
        for i in range(3):
            t = ((time.time() - self.since) / 4.2 + i / 3) % 1 if self.animate else (i + 1) / 4
            x = self.slot() + JOE_WIDTH / 2 + side * (4 + 18 * t)  # close to his head, to keep the window small
            self.draw_letter(cr, "z", int(8 + 4 * t), x, 34 - 12 * t, math.sin(math.pi * t))

    def draw_hearts(self, cr):
        side = -1 if self.flipped else 1
        for i in range(2):
            t = (time.monotonic() / 1.5 + i / 2) % 1 if self.animate else 0.5
            x, y, r = self.slot() + JOE_WIDTH / 2 + side * (6 + 15 * i + 3 * math.sin(6 * t)), 42 - 16 * t, 3.2 + 1.2 * t
            cr.move_to(x, y + 1.6 * r)
            cr.curve_to(x - 2.4 * r, y - 0.2 * r, x - 1.1 * r, y - 1.7 * r, x, y - 0.4 * r)
            cr.curve_to(x + 1.1 * r, y - 1.7 * r, x + 2.4 * r, y - 0.2 * r, x, y + 1.6 * r)
            cr.set_source_rgba(*RED, math.sin(math.pi * t))
            cr.fill_preserve()
            cr.set_source_rgba(*INK, math.sin(math.pi * t))
            cr.set_line_width(0.9)
            cr.stroke()

    def draw_fish(self, cr, t):
        """In front of his mouth, one bite smaller each time."""
        cr.save()
        cr.translate(self.slot() + JOE_WIDTH / 2 + 3 + (8 * (1 - t / 0.15) if t < 0.15 else 0), FLOOR - 7)
        left = 1 if t < 0.2 else 1 - min(4, int((t - 0.2) / 0.2) + 1) / 4
        cr.rectangle(-14 + 30 * (1 - left), -10, 40, 20)  # his mouth is on the left
        cr.clip()
        for line in (True, False):
            cr.new_path()
            cr.move_to(-12, 0)
            cr.curve_to(-6, -8, 4, -7, 9, 0)
            cr.line_to(15, -5)
            cr.line_to(15, 5)
            cr.line_to(9, 0)
            cr.curve_to(4, 7, -6, 8, -12, 0)
            cr.close_path()
            cr.set_source_rgb(*(INK if line else BLUE))
            cr.set_line_width(2.4)
            cr.stroke() if line else cr.fill()
        cr.arc(-7, -1.5, 1.1, 0, 2 * math.pi)
        cr.set_source_rgb(*INK)
        cr.fill()
        cr.restore()

    def draw_letter(self, cr, letter, size, x, y, alpha):
        """An outlined letter that reads on light and dark desktops."""
        layout = self.label(letter)
        layout.set_font_description(Pango.FontDescription(f"monospace bold {size}px"))
        cr.push_group()
        cr.move_to(x - layout.get_pixel_size()[0] / 2, y)
        PangoCairo.layout_path(cr, layout)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        cr.set_line_width(3)
        cr.set_source_rgb(*INK)
        cr.stroke_preserve()
        cr.set_source_rgb(*BODY)
        cr.fill()
        cr.pop_group_to_source()
        cr.paint_with_alpha(alpha)

    def draw_eye(self, cr, side):
        """The right eye, with x measured outward from the middle of the face."""
        cr.set_source_rgb(*INK)
        cr.set_line_width(2.8)
        if self.scare() is not None:  # saucer eyes with tiny pupils
            cr.arc(20, 57, 10.5, 0, 2 * math.pi)
            cr.set_source_rgb(1, 1, 1)
            cr.fill_preserve()
            cr.set_source_rgb(*INK)
            cr.stroke()
            cr.arc(20, 57, 2.6, 0, 2 * math.pi)
            cr.fill()
            return
        lid = self.lid.value
        glad = self.state == "done" or self.happy()
        if glad or lid < 0.15:
            bend = -7 if glad else 5  # happy curves up, asleep curves down
            cr.move_to(12, 62)
            cr.curve_to(16, 62 + bend, 24, 62 + bend, 29, 61)
            cr.stroke()
            return
        top = 11 * self.alert.value  # flat and smug, or round when Joe needs you
        depth = 11 * lid

        def shape():
            cr.move_to(11, 61)
            cr.curve_to(16, 60 - top, 25, 57 - top, 31, 57)
            cr.curve_to(30, 58 + depth, 15, 61 + depth, 11, 61)
            cr.close_path()

        shape()
        cr.set_source_rgb(1, 1, 1)
        cr.fill()
        cr.save()
        shape()
        cr.clip()
        cr.set_source_rgb(*INK)
        # The face is mirrored, so undo that for the look direction.
        cr.rectangle(16.5 + self.look.value * side, 40, 9, 40)
        cr.fill()
        cr.restore()
        cr.set_source_rgb(*INK)
        cr.set_line_width(1.4)
        shape()
        cr.stroke()
        cr.set_line_width(2.8)
        cr.move_to(11, 61)
        cr.curve_to(16, 60 - top, 25, 57 - top, 32, 56.5)
        cr.stroke()

    def draw_mouth(self, cr):
        cr.set_line_width(2.2)
        if self.scare() is not None:
            cr.save()
            cr.translate(50, 79)
            cr.scale(1, 1.3)
            cr.arc(0, 0, 4.5, 0, 2 * math.pi)
            cr.restore()
            cr.set_source_rgb(*PINK)
            cr.fill_preserve()
            cr.set_source_rgb(*INK)
            cr.stroke()
            return
        if self.state == "done":
            cr.move_to(45, 77)
            cr.curve_to(45, 90, 55, 90, 55, 77)
            cr.line_to(50, 74)
            cr.close_path()
            cr.set_source_rgb(*PINK)
            cr.fill_preserve()
            cr.set_source_rgb(*INK)
            cr.stroke()
        cr.set_source_rgb(*INK)
        if self.sulky and not self.happy():
            cr.move_to(43, 78)
            cr.curve_to(46, 73, 54, 73, 57, 78)
            cr.stroke()
            return
        cr.move_to(42, 73)
        cr.curve_to(43, 78, 49, 78, 50, 73)
        cr.curve_to(51, 78, 57, 78, 58, 73)
        cr.stroke()

    # --- mouse ----------------------------------------------------------------
    def spot(self, event):
        """Where on the canvas the mouse is."""
        left, top = self.origin()
        return event.x_root - left, event.y_root - top

    def on_press(self, _widget, event):
        if event.button == 3:
            menu = Gtk.Menu()
            for words, action in self.menu_items():
                item = Gtk.MenuItem(label=words)
                item.connect("activate", lambda _item, act=action: act())
                menu.append(item)
            menu.show_all()
            self.menu = menu  # keep it alive while it's open
            menu.popup_at_pointer(event)
        elif event.button == 1 and event.type == Gdk.EventType.BUTTON_PRESS:
            target = self.hit(*self.spot(event))
            if target in self.buttons and time.monotonic() - self.asked_at < BUTTON_DELAY:
                target = None
            self.pressed_at = event.time
            self.pressed_text = self.text
            self.drag = (target, event.x_root, event.y_root, self.joe_x, self.joe_y, False)
        return True

    def on_motion(self, _widget, event):
        if self.drag:
            target, x, y, joe_x, joe_y, moved = self.drag
            dx, dy = event.x_root - x, event.y_root - y
            if target == "joe" and (moved or math.hypot(dx, dy) > 5):
                self.drag = (target, x, y, joe_x, joe_y, True)
                self.place(joe_x + dx, joe_y + dy)
            return True
        if self.state in ("idle", "ask"):
            self.look_at(event.x_root, event.y_root)
        hover = self.hit(*self.spot(event))
        if hover == "joe" and self.state == "sleep" and self.sleepy:
            self.set_state("idle")  # a visit wakes Joe up
            self.woken()
        elif hover == "joe" and self.state == "idle":
            self.stroked(event.x_root)
        if hover != self.hover:
            self.hover = hover
            self.update_panel()
        return True

    def happy(self):
        """Is he being petted?"""
        return time.monotonic() < self.pet_until

    def eating(self):
        """How much of his fish is gone, 0 to 1, or None."""
        t = (time.monotonic() - self.fed_at) / EATS_FOR
        return t if 0 <= t < 1 else None

    def eat(self):
        self.fed_at = time.monotonic()
        self.refresh()

    def stroked(self, x):
        """The mouse moved over his head. Back and forth is petting."""
        now, (last, way, far, turns, when) = time.monotonic(), self.stroke
        if now - when > 0.5:
            last, way, far, turns = x, 0, 0, 0
        going = (x > last) - (x < last)
        turns += bool(going and way and going != way)
        self.stroke = [x, going or way, far + abs(x - last), turns, now]
        if self.stroke[2] > STROKE and turns >= 2:
            new, self.pet_until = not self.happy(), now + 1.3
            if new:
                self.petted()
            self.refresh()

    def on_leave(self, *_):
        if not self.drag and self.hover:
            self.hover = None
            self.update_panel()

    def on_release(self, _widget, event):
        if event.button != 1 or not self.drag:
            return True
        target, *_, moved = self.drag
        self.drag = None
        if moved and target == "joe":
            self.remember_place()
        if not moved and target and target == self.hit(*self.spot(event)):
            if target == "joe" or self.text == self.pressed_text:  # still the same question
                self.clicked(target)
        return True


def only_one(path):
    """Hold a lock for as long as this program runs, or leave if another copy has it."""
    held = open(path, "w")
    for _ in range(5):  # a hook may be checking the lock at this very moment
        try:
            lock(held, wait=False)
            return held
        except OSError:
            time.sleep(0.05)
    sys.exit("Joe is already running.")


def run(cat):
    for sig in () if WINDOWS else (signal.SIGINT, signal.SIGTERM):
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, sig, cat.destroy)
    Gtk.main()
