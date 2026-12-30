"""Faces for people: a number becomes an animal, always the same one. Only the number is sent to others.

They are drawn by Joe's own code with another head, coat and nose, so everything he can do, they can do.
"""
import math
import random

from cat import INK, rgb
from face import Portrait
from visitor import Visitor

COATS = [tuple(map(rgb, pair)) for pair in (
    ("#F3E3C7", "#C98B4E"), ("#F6D9A8", "#A8622C"), ("#D9DDE3", "#7C8796"), ("#F7C9C0", "#D9786C"), ("#CFE3D0", "#5F9270"),
    ("#CFE0F2", "#5B86B8"), ("#E2D5F0", "#8B6BB5"), ("#FBF9F4", "#4A4C52"), ("#F4A661", "#FFF3E2"), ("#BFA58C", "#F1E4D3"),
    ("#F9E27D", "#D79A2B"), ("#BFE6E2", "#3F8F8B"))]
# The left ear, from the side of the head to its top. The right one is its mirror image.
EARS = {
    "cat": ((13, 19, 13, 11, 15, 4), (22, 7, 29, 11, 34, 16)),
    "bear": ((3, 22, 5, 5, 19, 5), (29, 5, 33, 11, 34, 16)),
    "bunny": ((15, 18, 10, -2, 20, -5), (30, -6, 33, 8, 34, 16)),
    "fox": ((8, 16, 5, 6, 7, -2), (19, 1, 29, 8, 34, 16)),
    "mouse": ((-3, 26, -4, 1, 15, 0), (29, -1, 36, 7, 34, 16)),
    "owl": ((13, 20, 12, 12, 9, 5), (18, 12, 27, 15, 34, 16)),
    "dog": ((17, 22, 25, 17, 34, 16),),
}
EARS["panda"], EARS["koala"] = EARS["bear"], EARS["mouse"]
KINDS = list(EARS)
PATTERNS = ("plain", "mask", "eye", "stripes", "crown", "freckles")


def describe(number):
    """What an avatar looks like. Never change the order in here: everybody's face would change."""
    chance = random.Random(f"joe avatar {number}")
    kind = KINDS[int(chance.random() * len(KINDS))]
    coat, second = COATS[int(chance.random() * len(COATS))]
    pattern = PATTERNS[int(chance.random() * len(PATTERNS))]
    cheeks = ("blush", "whiskers", "none")[int(chance.random() * 3)]
    if kind == "panda":
        coat, second, pattern = COATS[7][0], COATS[7][1], "panda"
    if kind == "fox":
        pattern = "mask"
    return {"kind": kind, "coat": coat, "second": second, "pattern": pattern, "cheeks": cheeks}


def choices(count=12):
    """Random numbers for avatars that all look different."""
    found, seen = [], set()
    while len(found) < count:
        number = random.SystemRandom().randrange(1, 2 ** 32)
        look = describe(number)
        if (look["kind"], look["coat"]) not in seen:
            seen.add((look["kind"], look["coat"]))
            found.append(number)
    return found


