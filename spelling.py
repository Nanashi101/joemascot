"""The red line under misspelled words, and corrections when you right-click one.

It uses Enchant, which GNOME's own programs use too, and follows the language you write in. Without a
dictionary for a language there are no red lines. For French and Arabic: sudo apt install hunspell-fr hunspell-ar
"""
import ctypes
import re

from cat import NAME, Gdk, GLib, Gtk, Pango
from language import language

CODES = {"English": ("en_US", "en_GB"), "French": ("fr_FR", "fr"), "Arabic": ("ar",), "Spanish": ("es_ES", "es"),
         "German": ("de_DE", "de"), "Italian": ("it_IT", "it"), "Portuguese": ("pt_PT", "pt_BR")}
WORD = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)*")
SKIP = re.compile(r"^\s*/\S+|\S*(?:://|@|[\w)]/\w|\w\.\w|_|\d)\S*")  # commands, links, addresses, code
WAIT = 250  # milliseconds after the last key
LONGEST = 20000


class Dictionaries:
    def __init__(self):
        self.open, self.known = {}, {}
        self.lib = None
        for name in ("libenchant-2.so.2", "libenchant-2-2.dll", "libenchant-2.dll", "/opt/homebrew/lib/libenchant-2.dylib"):
            try:
                self.lib = self.lib or ctypes.CDLL(name)
            except OSError:
                pass
        lib = self.lib
        if not lib:
            return
        pointer, text, size = ctypes.c_void_p, ctypes.c_char_p, ctypes.c_ssize_t
        for name, result, given in (("broker_init", pointer, []), ("broker_request_dict", pointer, [pointer, text]),
                                    ("dict_check", ctypes.c_int, [pointer, text, size]), ("dict_add", None, [pointer, text, size]),
                                    ("dict_suggest", ctypes.POINTER(text), [pointer, text, size, ctypes.POINTER(ctypes.c_size_t)]),
                                    ("dict_free_string_list", None, [pointer, ctypes.POINTER(text)])):
            function = getattr(lib, "enchant_" + name)
            function.restype, function.argtypes = result, given
        self.broker = lib.enchant_broker_init()

    def get(self, name):
        """The dictionary of a language, or None."""
        if name not in self.open:
            found = None
            for code in CODES.get(name, ()) if self.lib else ():
                found = found or self.lib.enchant_broker_request_dict(self.broker, code.encode())
            self.open[name] = found
        return self.open[name]

    def right(self, word, name):
        key = (word, name)
        if key not in self.known:
            raw = word.replace("’", "'").encode()
            self.known[key] = self.lib.enchant_dict_check(self.get(name), raw, len(raw)) <= 0  # below 0 is an error
        return self.known[key]

    def suggest(self, word, name):
        raw, count = word.replace("’", "'").encode(), ctypes.c_size_t()
        found = self.lib.enchant_dict_suggest(self.get(name), raw, len(raw), ctypes.byref(count))
        if not found:
            return []
        words = [found[i].decode("utf-8", "replace") for i in range(count.value)]
        self.lib.enchant_dict_free_string_list(self.get(name), found)
        return words[:5]

    def add(self, word, name):
        raw = word.replace("’", "'").encode()
        self.lib.enchant_dict_add(self.get(name), raw, len(raw))
        self.known.clear()

    def mistakes(self, text, cursor=-1):
        """[(start, end, language)] of the wrong words. The word you are still typing doesn't count."""
        found, start, whole = [], 0, language(text[:LONGEST])
        for line in text[:LONGEST].split("\n"):
            name = language(line) or whole
            names = [name] if name else ["English", "French"]  # too short to tell: right in one is right
            names = [n for n in names if self.get(n)]
            skip = [m.span() for m in SKIP.finditer(line)]
            for m in WORD.finditer(line):
                word, a, b = m[0], m.start(), m.end()
                if (len(word) < 2 or word.isupper() and word.lower() != word or word in (NAME, "Joe") or start + b == cursor
                        or any(x < b and a < y for x, y in skip)):
                    continue
                arabic = "\u0600" <= word[0] <= "\u06ff"
                use = [n for n in (["Arabic"] if arabic else names) if self.get(n) and (arabic or n != "Arabic")]
                if use and not any(self.right(word, n) for n in use):
                    found.append((start + a, start + b, use[0]))
            start += len(line) + 1
        return found


