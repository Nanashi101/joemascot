"""Joe's big window: longer chats, with files and web search."""

import os

import brain
import listening
import look
import personality
import speaking
import web
from cat import Gdk, GLib, Gtk, Pango
from system import LINUX, show
from chat import MODES, read_file
from face import Face
from keyboard import Keyboard
from services import in_background
from spelling import Spelling
from widget import button, icon_button, styled, text

CSS = b"""
.joe.big { border: none; border-radius: 0; }
.joe .side { border-right: 1px solid #17181A; padding: 10px; }
.joe .side button { padding: 4px 6px; }
.joe .talk { padding: 14px 18px 70px 18px; }
.joe .mine { background: #F0EBDF; border-radius: 4px; padding: 8px 10px; }
.joe .his { padding: 8px 10px; }
.joe .foot { border-top: 1px solid #17181A; padding: 10px 12px; }
.joe .foot button, .joe .wide { padding: 4px 10px; }
.joe .foot button { border-color: #17181A; }
.joe button.main:hover label { color: #FFB224; }
.joe textview, .joe textview text { background: #FFFFFF; caret-color: #17181A; }
.joe .box { border: 1px solid #17181A; border-radius: 2px; background: #FFFFFF; }
.joe .keys button { border-color: #17181A; background: #FFFFFF; padding: 2px; min-height: 26px; }
.joe .keys button:hover, .joe .keys button:checked, .joe .keys button.today { background: #EE9A3A; }
.joe .keys label { font-size: 16px; }
.joe .warning { background: #D5433B; color: #FFFFFF; padding: 4px 8px; border-radius: 2px; }
.joe .joke { font-style: italic; color: #A0560A; }
.joe .quote { border-left: 3px solid #EE9A3A; padding: 2px 8px; }
.joe button.link label { color: #2458A6; }
.joe button:checked { background: #EE9A3A; }
.joe .foot button.recording { background: #D5433B; color: #FFFFFF; }
.joe .top { border-bottom: 1px solid #17181A; padding: 8px 12px; }
.joe .top button { padding: 2px 8px; border-color: #17181A; }
"""


def dress(window):
    """The look of the big windows, for the whole screen."""
    if not dress.done:
        dress.done = Gtk.CssProvider()
        dress.done.load_from_data(CSS + look.CSS)
        Gtk.StyleContext.add_provider_for_screen(window.get_screen(), dress.done, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)


dress.done = None


def light_up(box):
    """Dark or light, as you chose. Call it with the box that fills the window."""
    style = box.get_style_context()
    (style.add_class if look.is_dark() else style.remove_class)("dark")
    return True  # again at the next minute


def follow_the_sun(window, box):
    light_up(box)
    timer = GLib.timeout_add_seconds(60, light_up, box)
    window.connect("destroy", lambda *_: GLib.source_remove(timer))
    window.connect("show", lambda *_: light_up(box))


def before_space(where):
    """Is there a space or a new line just before this place in the text?"""
    where = where.copy()
    return where.backward_char() and where.get_char().isspace()


def right_to_left(words):
    return Pango.find_base_dir(words, -1) == Pango.Direction.RTL


