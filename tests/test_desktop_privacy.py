import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import flet as ft

from cofre_local.ui_flet.app import CofreLocalFletApp
from cofre_local.ui_flet.components import detail_value, glass_text_field
from cofre_local.ui_flet.theme import get_palette


class DesktopPrivacyTests(unittest.TestCase):
    def setUp(self):
        self.app = CofreLocalFletApp.__new__(CofreLocalFletApp)
        self.app.palette = get_palette("midnight")

    def test_mask_is_constant_and_never_includes_password(self):
        for value in ["x", "test-only" * 10]:
            field = detail_value("Senha", value, self.app.palette, secret=True)
            label = field.controls[0].controls[1]
            self.assertEqual(label.value, "•" * 10)
            self.assertFalse(label.selectable)

    def test_sensitive_inputs_opt_out_of_learning(self):
        field = glass_text_field(self.app.palette, password=True)
        self.assertTrue(field.password)
        self.assertFalse(field.autocorrect)
        self.assertFalse(field.enable_suggestions)
        self.assertFalse(field.enable_ime_personalized_learning)

    def test_cancel_drops_sensitive_input(self):
        field = glass_text_field(self.app.palette, password=True, value="sample")
        self.app._sensitive_fields = [field]
        self.app._clear_sensitive_fields()
        self.assertEqual(field.value, "")
        self.assertFalse(self.app._sensitive_fields)

    def test_focus_loss_remasks_dashboard(self):
        self.app._current_screen = "dashboard"
        self.app._refresh_detail = Mock()
        for event in (ft.WindowEventType.BLUR, ft.WindowEventType.MINIMIZE, ft.WindowEventType.HIDE):
            self.app._password_revealed = True
            self.app._on_window_event(SimpleNamespace(type=event))
            self.assertFalse(self.app._password_revealed)
        self.assertEqual(self.app._refresh_detail.call_count, 3)

    def test_closing_without_copy_leaves_clipboard_alone(self):
        self.app.clipboard = SimpleNamespace(set=AsyncMock())
        self.app._clipboard_owned = False
        asyncio.run(self.app._clear_clipboard_now())
        self.app.clipboard.set.assert_not_awaited()

    def test_password_dialogs_open(self):
        shown = []
        self.app.page = SimpleNamespace(show_dialog=shown.append)
        self.app.session = object()
        self.app._sensitive_fields = []
        self.app._change_master_dialog()
        self.app._show_password_generator(glass_text_field(self.app.palette))
        self.assertEqual(len(shown), 2)
        self.assertTrue(all(isinstance(dialog, ft.AlertDialog) for dialog in shown))
