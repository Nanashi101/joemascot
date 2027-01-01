"""The window for Global and private chats. What happens behind it is in people.py."""
import time

import avatars
import nostr
from cat import GLib, Gtk, Pango
from face import Face
from keyboard import Keyboard
from people import GLOBAL, LONGEST, NAME_LENGTH, random_name, tag
from widget import button, styled, text
from window import dress, follow_the_sun, right_to_left

NOTICE = ("Global is public. Everyone can read what you write there, and it can't be taken back for sure. Strangers will see "
          "this name and avatar, and when you are here, so don't use your full name. Private chats are encrypted. The relays "
          "that pass everything on can see your internet address.")
SHOWN = 120  # messages on the page


class Meeting(Gtk.Window):
    def __init__(self, people):
        super().__init__(title="Joe: people")
        self.people, self.at, self.faces, self.picked, self.offer = people, GLOBAL, {}, 0, []
        self.sure, self.waiting, self.drafts = None, 0, {}
        self.set_default_size(900, 640)
        dress(self)
        self.connect("notify::is-active", lambda *_: self.is_active() and self.seen())
        self.connect("delete-event", lambda *_: self.hide() or True)
        both = styled(Gtk.Box(), "joe", "big")
        self.add(both)
        both.pack_start(self.build_side(), False, False, 0)
        self.stack = Gtk.Stack()
        both.pack_start(self.stack, True, True, 0)
        self.stack.add_named(self.build_talk(), "talk")
        self.stack.add_named(self.build_profile(), "profile")
        both.show_all()
        follow_the_sun(self, both)
        GLib.timeout_add_seconds(2, self.live)

    def open_up(self, when=0, at=None):
        self.people.start()
        if at:
            self.at = at
        self.changed("all")
        self.stack.set_visible_child_name("talk" if self.people.joined() else "profile")
        if not self.people.joined():
            self.show_profile()
        self.present_with_time(when)
        (self.entry if self.people.joined() else self.name).grab_focus()

    def watching(self, at):
        return self.get_visible() and self.is_active() and self.at == at and self.stack.get_visible_child_name() == "talk"

    def seen(self):
        """You look at this window again, so what is open in it isn't new any more."""
        if self.people.friends.get(self.at, {}).get("new") and self.watching(self.at):
            self.changed(self.at)

    # --- the left side --------------------------------------------------------
    def build_side(self):
        side = styled(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8), "side")
        side.set_size_request(250, -1)
        side.set_hexpand(False)
        self.mine = Gtk.Box(spacing=8)
        side.add(self.mine)
        self.search = Gtk.Entry(placeholder_text="Find a name, #code or npub1...", max_length=80)
        self.search.connect("changed", lambda *_: self.show_list())
        side.add(self.search)
        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        scroll.add(self.list)
        side.pack_start(scroll, True, True, 0)
        self.state = text("", "muted")
        side.pack_end(self.state, False, False, 0)
        return side

    def person(self, who, more="", action=None):
        """A row with a face and a name."""
        name, avatar = self.people.about(who)
        row = Gtk.Box(spacing=8)
        face = Face(30, "still", avatars.Creature(avatar), name, tight=True)
        self.faces.setdefault(who, []).append(face)
        row.add(face)
        names = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER)
        names.add(text(name, expand=True))
        names.add(text(more or tag(who), "muted", expand=True))
        row.pack_start(names, True, True, 0)
        made = button(None, action or (lambda: self.go(who)), hint=f"{name} {tag(who)}")
        made.add(row)
        if who == self.at:
            styled(made, "today")
        return made

    def show_list(self):
        for child in self.list.get_children():
            child.destroy()
        self.faces = {who: [f for f in faces if f.get_mapped()] for who, faces in self.faces.items()}
        people = self.people
        if not people.joined():
            return
        asked = self.search.get_text()
        if asked.strip():
            found = people.find(asked)
            self.list.add(text(f"Found {len(found)}" if found else "Nobody found", "muted"))
            for who in found:
                self.list.add(self.person(who, f"{tag(who)}  {'online' if people.present(who) else 'offline'}"))
            self.list.show_all()
            return
        here = people.here()
        everybody = button(f"Global ({len(here) + 1} online)", lambda: self.go(GLOBAL), "wide", hint="Everybody who is connected")
        self.list.add(styled(everybody, "today") if self.at == GLOBAL else everybody)
        chats = sorted(people.friends, key=lambda w: -max([m["at"] for m in people.friends[w]["messages"]] or [0]))
        if chats:
            self.list.add(text("Private", "muted"))
        for who in chats:
            friend = people.friends[who]
            more = {"asks": "wants to talk", "asked": "asked, no answer yet"}.get(friend["state"]) or (
                f"{friend['new']} new" if friend["new"] else "online" if people.present(who) else "offline")
            self.list.add(self.person(who, more))
        others = [who for who in here if who not in people.friends]
        self.list.add(text("Online now" if others else "Nobody else is here right now.", "muted"))
        for who in others[:100]:
            self.list.add(self.person(who))
        self.list.show_all()

    # --- the conversation -----------------------------------------------------
    def build_talk(self):
        side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.head = styled(Gtk.Box(spacing=8), "top")
        side.pack_start(self.head, False, False, 0)
        self.scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.page = styled(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6), "talk")
        self.scroll.add(self.page)
        self.at_end, where = True, self.scroll.get_vadjustment()
        where.connect("changed", lambda w: self.at_end and w.set_value(w.get_upper() - w.get_page_size()))
        where.connect("value-changed", lambda w: setattr(self, "at_end", w.get_value() + w.get_page_size() >= w.get_upper() - 60))
        side.pack_start(self.scroll, True, True, 0)
        foot = Gtk.Box(spacing=8)
        self.entry = Gtk.Entry(max_length=LONGEST, hexpand=True)
        self.entry.connect("activate", lambda *_: self.send())
        self.entry.connect("changed", self.on_typing)
        self.reader = Face(34, "typing", avatars.Creature(0), "You")
        self.reader.set_no_show_all(True)
        foot.pack_start(self.entry, True, True, 0)
        foot.add(self.reader)
        self.keyboard = Keyboard(self.entry)
        foot.add(self.keyboard.switch())
        foot.add(button("Send", self.send, "main"))
        both = styled(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8), "foot")
        both.add(foot)
        both.add(self.keyboard)
        side.pack_end(both, False, False, 0)
        self.note = text("", "muted")
        self.note.set_margin_start(12)
        side.pack_end(self.note, False, False, 4)
        return side

    def go(self, who):
        self.drafts[self.at] = self.entry.get_text()
        self.at, self.sure, self.at_end = who, None, True
        self.stack.set_visible_child_name("talk")
        self.entry.set_text(self.drafts.pop(who, ""))
        self.note.set_text("")
        self.people.opened(who)
        self.changed("all")
        self.entry.grab_focus()

    def show_head(self):
        for child in self.head.get_children():
            child.destroy()
        people, who = self.people, self.at
        if who == GLOBAL:
            self.head.pack_start(text("Global: everybody can read this", expand=True), True, True, 0)
            self.entry.set_placeholder_text("Say something to everybody")
        else:
            name, avatar = people.about(who)
            face = Face(40, "still" if people.present(who) else "asleep", avatars.Creature(avatar), name)
            self.faces.setdefault(who, []).append(face)
            self.head.add(face)
            names = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER)
            names.add(text(name, expand=True))
            code = Gtk.Label(label=nostr.to_code(who), xalign=0, selectable=True, can_focus=False, ellipsize=Pango.EllipsizeMode.MIDDLE,
                             max_width_chars=1, hexpand=True)
            names.add(styled(code, "muted"))
            self.head.pack_start(names, True, True, 0)
            state = people.friends.get(who, {}).get("state")
            if state == "asks":
                self.head.add(button("Accept", lambda: people.accept(who), "main"))
            for words, action in (("Delete", people.forget), ("Block", people.block)):
                if words == "Block" or state:
                    self.head.add(button("Sure?" if self.sure == words else words, lambda w=words, a=action: self.certain(w, a, who)))
            self.entry.set_placeholder_text(f"Only {name} can read this")
        self.head.show_all()

    def certain(self, words, action, who):
        if self.sure != words:
            self.sure = words
            self.show_head()
            return
        self.at, self.sure = GLOBAL, None
        action(who)

    def bubble(self, who, words, at, again):
        """again: the same person as in the message before, so without the face."""
        made = styled(Gtk.Box(spacing=8), "mine" if who == self.people.me else "his")
        name, avatar = self.people.about(who)
        if again:
            made.set_margin_top(0)
            made.add(Gtk.Box(width_request=36))
        else:
            face = Face(36, "still", avatars.Creature(avatar), name, tight=True)
            face.set_valign(Gtk.Align.START)
            self.faces.setdefault(who, []).append(face)
            made.add(face)
        both = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        if not again:
            day = "%H:%M" if time.localtime(at)[:3] == time.localtime()[:3] else "%d/%m %H:%M"
            top = Gtk.Box(spacing=8)
            who_said = text(f"{name} {tag(who)}" if who != self.people.me else f"{name} (you)")
            if who != self.people.me and self.at == GLOBAL:
                link = button(None, lambda: self.go(who), "link", hint=f"Talk to {name} in private")
                link.add(who_said)
                who_said = link
            top.add(who_said)
            top.add(text(time.strftime(day, time.localtime(at)), "muted"))
            both.add(top)
        label = Gtk.Label(label=words, wrap=True, selectable=True, can_focus=False, yalign=0,
                          xalign=1 if right_to_left(words) else 0, max_width_chars=1, hexpand=True)
        label.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        both.add(label)
        made.pack_start(both, True, True, 0)
        self.page.add(made)

    def show_page(self):
        for child in self.page.get_children():
            child.destroy()
        people, who = self.people, self.at
        if who == GLOBAL:
            messages = [(m["who"], m["text"], m["at"]) for m in people.room]
            empty = "It's quiet. Say hello, or invite somebody with a Joe of their own."
        else:
            messages = [(people.me if m["me"] else who, m["text"], m["at"]) for m in people.friends.get(who, {}).get("messages", [])]
            empty = "Your first message is a question: they can accept it or block you. Until then you can send three."
        if not messages:
            self.page.add(text(empty, "muted"))
        before, when = None, 0
        for one, words, at in messages[-SHOWN:]:
            self.bubble(one, words, at, one == before and at - when < 300)
            before, when = one, at
        self.page.show_all()

    def send(self):
        words = self.entry.get_text()
        if not words.strip():
            return
        if not self.people.online():
            self.note.set_text("Not connected yet. Your message is still here.")
            return
        self.at_end = True
        sent = self.people.say(words) if self.at == GLOBAL else self.people.tell(self.at, words)
        if sent:
            self.entry.set_text("")
            self.note.set_text("")
        else:
            self.note.set_text("Wait until they accept your question.")
        self.changed(self.at)
        for face in self.faces.get(self.people.me, [])[-1:]:
            self.cheer(face)

    def on_typing(self, *_):
        if self.entry.get_text():
            self.reader.rise()
            self.reader.read_along()
            self.people.typing(None if self.at == GLOBAL else self.at)
        else:
            self.reader.hide()

    @staticmethod
    def cheer(face):
        """A hop and a smile, for a moment."""
        face.feel("glad")
        GLib.timeout_add(1200, lambda: face.get_mapped() and face.feel("still") and False)

    # --- your profile ---------------------------------------------------------
    def build_profile(self):
        page = styled(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12), "talk")
        page.add(text("Who are you?"))
        row = Gtk.Box(spacing=12)
        self.big = Gtk.Box()
        row.add(self.big)
        self.name = Gtk.Entry(max_length=NAME_LENGTH, placeholder_text="A name for others to see", valign=Gtk.Align.CENTER, width_chars=24)
        self.name.connect("changed", lambda *_: self.preview and self.preview.read_along())
        self.name.connect("activate", lambda *_: self.join())
        self.preview = None
        row.add(self.name)
        page.add(row)
        self.grid = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=6, min_children_per_line=4, homogeneous=True)
        page.add(self.grid)
        row = Gtk.Box(spacing=8)
        row.add(button("Other animals", self.shuffle, "wide", hint="Twelve new ones"))
        self.join_button = button("Join", self.join, "main", "wide")
        row.add(self.join_button)
        self.leave_button = button("Leave for good", self.leave, "wide", hint="Off the list. Your private chats and your code are deleted")
        row.pack_end(self.leave_button, False, False, 0)
        page.add(row)
        self.code = Gtk.Label(xalign=0, selectable=True, can_focus=False, wrap=True, max_width_chars=1, hexpand=True)
        self.code.set_line_wrap_mode(Pango.WrapMode.CHAR)
        page.add(self.code)
        page.add(styled(Gtk.Label(label=NOTICE, wrap=True, xalign=0, max_width_chars=1, hexpand=True), "muted"))
        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        scroll.add(page)
        return scroll

    def show_profile(self):
        people = self.people
        self.sure = None
        self.name.set_text(people.name or random_name())
        self.join_button.set_label("Save" if people.joined() else "Join")
        self.leave_button.set_label("Leave for good")
        self.leave_button.set_visible(people.joined())
        self.code.set_text(f"Your code, for friends who look for you:\n{nostr.to_code(people.me)}" if people.joined() else "")
        self.picked = people.avatar if people.joined() else 0
        self.shuffle()
        self.stack.set_visible_child_name("profile")

    def shuffle(self):
        for child in self.grid.get_children():
            child.destroy()
        self.offer = avatars.choices(12)
        self.picked = self.picked or self.offer[0]
        for number in self.offer:
            face = Face(56, "still", avatars.Creature(number), avatars.describe(number)["kind"], tight=True)
            made = button(None, lambda n=number: self.pick(n), hint=avatars.describe(number)["kind"])
            made.add(face)
            made.connect("enter-notify-event", lambda _b, _e, f=face: self.cheer(f))
            self.grid.add(made)
        self.grid.show_all()
        self.pick(self.picked)

    def pick(self, number):
        self.picked = number
        for child in self.big.get_children():
            child.destroy()
        self.preview = Face(84, "still", avatars.Creature(number), "You", tight=True)
        self.big.add(self.preview)
        self.big.show_all()
        self.cheer(self.preview)

    def join(self):
        if not self.people.join(self.name.get_text(), self.picked):
            self.name.grab_focus()
            return
        self.go(self.at)

    def leave(self):
        if self.sure != "leave":
            self.sure = "leave"
            self.leave_button.set_label("Sure? This can't be undone")
            return
        self.at = GLOBAL
        self.people.leave()
        self.show_profile()
        self.show_list()

    # --- what changes by itself -----------------------------------------------
    def show_mine(self):
        for child in self.mine.get_children():
            child.destroy()
        if self.people.joined():
            row = self.person(self.people.me, f"{tag(self.people.me)}  edit", self.show_profile)
            self.mine.pack_start(row, True, True, 0)
            self.reader.joe = avatars.Creature(self.people.avatar)
        self.mine.show_all()

    def changed(self, what):
        """Draw again, at most a few times a second however much arrives."""
        if what == "mood":
            self.live()
        elif self.get_visible() or what == "all":
            self.dirty = getattr(self, "dirty", set()) | {what}
            if not self.waiting:
                self.waiting = GLib.timeout_add(120, self.redraw)

    def redraw(self):
        self.waiting, what, self.dirty = 0, self.dirty, set()
        if self.watching(self.at):
            self.people.opened(self.at)
        if "all" in what:
            self.show_mine()
        self.show_list()
        if "all" in what or self.at in what or (self.at == GLOBAL and "room" in what):
            self.show_head()
            self.show_page()
        elif "list" in what and self.at == GLOBAL:
            self.show_page()  # somebody has another name or face now
        self.live()
        return False

    def live(self):
        """The faces follow what people do: writing, here, or asleep because they are gone."""
        if not self.get_visible():
            return True
        people = self.people
        names = []
        for who, faces in self.faces.items():
            writing = people.writing(who)
            if writing and who != people.me and self.at in (GLOBAL, who):
                names.append(people.about(who)[0])
            mood = "humming" if writing else "still" if who == people.me or people.present(who) else "asleep"
            for face in faces:
                try:
                    if face.mood != "glad" and face.get_mapped():
                        face.feel(mood)
                except (RuntimeError, AttributeError):
                    pass  # gone already
        if names:
            self.note.set_text(f"{', '.join(sorted(set(names))[:3])} {'is' if len(set(names)) == 1 else 'are'} writing...")
        elif self.note.get_text().endswith("writing..."):
            self.note.set_text("")
        self.state.set_text("" if not people.joined() else "Connected" if people.online() else "Connecting...")
        return True
