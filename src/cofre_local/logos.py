"""Offline service logos, read one at a time from a single packed file.

Nothing here touches the network: asking a website or an icon service for a
logo would tell it which accounts exist. Logos are also never written to disk,
for the same reason. A missing or damaged pack only means no logos.

File layout: MAGIC, index length (uint32, little endian), zlib-compressed JSON
index, then PNG images back to back. Built by tools/build_logo_pack.py.
"""
from __future__ import annotations

import json
import re
import struct
import sys
import unicodedata
import zlib
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

MAGIC = b"CFLOGOS1"
_MAX_INDEX = 4 * 1024 * 1024
_MAX_IMAGE = 64 * 1024
_CACHE_SIZE = 256
_PNG = b"\x89PNG\r\n\x1a\n"

# Words that are also brand names. Alone at the start of a longer title they
# usually describe the account instead.
_COMMON_WORDS = frozenset(
    "app bank banco basket box buffer cartao casa conta email escola jogo mail mega meta monday next "
    "novo pessoal ponto portal probe segment signal simple site square target teste trabalho wifi work".split()
)


@dataclass(frozen=True)
class Logo:
    slug: str
    colour: str
    mask: bool  # A single-colour shape to tint, or a full-colour image.


def normalise(text: str) -> str:
    plain = unicodedata.normalize("NFKD", text.casefold()).replace("+", "plus").replace("&", "and")
    return re.sub(r"[^a-z0-9]", "", plain)


def default_pack_path() -> Path:
    bundle = getattr(sys, "_MEIPASS", None)
    root = Path(bundle) if bundle else Path(__file__).resolve().parents[2]
    return root / "assets" / "logos.pack"


class LogoPack:
    def __init__(self, path: Path | None = None) -> None:
        self._path = path or default_pack_path()
        self._index: dict[str, Any] | None = None
        self._base = 0
        self._images: OrderedDict[str, bytes] = OrderedDict()

    def _load(self) -> dict[str, Any]:
        if self._index is None:
            empty: dict[str, Any] = {"logos": {}, "domains": {}, "names": {}}
            try:
                with self._path.open("rb") as file:
                    if file.read(len(MAGIC)) != MAGIC:
                        raise ValueError("unknown format")
                    size = struct.unpack("<I", file.read(4))[0]
                    if size > _MAX_INDEX:
                        raise ValueError("index too large")
                    unpacker = zlib.decompressobj()
                    raw = unpacker.decompress(file.read(size), _MAX_INDEX)
                    index = json.loads(raw)
                if not isinstance(index, dict) or not all(isinstance(index.get(key), dict) for key in empty):
                    raise ValueError("incomplete index")
                self._base = len(MAGIC) + 4 + size
                self._index = index
            except (OSError, ValueError, struct.error, zlib.error):
                self._index = empty
        return self._index

    def __len__(self) -> int:
        return len(self._load()["logos"])

    def find(self, entry: dict[str, Any]) -> Logo | None:
        """Match by address first, then by the name the person gave.

        A visual aid, never a statement that an address is genuine.
        """
        index = self._load()
        slug = self._by_domain(str(entry.get("url", "")), index["domains"])
        slug = slug or self._by_name(str(entry.get("title", "")), index["names"])
        record = index["logos"].get(slug) if slug else None
        return Logo(slug, record[2], bool(record[3])) if record else None

    @staticmethod
    def _by_domain(url: str, domains: dict[str, str]) -> str | None:
        url = url.strip()
        if not url:
            return None
        try:
            host = (urlsplit(url if "://" in url else "//" + url).hostname or "").rstrip(".")
        except ValueError:
            return None
        labels = host.split(".")
        # Whole labels only: paypal.com.example.net is not paypal.com.
        for start in range(max(0, len(labels) - 5), len(labels) - 1):
            slug = domains.get(".".join(labels[start:]))
            if slug:
                return slug
        return None

    @staticmethod
    def _by_name(title: str, names: dict[str, str]) -> str | None:
        words = title.split()[:6]
        for count in range(len(words), 0, -1):
            name = normalise("".join(words[:count]))
            if count < len(words) and (len(name) < 4 or name in _COMMON_WORDS):
                continue
            if name in names:
                return names[name]
        return None

    def image(self, slug: str) -> bytes | None:
        cached = self._images.get(slug)
        if cached is not None:
            self._images.move_to_end(slug)
            return cached
        record = self._load()["logos"].get(slug)
        if not record:
            return None
        offset, length = int(record[0]), int(record[1])
        if offset < 0 or not 0 < length <= _MAX_IMAGE:
            return None
        try:
            with self._path.open("rb") as file:
                file.seek(self._base + offset)
                data = file.read(length)
        except OSError:
            return None
        if len(data) != length or not data.startswith(_PNG):
            return None
        self._images[slug] = data
        if len(self._images) > _CACHE_SIZE:
            self._images.popitem(last=False)
        return data

    def forget(self) -> None:
        """Drop loaded images: together they hint at which accounts exist."""
        self._images.clear()


PACK = LogoPack()
