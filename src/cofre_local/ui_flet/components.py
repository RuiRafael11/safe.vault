from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Any

import flet as ft

from cofre_local.logos import PACK

from .liquid import flex, liquid, motion as system_motion, try_update
from .motion import MotionSystem
from .theme import AppPalette, mix


Callback = Callable[[Any], None]


def brand_mark(size: float = 48) -> ft.Image:
    """Scalable Cofre Local identity, also used by the Windows executable."""
    return ft.Image(src="brand/cofre-ghost.png", width=size, height=size,
                    semantics_label="Cofre Local", fit=ft.BoxFit.CONTAIN,
                    cache_width=max(64, int(size * 3)))


class Ghost:
    """The brand mark with eyelids. It looks away while a password is typed.

    It only learns whether the field is empty, never what was typed.
    """

    # Eye geometry as fractions of the square artwork.
    _EYES = (0.402, 0.494)
    _TOP, _WIDTH, _HEIGHT = 0.350, 0.053, 0.071

    def __init__(self, size: float, motion: MotionSystem) -> None:
        self.motion = motion
        self.closed = False
        self._open_height = 0.0
        self._closed_height = size * self._HEIGHT * 0.76
        lid = ft.Animation(motion.quick_ms, ft.AnimationCurve.EASE_IN_OUT)
        self._lids = [
            ft.Container(left=size * x, top=size * self._TOP, width=size * self._WIDTH,
                         height=0, bgcolor="#262431", animate=lid)
            for x in self._EYES
        ]
        self.control = ft.Container(
            ft.Stack([brand_mark(size), *self._lids], width=size, height=size),
            offset=ft.Offset(0, 0), animate_offset=ft.Animation(60, ft.AnimationCurve.EASE_IN_OUT),
        )

    def _set(self, closed: bool) -> None:
        for lid in self._lids:
            lid.height = self._closed_height if closed else self._open_height
        try_update(self.control)

    def look_away(self, away: bool) -> None:
        if away != self.closed:
            self.closed = away
            self._set(away)

    async def blink(self) -> None:
        if not self.motion.enabled:
            return
        await asyncio.sleep(0.7)
        if not self.closed:
            self._set(True)
            await asyncio.sleep(0.16)
            self._set(self.closed)

    async def refuse(self) -> None:
        """Shake the head after a wrong password."""
        self.look_away(False)
        if not self.motion.enabled:
            return
        for x in (-0.07, 0.07, -0.045, 0.045, 0):
            self.control.offset = ft.Offset(x, 0)
            try_update(self.control)
            await asyncio.sleep(0.06)


def glass_shadow(palette: AppPalette, *, elevated: bool = False) -> ft.BoxShadow:
    return ft.BoxShadow(
        blur_radius=40 if elevated else 24,
        spread_radius=-12 if elevated else -10,
        color=palette.shadow,
        offset=ft.Offset(0, 16 if elevated else 8),
    )


def glass_card(
    content: ft.Control,
    palette: AppPalette,
    *,
    padding: int | ft.Padding = 20,
    radius: int = 20,
    strong: bool = False,
    elevated: bool = False,
    expand: bool | int | None = None,
    width: float | None = None,
    height: float | None = None,
    border_color: str | None = None,
    on_click: Callback | None = None,
    animate: ft.Animation | None = None,
) -> ft.Container:
    return ft.Container(
        content=content,
        padding=padding,
        bgcolor=palette.glass_strong if strong else palette.glass,
        border=ft.Border.all(1, border_color or palette.border),
        border_radius=radius,
        shadow=glass_shadow(palette, elevated=True) if elevated else None,
        clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
        expand=expand,
        width=width,
        height=height,
        on_click=on_click,
        animate=animate,
    )


def _states(default: Any, *, hovered: Any, pressed: Any, disabled: Any, focused: Any = None) -> dict:
    # The first matching state wins, so the most specific ones come first.
    return {
        ft.ControlState.DISABLED: disabled,
        ft.ControlState.PRESSED: pressed,
        ft.ControlState.HOVERED: hovered,
        ft.ControlState.FOCUSED: hovered if focused is None else focused,
        ft.ControlState.DEFAULT: default,
    }


