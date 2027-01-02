#!/usr/bin/env python3
"""Downloads Joe's AI and picks the size that suits this computer.

  python3 brain.py            choose for me
  python3 brain.py small      or medium, or large
  python3 brain.py ears       also get what he needs to write down what you say (1 GB)

It measures how fast he writes. If that is too slow, it takes a smaller model.
"""
import hashlib
import os
import platform
import shutil
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.request
import zipfile

from system import LINUX, MAC, WINDOWS, total_memory, threads

BUILD = "b13810"
ENGINES = {  # system and processor: file, checksum
    ("linux", "x64"): ("ubuntu-x64.tar.gz", "b706b790b13ab9320bcfe9e1c6ea9c7d0bd67b9f29d6859cb7fa708b3fa6438d"),
    ("linux", "arm64"): ("ubuntu-arm64.tar.gz", "17571bc337de55b5fed9cb158ef2a4941b4cd63e9094097d6dc6e392bde15111"),
    ("windows", "x64"): ("win-cpu-x64.zip", "569042e4175c4c478a426aed1d6493c658fe41ae4217b60791125d998faa8e88"),
    ("windows", "arm64"): ("win-cpu-arm64.zip", "f0e141d5580350070eb6a6473aac0a9a7ec62756a0bcaeec46eb73b83289ed28"),
    ("mac", "arm64"): ("macos-arm64.tar.gz", "cd053a6d0989273f9527c96f09f9de423dabf3940d7a9f6f1572f6f0f812c192"),
}
MODELS = {  # size: name, version, checksum, MB
    "small": ("0.8B", "6ab461498e2023f6e3c1baea90a8f0fe38ab64d0", "bd258782e35f7f458f8aced1adc053e6e92e89bc735ba3be89d38a06121dc517", 533),
    "medium": ("2B", "f6d5376be1edb4d416d56da11e5397a961aca8ae", "aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223", 1281),
    "large": ("4B", "e87f176479d0855a907a41277aca2f8ee7a09523", "00fe7986ff5f6b463e62455821146049db6f9313603938a70800d1fb69ef11a4", 2741),
}
SIZES = list(MODELS)
EARS = [("listen.gguf", "Qwen3-ASR-0.6B-Q8_0.gguf", "05c9e10cecb37f6fc0cac0e786195dba82f12c15021f0b8a09473dbf3b6f090d", 804749536),
        ("listen-sound.gguf", "mmproj-Qwen3-ASR-0.6B-Q8_0.gguf", "3b5e371a03e7d14bc1b5a66f38ff3c5eec3a99b3f96deb72b3814da9adafb16d", 214392544)]
TOO_SLOW = 6  # words, more or less, that he should write each second


def folder():
    return os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "joemascot", "ai")


def choose(memory, cores, mac):
    """The size to try first. memory is in MB. The graphics part of a Mac's M chip makes it quick."""
    if memory < 6000 or cores < 4 and not mac:
        return "small"
    return "large" if memory > 15000 and (mac or cores >= 12) else "medium"


def processor():
    # Python for Intel can run on an ARM version of Windows, and then says it is on Intel.
    name = (os.environ.get("PROCESSOR_ARCHITEW6432") or os.environ.get("PROCESSOR_IDENTIFIER", "") if WINDOWS else platform.machine()).lower()
    return "arm64" if "arm" in name or "aarch64" in name else "x64"


def download(url, path, checksum, tell=print):
    """Continue where it stopped, and refuse a file that isn't exactly the expected one."""
    part = path + ".part"
    for attempt in range(5):
        have = os.path.getsize(part) if os.path.exists(part) else 0
        request = urllib.request.Request(url, headers={"User-Agent": "joemascot", **({"Range": f"bytes={have}-"} if have else {})})
        try:
            with urllib.request.urlopen(request, timeout=60) as reply, open(part, "ab" if reply.status == 206 else "wb") as f:
                have = have if reply.status == 206 else 0
                size, shown = have + int(reply.headers.get("Content-Length") or 0), -1
                while block := reply.read(1 << 20):
                    f.write(block)
                    have += len(block)
                    if size and have * 10 // size > shown:
                        shown = have * 10 // size
                        tell(f"  {shown * 10}% of {size >> 20} MB")
        except urllib.error.HTTPError as problem:
            if problem.code != 416:  # 416: all of it is here already
                raise
        except OSError:
            if attempt == 4:
                raise
            time.sleep(2)
            continue
        total = hashlib.sha256()
        with open(part, "rb") as f:
            while block := f.read(1 << 20):
                total.update(block)
        if total.hexdigest() == checksum:
            os.replace(part, path)
            return
        os.remove(part)
    raise OSError("The download keeps arriving damaged.")


