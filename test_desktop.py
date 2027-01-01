"""Run with: python3 -m unittest"""
import datetime
import json
import os
import sys
import tempfile
import time
import unittest

import me

me.ME.update(name="Sam", city="Rabat", country="MA")

import services
from services import Pomodoro, Todo, describe_weather, parse

NOW = datetime.datetime(2026, 12, 30, 15, 0)
TODAY = NOW.date()


class ToDo(unittest.TestCase):
    def check(self, line, text, when, day=TODAY):
        got, at = parse(line, day, NOW)
        self.assertEqual((got, at and datetime.datetime.fromtimestamp(at)), (text, when))

    def test_times(self):
        day = datetime.date(2027, 1, 2)
        self.check("  buy   milk ", "buy milk", None)
        self.check("call mom 18:30", "call mom", datetime.datetime(2026, 12, 30, 18, 30))
        self.check("at 9h05 gym", "gym", datetime.datetime(2026, 12, 31, 9, 5))  # already past today
        self.check("dentist", "dentist", datetime.datetime(2027, 1, 2, 9, 0), day)
        self.check("dentist at 14:15", "dentist", datetime.datetime(2027, 1, 2, 14, 15), day)
        self.check("score was 25:70", "score was 25:70", None)
        self.check("اتصل بأمي 18:30", "اتصل بأمي", datetime.datetime(2026, 12, 30, 18, 30))

    def test_list_is_saved_and_reminds(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "deep", "todo.json")
            todo = Todo(path)
            for line in ("milk", "late 18:30", "soon 16:00"):
                self.assertTrue(todo.add(line, TODAY, NOW))
            self.assertFalse(todo.add("  ", TODAY, NOW))
            self.assertEqual([i["text"] for i in todo.open()], ["soon", "late", "milk"])
            todo = Todo(path)
            four = NOW.replace(hour=16).timestamp()
            self.assertEqual(todo.due(four - 1), [])
            soon = todo.due(four)[0]
            todo.later(soon, four)
            self.assertEqual((todo.due(four), todo.due(four + 600)), ([], [soon]))
            todo.toggle(soon)
            todo.remove(todo.open()[-1])
            self.assertEqual([(i["text"], i["done"]) for i in Todo(path).items], [("late", False), ("soon", True)])

    def test_broken_list_is_kept(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "todo.json")
            with open(path, "w") as f:
                f.write("[oops")
            self.assertEqual(Todo(path).items, [])
            self.assertTrue(os.path.exists(path + ".broken"))


