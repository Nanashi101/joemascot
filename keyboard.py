"""An Arabic keyboard on the screen, with the letters where an Arabic keyboard has them.

While it is open, the real keys write Arabic too, by their place on the keyboard and not by what is printed on them.
So it works the same on a French, English or any other keyboard. "abc" gives the real keys their own letters back.
"""
from cat import Gdk, GLib, Gtk
from system import MAC, WINDOWS
from widget import button, icon_button, styled

# Each row: what the keys write, and what they write with Shift.
ROWS = (
    ("1 2 3 4 5 6 7 8 9 0 - =".split(), "! @ # $ % ^ & * ( ) _ +".split()),
    ("ض ص ث ق ف غ ع ه خ ح ج د".split(), "َ ً ُ ٌ لإ إ ' ÷ × ؛ « »".split()),
    ("ش س ي ب ل ا ت ن م ك ط ذ".split(), "ِ ٍ ] [ لأ أ ـ ، / : \" ّ".split()),
    ("ئ ء ؤ ر لا ى ة و ز ظ أ إ".split(), "~ ْ } { لآ آ ٱ , . ؟ ڤ گ".split()),
)
LAST = "آ ، . ؟".split()
# The same rows on the real keyboard: the numbers that the system gives to the places. The last row has only ten letters there.
if WINDOWS:
    PLACES = [*range(2, 14)], [*range(16, 28)], [*range(30, 41), 43], [*range(44, 54)]
    BESIDE_ONE = 41
elif MAC:
    PLACES = ([18, 19, 20, 21, 23, 22, 26, 28, 25, 29, 27, 24], [12, 13, 14, 15, 17, 16, 32, 34, 31, 35, 33, 30],
              [0, 1, 2, 3, 5, 4, 38, 40, 37, 41, 39, 42], [6, 7, 8, 9, 11, 45, 46, 43, 47, 44])
    BESIDE_ONE = 50
else:
    PLACES = [*range(10, 22)], [*range(24, 36)], [*range(38, 49), 51], [*range(52, 62)]
    BESIDE_ONE = 49
WRITES = {place: pair for places, row in zip(PLACES, ROWS) for place, pair in zip(places, zip(*row))}
WRITES[BESIDE_ONE] = WRITES[PLACES[2][11]]  # where an Arabic keyboard has this letter
SHIFTS = (Gdk.KEY_Shift_L, Gdk.KEY_Shift_R)
OTHERS = (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.MOD1_MASK | Gdk.ModifierType.MOD5_MASK | Gdk.ModifierType.SUPER_MASK
          | Gdk.ModifierType.META_MASK | (Gdk.ModifierType.MOD2_MASK if MAC else 0))  # MOD2 is Command on a Mac, Num Lock elsewhere


def place(event):
    """Which key it is, whatever is printed on it."""
    if WINDOWS:
        import ctypes
        return ctypes.windll.user32.MapVirtualKeyW(event.hardware_keycode, 0)
    return event.hardware_keycode


def shown(letters):
    """Vowel marks need something to sit on."""
    return "◌" + letters if "\u064b" <= letters <= "\u0652" else letters


