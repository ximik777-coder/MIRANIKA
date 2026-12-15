#!/usr/bin/env python3
"""Native dark-themed window shell for "Ночной горизонт" (zero frameless glitches)."""
import ctypes
import platform

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QHBoxLayout, QLabel, QMainWindow, QWidget

IS_WINDOWS = platform.system() == "Windows"
TITLE_H = 34


def _apply_windows_dark_titlebar(hwnd, color_bgr=0x001A1412):
    if not IS_WINDOWS:
        return
    try:
        dwm = ctypes.windll.dwmapi
        dark = ctypes.c_int(1)
        # DWMWA_USE_IMMERSIVE_DARK_MODE (20 for Win11/new Win10, 19 for older Win10)
        for attr in (20, 19):
            dwm.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(dark), ctypes.sizeof(dark))
        # DWMWA_CAPTION_COLOR = 35 (Win11: paints titlebar exact #12141a)
        cap = ctypes.c_int(color_bgr)
        dwm.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(cap), ctypes.sizeof(cap))
    except Exception:
        pass


class TitleBar(QWidget):
    """Sub-header bar (keeps horizon badge and any extra_widget from suno_app)."""

    def __init__(self, window, title="Ночной горизонт", extra_widget=None):
        super().__init__(window)
        self._win = window
        self.setFixedHeight(TITLE_H)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 2, 12, 2)
        lay.setSpacing(8)

        self.icon_lab = QLabel(" horizon ")
        self.icon_lab.setStyleSheet(
            "background:#E06D2B; color:#12141a; border-radius:8px;"
            "padding:2px 8px; font-weight:800; font-size:11px;"
        )
        self.title_lab = QLabel(title)
        self.title_lab.setStyleSheet("color:#848D9A; font-size:12px; font-weight:600;")

        lay.addWidget(self.icon_lab)
        lay.addWidget(self.title_lab)
        lay.addStretch(1)
        if extra_widget is not None:
            lay.addWidget(extra_widget)


class FramelessWindow(QMainWindow):
    """QMainWindow with native OS frame + dark DWM titlebar (100% stable)."""

    windowStateChanged = Signal()
    resizable = True

    def __init__(self, title="Ночной горизонт"):
        super().__init__()
        self.setWindowTitle(title)
        self.setWindowFlags(Qt.Window)
        self._title_bar = TitleBar(self, title)
        self._dwm_applied = False

    def install_title_bar(self, layout):
        layout.addWidget(self._title_bar)

    @property
    def title_bar(self):
        return self._title_bar

    def showEvent(self, ev):
        super().showEvent(ev)
        if IS_WINDOWS and not self._dwm_applied:
            self._dwm_applied = True
            _apply_windows_dark_titlebar(int(self.winId()))

    def changeEvent(self, ev):
        super().changeEvent(ev)
        if ev.type() == ev.Type.WindowStateChange:
            self.windowStateChanged.emit()

    def save_geometry_settings(self, settings, key):
        settings.setValue(f"{key}/geometry", self.saveGeometry())
        settings.setValue(f"{key}/maximized", self.isMaximized())

    def restore_geometry_settings(self, settings, key, default_size=(1280, 820)):
        geo = settings.value(f"{key}/geometry")
        if geo is None or not bool(self.restoreGeometry(geo)):
            self.resize(*default_size)
        screens = QGuiApplication.screens()
        if screens and not any(s.availableGeometry().intersects(self.frameGeometry()) for s in screens):
            avail = QGuiApplication.primaryScreen().availableGeometry()
            self.resize(min(self.width(), avail.width()), min(self.height(), avail.height()))
            self.move(avail.x() + 40, avail.y() + 40)
        if settings.value(f"{key}/maximized", False, type=bool):
            self.showMaximized()
