"""Finding a font on this computer, and lifting one face out of a .ttc (a Mac keeps most of its fonts that way: every
weight of a family in one file, where the engine's text only ever opens the first). No engine in here."""
from __future__ import annotations

import os
import struct

from PIL import ImageFont


def find(name, dirs):
    """The full path of a font file, by name, whatever its capitals: Windows and a Mac don't tell COOPBL.TTF from
    coopbl.ttf, and Linux does."""
    for d in dirs:
        p = os.path.join(d, name)
        if os.path.exists(p):
            return p
        try:
            for f in os.listdir(d):
                if f.lower() == name.lower():
                    return os.path.join(d, f)
        except OSError:
            continue
    return None


def face_number(path, style):
    """Which face in a .ttc is the "Black" (or "Regular", ...) one. None if it hasn't one."""
    for i in range(64):
        try:
            if ImageFont.truetype(path, 12, index=i).getname()[1] == style:
                return i
        except OSError:
            return None
    return None


def extract_face(src, number, dst):
    """Write one face of a .ttc as a font file of its own: its table of contents, then its tables, moved up."""
    with open(src, "rb") as fh:
        data = fh.read()
    if data[:4] != b"ttcf":
        raise ValueError(f"{src} isn't a font collection")
    count = struct.unpack(">L", data[8:12])[0]
    if not 0 <= number < count:
        raise ValueError(f"{src} has {count} faces, not {number + 1}")
    at = struct.unpack(">L", data[12 + 4 * number:16 + 4 * number])[0]
    n = struct.unpack(">H", data[at + 4:at + 6])[0]
    entries = [struct.unpack(">4sLLL", data[at + 12 + 16 * i:at + 28 + 16 * i]) for i in range(n)]
    pos = 12 + 16 * n
    head, body = [data[at:at + 12]], []
    for tag, check, offset, length in entries:
        table = data[offset:offset + length]
        if len(table) != length:
            raise ValueError(f"{src} is cut short")
        head.append(struct.pack(">4sLLL", tag, check, pos, length))
        table += b"\0" * (-length % 4)
        body.append(table)
        pos += len(table)
    tmp = f"{dst}.part"
    with open(tmp, "wb") as fh:
        fh.write(b"".join(head + body))
    os.replace(tmp, dst)
