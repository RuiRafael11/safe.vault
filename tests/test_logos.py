from __future__ import annotations

import json
import socket
import struct
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest.mock import patch

from cofre_local.logos import MAGIC, LogoPack


def write_pack(folder: str, index: object, blob: bytes = b"") -> Path:
    packed = zlib.compress(json.dumps(index).encode())
    path = Path(folder) / "logos.pack"
    path.write_bytes(MAGIC + struct.pack("<I", len(packed)) + packed + blob)
    return path


class LogoPackTests(unittest.TestCase):
    def setUp(self) -> None:
        self.pack = LogoPack()

    def slug(self, title: str = "", url: str = "") -> str | None:
        logo = self.pack.find({"title": title, "url": url})
        return logo.slug if logo else None

    def test_bundled_pack_is_complete_and_readable(self) -> None:
        self.assertGreater(len(self.pack), 4000)
        for slug in self.pack._load()["logos"]:
            self.assertIsNotNone(self.pack.image(slug), slug)
        self.assertLessEqual(len(self.pack._images), 256)

    def test_matches_addresses_and_names(self) -> None:
        self.assertEqual(self.slug(url="https://mail.google.com/mail"), "gmail")
        self.assertEqual(self.slug(url="login.live.com"), "microsoft")
        self.assertEqual(self.slug(url="https://www.amazon.es/ap"), "amazon")
        self.assertEqual(self.slug(title="GitHub trabalho"), "github")
        self.assertEqual(self.slug(title="Proton Mail"), "protonmail")

    def test_lookalike_addresses_do_not_match(self) -> None:
        for url in ("https://paypal.com.evil.example", "https://paypal-login.com", "https://notpaypal.com",
                    "https://evil.example/paypal.com", "https://paypal.com@evil.example", "https://pаypal.com",
                    "http://[bad", "paypal"):
            self.assertIsNone(self.slug(url=url), url)

    def test_everyday_words_keep_the_category_symbol(self) -> None:
        for title in ("Banco", "Casa wifi", "Conta pessoal", "Trabalho", "Email da escola", "Escola", "Net de casa",
                      "Credencial de teste", ""):
            self.assertIsNone(self.slug(title=title), title)

    def test_never_opens_a_connection(self) -> None:
        with patch.object(socket, "socket", side_effect=AssertionError("network")):
            self.assertEqual(self.slug(url="https://netflix.com"), "netflix")
            self.assertTrue(self.pack.image("netflix"))

    def test_forget_drops_images(self) -> None:
        self.pack.image("netflix")
        self.pack.forget()
        self.assertFalse(self.pack._images)

    def test_damaged_packs_only_lose_logos(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "logos.pack"
            for content in (None, b"", b"garbage", MAGIC, MAGIC + b"\xff" * 4, MAGIC + struct.pack("<I", 9) + b"x" * 9):
                if content is not None:
                    path.write_bytes(content)
                self.assertIsNone(LogoPack(path).find({"title": "GitHub"}))
            names = {"domains": {}, "names": {"a": "a"}}
            for record, blob in (([0, 9, "#000000", 1], b"not-a-png"), ([0, 10**9, "#000000", 1], b""),
                                 ([-50, 9, "#000000", 1], b""), ([999, 9, "#000000", 1], b"")):
                self.assertIsNone(LogoPack(write_pack(folder, {"logos": {"a": record}, **names}, blob)).image("a"))
            self.assertIsNone(LogoPack(write_pack(folder, [1])).find({"title": "a"}))
            self.assertIsNone(LogoPack(write_pack(folder, {"logos": {}, "domains": {}})).find({"title": "a"}))


if __name__ == "__main__":
    unittest.main()
