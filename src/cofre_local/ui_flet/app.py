from __future__ import annotations

import asyncio
import os
import time
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

import flet as ft

from cofre_local import __version__
from cofre_local.logos import PACK
from cofre_local.vault import (
    InvalidMasterPassword,
    InvalidVaultFile,
    VaultBusyError,
    VaultChangedError,
    VaultError,
    VaultSession,
    create,
    export_encrypted_copy,
    generate_password,
    new_entry,
    utc_now,
    wipe_key,
)

from .components import (
    Ghost,
    account_colour,
    account_mark,
    choice_menu,
    brand_mark,
    credential_row,
    detail_group,
    detail_value,
    empty_detail,
    glass_card,
    glass_icon_button,
    glass_text_field,
    pill_button,
    service_name,
    set_busy,
    toolbar_group,
)
from .liquid import dissolve, glass_panel, liquid, set_backdrop
from .motion import MotionSystem
from .preferences import load_preferences, save_preferences
from .theme import PALETTES, AppPalette, background_gradient, get_palette, mix, page_theme


CATEGORIES = ("Pessoal", "Trabalho", "Finanças", "Redes sociais", "Compras", "Outros")
MIN_MASTER_PASSWORD = 15
ROW_BATCH = 40  # More than the tallest window shows at once.


def default_vault_path() -> Path:
    documents = Path.home() / "Documents"
    base = documents if documents.exists() else Path.home()
    return base / "Cofre Local" / "cofre.vault"


