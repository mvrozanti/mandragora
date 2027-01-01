import base64
import binascii
import hashlib
import re

ENCRYPTS = {1, 2, 16, 18, 25, 26}
SESSION_KEY = 1
ENCRYPTED_DATA = {9, 18, 20}
PRIMARY_KEY = 6
SUBKEY = 14
HIDDEN_RECIPIENT = "0" * 16


class NotPgp(ValueError):
    pass


def block(text: str, kind: str) -> str:
    found = re.search(rf"-----BEGIN PGP {kind}-----[ \t]*\r?\n.*?-----END PGP {kind}-----", text, re.S)
    if not found:
        raise NotPgp(f"no PGP {kind.lower()} found")
    return found.group(0)


def dearmor(armored: str) -> bytes:
    lines = [line.strip() for line in armored.splitlines()[1:-1]]
    while lines and ": " in lines[0]:
        lines.pop(0)
    try:
        return base64.b64decode("".join(line for line in lines if not line.startswith("=")), validate=True)
    except binascii.Error as err:
        raise NotPgp("the armor is damaged") from err


def packets(data: bytes):
    at = 0
    while at < len(data):
        head = data[at]
        if not head & 0x80:
            raise NotPgp("not a PGP packet")
        try:
            if head & 0x40:
                tag, first = head & 0x3F, data[at + 1]
                if first < 192:
                    size, at = first, at + 2
                elif first < 224:
                    size, at = ((first - 192) << 8) + data[at + 2] + 192, at + 3
                elif first == 255:
                    size, at = int.from_bytes(data[at + 2 : at + 6], "big"), at + 6
                else:
                    size, at = len(data) - at - 2, at + 2
            else:
                tag, width = (head >> 2) & 0x0F, {0: 1, 1: 2, 2: 4, 3: 0}[head & 3]
                size = int.from_bytes(data[at + 1 : at + 1 + width], "big") if width else len(data) - at - 1
                at += 1 + width
        except IndexError as err:
            raise NotPgp("cut short") from err
        yield tag, data[at : at + size]
        at += size


def recipients(armored: str) -> list[str]:
    ids = []
    for tag, body in packets(dearmor(armored)):
        if tag == SESSION_KEY and body[:1] == b"\x03":
            ids.append(body[1:9].hex().upper())
        elif tag == SESSION_KEY and body[:1] == b"\x06":
            fingerprint = body[3 : 2 + body[1]] if body[1] else b""
            ids.append((fingerprint[-8:] if len(fingerprint) == 20 else fingerprint[:8] or bytes(8)).hex().upper())
        elif tag in ENCRYPTED_DATA:
            return ids
    raise NotPgp("nothing in it is encrypted")


class PublicKey:
    def __init__(self, armored: str):
        self.armored = armored
        self.fingerprint = ""
        self.encryption_ids = {HIDDEN_RECIPIENT}
        for tag, body in packets(dearmor(block(armored, "PUBLIC KEY BLOCK"))):
            if tag not in (PRIMARY_KEY, SUBKEY):
                continue
            fingerprint = hashlib.sha1(b"\x99" + len(body).to_bytes(2, "big") + body).hexdigest().upper()
            if tag == PRIMARY_KEY:
                self.fingerprint = fingerprint
            if body[5] in ENCRYPTS:
                self.encryption_ids.add(fingerprint[-16:])

    def opens(self, ids: list[str]) -> bool:
        return not self.encryption_ids.isdisjoint(ids)


def spaced(fingerprint: str) -> str:
    return " ".join(fingerprint[i : i + 4] for i in range(0, len(fingerprint), 4))
