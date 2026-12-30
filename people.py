"""Global chat and private chats with other people who have a Joe.

  /people            opens the window
  /global Hello      says something to everybody

Your own name in the window has your profile, your code and "Leave for good".

Everything goes over Nostr, see nostr.py. Nothing is sent before you choose a name and press Join. Then:
- your profile (name, avatar) is public, and so is everything in Global. Relays keep it, and anybody can read it
- while you are connected, others see you in the list
- a private chat starts with a question, and only continues when the other one accepts
"""
import collections
import json
import os
import random
import secrets
import threading
import time

import nostr

ROOM = "joemascot"
PROFILE, CHAT, HERE, LETTER, QUICK = 30078, 42, 20787, 1059, 21059
# Global's own number. Nostr channels are named after the event that made them, here a fixed text.
GLOBAL = __import__("hashlib").sha256(b"joemascot global chat 1").hexdigest()
BEAT, GONE = 75, 190  # seconds between two signs of life, and until somebody counts as gone
LONGEST, NAME_LENGTH = 600, 20
KEEP, STRANGERS = 300, 20  # messages of a chat; people who may wait for your answer
FLOOD, WITHIN = 6, 20  # more messages than this from one person in so many seconds are dropped
FIRST = "sleepy grumpy fluffy tiny lazy brave clumsy sneaky dizzy hungry quiet noisy cosmic salty mellow fuzzy".split()
SECOND = "otter fox bear bunny frog panda mouse owl koala badger moose newt lynx yak finch seal".split()


def random_name():
    return f"{secrets.choice(FIRST)}-{secrets.choice(SECOND)}"


def clean(text, longest, lines=False):
    """Without invisible signs that could turn the text around or hide something."""
    kept = "".join(c if c.isprintable() or (lines and c == "\n") else " " for c in str(text))
    if not lines:
        return " ".join(kept.split())[:longest]
    return "\n".join(" ".join(line.split()) for line in kept.split("\n")[:12]).strip()[:longest]


def tag(who):
    """The short code beside a name. Two people can have the same name, but not the same key."""
    return "#" + who[:8]


def exact(e):
    """When it was written. Nostr counts in seconds, which isn't enough to keep a quick chat in order."""
    for t in e["tags"]:
        if isinstance(t, list) and len(t) > 1 and t[0] == "ms" and isinstance(t[1], str) and len(t[1]) < 4 and t[1].isdecimal():
            return e["created_at"] + int(t[1]) / 1000
    return e["created_at"]


def thousandths(now):
    return ["ms", str(int(now * 1000) % 1000)]