class CofreLocalFletApp:
    """Interface desktop principal do Cofre Local."""

    def __init__(self, page: ft.Page) -> None:
        self.page = page
        self.preferences = load_preferences()
        self.palette = get_palette(str(self.preferences["theme"]))
        self.motion = MotionSystem.from_system()
        self.session: VaultSession | None = None
        self.selected_id: str | None = None
        self.selected_filter = "Todas"
        self.search_query = ""
        self.sort_mode = "Nome"
        self.last_activity = time.monotonic()
        self._closing = False
        self._clipboard_token = 0
        self._clipboard_owned = False
        self._current_screen = "welcome"
        self._session_generation = 0
        self._operation_active: set[str] = set()
        self._password_revealed = False
        self._last_detail_width = 0.0
        self._password_slot: ft.Container | None = None
        self._editor_sensitive_fields: list[ft.TextField] = []
        self._sensitive_fields: list[ft.TextField] = []
        self._editor_generation: int | None = None
        self._detached_closes: dict[int, VaultSession] = {}
        self._finishing_close_ids: set[int] = set()
        self._detached_close_event = asyncio.Event()
        self._detached_close_event.set()

        self.file_picker = ft.FilePicker()
        self.clipboard = ft.Clipboard()
        self.page.services.extend([self.file_picker, self.clipboard])

        self._configure_page()
        self.switcher = ft.AnimatedSwitcher(
            content=ft.Container(expand=True),
            duration=self.motion.standard_ms,
            reverse_duration=self.motion.quick_ms,
            switch_in_curve=ft.AnimationCurve.EASE_OUT_CUBIC,
            switch_out_curve=ft.AnimationCurve.EASE_IN_CUBIC,
            transition=ft.AnimatedSwitcherTransition.FADE,
            expand=True,
        )
        self.page.add(self.switcher)
        self.show_welcome()
        self.page.run_task(self._security_loop)
        if os.environ.get("COFRE_LOCAL_FLET_SMOKE") == "1":
            self.page.run_task(self._close_after_smoke_test)

    def _configure_page(self) -> None:
        self.page.title = "Cofre Local"
        # O produto é desktop; o renderer WebGL usado apenas nos testes visuais
        # não carrega de forma fiável fontes variáveis locais.
        if not self.page.web:
            self.page.fonts = {"Inter": "fonts/Inter-Variable.ttf"}
        self.page.theme = page_theme(self.palette)
        self.page.theme_mode = ft.ThemeMode.DARK if self.palette.dark else ft.ThemeMode.LIGHT
        self.page.window.width = 1180
        self.page.window.height = 760
        self.page.window.min_width = 940
        self.page.window.min_height = 620
        self.page.window.prevent_close = True
        self.page.window.on_event = self._on_window_event
        if not self.page.web:
            self.page.run_task(self.page.window.center)
        root_view = self.page.views[0]
        root_view.padding = 0
        root_view.spacing = 0
        root_view.bgcolor = self.palette.background
        self.page.on_keyboard_event = self._on_keyboard
        self.page.on_resize = self._on_resize
        # on_close is a session-expiration callback in Flet, not a desktop
        # window close. Native close is handled by WindowEvent.CLOSE above.
        self.page.on_close = self._on_close
        self.page.on_disconnect = self._on_disconnect

    def _mark_activity(self, _event: Any = None) -> None:
        self.last_activity = time.monotonic()

    def _on_keyboard(self, event: Any) -> None:
        self._mark_activity()
        if self.session is None or not getattr(event, "ctrl", False):
            return
        key = str(getattr(event, "key", "")).upper()
        if key == "L":
            self.lock()
        elif self._current_screen == "dashboard" and not self._dialog_open():
            if key == "N":
                self.show_entry_editor()
            elif key == "F":
                self.page.run_task(self._focus_search)

    async def _focus_search(self) -> None:
        try:
            await self._search_field.focus()
        except RuntimeError:
            pass  # Another shortcut already left this screen.

    def _dialog_open(self) -> bool:
        dialogs = getattr(getattr(self.page, "_dialogs", None), "controls", [])
        return any(isinstance(item, ft.AlertDialog) and item.open for item in dialogs)

    def _scene(self, content: ft.Control, *, key: str, padding: int = 22) -> ft.Container:
        return ft.Container(
            key=key,
            content=content,
            padding=padding,
            gradient=None if key.startswith("dashboard-") else background_gradient(self.palette),
            expand=True,
        )

    def _show(self, content: ft.Control, *, name: str, padding: int = 22) -> None:
        if name != "dashboard":
            self._password_revealed = False
            self._row_cache = {}
            self._rows = {}
            self._matches = []
            self._dashboard_entry_list = None
            self._dashboard_detail_host = None
            self._detail_switcher = None
            self._actions_host = None
            self._password_slot = None
            self._dashboard_result_count = None
        self._current_screen = name
        self._mark_activity()
        self.switcher.content = self._scene(content, key=f"{name}-{time.monotonic_ns()}", padding=padding)
        self.switcher.update()

    def _operation_started(self, name: str) -> bool:
        if name in self._operation_active:
            return False
        self._operation_active.add(name)
        return True

    def _operation_finished(self, name: str) -> None:
        self._operation_active.discard(name)

    def _generation_current(self, generation: int) -> bool:
        return generation == self._session_generation and not self._closing

    def _clear_sensitive_fields(self) -> None:
        # Clear fields before dismissing the modal stack so a retained control
        # cannot display a secret after locking or closing.
        for field in self._sensitive_fields:
            field.value = ""
        self._sensitive_fields = []

    def _close_sensitive_dialogs(self) -> None:
        self._clear_sensitive_fields()
        self._clear_editor_draft()
        try:
            while self.page.pop_dialog() is not None:
                pass
        except (RuntimeError, AttributeError):
            pass

    def _brand(self) -> ft.Column:
        ghost = Ghost(124, self.motion)
        self.page.run_task(ghost.blink)
        return ft.Column(
            [
                ghost.control,
                ft.Text("Cofre Local", size=32, weight=ft.FontWeight.W_700, color=self.palette.text,
                        style=ft.TextStyle(letter_spacing=-1)),
            ],
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=20,
        )

    def _title(self, text: str, subtitle: str) -> ft.Column:
        return ft.Column(
            [
                ft.Text(
                    text,
                    size=25,
                    weight=ft.FontWeight.W_600,
                    style=ft.TextStyle(letter_spacing=-0.6),
                    color=self.palette.text,
                    font_family="Inter",
                ),
                ft.Text(subtitle, size=13, color=self.palette.muted, font_family="Inter"),
            ],
            spacing=5,
        )

    def _dialog_title_style(self) -> ft.TextStyle:
        return ft.TextStyle(size=20, weight=ft.FontWeight.W_700, color=self.palette.text,
                            font_family="Inter", letter_spacing=-0.4)

    def _toast(self, message: str, *, error: bool = False) -> None:
        bar = ft.SnackBar(
            content=ft.Row(
                [
                    ft.Icon(
                        ft.Icons.ERROR_OUTLINE_ROUNDED if error else ft.Icons.CHECK_CIRCLE_OUTLINE_ROUNDED,
                        color="#FFFFFF",
                        size=19,
                    ),
                    ft.Text(message, color="#FFFFFF", size=13, font_family="Inter", expand=True),
                ],
                spacing=10,
                tight=True,
            ),
            bgcolor="#96263B" if error else "#292929",
            behavior=ft.SnackBarBehavior.FLOATING,
            shape=ft.RoundedRectangleBorder(radius=18),
            width=360,
            padding=ft.Padding.symmetric(horizontal=18, vertical=13),
            duration=3500 if error else 1800,
        )
        self.page.show_dialog(bar)

    def show_welcome(self, _event: Any = None) -> None:
        self._session_generation += 1
        self._clear_sensitive_fields()
        recent = Path(str(self.preferences.get("recent_vault", "")))
        recent_exists = bool(str(recent)) and recent.is_file()
        actions: list[ft.Control] = []
        if recent_exists:
            actions.append(liquid(ft.Container(
                ft.Row([
                    ft.Icon(ft.Icons.LOCK_OUTLINE_ROUNDED, size=22, color="#FFFFFF"),
                    ft.Column([
                        ft.Text("Desbloquear cofre recente", size=14, weight=ft.FontWeight.W_600,
                                color="#FFFFFF"),
                        ft.Text(recent.name, size=12, color=ft.Colors.with_opacity(.86, "#FFFFFF"),
                                max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                    ], expand=True, spacing=2, alignment=ft.MainAxisAlignment.CENTER),
                    ft.Icon(ft.Icons.ARROW_FORWARD_ROUNDED, size=18, color="#FFFFFF"),
                ], spacing=12), width=320, height=64, padding=ft.Padding.symmetric(horizontal=22),
                border_radius=32, ink=True, on_click=lambda _e: self.show_unlock(recent),
            ), self.palette, tint=self.palette.action, radius=32))
        actions.extend([
            pill_button("Abrir outro cofre" if recent_exists else "Abrir cofre",
                        self.palette, self._pick_vault, icon=ft.Icons.FOLDER_OPEN_ROUNDED,
                        primary=not recent_exists, floating=True, width=320, large=True),
            pill_button("Criar novo cofre", self.palette, self.show_create,
                        icon=ft.Icons.ADD_ROUNDED, floating=True, width=320, large=True),
        ])

        content = ft.Column([
            self._brand(),
            ft.Text("Palavras-passe cifradas neste dispositivo.", color=self.palette.muted, size=14),
            ft.Container(ft.Column(actions, spacing=12), padding=ft.Padding.only(top=16)),
        ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=10, tight=True)
        self._show(ft.Container(content=content, alignment=ft.Alignment.CENTER, expand=True),
                   name="welcome")

    async def _pick_vault(self, _event: Any = None) -> None:
        selected = await self.file_picker.pick_files(
            dialog_title="Abrir cofre local",
            file_type=ft.FilePickerFileType.CUSTOM,
            allowed_extensions=["vault"],
            allow_multiple=False,
        )
        if selected and selected[0].path:
            self.show_unlock(Path(selected[0].path))

    def show_create(self, _event: Any = None) -> None:
        path_field = glass_text_field(
            self.palette,
            label="Localização do cofre",
            value=str(default_vault_path()),
            prefix_icon=ft.Icons.FOLDER_OUTLINED,
        )
        master_field = glass_text_field(
            self.palette,
            label="Palavra-passe mestra",
            password=True,
            prefix_icon=ft.Icons.KEY_ROUNDED,
            autofocus=True,
        )
        confirm_field = glass_text_field(
            self.palette,
            label="Confirmar palavra-passe",
            password=True,
            prefix_icon=ft.Icons.LOCK_OUTLINE_ROUNDED,
        )
        self._sensitive_fields.extend([master_field, confirm_field])
        status = ft.Text("", size=11.5, color=self.palette.danger, font_family="Inter")

        async def choose_path(_event: Any) -> None:
            picked = await self.file_picker.save_file(
                dialog_title="Guardar novo cofre",
                file_name="cofre.vault",
                file_type=ft.FilePickerFileType.CUSTOM,
                allowed_extensions=["vault"],
            )
            if picked:
                path_field.value = picked if picked.lower().endswith(".vault") else f"{picked}.vault"
                path_field.update()

        async def submit(_event: Any = None) -> None:
            if not self._operation_started("create"):
                return
            self._mark_activity()
            generation = self._session_generation
            try:
                path_text = (path_field.value or "").strip()
                password = master_field.value or ""
                if not path_text:
                    status.value = "Escolha onde guardar o cofre."
                elif len(password) < MIN_MASTER_PASSWORD:
                    status.value = f"Use pelo menos {MIN_MASTER_PASSWORD} caracteres."
                elif password != (confirm_field.value or ""):
                    status.value = "As palavras-passe não coincidem."
                else:
                    status.value = "A criar e a cifrar o cofre…"
                    status.color = self.palette.muted
                    status.update()
                    target = Path(path_text)
                    if target.suffix.lower() != ".vault":
                        target = target.with_suffix(".vault")
                    try:
                        _payload, key, _salt = await asyncio.to_thread(create, target, password)
                        wipe_key(key)
                        opened = await asyncio.to_thread(VaultSession.open, target, password)
                    except FileExistsError:
                        status.value = "Já existe um ficheiro nesse local. Escolha outro nome."
                        status.color = self.palette.danger
                        status.update()
                        return
                    except (VaultError, OSError, ValueError) as exc:
                        status.value = f"Não foi possível criar o cofre: {exc}"
                        status.color = self.palette.danger
                        status.update()
                        return
                    if not self._generation_current(generation):
                        opened.close()
                        return
                    master_field.value = ""
                    confirm_field.value = ""
                    self._open_session(opened)
            finally:
                self._operation_finished("create")

        confirm_field.on_submit = submit
        path_field.expand = True
        master_field.width = confirm_field.width = 492
        card = glass_card(
            ft.Column(
                [
                    ft.Row([
                        brand_mark(52),
                        self._title("Criar um cofre", f"Use uma frase única com pelo menos {MIN_MASTER_PASSWORD} caracteres."),
                    ], spacing=16),
                    ft.Row(
                        [
                            path_field,
                            glass_icon_button(
                                ft.Icons.FOLDER_OPEN_ROUNDED,
                                self.palette,
                                choose_path,
                                tooltip="Escolher local",
                            ),
                        ],
                        spacing=9,
                    ),
                    master_field,
                    confirm_field,
                    ft.Row(
                        [
                            ft.Icon(ft.Icons.INFO_OUTLINE_ROUNDED, size=15, color=self.palette.muted),
                            ft.Text(
                                "Não é possível recuperar uma palavra-passe mestra esquecida.",
                                size=13,
                                color=self.palette.muted,
                                expand=True,
                            ),
                        ],
                        spacing=7,
                    ),
                    status,
                    ft.Row(
                        [
                            pill_button("Voltar", self.palette, self.show_welcome),
                            pill_button(
                                "Criar cofre",
                                self.palette,
                                submit,
                                icon=ft.Icons.ARROW_FORWARD_ROUNDED,
                                primary=True,
                            ),
                        ],
                        alignment=ft.MainAxisAlignment.END,
                        spacing=10,
                    ),
                ],
                alignment=ft.MainAxisAlignment.CENTER,
                spacing=15,
                tight=True,
            ),
            self.palette,
            width=560,
            padding=34,
            strong=True,
            elevated=True,
        )
        self._show(
            ft.Container(content=card, alignment=ft.Alignment.CENTER, expand=True),
            name="create",
        )

    def show_unlock(self, path: Path) -> None:
        self._session_generation += 1
        password_field = glass_text_field(
            self.palette,
            label="Palavra-passe mestra",
            password=True,
            prefix_icon=ft.Icons.KEY_ROUNDED,
            autofocus=True,
        )
        self._sensitive_fields.append(password_field)
        status = ft.Text("", size=13, color=self.palette.danger,
                         text_align=ft.TextAlign.CENTER)
        ghost = Ghost(112, self.motion)
        password_field.on_change = lambda event: ghost.look_away(bool(event.control.value))

        async def submit(_event: Any = None) -> None:
            if not self._operation_started("unlock"):
                return
            self._mark_activity()
            generation = self._session_generation
            try:
                password = password_field.value or ""
                if not password:
                    status.value = "Introduza a palavra-passe mestra."
                    status.update()
                    return
                status.value = ""
                status.update()
                set_busy(unlock_button, "A desbloquear…", True)
                try:
                    opened = await asyncio.to_thread(VaultSession.open, path, password)
                except InvalidMasterPassword:
                    self.page.run_task(ghost.refuse)
                    status.value = "Palavra-passe incorreta ou ficheiro alterado."
                    status.color = self.palette.danger
                    password_field.value = ""
                    password_field.update()
                    status.update()
                    await password_field.focus()
                    return
                except (InvalidVaultFile, VaultBusyError, OSError, ValueError) as exc:
                    status.value = str(exc)
                    status.color = self.palette.danger
                    status.update()
                    return
                if not self._generation_current(generation):
                    opened.close()
                    return
                password_field.value = ""
                self._open_session(opened)
            finally:
                self._operation_finished("unlock")
                if self.session is None and self._generation_current(generation):
                    set_busy(unlock_button, "Desbloquear", False)

        password_field.on_submit = submit
        unlock_button = pill_button("Desbloquear", self.palette, submit, icon=ft.Icons.LOCK_OPEN_ROUNDED,
                                    primary=True, width=360, large=True)

        password_field.width = 360
        password_field.border_radius = 26
        content = ft.Column(
            [
                ghost.control,
                ft.Container(height=4),
                ft.Text("Desbloquear cofre", size=27, weight=ft.FontWeight.W_700,
                        color=self.palette.text, style=ft.TextStyle(letter_spacing=-0.8)),
                ft.Text(path.name, size=14, color=self.palette.muted, tooltip=str(path),
                        max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                ft.Container(height=6),
                password_field,
                unlock_button,
                status,
                pill_button("Usar outro cofre", self.palette, self.show_welcome, floating=True),
            ],
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=12, width=360, tight=True,
        )
        self._show(ft.Container(content=content, alignment=ft.Alignment.CENTER, expand=True),
                   name="unlock")
        self.page.run_task(ghost.blink)

    def _open_session(self, session: VaultSession) -> None:
        if self.session is not None:
            self.session.close()
        self._clear_sensitive_fields()
        self.session = session
        self._session_generation += 1
        self.preferences["recent_vault"] = str(self.session.path)
        save_preferences(self.preferences)
        self.selected_filter = "Todas"
        self.search_query = ""
        self.selected_id = None
        self.show_dashboard()
        if self.session.path.with_suffix(self.session.path.suffix + ".pending").exists():
            self._show_recovery_dialog(session)

    def _show_recovery_dialog(self, session: VaultSession) -> None:
        def recover(_event: Any) -> None:
            if self.session is not session:
                return
            try:
                session.apply_pending_recovery()
            except (VaultError, OSError) as exc:
                self._toast(f"O rascunho não foi aplicado: {exc}", error=True)
                return
            self.page.pop_dialog()
            self.show_dashboard()
            self._toast("Rascunho cifrado recuperado")

        self.page.show_dialog(ft.AlertDialog(
            modal=True,
            title_text_style=self._dialog_title_style(),
            title="Rascunho cifrado encontrado",
            content=ft.Text("Uma gravação anterior falhou. O cofre guardado não foi alterado. Pode recuperar este rascunho agora ou mantê-lo para análise.", color=self.palette.muted),
            actions=[pill_button("Manter sem aplicar", self.palette, lambda _e: self.page.pop_dialog()), pill_button("Recuperar", self.palette, recover, primary=True)],
            bgcolor=self.palette.glass_strong,
            shape=ft.RoundedRectangleBorder(radius=30),
        ))

    def _filtered_entries(self, *, ignore_query: bool = False) -> list[dict[str, Any]]:
        if self.session is None:
            return []
        query = "" if ignore_query else self.search_query.casefold().strip()
        result: list[dict[str, Any]] = []
        for entry in self.session.entries:
            if self.selected_filter == "Favoritos" and not entry.get("favorite"):
                continue
            if self.selected_filter not in ("Todas", "Favoritos") and entry.get("category") != self.selected_filter:
                continue
            if query:
                metadata = " ".join(
                    str(entry.get(field, "")) for field in ("title", "username", "url", "category", "notes")
                )
                if query not in metadata.casefold():
                    continue
            result.append(entry)
        sort_mode = getattr(self, "sort_mode", "Nome")
        if sort_mode == "Recentes":
            return sorted(
                result,
                key=lambda item: str(item.get("updated_at") or item.get("created_at") or ""),
                reverse=True,
            )
        if sort_mode == "Favoritos":
            return sorted(
                result,
                key=lambda item: (not bool(item.get("favorite")), str(item.get("title", "")).casefold()),
            )
        return sorted(result, key=lambda item: str(item.get("title", "")).casefold())

    def _select_filter(self, value: str) -> None:
        self.selected_filter = value
        self.selected_id = None
        self.show_dashboard()

    def _select_entry(self, entry_id: str) -> None:
        if self.session is None or self._current_screen != "dashboard":
            return
        row = self._rows.get(entry_id)
        if row is None:
            return
        self._mark_activity()
        previous = self._rows.get(self.selected_id)
        if previous is not None and previous is not row:
            previous.bgcolor = ft.Colors.TRANSPARENT
        self.selected_id = entry_id
        self._password_revealed = False
        row.bgcolor = self.palette.selection
        self._refresh_detail(row, *([previous] if previous is not None and previous is not row else []))

    def _selected_entry(self) -> dict[str, Any] | None:
        if self.session is None or self.selected_id is None:
            return None
        return next((entry for entry in self.session.entries if entry.get("id") == self.selected_id), None)

    def _entry_list_controls(self, entries: list[dict[str, Any]]) -> list[ft.Control]:
        """Rows for the first accounts only. Scrolling asks for the next ones.

        Rows, and their logos, are built once per dashboard, when first shown.
        Edits, filters and theme changes rebuild the dashboard. Locking drops
        all remaining references.
        """
        self._matches = entries
        position = next((i for i, entry in enumerate(entries) if entry["id"] == self.selected_id), 0)
        self._rows = {}
        if not entries:
            return [ft.Container(
                ft.Column([
                    ft.Icon(ft.Icons.SEARCH_OFF_ROUNDED if self.session.entries else ft.Icons.KEY_ROUNDED,
                            size=30, color=self.palette.muted),
                    ft.Text("Sem resultados" if self.session.entries else "Ainda não há credenciais",
                            size=14, color=self.palette.muted),
                ], horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                alignment=ft.Alignment.CENTER, padding=28,
            )]
        return self._next_rows(max(ROW_BATCH, position + 10))

    def _next_rows(self, count: int) -> list[ft.Control]:
        added = []
        for entry in self._matches[len(self._rows):len(self._rows) + count]:
            entry_id = entry["id"]
            row = self._row_cache.get(entry_id)
            if row is None:
                row = credential_row(
                    entry, self.palette, self.motion, selected=entry_id == self.selected_id,
                    on_click=lambda _e, entry_id=entry_id: self._select_entry(entry_id),
                )
                self._row_cache[entry_id] = row
            elif entry_id != self.selected_id and row.bgcolor != ft.Colors.TRANSPARENT:
                row.bgcolor = ft.Colors.TRANSPARENT
            self._rows[entry_id] = row
            added.append(row)
        return added

    def _on_list_scroll(self, event: Any) -> None:
        self._mark_activity()
        if (self.session is None or self._dashboard_entry_list is None or len(self._rows) >= len(self._matches)
                or event.pixels < event.max_scroll_extent - 900):
            return
        self._dashboard_entry_list.controls.extend(self._next_rows(ROW_BATCH))
        self._dashboard_entry_list.update()

    def _refresh_detail(self, *also: ft.Control) -> None:
        """Redraw only what differs and send it, with *also*, as one message."""
        selected = self._selected_entry()
        self._detail_has_entry = selected is not None
        same = selected is not None and self._detail_entry_id == self.selected_id
        if same and self._password_slot is not None:
            # Revealing or masking is immediate and touches a single line.
            self._password_slot.content = self._password_value(selected)
            self._detail_was_revealed = self._password_revealed
            self.page.update(self._password_slot, *also)
            return
        host = self._detail_switcher
        # Fade between accounts, unless a revealed password would linger in it.
        fade = not self._detail_was_revealed
        host.duration = self.motion.standard_ms if fade else 0
        host.reverse_duration = self.motion.quick_ms if fade else 0
        self._detail_entry_id = self.selected_id
        self._detail_was_revealed = self._password_revealed
        host.content = self._detail_panel(selected) if selected else self._empty_detail()
        changed: list[ft.Control] = [host, *also]
        state = bool(selected.get("favorite")) if selected else None
        if state != self._actions_state:
            self._actions_state = state
            self._actions_host.content = self._entry_actions(selected)
            changed.append(self._actions_host)
        elif self._actions_host.content is not None:
            set_backdrop(self._actions_host.content, False)  # A new account starts at the top.
        light = self._wash_colour(selected)
        if light != self._wash_light:
            self._wash_light = light
            self._wash.gradient = self._wash_gradient(light)
            changed.append(self._wash)
        self.page.update(*changed)

    def _password_value(self, entry: dict[str, Any]) -> ft.Control:
        password = str(entry.get("password", ""))
        return detail_value(
            "Palavra-passe", password, self.palette, secret=True, revealed=self._password_revealed,
            on_reveal=(lambda _e: self._toggle_password_reveal()) if password else None,
            on_copy=(lambda _e: self._copy_secret(password, "Palavra-passe copiada")) if password else None)

    def _with_selected(self, action: Callable[[dict[str, Any]], None]) -> Callable[[Any], None]:
        """Toolbar actions look the account up, so the bar never retains one."""
        def run(_event: Any) -> None:
            entry = self._selected_entry()
            if entry is not None:
                action(entry)
        return run

    def _wash_colour(self, entry: dict[str, Any] | None) -> str:
        colour = account_colour(entry) if entry else self.palette.action
        channels = [int(colour[i:i + 2], 16) for i in (1, 3, 5)]
        # Black and grey marks would only look dirty.
        return colour if max(channels) - min(channels) >= 40 else self.palette.action

    def _wash_gradient(self, colour: str) -> ft.RadialGradient:
        """The account's colour as light behind the glass."""
        base = self.palette.background
        return ft.RadialGradient(
            center=ft.Alignment(-.55, -1.1), radius=1.25,
            colors=[mix(base, colour, .34 if self.palette.dark else .24),
                    mix(base, colour, .11 if self.palette.dark else .08), base],
            stops=[0, .5, 1],
        )

    def _entry_actions(self, entry: dict[str, Any] | None) -> ft.Control | None:
        if entry is None:
            return None
        palette = self.palette
        favorite = bool(entry.get("favorite"))
        edit = pill_button("Editar", palette, self._with_selected(self.show_entry_editor))
        edit.style.padding = ft.Padding.symmetric(horizontal=12)
        edit.style.bgcolor = glass_icon_button(ft.Icons.EDIT, palette, None, tooltip="").style.bgcolor
        more = ft.PopupMenuButton(
            icon=ft.Icons.MORE_HORIZ_ROUNDED, icon_color=palette.muted, icon_size=21, width=38, height=38,
            tooltip="Mais ações", bgcolor=palette.glass_strong, padding=0,
            shape=ft.RoundedRectangleBorder(radius=16),
            items=[ft.PopupMenuItem(
                content=ft.Text("Eliminar credencial", color=palette.danger, size=14),
                icon=ft.Icon(ft.Icons.DELETE_OUTLINE_ROUNDED, color=palette.danger, size=19),
                on_click=self._with_selected(self._confirm_delete))],
        )
        return toolbar_group([
            glass_icon_button(
                ft.Icons.STAR_ROUNDED if favorite else ft.Icons.STAR_OUTLINE_ROUNDED, palette,
                self._with_selected(self._toggle_favorite), selected=favorite,
                tooltip="Remover dos favoritos" if favorite else "Adicionar aos favoritos"),
            edit, more,
        ], palette)

    def _empty_detail(self) -> ft.Container:
        return empty_detail(self.palette, empty=not self.session.entries)

    @staticmethod
    def _count_label(count: int) -> str:
        return "1 credencial" if count == 1 else f"{count} credenciais"

    def _refresh_dashboard_content(self) -> None:
        if self.session is None or self._current_screen != "dashboard":
            return
        entries = self._filtered_entries()
        self._password_revealed = False
        self._dashboard_entry_list.controls = self._entry_list_controls(entries)
        self._dashboard_result_count.value = self._count_label(len(entries))
        changed: list[ft.Control] = [self._dashboard_entry_list, self._dashboard_result_count]
        if self._reset_button.visible != self._view_is_filtered():
            self._reset_button.visible = self._view_is_filtered()
            changed.append(self._reset_button)
        if self._detail_has_entry:
            self._refresh_detail(*changed)
        else:
            self.page.update(*changed)

    def _view_is_filtered(self) -> bool:
        return bool(self.search_query) or self.selected_filter != "Todas" or self.sort_mode != "Nome"

    def _open_first_result(self, _event: Any = None) -> None:
        if self._rows:
            self._select_entry(next(iter(self._rows)))

    def show_dashboard(self, _event: Any = None) -> None:
        if self.session is None:
            self.show_welcome()
            return
        self._password_revealed = False
        palette = self.palette
        entries = self._filtered_entries()
        selected = next((item for item in entries if item["id"] == self.selected_id), None)
        if selected is None and entries:
            selected = entries[0]
        self.selected_id = selected["id"] if selected else None
        search = glass_text_field(
            palette, hint="Pesquisar", value=self.search_query,
            prefix_icon=ft.Icons.SEARCH_ROUNDED, on_change=self._on_search,
            on_submit=self._open_first_result, expand=True,
        )
        search.height = 40
        search.border_radius = 20
        search.border_color = ft.Colors.TRANSPARENT
        search.fill_color = ft.Colors.with_opacity(.09 if palette.dark else .06, palette.text)
        search.tooltip = "Pesquisar (Ctrl+F)"
        self._search_field = search
        filters = choice_menu(palette, "Filtrar", self.selected_filter,
                              ("Todas", "Favoritos", *CATEGORIES), self._select_filter)
        sort = choice_menu(palette, "Ordenar", self.sort_mode, ("Nome", "Recentes", "Favoritos"),
                           self._on_sort, icon=ft.Icons.SORT_ROUNDED)
        self._dashboard_result_count = ft.Text(self._count_label(len(entries)), size=12, color=palette.muted)
        self._row_cache = {}
        self._dashboard_entry_list = ft.ListView(
            controls=self._entry_list_controls(entries), spacing=3, expand=True,
            build_controls_on_demand=True, on_scroll=self._on_list_scroll,
            padding=ft.Padding.only(bottom=30),
        )
        self._detail_has_entry = selected is not None
        self._detail_entry_id = self.selected_id
        self._detail_was_revealed = False
        self._detail_switcher = ft.AnimatedSwitcher(
            content=self._detail_panel(selected) if selected else self._empty_detail(),
            duration=self.motion.standard_ms, reverse_duration=self.motion.quick_ms,
            switch_in_curve=ft.AnimationCurve.EASE_OUT_CUBIC, expand=True,
        )
        self._reset_button = glass_icon_button(
            ft.Icons.FILTER_ALT_OFF_OUTLINED, palette,
            lambda _e: self._reset_filters(), tooltip="Limpar pesquisa e filtros")
        self._reset_button.visible = self._view_is_filtered()
        minutes = int(self.preferences["auto_lock_minutes"])
        lock = pill_button("Bloquear", palette, self.lock, icon=ft.Icons.LOCK_OUTLINE_ROUNDED)
        lock.tooltip = f"Bloquear agora (Ctrl+L). Bloqueio automático após {minutes} min."
        sidebar = glass_panel(ft.Container(ft.Column([
            ft.Container(ft.Row([
                brand_mark(34),
                ft.Text("Cofre Local", size=19, weight=ft.FontWeight.W_700, color=palette.text,
                        expand=True, style=ft.TextStyle(letter_spacing=-0.5)),
            ], spacing=11), padding=ft.Padding.only(left=6, top=4, bottom=4)),
            ft.Row([search]),
            ft.Row([filters, ft.Container(expand=True), self._reset_button, sort], spacing=2),
            dissolve(self._dashboard_entry_list, bottom=.07),
            ft.Row([
                lock,
                ft.Container(self._dashboard_result_count, expand=True,
                             alignment=ft.Alignment.CENTER_RIGHT),
                glass_icon_button(ft.Icons.SETTINGS_OUTLINED, palette, self.show_settings,
                                  tooltip="Definições"),
            ], spacing=6),
        ], spacing=10), padding=12), palette, radius=24, left=10, top=10, bottom=10, width=316)
        self._wash_light = self._wash_colour(selected)
        self._actions_state = bool(selected.get("favorite")) if selected else None
        self._wash = ft.Container(
            left=0, top=0, right=0, bottom=0, bgcolor=palette.background,
            gradient=self._wash_gradient(self._wash_light),
            animate=ft.Animation(self.motion.deliberate_ms, ft.AnimationCurve.EASE_OUT),
        )
        self._actions_host = ft.Container(self._entry_actions(selected))
        # The main action stays apart from the group and is the only tinted one.
        toolbar = ft.Row([
            self._actions_host,
            glass_icon_button(ft.Icons.ADD_ROUNDED, palette, self.show_entry_editor,
                              tooltip="Nova credencial (Ctrl+N)", primary=True, size=44),
        ], spacing=10, tight=True, top=18, right=22)
        self._dashboard_detail_host = ft.Container(
            ft.Stack([self._detail_switcher, toolbar], fit=ft.StackFit.EXPAND),
            left=336, top=0, right=0, bottom=0)
        self._show(ft.Stack([self._wash, self._dashboard_detail_host, sidebar], expand=True,
                            fit=ft.StackFit.EXPAND), name="dashboard", padding=0)

    def _on_search(self, event: Any) -> None:
        self._mark_activity()
        self.search_query = event.control.value or ""
        self.selected_id = None
        self._refresh_dashboard_content()

    def _on_sort(self, value: str) -> None:
        self.sort_mode = value
        self.show_dashboard()

    def _reset_filters(self) -> None:
        self.selected_filter = "Todas"
        self.search_query = ""
        self.sort_mode = "Nome"
        self.selected_id = None
        self._password_revealed = False
        self.show_dashboard()

    def _detail_panel(self, entry: dict[str, Any]) -> ft.Container:
        palette = self.palette
        username = str(entry.get("username", ""))
        self._password_slot = ft.Container(self._password_value(entry))
        website = str(entry.get("url", ""))
        notes = str(entry.get("notes", ""))
        access = [
            detail_value("Utilizador", username, palette,
                         on_copy=(lambda _e: self._copy_secret(username, "Utilizador copiado")) if username else None),
            self._password_slot,
        ]
        if website:
            access.append(detail_value(
                "Website", website, palette,
                on_copy=lambda _e: self._copy_secret(website, "Endereço copiado"),
                on_open=lambda _e: self._open_website(website)))
        body: list[ft.Control] = [
            ft.Row([
                account_mark(entry, 68),
                ft.Container(width=4),
                ft.Column([
                    ft.Text(str(entry.get("title", "Sem nome")), size=30, weight=ft.FontWeight.W_700,
                            color=palette.text, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS,
                            style=ft.TextStyle(letter_spacing=-0.9, height=1.15)),
                    ft.Text(str(entry.get("category", "Outros")), size=14, color=palette.muted),
                ], spacing=3, expand=True),
            ], spacing=8),
            ft.Container(height=10),
            detail_group(access, palette),
        ]
        if notes:
            body.append(detail_group([detail_value("Notas", notes, palette)], palette))
        updated = self._date_label(entry.get("updated_at") or entry.get("created_at"))
        if updated:
            body.append(ft.Container(
                ft.Text(f"Atualizada em {updated}", size=12, color=palette.muted),
                padding=ft.Padding.only(left=18)))
        return ft.Container(
            dissolve(ft.Column(
                [ft.Container(ft.Column(body, spacing=16), width=self._detail_width(),
                              padding=ft.Padding.only(top=88, bottom=28))],
                scroll=ft.ScrollMode.AUTO, expand=True, on_scroll=self._on_detail_scroll,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER), top=.115),
            padding=ft.Padding.symmetric(horizontal=36), expand=True,
            alignment=ft.Alignment.TOP_CENTER,
        )

    def _on_detail_scroll(self, event: Any) -> None:
        self._mark_activity()
        toolbar = self._actions_host.content if self._actions_host is not None else None
        if toolbar is not None:
            set_backdrop(toolbar, event.pixels > 1)

    def _detail_width(self) -> float:
        """Keep actions close to their values in wide windows."""
        try:
            available = float(self.page.width or self.page.window.width or 1180) - 336 - 72
        except (TypeError, ValueError, RuntimeError):
            available = 680
        return max(420, min(680, available))

    def _on_resize(self, _event: Any = None) -> None:
        if self.session is not None and self._current_screen == "dashboard":
            width = self._detail_width()
            if width != self._last_detail_width:
                self._last_detail_width = width
                self._detail_entry_id = None  # The whole panel has a new width.
                self._refresh_detail()

    @staticmethod
    def _date_label(value: Any) -> str:
        try:
            moment = datetime.fromisoformat(str(value).replace("Z", "+00:00")).astimezone()
        except (ValueError, OSError, OverflowError):
            return ""
        months = "janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro".split()
        return f"{moment.day} de {months[moment.month - 1]} de {moment.year}"

    def _toggle_password_reveal(self) -> None:
        if self.session is None or self._current_screen != "dashboard" or not self.selected_id:
            return
        self._mark_activity()
        self._password_revealed = not self._password_revealed
        self._refresh_detail()

    def _open_website(self, url: str) -> None:
        target = url.strip()
        if target and not target.lower().startswith(("http://", "https://")):
            target = f"https://{target}"
        if target:
            self.page.run_task(self._open_website_async, target)

    async def _open_website_async(self, target: str) -> None:
        await self.page.launch_url(target)

    def _persist(self) -> bool:
        if self.session is None:
            return False
        try:
            self.session.persist()
        except (VaultError, OSError) as exc:
            self._toast(f"Não foi possível guardar: {exc}", error=True)
            return False
        return True

    def _clear_editor_draft(self) -> None:
        """Clear controls that can retain a credential after leaving the editor."""
        for field in self._editor_sensitive_fields:
            field.value = ""
        self._editor_sensitive_fields = []
        self._editor_generation = None

    def _leave_entry_editor(self, _event: Any = None) -> None:
        self._clear_editor_draft()
        if self.session is not None:
            self.show_dashboard()

    def show_entry_editor(self, entry: dict[str, Any] | Any | None = None) -> None:
        """Show a full-page draft bound to the current vault session.

        The draft deliberately has no vault side effects until Guardar.  Both the
        session object and generation are checked at that boundary so an old page
        callback can never write into a subsequently unlocked vault.
        """
        if self.session is None:
            self.show_welcome()
            return
        if not isinstance(entry, dict):
            entry = None
        self._clear_editor_draft()
        session = self.session
        generation = self._session_generation
        entry_id = str(entry.get("id", "")) if entry else None
        self._editor_generation = generation
        title_field = glass_text_field(self.palette, label="Nome da credencial *", hint="Ex.: conta de trabalho", value=str(entry.get("title", "")) if entry else "", autofocus=True)
        username_field = glass_text_field(self.palette, label="Utilizador ou email", value=str(entry.get("username", "")) if entry else "")
        password_field = glass_text_field(
            self.palette,
            label="Palavra-passe",
            value=str(entry.get("password", "")) if entry else "",
            password=True,
            expand=True,
        )
        url_field = glass_text_field(self.palette, label="Website", value=str(entry.get("url", "")) if entry else "")
        notes_field = glass_text_field(
            self.palette,
            label="Notas",
            value=str(entry.get("notes", "")) if entry else "",
            multiline=True,
        )
        self._editor_sensitive_fields = [title_field, username_field, password_field, url_field, notes_field]
        category = ft.Dropdown(
            label="Categoria",
            value=str(entry.get("category", "Outros")) if entry else "Outros",
            options=[ft.DropdownOption(key=value, text=value) for value in CATEGORIES],
            filled=True,
            fill_color=self.palette.glass,
            border_color=self.palette.border,
            focused_border_color=self.palette.accent,
            border_radius=11,
            text_size=14,
            color=self.palette.text,
            expand=True,
        )
        favorite = ft.Checkbox(
            label="Marcar como favorita",
            value=bool(entry.get("favorite")) if entry else False,
            active_color=self.palette.accent,
        )
        status = ft.Text("", size=13, color=self.palette.danger)

        def draft_mark() -> ft.Container:
            return account_mark({"title": title_field.value, "url": url_field.value,
                                 "category": category.value}, 52)

        preview = ft.AnimatedSwitcher(
            content=draft_mark(), duration=self.motion.standard_ms,
            reverse_duration=self.motion.quick_ms, transition=ft.AnimatedSwitcherTransition.SCALE,
        )
        shown = [service_name(entry or {}), category.value]

        def update_preview(_event: Any = None) -> None:
            self._mark_activity()
            name = service_name({"title": title_field.value, "url": url_field.value})
            if [name, category.value] != shown:
                shown[:] = [name, category.value]
                preview.content = draft_mark()
                preview.update()

        title_field.on_change = url_field.on_change = category.on_select = update_preview

        def save_entry(_event: Any) -> None:
            if (
                self.session is not session
                or not self._generation_current(generation)
                or self._editor_generation != generation
            ):
                return
            title = (title_field.value or "").strip()
            if not title:
                status.value = "Dê um nome a esta credencial."
                status.update()
                return
            candidate = session.snapshot()
            if entry_id is None:
                saved = new_entry(
                    title=title,
                    username=username_field.value or "",
                    password=password_field.value or "",
                    url=url_field.value or "",
                    category=category.value or "Outros",
                    notes=notes_field.value or "",
                    favorite=bool(favorite.value),
                )
                candidate["entries"].append(saved)
            else:
                current = next((item for item in candidate["entries"] if item.get("id") == entry_id), None)
                if current is None:
                    status.value = "Esta credencial já não existe. Volte ao cofre."
                    status.update()
                    return
                saved = deepcopy(current)
                saved.update({"title": title, "username": username_field.value or "", "password": password_field.value or "", "url": (url_field.value or "").strip(), "category": category.value or "Outros", "notes": notes_field.value or "", "favorite": bool(favorite.value), "updated_at": utc_now()})
                candidate["entries"] = [saved if item.get("id") == saved["id"] else item for item in candidate["entries"]]
            try:
                session.apply(candidate)
            except (VaultError, OSError) as exc:
                status.value = f"Não foi possível guardar: {exc}"
                status.update()
                return
            else:
                self.selected_id = saved["id"]
                if not any(item["id"] == self.selected_id for item in self._filtered_entries()):
                    self.search_query = ""
                    self.selected_filter = "Todas"
                self._clear_editor_draft()
                self.show_dashboard()
                self._toast("Credencial guardada")

        # Only the fields scroll. Header, errors and actions remain visible,
        # including short laptop windows and increased display scaling.
        fields = ft.Column(
            [
                ft.Text("Dados de acesso", size=13, weight=ft.FontWeight.W_600, color=self.palette.muted),
                ft.ResponsiveRow(
                    [
                        ft.Container(title_field, col={"xs": 12, "md": 6}),
                        ft.Container(username_field, col={"xs": 12, "md": 6}),
                        ft.Container(ft.Row([
                            password_field,
                            glass_icon_button(ft.Icons.CASINO_OUTLINED, self.palette,
                                lambda _e: self._show_password_generator(password_field, generation, session),
                                tooltip="Gerar palavra-passe"),
                        ], spacing=8), col={"xs": 12, "md": 6}),
                        ft.Container(url_field, col={"xs": 12, "md": 6}),
                    ], spacing=16, run_spacing=20,
                ),
                ft.Container(height=4),
                ft.Divider(height=1, color=self.palette.border),
                ft.Text("Organização", size=13, weight=ft.FontWeight.W_600, color=self.palette.muted),
                ft.ResponsiveRow([
                    ft.Container(category, col={"xs": 12, "md": 6}),
                    ft.Container(favorite, col={"xs": 12, "md": 6}, padding=ft.Padding.only(top=8)),
                    ft.Container(notes_field, col=12),
                ], spacing=16, run_spacing=20),
                ft.Text("* Campo obrigatório. Os restantes campos são opcionais.", size=12, color=self.palette.muted),
            ], spacing=18, scroll=ft.ScrollMode.AUTO, expand=True,
        )
        editor_card = glass_card(
            ft.Column([
                ft.Row([
                    glass_icon_button(ft.Icons.ARROW_BACK_ROUNDED, self.palette,
                        self._leave_entry_editor, tooltip="Voltar ao cofre"),
                    ft.Column([
                        ft.Text("Editar credencial" if entry else "Nova credencial", size=24,
                            weight=ft.FontWeight.W_600, color=self.palette.text),
                        ft.Text("Preencha os dados que quer guardar.", size=13, color=self.palette.muted),
                    ], spacing=4, expand=True),
                    preview,
                ], spacing=16),
                ft.Divider(height=1, color=self.palette.border),
                ft.Container(fields, expand=True, padding=ft.Padding.symmetric(vertical=8)),
                ft.Divider(height=1, color=self.palette.border),
                status,
                ft.Row([
                    ft.Icon(ft.Icons.LOCK_OUTLINE_ROUNDED, size=16, color=self.palette.muted),
                    ft.Text("Guardado apenas neste dispositivo.", size=12,
                        color=self.palette.muted, expand=True),
                    pill_button("Cancelar", self.palette, self._leave_entry_editor),
                    pill_button("Guardar", self.palette, save_entry,
                        icon=ft.Icons.CHECK_ROUNDED, primary=True),
                ], spacing=12),
            ], spacing=16, expand=True),
            self.palette, padding=24, strong=True, expand=True,
        )
        self._show(editor_card, name="entry-editor", padding=18)

    # Compatibility for callbacks created by earlier dashboard instances.
    def _show_entry_dialog(self, entry: dict[str, Any] | Any | None = None) -> None:
        self.show_entry_editor(entry)

    def _show_password_generator(
        self,
        target_field: ft.TextField,
        generation: int | None = None,
        origin_session: VaultSession | None = None,
    ) -> None:
        length_label = ft.Text("24 caracteres", size=12.5, color=self.palette.text)
        length = ft.Slider(
            value=24,
            min=8,
            max=64,
            divisions=56,
            active_color=self.palette.accent,
            inactive_color=self.palette.accent_soft,
        )
        uppercase = ft.Checkbox(label="Maiúsculas", value=True, active_color=self.palette.accent)
        lowercase = ft.Checkbox(label="Minúsculas", value=True, active_color=self.palette.accent)
        digits = ft.Checkbox(label="Números", value=True, active_color=self.palette.accent)
        symbols = ft.Checkbox(label="Símbolos", value=True, active_color=self.palette.accent)
        generated = glass_text_field(
            self.palette,
            label="Resultado",
            value=generate_password(),
            password=True,
        )
        generated.width = 460
        self._sensitive_fields.append(generated)
        status = ft.Text("", size=12, color=self.palette.danger)

        def regenerate(_event: Any = None) -> None:
            try:
                generated.value = generate_password(
                    int(length.value or 24),
                    uppercase=bool(uppercase.value),
                    lowercase=bool(lowercase.value),
                    digits=bool(digits.value),
                    symbols=bool(symbols.value),
                )
            except ValueError as exc:
                status.value = str(exc)
                status.update()
                return
            status.value = ""
            generated.update()
            status.update()

        def update_length(_event: Any) -> None:
            length_label.value = f"{int(length.value or 24)} caracteres"
            length_label.update()
            regenerate()

        length.on_change = update_length

        def use_password(_event: Any) -> None:
            if generation is not None and (
                not self._generation_current(generation)
                or self._editor_generation != generation
                or (origin_session is not None and self.session is not origin_session)
            ):
                self.page.pop_dialog()
                return
            value = generated.value or ""
            if not value:
                regenerate()
                value = generated.value or ""
            if value:
                target_field.value = value
                target_field.update()
                generated.value = ""
                self.page.pop_dialog()
                self._toast("Palavra-passe segura aplicada")

        def cancel(_event: Any) -> None:
            generated.value = ""
            self.page.pop_dialog()

        dialog = ft.AlertDialog(
            modal=True,
            title_text_style=self._dialog_title_style(),
            title="Gerar palavra-passe",
            content=ft.Container(
                content=ft.Column(
                    [
                        ft.Text(
                            "Gerada localmente com aleatoriedade criptográfica.",
                            size=11.5,
                            color=self.palette.muted,
                        ),
                        length_label,
                        length,
                        ft.Row([uppercase, lowercase], spacing=12),
                        ft.Row([digits, symbols], spacing=12),
                        generated,
                        status,
                    ],
                    spacing=10,
                    tight=True,
                ),
                width=460,
            ),
            actions=[
                pill_button("Cancelar", self.palette, cancel),
                pill_button("Gerar outra", self.palette, regenerate, icon=ft.Icons.REFRESH_ROUNDED),
                pill_button("Usar esta", self.palette, use_password, icon=ft.Icons.CHECK_ROUNDED, primary=True),
            ],
            bgcolor=self.palette.glass_strong,
            barrier_color=ft.Colors.with_opacity(0.32, "#000000"),
            shape=ft.RoundedRectangleBorder(radius=30),
        )
        self.page.show_dialog(dialog)

    def _toggle_favorite(self, entry: dict[str, Any]) -> None:
        if self.session is None:
            return
        session = self.session
        generation = self._session_generation
        entry_id = entry.get("id")
        if not self._generation_current(generation) or self.session is not session:
            return
        candidate = session.snapshot()
        found = False
        for item in candidate["entries"]:
            if item.get("id") == entry_id:
                item["favorite"] = not bool(item.get("favorite"))
                item["updated_at"] = utc_now()
                found = True
        if not found or self.session is not session or not self._generation_current(generation):
            return
        try:
            session.apply(candidate)
        except (VaultError, OSError) as exc:
            self._toast(f"Não foi possível guardar: {exc}", error=True)
        else:
            self.show_dashboard()

    def _confirm_delete(self, entry: dict[str, Any]) -> None:
        if self.session is None:
            return
        session = self.session
        generation = self._session_generation
        entry_id = entry.get("id")

        def remove(_event: Any) -> None:
            if self.session is not session or not self._generation_current(generation):
                return
            candidate = session.snapshot()
            remaining = [item for item in candidate["entries"] if item.get("id") != entry_id]
            if len(remaining) == len(candidate["entries"]):
                self.page.pop_dialog()
                return
            candidate["entries"] = remaining
            try:
                session.apply(candidate)
            except (VaultError, OSError) as exc:
                self._toast(f"Não foi possível guardar: {exc}", error=True)
            else:
                self.selected_id = None
                self.page.pop_dialog()
                self.show_dashboard()
                self._toast("Credencial eliminada")

        dialog = ft.AlertDialog(
            modal=True,
            title_text_style=self._dialog_title_style(),
            title="Eliminar credencial?",
            content=ft.Text(
                f"\u201c{entry.get('title', 'Sem nome')}\u201d será removida do cofre cifrado.",
                color=self.palette.muted,
            ),
            actions=[
                pill_button("Cancelar", self.palette, lambda _e: self.page.pop_dialog()),
                pill_button("Eliminar credencial", self.palette, remove, danger=True, primary=True),
            ],
            bgcolor=self.palette.glass_strong,
            shape=ft.RoundedRectangleBorder(radius=30),
        )
        self.page.show_dialog(dialog)

    def _copy_secret(self, value: str, message: str) -> None:
        if not value or self.session is None:
            return
        self.page.run_task(self._copy_secret_async, value, message, self._session_generation, self.session)

    async def _copy_secret_async(
        self, value: str, message: str, generation: int, origin_session: VaultSession
    ) -> None:
        if not self._generation_current(generation) or self.session is not origin_session:
            return
        await self.clipboard.set(value)
        self._clipboard_owned = True
        if not self._generation_current(generation) or self.session is not origin_session:
            # A lock happened while the clipboard service was awaiting; do not
            # leave a copied secret behind.
            await self._clear_clipboard_now()
            return
        self._clipboard_token += 1
        token = self._clipboard_token
        self.page.run_task(self._clear_clipboard_later, value, token)
        self._toast(f"{message}. Limpeza em 30 s.")

    async def _clear_clipboard_later(self, value: str, token: int) -> None:
        await asyncio.sleep(30)
        if token != self._clipboard_token:
            return
        try:
            current = await self.clipboard.get()
            if token == self._clipboard_token:
                if current == value:
                    await self.clipboard.set("")
                self._clipboard_owned = False
        except Exception:
            pass

    def show_settings(self, _event: Any = None) -> None:
        if self.session is None:
            self.show_welcome()
            return
        auto_lock = ft.Slider(
            value=int(self.preferences["auto_lock_minutes"]),
            min=1,
            max=60,
            divisions=59,
            label="{value} min",
            active_color=self.palette.accent,
            inactive_color=self.palette.accent_soft,
        )
        duration = ft.Text(f"{int(auto_lock.value)} min", width=64, color=self.palette.text, size=14)

        def preview_duration(event: Any) -> None:
            duration.value = f"{int(event.control.value)} min"
            duration.update()

        auto_lock.on_change = preview_duration
        auto_lock.expand = True
        theme_cards = [self._theme_card(key, theme) for key, theme in PALETTES.items()]

        def save_lock(_event: Any) -> None:
            self.preferences["auto_lock_minutes"] = int(auto_lock.value or 5)
            save_preferences(self.preferences)
            self.last_activity = time.monotonic()
            self._toast("Bloqueio automático atualizado")
            self.show_settings()

        def section(title: str, *rows: ft.Control) -> ft.Column:
            return ft.Column([
                ft.Text(title, size=15, color=self.palette.text, weight=ft.FontWeight.W_600),
                detail_group(list(rows), self.palette),
            ], spacing=10)

        def setting(title: str, note: str, *controls: ft.Control) -> ft.Row:
            return ft.Row([
                ft.Column([
                    ft.Text(title, size=14, color=self.palette.text),
                    ft.Text(note, size=12, color=self.palette.muted, max_lines=2,
                            overflow=ft.TextOverflow.ELLIPSIS),
                ], spacing=3, expand=True),
                *controls,
            ], spacing=12)

        body = ft.Column([
            ft.Row([
                glass_icon_button(ft.Icons.ARROW_BACK_ROUNDED, self.palette, self.show_dashboard,
                                  tooltip="Voltar ao cofre"),
                ft.Text("Definições", size=27, weight=ft.FontWeight.W_700, color=self.palette.text,
                        style=ft.TextStyle(letter_spacing=-0.8), expand=True),
            ], spacing=10),
            ft.Column([
                ft.Text("Tema", size=15, color=self.palette.text, weight=ft.FontWeight.W_600),
                ft.Row(theme_cards, spacing=12),
            ], spacing=10),
            section(
                "Segurança",
                setting("Bloqueio automático", "Tempo máximo sem atividade.",
                        ft.Container(auto_lock, width=220), duration,
                        pill_button("Guardar tempo", self.palette, save_lock)),
                setting("Palavra-passe mestra", "Volta a cifrar todo o cofre com a nova palavra-passe.",
                        pill_button("Alterar", self.palette, self._change_master_dialog)),
                setting("Bloquear agora", "Fecha o cofre e limpa os dados do ecrã.",
                        pill_button("Bloquear", self.palette, self.lock,
                                    icon=ft.Icons.LOCK_OUTLINE_ROUNDED)),
            ),
            section(
                "Ficheiro",
                setting("Localização", str(self.session.path)),
                setting("Cópia de segurança", "Cria uma cópia cifrada, protegida pela mesma palavra-passe.",
                        pill_button("Exportar cópia", self.palette, self._export_copy)),
            ),
            ft.Row([
                brand_mark(28),
                ft.Text(f"Cofre Local {__version__}. Funciona sem internet. A licença está por definir.",
                        size=12, color=self.palette.muted, expand=True),
            ], spacing=10),
        ], spacing=26, width=720)
        self._show(ft.Column([ft.Row([ft.Container(body, padding=ft.Padding.only(top=26, bottom=26))],
                                     alignment=ft.MainAxisAlignment.CENTER)],
                             scroll=ft.ScrollMode.AUTO, expand=True),
                   name="settings", padding=0)

    def _theme_card(self, key: str, theme: AppPalette) -> ft.Container:
        """A miniature of the window in the theme it applies."""
        current = key == self.palette.key

        def bar(width: float, color: str, height: float = 5) -> ft.Container:
            return ft.Container(width=width, height=height, bgcolor=color, border_radius=3)

        miniature = ft.Container(ft.Row([
            ft.Container(ft.Column([bar(26, theme.text), bar(34, theme.accent_soft, 12),
                                    bar(30, theme.muted), bar(24, theme.muted)], spacing=6),
                         bgcolor=theme.sidebar, width=54, padding=9),
            ft.Container(ft.Column([
                ft.Row([ft.Container(width=18, height=18, border_radius=5, bgcolor=theme.action)]),
                ft.Container(height=24, bgcolor=theme.glass_strong, border_radius=5,
                             border=ft.Border.all(1, theme.border)),
            ], spacing=8, horizontal_alignment=ft.CrossAxisAlignment.STRETCH), expand=True, padding=10),
        ], spacing=0, vertical_alignment=ft.CrossAxisAlignment.STRETCH),
            height=82, bgcolor=theme.glass, border_radius=12, clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
            border=ft.Border.all(2, self.palette.accent if current else self.palette.border))
        return ft.Container(
            ft.Column([
                miniature,
                ft.Text(theme.name, size=13, color=self.palette.text, text_align=ft.TextAlign.CENTER,
                        weight=ft.FontWeight.W_600 if current else ft.FontWeight.W_400),
            ], spacing=8, horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
            expand=True, border_radius=14, on_click=lambda _e: self._apply_theme(key),
            tooltip=f"{theme.name}, em uso" if current else f"Usar {theme.name}",
        )

    def _apply_theme(self, key: str) -> None:
        if key not in PALETTES or key == self.palette.key:
            return
        self.preferences["theme"] = key
        save_preferences(self.preferences)
        self.palette = get_palette(key)
        self.page.theme = page_theme(self.palette)
        self.page.theme_mode = ft.ThemeMode.DARK if self.palette.dark else ft.ThemeMode.LIGHT
        self.page.views[0].bgcolor = self.palette.background
        self.page.update()
        self.show_settings()

    async def _export_copy(self, _event: Any = None) -> None:
        if self.session is None:
            return
        session = self.session
        generation = getattr(self, "_session_generation", 0)
        destination = await self.file_picker.save_file(
            dialog_title="Exportar cópia cifrada",
            file_name=f"{session.path.stem}-copia.vault",
            file_type=ft.FilePickerFileType.CUSTOM,
            allowed_extensions=["vault"],
        )
        if not destination:
            return
        if (hasattr(self, "_session_generation") and not self._generation_current(generation)) or self.session is not session:
            return
        target = Path(destination)
        if target.suffix.lower() != ".vault":
            target = target.with_suffix(".vault")
        try:
            export_encrypted_copy(session.path, target)
        except (OSError, ValueError) as exc:
            self._toast(str(exc), error=True)
            return
        self._toast("Cópia cifrada exportada")

    def _change_master_dialog(self, _event: Any = None) -> None:
        if self.session is None:
            return
        new_password = glass_text_field(self.palette, label="Nova palavra-passe mestra", password=True, autofocus=True)
        confirm = glass_text_field(self.palette, label="Confirmar nova palavra-passe", password=True)
        new_password.width = confirm.width = 460
        self._sensitive_fields.extend([new_password, confirm])
        status = ft.Text("", size=12, color=self.palette.danger)

        async def change(_event: Any) -> None:
            if self.session is None or not self._operation_started("rotate"):
                return
            session = self.session
            generation = self._session_generation
            try:
                value = new_password.value or ""
                if len(value) < MIN_MASTER_PASSWORD:
                    status.value = f"Use pelo menos {MIN_MASTER_PASSWORD} caracteres."
                    status.update()
                    return
                if value != (confirm.value or ""):
                    status.value = "As palavras-passe não coincidem."
                    status.update()
                    return
                status.value = "A voltar a cifrar o cofre…"
                status.color = self.palette.muted
                status.update()
                try:
                    await asyncio.to_thread(session.rotate_master_password, value)
                except (VaultError, OSError, ValueError) as exc:
                    status.value = f"Não foi possível alterar: {exc}"
                    status.color = self.palette.danger
                    status.update()
                    return
                if not self._generation_current(generation) or self.session is not session:
                    return
                new_password.value = ""
                confirm.value = ""
                self.page.pop_dialog()
                self._toast("Palavra-passe mestra alterada")
            finally:
                self._operation_finished("rotate")

        def cancel(_event: Any) -> None:
            if "rotate" not in self._operation_active:
                self._clear_sensitive_fields()
                self.page.pop_dialog()

        dialog = ft.AlertDialog(
            modal=True,
            title_text_style=self._dialog_title_style(),
            title="Alterar palavra-passe mestra",
            content=ft.Container(
                content=ft.Column(
                    [
                        ft.Text(
                            "A cópia .backup mantém a palavra-passe anterior. Guarde-a num local seguro.",
                            size=11.5,
                            color=self.palette.muted,
                        ),
                        new_password,
                        confirm,
                        status,
                    ],
                    spacing=16,
                    tight=True,
                ),
                width=460,
            ),
            actions=[
                pill_button("Cancelar", self.palette, cancel),
                pill_button("Alterar", self.palette, change, icon=ft.Icons.KEY_ROUNDED, primary=True),
            ],
            bgcolor=self.palette.glass_strong,
            shape=ft.RoundedRectangleBorder(radius=30),
        )
        self.page.show_dialog(dialog)

    def lock(self, _event: Any = None) -> None:
        if self.session is None:
            self.show_welcome()
            return
        path = self.session.path
        session = self._detach_session_for_lock()
        self.show_unlock(path)
        if session is not None:
            self.page.run_task(self._finish_secure_close, session)

    def _detach_session_for_lock(self, *, page_services_available: bool = True) -> VaultSession | None:
        if self.session is None:
            return None
        session = self.session
        self._session_generation += 1
        if page_services_available:
            self._close_sensitive_dialogs()
        else:
            # A disconnect has no live Flet connection. Do not call pop_dialog,
            # update, clipboard, or run_task there; just drop local references.
            for field in self._sensitive_fields:
                field.value = ""
            self._sensitive_fields = []
            self._clear_editor_draft()
        self.session = None
        self.selected_id = None
        self.search_query = ""
        self._password_revealed = False
        # These controls retain rendered credential values and callbacks. Clear
        # their children before dropping the cached references; this does not
        # require a page update, so it is also safe after a disconnect.
        entry_list = getattr(self, "_dashboard_entry_list", None)
        if entry_list is not None:
            entry_list.controls = []
        detail_host = getattr(self, "_dashboard_detail_host", None)
        if detail_host is not None:
            detail_host.content = None
        detail_switcher = getattr(self, "_detail_switcher", None)
        if detail_switcher is not None:
            detail_switcher.content = ft.Container()
            self._detail_switcher = None
        self._actions_host = None
        self._password_slot = None
        self._rows = {}
        self._row_cache = {}
        self._matches = []
        self._dashboard_entry_list = None
        self._dashboard_detail_host = None
        self._dashboard_result_count = None
        PACK.forget()
        self._clipboard_token += 1
        self._detached_closes[id(session)] = session
        self._detached_close_event.clear()
        if page_services_available:
            self.page.run_task(self._clear_clipboard_now)
        else:
            switcher = getattr(self, "switcher", None)
            if switcher is not None:
                switcher.content = ft.Container(expand=True)
        return session

    async def _finish_secure_close(self, session: VaultSession) -> None:
        close_id = id(session)
        if close_id in self._finishing_close_ids:
            return
        self._finishing_close_ids.add(close_id)
        try:
            notice = await asyncio.to_thread(session.secure_close)
            if notice and not self._closing:
                self._toast(notice, error=True)
        finally:
            self._finishing_close_ids.discard(close_id)
            self._detached_closes.pop(close_id, None)
            if not self._detached_closes:
                self._detached_close_event.set()

    async def _await_detached_closes(self) -> None:
        if self._detached_closes:
            await self._detached_close_event.wait()

    async def _clear_clipboard_now(self) -> None:
        if not self._clipboard_owned:
            return
        try:
            await self.clipboard.set("")
            self._clipboard_owned = False
        except Exception:
            pass

    async def _security_loop(self) -> None:
        while not self._closing:
            await asyncio.sleep(1)
            if self.session is None:
                continue
            minutes = int(self.preferences.get("auto_lock_minutes", 5))
            if time.monotonic() - self.last_activity >= minutes * 60:
                self.lock()

    async def _close_after_smoke_test(self) -> None:
        await asyncio.sleep(1.2)
        try:
            await self.page.window.close()
        except RuntimeError:
            # O cliente oculto pode encerrar a sessão antes da callback de teste.
            pass

    def _on_close(self, _event: Any = None) -> None:
        self._closing = True
        session = self._detach_session_for_lock(page_services_available=False)
        if session is not None:
            self._schedule_disconnected_close(session)

    def _on_disconnect(self, _event: Any = None) -> None:
        self._on_close()

    def _schedule_disconnected_close(self, session: VaultSession) -> None:
        """Close a detached vault after Flet has lost its page connection."""
        try:
            asyncio.create_task(self._finish_secure_close(session))
        except RuntimeError:
            # Defensive fallback for a client that invokes the callback after
            # its event loop has already stopped.
            try:
                session.secure_close()
            finally:
                self._detached_closes.pop(id(session), None)
                if not self._detached_closes:
                    self._detached_close_event.set()

    def _on_window_event(self, event: Any) -> None:
        event_type = getattr(event, "type", None)
        if event_type in (ft.WindowEventType.BLUR, ft.WindowEventType.MINIMIZE, ft.WindowEventType.HIDE):
            if self._password_revealed and self._current_screen == "dashboard":
                self._password_revealed = False
                self._refresh_detail()
        if event_type == ft.WindowEventType.CLOSE:
            self.page.run_task(self._close_window_async)

    async def _close_window_async(self) -> None:
        self._closing = True
        session = self._detach_session_for_lock()
        if session is not None:
            await self._finish_secure_close(session)
        await self._await_detached_closes()
        await self._clear_clipboard_now()
        await self.page.window.destroy()


def main(page: ft.Page) -> None:
    CofreLocalFletApp(page)


def run() -> None:
    view = ft.AppView.FLET_APP_HIDDEN if os.environ.get("COFRE_LOCAL_FLET_SMOKE") == "1" else ft.AppView.FLET_APP
    ft.run(main, view=view, assets_dir="assets")
