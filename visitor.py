"""A friend's Joe on your screen: he hops over to yours, says his message and hops home."""
import hashlib
import time

from cat import BLUE, GREY, JOE_WIDTH, ORANGE, PINK, Cat, GLib, rgb

COATS = ((BLUE, GREY), (PINK, GREY), (rgb("#8A6A4F"), ORANGE), (rgb("#6F8F6B"), GREY), (rgb("#7A6FA8"), PINK))
SPEED, STAYS = 170, 12  # points a second; seconds


class Visitor(Cat):
    place_name = "visitor-place.json"  # never written
    sleepy_ever = False

    def __init__(self, home, name, text, left=lambda: None):
        self.words, self.left, self.leaving, self.leave_at, self.walk = "", left, False, 0, 0
        area = home.workarea(home.joe_x, home.joe_y)
        right_side = home.joe_x > area.x + area.width / 2
        self.door = area.x if right_side else area.x + area.width - JOE_WIDTH - 16
        self.goal = home.joe_x + (-1 if right_side else 1) * (JOE_WIDTH + 24)
        self.default_place = self.door, home.joe_y
        self.message = f"{name}'s Joe: {text}"
        self.patch = COATS[hashlib.sha256(name.encode()).digest()[0] % len(COATS)]
        super().__init__()
        self.set_title("visiting joe")
        self.sleepy, self.last = False, time.monotonic()
        self.walk = GLib.timeout_add(16, self.step)

    def gone(self):
        if self.walk:
            GLib.source_remove(self.walk)
            self.walk = 0
        self.left()

    def content(self):
        return self.words, ()

    def step(self):
        now = time.monotonic()
        passed, self.last = min(0.1, now - self.last), now
        aim = self.door if self.leaving else self.goal
        if abs(aim - self.joe_x) > 2:
            far = SPEED * passed if self.animate else 10000
            self.place(self.joe_x + max(-far, min(far, aim - self.joe_x)), self.joe_y)
            if not self.hopping() and self.animate:
                self.hop_began = now
            return True
        if self.leaving:
            self.walk = 0
            GLib.idle_add(self.destroy)
            return False
        if not self.words:
            self.words, self.leave_at = self.message, now + STAYS + len(self.message) / 20
            self.update_panel()
        elif now > self.leave_at:
            self.go_home()
        return True

    def go_home(self):
        self.words, self.leaving = "", True
        self.update_panel()

    def clicked(self, _target):
        if self.words:
            self.go_home()

    def menu_items(self):
        return [("Send him home", self.go_home)]