def button_style(palette: AppPalette, kind: str, *, large: bool = False) -> ft.ButtonStyle:
    """States of a labelled button.

    clear: the label of a glass button, whose surface is drawn by liquid().
    tinted: a frequent action inside content. danger: leads to a loss.
    quiet: everything else, a plain fill that is legible on any surface.
    """
    none = ft.BorderSide(0, ft.Colors.TRANSPARENT)
    if kind in ("clear", "on_tint"):
        tone = "#FFFFFF" if kind == "on_tint" else palette.text
        ring = tone
        fill = _states(ft.Colors.TRANSPARENT, hovered=ft.Colors.TRANSPARENT,
                       pressed=ft.Colors.with_opacity(.16, "#000000" if kind == "on_tint" else tone),
                       disabled=ft.Colors.TRANSPARENT)
        text = _states(tone, hovered=tone, pressed=tone, disabled=ft.Colors.with_opacity(.60, tone))
    else:
        tone = {"danger": palette.danger, "tinted": palette.accent}.get(kind, palette.text)
        ring = palette.accent
        rest = .15 if kind != "quiet" else .10 if palette.dark else .07
        fill = _states(ft.Colors.with_opacity(rest, tone),
                       hovered=ft.Colors.with_opacity(rest + .07, tone),
                       pressed=ft.Colors.with_opacity(rest + .14, tone),
                       disabled=ft.Colors.with_opacity(.04, tone))
        text = _states(tone, hovered=tone, pressed=tone, disabled=ft.Colors.with_opacity(.40, tone))
    return ft.ButtonStyle(
        color=text, icon_color=text, bgcolor=fill, overlay_color=ft.Colors.TRANSPARENT,
        elevation=0, shadow_color=ft.Colors.TRANSPARENT, shape=ft.StadiumBorder(),
        side=_states(none, hovered=none, pressed=none, disabled=none, focused=ft.BorderSide(2, ring)),
        padding=ft.Padding.symmetric(horizontal=22 if large else 16, vertical=6),
        icon_size=19 if large else 17, animation_duration=system_motion().quick_ms,
        text_style=ft.TextStyle(size=15 if large else 14, weight=ft.FontWeight.W_600, font_family="Inter"),
    )


def pill_button(
    label: str,
    palette: AppPalette,
    on_click: Callback | None,
    *,
    icon: ft.IconData | None = None,
    primary: bool = False,
    danger: bool = False,
    tinted: bool = False,
    floating: bool = False,
    width: float | None = None,
    disabled: bool = False,
    large: bool = False,
) -> ft.Button | ft.Container:
    """A capsule. Primary and floating ones are glass, the rest plain fills."""
    glass = primary or floating
    kind = ("on_tint" if primary else "clear") if glass else "danger" if danger else "tinted" if tinted else "quiet"
    height = 48 if large else 38
    button = ft.Button(content=label, icon=icon, disabled=disabled, height=height, width=width,
                       on_click=on_click, style=button_style(palette, kind, large=large))
    if not glass:
        return button
    tint = None if not primary else "#C4314B" if danger else palette.action
    body = liquid(button, palette, tint=tint, radius=height / 2, handle=button)
    _flex_on_click(button, body, on_click)
    return body


def _flex_on_click(button: ft.Button | ft.IconButton, body: ft.Container, on_click: Callback | None) -> None:
    async def press(event: Any) -> None:
        # The action never waits for the animation.
        spring = asyncio.create_task(flex(body))
        if on_click is not None:
            result = on_click(event)
            if asyncio.iscoroutine(result):
                await result
        await spring

    button.on_click = press


def label_button(control: ft.Control) -> ft.Button:
    """The focusable button inside a glass one, or the button itself."""
    return control if isinstance(control, ft.Button) else control.data


def set_busy(control: ft.Control, label: str, busy: bool) -> None:
    button = label_button(control)
    button.content, button.disabled = label, busy
    try_update(control)


