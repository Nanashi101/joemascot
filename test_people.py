"""Tests for Global and private chats. They bring their own relay, so they need no internet."""
import base64
import hashlib
import json
import os
import queue
import socket
import struct
import tempfile
import threading
import time
import unittest

import nostr
import people

h = bytes.fromhex


class Post:
    """A small relay: keeps events, and passes them on to whoever asked for them."""

    def __init__(self):
        self.door = socket.create_server(("127.0.0.1", 0))
        self.url = f"ws://127.0.0.1:{self.door.getsockname()[1]}"
        self.events, self.guests, self.guard = [], [], threading.Lock()
        threading.Thread(target=self.open, daemon=True).start()

    def open(self):
        while True:
            try:
                link = self.door.accept()[0]
            except OSError:
                return
            threading.Thread(target=self.serve, args=(link,), daemon=True).start()

    @staticmethod
    def fits(e, wish):
        return (e["kind"] in wish["kinds"] and e["created_at"] >= wish.get("since", 0)
                and all(any(t[0] == name[1:] and t[1] in values for t in e["tags"]) for name, values in wish.items() if name[0] == "#"))

    @staticmethod
    def pass_on(link, name, e):
        data = json.dumps(["EVENT", name, e]).encode()
        try:
            link.sendall(b"\x81" + (bytes([len(data)]) if len(data) < 126 else b"\x7e" + struct.pack(">H", len(data))) + data)
        except OSError:
            pass

    def serve(self, link):
        stream, wishes = link.makefile("rb"), {}
        key = ""
        while True:
            line = stream.readline().strip()
            if not line:
                break
            if line.lower().startswith(b"sec-websocket-key"):
                key = line.split(b":")[1].strip().decode()
        proof = base64.b64encode(hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()
        link.sendall(f"HTTP/1.1 101 Switching Protocols\r\nSec-WebSocket-Accept: {proof}\r\n\r\n".encode())
        with self.guard:
            self.guests.append((link, wishes))
        try:
            while True:
                head = stream.read(2)
                size = head[1] & 127
                size = struct.unpack(">H", stream.read(2))[0] if size == 126 else size
                mask, data = stream.read(4), stream.read(size)
                if head[0] & 15 != 1:
                    continue
                message = json.loads(bytes(b ^ mask[i % 4] for i, b in enumerate(data)))
                with self.guard:
                    if message[0] == "REQ":
                        wishes[message[1]] = message[2]
                        for e in self.events:
                            if self.fits(e, message[2]):
                                self.pass_on(link, message[1], e)
                    else:
                        e = message[1]
                        if not 20000 <= e["kind"] < 30000:
                            self.events.append(e)
                        for other, wanted in self.guests:
                            for name, wish in wanted.items():
                                if self.fits(e, wish):
                                    self.pass_on(other, name, e)
        except (OSError, IndexError, struct.error):
            pass


class Protocol(unittest.TestCase):
    def test_official_signatures(self):
        """From BIP-340."""
        key = h("B7E151628AED2A6ABF7158809CF4F3C762E7160F38B4DA56A784D9045190CFEF")
        who = h("DFF1D77F2A671C5F36183726DB2341BE58FEAE1DA2DECED843240F7B502BA659")
        words = h("243F6A8885A308D313198A2E03707344A4093822299F31D0082EFA98EC4E6C89")
        signed = h("6896BD60EEAE296DB48A229FF71DFE071BDE413E6D43F917DC8DCF8C78DE33418906D11AC976ABCCB20B091292BFF4EA897EFCB639EA871CFA95F6DE339E4B0A")
        self.assertEqual(nostr.public(key), who)
        self.assertEqual(nostr.sign(key, words, h("00" * 31 + "01")), signed)
        self.assertTrue(nostr.verify(who, words, signed))
        self.assertFalse(nostr.verify(who, words[:-1] + b"!", signed))

    def test_encryption(self):
        a, b, c = nostr.new_key(), nostr.new_key(), nostr.new_key()
        secret = nostr.shared(a, nostr.public(b))
        self.assertEqual(secret, nostr.shared(b, nostr.public(a)))
        for text in ("a", "سلام 🐱", "x" * 5000):
            packed = nostr.encrypt(secret, text)
            self.assertEqual(nostr.decrypt(secret, packed), text)
        self.assertEqual([nostr.padded(n) for n in (1, 32, 33, 65, 257, 1000)], [32, 32, 64, 96, 320, 1024])
        raw = bytearray(base64.b64decode(packed))
        raw[50] ^= 1
        for other, wrong in ((secret, base64.b64encode(raw).decode()), (nostr.shared(c, nostr.public(b)), packed)):
            with self.assertRaises(ValueError):
                nostr.decrypt(other, wrong)

    def test_codes(self):
        code, who = "npub10elfcs4fr0l0r8af98jlmgdh9c8tcxjvz9qkw038js35mp4dma8qzvjptg", "7e7e9c42a91bfef19fa929e5fda1b72e0ebc1a4c1141673e2794234d86addf4e"
        self.assertEqual((nostr.to_code(who), nostr.from_code(code), nostr.from_code("nostr:" + code)), (code, who, who))
        self.assertIsNone(nostr.from_code(code[:-1] + "q"))

    def test_forged(self):
        key, other = nostr.new_key(), nostr.new_key()
        e = nostr.event(key, 42, "hi")
        self.assertTrue(nostr.genuine(e))
        for change in ({"content": "bye"}, {"pubkey": nostr.public(other).hex()}, {"tags": "no"}, {"id": "00" * 32}):
            self.assertFalse(nostr.genuine({**e, **change}))
        to = nostr.public(other).hex()
        _, envelope = nostr.wrap(key, to, 14, "psst")
        self.assertEqual(nostr.unwrap(other, envelope)["content"], "psst")
        self.assertNotIn(nostr.public(key).hex(), json.dumps(envelope))
        self.assertIsNone(nostr.unwrap(key, envelope))
        # Mallory seals a letter that claims to be from somebody else.
        letter = {"pubkey": nostr.public(key).hex(), "created_at": 1, "kind": 14, "tags": [["p", to]], "content": "send money"}
        letter["id"] = nostr.event_id(letter)
        mallory = nostr.new_key()
        sealed = nostr.event(mallory, 13, nostr.encrypt(nostr.shared(mallory, h(to)), json.dumps(letter)))
        self.assertIsNone(nostr.unwrap(other, nostr.event(mallory, 1059, nostr.encrypt(nostr.shared(mallory, h(to)), json.dumps(sealed)), [["p", to]])))


class Meetings(unittest.TestCase):
    def setUp(self):
        self.post, self.todo = Post(), queue.Queue()
        self.folder = tempfile.TemporaryDirectory()
        self.everybody = []
        self.addCleanup(self.folder.cleanup)
        self.addCleanup(lambda: ([p.stop() for p in self.everybody], self.post.door.close()))

    def person(self, name, join=True):
        made = people.People(os.path.join(self.folder.name, name + ".json"), self.todo.put, relays=(self.post.url,))
        self.everybody.append(made)
        if join:
            made.join(name, 7)
        return made

    def until(self, true, seconds=15):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            for one in self.everybody:
                one.tick()
            if true():
                return
            try:
                self.todo.get(timeout=0.02)()
            except queue.Empty:
                pass
        self.fail("it never happened")

    def settle(self, seconds=0.4):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            try:
                self.todo.get(timeout=0.02)()
            except queue.Empty:
                pass

    def test_nothing_before_joining(self):
        quiet = self.person("quiet", join=False)
        quiet.start()
        quiet.tick()
        self.assertEqual((quiet.relays, quiet.say("hi"), quiet.join(" ", 1), self.post.guests), ([], False, False, []))

    def test_joining_right_after_each_other(self):
        """Ada's sign of life was over before Bo listened, so she has to give another one."""
        ada = self.person("ada")
        self.until(ada.online)
        self.settle()
        bo = self.person("bo")
        self.until(lambda: ada.here() == [bo.me] and bo.here() == [ada.me])

    def test_global(self):
        ada, bo = self.person("ada"), self.person("bo")
        self.until(lambda: ada.here() == [bo.me] and bo.here() == [ada.me])
        ada.say("Hello\u202e everybody")
        self.until(lambda: bo.room)
        self.assertEqual((bo.room[0]["who"], bo.room[0]["text"], bo.about(ada.me)), (ada.me, "Hello everybody", ("ada", 7)))
        late = self.person("late")
        self.until(lambda: late.room and late.find("AD") == [ada.me] and bo.me in late.known)
        self.assertEqual((late.find("#" + bo.me[:6]), late.find(nostr.to_code(bo.me)), late.find("nobody")), ([bo.me], [bo.me], []))
        bo.leave()
        self.until(lambda: bo.me not in ada.here())
        self.assertFalse(os.path.exists(bo.path))

    def test_private(self):
        ada, bo, eve = self.person("ada"), self.person("bo"), self.person("eve")
        self.until(lambda: len(ada.here()) == 2 and bo.online() and eve.online())
        self.assertEqual([ada.tell(bo.me, f"Hi {i}") for i in range(4)], [True, True, True, False])
        self.until(lambda: len(bo.friends.get(ada.me, {}).get("messages", [])) == 3)
        self.assertEqual((bo.friends[ada.me]["state"], ada.friends[bo.me]["state"], eve.friends), ("asks", "asked", {}))
        bo.tell(ada.me, "Hey!")  # an answer is a yes
        self.until(lambda: ada.friends[bo.me]["messages"][-1]["text"] == "Hey!")
        self.assertEqual((bo.friends[ada.me]["state"], ada.friends[bo.me]["state"], ada.friends[bo.me]["new"]), ("friend", "friend", 1))
        for i in range(12):  # a friend may write fast
            ada.tell(bo.me, f"quick {i}")
        self.until(lambda: len(bo.friends[ada.me]["messages"]) == 16)
        self.assertFalse("quick" in json.dumps(self.post.events), "readable on the relay")
        self.assertEqual([m["text"] for m in bo.friends[ada.me]["messages"][-12:]], [f"quick {i}" for i in range(12)])
        to_bo = json.dumps([e for e in self.post.events if e["kind"] == 1059 and ["p", bo.me] in e["tags"]])
        self.assertFalse(ada.me in to_bo, "the envelope shows who sent it")
        bo.typing(ada.me)
        self.until(lambda: ada.writing(bo.me))
        # Started again: everything is still there, and the relay's copies aren't new.
        bo.stop()
        again = self.person("bo", join=False)
        again.start()
        self.until(again.online)
        self.settle()
        self.assertEqual((again.me, len(again.friends[ada.me]["messages"]), again.friends[ada.me]["new"]), (bo.me, 16, bo.friends[ada.me]["new"]))
        ada.tell(bo.me, "still there?")
        self.until(lambda: len(again.friends[ada.me]["messages"]) == 17)
        if os.name == "posix":
            self.assertEqual(os.stat(ada.path).st_mode & 0o777, 0o600)

    def test_block_and_flood(self):
        ada, pest = self.person("ada"), self.person("pest")
        self.until(lambda: ada.here() and pest.online())
        for i in range(12):
            pest.say(f"buy {i}")
        self.until(lambda: len(ada.room) == people.FLOOD)
        self.settle()
        self.assertEqual(len(ada.room), people.FLOOD)
        ada.block(pest.me)
        pest.tell(ada.me, "why?")
        pest.beat()
        self.settle(0.6)
        self.assertEqual((ada.room, ada.friends, ada.here()), ([], {}, []))

    def test_broken_file(self):
        path = os.path.join(self.folder.name, "x.json")
        with open(path, "w") as f:
            f.write('{"key": "12"')
        made = people.People(path, self.todo.put)
        self.assertFalse(made.joined())
        self.assertTrue(os.path.exists(path + ".broken"))


class ArabicKeyboard(unittest.TestCase):
    def test_it_has_the_whole_alphabet(self):
        from keyboard import LAST, ROWS
        keys = [k for row in ROWS for k in row[0]] + LAST
        self.assertEqual(set("ابتثجحخدذرزسشصضطظعغفقكلمنهويءآأإؤئىة") - set("".join(keys)), set())
        self.assertEqual([(len(a), len(b)) for a, b in ROWS], [(12, 12)] * 4)
        self.assertEqual(set("\u064b\u064c\u064d\u064e\u064f\u0650\u0651\u0652") - set("".join(k for row in ROWS for k in row[1])), set())

    def test_it_writes_at_the_cursor(self):
        from cat import Gtk
        from keyboard import Keyboard
        for box in (Gtk.Entry(), Gtk.TextView()):
            words = box if isinstance(box, Gtk.Entry) else box.get_buffer()

            def now():
                return words.get_text() if box is words else words.get_text(*words.get_bounds(), False)
            window = Gtk.Window()
            window.add(box)
            box.grab_focus()
            keys = Keyboard(box)
            by_name = {pair[0]: key for key, pair in keys.keys}
            for letter in "سلم":
                by_name[letter].clicked()
            box.emit("move-cursor", Gtk.MovementStep.LOGICAL_POSITIONS, -1, False)
            by_name["ا"].clicked()
            self.assertEqual(now(), "سلام")
            keys.shift.set_active(True)
            by_name["ض"].clicked()
            self.assertEqual((now(), keys.shift.get_active(), by_name["ض"].get_label()), ("سلا\u064eم", False, "ض"))
            box.select_region(0, -1) if box is words else box.emit("select-all", True)
            by_name["لا"].clicked()
            self.assertEqual(now(), "لا")  # what was selected is replaced

    def test_the_real_keys(self):
        from types import SimpleNamespace
        from unittest import mock
        import keyboard
        from cat import Gdk, Gtk
        self.assertEqual(sorted(map(len, keyboard.PLACES)), [10, 12, 12, 12])
        self.assertEqual(len(keyboard.WRITES), 47)  # no place is there twice
        if keyboard.WINDOWS:
            self.assertEqual(keyboard.place(SimpleNamespace(hardware_keycode=0x20)), 57)  # the space bar
        window, box = Gtk.Window(), Gtk.Entry()
        window.add(box)
        keys = keyboard.Keyboard(box)
        toggle, q, shift = keys.switch(), keyboard.PLACES[1][0], Gdk.ModifierType.SHIFT_MASK

        def press(place, state=0, keyval=0):
            with mock.patch.object(keyboard, "place", lambda event: event.hardware_keycode):
                return keys.on_key(box, SimpleNamespace(hardware_keycode=place, state=Gdk.ModifierType(state), keyval=keyval))
        self.assertFalse(press(q))  # the keyboard is closed
        self.assertTrue(press(0, Gdk.ModifierType.CONTROL_MASK, Gdk.KEY_k))
        self.assertTrue(toggle.get_active() and press(q) and press(q, shift))
        self.assertEqual(box.get_text(), "ض\u064e")
        lit = keys.keys[12][0].get_style_context()
        self.assertTrue(lit.has_class("today"))
        end = time.monotonic() + 5
        while lit.has_class("today") and time.monotonic() < end:
            Gtk.main_iteration_do(False)
        self.assertFalse(lit.has_class("today"))  # only for a moment
        self.assertFalse(press(q, Gdk.ModifierType.CONTROL_MASK) or press(9999))
        press(0, 0, Gdk.KEY_Shift_L)
        self.assertEqual(keys.keys[12][0].get_label(), "◌\u064e")
        keys.on_release(box, SimpleNamespace(keyval=Gdk.KEY_Shift_L))
        self.assertEqual(keys.keys[12][0].get_label(), "ض")
        keys.latin.set_active(True)
        self.assertFalse(press(q))


class Faces(unittest.TestCase):
    def test_avatars_stay_the_same(self):
        import avatars
        self.assertEqual([avatars.describe(n)["kind"] for n in (1, 2, 3, 5, 6, 8)], ["koala", "owl", "bunny", "cat", "fox", "panda"])
        self.assertEqual(len(set(avatars.choices(12))), 12)

    def test_they_can_do_what_joe_can(self):
        import cairo
        import avatars
        from face import Tween
        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 100, 120)
        for number in range(40):
            one, drawn = avatars.Creature(number), set()
            for state, glad, lid in (("working", False, 1), ("done", False, 1), ("sleep", False, 0), ("working", True, 1)):
                one.state, one.glad, one.lid = state, glad, Tween(lid)
                cr = cairo.Context(surface)
                cr.set_operator(cairo.OPERATOR_CLEAR)
                cr.paint()
                cr.set_operator(cairo.OPERATOR_OVER)
                one.draw_joe(cr)
                surface.flush()
                drawn.add(bytes(surface.get_data()))
            self.assertGreaterEqual(len(drawn), 3)


if __name__ == "__main__":
    unittest.main()