class Keyboard(Gtk.Grid):
    """Writes into a text box, which keeps the cursor. target: a Gtk.Entry or a Gtk.TextView."""

    def __init__(self, target):
        super().__init__(column_homogeneous=True, row_spacing=3, column_spacing=3)
        self.target, self.shifted, self.held, self.keys, self.toggle = target, False, False, [], None
        styled(self, "keys")
        for y, (plain, second) in enumerate(ROWS):
            for x, pair in enumerate(zip(plain, second)):
                key = self.key(pair[0], lambda pair=pair: self.write(pair[self.shifted]))
                self.keys.append((key, pair))
                self.attach(key, x, y, 1, 1)
        y = len(ROWS)
        self.shift = Gtk.ToggleButton(label="⇧", can_focus=False, tooltip_text="Vowel marks and more signs, for one key. Or hold Shift")
        self.shift.connect("toggled", lambda *_: self.show_layer())
        self.attach(self.shift, 0, y, 1, 1)
        for x, sign in enumerate(LAST[:2], 1):
            self.attach(self.key(sign, lambda sign=sign: self.write(sign)), x, y, 1, 1)
        self.latin = Gtk.ToggleButton(label="abc", can_focus=False, tooltip_text="Your real keys write their own letters again")
        self.attach(self.latin, 3, y, 1, 1)
        self.attach(self.key("مسافة", lambda: self.write(" "), "Space"), 4, y, 4, 1)
        for x, sign in enumerate(LAST[2:], 8):
            self.attach(self.key(sign, lambda sign=sign: self.write(sign)), x, y, 1, 1)
        rub = icon_button("edit-clear-symbolic", self.rub_out, "Delete the letter before the cursor")
        rub.set_can_focus(False)
        self.attach(rub, 10, y, 2, 1)
        for child in [self, *self.get_children()]:
            child.set_direction(Gtk.TextDirection.LTR)  # the order of the keys, also on an Arabic computer
        target.connect("key-press-event", self.on_key)
        target.connect("key-release-event", self.on_release)
        target.connect("focus-out-event", lambda *_: self.hold(False))
        self.show_all()
        self.hide()
        self.set_no_show_all(True)

    @staticmethod
    def key(letters, action, hint=None):
        made = button(letters, action, hint=hint)
        made.set_can_focus(False)
        return made

    def write(self, letters):
        self.focus()
        if isinstance(self.target, Gtk.TextView):  # what is selected is replaced, as with a real keyboard
            self.target.get_buffer().delete_selection(True, True)
        else:
            self.target.delete_selection()
        self.target.emit("insert-at-cursor", letters)
        self.shift.set_active(False)

    def rub_out(self):
        self.focus()
        self.target.emit("backspace")

    def focus(self):
        if not self.target.is_focus():  # an entry would select everything, and the next letter would replace it
            getattr(self.target, "grab_focus_without_selecting", self.target.grab_focus)()

    # --- the real keys --------------------------------------------------------
    def on_key(self, _target, event):
        if event.keyval in (Gdk.KEY_k, Gdk.KEY_K) and event.state & Gdk.ModifierType.CONTROL_MASK and self.toggle:
            self.toggle.set_active(not self.toggle.get_active())
            return True
        if not self.get_visible() or self.latin.get_active():
            return False
        if event.keyval in SHIFTS:
            self.hold(True)
            return False
        pair = WRITES.get(place(event))
        if not pair or event.state & OTHERS:
            return False  # Enter, the arrows, Ctrl+C...
        second = bool(event.state & Gdk.ModifierType.SHIFT_MASK) or self.shift.get_active()
        self.press(pair)
        self.write(pair[second])
        return True

    def on_release(self, _target, event):
        if event.keyval in SHIFTS:
            self.hold(False)
        return False

    def press(self, pair):
        """Show for a moment which key it was, so that you learn where the letters are."""
        for key, its in self.keys:
            if its == pair:
                key.get_style_context().add_class("today")
                GLib.timeout_add(150, lambda key=key: key.get_style_context().remove_class("today"))

    def hold(self, held):
        self.held = held
        self.show_layer()
        return False

    def show_layer(self):
        shifted = self.shift.get_active() or self.held
        if shifted != self.shifted:
            self.shifted = shifted
            for key, pair in self.keys:
                key.set_label(shown(pair[shifted]))

    def switch(self):
        """The button that shows and hides it."""
        made = Gtk.ToggleButton(label="ع", can_focus=False, tooltip_text="Arabic keyboard, for the mouse and for your real keys (Ctrl+K)")
        made.get_accessible().set_name("Arabic keyboard")

        def toggled(_):
            self.set_visible(made.get_active())
            self.focus()
        made.connect("toggled", toggled)
        self.toggle = made
        return made
