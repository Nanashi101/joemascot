"""How Joe learns from a finished chat.

The model is too small to write its own conclusions: it makes some up. So the code collects the
sentences in which you say something about yourself, the model only chooses which of them will
still matter later, and they are saved in your own words. Wishes about his answers, such as
"too long", are kept without asking the model.
"""
import re

from assistant import NOT_FOUND, Notes, words

ABOUT_YOU = re.compile(r"\b(?:I|I'm|I’m|I've|I’ve|I'll|my|je|j'\w+|mon|ma|mes)\b|(?:^|\s)(?:أنا|عندي|أدرس|أحب)", re.IGNORECASE)
HOW = re.compile(r"\btoo (?:long|short|formal|simple|complicated|vague|many|much)\b|\b(?:shorter|longer|simpler)\b"
                 r"|\b(?:please|always|never|don't|don’t|do not|stop|prefer|like it when)\b.*\b(?:answers?|answering|"
                 r"repl(?:y|ies)|explain\w*|examples?|short|brief|details?|lists?|language|english|french|arabic|darija|tone|"
                 r"words?|meaning|rewrit\w*|emojis?|step by step|sources?)\b"
                 r"|\bplus (?:court|long|simple)\b", re.IGNORECASE)
LEARNED = re.compile(r"^\s*(?:/learned|(?:joe,?\s+)?what (?:did|have) you learn(?:ed|t)?(?: about me| from me)?\s*\??)\s*$", re.IGNORECASE)
SECRET = re.compile(r"password|passcode|\bpin\b|mot de passe|api key|credit card|كلمة السر", re.IGNORECASE)
MOST, STYLES = 60, 5  # sentences kept, and how many wishes about answers he is reminded of


def sentences(message):
    """What you said yourself. Text after a colon or on a new line is usually pasted."""
    line = message.strip().split("\n")[0]
    line = re.split(r":\s", line, maxsplit=1)[0] if ":" in line else line
    for sentence in re.split(r"(?<!\bDr\.)(?<!\bMr\.)(?<!\bMs\.)(?<!\bMrs\.)(?<!\bProf\.)(?<=[.!?؟])\s+", line):
        if sentence.endswith(("?", "؟")):  # "I study physics, what is an atom?" still says something
            sentence = sentence.rpartition(",")[0]
        yield sentence.strip().rstrip(".!,")


def candidates(messages):
    found = []
    for m in messages:
        if m["role"] != "user" or m.get("web"):
            continue
        for sentence in sentences(m["text"]):
            style = bool(HOW.search(sentence))
            if (11 < len(sentence) < 200 and not SECRET.search(sentence) and sentence not in found
                    and (style or ABOUT_YOU.search(sentence) and not m.get("writing"))):
                found.append(sentence)
    return found[-10:]


def question(lines):
    rules = ("Someone said these numbered things to an assistant. Which ones will still be useful in other chats, weeks from now? "
             "Useful: who they are, their studies, work, people, projects, deadlines, tastes, and how they want answers to be. "
             "Not useful: small talk, a passing mood, or a request for one single task. "
             "Reply with only the numbers of all the useful ones, separated by commas, or NONE.")
    return [{"role": "system", "content": rules},
            {"role": "user", "content": "\n".join(f"{i}. {line}" for i, line in enumerate(lines, 1))}]


class Learned(Notes):
    """learned.md: the same kind of file as your notes, but Joe adds to it himself."""

    def styles(self):
        return [note for note in self.all() if HOW.search(note)][-STYLES:]

    def style(self):
        """For the model: how you want answers to be."""
        found = self.styles()
        return "Earlier wishes about your answers, follow them: " + " / ".join(found) if found else ""

    def about(self, asked):
        return [note for note in super().about(asked) if not HOW.search(note)][:4]

    def add(self, found):
        """Keeps what is new, and returns it."""
        known, new = [words(note) for note in self.all()], []
        for line in found:
            mine = words(line)
            if mine and not any(len(mine & other) >= 0.8 * len(mine) for other in known):
                new.append(line)
                known.append(mine)
        if new:
            lines = self.lines() or ["# What Joe learned from your chats, in your own words. Delete or change what you like."]
            lines += ["- " + line for line in new]
            extra = len([line for line in lines if self.note(line)]) - MOST
            for line in [line for line in lines if self.note(line)][:max(0, extra)]:
                lines.remove(line)
            self.save(lines)
        return new

    def reflect(self, brain, chat, done=lambda new: None):
        """Think about a chat that you left. Quietly: only while the model is loaded, and any question comes first."""
        fresh = chat["messages"][chat.get("reflected", 0):]
        lines = candidates(fresh)
        if chat.get("temporary") or not lines:
            return False
        wishes = [line for line in lines if HOW.search(line)]
        facts = [line for line in lines if line not in wishes]
        if facts and (brain.busy or not brain.ready()):
            return False

        def keep(found):
            chat["reflected"] = seen
            try:
                done(self.add(found))
            except OSError:
                done([])  # a full disk

        def chosen(text, finished, good):
            if finished and good:
                numbers = {int(n) for n in re.findall(r"\d+", text)}
                keep(wishes + [line for i, line in enumerate(facts, 1) if i in numbers])
        seen = len(chat["messages"])
        if facts:
            brain.run(question(facts), chosen, 30, low=True)
        else:
            keep(wishes)
        return True


def remembered(line, notes, learned):
    """What you told him to remember or forget, and what he learned by himself. None if it's about something else."""
    if LEARNED.match(line):
        return "\n".join("- " + note for note in learned.all()) or "Nothing yet. I look for it when you leave a chat."
    said = notes.obey(line)
    if said == NOT_FOUND:
        said = learned.obey(line)
    return said
