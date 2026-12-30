"""Exam mode: Joe quizzes you on your own notes, and asks again just before you would forget.

The questions are sentences from your text with one important word left out. Plain code makes them, not the AI,
so a question can't contain something that isn't in your notes.

  /exam              questions that are waiting, or from the file in this chat
  /exam biology      questions from one course
  /exam list         your courses
  /exam forget biology
"""
import collections
import datetime
import difflib
import json
import os
import re
import unicodedata

COMMAND = re.compile(r"^/exam(?:\s+(.*))?$", re.IGNORECASE | re.DOTALL)
STOP = re.compile(r"^\W*(?:stop|quit|enough|exit|arr[eê]te|توقف|كفى)\W*$", re.IGNORECASE)
UNKNOWN = re.compile(r"^\W*(?:\?+|idk|i don'?t know|no idea|skip|pass|je (?:ne )?sais pas|لا أعرف)\W*$", re.IGNORECASE)
DAYS = (1, 3, 7, 16, 35, 80)  # until the next time, after 1, 2, 3... right answers in a row
ROUND, PER_FILE = 10, 60
QUIET = 20 * 60  # after this many seconds without an answer the exam is over
DEFINES = re.compile(r"\b(?:is|are|was|were|means?|called|known as|defined|consists?|refers?|contains?|produces?|causes?|"
                     r"est|sont|appel[ée]e?s?|désigne|signifie|هو|هي|تسمى|يسمى)\b", re.IGNORECASE)
COMMON = set("""about above after again against almost along already also although always among another around because become before
behind being below between both cannot could different during each either enough every example figure first following from general given
great group have having however important including into itself large later least less like little made main make many means might more most
much must near never next often only other others over part parts people place point possible quite rather same second section several
should show shown since small some something still such than that their them then there therefore these they thing things this those though
three through thus time together toward under until upon used using usually very well were what when where whether which while whole whose
will with within without would year years your called known defined consists contains refers produces causes chapter page
alors ainsi après aussi autre autres avant avec avoir beaucoup cela celle celui certains cette ceux chaque chez comme comment contre dans
depuis deux donc dont elle elles encore entre être étaient était fait faire leur leurs lorsque mais même moins nous notre parce pendant
peut peuvent plus plusieurs pour pourquoi quand quelque quelques sans selon sont sous souvent sur tous tout toute toutes très trois vers
votre vous appelée appelé désigne signifie exemple partie
هذا هذه ذلك التي الذي الذين على إلى عن مع بين كان كانت يكون تكون كما أيضا حيث عند بعد قبل خلال لكن""".split())


def simple(text):
    text = unicodedata.normalize("NFKD", text).casefold()
    return " ".join("".join(c if c.isalnum() else " " for c in text if not unicodedata.combining(c)).split())


