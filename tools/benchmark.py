"""Time the native interface with synthetic accounts, up to the drawn frame.

    python tools/benchmark.py <accounts> [checkout to measure]

Pass a second checkout to compare versions. No personal vault, preference or
clipboard is ever opened.
"""
from __future__ import annotations

import asyncio
import statistics
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
TARGET = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else ROOT
sys.path.insert(0, str(TARGET / "src"))

import flet as ft  # noqa: E402

from cofre_local import __version__, vault  # noqa: E402
from cofre_local.ui_flet import app as ui  # noqa: E402

COUNT = int(sys.argv[1])
PASSWORD = "only for synthetic timings"
SERVICES = "GitHub Figma Notion Spotify Netflix Discord Reddit Steam YouTube Dropbox PayPal Twitch".split()
ui.load_preferences = lambda: dict(theme="midnight", recent_vault="", auto_lock_minutes=60)
ui.save_preferences = lambda *_: None
report: dict[str, float] = {}


async def main(page: ft.Page) -> None:
    page.enable_screenshots = True
    app = ui.CofreLocalFletApp(page)

    async def leave_clipboard_alone() -> None:
        pass

    app._clear_clipboard_now = leave_clipboard_alone

    async def sample(name: str, action, times: int = 9) -> None:
        elapsed = []
        for step in range(times):
            started = time.perf_counter()
            action(step)
            await page.take_screenshot(pixel_ratio=.15)
            elapsed.append((time.perf_counter() - started) * 1000)
        report[name] = round(statistics.median(elapsed), 1)

    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "synthetic.vault"
        _, key, _ = vault.create(path, PASSWORD)
        vault.wipe_key(key)
        session = vault.VaultSession.open(path, PASSWORD)
        draft = session.snapshot()
        draft["entries"] = [
            vault.new_entry(title=f"{SERVICES[i % len(SERVICES)]} {i:04}", username=f"user{i}@example.com",
                            password="synthetic", category="Trabalho", favorite=i % 3 == 0)
            for i in range(COUNT)
        ]
        session.apply(draft)
        try:
            app._open_session(session)
            await asyncio.sleep(1)
            await sample("open", lambda _step: app.show_dashboard(), 7)
            ids = [entry["id"] for entry in app._filtered_entries()]
            await sample("select", lambda step: app._select_entry(ids[step + 1]))
            if hasattr(app, "_toggle_password_reveal"):
                await sample("reveal", lambda _step: app._toggle_password_reveal())
            await sample("search", lambda step: app._on_search(
                SimpleNamespace(control=SimpleNamespace(value=("git", "githu")[step % 2]))))
        finally:
            await app._close_window_async()


ft.run(main, assets_dir=str(TARGET / "assets"))
print(__version__, COUNT, "accounts, median ms to frame:", report)