class Spelling:
    """Adds red lines to a Gtk.TextView or a Gtk.Entry."""
    books = None  # shared by all boxes

    def __init__(self, box):
        Spelling.books = Spelling.books or Dictionaries()
        self.box, self.timer, self.wrong, self.at = box, 0, [], None
        self.menu_open, self.on_menu_closed = False, lambda: None
        self.long = isinstance(box, Gtk.TextView)
        box.connect("populate-popup", self.opened)
        if not self.books.lib:
            return
        if self.long:
            self.buffer = box.get_buffer()
            self.tag = self.buffer.create_tag("wrong", underline=Pango.Underline.ERROR, underline_rgba=Gdk.RGBA(0.84, 0.1, 0.1, 1))
            self.buffer.connect("changed", self.later)
            self.buffer.connect("notify::cursor-position", self.later)
        else:
            box.connect("changed", self.later)
            box.connect("notify::cursor-position", self.later)
        box.connect("button-press-event", self.pressed)
        box.connect("popup-menu", lambda *_: setattr(self, "at", self.cursor()))
        box.connect("populate-popup", self.menu)
        box.connect("destroy", lambda *_: self.stop())

    def stop(self):
        if self.timer:
            GLib.source_remove(self.timer)
        self.timer = 0

    def later(self, *_):
        self.stop()
        self.timer = GLib.timeout_add(WAIT, self.check)

    def text(self):
        return self.buffer.get_text(*self.buffer.get_bounds(), True) if self.long else self.box.get_text()

    def cursor(self):
        return self.buffer.get_property("cursor-position") if self.long else self.box.get_position()

    def check(self):
        self.timer = 0
        text = self.text()
        self.wrong = self.books.mistakes(text, self.cursor() if self.box.has_focus() else -1)
        if self.long:
            self.buffer.remove_tag(self.tag, *self.buffer.get_bounds())
            for start, end, _ in self.wrong:
                self.buffer.apply_tag(self.tag, self.buffer.get_iter_at_offset(start), self.buffer.get_iter_at_offset(end))
        else:
            lines = Pango.AttrList()
            for start, end, _ in self.wrong:
                for line in (Pango.attr_underline_new(Pango.Underline.ERROR), Pango.attr_underline_color_new(55000, 6500, 6500)):
                    line.start_index, line.end_index = len(text[:start].encode()), len(text[:end].encode())
                    lines.insert(line)
            self.box.set_attributes(lines)
        return False

    # --- right click ----------------------------------------------------------
    def pressed(self, _box, event):
        if event.button == 3:
            if self.long:
                x, y = self.box.window_to_buffer_coords(Gtk.TextWindowType.TEXT, int(event.x), int(event.y))
                self.at = self.box.get_iter_at_location(x, y)[1].get_offset()
            else:
                layout, (left, _) = self.box.get_layout(), self.box.get_layout_offsets()
                index = layout.xy_to_index(int((event.x - left) * Pango.SCALE), 0)[1]
                self.at = len(self.text().encode()[:self.box.layout_index_to_text_index(index)].decode("utf-8", "ignore"))
        return False

    def opened(self, _box, menu):
        """An open menu takes the keyboard, which looks as if you had clicked away."""
        def closed(*_):
            self.menu_open = False
            self.on_menu_closed()
        self.menu_open = True
        menu.connect("hide", closed)

    def menu(self, _box, menu):
        if not isinstance(menu, Gtk.Menu) or self.at is None:
            return
        wrong = next((w for w in self.wrong if w[0] <= self.at <= w[1]), None)
        self.at = None
        if not wrong:
            return
        start, end, name = wrong
        word = self.text()[start:end]
        items = [(s, lambda *_, s=s: self.replace(start, end, word, s)) for s in self.books.suggest(word, name)]
        items = items or [("No suggestions", None)]
        items += [(f"Add \"{word}\" to the dictionary", lambda *_: (self.books.add(word, name), self.check())), (None, None)]
        for place, (label, action) in enumerate(items):
            item = Gtk.MenuItem(label=label) if label else Gtk.SeparatorMenuItem()
            item.connect("activate", action) if action else item.set_sensitive(False)
            menu.insert(item, place)
        menu.show_all()

    def replace(self, start, end, word, new):
        if self.text()[start:end] != word:
            return  # you typed on meanwhile
        if self.long:
            self.buffer.begin_user_action()
            self.buffer.delete(self.buffer.get_iter_at_offset(start), self.buffer.get_iter_at_offset(end))
            self.buffer.insert(self.buffer.get_iter_at_offset(start), new)
            self.buffer.end_user_action()
        else:
            self.box.delete_text(start, end)
            self.box.insert_text(new, start)
            self.box.set_position(start + len(new))
