"""Liquid Glass material for the navigation layer.

Follows Apple's published rules for the material (WWDC25 sessions 219, 310
and 356): only controls that float above content are glass, glass never sits on
glass, colour is reserved for the main action, large controls are capsules, and
the material answers the pointer by flexing and lighting up.
"""
from __future__ import annotations

import asyncio
import sys
from functools import lru_cache
from typing import Any

import flet as ft

from .motion import MotionSystem
from .theme import AppPalette, mix

_GLOW = 150


@lru_cache(maxsize=1)
def transparency_enabled() -> bool:
    """Honour the Windows "Transparency effects" preference."""
    if sys.platform != "win32":
        return True
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as key:
            return bool(winreg.QueryValueEx(key, "EnableTransparency")[0])
    except OSError:
        return True


@lru_cache(maxsize=1)
def motion() -> MotionSystem:
    return MotionSystem.from_system()


def try_update(control: ft.Control) -> None:
    try:
        control.update()
    except (RuntimeError, AssertionError):
        pass  # The screen changed while a short animation was pending.


def _fill(palette: AppPalette, tint: str | None) -> list[str]:
    if tint:
        return [mix(tint, "#FFFFFF", .13), tint, mix(tint, "#000000", .07)]
    if not transparency_enabled():
        return [palette.glass_strong, palette.glass_strong]
    high, low = (.17, .07) if palette.dark else (.86, .58)
    return [ft.Colors.with_opacity(high, "#FFFFFF"), ft.Colors.with_opacity(low, "#FFFFFF")]


def _rim(palette: AppPalette, radius: float, *, tinted: bool) -> ft.Control:
    """Light caught by the edge: bright where it enters and leaves the glass."""
    strength = .55 if tinted else .34 if palette.dark else 1.0
    light = ft.Colors.with_opacity(strength, "#FFFFFF")
    low = ft.Colors.with_opacity(strength * .18, "#FFFFFF")
    return ft.TransparentPointer(
        ft.ShaderMask(
            content=ft.Container(border=ft.Border.all(1, "#FFFFFF"), border_radius=radius),
            shader=ft.LinearGradient(begin=ft.Alignment.TOP_LEFT, end=ft.Alignment.BOTTOM_RIGHT,
                                     colors=[light, low, low, light], stops=[0, .38, .66, 1]),
            blend_mode=ft.BlendMode.DST_IN, border_radius=radius,
        ),
        left=0, top=0, right=0, bottom=0,
    )


def _shadow(palette: AppPalette, tint: str | None) -> list[ft.BoxShadow]:
    if tint:
        return [ft.BoxShadow(blur_radius=18, spread_radius=-3, offset=ft.Offset(0, 6),
                             color=ft.Colors.with_opacity(.45 if palette.dark else .32, tint))]
    edge = ft.Colors.with_opacity(.45 if palette.dark else .10, "#000000" if palette.dark else palette.text)
    # Clear glass: an offset outer shadow would show through the surface.
    return [
        ft.BoxShadow(blur_radius=18, color=edge,
                     blur_style=ft.BlurStyle.OUTER),
        ft.BoxShadow(blur_radius=1.5, color=edge, blur_style=ft.BlurStyle.OUTER),
    ]


def glass_panel(content: ft.Control, palette: AppPalette, *, radius: float, **layout: Any) -> ft.Container:
    """A large, still piece of glass, such as the sidebar.

    Only a smooth wash of colour lies behind it, so a backdrop blur would cost
    a pass on every frame and change nothing.
    """
    if transparency_enabled():
        high, low = (.085, .045) if palette.dark else (.80, .62)
        fill = [ft.Colors.with_opacity(high, "#FFFFFF"), ft.Colors.with_opacity(low, "#FFFFFF")]
    else:
        fill = [palette.sidebar, palette.sidebar]
    return ft.Container(
        ft.Stack([content, _rim(palette, radius, tinted=False)], fit=ft.StackFit.EXPAND),
        gradient=ft.LinearGradient(begin=ft.Alignment.TOP_CENTER, end=ft.Alignment.BOTTOM_CENTER, colors=fill),
        border_radius=radius, shadow=_shadow(palette, None), **layout,
    )


def liquid(
    content: ft.Control, palette: AppPalette, *, tint: str | None = None, radius: float = 22,
    handle: Any = None,
) -> ft.Container:
    """An interactive piece of glass. Everything inside shares its surface."""
    system = motion()
    glow = ft.Container(
        width=_GLOW, height=_GLOW, left=-_GLOW, top=-_GLOW, opacity=0,
        animate_opacity=ft.Animation(system.standard_ms, ft.AnimationCurve.EASE_OUT),
        gradient=ft.RadialGradient(colors=[
            ft.Colors.with_opacity(.34 if tint or palette.dark else .95, "#FFFFFF"),
            ft.Colors.with_opacity(0, "#FFFFFF")]),
    )
    surface = ft.Container(
        ft.Stack([ft.TransparentPointer(ft.Stack([glow]), left=0, top=0, right=0, bottom=0),
                  content, _rim(palette, radius, tinted=bool(tint))]),
        gradient=ft.LinearGradient(begin=ft.Alignment.TOP_CENTER, end=ft.Alignment.BOTTOM_CENTER,
                                   colors=_fill(palette, tint)),
        border_radius=radius, clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
    )

    def follow(event: Any) -> None:
        glow.left = event.local_position.x - _GLOW / 2
        glow.top = event.local_position.y - _GLOW / 2
        glow.opacity = 1
        try_update(glow)

    def enter(_event: Any) -> None:
        body.scale = 1.025
        try_update(body)

    def leave(_event: Any) -> None:
        glow.opacity = 0
        body.scale = 1
        try_update(body)

    body = ft.Container(
        ft.GestureDetector(surface, hover_interval=33, on_hover=follow,
                           on_enter=enter if system.enabled else None, on_exit=leave),
        border_radius=radius, shadow=_shadow(palette, tint), scale=1,
        animate_scale=ft.Animation(260 if system.enabled else 0, ft.AnimationCurve.EASE_OUT_BACK),
        data=handle,
    )
    return body


def set_backdrop(body: ft.Container, content_behind: bool) -> None:
    """Blur what scrolls beneath the glass, and only while something does."""
    surface = body.content.content
    blur = ft.Blur(16, 16) if content_behind and transparency_enabled() else None
    if surface.blur != blur:
        surface.blur = blur
        try_update(surface)


async def flex(body: ft.Container) -> None:
    """The gel-like give of a press."""
    if not motion().enabled:
        return
    body.scale = 1.07
    try_update(body)
    await asyncio.sleep(.11)
    body.scale = 1
    try_update(body)


def dissolve(content: ft.Control, *, top: float = 0, bottom: float = 0) -> ft.ShaderMask:
    """Scroll edge effect: content fades out instead of meeting a divider."""
    solid, clear = "#FFFFFFFF", "#00FFFFFF"
    colors, stops = [], []
    if top:
        colors += [clear, clear, solid]
        stops += [0, top * .45, top]
    else:
        colors, stops = [solid], [0]
    colors += [solid, clear] if bottom else [solid]
    stops += [1 - bottom, 1] if bottom else [1]
    return ft.ShaderMask(
        content=content, blend_mode=ft.BlendMode.DST_IN, expand=True,
        shader=ft.LinearGradient(begin=ft.Alignment.TOP_CENTER, end=ft.Alignment.BOTTOM_CENTER,
                                 colors=colors, stops=stops),
    )