class Platform(Gtk.Window):
    def __init__(self, talk, obey):
        super().__init__(title="Joe")
        self.speech, self.spoken = None, None  # the voice that is talking, and the message it reads
        self.getting_voices = None  # None, "asked" or "busy"
        self.listening, self.getting_ears = None, None  # None, "asked" or "busy"
        self.talk, self.obey, self.chat, self.live, self.sure = talk, obey, talk.chats.new(), None, None
        self.set_default_size(920, 660)
        dress(self)
        self.connect("delete-event", lambda *_: (self.stop_listening(), self.be_quiet(), self.hide(), self.on_leave(self.chat), self.on_close()) and True)
        self.connect("destroy", lambda *_: (self.stop_listening(), self.be_quiet()))
        self.connect("key-press-event", self.on_key)
        both = styled(Gtk.Box(), "joe", "big")
        self.add(both)
        both.pack_start(self.build_side(), False, False, 0)
        both.pack_start(self.build_talk(), True, True, 0)
        both.show_all()
        self.both = both
        follow_the_sun(self, both)

    def open_up(self, when=0):
        self.engine.set_label(web.engine().capitalize())  # the terminal may have changed it
        self.show_chats()
        self.show_chat()
        self.present_with_time(when)
        self.entry.grab_focus()

    def on_key(self, _window, event):
        if event.keyval == Gdk.KEY_n and event.state & Gdk.ModifierType.CONTROL_MASK:
            self.open_chat(None)
            return True
        return False

    # --- the list of chats ----------------------------------------------------
    def build_side(self):
        side = styled(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8), "side")
        side.set_size_request(230, -1)
        side.set_hexpand(False)  # the titles inside would ask for more
        side.add(button("New chat", lambda: self.open_chat(None), "main", "wide", hint="New chat (Ctrl+N)"))
        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        scroll.add(self.list)
        side.pack_start(scroll, True, True, 0)
        self.sarcasm = button("", self.switch_sarcasm, "wide", hint="Joe's remarks after an answer")
        side.pack_end(self.sarcasm, False, False, 0)
        side.pack_end(button("What Joe knows", self.show_memory, "wide", hint="Everything Joe remembers about you"), False, False, 0)
        side.pack_end(button("People", lambda: self.on_people(), "wide", hint="Global chat, and private chats with other people"), False, False, 0)
        self.look = button("", self.switch_look, "wide", hint="Light, dark, or dark when the sun is down")
        side.pack_end(self.look, False, False, 0)
        self.look.set_label(f"Look: {look.chosen()}")
        self.show_sarcasm()
        return side

    def switch_look(self):
        try:
            self.show_status(look.switch())
        except OSError:
            self.show_status("I couldn't save that. Is the disk full?")
        self.look.set_label(f"Look: {look.chosen()}")
        light_up(self.both)

    def show_sarcasm(self):
        self.sarcasm.set_label(f"Sarcasm: {'on' if personality.spoken() else 'off'}")

    def switch_sarcasm(self):
        try:
            self.show_status(personality.switch())
        except OSError:
            self.show_status("I couldn't save that. Is the disk full?")
        self.show_sarcasm()

    def show_memory(self):
        """Instead of the conversation, until you open a chat or ask something."""
        self.show_only(self.obey("/memory"))

    def show_only(self, words):
        """Something that isn't kept in the chat."""
        for child in self.page.get_children():
            child.destroy()
        self.live = None
        self.bubble("assistant", words)
        self.page.show_all()

    def show_chats(self):
        for child in self.list.get_children():
            child.destroy()
        for chat in self.talk.chats.all():
            row = Gtk.Box(spacing=2)
            made = button("", lambda c=chat: self.open_chat(c), hint=chat["title"])
            made.remove(made.get_child())
            made.add(text(chat["title"], expand=True))
            if chat["id"] == self.chat["id"]:
                styled(made, "chosen")
            row.pack_start(made, True, True, 0)
            sure = self.sure == chat["id"]
            row.add(button("Sure?" if sure else "×", lambda c=chat: self.delete(c), hint="Delete this chat"))
            self.list.add(row)
        self.list.show_all()

    def open_chat(self, chat):
        if not chat or chat["id"] != self.chat["id"]:
            self.be_quiet()
            self.on_leave(self.chat)
        # The one that is being answered lives in memory, so don't open an older copy of it.
        live = self.talk.chat
        self.chat = live if chat and live and live["id"] == chat["id"] else chat or self.talk.chats.new()
        self.sure = None
        self.show_chats()
        self.show_chat()
        self.entry.grab_focus()

    def delete(self, chat):
        if self.sure != chat["id"]:
            self.sure = chat["id"]
            self.show_chats()
            return
        if self.talk.chat and self.talk.chat["id"] == chat["id"]:
            self.talk.cancel()
        self.talk.chats.delete(chat)
        if chat["id"] == self.chat["id"]:
            self.chat = self.talk.chats.new()  # nothing to learn from what you threw away
        self.open_chat(self.chat)

    # --- the conversation -----------------------------------------------------
    def build_talk(self):
        side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.page = styled(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10), "talk")
        self.scroll.add(self.page)
        self.scroll.get_vadjustment().connect("changed", self.follow)
        self.at_end = True
        self.scroll.get_vadjustment().connect("value-changed", self.moved)
        stage = Gtk.Overlay()
        stage.add(self.scroll)
        self.reader = Face(64, "typing")  # looks over the edge of the box while you type
        self.reader.set_halign(Gtk.Align.END)
        self.reader.set_no_show_all(True)
        stage.add_overlay(self.reader)
        stage.set_overlay_pass_through(self.reader, True)
        side.pack_start(stage, True, True, 0)

        foot = styled(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6), "foot")
        self.files = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=4)
        self.files.set_no_show_all(True)
        foot.add(self.files)
        self.entry = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR, left_margin=8, right_margin=8, top_margin=6,
                                  bottom_margin=6, accepts_tab=False)
        self.entry.connect("key-press-event", self.on_entry_key)
        self.entry.get_buffer().connect("changed", self.on_typing)
        self.spelling = Spelling(self.entry)
        holder = styled(Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, height_request=64), "box")
        holder.add(self.entry)
        foot.add(holder)
        self.keyboard = Keyboard(self.entry)
        foot.add(self.keyboard)
        row = Gtk.Box(spacing=8)
        row.add(button("+ File", self.pick_files, hint="Text, code, CSV, PDF or Word"))
        self.web = Gtk.ToggleButton(label="Web search")
        self.web.set_tooltip_text("Look it up online. Only your question is sent. Or start it with /web_search")
        row.add(self.web)
        self.engine = button(web.engine().capitalize(), self.switch_engine,
                             hint="Click to switch between Wikipedia (free) and Tavily (the whole web)")
        row.add(self.engine)
        self.writing = Gtk.ToggleButton(label="Writing")
        self.writing.set_tooltip_text("Help with writing, using the guidelines and books in your library. Or start with /write")
        row.add(self.writing)
        self.web.connect("toggled", lambda b: b.get_active() and self.writing.set_active(False))
        self.writing.connect("toggled", lambda b: b.get_active() and self.web.set_active(False))
        row.add(button("Library", self.open_library, hint="Open the folder with your books, articles and guidelines"))
        row.add(self.keyboard.switch())
        self.microphone = icon_button("audio-input-microphone-symbolic", self.listen, "Speak, and Joe writes it down. Nothing leaves this computer")
        self.microphone.set_no_show_all(not listening.recorder())  # only where Joe can use it
        row.add(self.microphone)
        self.status = text("", "muted", expand=True)  # on its own line, and only when there is something to say
        self.status.set_no_show_all(True)
        foot.add(self.status)
        self.send_button = button("Send", self.send, "main", hint="Enter sends, Shift+Enter makes a new line")
        row.pack_end(self.send_button, False, False, 0)
        foot.add(row)
        side.pack_end(foot, False, False, 0)
        return side

    def moved(self, where):
        self.at_end = where.get_value() + where.get_page_size() >= where.get_upper() - 60

    def follow(self, where):
        """Stay at the end while Joe writes, unless you scrolled up to read."""
        if self.at_end:
            where.set_value(where.get_upper() - where.get_page_size())

    def bubble(self, role, words):
        made = styled(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4), "mine" if role == "user" else "his")
        made.add(text("You", "muted") if role == "user" else Face(48))
        label = Gtk.Label(label=words, wrap=True, selectable=True, can_focus=False, yalign=0,
                          xalign=1 if right_to_left(words) else 0, max_width_chars=1, hexpand=True)
        label.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        made.add(label)
        self.page.add(made)
        return made, label

    def show_chat(self):
        self.live, self.at_end = None, True
        for child in self.page.get_children():
            child.destroy()
        if not self.chat["messages"]:
            self.page.add(text("What's on your mind? You can add files, search the web, get help with writing,\nfind papers with\n/papers and a topic, or play a song with /music and its name.", "muted"))
        for message in self.chat["messages"]:
            made, _ = self.bubble(message["role"], message["text"])
            if message.get("remark"):
                made.add(styled(Gtk.Label(label=message["remark"], wrap=True, xalign=0), "muted"))
            if message.get("joke"):
                made.add(styled(Gtk.Label(label=message["joke"], wrap=True, selectable=True, can_focus=False, xalign=0), "joke"))
            if message.get("warning"):
                made.add(styled(Gtk.Label(label=message["warning"], wrap=True, selectable=True, can_focus=False, xalign=0), "warning"))
            if message.get("quote"):
                quote = Gtk.Label(label=f"The page itself says: {message['quote']}", wrap=True, selectable=True,
                                  can_focus=False, xalign=1 if right_to_left(message["quote"]) else 0)
                made.add(styled(quote, "quote"))
            for number, source in enumerate(message.get("sources", []), 1):
                link = button("", lambda url=source["url"]: self.visit(url), "link", hint=source["url"])
                link.remove(link.get_child())
                link.add(text(f"[{number}] {source['title']}", expand=True))
                made.add(link)
            if message["role"] == "assistant" and speaking.possible():
                made.add(self.speaker(message))
        if self.answering():
            made, self.live = self.bubble("assistant", self.talk.partial)
            self.live.face = made.get_children()[0]
            self.live.face.feel("humming" if self.talk.speaking else "thinking")
        self.page.show_all()
        self.show_files()
        self.show_status()
        self.on_typing()

    # --- Joe's voice ----------------------------------------------------------
    def speaker(self, message):
        made = icon_button("audio-volume-high-symbolic", lambda: self.read_aloud(message), "Read it aloud")
        made.set_halign(Gtk.Align.START)
        made.message = message
        self.show_speaker(made)
        return made

    def show_speaker(self, made):
        on = self.spoken is made.message
        made.get_image().set_from_icon_name("media-playback-stop-symbolic" if on else "audio-volume-high-symbolic", Gtk.IconSize.MENU)
        made.set_tooltip_text("Be quiet" if on else "Read it aloud")
        made.get_accessible().set_name("Be quiet" if on else "Read it aloud")

    def show_speakers(self):
        for made in self.page.get_children():
            for part in made.get_children() if isinstance(made, Gtk.Box) else ():
                if hasattr(part, "message"):
                    self.show_speaker(part)

    def read_aloud(self, message):
        """He only speaks when you ask for it. Click again to stop him."""
        again = self.spoken is message
        self.be_quiet()
        if again:
            return
        if not speaking.can_speak():
            self.get_voices()
            return
        name, parts = speaking.voice_for(message["text"]), speaking.aloud(message["text"])
        if not name or not parts:
            self.show_status("There is nothing to read aloud." if name else "I can only speak English, French and Arabic.")
            return
        if self.listening:
            self.show_status("I'm listening to you. Click the microphone first.")
            return

        def ended(good):
            def tell():
                if self.speech is mine:
                    self.be_quiet()
                    if not good:
                        self.show_status("Sorry, I lost my voice. Try again?")
                return False
            GLib.idle_add(tell)
        try:
            mine = self.speech = speaking.Speaking(name, parts, ended)
        except (OSError, ValueError):
            self.show_status("Sorry, I lost my voice. Try again?")
            return
        self.spoken = message
        self.show_speakers()

    def get_voices(self):
        if not self.getting_voices:
            self.getting_voices = "asked"
            self.show_status(f"To speak, I need my voices: another {speaking.ROOM} MB from Hugging Face and PyPI. Click the speaker again to get them.")
        elif self.getting_voices == "asked":
            self.getting_voices = "busy"
            self.show_status("Getting my voices...")
            tell = lambda words: GLib.idle_add(lambda: self.show_status(f"Getting my voices: {words.strip()}") and False)

            def done(ready):
                self.getting_voices = None
                self.show_status("I can speak now. Click the speaker again." if ready else
                                 "I couldn't get my voices. To see why, type this in a terminal: python3 speaking.py")
            in_background(lambda: speaking.install(tell) or True, done)

    def be_quiet(self):
        if self.speech:
            self.speech.stop()
        self.speech = self.spoken = None
        self.show_speakers()

    def visit(self, url):
        if url.startswith(("http://", "https://")):
            Gtk.show_uri_on_window(self, url, Gtk.get_current_event_time()) if LINUX else show(url)

    def switch_engine(self):
        try:
            said = web.switch()
        except OSError:
            said = "I couldn't save that. Is the disk full?"
        self.engine.set_label(web.engine().capitalize())
        self.show_status(said)

    # --- your voice -----------------------------------------------------------
    def listen(self):
        """Click to speak, and click again when you are done. What you said comes in the box, so that you can correct it first."""
        ai = self.talk.brain
        if self.listening:
            self.listening.finish()
            self.microphone.set_sensitive(False)
            self.show_status("Writing it down...")
        elif self.speech:  # or he would write down what he says himself
            self.be_quiet()
            self.listen()
        elif not brain.can_hear(ai.folder):
            self.get_ears(ai.folder)
        elif not listening.place(ai):
            self.show_status("I'm still answering. Speak to me in a moment." if ai.busy else
                             "There isn't enough free memory for me to listen. Close a few browser tabs and try again.")
        else:
            try:
                self.listening = listening.Listening(self.said, ai.folder)
            except OSError:
                self.show_status("I can't use the microphone.")
                return
            styled(self.microphone, "recording")
            self.show_status("I'm listening. Click the microphone again when you are done.")

    def stop_listening(self):
        """The microphone is never on while you can't see it."""
        if self.listening:
            self.listening.stop()
            self.said("", True, "")
            self.show_status()

    def said(self, words, finished, problem):
        if words:
            box = self.entry.get_buffer()
            box.delete_selection(True, True)
            here = box.get_iter_at_mark(box.get_insert())
            box.insert_at_cursor(("" if here.is_start() or before_space(here) else " ") + words)
        if finished:
            self.listening = None
            self.microphone.set_sensitive(True)
            self.microphone.get_style_context().remove_class("recording")
            self.show_status(problem or "Is this right? You can correct it before you send it.")
            self.entry.grab_focus()

    def get_ears(self, folder):
        if not self.getting_ears:
            self.getting_ears = "asked"
            self.show_status("To listen, I need another 1 GB from Hugging Face. Click the microphone again to get it.")
        elif self.getting_ears == "asked":
            self.getting_ears = "busy"
            self.show_status("Getting what I need to listen...")
            tell = lambda words: GLib.idle_add(lambda: self.show_status(f"Getting what I need to listen: {words.strip()}") and False)

            def done(ready):
                self.getting_ears = None
                self.show_status("I can listen now. Click the microphone and speak." if ready else "I couldn't get it. Are you online, and is there room on the disk?")
            in_background(lambda: brain.get_ears(folder, tell) or True, done)

    def open_library(self):
        folder = self.talk.library.folder
        os.makedirs(folder, exist_ok=True)
        Gtk.show_uri_on_window(self, GLib.filename_to_uri(folder), Gtk.get_current_event_time()) if LINUX else show(folder)

    def answering(self):
        return self.talk.chat is not None and self.talk.chat["id"] == self.chat["id"]

    def show_status(self, words=""):
        self.send_button.set_label("Stop" if self.answering() else "Send")
        self.status.set_text(words)
        self.status.set_visible(bool(words))
        self.status.set_tooltip_text(words)

    # --- files ----------------------------------------------------------------
    def pick_files(self):
        dialog = Gtk.FileChooserNative.new("Files for Joe", self, Gtk.FileChooserAction.OPEN, "Add", "Cancel")
        dialog.set_select_multiple(True)
        self.dialog = dialog  # keep it alive while it's open
        dialog.connect("response", lambda d, answer: answer == Gtk.ResponseType.ACCEPT and self.add_files(d.get_filenames()))
        dialog.show()

    def add_files(self, paths):
        chat = self.chat
        self.show_status("Opening...")

        def read():
            found, problems = [], []
            for path in paths:
                try:
                    found.append(read_file(path, tell=lambda words: GLib.idle_add(lambda: chat is self.chat and self.show_status(words) and False)))
                except ValueError as problem:
                    problems.append(str(problem))
            return found, problems

        def done(result):
            found, problems = result or ([], ["I couldn't open that."])
            for name, words in found:
                chat["files"] = [f for f in chat["files"] if f["name"] != name] + [{"name": name, "text": words}]
            if found and chat["messages"]:
                self.talk.keep(chat)
            if chat is self.chat:
                self.show_files()
                self.show_status(" ".join(problems))
        in_background(read, done)

    def show_files(self):
        for child in self.files.get_children():
            child.destroy()
        for file in self.chat["files"]:
            made = button(f"{file['name'][:28]}  ×", lambda f=file: self.drop(f), hint=f"Remove {file['name']}")
            self.files.add(made)
            made.show()
            made.get_parent().show()
        self.files.set_visible(bool(self.chat["files"]))

    def drop(self, file):
        self.chat["files"] = [f for f in self.chat["files"] if f is not file]
        if self.chat["messages"]:
            self.talk.keep(self.chat)
        self.show_files()

    # --- asking ---------------------------------------------------------------
    def on_typing(self, changed=None):
        """Joe reads along above the box, until you send it. While he answers, he is in the conversation."""
        if self.answering() or not self.entry.get_buffer().get_char_count():
            self.reader.hide()
            return
        self.reader.rise()
        if changed:
            self.reader.read_along()

    def on_entry_key(self, _entry, event):
        if event.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter) and not event.state & Gdk.ModifierType.SHIFT_MASK:
            if not self.answering():
                self.send()
            return True
        return False

    def send(self):
        if self.answering():
            self.talk.cancel()
            return
        self.be_quiet()
        words = self.entry.get_buffer()
        line = words.get_text(*words.get_bounds(), False).strip()
        if not line:
            return
        command = line.startswith("/") and not MODES.match(line)
        done = self.obey(line) if command or not (self.web.get_active() or self.writing.get_active() or MODES.match(line)) else None
        if done and command and "\n" not in done:  # "Playing: ..." doesn't belong in the conversation
            words.set_text("")
            self.show_status(done)
            return
        if done and line.lower().startswith("/friend"):  # your secret code must not end up in a saved chat
            words.set_text("")
            self.show_only(done)
            return
        if done:
            self.talk.add(self.chat, "user", line, skip=True)
            self.talk.add(self.chat, "assistant", done, skip=True)
        elif not self.talk.ask(self.chat, line, self.heard, self.web.get_active(), self.writing.get_active()):
            self.show_status("Type a question too." if not self.talk.busy() else "I'm still answering something else.")
            return
        words.set_text("")
        self.show_chats()
        self.show_chat()

    def heard(self, words, finished):
        if finished:
            self.show_chats()
            self.show_chat()
            self.on_answer()
        elif self.live and self.answering():
            self.live.face.feel("humming" if self.talk.speaking else "thinking")
            self.live.set_text(words)
            self.live.set_xalign(1 if right_to_left(words) else 0)

    def on_leave(self, chat):
        """For desktop Joe, who thinks about the chat you leave."""

    def on_people(self):
        """For desktop Joe, who opens the window with other people."""

    def on_close(self):
        """For desktop Joe, who keeps a copy of your chats."""

    def on_answer(self):
        """For desktop Joe, who mentions it when you are doing something else."""
