"""Tests for listening: python3 -m unittest test_listening. They never use the real microphone."""
import array
import math
import sys
import unittest
from unittest import mock

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import GLib

import listening

SECOND = listening.RATE * 2


def tone(seconds, high=5000):
    return array.array("h", [int(high * math.sin(i / 5)) for i in range(int(listening.RATE * seconds))]).tobytes()


class Sound(unittest.TestCase):
    def test_loudness(self):
        self.assertEqual(listening.loudness(bytes(SECOND)), 0)
        self.assertGreater(listening.loudness(bytes(5 * SECOND) + tone(.3)), listening.QUIET)  # one word in a long silence
        self.assertEqual(listening.loudness(b""), 0)

    def test_cut_in_the_silence(self):
        at = listening.cut(tone(20) + bytes(SECOND) + tone(6))
        self.assertTrue(20 * SECOND <= at <= 21 * SECOND and at % 2 == 0, at / SECOND)

    def test_plain(self):
        self.assertEqual(listening.plain("language French<asr_text>Bonjour à tous."), "Bonjour à tous.")
        self.assertEqual(listening.plain("language None<asr_text>"), "")
        self.assertEqual(listening.plain("The language French is nice."), "The language French is nice.")


class Hearing(unittest.TestCase):
    def hear(self, sound, answers, stop=None, healthy=True):
        """A program that plays this sound takes the place of the microphone, and a list of answers that of the model."""
        loop, got, asked = GLib.MainLoop(), [], []

        def tell(words, finished, problem):
            got.append((words, finished, problem))
            if finished:
                loop.quit()

        def write(_self, piece):
            asked.append(len(piece) / SECOND)
            return answers[len(asked) - 1]
        code = f"import sys; sys.stdout.buffer.write(open({sound!r}, 'rb').read())"
        engine = mock.Mock(**{"poll.return_value": None if healthy else 1})
        with mock.patch.object(listening, "start_engine", return_value=engine), mock.patch.object(listening, "stop_engine") as stopped, \
                mock.patch.object(listening, "healthy", return_value=healthy), mock.patch.object(listening.Listening, "write", write):
            made = listening.Listening(tell, "/nowhere", [sys.executable, "-c", code])
            if stop:
                GLib.timeout_add(100, lambda: made.stop() or loop.quit())
            GLib.timeout_add_seconds(20, loop.quit)
            loop.run()
            self.assertTrue(stopped.called)  # the model never stays in the memory
            self.assertIsNotNone(made.microphone.poll())  # and the microphone is off
            self.assertEqual(len(made.sound), 0)
        return got, asked

    def setUp(self):
        import tempfile
        self.file = tempfile.NamedTemporaryFile()
        self.addCleanup(self.file.close)

    def sound(self, data):
        self.file.write(data)
        self.file.flush()
        return self.file.name

    def test_short(self):
        got, asked = self.hear(self.sound(tone(3)), ["language English<asr_text>Hello Joe."])
        self.assertEqual(got, [("Hello Joe.", False, ""), ("", True, "")])
        self.assertEqual(asked, [3])

    def test_long_comes_in_pieces(self):
        got, asked = self.hear(self.sound(tone(20) + bytes(SECOND) + tone(15)), ["One.", "Two."])
        self.assertEqual([words for words, _, _ in got], ["One.", "Two.", ""])
        self.assertAlmostEqual(sum(asked), 36)  # nothing is lost at the cut

    def test_silence_and_trouble(self):
        self.assertIn("heard nothing", self.hear(self.sound(bytes(3 * SECOND)), [])[0][0][2])
        self.assertIn("Try again", self.hear(self.sound(tone(1)), [])[0][0][2])  # the model failed
        self.assertIn("Try again", self.hear(self.sound(tone(1)), [], healthy=False)[0][0][2])

    def test_stop_says_nothing_more(self):
        self.assertEqual(self.hear("/dev/zero", [], stop=True)[0], [])


class Button(unittest.TestCase):
    """The big window, without showing it."""

    def setUp(self):
        import tempfile
        import assistant
        import brain
        import chat
        import window
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        ai = assistant.Assistant(folder.name, "test.sock")
        talk = chat.Talk(ai, chat.Chats(folder.name), lambda: "", lambda question: [])
        for change in (mock.patch.object(listening, "recorder", lambda: ["true"]), mock.patch.object(listening, "place", lambda ai: True),
                       mock.patch.object(brain, "can_hear", lambda folder: self.ears), mock.patch.object(brain, "get_ears", mock.Mock()),
                       mock.patch.object(listening, "Listening")):
            change.start()
            self.addCleanup(change.stop)
        self.ears, self.get_ears, self.listening = True, brain.get_ears, listening.Listening
        self.window = window.Platform(talk, lambda line: None)
        self.addCleanup(self.window.destroy)
        self.box = self.window.entry.get_buffer()

    def text(self):
        return self.box.get_text(*self.box.get_bounds(), False)

    def test_speaking(self):
        self.box.set_text("Hello.")
        self.window.microphone.clicked()
        self.assertIn("listening", self.window.status.get_text())
        self.window.said("My name is Sam.", False, "")
        self.window.said("And you?", False, "")
        self.assertEqual(self.text(), "Hello. My name is Sam. And you?")
        self.window.microphone.clicked()  # the second click says that you are done
        self.listening.return_value.finish.assert_called_once()
        self.assertFalse(self.window.microphone.get_sensitive())
        self.window.said("", True, "")
        self.assertTrue(self.window.microphone.get_sensitive())
        self.assertIsNone(self.window.listening)
        self.assertEqual(self.window.chat["messages"], [])  # nothing is sent before you have read it

    def test_closing_switches_the_microphone_off(self):
        self.window.microphone.clicked()
        self.window.stop_listening()
        self.listening.return_value.stop.assert_called_once()
        self.assertIsNone(self.window.listening)

    def test_asks_before_the_download(self):
        self.ears = False
        self.window.microphone.clicked()
        self.assertIn("1 GB", self.window.status.get_text())
        self.get_ears.assert_not_called()
        self.window.microphone.clicked()
        self.assertEqual(self.window.getting_ears, "busy")
        self.listening.assert_not_called()


class Room(unittest.TestCase):
    def test_the_brain_steps_aside(self):
        ai = mock.Mock(busy=False)
        with mock.patch.object(listening, "free_memory", side_effect=[500, 3000]):
            self.assertTrue(listening.place(ai))
        ai.stop.assert_called_once()
        ai = mock.Mock(busy=True)
        with mock.patch.object(listening, "free_memory", return_value=500):
            self.assertFalse(listening.place(ai))
        ai.stop.assert_not_called()


if __name__ == "__main__":
    unittest.main()