def glass_icon_button(
    icon: ft.IconData,
    palette: AppPalette,
    on_click: Callback | None,
    *,
    tooltip: str,
    selected: bool = False,
    primary: bool = False,
    size: float = 38,
) -> ft.IconButton | ft.Container:
    """A round icon button. Plain, so it can sit on glass or in content."""
    none = ft.BorderSide(0, ft.Colors.TRANSPARENT)
    if primary:
        style = button_style(palette, "on_tint")
        style.padding, style.icon_size, style.shape = 0, 23, ft.CircleBorder()
    else:
        tone = palette.warning if selected else palette.text
        style = ft.ButtonStyle(
            icon_color=_states(palette.warning if selected else palette.muted, hovered=tone, pressed=tone,
                               disabled=ft.Colors.with_opacity(.38, palette.muted)),
            bgcolor=_states(ft.Colors.TRANSPARENT, hovered=ft.Colors.with_opacity(.11, tone),
                            pressed=ft.Colors.with_opacity(.20, tone), disabled=ft.Colors.TRANSPARENT),
            overlay_color=ft.Colors.TRANSPARENT,
            side=_states(none, hovered=none, pressed=none, disabled=none,
                         focused=ft.BorderSide(2, palette.accent)),
            shape=ft.CircleBorder(), padding=0, icon_size=19,
            animation_duration=system_motion().quick_ms,
        )
    button = ft.IconButton(icon=icon, tooltip=tooltip, on_click=on_click, width=size, height=size, style=style)
    if not primary:
        return button
    body = liquid(button, palette, tint=palette.action, radius=size / 2, handle=button)
    _flex_on_click(button, body, on_click)
    return body


def toolbar_group(controls: list[ft.Control], palette: AppPalette) -> ft.Container:
    """Related actions on one shared piece of glass, floating over content."""
    return liquid(ft.Container(ft.Row(controls, spacing=2, tight=True), padding=3),
                  palette, radius=22)


def glass_text_field(
    palette: AppPalette,
    *,
    label: str | None = None,
    hint: str | None = None,
    value: str = "",
    password: bool = False,
    multiline: bool = False,
    prefix_icon: ft.IconData | None = None,
    suffix_icon: ft.IconData | None = None,
    on_change: Callback | None = None,
    on_submit: Callback | None = None,
    autofocus: bool = False,
    expand: bool | int | None = None,
) -> ft.TextField:
    return ft.TextField(
        value=value,
        label=label,
        hint_text=hint,
        password=password,
        autocorrect=False,
        enable_suggestions=False,
        enable_ime_personalized_learning=False,
        can_reveal_password=password,
        multiline=multiline,
        min_lines=3 if multiline else None,
        max_lines=5 if multiline else 1,
        prefix_icon=prefix_icon,
        suffix_icon=suffix_icon,
        on_change=on_change,
        on_submit=on_submit,
        autofocus=autofocus,
        expand=expand,
        text_size=14,
        text_style=ft.TextStyle(font_family="Inter", color=palette.text),
        label_style=ft.TextStyle(font_family="Inter", color=palette.muted, size=13),
        hint_style=ft.TextStyle(font_family="Inter", color=palette.muted, size=14),
        filled=True,
        fill_color=palette.glass,
        border=ft.InputBorder.OUTLINE,
        border_radius=11,
        border_width=1,
        border_color=ft.Colors.with_opacity(0.22 if palette.dark else 0.24, palette.muted),
        focused_border_color=palette.accent,
        focused_border_width=1.4,
        cursor_color=palette.accent,
        selection_color=palette.accent_soft,
        content_padding=ft.Padding.symmetric(horizontal=18, vertical=15),
    )


def security_badge(palette: AppPalette) -> ft.Container:
    return ft.Container(
        content=ft.Row(
            [
                ft.Icon(ft.Icons.GPP_GOOD_ROUNDED, color=palette.success, size=17),
                ft.Text(
                    "Cofre protegido",
                    color=palette.success,
                    size=13,
                    weight=ft.FontWeight.W_500,
                    font_family="Inter",
                ),
            ],
            spacing=8,
            tight=True,
        ),
        padding=ft.Padding.symmetric(horizontal=14, vertical=10),
        bgcolor=ft.Colors.with_opacity(0.10, palette.success),
        border=ft.Border.all(1, ft.Colors.with_opacity(0.18, palette.success)),
        border_radius=24,
    )


