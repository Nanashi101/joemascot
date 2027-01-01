"""Joe's face inside a window: he reads along while you type, thinks, and hums while he writes."""
import math
import time

from cat import FLOOR, JOE_WIDTH, SCAN, STATES, Cat, GLib, Gtk, Tween

FRAME = 60  # milliseconds between pictures; the AI needs the processor more than he does
MOODS = ("still", "typing", "thinking", "humming", "asleep", "glad")


class Portrait:
    """Joe without a window of his own, drawn by the same code as the real one."""
    draw_joe, draw_eye, outline, draw_coat, draw_cheek = Cat.draw_joe, Cat.draw_eye, Cat.outline, Cat.draw_coat, Cat.draw_cheek
    draw_bubble, flipped, glad = Cat.draw_bubble, False, False
    hop_began = -9.0
    patch, sulky = Cat.patch, False

    def __init__(self):
        self.state = "working"
        for name, value in STATES["working"].items():
            setattr(self, name, Tween(value))
        self.look, self.look_y = Tween(0), Tween(0)

    def draw_mouth(self, cr):
        state, self.state = self.state, "working" if self.state == "done" else self.state  # he hums with his mouth closed
        Cat.draw_mouth(self, cr)
        self.state = state

    def slot(self):
        return 0

    def scare(self):
        return None

    def happy(self):
        return self.glad

    def breath(self, seconds=3.6):
        return math.sin(2 * math.pi * time.monotonic() / seconds) if self.state == "sleep" else 0


class Face(Gtk.DrawingArea):
    def __init__(self, size, mood="still", who=None, name="Joe", tight=False):
        """size is the width of his head. Beside it is room for thoughts and notes, unless it is tight.
        who: a Creature from avatars.py instead of Joe."""
        super().__init__(halign=Gtk.Align.START, valign=Gtk.Align.END)
        self.size, self.joe, self.mood, self.timer, self.name = size, who or Portrait(), "", 0, name
        self.step, self.up, self.began = 0, Tween(1), time.monotonic()
        self.animate = Gtk.Settings.get_default().get_property("gtk-enable-animations")
        self.set_has_window(False)  # so what lies under him can still be clicked and selected
        self.set_size_request(int(size * (1.1 if mood == "typing" or tight else 1.75)), int(size * 1.05))
        self.get_accessible().set_name(name)
        self.connect("draw", self.on_draw)
        self.connect("map", lambda *_: self.run())
        self.connect("unmap", lambda *_: self.stop())
        self.feel(mood)

    def feel(self, mood):
        if mood == self.mood:
            return
        self.mood, self.began = mood, time.monotonic()
        self.joe.state = {"humming": "done", "asleep": "sleep"}.get(mood, "working")  # humming with his eyes closed
        self.joe.glad = mood == "glad"
        self.joe.lid.to(0 if mood == "asleep" else 1, 0.3)
        self.joe.stretch.to(0.9 if mood == "asleep" else 1, 0.3)
        if mood == "glad" and self.animate:
            self.joe.hop_began = time.monotonic()
        self.joe.look.to(4 if mood == "thinking" else 0, 0.3)
        self.joe.look_y.to({"thinking": -4, "typing": 3}.get(mood, 0), 0.3)
        self.set_tooltip_text({"thinking": f"{self.name} is thinking", "humming": f"{self.name} is writing"}.get(mood, self.name))
        self.run()

    # --- while you type -------------------------------------------------------
    def rise(self):
        """Come up from behind the line, once."""
        if not self.get_visible():
            self.up = Tween(0 if self.animate else 1)
            self.up.to(1, 0.3)
            self.show()

    def read_along(self):
        """One letter further: his eyes step along the line and jump back."""
        self.step = (self.step + 1) % len(SCAN)
        self.joe.look.to(1.3 * SCAN[self.step], 0.07)
        self.run()

    # --- drawing --------------------------------------------------------------
    def moving(self):
        return (self.mood in ("thinking", "humming") and self.animate
                or time.monotonic() - self.joe.hop_began < 0.4
                or any(t.moving for t in (self.up, self.joe.look, self.joe.look_y, self.joe.lid, self.joe.stretch)))

    def run(self):
        self.queue_draw()
        if not self.timer and self.get_mapped():
            self.timer = GLib.timeout_add(FRAME, self.tick)

    def stop(self):
        if self.timer:
            GLib.source_remove(self.timer)
        self.timer = 0

    def tick(self):
        if self.mood == "thinking" and self.animate:  # looks up, from one side to the other
            self.joe.look.to(4 if (time.monotonic() - self.began) % 3.2 < 1.6 else -4, 0.5)
        self.queue_draw()
        if self.moving():
            return True
        self.timer = 0
        return False

    def on_draw(self, _widget, cr):
        t = time.monotonic() - self.began if self.animate else 0.4
        height = self.get_allocated_height()
        scale = self.size / 60
        cr.translate(0, height + (1 - self.up.value) * height)
        cr.scale(scale, scale)
        cr.save()
        lean = 0
        if self.mood == "humming":  # swaying to his own tune
            lean = 0.09 * math.sin(2 * math.pi * t / 1.5)
        elif self.mood == "thinking":
            lean = 0.05
        cr.translate(JOE_WIDTH / 2 + 1, -2)
        cr.rotate(lean)
        cr.translate(-JOE_WIDTH / 2, -FLOOR)
        self.joe.draw_joe(cr)
        cr.restore()
        if self.mood == "thinking":
            self.draw_thought(cr, t)
        elif self.mood == "humming":
            self.draw_tune(cr, t)
        return True

    def ink(self):
        """The colour of the words around him, so that his thoughts show in the dark too."""
        color = self.get_style_context().get_color(self.get_state_flags())
        return color.red, color.green, color.blue

    def draw_thought(self, cr, t):
        """Three bubbles that grow away from his head, one after the other."""
        for i, (x, y, r) in enumerate(((66, -30, 3), (76, -39, 4.5), (90, -50, 6.5))):
            strength = 0.25 + 0.75 * max(0, math.sin(2 * math.pi * (t / 1.6 - i / 6)))
            cr.new_sub_path()
            cr.arc(x, y, r, 0, 2 * math.pi)
            cr.set_source_rgba(*self.ink(), strength)
            cr.fill()

    def draw_tune(self, cr, t):
        """Two notes floating up."""
        for i in range(2):
            way = (t / 2.2 + i / 2) % 1
            x, y = 66 + 20 * way + 3 * math.sin(6 * way), -14 - 34 * way
            cr.set_source_rgba(*self.ink(), math.sin(math.pi * way))
            cr.save()
            cr.translate(x, y)
            cr.rotate(-0.35)
            cr.scale(4.2, 3.1)
            cr.arc(0, 0, 1, 0, 2 * math.pi)
            cr.restore()
            cr.fill()
            cr.set_line_width(1.7)
            cr.move_to(x + 3.6, y - 0.5)
            cr.line_to(x + 3.6, y - 14)
            cr.curve_to(x + 5, y - 10, x + 9, y - 10, x + 8.5, y - 5)
            cr.stroke()
