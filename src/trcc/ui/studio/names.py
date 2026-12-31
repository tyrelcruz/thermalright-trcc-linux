"""Plain words for what the App reports -- no toolkit, so plain tests.

The catalog calls a background ``e050`` and a theme ``Theme2``; a person
reads "Nature 50" and "Theme 2".
"""
from __future__ import annotations

import logging
import re
from pathlib import Path

from ...core.models import HardwareMetrics
from ...core.results import LcdSnapshotResult

log = logging.getLogger(__name__)

#: Where "cool" ends and "warm" ends, in °C, for the hotter of CPU and GPU.
WARM_C, HOT_C = 75.0, 88.0


def background_name(theme_id: str, category: str) -> str:
    """``("e050", "Nature")`` -> ``"Nature 50"``."""
    digits = theme_id.lstrip("abcdefghijklmnopqrstuvwxyz")
    name = f"{category} {int(digits)}" if digits.isdigit() else theme_id
    log.debug("background_name: %s -> %s", theme_id, name)
    return name


def theme_name(name: str) -> str:
    """``"Theme2"`` -> ``"Theme 2"``; a name the user gave is left alone."""
    found = re.fullmatch(r"Theme(\d+)", name)
    log.debug("theme_name: %s", name)
    return f"Theme {found[1]}" if found else name


def showing(snapshot: LcdSnapshotResult, backgrounds: dict[str, str]) -> str:
    """What the panel shows, in words.  *backgrounds* is the catalog, id ->
    name; a chosen file outside it is the user's own."""
    log.debug("showing: source=%s file=%s theme=%s", snapshot.display_source,
              snapshot.background_file, snapshot.current_theme)
    match snapshot.display_source:
        case "screencast":
            return "Your desktop"
        case "media":
            return "Your video"
        case "module":
            return snapshot.module_title
    if snapshot.background_file:
        return backgrounds.get(Path(snapshot.background_file).stem, "Your background")
    return theme_name(Path(snapshot.current_theme).name) if snapshot.current_theme else ""


def trouble(message: str) -> str:
    """Why a click failed, in words that say what to do.  A failed download
    names a URL and an HTTP error; the log keeps those."""
    log.debug("trouble: %s", message)
    if message.startswith("Cloud download failed"):
        return "That look could not be downloaded. Check your internet connection and try again."
    return message


def headline(metrics: HardwareMetrics, unit: str) -> str:
    """How the PC is doing, from the hotter of its CPU and GPU.  A reading of
    0 is a sensor that is not there, never a cold chip."""
    hottest = max(metrics.cpu_temp, metrics.gpu_temp)
    celsius = (hottest - 32) * 5 / 9 if unit == "F" else hottest
    log.debug("headline: %.0f%s -> %.0fC", hottest, unit, celsius)
    if hottest <= 0:
        return "Your PC"
    if celsius < WARM_C:
        return "Your PC is running cool"
    return "Your PC is running warm" if celsius < HOT_C else "Your PC is running hot"