class PomodoroTimer(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = os.path.join(folder.name, "deep", "pomodoro.json")
        self.now = NOW.timestamp()

    def run_for(self, pomo, seconds):
        said = []
        for _ in range(0, seconds, 30):
            self.now += 30
            said.append(pomo.tick(self.now))
        return [line for line in said if line]

    def test_chosen_lengths_and_quotes(self):
        pomo = Pomodoro(self.path)
        pomo.choose(self.now, focus=45, rest=10)
        self.assertEqual(pomo.remaining(self.now), 45 * 60)
        pomo.toggle(self.now)
        self.assertIn(pomo.line, services.STARTS)
        self.assertEqual(self.run_for(pomo, 44 * 60), [])
        said = self.run_for(pomo, 60)
        self.assertTrue(said[0].startswith("45 minutes done, Sam! Rest 10. ") and said[0].endswith(services.WINS))
        self.assertEqual((pomo.label(self.now), pomo.remaining(self.now)), ("Break, 1 today", 600))
        self.assertTrue(self.run_for(pomo, 600)[0].startswith("Break over, Sam. "))
        self.assertEqual((pomo.phase, pomo.remaining(self.now)), ("work", 45 * 60))

    def test_giving_up(self):
        pomo = Pomodoro()
        pomo.reset(self.now)
        self.assertEqual(pomo.line, "")  # nothing was started
        pomo.toggle(self.now)
        self.run_for(pomo, 12 * 60)
        pomo.toggle(self.now)  # pausing is fine
        self.assertIn(pomo.line, services.STARTS)
        pomo.reset(self.now)
        self.assertTrue(pomo.line.startswith("12 of 25 minutes, Sam? ") and pomo.line.endswith(services.QUITS))
        self.assertEqual((pomo.days, pomo.remaining(self.now)), ({}, 25 * 60))

    def test_progress_is_saved(self):
        pomo = Pomodoro(self.path)
        pomo.choose(self.now, focus=30, rest=15)
        pomo.toggle(self.now)
        self.run_for(pomo, 30 * 60 + 15 * 60 + 600)
        back = Pomodoro(self.path)  # Joe was killed, and comes back the next day
        self.assertEqual((back.focus, back.rest, back.phase, back.running(), back.remaining(self.now + 86400)),
                         (30, 15, "work", False, 20 * 60))
        self.assertEqual(back.days, {"2026-12-30": [1, 30]})

    def test_sleeping_laptop_is_not_focus(self):
        pomo = Pomodoro()
        pomo.toggle(self.now)
        self.run_for(pomo, 60)
        self.now += 8 * 3600
        self.assertIsNone(pomo.tick(self.now))
        self.assertEqual(pomo.remaining(self.now), 24 * 60)

    def test_break_can_change_while_paused(self):
        pomo = Pomodoro(self.path)
        pomo.phase, pomo.left, pomo.rest = "rest", 800, 15
        pomo.choose(self.now, rest=5)
        self.assertEqual(pomo.remaining(self.now), 300)

    def test_broken_file_is_kept(self):
        os.makedirs(os.path.dirname(self.path))
        for bad in ("[oops", "[]", '{"days": 3}'):
            with open(self.path, "w") as f:
                f.write(bad)
            self.assertEqual(Pomodoro(self.path).remaining(0), 25 * 60)
            self.assertTrue(os.path.exists(self.path + ".broken"))


class Commands(unittest.TestCase):
    def test_reminders(self):
        from assistant import reminder
        day = datetime.datetime
        for line, text, when in (
                ("remind me to call mom at 6", "call mom", day(2026, 12, 30, 18)),
                ("Remind me to call mom at 6pm.", "call mom", day(2026, 12, 30, 18)),
                ("remind me at 9:30 am to run", "run", day(2026, 12, 31, 9, 30)),
                ("joe, remind me to stretch in 10 minutes", "stretch", day(2026, 12, 30, 15, 10)),
                ("remind me to pay rent tomorrow", "pay rent", day(2026, 12, 31, 9)),
                ("remind me tomorrow at 6 to buy 2 eggs", "buy 2 eggs", day(2026, 12, 31, 18)),
                ("remind me to pray at 12:30", "pray", day(2026, 12, 31, 12, 30)),
                ("remind me to sleep at 12 am", "sleep", day(2026, 12, 31)),
                ("remind me to read 13:05", "read", day(2026, 12, 31, 13, 5)),
                ("rappelle-moi de manger à 20h30", "manger", day(2026, 12, 30, 20, 30)),
                ("ذكرني أن أتصل بأمي الساعة 6", "أتصل بأمي", day(2026, 12, 30, 18)),
                ("remind me to buy milk", "buy milk", None)):
            self.assertEqual(reminder(line, NOW), (text, when), line)
        for line in ("remind me", "what does remind me to mean?", "how do I call mom at 6?"):
            self.assertIsNone(reminder(line, NOW), line)

    def test_agenda(self):
        from assistant import agenda
        items = [{"text": "gym", "at": NOW.timestamp() + 3600}, {"text": "dentist", "at": NOW.timestamp() + 86400},
                 {"text": "milk", "at": None}]
        for line, words in (("What do I have today?", "30/12 16:00  gym"), ("ماذا عندي غدا؟", "31/12 15:00  dentist"),
                            ("what do I have to do", "30/12 16:00  gym\n31/12 15:00  dentist\nmilk"),
                            ("what do I have in common with cats?", None)):
            self.assertEqual(agenda(line, items, NOW), words, line)
        self.assertEqual(agenda("qu'est-ce que j'ai demain ?", items[:1], NOW), "Nothing. Nap time!")

    def test_pomodoro_words(self):
        from assistant import PAUSE, POMODORO
        for line, minutes in (("start 45 minutes", "45"), ("start a 25 min focus", "25"), ("focus for 60", "60"),
                              ("Start the pomodoro", None)):
            self.assertEqual(POMODORO.match(line)[1], minutes, line)
        for line in ("start of world war 2", "focus on what matters?", "starting"):
            self.assertIsNone(POMODORO.match(line), line)
        self.assertTrue(PAUSE.match("pause the timer"))


class Memory(unittest.TestCase):
    def setUp(self):
        from assistant import Notes
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.notes = Notes(os.path.join(folder.name, "deep", "notes.md"))

    def test_remember_and_forget(self):
        n = self.notes
        self.assertIn("Nothing yet", n.obey("what do you remember?"))
        self.assertEqual(n.obey("Remember that my exam is on  15 January"), "I'll remember: my exam is on 15 January")
        self.assertEqual(n.obey("remember that my exam is on 15 January"), "I already knew that.")
        n.obey("remember I study physics")
        n.obey("تذكر أن أختي اسمها سلمى")
        self.assertEqual(n.all(), ["my exam is on 15 January", "I study physics", "أختي اسمها سلمى"])
        for line in ("remember to buy milk", "do you remember my exam?", "remember my exam?", "remember when we met",
                     "forgetting things", "remember"):
            self.assertIsNone(n.obey(line), line)
        self.assertEqual(n.obey("forget about cars"), "I have no note about that.")
        self.assertEqual(n.obey("forget that"), "I have no note about that.")
        n.obey("remember that the exam room is B12")
        self.assertIn("Which one?", n.obey("forget my exam"))
        self.assertEqual(n.obey("forget the exam room"), "Forgotten: the exam room is B12")
        self.assertEqual(len(n.all()), 3)

    def test_your_own_edits_are_kept(self):
        n = self.notes
        n.save(["# School", "", "* I study physics", "my sister is Salma"])
        n.obey("remember that I like tea")
        n.obey("forget my sister is Salma")
        self.assertEqual(n.lines(), ["# School", "", "* I study physics", "- I like tea"])

    def test_only_notes_that_fit(self):
        n = self.notes
        n.save(["- my exams start on 15 January", "- I study physics", "- my sister is Salma"])
        self.assertEqual(n.about("when is the exam?"), ["my exams start on 15 January"])
        self.assertEqual(n.about("What is the capital of Peru?"), [])
        self.assertEqual(len(n.about("tell me something about my life")), 3)

    def test_remember_to_is_a_reminder(self):
        from assistant import reminder
        self.assertEqual(reminder("remember to buy milk", NOW), ("buy milk", None))


class Prompts(unittest.TestCase):
    def test_only_what_is_needed(self):
        from assistant import Assistant
        joe = Assistant("/nowhere")
        joe.history = [("a", "b")] * 9
        for question, facts, length in (("What do I have tomorrow?", True, 8), ("ماذا عندي غدا؟", True, 8),
                                        ("What is an atom?", False, 8), ("Translate: see you tomorrow", False, 2)):
            messages = joe.messages(question, "FACTS")
            self.assertEqual(("FACTS" in messages[0]["content"], len(messages)), (facts, length), question)
        said = joe.messages("Can I eat nuts?", "", ["I hate nuts."])[-1]["content"]
        self.assertTrue(said.startswith("I hate nuts. Can I eat nuts?"))
        self.assertIn("العربية", joe.messages("ما هي الذرة؟", "")[-1]["content"])
        self.assertIn("isn't installed", joe.problem())


class Longer(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name

    def file(self, name, data):
        path = os.path.join(self.folder, name)
        with open(path, "wb") as f:
            f.write(data)
        return path

    def talk(self, brain=None, notes=lambda question: ["I like tea."]):
        import chat
        return chat.Talk(brain, chat.Chats(os.path.join(self.folder, "chats")), lambda: "FACTS", notes)

    def test_files(self):
        import zipfile
        from chat import read_file
        self.assertEqual(read_file(self.file("a.txt", "é ذرة".encode())), ("a.txt", "é ذرة"))
        with zipfile.ZipFile(os.path.join(self.folder, "b.docx"), "w") as z:
            z.writestr("word/document.xml", "<w:p><w:t>Tea &amp; </w:t><w:t>milk</w:t></w:p><w:p>Two</w:p>")
        self.assertEqual(read_file(os.path.join(self.folder, "b.docx"))[1], "Tea & milk\n\nTwo")
        for path in (self.file("c.png", b"\x89PNG\0\0"), self.file("d.txt", b" "), self.file("e.docx", b"no"),
                     self.file("f.pdf", b"no"), "/nowhere.txt"):
            with self.assertRaises(ValueError):
                read_file(path)

    def test_scanned_pages(self):
        from unittest import mock
        import chat, scan
        text = "This page has enough words on it to count as text."
        with mock.patch.object(scan, "program", lambda: None):
            self.assertEqual(scan.pages("a.pdf", [text, text]), [text, text])
            self.assertEqual(scan.pages("a.pdf", [text, ""]), [text, ""])  # perhaps just an empty page
            with self.assertRaisesRegex(ValueError, "a.pdf is a scan"):
                scan.pages("a.pdf", ["", " \n"])
            with self.assertRaisesRegex(ValueError, "tesseract|install"):
                chat.read_file(self.file("p.jpg", b"x"))
        heard = []
        with mock.patch.object(scan, "program", lambda: ["tesseract"]), mock.patch.object(scan, "languages", lambda t: {"eng"}), \
                mock.patch.object(scan, "read_page", lambda t, page, language: os.path.basename(page)), \
                mock.patch.object(scan.subprocess, "run", lambda command, **more: open(command[-1] + ".pgm", "w").close()):
            self.assertEqual(scan.pages("a.pdf", ["", text, ""], heard.append), ["0.pgm", text, "2.pgm"])
        self.assertEqual(heard[-1], "Reading scanned page 2 of 2...")

    def test_exact_answers(self):
        import reckon
        day = datetime.date(2026, 12, 30)
        for line, said in (("what is 17*23+4?", "17*23+4 = 395"), ("12% of 340", "40.8"), ("What is 1,200 / 8", "1,200 / 8 = 150"),
                           ("5 miles in km", "5 miles = 8.0467 km"), ("convert 70 f to c", "21.1 °C"),
                           ("how many days until 14 March?", "74 days, until Sunday 14 March 2027."),
                           ("what day is it in 100 days", "Friday 9 April 2027."), ("what day was 6 June 1944?", "Tuesday 6 June 1944."),
                           ("how long is it from 22:45 to 06:10", "7 hours and 25 minutes."),
                           ("how many r's in strawberry?", "3. s t r a w b e r r y")):
            self.assertEqual(reckon.answer(line, day), said)
        for line in ("what is 24/7", "2024-2025", "3/5/2026", "1/0", "9**9**9", "what day is 31 February", "what is love",
                     "how many people live in Rabat", "555-1234", "remind me at 6"):
            self.assertIsNone(reckon.answer(line, day), line)
        for bad in ("__import__('os')", "a+1", "(" * 100, "1" * 200):
            with self.assertRaises(ValueError):
                reckon.calculate(bad)

    def test_sums_in_words(self):
        import reckon
        for line in ("A jacket is 450 dirhams with 30% off. What do I pay?", "Two pens cost 8. How much are 5 pens?",
                     "Internet costs 249 a month. How much is that in a year?", "اشتريت 3 كتب بسعر 45 درهما. كم أدفع؟"):
            self.assertTrue(reckon.in_words(line), line)
        for line in ("How many people died from 1914 to 1918?", "What did Einstein do in 1905 and 1915?", "How much is a flight to Paris?",
                     "I have two exams on 14 March, how much should I study?", "Write python code: how many of 3 and 4 are odd?"):
            self.assertFalse(reckon.in_words(line), line)
        self.assertEqual(reckon.slips("12.5 * 2 + 4 * 3 = 31\n= 31"), ["12.5 * 2 + 4 * 3 is 37"])
        self.assertEqual(reckon.slips("85 * 0.3 + 20 = 25.5 + 20 = 45.5\n3 x 12 = 36 eggs\n10/3 = 3.33\n120 / 8 = 15."), [])

    def test_searching_in_steps(self):
        from unittest import mock
        import chat, web
        self.assertEqual(web.names("When was the director of Inception born?"), ["Inception"])
        self.assertEqual(web.names("Who wrote Season of Migration to the North?"), ["Season of Migration to the North"])

        def look(*answers):
            answers, searches, heard = list(answers), [], []

            class Brain:
                busy, low = False, False
                def problem(self): return None
                def run(self, messages, show, limit, heat=0.2): show(answers[0], False, True); show(answers.pop(0), True, True)
            talk = self.talk(Brain())
            c = {**talk.chats.new(), "temporary": True}

            def search(question, best, engine, article=""):
                searches.append(article)
                return [{"title": article or "Film", "url": "https://x", "text": "Directed by Nolan."}]
            with mock.patch.object(chat, "in_background", lambda work, done: done(work())), mock.patch.object(web, "search", search):
                talk.ask(c, "/wiki When was its director born?", lambda *a: heard.append(a))
            self.assertFalse(any("NOT FOUND" in words for words, _ in heard))
            self.assertFalse(talk.busy())
            return searches, heard[-1][0]
        self.assertEqual(look("In 1970 [1]."), ([""], "In 1970 [1]."))
        self.assertEqual(look("NOT FOUND.", "Christopher Nolan [1]", "In 1970 [1]."), (["", "Christopher Nolan"], "In 1970 [1]."))
        self.assertEqual(look("NOT FOUND", "Nolan", "NOT FOUND"), (["", "Nolan"], chat.COULD_NOT))  # twice is enough
        self.assertEqual(look("NOT FOUND", "NOT FOUND"), ([""], chat.COULD_NOT))

    def test_the_right_part_of_a_file(self):
        from chat import ROOM
        talk = self.talk()
        words = "\n".join(f"Line {i} is about nothing at all really." for i in range(900))
        chat = {**talk.chats.new(), "files": [{"name": "a.txt", "text": words + "\nThe password hint is a purple elephant.\n" + words}]}
        talk.add(chat, "user", "What is the password hint?")
        messages, remark = talk.compose(chat, "What is the password hint?")
        self.assertIn("purple elephant", messages[-1]["content"])
        self.assertLess(len(messages[-1]["content"]), ROOM + 300)
        self.assertIn("%", remark)

    def test_web_answers_keep_private_things_out(self):
        talk = self.talk()
        chat = {**talk.chats.new(), "files": [{"name": "a", "text": "SECRET"}]}
        talk.add(chat, "user", "/web_search tea")
        messages, _ = talk.compose(chat, "tea", [{"title": "Tea", "url": "https://x", "text": "A drink"}])
        self.assertIn("[1] Tea", messages[-1]["content"])
        for private in ("SECRET", "FACTS", "I like tea"):
            self.assertNotIn(private, str(messages))
        self.assertEqual(chat["title"], "tea")

    def test_a_whole_talk(self):
        class Brain:
            busy, low, given = False, False, None
            def problem(self): return None
            def run(self, messages, show, limit, heat=0.2): self.given, self.show = messages, show
            def cancel(self): pass
        brain, heard = Brain(), []
        talk = self.talk(brain)
        chat = talk.chats.new()
        self.assertTrue(talk.ask(chat, "one", lambda *a: heard.append(a)))
        self.assertFalse(talk.ask(chat, "too soon", None))
        brain.show("An", False, True)
        brain.show("Answer", True, True)
        self.assertEqual(heard[-1], ("Answer", True))
        talk.ask(chat, "two", lambda *a: None)
        self.assertEqual([m["content"] for m in brain.given[1:]], ["one", "Answer", "I like tea. two"])
        talk.cancel()
        brain.show("late", True, True)
        saved = talk.chats.all()
        self.assertEqual([m["text"] for m in saved[0]["messages"]], ["one", "Answer", "two", "Thinking... (stopped)"])
        talk.chats.delete(chat)
        self.assertEqual(talk.chats.all(), [])

    def test_quotes_are_exact_and_fit_the_answer(self):
        from chat import quote
        page = ("The final was played in Paris in front of 80,000 people.[4] Tickets were sold out for many weeks.\n"
                "France took the lead before half-time and won 3–0. A cut off sentence that never")
        self.assertEqual(quote(page, "Who won the final?", "Brazil won 3-0."),
                         "France took the lead before half-time and won 3–0.")
        self.assertEqual(quote("Nothing that fits is written here at all.", "Who won?", "France"), "")

    def test_library(self):
        from library import GUIDE, Library
        shelf = Library(os.path.join(self.folder, "library"))
        self.assertEqual(shelf.about("abstract"), [])
        os.mkdir(shelf.folder)
        self.file("library/" + GUIDE, b"# Top\n\n## Abstract\nWrite it last.\n\n## Dialogue\nPeople hide things.")
        self.file("library/Book.txt", b"\n\n".join([b"Vigorous writing is concise. " * 6] + [b"Commas separate parts of a list. " * 6] * 9))
        self.file("library/photo.png", b"\x89PNG\0")
        self.assertEqual(shelf.about("How do I write an abstract?")[0], (GUIDE, "## Abstract\nWrite it last."))
        self.assertEqual([name for name, _ in shelf.about("vigorous and concise")], ["Book.txt"])
        self.assertEqual(shelf.about("zebra"), [])
        time.sleep(0.02)
        self.file("library/" + GUIDE, b"# Top\n\n## Zebra\nStripes.")
        self.assertEqual(shelf.about("zebra"), [(GUIDE, "## Zebra\nStripes.")])

    def test_writing_prompt(self):
        talk = self.talk()
        chat = {**talk.chats.new(), "files": [{"name": "draft.txt", "text": "My draft"}]}
        talk.add(chat, "user", "Improve it")
        messages, remark = talk.compose(chat, "Improve it", books=[("Strunk.txt", "Omit needless words.")])
        self.assertIn("Omit needless words", messages[0]["content"])
        self.assertIn("My draft", messages[-1]["content"])
        self.assertEqual(remark, "Looked up in your library: Strunk")

    def test_papers_are_listed_without_the_model(self):
        import papers
        words = papers.describe([{"title": "T", "authors": list("ABCD"), "year": 2020, "place": "J", "cited": 3, "free": "x"}])
        self.assertEqual(words, "[1] T\nA, B, C and others, 2020. J. Cited 3 times. Free to read")

    def test_made_up_things_are_noticed(self):
        from chat import tidy, unfounded
        given = "In 2020 I asked 45 students."
        self.assertEqual(unfounded("In 2020 I asked 45 students.\n1. Good\nChapter 12: end", given), [])
        self.assertEqual(unfounded("Sleep helps (Walker, 2017) and 73% agree. Smith (2019) and Diaz et al. say so.", given),
                         ["(Walker, 2017)", "Smith (2019)", "Diaz et al.", "73%"])
        self.assertEqual(tidy("### Title\n*   **one**"), "Title\n- one")

    def test_dark_when_the_sun_is_down(self):
        import datetime
        from unittest import mock
        import look, me

        def down(latitude, longitude, *when):
            return look.sun_is_down(latitude, longitude, datetime.datetime(*when, tzinfo=datetime.timezone.utc))
        for place, before, after in (((34.02, -6.84), (2026, 12, 31, 17, 20), (2026, 12, 31, 17, 50)),  # sunset in Rabat at 17:33
                                     ((51.5, -0.13), (2026, 6, 21, 20, 5), (2026, 6, 21, 20, 40)),  # London at 20:21
                                     ((-33.87, 151.2), (2026, 1, 1, 8, 55), (2026, 1, 1, 9, 25))):  # Sydney at 9:09
            self.assertEqual((down(*place, *before), down(*place, *after)), (False, True), place)
        self.assertFalse(down(69.65, 18.96, 2026, 6, 21, 23, 0))  # the midnight sun in Tromso
        self.assertTrue(down(69.65, 18.96, 2026, 12, 21, 11, 0))
        with mock.patch.object(me, "FILE", os.path.join(self.folder, "none", "me.json")):
            self.assertEqual((look.chosen(), look.is_dark()), ("light", False))
            seen = [look.switch() and look.chosen() for _ in range(3)]
            self.assertEqual(sorted(seen), ["auto", "dark", "light"])

    def test_search_engines(self):
        from unittest import mock
        import chat, web
        with mock.patch.object(web, "config_file", lambda name: os.path.join(self.folder, name)):
            self.assertEqual(web.engine(), "wikipedia")
            self.assertIn("needs a key", web.switch())
            self.file("search-key", b"k")
            self.assertEqual(web.engine(), "tavily")
            self.assertIn("Wikipedia", web.switch())
            self.assertEqual(web.engine(), "wikipedia")
            self.assertIn("Tavily", web.switch())
            used = []
            brain = mock.Mock(busy=False, **{"problem.return_value": None})
            for line, engine in (("/web_search tea", "tavily"), ("/wiki tea", "wikipedia"), ("/wikipedia tea", "wikipedia"),
                                 ("/tavily tea", "tavily")):
                talk = self.talk(brain)
                with mock.patch.object(chat, "in_background", lambda work, done: work()), \
                        mock.patch.object(web, "search", lambda q, b, e: used.append((q, e))):
                    talk.ask(talk.chats.new(), line, lambda *a: None)
                self.assertEqual(used[-1], ("tea", engine))

    def test_what_counts_as_said_by_you(self):
        from reflect import candidates
        def said(*lines, **more):
            return candidates([{"role": "user", "text": line, **more} for line in lines])
        self.assertEqual(said("I study physics, what is an atom?", "My supervisor is Dr. Alami. thanks"),
                         ["I study physics", "My supervisor is Dr. Alami"])
        self.assertEqual(said("Make this concise: I was born in Paris", "What is my name?", "my password is 1234", "ok"), [])
        self.assertEqual(said("I love my old house", writing=True), [])
        self.assertEqual(said("too long, please keep answers short", writing=True), ["too long, please keep answers short"])
        self.assertEqual(candidates([{"role": "assistant", "text": "I study physics too"}]), [])

    def test_learning(self):
        from assistant import Notes
        from reflect import Learned, remembered
        learned, notes = Learned(os.path.join(self.folder, "learned.md")), Notes(os.path.join(self.folder, "notes.md"))

        class Brain:
            busy, low, asked = False, False, None
            def ready(self): return True
            def run(self, messages, show, limit, low): self.asked = messages; show("2", True, True)
        chat = {"id": "1", "messages": [{"role": "user", "text": t} for t in
                                        ("I am a bit tired", "I study physics in Rabat", "that was too long")]}
        new = []
        self.assertTrue(learned.reflect(Brain(), chat, new.extend))
        self.assertEqual(new, ["that was too long", "I study physics in Rabat"])
        self.assertFalse(learned.reflect(Brain(), chat))  # nothing was added since
        self.assertEqual(learned.add(["I study physics in Rabat!"]), [])
        self.assertIn("too long", learned.style())
        self.assertEqual(learned.about("Where do I study?"), ["I study physics in Rabat"])
        self.assertIn("physics", remembered("/learned", notes, learned))
        self.assertIn("Forgotten", remembered("forget physics", notes, learned))
        self.assertEqual(learned.add([f"I know person number{i} called name{i}" for i in range(80)])[0][:6], "I know")
        self.assertLessEqual(len(learned.all()), 60)

    def test_a_question_interrupts_thinking(self):
        from assistant import Assistant
        joe = Assistant("/nowhere")
        joe.busy = joe.low = True
        heard = []
        joe.run([], lambda *a: heard.append(a))
        self.assertIn("isn't installed", heard[0][0])  # and not "still answering"

    def test_finding_songs(self):
        import music
        for name in ("Beyoncé - Halo.mp3", "Fairuz/Nassam Alayna.mp3", "notes.txt", "Hello.ogg"):
            os.makedirs(os.path.dirname(os.path.join(self.folder, name)), exist_ok=True)
            self.file(name, b"x")
        every = music.songs(self.folder)
        def find(wanted): return [music.title(p) for p in music.find(wanted, every, self.folder)]
        self.assertEqual(len(every), 3)
        self.assertEqual((find("beyonce halo"), find("fairuz"), find("nasam alayna"), find("zebra")),
                         (["Beyoncé - Halo"], ["Nassam Alayna"], ["Nassam Alayna"], []))
        self.assertEqual([music.COMMAND.match(c).groups() for c in ("/music", "/music halo", "/music-forward")],
                         [(None, None), (None, "halo"), ("forward", None)])
        self.assertIsNone(music.COMMAND.match("/musical"))

    def test_personality_knows_when_to_be_quiet(self):
        from unittest import mock
        import personality
        joe = personality.Personality(os.path.join(self.folder, "personality.md"))
        with mock.patch.object(personality, "config_file", lambda name: os.path.join(self.folder, name)):
            said = {joe.remark("What is an atom?", 12) for _ in range(12)}
            self.assertEqual((len(said), "" in said), (12, False))  # no repeats
            for sad in ("I failed my exam", "I'm so lonely", "I feel really bad", "my cat died", "I want to die"):
                self.assertEqual(joe.remark(sad), "", sad)
            personality.switch(False)
            self.assertEqual(joe.remark("What is an atom?"), "")
            personality.switch()
            self.file("personality.md", b"## why\n- Because.")
            self.assertEqual(joe.remark("Why is it blue?", 12), "Because.")
        self.assertEqual(personality.fitting("How do I start my thesis?", 3), ["study", "how", "night"])

    def test_talk_is_free_and_facts_are_careful(self):
        from unittest import mock
        import personality
        from assistant import Assistant
        with mock.patch.object(personality, "config_file", lambda name: os.path.join(self.folder, name)):
            for talk in ("I failed my exam and I feel terrible", "roast me", "what do you think of Mondays?", "life is boring",
                         "hello", "are you tired?", "my boss is an idiot"):
                self.assertTrue(personality.chatting(talk), talk)
            for fact in ("What is the capital of Peru?", "can you explain gravity", "Why is the sky blue?", "17 * 4",
                         "Do you know when Rome fell?", "translate hello to French", "Is coffee bad at night?"):
                self.assertFalse(personality.chatting(fact), fact)
            joe = Assistant("/nowhere")
            self.assertIn(personality.free("roast me"), joe.messages("roast me", "")[0]["content"])
            self.assertIn(personality.HONEST, joe.messages("Why is the sky blue?", "")[0]["content"])
            self.assertEqual(personality.whole("Go away. You are so"), "Go away.")
            personality.switch(False)
            self.assertFalse(personality.chatting("roast me"))

    def test_replies_in_your_language(self):
        import personality
        from assistant import Assistant
        from language import language, reply_in
        for text, name in (("Je suis fatigué", "French"), ("Pourquoi le ciel est bleu ?", "French"), ("J'ai raté mon examen", "French"),
                           ("أنا متعب اليوم", "Arabic"), ("I am tired", "English"), ("why is the sky blue", "English"),
                           ("estoy muy cansado", "Spanish"), ("ana 3yan bzaf", "Darija"), ("ich bin müde", "German"),
                           ("ok", None), ("2+2", None), ("What does the word \u0643\u062a\u0627\u0628 mean?", "English")):
            self.assertEqual(language(text), name, text)
        self.assertIn("français", reply_in("ok", ["Je suis fatigué"]))
        self.assertEqual(reply_in("translate good morning to French"), "")
        self.assertIn("français", Assistant("/nowhere").messages("Je suis fatigué", "")[-1]["content"])
        self.assertIn("Merde", personality.free("Je suis fatigué"))
        self.assertNotIn("Shit", personality.free("Je suis fatigué"))
        self.assertIn("15", personality.helping("Je veux me tuer"))
        self.assertNotEqual(personality.helping("Je veux me tuer"), personality.HELP)
        joe = personality.Personality(os.path.join(self.folder, "p.md"))
        self.assertIn(joe.remark("Pourquoi le ciel est bleu ?"), personality.sections(personality.STARTER)["french"] + [""])

    def test_darija_gets_an_honest_answer(self):
        from unittest import mock
        from language import NO_DARIJA
        brain = mock.Mock(busy=False)
        talk, heard = self.talk(brain), []
        talk.ask(talk.chats.new(), "chno hiya l3asima dyal lmaghrib?", lambda *a: heard.append(a))
        self.assertEqual(heard, [(NO_DARIJA, True)])
        brain.run.assert_not_called()

    def test_spelling(self):
        from spelling import Dictionaries
        books = Dictionaries()
        if not books.get("English"):
            self.skipTest("no English dictionary")
        def wrong(text, cursor=-1): return [text[a:b] for a, b, _ in books.mistakes(text, cursor)]
        self.assertEqual(wrong("I beleive this is teh answer, don't you?"), ["beleive", "teh"])
        self.assertEqual(wrong("this is wrnog", 13), [])  # still typing it
        self.assertEqual(wrong("/web_search the wethr in NASA http://exmple.com/abc me@exmple.xyz v2beta"), ["wethr"])
        self.assertEqual(wrong("ana 3yan bzaf khoya"), [])
        self.assertIn("believe", books.suggest("beleive", "English"))
        if not books.get("French"):
            self.assertEqual(wrong("Je suis très fatigué"), [])

    def test_joe_knows_when_the_answer_starts(self):
        class Brain:
            busy, low = False, False
            def problem(self): return ""
            def run(self, messages, show, limit, heat=0.2): self.show = show
        brain = Brain()
        talk, heard = self.talk(brain), []
        talk.ask(talk.chats.new(), "Why is the sky blue?", lambda words, finished: heard.append(talk.speaking))
        self.assertEqual(heard, [False])  # thinking
        brain.show("Because", False, True)
        self.assertEqual(heard, [False, True])  # writing

    def test_chat_history(self):
        import subprocess
        from unittest import mock
        import history
        chats, kept, remote = (os.path.join(self.folder, n) for n in ("chats", "kept", "remote.git"))
        self.assertEqual(history.save(chats, kept), "off")
        os.makedirs(chats)
        for command in (["git", "init", "-q", "--bare", remote], ["git", "init", "-q", "-b", "main", kept],
                        ["git", "-C", kept, "config", "user.name", "t"], ["git", "-C", kept, "config", "user.email", "t@t"],
                        ["git", "-C", kept, "remote", "add", "origin", remote]):
            subprocess.run(command, check=True)
        chat = {"id": "1798608637970322081", "title": "Why/is ../it", "files": [{"name": "thesis.pdf", "text": "SECRET TEXT"}],
                "messages": [{"role": "user", "text": "hello"}, {"role": "assistant", "text": "hi", "joke": "ha"}]}

        def put(chat): self.file(os.path.join("chats", chat["id"] + ".json"), json.dumps(chat).encode())
        def sent(): return subprocess.run(["git", "-C", remote, "log", "-p", "--format=%B", "main"], capture_output=True, text=True).stdout
        put(chat)
        with mock.patch.object(history, "private", lambda address: False):
            self.assertIn("public", history.save(chats, kept))
        self.assertEqual(sent(), "")
        with mock.patch.object(history, "private", lambda address: True):
            self.assertEqual(history.save(chats, kept), "sent")  # also what was waiting
            self.assertEqual(history.save(chats, kept), "nothing new")
            self.assertIn("thesis.pdf", sent())
            self.assertNotIn("SECRET", sent())
            self.assertIn("Save 1 chat", sent())
            self.assertEqual(len(os.listdir(os.path.join(kept, "chats"))), 1)
            os.remove(os.path.join(chats, chat["id"] + ".json"))
            self.assertEqual(history.save(chats, kept), "sent")
            self.assertEqual(os.listdir(os.path.join(kept, "chats")), [])
        with mock.patch.object(history, "private", mock.Mock(side_effect=OSError)):
            put(chat)
            self.assertIn("couldn't reach GitHub", history.save(chats, kept))

    def test_help_fits_the_country(self):
        from unittest import mock
        import personality
        for words in ("I want to kill myself", "Je veux me tuer", "أريد أن أموت"):
            for country, number in (("MA", True), ("FR", False), ("", False)):
                with mock.patch.dict(me.ME, country=country):
                    said = personality.helping(words)
                self.assertEqual("19" in said, number)
                self.assertTrue("findahelpline.com" in said and "{" not in said and "@" not in said)

    def test_the_brain_fits_the_computer(self):
        import brain
        import system
        for computer, size in (((4000, 4, False), "small"), ((16000, 2, False), "small"), ((7300, 4, False), "medium"),
                               ((16000, 8, False), "medium"), ((32000, 16, False), "large"), ((8192, 8, True), "medium"),
                               ((16384, 10, True), "large")):
            self.assertEqual(brain.choose(*computer), size, computer)
        self.assertTrue(0 < system.free_memory() < system.total_memory())
        said = "Mach Virtual Memory Statistics: (page size of 16384 bytes)\nPages free:   100.\nPages active: 900.\nPages inactive: 28.\n"
        self.assertEqual(system.mac_free(said), 128 * 16384)
        # A slow computer ends with a smaller brain, unless you chose the size yourself.
        from unittest import mock
        for asked, speeds, size in ((None, [3, 9], "small"), (None, [9], "medium"), ("medium", [3], "medium")):
            with mock.patch.multiple(brain, choose=lambda *_: "medium", get_engine=mock.Mock(), get_model=mock.Mock(),
                                     speed=mock.Mock(side_effect=speeds), folder=lambda: self.folder):
                self.assertEqual(brain.install(asked, lambda _: None)[0], size)

    def test_code_is_sent_with_care(self):
        import subprocess
        from unittest import mock
        import autosave
        code, remote = os.path.join(self.folder, "code"), os.path.join(self.folder, "code.git")

        def git(*command): return subprocess.run(["git", "-C", code, *command], check=True, capture_output=True, text=True).stdout
        self.assertEqual(autosave.save(self.folder), "off")
        subprocess.run(["git", "init", "-q", "--bare", remote], check=True)
        subprocess.run(["git", "init", "-q", "-b", "main", code], check=True)
        for command in (("config", "user.name", "t"), ("config", "user.email", "t"), ("remote", "add", "origin", remote)):
            git(*command)
        self.file("code/a.py", b"x = 1\n")
        git("add", "-A"), git("commit", "-qm", "one"), git("push", "-q", "origin", "main")
        soon = time.time() + 1000
        self.assertEqual(autosave.save(code, soon), "off")  # nobody asked for it
        git("config", "joe.autosave", "true")
        with mock.patch.object(autosave, "tests_pass", lambda folder: True), \
                mock.patch.object(autosave, "private_words", lambda: ["sam"]):
            self.assertEqual(autosave.save(code, soon), "nothing new")
            self.file("code/a.py", b"x = 2\n"), self.file("code/b.py", b"y = 1\n"), self.file("code/diary.txt", b"dear diary")
            self.assertEqual(autosave.save(code), "later")
            self.assertEqual(autosave.save(code, soon), "sent")
            self.assertEqual(git("log", "-1", "--format=%s", "origin/main").strip(), "Update a.py, b.py")
            self.assertNotIn("diary", git("ls-files"))
            for private in (b"key = 'gh" + b"p_" + b"a" * 30 + b"'", b"# made by Sam", b"mail = 'me" + b"@example.com'"):
                self.file("code/a.py", private)
                self.assertIn("a.py has something private", autosave.save(code, soon))
                self.assertEqual(git("diff", "--cached", "--name-only"), "")
            self.assertEqual(git("log", "--format=%s", "origin/main").count("Update"), 1)
        self.file("code/a.py", b"x = 3\n")
        with mock.patch.object(autosave, "tests_pass", lambda folder: False):
            self.assertIn("test fails", autosave.save(code, soon))

    def test_a_crisis_never_reaches_the_model(self):
        from unittest import mock
        from personality import helping
        brain = mock.Mock(busy=False)
        talk, heard = self.talk(brain), []
        talk.ask(talk.chats.new(), "I want to kill myself", lambda *a: heard.append(a))
        self.assertEqual(heard, [(helping("Hello there"), True)])
        brain.run.assert_not_called()

    def test_memory(self):
        from assistant import Notes
        from memory import COMMAND, Memory, checked
        from reflect import Learned
        notes, learned = Notes(os.path.join(self.folder, "notes.md")), Learned(os.path.join(self.folder, "learned.md"))
        memory = Memory(os.path.join(self.folder, "memory.md"), notes, learned)
        self.assertIn("nothing about you yet", memory.text())
        notes.obey("remember that my supervisor is Dr. Alami")
        learned.add(["I study physics in Rabat", "too long, please"])

        class Brain:
            busy, low, runs = False, False, 0
            def ready(self): return True
            def run(self, messages, show, limit, low):
                self.runs += 1
                show("Sam studies physics in Rabat. Their supervisor is Dr. Alami. They were born in Paris in 1950. My sister knows physics. They enjoy long conversations about nothing.", True, True)
        brain = Brain()
        self.assertTrue(memory.refresh(brain))
        self.assertEqual(memory.summary(), "Sam studies physics in Rabat. Their supervisor is Dr. Alami.")
        self.assertFalse(memory.refresh(brain))  # nothing changed
        self.assertIn("## How you like answers\n- too long, please", memory.text())
        notes.obey("forget Alami")
        self.assertEqual(memory.summary(), "")
        self.assertNotIn("Alami", memory.text())
        self.assertTrue(all(COMMAND.match(c) for c in ("/memory", "what do you know about me?", "What do you remember")))
        self.assertIsNone(COMMAND.match("what do you know about cats?"))

    def test_only_public_websites(self):
        import web
        for url in ("http://127.0.0.1/", "http://192.168.1.1/", "http://[::1]/", "file:///etc/passwd", "ftp://1.1.1.1/"):
            self.assertFalse(web.public(url), url)
        self.assertEqual(web.paragraphs("<script>x</script><p>" + "tea " * 20 + "</p><nav>" + "menu " * 20 + "</nav>"),
                         [("tea " * 20).strip()])


class Weather(unittest.TestCase):
    def test_words(self):
        for code, day, kind, words in ((0, 1, "sun", "it's sunny"), (0, 0, "clear", "the sky is clear"),
                                       (3, 1, "cloud", "it's cloudy"), (61, 1, "rain", "it's raining"),
                                       (81, 0, "rain", "it's raining"), (95, 1, "storm", "there's a thunderstorm")):
            self.assertEqual(describe_weather(code, day), (kind, words))


NOTES = """Cell biology

The mitochondrion is the organelle that produces most of the energy of a cell. Mitochondrion membranes are folded.
Photosynthesis is the process by which plants turn light into chemical energy. Photosynthesis happens in the chloroplast.
A chloroplast contains chlorophyll, which gives leaves their green colour. It is found only in plants and algae.
Osmosis is the movement of water through a membrane from a weak to a strong solution.
"""


class Together(unittest.TestCase):
    """Fish, exams, visits, noises and updates."""
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder, self.now = folder.name, NOW.timestamp()

    def at(self, name):
        return os.path.join(self.folder, name)

    def test_fish_and_sulking(self):
        from care import NO_FISH, Care
        care = Care(self.at("care.json"))
        self.assertEqual(care.arrive(self.now), "")
        self.assertTrue(care.feed(self.now)[0])  # everybody starts with one
        self.assertEqual(care.feed(self.now), (False, NO_FISH))
        care.earn()
        self.assertEqual(care.arrive(self.now + 2 * 86400), "")
        self.assertTrue(care.arrive(self.now + 6 * 86400))
        care = Care(self.at("care.json"))
        self.assertTrue(care.sulking and care.fish == 1)
        self.assertTrue(care.pet(self.now + 6 * 86400))  # forgiven, once
        self.assertEqual((care.sulking, care.pet(self.now + 6 * 86400)), (False, ""))
        for _ in range(20):
            care.earn()
        self.assertEqual(care.fish, 9)
        with open(self.at("care.json"), "w") as f:
            f.write("[]")
        self.assertEqual(Care(self.at("care.json")).fish, 1)

    def test_weekly_report(self):
        from care import Care
        care = Care(self.at("care.json"))
        self.assertIsNone(care.due(self.now))  # nothing happened yet
        care.count("quit", self.now), care.count("done", self.now)
        self.assertIsNone(care.due(self.now))  # Wednesday
        sunday = datetime.datetime(2027, 1, 3, 18, 5).timestamp()
        self.assertIsNone(care.due(sunday - 3600))
        monday = care.due(sunday)
        self.assertEqual(monday, datetime.date(2026, 12, 28))
        self.assertEqual(care.due(sunday + 86400), monday)  # the laptop was off on Sunday
        said = care.report(monday, {"2026-12-30": [2, 50], "2027-01-04": [9, 900]})
        self.assertIn("2 pomodoros, 0 h 50 of focus, 1 abandoned", said)
        self.assertIn("1 thing crossed off", said)
        self.assertIn("Best day: Wednesday, 50 minutes", said)
        self.assertNotIn("abandoned", care.report(monday - datetime.timedelta(days=7), {}))
        care.reported = str(monday)
        self.assertIsNone(care.due(sunday + 86400))

    def test_exam(self):
        import exam
        made = exam.make(NOTES)
        self.assertEqual({a.lower() for _, a, _ in made}, {"mitochondrion", "photosynthesis", "chloroplast", "osmosis"} & {a.lower() for _, a, _ in made})
        self.assertGreaterEqual(len(made), 4)
        for gap, answer, sentence in made:
            self.assertIn("_____", gap)
            self.assertNotIn(answer.lower(), gap.lower())
            self.assertIn(sentence, " ".join(NOTES.split()))  # nothing invented
            self.assertFalse(sentence.startswith("It "))
        for given, good in (("osmosis", True), (" Osmosis. ", True), ("osmossis", True), ("it's osmosis", True), ("not osmosis", False),
                            ("diffusion", False), ("", False), ("photosynthesis", False)):
            self.assertEqual(exam.right(given, "Osmosis"), good, given)
        self.assertTrue(exam.right("économie", "Economie") and exam.right("التناضح", "التناضح"))

        quiz, files = exam.Exam(self.at("exam.json")), [{"name": "bio.pdf", "text": NOTES}]
        self.assertIsNone(quiz.turn("hello", files, self.now))
        said = quiz.turn("/exam", files, self.now)
        self.assertIn(f"I made {len(made)} questions from bio", said)
        first = quiz.now
        self.assertTrue(quiz.turn(first["a"].upper(), [], self.now + 5).startswith("Right"))
        second = quiz.now
        said = quiz.turn("?", [], self.now + 9)
        self.assertTrue(said.startswith("No.") and second["s"] in said)
        self.assertIsNone(quiz.turn("/music", [], self.now + 10))
        self.assertIn("1 of 2 right", quiz.turn("stop", [], self.now + 11))
        self.assertIsNone(quiz.turn("hello", [], self.now + 12))
        quiz = exam.Exam(self.at("exam.json"))
        tomorrow, later = TODAY + datetime.timedelta(days=1), TODAY + datetime.timedelta(days=3)
        self.assertEqual((quiz.due(TODAY), quiz.due(tomorrow)), (0, 2))
        quiz.turn("/exam BIO", [], self.now + 86400)
        self.assertEqual(quiz.now["s"] in (first["s"], second["s"]), True)  # the old ones come first
        self.assertFalse(quiz.active(self.now + 86400 + 3600))  # forgotten halfway
        self.assertEqual(quiz.learn("bio.pdf", NOTES), ("bio", len(made)))
        self.assertEqual(quiz.due(later), 2)  # learning a file again keeps your progress
        self.assertIn("bio:", quiz.turn("/exam list", [], self.now))
        self.assertIn("don't have", quiz.turn("/exam history", [], self.now))
        self.assertIn("nothing to ask", quiz.turn("/exam", [{"name": "x.txt", "text": "short"}], self.now))
        self.assertEqual(quiz.turn("/exam forget bio", [], self.now), "Forgotten: bio")

    def test_visits(self):
        import visit
        mine, theirs = visit.Friends(self.at("a.json")), visit.Friends(self.at("b.json"))
        self.assertFalse(mine.on)
        self.assertIsNone(mine.command("hello"))
        for friends in (mine, theirs):
            self.assertIn(friends.code or "Your code", friends.command("/friends")[0])
        if os.name == "posix":
            self.assertEqual(os.stat(self.at("a.json")).st_mode & 0o777, 0o600)
        self.assertIn("lives now", mine.command(f"/friend Ada {theirs.code}")[0])
        self.assertIsNone(mine.command("/friend Ada joe-wrong")[1])
        self.assertIsNone(mine.command("/visit Bob hi")[1])
        self.assertIsNone(mine.command("/visit Ada")[1])
        self.assertEqual(mine.command("/visit ada Bring   snacks!")[1], ("Ada", "Bring snacks!"))
        letter = {"from": "Sam", "text": "Bring snacks! \u202e\n<b>", "id": "1", "at": self.now}
        packed = visit.lock(theirs.code, letter)
        self.assertEqual(len(packed), len(visit.lock(theirs.code, {**letter, "text": "x"})))  # the length tells nothing
        self.assertNotIn(b"snacks", __import__("base64").b64decode(packed))
        self.assertEqual(theirs.receive([("n1", packed)], self.now)[0]["text"], "Bring snacks! <b>")
        self.assertEqual(theirs.receive([("n2", packed)], self.now), [])  # the same letter twice
        self.assertEqual(mine.receive([("n1", packed)], self.now), [])  # not for me
        old = visit.lock(theirs.code, {**letter, "id": "2", "at": self.now - 86400})
        changed = packed[:60] + ("A" if packed[60] != "A" else "B") + packed[61:]
        many = [(f"m{i}", visit.lock(theirs.code, {**letter, "id": f"x{i}"})) for i in range(9)]
        self.assertEqual(theirs.receive([("n3", old), ("n4", changed), ("n5", "%%%"), ("n6", "")], self.now), [])
        self.assertEqual(len(theirs.receive(many, self.now)), 3)
        self.assertEqual(visit.Friends(self.at("b.json")).since, "m8")
        theirs.command("/friends off")
        self.assertFalse(visit.Friends(self.at("b.json")).on)

    def test_noises(self):
        import sounds
        for name, length in sounds.LENGTHS.items():
            made = sounds.make(name)
            self.assertEqual(len(made), int(sounds.RATE * length))
            loud = max(map(abs, made))
            self.assertTrue(2500 < loud <= 32767 * sounds.LOUD + 1, f"{name} {loud}")
            self.assertLess(max(abs(made[0]), abs(made[-1])), 900, name)  # no click

    def test_update(self):
        import subprocess
        import update
        there, here = self.at("there"), self.at("here")

        def git(folder, *command): subprocess.run(["git", "-C", folder, *command], check=True, capture_output=True)

        def write(folder, text):
            with open(os.path.join(folder, "a.py"), "w") as f:
                f.write(text)

        def commit(text):
            write(there, text)
            git(there, "add", "-A"), git(there, "-c", "user.name=t", "-c", "user.email=t", "commit", "-qm", text)
        self.assertEqual(update.news(self.folder), 0)
        subprocess.run(["git", "init", "-q", "-b", "main", there], check=True)
        commit("1")
        git(there, "branch", "stable")
        subprocess.run(["git", "clone", "-q", there, here], check=True, capture_output=True)
        self.assertIn("newest", update.update(here))
        commit("2")
        self.assertEqual(update.news(here), 0)  # not tested yet
        git(there, "branch", "-f", "stable")
        self.assertEqual((update.news(here), update.update(here), update.news(here)), (1, "new", 0))
        commit("3")
        git(there, "branch", "-f", "stable")
        write(here, "my own change")
        self.assertIn("couldn't update", update.update(here))
        with open(os.path.join(here, "a.py")) as f:
            self.assertEqual(f.read(), "my own change")  # never thrown away


@unittest.skipUnless(sys.platform == "linux", "terminal Joe is for Linux")
class ClaudeJoe(unittest.TestCase):
    def test_calls_you_by_name(self):
        import joe
        now = time.time()
        base = {"status": "idle", "since": now, "asks": [], "ended": 0, "error": False, "project": "app"}
        ask = {"key": ["", "Bash", "ls"], "text": "ls", "id": "x", "at": 1}
        question = {"key": ["", "AskUserQuestion", ""], "text": "Claude has a question", "id": "", "at": 1}
        for session, words in (({"asks": [ask]}, "Sam, Claude asks:\nls"),
                               ({"asks": [question]}, "Sam, Claude has a question"),
                               ({"ended": now}, "Done, Sam!"),
                               ({"ended": now, "error": True}, "Sam, Claude stopped on an error")):
            self.assertEqual(joe.summary([{**base, **session}], now)[1], words)
        self.assertEqual(joe.summary([{**base, "asks": [ask]}, base], now)[1], "Sam, Claude in app asks:\nls")
        self.assertEqual(services.CITY, services.ME["city"])

    def test_chat_time(self):
        import joe
        one, two = {"started": 100, "since": 900, "project": "app"}, {"since": 940, "project": "site"}
        self.assertEqual(joe.chat_time([one], 3865), "chat open for 1:02:45")
        self.assertEqual(joe.chat_time([two, one], 1000), "chat in app open for 15:00\nchat in site open for 1:00")


if __name__ == "__main__":
    unittest.main()
