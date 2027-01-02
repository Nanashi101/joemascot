#!/usr/bin/env python3
"""Joe reads an answer aloud, on this computer only. For Linux.

  python3 speaking.py         get his voices (450 MB)

The voices are ready-made ones for Piper, from free recordings: northern (openslr.org/83, CC BY-SA 4.0), siwis (the SIWIS
recordings, CC BY 4.0) and clartts (clartts.com, CC BY 4.0). Piper itself (GPL) is a separate program.
"""
import atexit
import json
import os
import re
import shutil
import subprocess
import sys
import threading

import brain
from language import language
from system import LINUX

PIPER = "piper-tts==1.9.3"
FROM = "https://huggingface.co/rhasspy/piper-voices/resolve/main/"
VOICES = {  # name: language, folder, file, noise, rhythm, filter, size, checksum, checksum of its settings
    "northern": ("English", "en/en_GB/northern_english_male/medium", "en_GB-northern_english_male-medium", .5, .333, "highpass=f=70", 63221984,
                 "41199d55776c142c151e018cf77bea80ca5f01b7b834f81cd781df5b751bf2fb", "0159d481609238e47e31114496d004b86d7b49d1f95a81adfb6e5ff758d99013"),
    "siwis": ("French", "fr/fr_FR/siwis/medium", "fr_FR-siwis-medium", .5, .333, "highpass=f=70", 63221984,
              "b1d946fd68d0347155fa59bce0a018924abbef3c1561181db45ca463d83963ef", "3b3efdbcdcae930c40d8255527170ec5c87bf05e510b67f53d75fd028df40f43"),
    "clartts": ("Arabic", "ar/ar_JO/clartts/medium", "ar_JO-clartts-medium", .25, .333, "highpass=f=70,afftdn=nr=12:nf=-45:tn=1", 63221984,
                "51b34b7b88800a6c76ec6e7ea9a6f968b7c8a76803ca7cf4410b0fc801bc8a09", "45a33261eefcb92547bda8a2dd3b3071dc3be1b55a9bdaed266a0dd2deb189bd"),
}
ROOM = 450  # MB that he needs for all of it
PLAYER = ["pacat", "--playback", "--format=s16le", "--channels=1", "--latency-msec=100", "--client-name=Joe"]


def folder():
    return os.path.join(os.path.dirname(brain.folder()), "voice")


def python():
    return os.path.join(folder(), "piper", "bin", "python")


def file(name):
    return os.path.join(folder(), VOICES[name][2] + ".onnx")


def possible():
    """Does this computer have the programs that play his voice?"""
    return bool(LINUX and shutil.which("pacat") and shutil.which("ffmpeg"))


def ready_file():
    return os.path.join(folder(), "ready")


def can_speak():
    """Has he everything? The file is only there when Piper was installed to the end."""
    return bool(possible() and os.path.exists(python()) and os.path.exists(ready_file())
                and all(os.path.exists(file(name)) and os.path.exists(file(name) + ".json") for name in VOICES))


def voice_for(text):
    """The name of the voice, or None for a language he can't speak."""
    spoken = language(text) or "English"
    return next((name for name, voice in VOICES.items() if voice[0] == spoken), None)


def aloud(text):
    """What to say, paragraph by paragraph: no code, links, source numbers, signs or emojis."""
    text = re.sub(r"```.*?(```|$)", " ", text, flags=re.S)
    text = re.sub(r"\[([^\]]+)\]\(https?://[^)]*\)", r"\1", text)
    text = re.sub(r"https?://\S+|\[\d+(?:, ?\d+)*\]", "", text)
    text = re.sub(r"^\s*(?:[-*•>]|#+)\s+", "", text, flags=re.M)
    text = re.sub(r"[*`_#|~\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200D]", "", text)
    parts = (re.sub(r"\s+", " ", line).strip() for line in text.split("\n"))
    return [re.sub(r"(\w)$", r"\1.", part) for part in parts if re.search(r"\w", part)]


class Speaking:
    """Starts at once. ended(good) is called from another thread, but not after stop()."""

    def __init__(self, name, parts, ended, player=None):
        _, _, _, noise, rhythm, sound, *_ = VOICES[name]
        with open(file(name) + ".json", encoding="utf-8") as f:
            rate = str(json.load(f)["audio"]["sample_rate"])
        self.ended, self.stopped, self.chain = ended, False, []
        raw = ["-f", "s16le", "-ar", rate, "-ac", "1"]
        here = os.path.dirname(os.path.abspath(__file__))
        try:
            source = self.start([python(), "-I", os.path.join(here, "say.py")], subprocess.PIPE)
            filtered = self.start(["ffmpeg", "-v", "error", "-nostdin", "-probesize", "32", *raw, "-i", "pipe:0", "-af", sound,
                                   *raw, "-flush_packets", "1", "pipe:1"], source.stdout)
            self.start(player or [*PLAYER, f"--rate={rate}"], filtered.stdout, subprocess.DEVNULL)
            source.stdout.close()  # so that each one notices when the next one is gone
            filtered.stdout.close()
            source.stdin.write(json.dumps({"model": file(name), "noise": noise, "rhythm": rhythm, "parts": parts}).encode() + b"\n")
            source.stdin.close()
        except OSError:
            self.stop()
            raise
        atexit.register(self.stop)
        threading.Thread(target=self.wait, daemon=True).start()

    def start(self, command, given, out=subprocess.PIPE):
        self.chain.append(subprocess.Popen(command, stdin=given, stdout=out, stderr=subprocess.DEVNULL))
        return self.chain[-1]

    def wait(self):
        good = all([process.wait() == 0 for process in reversed(self.chain)])
        atexit.unregister(self.stop)
        if not self.stopped:
            self.ended(good)

    def stop(self):
        """Quiet, at once."""
        self.stopped = True
        for process in reversed(self.chain):
            if process.poll() is None:
                process.kill()


def install(tell=print):
    place = folder()
    os.makedirs(place, exist_ok=True)
    if shutil.disk_usage(place).free < 1200 * 1000000:
        raise OSError("There isn't enough room on the disk. I need 1200 MB.")
    for name, (_, where, title, _, _, _, size, checksum, settings) in VOICES.items():
        if not os.path.exists(file(name)) or os.path.getsize(file(name)) != size:
            tell(f"Getting the voice {name}...")
            brain.download(f"{FROM}{where}/{title}.onnx", file(name), checksum, tell)
        if not os.path.exists(file(name) + ".json"):
            brain.download(f"{FROM}{where}/{title}.onnx.json", file(name) + ".json", settings, lambda words: None)
    tell("Getting Piper, which speaks...")
    subprocess.run([sys.executable, "-m", "venv", os.path.join(place, "piper")], check=True, stdout=subprocess.DEVNULL)
    subprocess.run([python(), "-m", "pip", "-q", "install", PIPER], check=True)
    with open(ready_file(), "w", encoding="utf-8") as f:
        f.write(PIPER)


if __name__ == "__main__":
    try:
        install()
    except (OSError, subprocess.CalledProcessError) as problem:
        sys.exit(f"{problem}\nTry again with: python3 speaking.py")
    print("Joe can speak now. Click the speaker under an answer." if can_speak() else "Joe also needs pacat and ffmpeg: sudo apt install pulseaudio-utils ffmpeg")
