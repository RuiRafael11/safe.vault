from __future__ import annotations

from dataclasses import dataclass

import flet as ft


@dataclass(frozen=True)
class AppPalette:
    """Tokens visuais de um tema do Cofre Local."""

    key: str
    name: str
    dark: bool
    background: str
    background_secondary: str
    atmospheric: str
    glass: str
    glass_strong: str
    sidebar: str
    text: str
    muted: str
    accent: str
    accent_soft: str
    success: str
    warning: str
    danger: str
    border: str
    shadow: str

    @property
    def selection(self) -> str:
        """Translucent, so a selected row stays part of the sidebar's glass."""
        return ft.Colors.with_opacity(.22 if self.dark else .15, self.accent)

    @property
    def action(self) -> str:
        return "#565CD5" if self.dark else self.accent


PALETTES: dict[str, AppPalette] = {
    "pearl": AppPalette(
        key="pearl",
        name="Pearl",
        dark=False,
        background="#F4F5FA",
        background_secondary="#E5EAFF",
        atmospheric="#F4F1FE",
        glass="#FEFEFF",
        glass_strong="#F6F7FC",
        sidebar="#EFF1FA",
        text="#1F2134",
        muted="#5B6078",
        accent="#454FBD",
        accent_soft="#DCE2FF",
        success="#14704C",
        warning="#9A5D00",
        danger="#B72C43",
        border="#DDE0ED",
        shadow=ft.Colors.with_opacity(0.14, "#30344A"),
    ),
    "midnight": AppPalette(
        key="midnight",
        name="Midnight",
        dark=True,
        background="#16171E",
        background_secondary="#242740",
        atmospheric="#1B1B2A",
        glass="#191A21",
        glass_strong="#252631",
        sidebar="#20212B",
        text="#F8F8FF",
        muted="#B3B5CA",
        accent="#B5BEFF",
        accent_soft="#393F68",
        success="#7FDEBB",
        warning="#F5BD57",
        danger="#FFA5B5",
        border="#363846",
        shadow=ft.Colors.with_opacity(0.38, "#000000"),
    ),
    "aurora": AppPalette(
        key="aurora",
        name="Aurora",
        dark=False,
        background="#EDF6F4",
        background_secondary="#DBEFEB",
        atmospheric="#E9E8FC",
        glass="#FCFFFE",
        glass_strong="#F1F8F7",
        sidebar="#E6F1F1",
        text="#182D35",
        muted="#48636A",
        accent="#17666C",
        accent_soft="#CBE9E7",
        success="#106B4C",
        warning="#945800",
        danger="#B02B42",
        border="#D0E3E4",
        shadow=ft.Colors.with_opacity(0.14, "#35566A"),
    ),
    "graphite": AppPalette(
        key="graphite",
        name="Graphite",
        dark=True,
        background="#15151A",
        background_secondary="#212126",
        atmospheric="#18181D",
        glass="#1C1C20",
        glass_strong="#28282F",
        sidebar="#222228",
        text="#F9F9FB",
        muted="#BBBBC7",
        accent="#C3C7FA",
        accent_soft="#3C3D54",
        success="#8BD5AE",
        warning="#E9B44E",
        danger="#FFADBA",
        border="#393940",
        shadow=ft.Colors.with_opacity(0.42, "#000000"),
    ),
}

DEFAULT_THEME = "midnight"


def mix(colour: str, other: str, amount: float) -> str:
    """Opaque blend of two #RRGGBB colours."""
    pairs = ((int(colour[i:i + 2], 16), int(other[i:i + 2], 16)) for i in (1, 3, 5))
    return "#" + "".join(f"{round(a + (b - a) * amount):02X}" for a, b in pairs)


def get_palette(key: str | None) -> AppPalette:
    return PALETTES.get((key or "").lower(), PALETTES[DEFAULT_THEME])


def page_theme(palette: AppPalette) -> ft.Theme:
    """Shared controls, focus and local typography."""

    return ft.Theme(
        color_scheme_seed=palette.accent,
        font_family="Inter",
        use_material3=True,
        scaffold_bgcolor=palette.background,
        canvas_color=palette.background,
        card_bgcolor=palette.glass,
        divider_color=palette.border,
        splash_color=ft.Colors.with_opacity(0.06, palette.accent),
        hover_color=ft.Colors.with_opacity(0.07, palette.accent),
        focus_color=ft.Colors.with_opacity(0.10, palette.accent),
        disabled_color=ft.Colors.with_opacity(0.35, palette.muted),
    )


def background_gradient(palette: AppPalette) -> ft.LinearGradient:
    return ft.LinearGradient(
        begin=ft.Alignment.TOP_LEFT,
        end=ft.Alignment.BOTTOM_RIGHT,
        colors=[palette.background_secondary, palette.background, palette.atmospheric],
        stops=[0.0, 0.55, 1.0],
    )
