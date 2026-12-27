"""Exercise the native desktop UI with synthetic data and capture its pages.

Never loads personal preferences or vaults. No browser or external service needed.
"""
from __future__ import annotations

import asyncio
import json
import sys
import tempfile
import traceback
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import flet as ft
import cofre_local.ui_flet.app as ui
from cofre_local.vault import VaultSession, create, new_entry, wipe_key


OUTPUT = ROOT / "outputs" / "ui-check"
OUTPUT.mkdir(parents=True, exist_ok=True)
ui.load_preferences = lambda: dict(theme="midnight", recent_vault="", auto_lock_minutes=60)
ui.save_preferences = lambda *_args: None
RESULT = {"passed": False, "screenshots": [], "checks": []}


def descendants(control):
    yield control
    for attribute in ("content", "controls", "actions"):
        value = getattr(control, attribute, None)
        for child in value if isinstance(value, list) else [value]:
            if isinstance(child, ft.Control):
                yield from descendants(child)


def main(page: ft.Page) -> None:
    page.enable_screenshots = True
    app = ui.CofreLocalFletApp(page)
    page.title = "Cofre Local · Visual QA"

    async def no_clipboard_change():
        pass

    app._clear_clipboard_now = no_clipboard_change

    async def capture(name):
        page.update()
        await asyncio.sleep(0.8)
        png = await page.take_screenshot(pixel_ratio=1)
        (OUTPUT / f"{name}.png").write_bytes(png)
        RESULT["screenshots"].append(name)

    async def exercise():
        temporary = tempfile.TemporaryDirectory(prefix="safe-vault-liquid-qa-")
        try:
            await asyncio.sleep(1)
            await capture("welcome-midnight")
            app.preferences["recent_vault"] = str(Path(temporary.name) / "teste.vault")
            Path(app.preferences["recent_vault"]).touch()
            app.show_welcome()
            await capture("recent")
            app.show_create()
            await capture("create-midnight")
            app.show_welcome()
            path = Path(temporary.name) / "demonstracao.vault"
            _, key, _ = create(path, "synthetic visual review only")
            wipe_key(key)
            session = VaultSession.open(path, "synthetic visual review only")
            draft = session.snapshot()
            for title, user, category, favorite in (
                ("GitHub", "ana@example.com", "Trabalho", True),
                ("Proton Mail", "pessoal@example.com", "Pessoal", True),
                ("Banco", "Conta pessoal", "Finanças", False),
                ("Figma", "design@example.com", "Trabalho", False),
                ("Notion", "notas@example.com", "Pessoal", False),
            ):
                draft["entries"].append(new_entry(
                    title=title, username=user, password="exemplo-ficticio-qa",
                    url="https://example.com", category=category, favorite=favorite,
                    notes="Dados fictícios para validar a interface.",
                ))
            session.apply(draft)
            app._open_session(session)
            await capture("dashboard-midnight")
            app._on_search(SimpleNamespace(control=SimpleNamespace(value="GitHub")))
            assert len(app._filtered_entries()) == 1
            assert app._dashboard_entry_list.controls == list(app._rows.values()) and len(app._rows) == 1
            await capture("search")
            app._on_search(SimpleNamespace(control=SimpleNamespace(value="inexistente")))
            await capture("search-empty")
            app._on_search(SimpleNamespace(control=SimpleNamespace(value="GitHub")))
            RESULT["checks"].append("Pesquisa filtra sem reconstruir o campo")
            app._select_entry(app._filtered_entries()[0]["id"])
            rows = list(app._dashboard_entry_list.controls)
            app._toggle_password_reveal()
            assert "exemplo-ficticio-qa" in [c.value for c in descendants(app._detail_switcher.content) if isinstance(c, ft.Text)]
            assert app._password_revealed and rows[0] is app._dashboard_entry_list.controls[0]
            def pick_menu(label, option):
                menu = next(c for c in descendants(app.switcher.content)
                            if isinstance(c, ft.PopupMenuButton) and c.tooltip.startswith(label))
                next(item for item in menu.items if item.content == option).on_click(None)

            pick_menu("Filtrar", "Trabalho")
            assert app.selected_filter == "Trabalho"
            assert not app._password_revealed
            pick_menu("Ordenar", "Recentes")
            assert app.sort_mode == "Recentes"
            app._reset_filters()
            assert app.sort_mode == "Nome" and app.selected_filter == "Todas"
            assert len(app._rows) == 5
            RESULT["checks"].append("Filtro, ordenação e reposição testados pelos controlos")
            await capture("reset")
            app.show_entry_editor()
            save = next(c for c in descendants(app.switcher.content)
                        if isinstance(c, ft.Button) and c.content == "Guardar")
            await save.on_click(None)
            assert any(isinstance(c, ft.Text) and c.value == "Dê um nome a esta credencial."
                       for c in descendants(app.switcher.content))
            RESULT["checks"].append("Nome obrigatório validado")
            await capture("editor-midnight")
            page.window.width, page.window.height = 940, 620
            page.update()
            await capture("editor-940x620")
            app._editor_sensitive_fields[0].value = "Credencial de teste"
            app._editor_sensitive_fields[1].value = "teste@example.com"
            app._editor_sensitive_fields[2].value = "ficticia-apenas-qa"
            await save.on_click(None)
            assert len(app.session.entries) == 6
            assert app._current_screen == "dashboard"
            RESULT["checks"].append("Credencial guardada e dashboard atualizado")
            await asyncio.sleep(2)
            await capture("dashboard-940x620")
            page.window.width, page.window.height = 1180, 760
            page.update()
            await asyncio.sleep(1)  # The resize rebuilds the detail panel.
            app._select_entry(next(e["id"] for e in app.session.entries if e["title"] == "GitHub"))
            await asyncio.sleep(.5)
            copied = []
            app._copy_secret = lambda value, message: copied.append(value)
            copy = next(c for c in descendants(app._detail_switcher.content)
                        if isinstance(c, ft.Button) and c.tooltip == "Copiar palavra-passe")
            page.run_task(copy.on_click, None)
            await capture("copied")
            assert copied == ["exemplo-ficticio-qa"] and copy.icon == ft.Icons.CHECK_ROUNDED
            assert copy.content == "Copiado"
            await asyncio.sleep(1)
            assert copy.icon == ft.Icons.CONTENT_COPY_ROUNDED
            RESULT["checks"].append("Copiar confirma no próprio botão")
            glass = app._actions_host.content
            pointer = glass.content
            pointer.on_enter(None)
            pointer.on_hover(SimpleNamespace(local_position=SimpleNamespace(x=60, y=12)))
            await capture("glass-hover")
            assert glass.scale > 1
            pointer.on_exit(None)
            assert glass.scale == 1
            app._toggle_password_reveal()
            app._on_window_event(SimpleNamespace(type=ft.WindowEventType.BLUR))
            assert "exemplo-ficticio-qa" not in [
                c.value for c in descendants(app._detail_switcher.content) if isinstance(c, ft.Text)]
            RESULT["checks"].append("Perder o foco volta a ocultar a palavra-passe")
            page.window.height = 620
            draft = app.session.snapshot()
            next(e for e in draft["entries"] if e["title"] == "GitHub")["notes"] = "Linha de notas fictícias.\n" * 25
            app.session.apply(draft)
            app.show_dashboard()
            await capture("long-notes")
            scroller = next(c for c in descendants(app._detail_switcher.content)
                            if isinstance(c, ft.Column) and c.scroll)
            await scroller.scroll_to(offset=130, duration=0)
            await capture("scroll-edge")
            assert app._actions_host.content.content.content.blur is not None
            await scroller.scroll_to(offset=0, duration=0)
            await asyncio.sleep(.5)
            assert app._actions_host.content.content.content.blur is None
            page.window.height = 760
            await asyncio.sleep(.5)
            RESULT["checks"].append("Vidro responde ao ponteiro e o conteúdo dissolve-se por baixo da barra")
            app._confirm_delete(app._selected_entry())
            press = lambda key: app._on_keyboard(SimpleNamespace(key=key, ctrl=True))
            press("N")
            assert app._current_screen == "dashboard"
            await capture("delete-dialog")
            page.pop_dialog()
            await asyncio.sleep(0.4)
            press("F")
            press("N")
            assert app._current_screen == "entry-editor"
            app._editor_sensitive_fields[0].value = "Spotify"
            app._editor_sensitive_fields[0].on_change(None)
            app._show_password_generator(app._editor_sensitive_fields[2], app._session_generation, app.session)
            await capture("generator")
            dialog = next(d for d in page._dialogs.controls if isinstance(d, ft.AlertDialog) and d.open)
            await next(b for b in descendants(dialog) if isinstance(b, ft.Button) and b.content == "Usar esta").on_click(None)
            assert len(app._editor_sensitive_fields[2].value) == 24
            await capture("editor-service")
            app._leave_entry_editor()
            keep = app.session.snapshot()
            wall = app.session.snapshot()
            wall["entries"] = [new_entry(title=name, username="teste@example.com", password="ficticia", url=url,
                                         category="Pessoal") for name, url in (
                ("Amazon", "https://www.amazon.es"), ("Microsoft", "login.live.com"), ("Xbox", ""), ("LinkedIn", ""),
                ("Slack", ""), ("Revolut", ""), ("Vinted", "vinted.pt"), ("Snapchat", ""), ("Adobe", ""),
                ("ChatGPT", ""), ("Claude", "claude.ai"), ("Uber", ""))]
            app.session.apply(wall)
            app.show_dashboard()
            await capture("logos")
            many = app.session.snapshot()
            many["entries"] = [new_entry(title=f"Conta {i:03}", username="teste@example.com", password="ficticia",
                                         category="Outros") for i in range(150)]
            app.session.apply(many)
            app.selected_id = None
            app.show_dashboard()
            await asyncio.sleep(.6)
            assert len(app._rows) == 40
            for _ in range(8):
                await app._dashboard_entry_list.scroll_to(offset=-1, duration=60)
                await asyncio.sleep(.25)
            assert len(app._rows) == 150
            await capture("long-list")
            app._select_entry(list(app._rows)[-1])
            assert app._selected_entry()["title"] == "Conta 149"
            app.show_dashboard()
            assert app.selected_id in app._rows
            RESULT["checks"].append("Lista longa carrega ao deslizar e mantém a conta selecionada")
            restored = app.session.snapshot()
            restored["entries"] = keep["entries"]
            app.session.apply(restored)
            app.show_dashboard()
            RESULT["checks"].append("Logótipos do pacote local")
            app.show_settings()
            app._change_master_dialog()
            await capture("master-dialog")
            page.pop_dialog()
            RESULT["checks"].append("Atalhos e diálogos de geração, eliminação e palavra-passe mestra")
            app.show_dashboard()
            page.window.width, page.window.height = 1600, 900
            await capture("dashboard-1600")
            page.window.width, page.window.height = 1180, 760
            for theme in ("pearl", "aurora", "graphite"):
                app._apply_theme(theme)
                app.show_dashboard()
                await capture(f"dashboard-{theme}")
            app._apply_theme("midnight")
            await capture("settings-midnight")
            app.show_entry_editor()
            fields = list(app._editor_sensitive_fields)
            fields[2].value = "sensitive-draft-qa"
            press("L")
            assert app._password_slot is None and app._actions_host is None
            assert app.session is None and all(field.value == "" for field in fields)
            RESULT["checks"].append("Bloquear limpa o rascunho e fecha a sessão")
            await asyncio.sleep(1)
            await capture("unlock-midnight")
            field = next(c for c in descendants(app.switcher.content) if isinstance(c, ft.TextField))
            field.value = "errada"
            field.on_change(SimpleNamespace(control=field))
            await capture("unlock-typing")
            await field.on_submit(None)
            assert app.session is None and field.value == ""
            assert any(isinstance(c, ft.Button) and c.content == "Desbloquear" and not c.disabled
                       for c in descendants(app.switcher.content))
            await capture("unlock-refused")
            field.value = "synthetic visual review only"
            await field.on_submit(None)
            assert app.session is not None and len(app.session.entries) == 6
            draft = app.session.snapshot()
            draft["entries"] = []
            app.session.apply(draft)
            app.selected_id = None
            app.show_dashboard()
            await capture("empty")
            RESULT["checks"].append("Enter desbloqueia, palavra-passe errada é recusada, cofre vazio orienta")
            RESULT["passed"] = True
        except Exception:
            RESULT["error"] = traceback.format_exc()
            print(RESULT["error"], flush=True)
        finally:
            (OUTPUT / "validation.json").write_text(
                json.dumps(RESULT, ensure_ascii=False, indent=2), encoding="utf-8")
            await app._close_window_async()
            temporary.cleanup()

    page.run_task(exercise)


if __name__ == "__main__":
    ft.run(main, assets_dir=str(ROOT / "assets"))
    print(json.dumps(RESULT, ensure_ascii=False), flush=True)
    sys.exit(0 if RESULT["passed"] else 1)
