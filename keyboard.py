"""An Arabic keyboard on the screen, with the letters where an Arabic keyboard has them."""
from cat import Gtk
from widget import button, icon_button, styled

# Each row: what the keys write, and what they write after Shift.
ROWS = (
    ("1 2 3 4 5 6 7 8 9 0 - :".split(), "١ ٢ ٣ ٤ ٥ ٦ ٧ ٨ ٩ ٠ ـ /".split()),
    ("ض ص ث ق ف غ ع ه خ ح ج د".split(), "َ ً ُ ٌ لإ إ ( ) « » ؛ !".split()),
    ("ش س ي ب ل ا ت ن م ك ط ذ".split(), "ِ ٍ ْ ّ لأ أ ٱ \" % * + =".split()),
    ("ئ ء ؤ ر لا ى ة و ز ظ أ إ".split(), "پ ڤ گ چ لآ آ @ # & ' [ ]".split()),
)
LAST = "آ ، . ؟".split()


def shown(letters):
    """Vowel marks need something to sit on."""
    return "◌" + letters if "\u064b" <= letters <= "\u0652" else letters


class Keyboard(Gtk.Grid):
    """Writes into a text box, which keeps the cursor. target: a Gtk.Entry or a Gtk.TextView."""

    def __init__(self, target):
        super().__init__(column_homogeneous=True, row_spacing=3, column_spacing=3)
        self.target, self.shifted, self.keys = target, False, []
        styled(self, "keys")
        for y, (plain, second) in enumerate(ROWS):
            for x, pair in enumerate(zip(plain, second)):
                key = self.key(pair[0], lambda pair=pair: self.write(pair[self.shifted]))
                self.keys.append((key, pair))
                self.attach(key, x, y, 1, 1)
        y = len(ROWS)
        self.shift = Gtk.ToggleButton(label="⇧", can_focus=False, tooltip_text="Vowel marks and more signs, for one key")
        self.shift.connect("toggled", self.on_shift)
        self.attach(self.shift, 0, y, 1, 1)
        for x, sign in enumerate(LAST[:2], 1):
            self.attach(self.key(sign, lambda sign=sign: self.write(sign)), x, y, 1, 1)
        self.attach(self.key("مسافة", lambda: self.write(" "), "Space"), 3, y, 5, 1)
        for x, sign in enumerate(LAST[2:], 8):
            self.attach(self.key(sign, lambda sign=sign: self.write(sign)), x, y, 1, 1)
        rub = icon_button("edit-clear-symbolic", self.rub_out, "Delete the letter before the cursor")
        rub.set_can_focus(False)
        self.attach(rub, 10, y, 2, 1)
        for child in [self, *self.get_children()]:
            child.set_direction(Gtk.TextDirection.LTR)  # the order of the keys, also on an Arabic computer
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

    def on_shift(self, toggle):
        self.shifted = toggle.get_active()
        for key, pair in self.keys:
            key.set_label(shown(pair[self.shifted]))

    def switch(self):
        """The button that shows and hides it."""
        made = Gtk.ToggleButton(label="ع", can_focus=False, tooltip_text="Arabic keyboard")
        made.get_accessible().set_name("Arabic keyboard")

        def toggled(_):
            self.set_visible(made.get_active())
            self.focus()
        made.connect("toggled", toggled)
        return made
