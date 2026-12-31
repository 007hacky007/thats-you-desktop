"""Pack the phone page's art and texts into one file, PhoneArt.pack.

The game sends this file to phones over Wi-Fi, so the original art never leaves the player's
network. Pictures become WebP, except the effect maps (their colours are coordinates).

Layout: "IWYKART1", header length (uint32, little endian), JSON header
{"files": [{"path", "type", "size"}, ...]} sorted by path, then all file bodies back to back.
The version of a pack is the first 16 hex digits of its SHA-256.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import struct
from pathlib import Path

FILE_NAME = "PhoneArt.pack"
MAGIC = b"IWYKART1"
MANIFEST = "art/manifest.json"
FOLDERS = ("art", "i18n")
KEEP_PNG = "art/fx/"
TYPES = {
    ".webp": "image/webp", ".png": "image/png", ".ttf": "font/ttf", ".otf": "font/otf",
    ".ogg": "audio/ogg", ".json": "application/json",
}


def _webp(png: bytes) -> bytes:
    from PIL import Image
    with Image.open(io.BytesIO(png)) as im:
        alpha = im.mode in ("RGBA", "LA", "PA") or "transparency" in im.info
        out = io.BytesIO()
        im.convert("RGBA" if alpha else "RGB").save(out, "WEBP", quality=85, method=4)
    return out.getvalue()


def _rename(value, names: dict[str, str]):
    if isinstance(value, str):
        return names.get(value, value)
    if isinstance(value, list):
        return [_rename(v, names) for v in value]
    if isinstance(value, dict):
        return {k: _rename(v, names) for k, v in value.items()}
    return value


def build(page: Path, out: Path) -> str:
    """Pack art/ and i18n/ of a built phone page. Returns the version of the pack."""
    page, out = Path(page), Path(out)
    if not (page / MANIFEST).is_file():
        raise ValueError(f"{page} has no {MANIFEST}: only a page with the app's art can be packed")
    bodies: dict[str, bytes] = {}
    names: dict[str, str] = {}
    for folder in FOLDERS:
        for p in sorted((page / folder).rglob("*")):
            if not p.is_file():
                continue
            rel = p.relative_to(page).as_posix()
            if p.suffix.lower() not in TYPES:
                raise ValueError(f"unexpected file in the phone page: {rel}")
            data = p.read_bytes()
            if p.suffix.lower() == ".png" and not rel.startswith(KEEP_PNG):
                names[rel] = rel[:-len(".png")] + ".webp"
                rel, data = names[rel], _webp(data)
            bodies[rel] = data
    manifest = _rename(json.loads(bodies[MANIFEST]), names)
    bodies[MANIFEST] = json.dumps(manifest, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")

    files = [{"path": rel, "type": TYPES[Path(rel).suffix.lower()], "size": len(bodies[rel])} for rel in sorted(bodies)]
    header = json.dumps({"files": files}, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    data = b"".join([MAGIC, struct.pack("<I", len(header)), header, *(bodies[f["path"]] for f in files)])
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, out)
    return hashlib.sha256(data).hexdigest()[:16]


def read(path: Path) -> dict[str, tuple[str, bytes]]:
    """A pack as {path: (type, body)}."""
    data = Path(path).read_bytes()
    if data[:8] != MAGIC or len(data) < 12:
        raise ValueError(f"{path} is not a phone art pack")
    pos = 12 + struct.unpack("<I", data[8:12])[0]
    result = {}
    for f in json.loads(data[12:pos])["files"]:
        result[f["path"]] = (f["type"], data[pos:pos + f["size"]])
        pos += f["size"]
    if pos != len(data):
        raise ValueError(f"{path} is damaged")
    return result
