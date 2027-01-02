"""Joe writes down what you say. Everything stays on this computer: the sound is only in memory, and is gone when the words are there.

The listening model is another one than the brain. It is only in memory while you speak.
"""
import array
import base64
import io
import json
import os
import re
import shutil
import subprocess
import threading
import time
import wave

from gi.repository import GLib

import brain
from assistant import Socket, healthy
from system import LINUX, engine_address, free_memory, start_engine, state_dir, stop_engine, threads

RATE = 16000  # samples a second, of two bytes
PIECE = 25  # seconds that he hears at once: long enough to understand, and short enough to start writing while you speak
LONGEST = 600  # seconds
NEEDS = 1500  # MB of free memory
QUIET = 60  # below this loudness (of 32768) there is only silence
RECORDERS = (["parec", "--format=s16le", f"--rate={RATE}", "--channels=1", "--latency-msec=100"],
             ["arecord", "-q", "-t", "raw", "-f", "S16_LE", "-r", str(RATE), "-c", "1"])


def recorder():
    """The program that reads the microphone, or None."""
    return next((command for command in RECORDERS if LINUX and shutil.which(command[0])), None)


def loudness(sound):
    """The loudest tenth of a second, so that one short word in a long silence still counts."""
    samples = array.array("h", sound[:len(sound) // 2 * 2])
    step = RATE // 10
    return max((sum(abs(s) for s in samples[i:i + step:4]) / len(samples[i:i + step:4]) for i in range(0, len(samples), step)), default=0)


def cut(sound):
    """Where to cut a long recording: at the quietest moment of its last seconds, so that no word is cut in two."""
    step = RATE // 5 * 2  # a fifth of a second, in bytes
    start = (PIECE - 7) * RATE * 2
    quietest = min(range(start, PIECE * RATE * 2, step), key=lambda at: sum(abs(s) for s in array.array("h", sound[at:at + step])))
    return quietest + step // 4 * 2


def as_wav(sound):
    out = io.BytesIO()
    with wave.open(out, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(RATE)
        f.writeframes(sound)
    return base64.b64encode(out.getvalue()).decode()


def plain(answer):
    """The model answers "language French<asr_text>Bonjour." """
    return re.sub(r"^\s*language\s+\S*?\s*<asr_text>|^\s*language \w+\s*$|</?asr_text>", "", answer).strip()


class Listening:
    """tell(words, finished, problem) is called from the main thread: first for every piece of text, and once at the end.
    Make it and stop it from the main thread."""

    def __init__(self, tell, folder=None, command=None):
        folder = folder or brain.folder()
        self.tell, self.process, self.heard, self.ended = tell, None, False, False
        self.sound, self.lock, self.done = bytearray(), threading.Lock(), threading.Event()
        self.microphone = subprocess.Popen(command or recorder(), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
        self.socket = os.path.join(state_dir(), "listen.sock")
        try:
            host, extra = engine_address(self.socket)
            self.process = start_engine([os.path.join(folder, "engine", "llama-server"), "-m", os.path.join(folder, brain.EARS[0][0]),
                                         "--mmproj", os.path.join(folder, brain.EARS[1][0]), *host, "--offline", "--no-ui", "-c", "2048", "-np", "1",
                                         "-t", str(threads()), "--cache-ram", "0"], extra)
        except OSError:
            self.microphone.kill()
            raise
        threading.Thread(target=self.record, daemon=True).start()
        threading.Thread(target=self.work, daemon=True).start()

    def record(self):
        total = 0
        while total < LONGEST * RATE * 2 and (some := self.microphone.stdout.read(3200)):
            total += len(some)
            with self.lock:
                self.sound += some
        self.finish()
        self.done.set()  # only now: the last words were still on their way

    def finish(self):
        """You have said everything. What is left is still written down."""
        if self.microphone.poll() is None:
            self.microphone.terminate()

    def work(self):
        problem = ""
        try:
            end = time.monotonic() + 60
            while not healthy(self.socket):
                if self.process.poll() is not None or time.monotonic() > end:
                    raise OSError("the model did not load")
                time.sleep(.2)
            while not self.ended:
                last = self.done.is_set()
                with self.lock:
                    size = len(self.sound) // 2 * 2
                    size = cut(self.sound) if size >= PIECE * RATE * 2 else size if last else 0
                    piece = bytes(self.sound[:size])
                    del self.sound[:size]
                if piece and loudness(piece) > QUIET:
                    words = plain(self.write(piece))
                    if words:
                        self.heard = True
                        GLib.idle_add(self.pass_on, words, False, "")
                elif last and not size:
                    break
                elif not piece:
                    self.done.wait(.2)
            problem = "" if self.heard else "I heard nothing. Is the microphone on?"
        except Exception:  # the engine crashed or ran out of memory
            problem = "Sorry, I couldn't write that down. Try again?"
        GLib.idle_add(self.pass_on, "", True, problem)

    def write(self, sound):
        connection = Socket(self.socket)
        connection.timeout = 180
        try:
            connection.request("POST", "/v1/chat/completions", json.dumps({"temperature": 0, "max_tokens": 400, "messages": [
                {"role": "user", "content": [{"type": "input_audio", "input_audio": {"data": as_wav(sound), "format": "wav"}}]}]}),
                {"Content-Type": "application/json"})
            return json.loads(connection.getresponse().read())["choices"][0]["message"]["content"]
        finally:
            connection.close()

    def pass_on(self, words, finished, problem):
        if not self.ended:
            if finished:
                self.stop()
            self.tell(words, finished, problem)
        return False

    def stop(self):
        """Forget everything, at once."""
        self.ended = True
        self.finish()
        self.microphone.wait()
        self.microphone.stdout.close()
        if self.process:
            stop_engine(self.process)
            self.process = None
        self.sound.clear()


def place(ai):
    """Is there room in the memory to listen? The everyday brain steps aside when it isn't busy, and comes back with your next question."""
    if free_memory() < NEEDS and not ai.busy:
        ai.stop()
    return free_memory() >= NEEDS