def choice_menu(
    palette: AppPalette, label: str, selected: str, choices: tuple[str, ...],
    on_select: Callable[[str], None], *, icon: ft.IconData | None = None,
) -> ft.PopupMenuButton:
    return ft.PopupMenuButton(
        tooltip=f"{label} ({selected})",
        icon=icon, icon_color=palette.muted, icon_size=20,
        content=None if icon else ft.Container(
            ft.Row([
                ft.Text("Todas as contas" if selected == "Todas" else selected, size=13, weight=ft.FontWeight.W_600, color=palette.text),
                ft.Icon(ft.Icons.KEYBOARD_ARROW_DOWN, size=18, color=palette.muted),
            ], spacing=4, tight=True), padding=8,
        ),
        items=[
            ft.PopupMenuItem(content=choice, checked=choice == selected,
                             on_click=lambda _e, value=choice: on_select(value))
            for choice in choices
        ],
        bgcolor=palette.glass_strong, shape=ft.RoundedRectangleBorder(radius=16),
        style=ft.ButtonStyle(shape=ft.StadiumBorder()) if icon else None,
    )


_CATEGORIES = {
    "Finanças": (ft.Icons.ACCOUNT_BALANCE_ROUNDED, "#3867CD"),
    "Trabalho": (ft.Icons.WORK_ROUNDED, "#7857B1"),
    "Compras": (ft.Icons.SHOPPING_BAG_ROUNDED, "#B0532B"),
    "Pessoal": (ft.Icons.PERSON_ROUNDED, "#237C80"),
    "Redes sociais": (ft.Icons.FORUM_ROUNDED, "#B34672"),
    "Outros": (ft.Icons.KEY_ROUNDED, "#5461B4"),
}


def service_name(entry: dict[str, Any]) -> str | None:
    logo = PACK.find(entry)
    return logo.slug if logo else None


def _category(entry: dict[str, Any]) -> tuple[ft.IconData, str]:
    return _CATEGORIES.get(entry.get("category"), _CATEGORIES["Outros"])


def account_colour(entry: dict[str, Any]) -> str:
    logo = PACK.find(entry)
    return logo.colour if logo else _category(entry)[1]


def _is_light(colour: str) -> bool:
    red, green, blue = (int(colour[i:i + 2], 16) for i in (1, 3, 5))
    return .299 * red + .587 * green + .114 * blue > 168


def account_mark(entry: dict[str, Any], size: int = 38) -> ft.Container:
    """The service's logo when the pack has it, otherwise the category."""
    logo = PACK.find(entry)
    data = PACK.image(logo.slug) if logo else None
    if data is None:
        icon, colour = _category(entry)
        glyph: ft.Control = ft.Icon(icon, color="#FFFFFF", size=size * .57)
    else:
        colour = logo.colour if logo.mask else "#FFFFFF"
        glyph = ft.Image(
            src=data, width=size * .58, height=size * .58, fit=ft.BoxFit.CONTAIN, exclude_from_semantics=True,
            color=("#14151C" if _is_light(colour) else "#FFFFFF") if logo.mask else None,
            color_blend_mode=ft.BlendMode.SRC_IN if logo.mask else None,
            filter_quality=ft.FilterQuality.MEDIUM, gapless_playback=True,
        )
    return ft.Container(
        glyph, width=size, height=size, alignment=ft.Alignment.CENTER, border_radius=size * .275,
        gradient=ft.LinearGradient(begin=ft.Alignment.TOP_LEFT, end=ft.Alignment.BOTTOM_RIGHT,
                                   colors=[mix(colour, "#FFFFFF", .2), mix(colour, "#000000", .05)]),
        border=ft.Border.all(1, "#24FFFFFF" if colour != "#FFFFFF" else "#1F000000"),
    )


