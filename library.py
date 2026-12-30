"""Joe's library: books, articles and guidelines he looks things up in when he helps you write.

Put files in ~/.local/share/joemascot/library. Nothing is trained: for each question Joe finds
the passages that fit and gives them to the model.
"""
import os
import re

from assistant import words
from chat import best, pieces, read_file

GUIDE = "Writing guidelines.md"
BOOK = 4_000_000  # characters kept of one book
USUAL = words("write writing written make better good help please improve text need want give following")


class Library:
    def __init__(self, folder):
        self.folder, self.books = folder, {}

    def names(self):
        try:
            return sorted(n for n in os.listdir(self.folder)
                          if not n.startswith(".") and os.path.isfile(os.path.join(self.folder, n)))
        except OSError:
            return []

    def book(self, name):
        """The parts of a book, read again only when the file has changed."""
        path = os.path.join(self.folder, name)
        try:
            stamp = os.path.getmtime(path)
            if self.books.get(name, (None,))[0] != stamp:
                text = read_file(path, BOOK, scans=False)[1]  # it would take minutes while you wait
                parts = (["## " + p.strip() for p in text.split("\n## ")[1:]] if name.endswith(".md") and "\n## " in text
                         else pieces(" ".join(text.split("\n")) if text.count("\n\n") < 5 else
                                     "\n".join(" ".join(p.split()) for p in text.split("\n\n")), 450))
                self.books[name] = stamp, parts
            return self.books[name][1]
        except (OSError, ValueError):
            return []  # pictures, scans and broken files have nothing to say

    def about(self, question):
        """[(book, passage)]: the guidelines that fit, then the best passage from the books."""
        # Only what you ask for counts, not the text you want help with.
        task = re.split(r":\s|\n", question.strip(), maxsplit=1)[0][:250]
        asked = words(task) - USUAL
        found = []
        sections = self.book(GUIDE)
        titles = [len(asked & words(section.split("\n")[0])) for section in sections]
        fit = sorted((i for i in range(len(sections)) if titles[i]), key=lambda i: -titles[i])[:2]
        if fit:
            found.append((GUIDE, "\n".join(sections[i] for i in fit)[:1400]))
        need = min(2, len(asked))  # one shared word is an accident, two are a subject
        parts = [(name, part) for name in self.names() if name != GUIDE for part in self.book(name)
                 if len(part) > 120 and len(re.findall(r"\d+", part)) < 7 and len(asked & words(part)) >= need > 0]
        passage = best([part for _, part in parts], " ".join(asked), 600, need=True)
        for name in dict.fromkeys(name for name, part in parts if part in passage) if passage else ():
            found.append((name, "\n".join(part for n, part in parts if n == name and part in passage)))
        return found
