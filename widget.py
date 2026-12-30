"""The small retro window that pops out of desktop Joe: questions, weather, music, pomodoro, calendar, to-do list."""
import calendar
import datetime
import time

import cairo

from cat import FONT, INK, NAME, Gdk, GLib, Gtk, Pango, PangoCairo
from face import Face
from system import FONT as MONO
from services import CITY, FOCUS, REST, control_music, get_music, in_background
from spelling import Spelling

WIDTH = 296
LENGTH = 0.26  # seconds to pop out
SETTLE = 300  # milliseconds in which losing the focus doesn't close the window
SONG_GAP = 48  # pixels between the end of a scrolling title and its start
SONG_REST = 1.5  # seconds a title stands still before it scrolls
SONG_SPEED = 22  # pixels a second
DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September",
          "October", "November", "December")
CSS = b"""
.joe { background: #FBF9F4; border: 2px solid #17181A; border-radius: 4px; }
.joe * { font-family: monospace; font-size: 13px; color: #17181A; text-shadow: none; -gtk-icon-shadow: none; }
.joe .bar { background: #17181A; padding: 4px 6px 4px 10px; }
.joe .bar label, .joe .bar image { color: #FBF9F4; }
.joe .bar button:hover, .joe .bar button:focus { border-color: #FBF9F4; }
.joe .part { padding: 9px 10px; border-top: 1px solid #17181A; }
.joe .muted, .joe .muted label { color: #6B6D71; }
.joe button { background: none; border: 1px solid transparent; border-radius: 2px; box-shadow: none;
              padding: 0; min-height: 24px; min-width: 24px; }
.joe button:hover, .joe button:focus { border-color: #17181A; }
.joe button:disabled { opacity: 0.3; }
.joe button.today { background: #EE9A3A; }
.joe button.chosen, .joe button.main { background: #17181A; }
.joe .choice button { min-width: 28px; }
.joe button.chosen label, .joe button.main label, .joe button.main image { color: #FBF9F4; }
.joe button.busy label { color: #D5433B; font-weight: bold; }
.joe button.today.busy { background: #D5433B; }
.joe button.today.busy label { color: #FBF9F4; }
.joe .late { background: #FFB224; }
.joe entry { background: none; border: none; border-bottom: 1px solid #17181A; border-radius: 0;
             box-shadow: none; padding: 2px 0; min-height: 24px; caret-color: #17181A; }
.joe entry selection { background: #17181A; color: #FBF9F4; }
.joe scrolledwindow, .joe viewport { background: none; border: none; }
"""


def greeting(hour):
    part = "morning" if 5 <= hour < 12 else "afternoon" if 12 <= hour < 18 else "evening"
    return f"Good {part}, {NAME}"


def styled(widget, *classes):
    for name in classes:
        widget.get_style_context().add_class(name)
    return widget


def text(words="", *classes, expand=False):
    label = Gtk.Label(label=words, xalign=0)
    label.set_ellipsize(Pango.EllipsizeMode.END)
    label.set_hexpand(expand)
    if not words or expand:
        label.set_max_width_chars(1 if expand else 34)  # long titles must not stretch the window
    return styled(label, *classes)


def button(words, action, *classes, hint=None):
    made = Gtk.Button(label=words)
    made.connect("clicked", lambda *_: action())
    if hint:
        made.set_tooltip_text(hint)
        made.get_accessible().set_name(hint)
    return styled(made, *classes)


def icon_button(icon, action, hint, *classes):
    made = button(None, action, *classes, hint=hint)
    made.set_image(Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.MENU))
    made.set_always_show_image(True)
    return made


class Pop(Gtk.Box):
    """A box that can be drawn smaller and fainter, growing out of one point."""

    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.amount, self.origin = 1.0, (0, 0)

    def do_draw(self, cr):
        if self.amount >= 1:
            return Gtk.Box.do_draw(self, cr)
        x, y = self.origin
        cr.push_group()
        cr.translate(x, y)
        cr.scale(0.15 + 0.85 * self.amount, 0.15 + 0.85 * self.amount)
        cr.translate(-x, -y)
        Gtk.Box.do_draw(self, cr)
        cr.pop_group_to_source()
        cr.paint_with_alpha(min(1, self.amount * 1.6))
        return False


