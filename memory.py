"""One page with everything Joe knows about you: memory.md.

It is made from your notes and from what he learned. The model writes the summary at the top. Below it are
your own words, and only those are used for answers, because a summary can be wrong.
"""
import hashlib
import os
import re

from assistant import words
from cat import NAME
from reflect import HOW

COMMAND = re.compile(r"^\s*(?:/memory(-update)?|(?:joe,?\s+)?what do you (?:know|remember)(?: about me)?\s*[?.!]*)\s*$", re.IGNORECASE)
RULES = (f'Write a short profile of {NAME} from the things {NAME} said. Write about {NAME} in the third person: start with '
         f'"{NAME}", and never write "I", "my", "he", "she", "his" or "her": repeat the name instead. Use only these facts and add nothing. Two to five plain sentences.')
SUMMARY = "## In short (written by the AI, can be wrong)"


def checked(summary, source):
    """Only the sentences that your own words support: no new names or numbers, and mostly words you used."""
    said = words(source)
    known = {w.lower() for w in re.findall(r"\w+", source + " " + NAME)}
    kept = []
    for sentence in re.split(r"(?<!\bDr\.)(?<!\bMr\.)(?<!\bMs\.)(?<!\bProf\.)(?<=[.!?])\s+", " ".join(summary.split())):
        inside = re.findall(r"\w+", sentence)[1:]
        strange = [w for w in inside if (w[0].isupper() or w[0].isdigit()) and w.lower() not in known]
        content = words(sentence) - words(NAME) - {"they", "their", "while", "curre"}
        if (content and not strange and len(content & said) >= max(2, 0.4 * len(content))
                and not re.search(r"\b(?:I|my|me)\b", sentence)):
            kept.append(sentence)
    return " ".join(kept)


class Memory:
    def __init__(self, path, notes, learned):
        self.path, self.notes, self.learned = path, notes, learned

    def facts(self):
        return list(dict.fromkeys(n for n in self.notes.all() + self.learned.all() if not HOW.search(n)))

    def wishes(self):
        return list(dict.fromkeys(n for n in self.notes.all() + self.learned.all() if HOW.search(n)))

    def stamp(self):
        return hashlib.sha256("\n".join(self.facts()).encode()).hexdigest()[:12]

    def summary(self):
        """The saved summary, if nothing has changed since it was written."""
        try:
            with open(self.path, encoding="utf-8") as f:
                text = f.read()
        except (OSError, ValueError):
            return ""
        found = re.search(re.escape(SUMMARY) + r"\n(.*?)\n\n", text, re.DOTALL)
        return found[1] if found and f"<!-- {self.stamp()} -->" in text else ""

    def text(self, summary=None):
        facts, wishes, summary = self.facts(), self.wishes(), self.summary() if summary is None else summary
        if not facts and not wishes:
            return "I know nothing about you yet. Say \"remember that...\", or just talk to me."
        parts = [f"# What Joe knows about {NAME}"]
        if summary:
            parts.append(f"{SUMMARY}\n{summary}")
        if facts:
            parts.append("## In your own words\n" + "\n".join("- " + line for line in facts))
        if wishes:
            parts.append("## How you like answers\n" + "\n".join("- " + line for line in wishes))
        return "\n\n".join(parts)

    def save(self, summary=None):
        summary = self.summary() if summary is None else summary
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path + ".tmp", "w", encoding="utf-8") as f:
            f.write(self.text(summary) + "\n\nJoe rewrites this page. To change it, tell him to forget something, or edit notes.md or "
                    "learned.md.\n" + (f"<!-- {self.stamp()} -->\n" if summary else ""))
        os.replace(self.path + ".tmp", self.path)

    def refresh(self, brain, done=lambda: None):
        """Bring the page up to date. The summary only when the model is loaded and has nothing else to do."""
        try:
            self.save()
        except OSError:
            return False
        facts = self.facts()[-30:]
        if len(facts) < 2 or self.summary() or brain.busy or not brain.ready():
            return False
        stamp = self.stamp()

        def written(text, finished, good):
            if finished and good and stamp == self.stamp():
                try:
                    self.save(checked(text, "\n".join(facts)))
                    done()
                except OSError:
                    pass
        brain.run([{"role": "system", "content": RULES}, {"role": "user", "content": "\n".join("- " + f for f in facts)}],
                  written, 220, low=True)
        return True
