"""Nostr, the open protocol behind Global and private messages. https://github.com/nostr-protocol/nips

Everybody has a key instead of an account. What you publish is signed with it (BIP-340), and private messages are
encrypted for one person (NIP-44) and wrapped so that not even the sender shows (NIP-17 and NIP-59). Relays are free
public servers that pass messages on. This is plain Python, so that Joe needs nothing extra. It isn't hardened against
someone who can measure this computer while it calculates.
"""
import base64
import hashlib
import hmac
import json
import os
import random
import secrets
import select
import socket
import ssl
import struct
import threading
import time
import urllib.parse

RELAYS = ("wss://relay.damus.io", "wss://nos.lol", "wss://relay.primal.net", "wss://nostr.mom")

# --- the curve secp256k1 ------------------------------------------------------
P = 2 ** 256 - 2 ** 32 - 977
N = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
G = (0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798,
     0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8, 1)


def double(a):
    x, y, z = a
    if not y or not z:
        return 0, 1, 0
    s = 4 * x * y * y % P
    m = 3 * x * x % P
    nx = (m * m - 2 * s) % P
    return nx, (m * (s - nx) - 8 * y ** 4) % P, 2 * y * z % P


def plus(a, b):
    if not a[2]:
        return b
    if not b[2]:
        return a
    (x1, y1, z1), (x2, y2, z2) = a, b
    zz1, zz2 = z1 * z1 % P, z2 * z2 % P
    u1, u2, s1, s2 = x1 * zz2 % P, x2 * zz1 % P, y1 * zz2 * z2 % P, y2 * zz1 * z1 % P
    if u1 == u2:
        return double(a) if s1 == s2 else (0, 1, 0)
    h, r = u2 - u1, s2 - s1
    hh = h * h % P
    hhh, v = h * hh % P, u1 * hh % P
    x = (r * r - hhh - 2 * v) % P
    return x, (r * (v - x) - s1 * hhh) % P, h * z1 * z2 % P


def times(point, k):
    made = (0, 1, 0)
    for bit in bin(k % N)[2:]:
        made = double(made)
        if bit == "1":
            made = plus(made, point)
    return made


def flat(point):
    """x and y, or None for infinity."""
    if not point[2]:
        return None
    inverse = pow(point[2], P - 2, P)
    return point[0] * inverse * inverse % P, point[1] * inverse ** 3 % P