class Marquee(Gtk.DrawingArea):
    """A title that scrolls when it is too wide.

    English starts at its left end and moves left. Arabic is read from right to left,
    so it starts at its right end and moves right.
    """

    def __init__(self, animate=True):
        super().__init__()
        self.set_size_request(-1, 18)
        self.words, self.rtl, self.began, self.animate, self.timer = "", False, 0.0, animate, 0
        self.connect("draw", self.on_draw)
        self.connect("size-allocate", lambda *_: self.update())
        self.connect("map", lambda *_: self.restart())
        self.connect("unmap", lambda *_: self.stop())

    def set_text(self, words):
        words = " ".join(words.split())  # one line
        if words != self.words:
            self.words = words
            self.rtl = Pango.find_base_dir(words, -1) == Pango.Direction.RTL
            self.set_tooltip_text(words)
            self.restart()

    def restart(self):
        self.began = time.monotonic()
        self.update()

    def made_layout(self):
        layout = self.create_pango_layout(self.words)
        layout.set_font_description(Pango.FontDescription(FONT))
        return layout

    def overflow(self):
        return self.made_layout().get_pixel_size()[0] - self.get_allocated_width()

    def update(self):
        need = self.animate and self.get_mapped() and self.overflow() > 0
        if need and not self.timer:
            self.timer = GLib.timeout_add(33, self.step)
        elif not need and self.timer:
            GLib.source_remove(self.timer)
            self.timer = 0
        self.queue_draw()

    def step(self):
        if time.monotonic() - self.began > SONG_REST:
            self.queue_draw()
        return True

    def stop(self):
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = 0

    def on_draw(self, _area, cr):
        layout = self.made_layout()
        tw, th = layout.get_pixel_size()
        width, height = self.get_allocated_width(), self.get_allocated_height()
        y = (height - th) / 2
        cr.set_source_rgb(*INK)
        if not self.timer:  # it fits, or animation is off: no scrolling
            layout.set_width(width * Pango.SCALE)  # Pango puts Arabic on the right
            layout.set_ellipsize(Pango.EllipsizeMode.END)
            cr.move_to(0, y)
            PangoCairo.show_layout(cr, layout)
            return False
        span = tw + SONG_GAP  # the text, then a gap, then the text again
        off = max(0, time.monotonic() - self.began - SONG_REST) * SONG_SPEED % span
        first, second = (width - tw + off, width - tw + off - span) if self.rtl else (-off, span - off)
        for x in (first, second):
            cr.move_to(x, y)
            PangoCairo.show_layout(cr, layout)
        return False


