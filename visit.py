"""Joe visits: he walks over to a friend's screen with a short message, and walks home again.

It is off until you write /friends for the first time. Nobody needs an account. The message waits up to 12 hours in a
mailbox at ntfy.sh, a free public service. It is encrypted with a key made from the code you give your friends, so
ntfy.sh can't read it. It does see your internet address and when a message is sent.

  /friends                    your code, and your friends
  /friend Sam joe-abc...      add a friend by their code
  /friend forget Sam
  /visit Sam Bring snacks!
  /friends off                no more visits, /friends new makes a new code
"""
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import time
import urllib.request

from cat import NAME

SERVER = "https://ntfy.sh"
CODE = re.compile(r"^joe-[a-z2-7]{32}$")
LONGEST, OLDEST, SIZE = 200, 13 * 3600, 512
HELP = "Like this: /visit Sam Bring snacks!"


def keys(code):
    """The mailbox, and the keys for hiding and for signing a message."""
    return [hashlib.sha256(f"joemascot {use} {code}".encode()).digest() for use in ("mailbox", "hide", "sign")]


def mask(key, nonce, size):
    """Random looking bytes that only someone with the key can make again (HMAC-SHA256 in counter mode)."""
    blocks = (hmac.digest(key, nonce + i.to_bytes(4, "big"), "sha256") for i in range(size // 32 + 1))
    return b"".join(blocks)[:size]


def lock(code, letter):
    """Encrypt, always to the same size, then sign."""
    _, hide, sign = keys(code)
    plain, nonce = json.dumps(letter, ensure_ascii=False).encode(), secrets.token_bytes(16)
    plain = plain.ljust(max(SIZE, -(-len(plain) // SIZE) * SIZE))
    hidden = nonce + bytes(a ^ b for a, b in zip(plain, mask(hide, nonce, len(plain))))
    return base64.b64encode(hidden + hmac.digest(sign, hidden, "sha256")).decode()


def unlock(code, packed):
    """The letter, or None if it wasn't made with this code or was changed."""
    _, hide, sign = keys(code)
    try:
        raw = base64.b64decode(packed, validate=True)
        hidden, signed = raw[:-32], raw[-32:]
        if len(raw) < 64 or not hmac.compare_digest(signed, hmac.digest(sign, hidden, "sha256")):
            return None
        letter = json.loads(bytes(a ^ b for a, b in zip(hidden[16:], mask(hide, hidden[:16], len(hidden) - 16))))
        return {"from": clean(letter["from"], 40), "text": clean(letter["text"], LONGEST), "id": str(letter["id"])[:40], "at": float(letter["at"])}
    except (ValueError, KeyError, TypeError):
        return None


def clean(text, longest):
    return " ".join("".join(c if c.isprintable() else " " for c in str(text)).split())[:longest]


def web(url, data=None):
    request = urllib.request.Request(url, data, {"User-Agent": "joemascot"})
    with urllib.request.urlopen(request, timeout=15) as reply:
        return reply.read(300_000).decode("utf-8", "replace")


class Friends:
    def __init__(self, path):
        self.path, self.on, self.code, self.friends, self.since, self.met = path, False, "", {}, "", []
        try:
            with open(path, encoding="utf-8") as f:
                old = json.load(f)
            friends = {str(n): str(c) for n, c in old["friends"].items() if CODE.match(str(c))}
            if CODE.match(old["code"]):
                self.on, self.code, self.friends = bool(old["on"]), old["code"], friends
                self.since, self.met = str(old["since"]), [str(m) for m in old["met"]]
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass  # nobody yet

    def save(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(os.open(self.path + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
            json.dump({"on": self.on, "code": self.code, "friends": self.friends, "since": self.since, "met": self.met[-100:]}, f, indent=1)
        os.replace(self.path + ".tmp", self.path)

    # --- commands -------------------------------------------------------------
    def command(self, line):
        """(what to say, a visit to make as (name, text) or None), or None if it's something else."""
        name, _, rest = line.strip().partition(" ")
        name, rest = name.lower(), rest.strip()
        if name == "/friends":
            if rest.lower() == "off":
                self.on = False
                self.save()
                return "The door is closed. Nobody visits, and I stay home.", None
            if not self.code or rest.lower() == "new":
                self.code, self.since = "joe-" + base64.b32encode(secrets.token_bytes(20)).decode().lower(), str(int(time.time()))
            self.on = True
            self.save()
            known = ", ".join(self.friends) or "none yet"
            return (f"Your code: {self.code}\nGive it only to friends: with it, their Joe can visit you. They write:\n"
                    f"/friend {NAME.split()[0]} {self.code}\n\nYour friends: {known}\nAdd one with /friend, a name and their code. "
                    "/friends off closes the door."), None
        if name == "/friend":
            words = rest.split()
            if len(words) == 2 and words[0].lower() == "forget":
                known = self.find(words[1])
                if not known:
                    return "I don't know them anyway.", None
                del self.friends[known]
                self.save()
                return f"{known} who?", None
            if len(words) != 2 or not CODE.match(words[1].lower()):
                return "Like this: /friend Sam joe-... They find their code with /friends", None
            self.friends[clean(words[0], 40)] = words[1].lower()
            self.save()
            return f"I know where {clean(words[0], 40)} lives now. Send me over with: /visit {clean(words[0], 40)} Hello!", None
        if name == "/visit":
            who, _, text = rest.partition(" ")
            known, text = self.find(who), clean(text, LONGEST)
            if not known:
                return (f"I don't know {who}. " if who else "") + (HELP if self.friends else "Add a friend first: /friends"), None
            return (f"On my way to {known}.", (known, text)) if text else (HELP, None)
        return None

    def find(self, name):
        return next((n for n in self.friends if n.casefold() == name.casefold()), None)

    # --- the mailbox. Call these in the background ----------------------------
    def send(self, name, text):
        code = self.friends[name]
        letter = {"from": NAME, "text": text, "id": secrets.token_hex(8), "at": time.time()}
        web(f"{SERVER}/joe{keys(code)[0].hex()[:40]}", lock(code, letter).encode())
        return True

    def fetch(self):
        """What was in the mailbox: [(its number, the packed letter)]"""
        found = web(f"{SERVER}/joe{keys(self.code)[0].hex()[:40]}/json?poll=1&since={self.since or '12h'}")
        letters = [json.loads(line) for line in found.splitlines() if line.strip()]
        return [(str(m["id"]), str(m.get("message", ""))) for m in letters if m.get("event") == "message"]

    def receive(self, found, now):
        """Open the letters, each only once. In the main thread. At most three visitors at a time."""
        new = []
        for number, packed in found:
            if re.fullmatch(r"\w{1,40}", number):
                self.since = number
            letter = unlock(self.code, packed)
            if letter and letter["id"] not in self.met and abs(now - letter["at"]) < OLDEST and letter["text"]:
                self.met.append(letter["id"])
                new.append(letter)
        if found:
            self.save()
        return new[-3:]