def lift(x):
    """The point with this x and an even y. ValueError if there is none."""
    square = (pow(x, 3, P) + 7) % P
    y = pow(square, (P + 1) // 4, P)
    if x >= P or y * y % P != square:
        raise ValueError("not a point")
    return x, y if y % 2 == 0 else P - y, 1


def tagged(tag, data):
    head = hashlib.sha256(tag.encode()).digest()
    return hashlib.sha256(head + head + data).digest()


def number(data):
    return int.from_bytes(data, "big")


def new_key():
    while True:
        key = secrets.token_bytes(32)
        if 0 < number(key) < N:
            return key


def public(key):
    return flat(times(G, number(key)))[0].to_bytes(32, "big")


def sign(key, message, extra=None):
    d = number(key)
    if not 0 < d < N:
        raise ValueError("not a key")
    x, y = flat(times(G, d))
    d, mine = d if y % 2 == 0 else N - d, x.to_bytes(32, "big")
    hidden = (d ^ number(tagged("BIP0340/aux", secrets.token_bytes(32) if extra is None else extra))).to_bytes(32, "big")
    k = number(tagged("BIP0340/nonce", hidden + mine + message)) % N
    rx, ry = flat(times(G, k))
    k = k if ry % 2 == 0 else N - k
    e = number(tagged("BIP0340/challenge", rx.to_bytes(32, "big") + mine + message)) % N
    return rx.to_bytes(32, "big") + ((k + e * d) % N).to_bytes(32, "big")


def verify(who, message, signature):
    try:
        point, r, s = lift(number(who)), number(signature[:32]), number(signature[32:])
    except ValueError:
        return False
    if len(who) != 32 or len(signature) != 64 or r >= P or s >= N:
        return False
    e = number(tagged("BIP0340/challenge", signature[:32] + who + message)) % N
    found = flat(plus(times(G, s), times(point, N - e)))
    return found is not None and found[1] % 2 == 0 and found[0] == r


# --- encryption, NIP-44 version 2 ---------------------------------------------
def chacha20(key, nonce, data):
    start = struct.unpack("<16I", b"expand 32-byte k" + key + bytes(4) + nonce)
    out = bytearray()
    for block in range((len(data) + 63) // 64):
        first = start[:12] + (block,) + start[13:]
        s = list(first)
        for _ in range(10):
            for a, b, c, d in ((0, 4, 8, 12), (1, 5, 9, 13), (2, 6, 10, 14), (3, 7, 11, 15),
                               (0, 5, 10, 15), (1, 6, 11, 12), (2, 7, 8, 13), (3, 4, 9, 14)):
                for one, two, three, turn in ((a, b, d, 16), (c, d, b, 12), (a, b, d, 8), (c, d, b, 7)):
                    s[one] = (s[one] + s[two]) & 0xFFFFFFFF
                    mixed = s[three] ^ s[one]
                    s[three] = (mixed << turn | mixed >> 32 - turn) & 0xFFFFFFFF
        out += struct.pack("<16I", *((x + y) & 0xFFFFFFFF for x, y in zip(s, first)))
    return bytes(a ^ b for a, b in zip(data, out))


def shared(key, who):
    """The secret that only two people can calculate, each with their own key."""
    x = flat(times(lift(number(who)), number(key)))[0]
    return hmac.digest(b"nip44-v2", x.to_bytes(32, "big"), "sha256")


def message_keys(secret, nonce):
    made, last = b"", b""
    for i in range(1, 4):
        last = hmac.digest(secret, last + nonce + bytes([i]), "sha256")
        made += last
    return made[:32], made[32:44], made[44:76]


def padded(size):
    """Messages are made longer, so that their length says little."""
    if size <= 32:
        return 32
    power = 1 << (size - 1).bit_length()
    chunk = 32 if power <= 256 else power // 8
    return chunk * ((size - 1) // chunk + 1)


def encrypt(secret, text, nonce=None):
    data, nonce = text.encode(), nonce or secrets.token_bytes(32)
    if not 1 <= len(data) <= 65535:
        raise ValueError("too long or empty")
    cipher, start, seal = message_keys(secret, nonce)
    hidden = chacha20(cipher, start, struct.pack(">H", len(data)) + data.ljust(padded(len(data)), b"\0"))
    return base64.b64encode(b"\2" + nonce + hidden + hmac.digest(seal, nonce + hidden, "sha256")).decode()


def decrypt(secret, packed):
    """ValueError if it was changed or is for somebody else."""
    if not 132 <= len(packed) <= 87472:
        raise ValueError("wrong size")
    raw = base64.b64decode(packed, validate=True)
    nonce, hidden, signed = raw[1:33], raw[33:-32], raw[-32:]
    cipher, start, seal = message_keys(secret, nonce)
    if raw[0] != 2 or not hmac.compare_digest(signed, hmac.digest(seal, nonce + hidden, "sha256")):
        raise ValueError("not for me, or changed")
    plain = chacha20(cipher, start, hidden)
    size = struct.unpack(">H", plain[:2])[0]
    if not size or len(plain) != 2 + padded(size):
        raise ValueError("wrong length")
    return plain[2:2 + size].decode()


# --- events -------------------------------------------------------------------
def event_id(event):
    parts = [0, event["pubkey"], event["created_at"], event["kind"], event["tags"], event["content"]]
    return hashlib.sha256(json.dumps(parts, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


def event(key, kind, content, tags=(), at=None):
    made = {"pubkey": public(key).hex(), "created_at": int(at or time.time()), "kind": kind, "tags": [list(t) for t in tags],
            "content": content}
    made["id"] = event_id(made)
    made["sig"] = sign(key, bytes.fromhex(made["id"])).hex()
    return made


def genuine(e):
    """Does it have the right shape, and did the owner of the key really write it?"""
    try:
        return (isinstance(e["content"], str) and type(e["kind"]) is int and type(e["created_at"]) is int
                and all(isinstance(t, list) and all(isinstance(v, str) for v in t) for t in e["tags"])
                and len(e["pubkey"]) == 64 and event_id(e) == e["id"]
                and verify(bytes.fromhex(e["pubkey"]), bytes.fromhex(e["id"]), bytes.fromhex(e["sig"])))
    except (KeyError, TypeError, ValueError):
        return False


def wrap(key, to, kind, content, tags=(), lasting=True, at=None):
    """A private message: the letter, sealed by you, in an envelope from nobody (NIP-59)."""
    letter = {"pubkey": public(key).hex(), "created_at": int(at or time.time()), "kind": kind,
              "tags": [["p", to]] + [list(t) for t in tags], "content": content}
    letter["id"] = event_id(letter)
    there, nobody = bytes.fromhex(to), new_key()

    def earlier():  # so that the time says nothing either
        return int(time.time()) - (secrets.randbelow(2 * 86400) if lasting else 0)
    sealed = event(key, 13, encrypt(shared(key, there), json.dumps(letter, ensure_ascii=False)), at=earlier())
    return letter["id"], event(nobody, 1059 if lasting else 21059, encrypt(shared(nobody, there), json.dumps(sealed)), [["p", to]], earlier())


def unwrap(key, envelope):
    """The letter in an envelope, or None if something about it is false."""
    try:
        sealed = json.loads(decrypt(shared(key, bytes.fromhex(envelope["pubkey"])), envelope["content"]))
        if sealed["kind"] != 13 or not genuine(sealed):
            return None
        letter = json.loads(decrypt(shared(key, bytes.fromhex(sealed["pubkey"])), sealed["content"]))
        good = letter["pubkey"] == sealed["pubkey"] and event_id(letter) == letter["id"] and isinstance(letter["content"], str)
        return letter if good and type(letter["created_at"]) is int else None
    except (ValueError, KeyError, TypeError, struct.error, IndexError):
        return None


# --- codes: npub1... (NIP-19) -------------------------------------------------
LETTERS = "qpzry9x8gf2tvdw0s3jn54khce6mua7l"


def checksum(values):
    c = 1
    for v in values:
        top = c >> 25
        c = (c & 0x1FFFFFF) << 5 ^ v
        for i, part in enumerate((0x3B6A57B2, 0x26508E6D, 0x1EA119FA, 0x3D4233DD, 0x2A1462B3)):
            c ^= part if top >> i & 1 else 0
    return c


HEAD = [ord(c) >> 5 for c in "npub"] + [0] + [ord(c) & 31 for c in "npub"]


def to_code(who):
    bits = f"{int(who, 16):0256b}" + "0000"
    values = [int(bits[i:i + 5], 2) for i in range(0, 260, 5)]
    check = checksum(HEAD + values + [0] * 6) ^ 1
    return "npub1" + "".join(LETTERS[v] for v in values + [check >> 5 * (5 - i) & 31 for i in range(6)])


def from_code(code):
    """The public key in hex, or None if a letter is wrong."""
    code = code.strip().lower()
    code = code[6:] if code.startswith("nostr:") else code
    if len(code) != 63 or not code.startswith("npub1") or any(c not in LETTERS for c in code[5:]):
        return None
    values = [LETTERS.index(c) for c in code[5:]]
    if checksum(HEAD + values) != 1:
        return None
    return f"{int(''.join(f'{v:05b}' for v in values[:-6])[:256], 2):064x}"


# --- relays -------------------------------------------------------------------
class Relay(threading.Thread):
    """One connection (a WebSocket) that comes back by itself. Everything that touches it happens in this thread."""
    BIGGEST = 200_000

    def __init__(self, url, hello, heard):
        """hello(): the messages to send after connecting. heard(url, message) is called in this thread."""
        super().__init__(daemon=True)
        self.url, self.hello, self.heard = url, hello, heard
        self.connected, self.ended, self.out, self.guard = False, False, [], threading.Lock()
        self.bell, self.button = socket.socketpair()
        self.bell.setblocking(False), self.button.setblocking(False)

    def send(self, message):
        """Only the newest hundred wait for a connection."""
        with self.guard:
            self.out = (self.out + [message])[-100:]
        self.ring()

    def ring(self):
        try:
            self.button.send(b"!")
        except OSError:
            pass  # it is ringing already

    def stop(self):
        self.ended = True
        self.ring()

    def run(self):
        wait = 1
        while not self.ended:
            began = time.monotonic()
            try:
                self.talk()
            except (OSError, ValueError, ssl.SSLError, struct.error, IndexError):
                pass
            self.connected = False
            wait = 1 if time.monotonic() - began > 60 else min(300, wait * 2)
            until = time.monotonic() + wait * random.uniform(0.7, 1.3)
            while not self.ended and time.monotonic() < until:
                time.sleep(0.3)

    def talk(self):
        address = urllib.parse.urlsplit(self.url)
        secure = address.scheme == "wss"
        link = socket.create_connection((address.hostname, address.port or (443 if secure else 80)), 15)
        try:
            if secure:
                link = ssl.create_default_context().wrap_socket(link, server_hostname=address.hostname)
            key = base64.b64encode(secrets.token_bytes(16)).decode()
            link.sendall((f"GET {address.path or '/'} HTTP/1.1\r\nHost: {address.netloc}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                          f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\nUser-Agent: joemascot\r\n\r\n").encode())
            got = b""
            while b"\r\n\r\n" not in got:
                more = link.recv(4096)
                if not more or len(got) > 20000:
                    raise OSError("no answer")
                got += more
            head, got = got.split(b"\r\n\r\n", 1)
            proof = base64.b64encode(hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest())
            if b" 101 " not in head.split(b"\r\n")[0] or proof not in head:
                raise OSError("refused")
            for message in self.hello():
                self.write(link, message)
            self.connected = True
            self.listen(link, bytearray(got))
        finally:
            self.connected = False
            link.close()

    def write(self, link, message, kind=1):
        data = json.dumps(message, ensure_ascii=False).encode() if kind == 1 else message
        size, mask = len(data), os.urandom(4)
        head = bytes([0x80 | kind]) + (bytes([0x80 | size]) if size < 126 else b"\xfe" + struct.pack(">H", size) if size < 65536
                                       else b"\xff" + struct.pack(">Q", size))
        link.sendall(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def listen(self, link, got):
        whole, alive = b"", time.monotonic()
        while not self.ended:
            with self.guard:
                waiting, self.out = self.out, []
            for message in waiting:
                self.write(link, message)
            while True:  # every complete frame that is here
                frame = self.frame(got)
                if not frame:
                    break
                last, kind, data = frame
                if kind == 8:
                    return
                if kind == 9:
                    self.write(link, data, 10)
                elif kind in (0, 1, 2):
                    whole += data
                    if len(whole) > self.BIGGEST:
                        raise OSError("too much")
                    if last:
                        text, whole = whole, b""
                        self.understand(text)
            if not (secure_waiting(link) or select.select([link, self.bell], [], [], 25)[0]):
                if time.monotonic() - alive > 70:
                    raise OSError("silence")
                self.write(link, b"joe", 9)
                continue
            try:
                self.bell.recv(4096)
            except OSError:
                pass
            link.settimeout(0.05)
            try:
                more = link.recv(65536)
                if not more:
                    return
                got += more
                alive = time.monotonic()
            except (socket.timeout, ssl.SSLWantReadError):
                pass
            finally:
                link.settimeout(15)

    def frame(self, got):
        if len(got) < 2:
            return None
        size, at = got[1] & 127, 2
        if size > 125:
            at = 4 if size == 126 else 10
            if len(got) < at:
                return None
            size = int.from_bytes(got[2:at], "big")
        if size > self.BIGGEST or got[1] & 128:
            raise OSError("strange frame")
        if len(got) < at + size:
            return None
        found = got[0] & 128, got[0] & 15, bytes(got[at:at + size])
        del got[:at + size]
        return found

    def understand(self, text):
        try:
            message = json.loads(text)
        except ValueError:
            return
        if isinstance(message, list) and message and isinstance(message[0], str):
            self.heard(self.url, message)


def secure_waiting(link):
    return isinstance(link, ssl.SSLSocket) and link.pending() > 0
