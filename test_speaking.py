"""Tests for Joe's voice: python3 -m unittest test_speaking. They never make a sound."""
import os
import sys
import tempfile
import threading
import unittest
from unittest import mock

import gi
gi.require_version("Gtk", "3.0")

import assistant
import chat
import speaking
import window

FRENCH = next(name for name, voice in speaking.VOICES.items() if voice[0] == "French")


class Words(unittest.TestCase):
    def test_aloud(self):
        self.assertEqual(speaking.aloud("**Hello** you [1, 2] 😺\n\n- one: https://a.b/c\n```python\nx = 1\n```\n# Two\nsee [this](https://x.y)"),
                         ["Hello you.", "one:", "Two.", "see this."])
        self.assertEqual(speaking.aloud("3 * 4 = 12. C'est l'été !"), ["3 4 = 12. C'est l'été !"])
        self.assertEqual(speaking.aloud("😺 ..."), [])

    def test_voice_for(self):
        self.assertEqual(speaking.voice_for("Hello, how are you?"), "northern")
        self.assertEqual(speaking.voice_for("42"), "northern")
        self.assertEqual(speaking.voice_for("Je suis très fatigué et toi ?"), FRENCH)
        self.assertEqual(speaking.voice_for("مرحبا بك"), "clartts")
        self.assertIsNone(speaking.voice_for("Ich bin nicht müde, aber du bist es."))


@unittest.skipUnless(speaking.can_speak(), "his voices aren't installed")
class Voice(unittest.TestCase):
    def player(self, name):
        return [sys.executable, "-c", f"import sys; open({name!r}, 'wb').write(sys.stdin.buffer.read())"]

    def test_says_everything(self):
        done = threading.Event()
        with tempfile.NamedTemporaryFile() as out:
            speech = speaking.Speaking("northern", ["Hello.", "I am Joe."], lambda good: (self.assertTrue(good), done.set()), self.player(out.name))
            self.assertTrue(done.wait(20))
            self.assertGreater(os.path.getsize(out.name), 22050 * 2)  # more than a second
            self.assertEqual([process.poll() for process in speech.chain], [0, 0, 0])

    def test_quiet_at_once(self):
        ended = mock.Mock()
        speech = speaking.Speaking("northern", ["Hello. " * 200], ended, self.player("/dev/null"))
        speech.stop()
        for process in speech.chain:
            process.wait(3)
        ended.assert_not_called()


class Button(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for change in (mock.patch.object(speaking, "can_speak", lambda: self.voices), mock.patch.object(speaking, "possible", lambda: True),
                       mock.patch.object(speaking, "install"), mock.patch.object(speaking, "Speaking")):
            self.made = change.start()
            self.addCleanup(change.stop)
        self.voices = True
        talk = chat.Talk(assistant.Assistant(folder.name, "test.sock"), chat.Chats(folder.name), lambda: "", lambda question: [])
        self.window = window.Platform(talk, lambda line: None)
        self.addCleanup(self.window.destroy)
        self.window.chat["messages"] = [{"role": "user", "text": "Hi"}, {"role": "assistant", "text": "Hello you."}, {"role": "assistant", "text": "Bonjour à tous, je suis Joe."}]
        self.window.show_chat()

    def speakers(self):
        return [part for made in self.window.page.get_children() for part in made.get_children() if hasattr(part, "message")]

    def hints(self):
        return [made.get_tooltip_text() for made in self.speakers()]

    def test_one_at_a_time(self):
        self.assertEqual(self.hints(), ["Read it aloud"] * 2)  # not under your own words
        self.speakers()[0].clicked()
        self.assertEqual(self.made.call_args[0][:2], ("northern", ["Hello you."]))
        self.assertEqual(self.hints(), ["Be quiet", "Read it aloud"])
        self.speakers()[1].clicked()
        self.made.return_value.stop.assert_called_once()
        self.assertEqual(self.made.call_args[0][0], FRENCH)
        self.window.show_chat()  # drawn again, and it still knows
        self.assertEqual(self.hints(), ["Read it aloud", "Be quiet"])
        self.speakers()[1].clicked()
        self.assertEqual(self.hints(), ["Read it aloud"] * 2)
        self.assertEqual(self.made.call_count, 2)

    def test_quiet_when_you_leave(self):
        self.speakers()[0].clicked()
        self.window.open_chat(None)
        self.made.return_value.stop.assert_called_once()
        self.assertIsNone(self.window.speech)

    def test_asks_before_the_download(self):
        self.voices = False
        self.speakers()[0].clicked()
        self.assertIn("MB", self.window.status.get_text())
        speaking.install.assert_not_called()
        self.speakers()[1].clicked()
        self.assertEqual(self.window.getting_voices, "busy")
        self.made.assert_not_called()

    def test_trouble(self):
        self.made.side_effect = OSError
        self.speakers()[0].clicked()
        self.assertIn("lost my voice", self.window.status.get_text())
        self.assertEqual(self.hints(), ["Read it aloud"] * 2)


if __name__ == "__main__":
    unittest.main()
