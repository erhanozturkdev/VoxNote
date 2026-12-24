"""Whether the user asked the operating system for less motion."""

from __future__ import annotations

import sys

_SPI_GETCLIENTAREAANIMATION = 0x1042


def reduced_motion() -> bool:
    """``True`` when animations are switched off in Windows (Settings ›
    Accessibility › Visual effects). Other systems have no setting that can
    be read without extra dependencies."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes

        enabled = ctypes.c_int(1)
        known = ctypes.windll.user32.SystemParametersInfoW(
            _SPI_GETCLIENTAREAANIMATION, 0, ctypes.byref(enabled), 0
        )
        return bool(known) and not enabled.value
    except (AttributeError, OSError):  # an unreadable preference must never matter
        return False