class Widget(Gtk.Window):
    def __init__(self, todo, pomo, animate=True, closed=lambda: None,
                 ask=lambda question: None, enlarge=lambda: None):
        super().__init__(title="Joe")
        self.todo, self.pomo, self.animate, self.closed, self.ask, self.enlarge = todo, pomo, animate, closed, ask, enlarge
        self.is_open, self.moving, self.timer = False, 0, 0
        self.day = self.month = None
        self.music, self.weather, self.asking = {}, None, False
        self.set_decorated(False)
        self.set_resizable(False)
        self.set_keep_above(True)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_type_hint(Gdk.WindowTypeHint.UTILITY)
        self.set_app_paintable(True)
        visual = self.get_screen().get_rgba_visual()
        if visual:
            self.set_visual(visual)
        style = Gtk.CssProvider()
        style.load_from_data(CSS.replace(b"monospace", MONO.encode()))
        Gtk.StyleContext.add_provider_for_screen(self.get_screen(), style, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.connect("draw", self.clear)
        self.connect("key-press-event", self.on_key)
        self.connect("delete-event", lambda *_: self.close_up() or True)
        self.connect("focus-out-event", self.on_blur)
        self.settling = 0

        self.pop = styled(Pop(), "joe")
        self.pop.set_size_request(WIDTH, -1)
        self.add(self.pop)
        self.build_bar()
        self.build_ask()
        self.build_weather()
        self.build_music()
        self.build_pomodoro()
        self.build_calendar()
        self.build_todo()
        self.pop.show_all()
        self.answer_box.hide()

    def part(self, *classes, spacing=6):
        made = styled(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=spacing), *classes or ("part",))
        self.pop.pack_start(made, False, False, 0)
        return made

    @staticmethod
    def clear(_window, cr):
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        return False

    # --- opening and closing --------------------------------------------------
    def toggle(self, joe_box, area, when=0):
        if self.is_open:
            self.close_up()
        else:
            self.open_up(joe_box, area, when)

    def place(self, joe_box, area):
        """Beside Joe, on the side with more room, inside the screen."""
        self.spot = joe_box, area
        x, y, w, h = joe_box
        height = self.pop.get_preferred_height()[1]
        left = x + w / 2 > area.x + area.width / 2
        wx = x - WIDTH - 4 if left else x + w + 4
        wy = max(area.y + 4, min(y, area.y + area.height - height - 4))
        self.pop.origin = (WIDTH if left else 0, max(0, min(y + h * 0.6 - wy, height)))
        self.move(int(wx), int(wy))

    def open_up(self, joe_box, area, when=0):
        self.is_open = True
        self.day = datetime.date.today()
        self.month = self.day.replace(day=1)
        self.refresh()
        self.pop.amount = 0.0 if self.animate else 1.0
        self.place(joe_box, area)
        self.show()
        self.place(joe_box, area)
        self.present_with_time(when)
        if self.settling:
            GLib.source_remove(self.settling)
        self.settling = GLib.timeout_add(SETTLE, self.settled)
        self.had_focus = False
        self.slide(1)
        if not self.timer:
            self.timer = GLib.timeout_add_seconds(1, self.tick)

    def close_up(self):
        self.is_open = False
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = 0
        if self.settling:
            GLib.source_remove(self.settling)
            self.settling = 0
        self.slide(0)
        self.closed()

    def slide(self, target):
        if self.moving:
            self.pop.remove_tick_callback(self.moving)
            self.moving = 0
        start, began = self.pop.amount, GLib.get_monotonic_time()

        def step(*_):
            t = min(1, (GLib.get_monotonic_time() - began) / 1e6 / LENGTH) if self.animate else 1
            if target:
                eased = 1 + 2.2 * (t - 1) ** 3 + 1.2 * (t - 1) ** 2  # a tiny overshoot, then settle
            else:
                eased = t * t
            self.pop.amount = min(1.0, start + (target - start) * eased) if t < 1 else float(target)
            self.pop.queue_draw()
            if t < 1:
                return True
            self.moving = 0
            if not target:
                self.hide()
            return False

        self.moving = self.pop.add_tick_callback(step)

    def after_menu(self):
        """You may have closed the menu by clicking somewhere else."""
        if self.is_open and not self.spelling.menu_open and not self.is_active():
            self.close_up()
        return False

    def on_blur(self, *_):
        """Clicking anywhere else closes the window."""
        if self.spelling.menu_open:
            return False
        self.had_focus = True
        if self.is_open and not self.settling:
            self.close_up()
        return False

    def settled(self):
        """The focus can flicker while the window opens, so look again once that is over."""
        self.settling = 0
        if self.had_focus and self.is_open and not self.is_active() and not self.spelling.menu_open:
            self.close_up()
        return False

    def on_key(self, _window, event):
        if event.keyval == Gdk.KEY_Escape:
            self.close_up()
            return True
        return False

    def tick(self):
        self.show_clock()
        self.show_pomodoro()
        self.ask_music()
        return True

    def refresh(self):
        self.show_pomodoro()
        self.show_clock()
        self.show_weather()
        self.show_calendar()
        self.show_todo()
        self.show_music()
        self.ask_music()

    # --- greeting and clock ---------------------------------------------------
    def build_bar(self):
        row = styled(Gtk.Box(), "bar")
        self.hello, self.clock = text(expand=True), text()
        row.pack_start(self.hello, True, True, 0)
        bigger = icon_button("view-fullscreen-symbolic", self.go_big, "Open the big window")
        row.pack_end(bigger, False, False, 0)
        row.pack_end(self.clock, False, False, 8)
        self.pop.pack_start(row, False, False, 0)

    def go_big(self):
        self.close_up()
        self.enlarge()

    def show_clock(self):
        now = datetime.datetime.now()
        self.hello.set_text(greeting(now.hour))
        self.clock.set_text(f"{now:%H:%M}")

    # --- asking Joe -----------------------------------------------------------
    def build_ask(self):
        part = self.part(spacing=4)
        row = Gtk.Box(spacing=6)
        self.question = Gtk.Entry(max_length=500, has_frame=False, width_chars=5, placeholder_text="Ask Joe anything")
        self.question.connect("activate", lambda *_: self.send())
        self.spelling = Spelling(self.question)
        self.spelling.on_menu_closed = lambda: GLib.timeout_add(300, self.after_menu)
        self.send_button = button("Ask", self.send, "main")
        self.send_button.set_size_request(48, 26)
        self.reader = Face(30, "typing")  # reads along while you type
        self.reader.set_no_show_all(True)
        self.question.connect("changed", self.on_typing)
        row.pack_start(self.question, True, True, 0)
        row.pack_start(self.reader, False, False, 0)
        row.pack_end(self.send_button, False, False, 0)
        part.add(row)
        self.thinking = self.speaking = False
        self.face = Face(36)
        self.face.set_no_show_all(True)
        part.add(self.face)
        self.answer_box = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, height_request=140)
        self.answer_text = Gtk.Label(xalign=0, yalign=0, wrap=True, selectable=True, can_focus=False,
                                     max_width_chars=1, hexpand=True)
        self.answer_text.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        self.answer_box.add(self.answer_text)
        part.add(self.answer_box)

    def send(self):
        if self.thinking:
            self.ask("")
            self.show_answer(self.answer_text.get_text() + " (stopped)", True)
            return
        question = self.question.get_text().strip()
        if question:
            self.question.set_text("")
            self.question.set_tooltip_text(question)
            self.speaking = False
            self.ask(question)

    def on_typing(self, entry):
        if self.thinking or not entry.get_text():
            self.reader.hide()
        else:
            self.reader.rise()
            self.reader.read_along()

    def show_answer(self, words, finished):
        self.face.feel("still" if finished else "humming" if self.speaking else "thinking")
        self.face.show()
        self.thinking = not finished
        self.send_button.set_label("Ask" if finished else "Stop")
        self.answer_text.set_text(words)
        self.answer_text.set_xalign(1 if Pango.find_base_dir(words, -1) == Pango.Direction.RTL else 0)
        self.answer_box.show_all()
        self.todo_box.set_property("height-request", 52)  # make room on small screens
        if self.is_open:
            self.place(*self.spot)

    # --- weather --------------------------------------------------------------
    def build_weather(self):
        part = self.part(spacing=2)
        self.weather_now, self.weather_day = text(), text("", "muted")
        part.add(self.weather_now)
        part.add(self.weather_day)

    def show_weather(self):
        w = self.weather
        if w:
            self.weather_now.set_text(f"{w['now']}°  {w['words'][0].upper() + w['words'][1:]} in {CITY}")
            self.weather_day.set_text(f"today {w['low']}° to {w['high']}°")
        else:
            self.weather_now.set_text(f"No weather for {CITY} yet")
            self.weather_day.set_text("I'll keep trying")

    # --- music ----------------------------------------------------------------
    def build_music(self):
        part = self.part()
        self.song = Marquee(self.animate)
        self.song.set_hexpand(True)
        self.artist = text("", "muted", expand=True)
        names = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        names.add(self.song)
        names.add(self.artist)
        row = Gtk.Box(spacing=4)
        self.back = icon_button("media-skip-backward-symbolic", lambda: self.control("Previous"), "Previous")
        self.play = icon_button("media-playback-start-symbolic", lambda: self.control("PlayPause"), "Play", "main")
        self.skip = icon_button("media-skip-forward-symbolic", lambda: self.control("Next"), "Next")
        for made in (self.back, self.play, self.skip):
            made.set_size_request(32, 32)
            made.set_valign(Gtk.Align.CENTER)
            row.add(made)
        both = Gtk.Box(spacing=8)
        both.pack_start(names, True, True, 0)
        both.pack_end(row, False, False, 0)
        names.set_valign(Gtk.Align.CENTER)
        part.add(both)

    def ask_music(self):
        if not self.asking:
            self.asking, last = True, self.music.get("player")
            in_background(lambda: get_music(last), self.on_music)

    def on_music(self, music):
        self.asking = False
        self.music = music or {}
        self.show_music()

    def show_music(self):
        m = self.music
        self.song.set_text(m.get("title", "Nothing playing"))
        self.artist.set_text(m.get("artist", "") or ("" if m else "start a song or a video"))
        playing = m.get("playing", False)
        self.play.get_image().set_from_icon_name(
            f"media-playback-{'pause' if playing else 'start'}-symbolic", Gtk.IconSize.MENU)
        self.play.set_tooltip_text("Pause" if playing else "Play")
        self.play.set_sensitive(bool(m))
        self.back.set_sensitive(m.get("previous", False))
        self.skip.set_sensitive(m.get("next", False))

    def control(self, action):
        player = self.music.get("player")
        if player:
            in_background(lambda: control_music(player, action),
                          lambda _: GLib.timeout_add(150, lambda: self.ask_music()))

    # --- pomodoro -------------------------------------------------------------
    def build_pomodoro(self):
        part = self.part()
        row = Gtk.Box(spacing=8)
        names = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.pomo_time, self.pomo_phase = text(), text("", "muted")
        names.add(self.pomo_time)
        names.add(self.pomo_phase)
        names.set_valign(Gtk.Align.CENTER)
        buttons = Gtk.Box(spacing=4)
        self.pomo_go = button("Start", self.toggle_pomo, "main")
        self.pomo_go.set_size_request(72, 32)
        reset = icon_button("view-refresh-symbolic", self.reset_pomo, "Give up and start over")
        reset.set_size_request(32, 32)
        for made in (self.pomo_go, reset):
            made.set_valign(Gtk.Align.CENTER)
            buttons.add(made)
        row.pack_start(names, True, True, 0)
        row.pack_end(buttons, False, False, 0)
        part.add(row)
        choices = Gtk.Grid(column_spacing=2, row_spacing=2)
        self.pomo_choices = {}
        for line, (name, options) in enumerate((("focus", FOCUS), ("rest", REST))):
            label = text("Focus" if name == "focus" else "Break", "muted")
            label.set_margin_end(4)
            choices.attach(label, 0, line, 1, 1)
            for column, minutes in enumerate(options):
                made = button(str(minutes), lambda n=name, m=minutes: self.choose_pomo(n, m), hint=f"{minutes} minutes")
                self.pomo_choices[name, minutes] = made
                choices.attach(made, column + 1, line, 1, 1)
        part.add(styled(choices, "choice"))
        self.pomo_line = Gtk.Label(xalign=0, yalign=0, wrap=True, max_width_chars=34, lines=3, height_request=52)
        self.pomo_line.set_ellipsize(Pango.EllipsizeMode.END)
        part.add(self.pomo_line)

    def choose_pomo(self, name, minutes):
        self.pomo.choose(time.time(), **{name: minutes})
        self.show_pomodoro()

    def toggle_pomo(self):
        self.pomo.toggle(time.time())
        self.show_pomodoro()

    def reset_pomo(self):
        self.pomo.reset(time.time())
        self.show_pomodoro()

    def show_pomodoro(self):
        now = time.time()
        left, started = self.pomo.remaining(now), self.pomo.started(now)
        self.pomo_time.set_text(f"{left // 60:02}:{left % 60:02}")
        self.pomo_phase.set_text(self.pomo.label(now))
        self.pomo_go.set_label("Pause" if self.pomo.running() else "Resume" if started else "Start")
        self.pomo_line.set_text(self.pomo.line or "Pick your minutes and press Start.")
        for (name, minutes), made in self.pomo_choices.items():
            style = made.get_style_context()
            (style.add_class if minutes == getattr(self.pomo, name) else style.remove_class)("chosen")
            # A round that is under way keeps its length.
            made.set_sensitive(not (started and self.pomo.phase == ("work" if name == "focus" else "rest")))

    # --- calendar -------------------------------------------------------------
    def build_calendar(self):
        part = self.part(spacing=4)
        row = Gtk.Box()
        self.month_name = text(expand=True)
        row.pack_start(self.month_name, True, True, 0)
        row.add(button("<", lambda: self.turn(-1), hint="Previous month"))
        row.add(button(">", lambda: self.turn(1), hint="Next month"))
        part.add(row)
        self.grid = Gtk.Grid(column_homogeneous=True)
        part.add(self.grid)

    def turn(self, months):
        year, month = divmod(self.month.year * 12 + self.month.month - 1 + months, 12)
        self.month = datetime.date(year, month + 1, 1)
        self.show_calendar()

    def choose(self, day):
        self.day, self.month = day, day.replace(day=1)
        self.show_calendar()
        self.show_hint()

    def show_calendar(self):
        self.month_name.set_text(f"{MONTHS[self.month.month - 1]} {self.month.year}")
        for child in self.grid.get_children():
            self.grid.remove(child)
        for column, name in enumerate(DAYS):
            label = styled(Gtk.Label(label=name[:2]), "muted")
            self.grid.attach(label, column, 0, 1, 1)
        busy = {datetime.date.fromtimestamp(i["at"]) for i in self.todo.open() if i["at"]}
        weeks = calendar.Calendar().monthdatescalendar(self.month.year, self.month.month)
        for row in range(6):  # always six rows, so the window keeps its size
            for column in range(7):
                day = weeks[row][column] if row < len(weeks) else None
                if day is None or day.month != self.month.month:
                    self.grid.attach(Gtk.Label(label=" ", height_request=24), column, row + 1, 1, 1)
                    continue
                made = button(str(day.day), lambda d=day: self.choose(d))
                if day == datetime.date.today():
                    styled(made, "today")
                if day == self.day and day != datetime.date.today():
                    styled(made, "chosen")
                if day in busy:
                    styled(made, "busy")
                self.grid.attach(made, column, row + 1, 1, 1)
        self.grid.show_all()

    # --- to-do list -----------------------------------------------------------
    def build_todo(self):
        part = self.part(spacing=4)
        row = Gtk.Box()
        self.left = text("", "muted")
        row.pack_start(text("To do", expand=True), True, True, 0)
        row.pack_end(self.left, False, False, 0)
        part.add(row)
        scroll = self.todo_box = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, height_request=104)
        self.list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        scroll.add(self.list)
        part.add(scroll)
        self.entry = Gtk.Entry(max_length=120, has_frame=False, width_chars=5)
        self.entry.connect("activate", lambda *_: self.add_item())
        part.add(self.entry)

    def show_hint(self):
        today = self.day == datetime.date.today()
        day = f"{DAYS[self.day.weekday()]} {self.day.day} {MONTHS[self.day.month - 1]}"
        self.entry.set_placeholder_text("+ new, e.g. call mom 18:30" if today else f"+ new for {day}")

    def add_item(self):
        if self.todo.add(self.entry.get_text(), self.day, datetime.datetime.now()):
            self.entry.set_text("")
            self.changed()

    def changed(self):
        self.show_todo()
        self.show_calendar()

    def show_todo(self):
        self.show_hint()
        for child in self.list.get_children():
            self.list.remove(child)
        now = datetime.datetime.now()
        waiting = self.todo.open()
        self.left.set_text(f"{len(waiting)} left" if waiting else "all done" if self.todo.items else "")
        for item in waiting + [i for i in self.todo.items if i["done"]]:
            row = Gtk.Box(spacing=6)
            row.add(button("[x]" if item["done"] else "[ ]", lambda i=item: (self.todo.toggle(i), self.changed()),
                           hint="Not done" if item["done"] else "Done"))
            label = text(item["text"], *(("muted",) if item["done"] else ()), expand=True)
            label.set_tooltip_text(item["text"])
            if item["done"]:
                struck = Pango.AttrList()
                struck.insert(Pango.attr_strikethrough_new(True))
                label.set_attributes(struck)
            row.pack_start(label, True, True, 0)
            if item["at"] and not item["done"]:
                at = datetime.datetime.fromtimestamp(item["at"])
                far = at.date() != now.date()
                row.add(text(f"{DAYS[at.weekday()]} {at.day}" if far else f"{at:%H:%M}", "muted"))
                if at <= now:
                    styled(row, "late")
            row.add(button("×", lambda i=item: (self.todo.remove(i), self.changed()), hint="Delete"))
            self.list.add(row)
        if not self.todo.items:
            self.list.add(text("Nothing here yet. Enjoy it!", "muted"))
        self.list.show_all()