def get_engine(place, tell=print):
    system = "windows" if WINDOWS else "mac" if MAC else "linux"
    if (system, processor()) not in ENGINES:
        raise OSError("There is no AI engine for this processor. Joe works without it, but he can't chat.")
    name, checksum = ENGINES[system, processor()]
    program = "llama-server.exe" if WINDOWS else "llama-server"
    if os.path.exists(os.path.join(place, "engine", program)):
        return
    tell("Getting the AI engine...")
    with tempfile.TemporaryDirectory(dir=place) as work:
        packed, out = os.path.join(work, "packed"), os.path.join(work, "out")
        download(f"https://github.com/ggml-org/llama.cpp/releases/download/{BUILD}/llama-{BUILD}-bin-{name}", packed, checksum, tell)
        if name.endswith(".zip"):
            with zipfile.ZipFile(packed) as z:
                z.extractall(out)
        else:
            with tarfile.open(packed) as t:
                t.extractall(out)
        found = next(base for base, _, files in os.walk(out) if program in files)
        shutil.move(found, os.path.join(place, "engine"))


def get_model(place, size, tell=print):
    name, version, checksum, mb = MODELS[size]
    path = os.path.join(place, "model.gguf")
    if os.path.exists(path) and os.path.getsize(path) // 1000000 in (mb - 1, mb):
        return
    if shutil.disk_usage(place).free < (mb + 500) * 1000000:
        raise OSError(f"There isn't enough room on the disk. I need {mb + 500} MB.")
    tell(f"Getting the {size} brain ({mb} MB)...")
    download(f"https://huggingface.co/unsloth/Qwen3.5-{name}-GGUF/resolve/{version}/Qwen3.5-{name}-Q4_K_M.gguf", path, checksum, tell)


def can_hear(place):
    return all(os.path.exists(path) and os.path.getsize(path) == size for path, size in ((os.path.join(place, file), size) for file, _, _, size in EARS))


def get_ears(place, tell=print):
    """The model that writes down what you say."""
    if shutil.disk_usage(place).free < 1600 * 1000000:
        raise OSError("There isn't enough room on the disk. I need 1600 MB.")
    for file, name, checksum, size in EARS:
        path = os.path.join(place, file)
        if not os.path.exists(path) or os.path.getsize(path) != size:
            download(f"https://huggingface.co/ggml-org/Qwen3-ASR-0.6B-GGUF/resolve/main/{name}", path, checksum, tell)


def speed():
    """Words (tokens) per second, or 0 if he couldn't answer. Uses the same way of asking as Joe."""
    import http.client
    import json

    import system
    place = folder()
    path = os.path.join(system.state_dir(), "ai-test.sock")
    host, extra = system.engine_address(path)
    process = system.start_engine([os.path.join(place, "engine", "llama-server"), "-m", os.path.join(place, "model.gguf"), *host,
                                   "--offline", "--no-ui", "-c", "2048", "-np", "1", "-t", str(threads()), "--reasoning", "off"], extra)

    def ask(method, where, body=None):
        connection = http.client.HTTPConnection("localhost")
        connection.sock, headers = system.connect(path, 120)
        try:
            connection.request(method, where, json.dumps(body) if body else None, {"Content-Type": "application/json", **headers})
            reply = connection.getresponse()
            return reply.status, json.loads(reply.read())
        finally:
            connection.close()
    try:
        end = time.monotonic() + 120
        while time.monotonic() < end and process.poll() is None:
            try:
                if ask("GET", "/health")[0] == 200:
                    break
            except (OSError, ValueError, http.client.HTTPException):
                pass
            time.sleep(0.3)
        status, answer = ask("POST", "/v1/chat/completions", {
            "messages": [{"role": "user", "content": "Why is the sky blue? Answer in three sentences."}], "max_tokens": 60})
        return answer["timings"]["predicted_per_second"] if status == 200 else 0
    except (OSError, ValueError, KeyError, http.client.HTTPException):
        return 0
    finally:
        system.stop_engine(process)


def install(size=None, tell=print):
    place, asked = folder(), size
    os.makedirs(place, exist_ok=True)
    size = size or choose(total_memory(), os.cpu_count() or 2, MAC)
    get_engine(place, tell)
    while True:
        get_model(place, size, tell)
        fast = speed()
        tell(f"The {size} brain writes about {fast:.0f} words a second here.")
        if asked or fast >= TOO_SLOW or size == "small":
            return size, fast
        size = SIZES[SIZES.index(size) - 1]
        tell("That is slow, so I'll take a smaller one.")


if __name__ == "__main__":
    wanted = sys.argv[1] if len(sys.argv) > 1 else None
    if wanted == "ears":
        try:
            get_ears(folder())
        except OSError as problem:
            sys.exit(f"{problem}\nTry again with: python3 brain.py ears")
        sys.exit(print("Joe can listen now. Click the microphone in his big window."))
    if wanted not in (None, *SIZES):
        sys.exit(__doc__)
    try:
        if not install(wanted)[1]:
            sys.exit("The AI is here, but it didn't answer. Joe works, except for the chat.")
    except OSError as problem:
        sys.exit(f"{problem}\nJoe works without the AI, except for the chat. Try again with: python3 brain.py")
