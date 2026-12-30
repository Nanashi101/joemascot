"""Reads scanned pages and photos of text, with Tesseract, on this computer.

  python3 scan.py            on a Mac: get the languages (the installer does this)
"""
import concurrent.futures
import os
import re
import shutil
import subprocess
import tempfile

from system import LINUX, MAC, QUIETLY, threads

PICTURES = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff", ".gif")
MOST = 60  # pages
DATA = "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/4.1.0/"
CHECKSUMS = {"eng": "7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2",
             "fra": "ced037562e8c80c13122dece28dd477d399af80911a28791a66a63ac1e3445ca",
             "ara": "e3206d3dc87fd50c24a0fb9f01838615911d25168f4e64415244b67d2bb3e729",
             "osd": "9cf5d576fcc47564f11265841e5ca839001e7e6f38ff7f7aacf46d15a96b00ff"}  # osd sees the alphabet and which way is up
GET = ("sudo apt install tesseract-ocr tesseract-ocr-fra tesseract-ocr-ara" if LINUX else "the install line in README.md, once more")
SHORT = ["-c", "min_characters_to_try=8"]  # look for the alphabet in short texts too
SMALL = {"env": {**os.environ, "OMP_THREAD_LIMIT": "1"}}  # each page gets one core


def folder():
    return os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "joemascot", "scan")


def program():
    """tesseract with its languages, or None if it isn't installed."""
    found = shutil.which("tesseract") or (MAC and shutil.which("/opt/homebrew/bin/tesseract")) or None
    return found and [found] + (["--tessdata-dir", folder()] if os.path.exists(os.path.join(folder(), "eng.traineddata")) else [])


def languages(tesseract):
    done = subprocess.run([tesseract[0], "--list-langs", *tesseract[1:]], capture_output=True, timeout=20, **QUIETLY)
    return set((done.stdout + done.stderr).decode("utf-8", "replace").split())


def alphabet(tesseract, picture, have):
    """The languages to read a page with. Arabic is another model, so look first."""
    if "ara" in have and "osd" in have:
        done = subprocess.run([tesseract[0], picture, "-", *tesseract[1:], "--psm", "0", *SHORT], capture_output=True, timeout=60, **SMALL, **QUIETLY)
        if b"Script: Arabic" in done.stdout:
            return "ara"
    return "+".join(name for name in ("eng", "fra") if name in have) or "eng"


def read_page(tesseract, picture, language):
    done = subprocess.run([tesseract[0], picture, "-", *tesseract[1:], "-l", language, "--psm", "1", *SHORT], capture_output=True, timeout=120, **SMALL, **QUIETLY)
    text = done.stdout.decode("utf-8", "replace").replace("\f", "")
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)  # words cut at the end of a line
    return re.sub(r"[\u200e\u200f\u202a-\u202e]", "", text).strip()


def ready(name):
    tesseract = program()
    if not tesseract:
        raise ValueError(f"{name} is a scan or a picture. To let me read those, run: {GET}")
    return tesseract


def photo(path):
    """The text in a picture."""
    tesseract = ready(os.path.basename(path))
    import gi
    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf, GLib
    with tempfile.TemporaryDirectory() as place:
        try:
            picture = GdkPixbuf.Pixbuf.new_from_file(path)
        except GLib.Error:
            raise ValueError(f"I couldn't open {os.path.basename(path)}.") from None
        picture = picture.apply_embedded_orientation() or picture  # phones save photos lying on their side
        size = max(picture.get_width(), picture.get_height())
        good = 3000 if size > 3000 else min(size * 2, 2000) if size < 1500 else size
        if good != size:
            picture = picture.scale_simple(max(1, picture.get_width() * good // size), max(1, picture.get_height() * good // size),
                                           GdkPixbuf.InterpType.BILINEAR)
        copy = os.path.join(place, "page.png")
        picture.savev(copy, "png", [], [])
        return read_page(tesseract, copy, alphabet(tesseract, copy, languages(tesseract)))


def pages(path, texts, tell=lambda words: None):
    """The texts of a PDF's pages, with the empty ones read from their picture."""
    empty = [i for i, text in enumerate(texts) if len(re.findall(r"\w", text)) < 15]
    if not empty:
        return texts
    if len(empty) < len(texts) and not program():
        return texts  # most of it can be read, and those pages may just be empty
    tesseract, texts, count = ready(os.path.basename(path)), list(texts), 0
    with tempfile.TemporaryDirectory() as place, concurrent.futures.ThreadPoolExecutor(max(1, threads())) as pool:
        def picture(i, dots=200):
            base = os.path.join(place, str(i))
            subprocess.run(["pdftoppm", "-r", str(dots), "-gray", "-f", str(i + 1), "-l", str(i + 1), "-singlefile",
                            os.path.abspath(path), base], capture_output=True, timeout=60, **QUIETLY)
            return base + ".pgm"
        empty, have = empty[:MOST], languages(tesseract)
        first = picture(empty[0])
        language = alphabet(tesseract, first, have) if os.path.exists(first) else "eng"

        def read(i):
            page = picture(i, 300 if language == "ara" else 200)  # Arabic has finer details
            try:
                return i, read_page(tesseract, page, language) if os.path.exists(page) else ""
            finally:
                if os.path.exists(page):
                    os.remove(page)
        for i, text in pool.map(read, empty):
            texts[i], count = text, count + 1
            tell(f"Reading scanned page {count} of {len(empty)}...")
    return texts


def install():
    """The languages, for systems that don't have them as small packages."""
    from brain import download
    os.makedirs(folder(), exist_ok=True)
    for name, checksum in CHECKSUMS.items():
        path = os.path.join(folder(), name + ".traineddata")
        if not os.path.exists(path):
            download(DATA + name + ".traineddata", path, checksum, lambda words: None)


if __name__ == "__main__":
    if MAC:
        install()
    print("Joe can read scans." if program() else "Tesseract isn't installed.")