def credential_row(
    entry: dict[str, Any],
    palette: AppPalette,
    motion: MotionSystem,
    *,
    selected: bool,
    on_click: Callback,
) -> ft.Container:
    title = str(entry.get("title", "Sem nome"))
    # Padding sits inside: an animated container with ink would apply it twice.
    return ft.Container(
        content=ft.Container(ft.Row([
            account_mark(entry),
            ft.Column([
                ft.Text(title, size=14, weight=ft.FontWeight.W_600, color=palette.text,
                        max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                ft.Text(str(entry.get("username", "")) or "Sem utilizador", size=13,
                        color=palette.muted, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
            ], spacing=3, expand=True),
            *([ft.Icon(ft.Icons.STAR_ROUNDED, color=palette.warning, size=17)]
              if entry.get("favorite") else []),
        ], spacing=12), padding=ft.Padding.symmetric(horizontal=12, vertical=10)),
        border_radius=12,
        bgcolor=palette.selection if selected else ft.Colors.TRANSPARENT,
        on_click=on_click, animate=motion.quick(), ink=True,
    )


def confirming_copy(
    palette: AppPalette, on_copy: Callback, *, tooltip: str, labelled: bool = False,
) -> ft.IconButton | ft.Button:
    """Copy button that turns into a check where the person is looking."""

    if labelled:
        # Fixed width, so the confirmation does not move its neighbours.
        button = pill_button("Copiar", palette, None, icon=ft.Icons.CONTENT_COPY_ROUNDED, width=116, tinted=True)
        button.tooltip = tooltip
        button.style.padding = 8
    else:
        button = glass_icon_button(ft.Icons.CONTENT_COPY_ROUNDED, palette, None, tooltip=tooltip)
    resting = button.style.icon_color

    async def copy(event: Any) -> None:
        on_copy(event)
        button.icon = ft.Icons.CHECK_ROUNDED
        button.style.icon_color = palette.success
        if labelled:
            button.content = "Copiado"
        try_update(button)
        await asyncio.sleep(1.4)
        button.icon = ft.Icons.CONTENT_COPY_ROUNDED
        button.style.icon_color = resting
        if labelled:
            button.content = "Copiar"
        try_update(button)

    button.on_click = copy
    return button


def detail_value(
    label: str,
    value: str,
    palette: AppPalette,
    *,
    secret: bool = False,
    on_copy: Callback | None = None,
    on_open: Callback | None = None,
    on_reveal: Callback | None = None,
    revealed: bool = False,
) -> ft.Row:
    """One line of a credential: label over value, actions on the right."""

    masked = secret and not revealed and bool(value)
    shown = "•" * 10 if masked else value or "—"
    actions: list[ft.Control] = []
    if secret and on_reveal:
        actions.append(glass_icon_button(
            ft.Icons.VISIBILITY_OFF_ROUNDED if revealed else ft.Icons.VISIBILITY_ROUNDED,
            palette, on_reveal,
            tooltip="Ocultar palavra-passe" if revealed else "Mostrar palavra-passe"))
    if on_open:
        actions.append(glass_icon_button(ft.Icons.OPEN_IN_NEW_ROUNDED, palette, on_open, tooltip="Abrir website"))
    if on_copy:
        actions.append(confirming_copy(palette, on_copy, tooltip=f"Copiar {label.lower()}", labelled=secret))
    return ft.Row(
        [
            ft.Column([
                ft.Text(label, size=12, color=palette.muted),
                ft.Text(
                    shown, size=15,
                    color=palette.accent if on_open else palette.text,
                    font_family="Consolas" if secret and revealed else "Inter",
                    selectable=not secret,
                    max_lines=1 if masked else None,
                    overflow=ft.TextOverflow.ELLIPSIS if masked else None,
                ),
            ], spacing=4, expand=True),
            *actions,
        ],
        spacing=2,
    )


def detail_group(rows: list[ft.Control], palette: AppPalette) -> ft.Container:
    """Related values on a single surface, separated by hairlines."""

    children: list[ft.Control] = []
    for index, row in enumerate(rows):
        if index:
            children.append(ft.Divider(height=1, thickness=1, color=palette.border))
        children.append(ft.Container(row, padding=ft.Padding.only(left=18, right=10, top=12, bottom=12)))
    return ft.Container(
        ft.Column(children, spacing=0), border_radius=18,
        bgcolor=palette.glass_strong if palette.dark else palette.glass,
        border=ft.Border.all(1, palette.border),
    )


def empty_detail(palette: AppPalette, *, empty: bool = False) -> ft.Container:
    return ft.Container(
        ft.Column([
            brand_mark(68),
            ft.Text("O seu cofre está vazio" if empty else "Selecione uma conta",
                    size=21, weight=ft.FontWeight.W_600, color=palette.text),
            ft.Text("Use o botão + para guardar a primeira credencial." if empty else
                    "Escolha uma credencial na lista para ver os detalhes.",
                    color=palette.muted, size=14, text_align=ft.TextAlign.CENTER),
        ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=12, tight=True),
        alignment=ft.Alignment.CENTER, expand=True,
    )