class People:
    """Call everything from the main thread. later(function) must run a function there; changed(what) tells the window."""

    def __init__(self, path, later, changed=lambda what: None, relays=nostr.RELAYS):
        self.path, self.later, self.changed, self.urls = path, later, changed, relays
        self.key, self.me, self.name, self.avatar = None, "", "", 0
        self.friends, self.blocked, self.read = {}, set(), collections.deque(maxlen=2000)
        self.relays, self.known, self.room = [], {}, []  # known: {key: {"name", "avatar", "seen", "mood", "until"}}
        self.lately, self.heard_ids, self.guard = collections.defaultdict(list), collections.OrderedDict(), threading.Lock()
        self.beat_at = self.due = self.typed_at = 0  # due: when to give the next sign of life
        self.opened_before = set()  # letters from last time, which the relays send again
        self.load()

    # --- on this computer -----------------------------------------------------
    def load(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                old = json.load(f)
            key = bytes.fromhex(old["key"])
            friends = {who: {"name": clean(f["name"], NAME_LENGTH), "avatar": int(f["avatar"]), "state": f["state"], "new": int(f["new"]),
                             "messages": [{"me": bool(m["me"]), "text": str(m["text"]), "at": float(m["at"])} for m in f["messages"]]}
                       for who, f in old["friends"].items() if f["state"] in ("asked", "asks", "friend")}
            self.me, self.key = nostr.public(key).hex(), key
            self.name, self.avatar = clean(old["name"], NAME_LENGTH), int(old["avatar"])
            self.friends, self.blocked = friends, set(old["blocked"])
            self.read.extend(old["read"])
            self.opened_before = set(self.read)
        except FileNotFoundError:
            pass
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            if os.path.exists(self.path):
                os.replace(self.path, self.path + ".broken")

    def save(self):
        if not self.key:
            return
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(os.open(self.path + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
                json.dump({"key": self.key.hex(), "name": self.name, "avatar": self.avatar, "friends": self.friends,
                           "blocked": sorted(self.blocked), "read": list(self.read)}, f, ensure_ascii=False)
            os.replace(self.path + ".tmp", self.path)
        except OSError:
            pass  # a full disk: the chat goes on, but won't be remembered

    # --- joining and leaving --------------------------------------------------
    def joined(self):
        return self.key is not None

    def join(self, name, avatar):
        """Also to change your name or avatar later."""
        name = clean(name, NAME_LENGTH)
        if len(name) < 2:
            return False
        self.name, self.avatar = name, int(avatar)
        if not self.key:
            self.key = nostr.new_key()
            self.me = nostr.public(self.key).hex()
        self.save()
        self.start()
        self.publish(PROFILE, json.dumps({"name": name, "avatar": self.avatar}, ensure_ascii=False), [["d", ROOM], ["t", ROOM]])
        self.beat()
        return True

    def start(self):
        if self.key and not self.relays:
            self.relays = [nostr.Relay(url, self.hello, self.heard) for url in self.urls]
            for relay in self.relays:
                relay.start()

    def stop(self):
        """Joe quits."""
        if self.relays:
            self.publish(HERE, json.dumps({"mood": "bye"}), [["t", ROOM]])
            time.sleep(0.3)  # let it go out
        for relay in self.relays:
            relay.stop()
        self.relays = []

    def leave(self):
        """Off the list for good. Relays are asked to forget the profile; not all of them do."""
        if not self.key:
            return
        self.publish(PROFILE, "{}", [["d", ROOM]])  # replaces the old one, without the label it was found by
        self.publish(5, "", [["a", f"{PROFILE}:{self.me}:{ROOM}"], ["k", str(PROFILE)]])
        self.stop()
        self.key, self.me, self.friends, self.blocked, self.known, self.room = None, "", {}, set(), {}, []
        if os.path.exists(self.path):
            os.remove(self.path)
        self.changed("all")

    def online(self):
        return any(relay.connected for relay in self.relays)

    # --- sending --------------------------------------------------------------
    def publish(self, kind, content, tags, at=None):
        made = nostr.event(self.key, kind, content, tags, at)
        for relay in self.relays:
            relay.send(["EVENT", made])
        return made

    def hello(self):
        """What a relay is asked after connecting. In the relay's thread."""
        now = int(time.time())
        return [["REQ", "now", {"kinds": [HERE], "#t": [ROOM], "since": now - 60}],
                ["REQ", "room", {"kinds": [CHAT], "#e": [GLOBAL], "since": now - 3 * 86400, "limit": 80}],
                ["REQ", "who", {"kinds": [PROFILE], "#t": [ROOM], "limit": 500}],
                # Letters carry a false time of up to two days ago.
                ["REQ", "mail", {"kinds": [LETTER], "#p": [self.me], "since": now - 9 * 86400, "limit": 500}],
                ["REQ", "quick", {"kinds": [QUICK], "#p": [self.me], "since": now - 60}]]

    def beat(self, mood="here"):
        """A sign of life."""
        self.beat_at = time.time()
        self.due = self.beat_at + BEAT
        self.publish(HERE, json.dumps({"name": self.name, "avatar": self.avatar, "mood": mood}, ensure_ascii=False), [["t", ROOM]])

    def tick(self):
        """Once in a few seconds."""
        if self.key and self.relays and time.time() > self.due and self.online():
            self.beat()
        return True

    def typing(self, who=None):
        """Your avatar reads along on their screen. At most every four seconds."""
        if not self.key or time.time() - self.typed_at < 4:
            return
        self.typed_at = time.time()
        if who is None:
            self.beat("typing")
        elif self.friends.get(who, {}).get("state") == "friend":
            self.letter(who, "", "typing", lasting=False)

    def letter(self, who, text, what, lasting=True):
        now = time.time()
        about = [["joe", what], ["name", self.name], ["avatar", str(self.avatar)], thousandths(now)]

        def work():
            _, envelope = nostr.wrap(key, who, 14, text, about, lasting, now)
            for relay in relays:
                relay.send(["EVENT", envelope])
        key, relays = self.key, list(self.relays)
        threading.Thread(target=work, daemon=True).start()

    def say(self, text):
        """To everybody."""
        text = clean(text, LONGEST, lines=True)
        if not text or not self.key:
            return False
        now = time.time()
        made = self.publish(CHAT, text, [["e", GLOBAL, "", "root"], ["t", ROOM], thousandths(now)], now)
        self.on_chat(made)
        return True

    def tell(self, who, text):
        """To one person. The first message is a question whether they want to talk."""
        text = clean(text, LONGEST, lines=True)
        if not text or not self.key or who == self.me or who in self.blocked:
            return False
        person = self.known.get(who, {})
        friend = self.friends.setdefault(who, {"name": person.get("name", tag(who)), "avatar": person.get("avatar", 0),
                                               "state": "asked", "new": 0, "messages": []})
        if friend["state"] == "asks":
            self.accept(who)
        if friend["state"] == "asked" and sum(m["me"] for m in friend["messages"]) >= 3:
            return False  # wait until they answer
        self.letter(who, text, "ask" if friend["state"] == "asked" else "say")
        self.remember(friend, True, text)
        return True

    def accept(self, who):
        friend = self.friends.get(who)
        if friend and friend["state"] == "asks":
            friend["state"] = "friend"
            self.letter(who, "", "yes")
            self.save()
            self.changed(who)

    def block(self, who):
        self.blocked.add(who)
        self.friends.pop(who, None)
        self.known.pop(who, None)
        self.room = [m for m in self.room if m["who"] != who]
        self.save()
        self.changed("all")

    def forget(self, who):
        """Delete a private chat here. They can ask again."""
        self.friends.pop(who, None)
        self.save()
        self.changed("all")

    def opened(self, who):
        friend = self.friends.get(who)
        if friend and friend["new"]:
            friend["new"] = 0
            self.save()

    # --- receiving ------------------------------------------------------------
    def heard(self, _url, message):
        """In a relay's thread: check, then hand it over. The same event comes from each relay."""
        if message[0] != "EVENT" or len(message) != 3 or not isinstance(message[2], dict):
            return
        e, key = message[2], self.key
        number = str(e.get("id"))
        with self.guard:
            if number in self.heard_ids or number in self.opened_before:
                return
        if not key or e.get("pubkey") in self.blocked or not nostr.genuine(e):
            return
        with self.guard:  # only now, so that a forged copy can't push out the real one
            if number in self.heard_ids:
                return
            self.heard_ids[number] = True
            while len(self.heard_ids) > 5000:
                self.heard_ids.popitem(last=False)
        kind = e["kind"]
        if kind in (LETTER, QUICK):
            letter = nostr.unwrap(key, e)
            if letter and letter["kind"] == 14 and letter["pubkey"] != self.me:
                self.later(lambda: self.on_letter(letter, kind == LETTER, number))
        elif abs(e["created_at"] - time.time()) < 600 or e["created_at"] < time.time():
            act = {CHAT: self.on_chat, PROFILE: self.on_profile, HERE: self.on_here}.get(kind)
            if act:
                self.later(lambda: act(e))

    def meet(self, who, name, avatar):
        """What somebody calls themselves. True if that is new."""
        person = self.known.setdefault(who, {"name": tag(who), "avatar": 0, "seen": 0, "mood": "here", "until": 0, "named": 0})
        before = person["name"], person["avatar"]
        name = clean(name, NAME_LENGTH)
        if len(name) >= 2:
            person["name"] = name
        if isinstance(avatar, int) and 0 <= avatar < 2 ** 32:
            person["avatar"] = avatar
        after = person["name"], person["avatar"]
        if who in self.friends and after != (self.friends[who]["name"], self.friends[who]["avatar"]) and len(name) >= 2:
            self.friends[who]["name"], self.friends[who]["avatar"] = after
            self.save()
        return before != after

    @staticmethod
    def inside(e):
        try:
            found = json.loads(e["content"])
            return found if isinstance(found, dict) else {}
        except ValueError:
            return {}

    def on_profile(self, e):
        found, who = self.inside(e), e["pubkey"]
        if who in self.blocked or not found.get("name"):
            return
        if e["created_at"] >= self.known.get(who, {}).get("named", 0):
            if self.meet(who, found["name"], found.get("avatar")):
                self.changed("list")
            self.known[who]["named"] = e["created_at"]

    def on_here(self, e):
        who, found, now = e["pubkey"], self.inside(e), time.time()
        if who in self.blocked or who == self.me or now - e["created_at"] > GONE:
            return
        was = self.present(who)
        if found.get("mood") == "bye":
            if who in self.known:
                self.known[who]["seen"] = 0
            self.changed("list")
            return
        new = self.meet(who, found.get("name", ""), found.get("avatar"))
        person = self.known[who]
        person["seen"], person["named"] = now, max(person["named"], e["created_at"])
        person["until"] = now + 6 if found.get("mood") == "typing" else person["until"]
        if not was:  # a newcomer can't have seen our last sign of life. Not all at once, and not too often
            self.due = min(self.due, max(now + random.uniform(1, 4), self.beat_at + 5))
        self.changed("list" if new or not was else "mood")

    def present(self, who):
        return time.time() - self.known.get(who, {}).get("seen", 0) < GONE

    def writing(self, who):
        return time.time() < self.known.get(who, {}).get("until", 0)

    def flooding(self, who, at):
        """Too much from one person? By the time in the messages, so that an old conversation still loads."""
        times = self.lately[who] = [t for t in self.lately[who] if abs(t - at) < WITHIN][-50:] + [at]
        return len(times) > FLOOD

    def on_chat(self, e):
        who, text = e["pubkey"], clean(e["content"], LONGEST, lines=True)
        if (who in self.blocked or not text or ["e", GLOBAL] not in [t[:2] for t in e["tags"]] or any(m["id"] == e["id"] for m in self.room)
                or who != self.me and self.flooding(who, e["created_at"])):
            return
        self.room.append({"id": e["id"], "who": who, "text": text, "at": exact(e)})
        self.room = sorted(self.room, key=lambda m: m["at"])[-KEEP:]
        if who in self.known:
            self.known[who]["until"] = 0
        self.changed("room")

    def on_letter(self, letter, lasting, envelope=""):
        who, now = letter["pubkey"], time.time()
        tags = {t[0]: t[1] for t in letter["tags"] if isinstance(t, list) and len(t) > 1 and all(isinstance(v, str) for v in t)}
        what, friend = tags.get("joe", "say"), self.friends.get(who)
        # The envelope can't be checked by the relay, so it is checked here that the letter is for me.
        if who in self.blocked or tags.get("p") != self.me or letter["id"] in self.read or letter["created_at"] > now + 600:
            return
        if what == "typing":
            if not lasting and friend and friend["state"] == "friend" and now - letter["created_at"] < 30:
                self.meet(who, tags.get("name", ""), None)
                self.known[who].update(seen=now, until=now + 6)
                self.changed("mood")
            return
        if not lasting:
            return
        self.read.extend((letter["id"], envelope))
        if what == "yes":
            if friend and friend["state"] == "asked":
                friend["state"] = "friend"
                self.save()
                self.changed(who)
            return
        text = clean(letter["content"], LONGEST, lines=True)
        if not text or (not friend or friend["state"] != "friend") and self.flooding(who, letter["created_at"]):
            return
        if not friend:
            if sum(f["state"] == "asks" for f in self.friends.values()) >= STRANGERS:
                return
            friend = self.friends[who] = {"name": tag(who), "avatar": 0, "state": "asks", "new": 0, "messages": []}
        elif friend["state"] == "asked":
            friend["state"] = "friend"  # we asked, and they write: that is a yes
        elif friend["state"] == "asks" and len(friend["messages"]) >= 5:
            return
        avatar = tags.get("avatar", "")
        self.meet(who, tags.get("name", ""), int(avatar) if avatar.isdecimal() and len(avatar) < 11 else None)
        self.known[who]["until"] = 0
        friend["new"] += 1
        self.remember(friend, False, text, exact(letter))
        self.changed(who)

    def remember(self, friend, mine, text, at=None):
        friend["messages"].append({"me": mine, "text": text, "at": at or time.time()})
        friend["messages"] = sorted(friend["messages"], key=lambda m: m["at"])[-KEEP:]
        self.save()

    # --- finding people -------------------------------------------------------
    def here(self):
        """Who is connected, besides you."""
        return sorted((who for who in self.known if self.present(who) and who != self.me), key=lambda who: self.known[who]["name"].casefold())

    def find(self, asked):
        """People by a part of their name, by #code, or by their whole code."""
        asked = asked.strip()
        whole = nostr.from_code(asked) or (asked.lower() if len(asked) == 64 and set(asked.lower()) <= set("0123456789abcdef") else None)
        if whole:
            try:
                nostr.lift(int(whole, 16))
            except ValueError:
                return []
            return [whole] if whole != self.me else []
        low = asked.casefold()
        if not low:
            return []
        if low.startswith("#"):
            found = [who for who in self.known if who.startswith(low[1:])] if len(low) > 1 else []
        else:
            found = [who for who, person in self.known.items() if low in person["name"].casefold()]
        return sorted((w for w in found if w != self.me), key=lambda w: (not self.present(w), self.known[w]["name"].casefold()))[:50]

    def about(self, who):
        """(name, avatar) of anybody."""
        if who == self.me:
            return self.name, self.avatar
        person = self.known.get(who) or self.friends.get(who) or {}
        return person.get("name", tag(who)), person.get("avatar", 0)
