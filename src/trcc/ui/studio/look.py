"""studio's look: white, and four quiet colours from outdoors.

Every colour and style sheet of the window is here.  A style is set on the
widget it dresses, never on a parent (the project's rule for style sheets).
"""
from __future__ import annotations

import logging

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QLabel, QWidget

log = logging.getLogger(__name__)

WHITE = "#ffffff"
INK = "#1f2320"
MUTED = "#5b615c"
LINE = "#e3e6e2"
MIST = "#f7f8f6"            # the sidebar
PALE = "#eef2ee"            # a quiet button
SAGE = "#3f6b52"            # the accent
SAGE_PALE = "#dfeae3"
SAGE_INK = "#2c4d3a"

#: The Home cards, (background, words): sage, sky, sand, clay.
CARDS: tuple[tuple[str, str], ...] = (
    ("#e4ede7", "#2c4d3a"), ("#e2ebf1", "#2d4c60"),
    ("#f3eadb", "#644a22"), ("#f3e5de", "#6b3f2c"))

NAV = (f"QPushButton {{ text-align: left; padding: 0 14px; border: 2px solid transparent; "
       f"border-radius: 10px; color: {INK}; background: transparent; font-size: 15px; }}"
       f"QPushButton:hover {{ background: {PALE}; }}"
       f"QPushButton:focus {{ border-color: #a9c6b4; }}"
       f"QPushButton:checked {{ background: {SAGE_PALE}; color: {SAGE_INK}; "
       f"font-weight: 600; }}")
PILL = (f"QPushButton {{ padding: 0 18px; border: 2px solid transparent; "
        f"border-radius: 20px; color: {INK}; background: {PALE}; font-size: 14px; }}"
        f"QPushButton:hover {{ background: {SAGE_PALE}; }}"
        f"QPushButton:focus {{ border-color: #a9c6b4; }}"
        f"QPushButton:checked {{ background: {SAGE}; color: {WHITE}; }}")
BUTTON = (f"QPushButton {{ border: 2px solid transparent; border-radius: 12px; "
          f"color: {INK}; background: {PALE}; font-size: 15px; font-weight: 500; }}"
          f"QPushButton:hover {{ background: {SAGE_PALE}; }}"
          f"QPushButton:focus {{ border-color: #a9c6b4; }}"
          f"QPushButton:disabled {{ color: #9aa09b; }}")
LINK = (f"QPushButton {{ border: 0; color: {SAGE}; background: transparent; "
        f"font-size: 15px; font-weight: 600; }}"
        f"QPushButton:hover {{ color: {SAGE_INK}; }}"
        f"QPushButton:focus {{ text-decoration: underline; }}")
SLIDER = (f"QSlider::groove:horizontal {{ height: 6px; border-radius: 3px; "
          f"background: {LINE}; }}"
          f"QSlider::sub-page:horizontal {{ border-radius: 3px; background: {SAGE}; }}"
          f"QSlider::handle:horizontal {{ width: 22px; height: 22px; margin: -9px 0; "
          f"border-radius: 12px; background: {WHITE}; border: 1px solid #b9bfba; }}"
          f"QSlider::handle:horizontal:focus {{ border: 2px solid {SAGE}; }}")
SCROLL = (f"QScrollArea {{ border: 0; background: {WHITE}; }}"
          f"QScrollBar:vertical {{ width: 10px; background: {WHITE}; margin: 0; }}"
          f"QScrollBar::handle:vertical {{ min-height: 36px; border-radius: 5px; "
          f"background: #c9cec9; }}"
          f"QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}")
NOTICE = ("QLabel { color: #6b3f2c; background: #f3e5de; border-radius: 12px; "
          "padding: 12px 16px; font-size: 14px; }")
COMBO = (f"QComboBox {{ min-height: 36px; padding: 0 12px; border: 1px solid {LINE}; "
         f"border-radius: 10px; color: {INK}; background: {WHITE}; font-size: 14px; }}"
         f"QComboBox QAbstractItemView {{ color: {INK}; background: {WHITE}; "
         f"selection-color: {SAGE_INK}; selection-background-color: {SAGE_PALE}; }}")


def words(label: QLabel, size: int, color: str = INK, weight: int = 400) -> QLabel:
    """*label* in *size* px, *color* and *weight*."""
    log.debug("words: %r %dpx %s", label.text(), size, color)
    label.setStyleSheet(f"font-size: {size}px; color: {color}; font-weight: {weight}; "
                        "background: transparent;")
    return label


def ground(widget: QWidget, color: str) -> None:
    """*widget* filled with *color*, by its palette -- so a desktop's dark
    theme never shows through a white window."""
    log.debug("ground: %s %s", type(widget).__name__, color)
    palette = widget.palette()
    palette.setColor(QPalette.ColorRole.Window, QColor(color))
    palette.setColor(QPalette.ColorRole.WindowText, QColor(INK))
    widget.setPalette(palette)
    widget.setAutoFillBackground(True)