def make(text):
    """[(sentence with a gap, the missing word, the whole sentence)] from a text."""
    text = re.sub(r"-\n(?=[a-zà-ÿ])", "", text)
    paragraphs = [" ".join(p.split()) for p in re.split(r"\n\s*\n|\n(?=\s*[-*•\d#])", text)]
    sentences = [s.strip(" -*•#\t") for p in paragraphs for s in re.split(r"(?<=[.!?؟])\s+(?=[^\Wa-z])", p)]
    sentences = list(dict.fromkeys(s for s in sentences if 45 <= len(s) <= 260 and s[-1] in ".!؟" and s.count(" ") >= 6))
    words = [re.findall(r"[^\W\d_]{4,}", s) for s in sentences]
    spread = collections.Counter(w for found in words for w in {w.casefold() for w in found})
    made = []
    for sentence, found in zip(sentences, words):
        if re.match(r"(?:it|this|these|they|he|she|il|elle|ils|elles|ce|cette|هو|هي)\b", sentence, re.IGNORECASE):
            continue  # nobody knows what "it" is without the sentence before
        best, score = None, 0
        verb = DEFINES.search(sentence)
        for word in found:
            low = word.casefold()
            if low in COMMON or len(low) < 5 and not word[0].isupper() and word.isascii():
                continue
            points = min(spread[low], 6) + min(len(low), 12) / 4 - (4 if spread[low] > max(8, len(sentences) // 4) else 0)
            if verb and sentence.find(word) < verb.start():
                points += 3  # what the sentence explains
            if word[0].isupper() and not sentence.startswith(word):
                points += 1.5
            if points > score:
                best, score = word, points
        if best:
            gap = re.sub(rf"(?<!\w){re.escape(best)}(?!\w)", "_____", sentence, flags=re.IGNORECASE)
            made.append((score + (2 if verb else 0), len(made), gap, best, sentence))
    chosen = sorted(sorted(made, reverse=True)[:PER_FILE], key=lambda m: m[1])
    return [(gap, word, sentence) for _, _, gap, word, sentence in chosen]


def right(given, wanted):
    """Small spelling mistakes and extra words are fine."""
    given, wanted = simple(given), simple(wanted)
    if not given or len(given) > 80:
        return False
    if wanted in given.split():
        return not {"not", "no", "pas"} & set(given.split())
    return max(difflib.SequenceMatcher(None, part, wanted).ratio() for part in given.split() + [given]) >= 0.83


class Exam:
    def __init__(self, path):
        self.path, self.courses, self.queue, self.now, self.score, self.last, self.course = path, {}, [], None, [0, 0], 0, ""
        try:
            with open(path, encoding="utf-8") as f:
                old = json.load(f)
            self.courses = {str(name): [{"q": str(c["q"]), "a": str(c["a"]), "s": str(c["s"]), "box": int(c["box"]), "due": str(c["due"])}
                                        for c in cards] for name, cards in old.items()}
        except FileNotFoundError:
            pass
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            if os.path.exists(path):
                os.replace(path, path + ".broken")

    def save(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path + ".tmp", "w", encoding="utf-8") as f:
            json.dump(self.courses, f, ensure_ascii=False, indent=1)
        os.replace(self.path + ".tmp", self.path)

    def learn(self, name, text):
        """Make questions from a file. What you already know of it is kept."""
        name = os.path.splitext(name)[0]
        old = {c["s"]: c for c in self.courses.get(name, [])}
        cards = [old.get(s) or {"q": q, "a": a, "s": s, "box": 0, "due": ""} for q, a, s in make(text)]
        if cards:
            self.courses[name] = cards
            self.save()
        return name, len(cards)

    def waiting(self, today, course=None):
        """Questions to ask today: the ones you have seen first, then new ones."""
        cards = [c for name, cards in self.courses.items() if course in (None, name) for c in cards if c["due"] <= str(today)]
        return sorted(cards, key=lambda c: (not c["due"], c["due"]))

    def due(self, today):
        """How many you have seen before and should see again."""
        return sum(bool(c["due"]) for c in self.waiting(today))

    def active(self, now):
        if self.now and now - self.last > QUIET:
            self.now, self.queue = None, []
        return self.now is not None

    # --- the conversation -----------------------------------------------------
    def turn(self, line, files, now):
        """What Joe says to a line, or None if it has nothing to do with an exam."""
        asked = COMMAND.match(line.strip())
        if asked:
            return self.start((asked[1] or "").strip(), files, now)
        if not self.active(now) or line.startswith("/"):
            return None
        self.last = now
        if STOP.match(line):
            return self.end("Giving up. Noted.")
        return self.judge(line, now)

    def start(self, wanted, files, now):
        today, low = datetime.date.fromtimestamp(now), wanted.lower()
        if low == "list":
            return "\n".join(f"- {name}: {len(cards)} questions, {len(self.waiting(today, name))} waiting, "
                             f"{sum(c['box'] >= 3 for c in cards)} you know well" for name, cards in self.courses.items()) or self.how()
        if low.startswith("forget "):
            name = self.find(wanted[7:])
            if not name:
                return "I don't have that course. See /exam list"
            self.end()
            del self.courses[name]
            self.save()
            return f"Forgotten: {name}"
        course, note = None, ""
        if wanted:
            course = self.find(wanted)
            if not course:
                return f"I don't have \"{wanted}\". See /exam list, or add a file to a chat and write /exam"
        elif files:
            learned = [self.learn(f["name"], f["text"]) for f in files]
            good = [name for name, count in learned if count]
            if not good:
                return "I found nothing to ask in that file. I need notes with whole sentences."
            course = good[-1]
            note = f"I made {dict(learned)[course]} questions from {course}. "
        cards = self.waiting(today, course)
        if not cards:
            soon = min((c["due"] for name, cards in self.courses.items() if course in (None, name) for c in cards), default="")
            return f"Nothing to repeat today. Next time: {soon}" if soon else self.how()
        self.queue, self.score, self.last, self.course = cards[:ROUND], [0, 0], now, course or "everything"
        return (f"{note}Fill in the missing word. \"?\" if you don't know, \"stop\" to stop.\n\n" + self.next())

    @staticmethod
    def how():
        return "Open the big window, add your notes with + File, and write /exam. I'll ask, you'll sweat."

    def find(self, wanted):
        wanted = simple(wanted)
        return next((name for name in self.courses if wanted and wanted in simple(name)), None)

    def next(self):
        self.now = self.queue.pop(0)
        return f"{sum(self.score) + 1}. {self.now['q']}\n({self.now['a'][0]}…, {len(self.now['a'])} letters)"

    def judge(self, line, now):
        card, today = self.now, datetime.date.fromtimestamp(now)
        good = not UNKNOWN.match(line) and right(line, card["a"])
        card["box"] = min(card["box"] + 1, len(DAYS)) if good else 0
        card["due"] = str(today + datetime.timedelta(days=DAYS[max(0, card["box"] - 1)]))
        self.score[not good] += 1
        self.save()
        said = f"Right: {card['a']}." if good else f"No. It's {card['a']}.\n\"{card['s']}\""
        return said + "\n\n" + (self.next() if self.queue else self.end())

    def end(self, said=""):
        good, bad = self.score
        self.now, self.queue, self.score = None, [], [0, 0]
        if not good + bad:
            return said or "Done."
        words = ("All of them. Who are you and what did you do with my human?" if not bad else
                 "Not bad. For someone who opened the book yesterday." if good > bad else "The book. Open it.")
        return f"{said} {good} of {good + bad} right. {words} The ones you missed come back tomorrow.".strip() if bad else f"{said} {good} of {good} right. {words}".strip()