class Animal:
    """Another head for whoever is drawn by Cat.draw_joe. Set self.animal to describe(number) first."""

    def outline(self, cr):
        ears = EARS[self.animal["kind"]]
        cr.move_to(50, 92)
        cr.curve_to(18, 92, 4, 80, 5, 60)
        cr.curve_to(6, 46, 9, 36, 14, 28)
        for curve in ears:
            cr.curve_to(*curve)
        cr.curve_to(44, 13, 56, 13, 66, 16)
        points = [(14, 28)] + [p for c in ears for p in (c[0:2], c[2:4], c[4:6])]
        points = [(100 - x, y) for x, y in reversed(points)]  # the same way back on the other side
        for i in range(1, len(points), 3):
            cr.curve_to(*points[i], *points[i + 1], *points[i + 2])
        cr.curve_to(91, 36, 94, 46, 95, 60)
        cr.curve_to(96, 80, 82, 92, 50, 92)
        cr.close_path()

    def draw_coat(self, cr):
        look = self.animal
        kind, pattern = look["kind"], look["pattern"]
        self.outline(cr)
        cr.set_source_rgb(*look["coat"])
        cr.fill()
        cr.save()
        self.outline(cr)
        cr.clip()
        cr.set_source_rgb(*look["second"])

        def spot(x, y, w, h):
            cr.save()
            cr.translate(x, y)
            cr.scale(w, h)
            cr.new_sub_path()
            cr.arc(0, 0, 1, 0, 2 * math.pi)
            cr.restore()
            cr.fill()
        for side in (-1, 1):
            if kind in ("bear", "mouse", "koala"):
                spot(50 + side * 33, 13, 8, 8)
            elif kind == "panda":
                spot(50 + side * 33, 12, 17, 15)
            elif kind == "bunny":
                spot(50 + side * 27, 7, 4, 11)
            elif kind in ("cat", "fox", "owl"):
                cr.move_to(50 + side * 38, 7 if kind != "fox" else 3)
                cr.line_to(50 + side * 33, 24)
                cr.line_to(50 + side * 22, 17)
                cr.close_path()
                cr.fill()
        if pattern == "mask":
            for side in (-1, 1):
                spot(50 + side * 24, 82, 25, 21)
            spot(50, 92, 14, 9)
        elif pattern == "eye":
            spot(29, 58, 17, 17)
        elif pattern == "panda":
            for side in (-1, 1):
                spot(50 + side * 21, 60, 15, 14)
        elif pattern == "crown":
            spot(50, 14, 19, 26)
        elif pattern == "stripes":
            cr.set_line_width(5)
            for x, low in ((38, 32), (50, 38), (62, 32)):
                cr.move_to(x, 10)
                cr.line_to(50 + (x - 50) * 0.8, low)
                cr.stroke()
        elif pattern == "freckles":
            for x, y in ((40, 30), (50, 25), (60, 30), (45, 38), (56, 38)):
                spot(x, y, 2.3, 2.3)
        cr.restore()
        if kind == "dog":  # ears that hang beside the head
            for side in (-1, 1):
                cr.move_to(50 + side * 24, 18)
                cr.curve_to(50 + side * 44, 16, 50 + side * 52, 34, 50 + side * 46, 56)
                cr.curve_to(50 + side * 42, 62, 50 + side * 34, 52, 50 + side * 34, 40)
                cr.curve_to(50 + side * 34, 30, 50 + side * 32, 22, 50 + side * 24, 18)
                cr.close_path()
                cr.set_source_rgb(*look["second"])
                cr.fill_preserve()
                cr.set_source_rgb(*INK)
                cr.set_line_width(2.4)
                cr.stroke()

    def draw_cheek(self, cr):
        """The right one, x measured from the middle of the face."""
        cheeks = self.animal["cheeks"]
        if cheeks == "blush":
            cr.save()
            cr.translate(35, 70)
            cr.scale(5.5, 3.4)
            cr.arc(0, 0, 1, 0, 2 * math.pi)
            cr.restore()
            cr.set_source_rgba(0.93, 0.45, 0.45, 0.6)
            cr.fill()
        elif cheeks == "whiskers":
            cr.set_source_rgb(*INK)
            cr.set_line_width(1.5)
            for y in (67, 73):
                cr.move_to(30, y)
                cr.line_to(42, y - 2 + (y - 67) / 2)
                cr.stroke()

    def draw_mouth(self, cr):
        kind = self.animal["kind"]
        if kind != "owl":
            super().draw_mouth(cr)
        cr.set_source_rgb(*INK)
        if kind == "owl":
            cr.move_to(43, 67)
            cr.curve_to(47, 64, 53, 64, 57, 67)
            cr.line_to(50, 79)
            cr.close_path()
            cr.set_source_rgb(0.95, 0.65, 0.2)
            cr.fill_preserve()
            cr.set_source_rgb(*INK)
            cr.set_line_width(2)
            cr.stroke()
        elif kind != "cat":
            wide, high = (7, 8) if kind == "koala" else (4.6, 3.2)
            cr.save()
            cr.translate(50, 71 - high / 2)
            cr.scale(wide, high)
            cr.arc(0, 0, 1, 0, 2 * math.pi)
            cr.restore()
            cr.fill()


class Creature(Animal, Portrait):
    def __init__(self, number):
        self.animal = describe(number)
        super().__init__()


class Guest(Animal, Visitor):
    """Somebody you chat with comes over to your Joe with their message."""

    def __init__(self, home, number, name, text, left):
        self.animal = describe(number)
        super().__init__(home, name, text, left)
        self.message = f"{name}: {text}"
