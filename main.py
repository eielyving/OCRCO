import sys
import os
import subprocess
import threading
import queue
from contextlib import contextmanager
from concurrent.futures import ThreadPoolExecutor
import requests
import json
import re
import gc 
import winreg 
import ctypes
import socket
import urllib.parse
from ctypes import wintypes
import math
from datetime import datetime
import traceback
from collections import OrderedDict
import numpy as np
import cv2
from requests.adapters import HTTPAdapter
from PyQt6.QtWidgets import (QApplication, QWidget, QHBoxLayout, QVBoxLayout, QLabel, 
                             QTextEdit, QPushButton, QMessageBox, QSystemTrayIcon, QMenu, 
                             QStyle, QSizePolicy, QFrame, QLineEdit, QFileDialog, QButtonGroup,
                             QSplitter, QGraphicsDropShadowEffect)
from PyQt6.QtCore import Qt, QRect, QRectF, QPoint, QPointF, pyqtSignal, QObject, QSize, QTimer, QAbstractNativeEventFilter, QSettings
from PyQt6.QtGui import (QPainter, QColor, QPen, QGuiApplication, QIcon, QAction, QFont, 
                        QPixmap, QFontMetrics, QImage, QPolygonF, QBrush, QCursor, QPainterPath,
                        QTextDocument, QTextOption)
from wechat_ocr.ocr_manager import OcrManager

# --- 全局异常日志记录，确保任何崩溃均输出至 crash.log ---
def global_exception_logger(exctype, value, tb):
    err = "".join(traceback.format_exception(exctype, value, tb))
    print(f"[FATAL EXCEPTION] {err}", file=sys.stderr)
    try:
        log_dir = os.path.dirname(sys.executable) if getattr(sys, 'frozen', False) else os.path.dirname(os.path.abspath(__file__))
        log_file = os.path.join(log_dir, "crash.log")
        with open(log_file, "a", encoding="utf-8") as f:
            f.write(f"\n[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] CRASH:\n{err}\n")
    except Exception:
        pass
    sys.__excepthook__(exctype, value, tb)

sys.excepthook = global_exception_logger

# --- Windows API 设置 ---
user32 = ctypes.windll.user32
# 定义参数类型，防止64位系统下的指针截断问题
user32.RegisterHotKey.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_uint, ctypes.c_uint]
user32.RegisterHotKey.restype = ctypes.c_bool
user32.SetForegroundWindow.argtypes = [ctypes.c_void_p]
user32.SetForegroundWindow.restype = ctypes.c_bool

MOD_ALT = 0x0001
VK_A = 0x41
WM_HOTKEY = 0x0312
HOTKEY_ID = 1

# --- 用户配置区 ---
OPENAI_API_KEY = "" 
OPENAI_MODEL = "gpt-3.5-turbo"
APP_NAME = "OCRCO"

# --- 工作目录与环境设置 ---
if getattr(sys, 'frozen', False):
    APP_ROOT = os.path.dirname(sys.executable)
else:
    APP_ROOT = os.path.dirname(os.path.abspath(__file__))
os.chdir(APP_ROOT)

os.environ["QT_ENABLE_HIGHDPI_SCALING"] = "0"
QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)

def resource_path(relative_path):
    try:
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.abspath(".")
    return os.path.join(base_path, relative_path)

# --- 智能路径查找函数 ---
def get_ocr_engine_path():
    if not getattr(sys, 'frozen', False):
        return os.path.join(os.path.dirname(os.path.abspath(__file__)), "ocr_engine")
    
    base_dir = os.path.dirname(sys.executable)
    path_a = os.path.join(base_dir, "ocr_engine")
    if os.path.exists(path_a): return path_a
    path_b = os.path.join(base_dir, "_internal", "ocr_engine")
    if os.path.exists(path_b): return path_b
    return path_a

APP_PATH = os.path.dirname(sys.executable) if getattr(sys, 'frozen', False) else os.path.dirname(os.path.abspath(__file__))
ICON_PATH = resource_path("icon-48.png")
MY_OCR_FOLDER = get_ocr_engine_path() 
WECHAT_OCR_EXE = os.path.join(MY_OCR_FOLDER, "WeChatOCR.exe")
WECHAT_LIB_DIR = MY_OCR_FOLDER

UI_THEMES = {
    "light": {
        "win_bg": "#F4F5F7",
        "surface": "#FFFFFF",
        "surface_subtle": "#F7F8FA",
        "canvas_bg": "#E7EAEF",
        "text_primary": "#181A1F",
        "text_secondary": "#525965",
        "text_muted": "#676F7D",
        "border_subtle": "#E2E5EC",
        "border_strong": "#CCD2DC",
        "accent": "#007AFF",
        "accent_hover": "#0066D6",
        "accent_active": "#0055B3",
        "accent_tint": "rgba(0, 122, 255, 0.12)",
        "accent_shadow": QColor(0, 122, 255, 72),
        "control_bg": "#ECEEF2",
        "control_hover": "#E3E6EC",
        "pill_active": "#FFFFFF",
        "success": "#15803D",
        "table_header_bg": "#F5F7FA",
        "scrollbar_thumb": "rgba(24, 26, 31, 0.20)",
        "scrollbar_hover": "rgba(24, 26, 31, 0.35)",
    },
    "dark": {
        "win_bg": "#16181D",
        "surface": "#1E2128",
        "surface_subtle": "#1A1D23",
        "canvas_bg": "#111318",
        "text_primary": "#ECEFF4",
        "text_secondary": "#A6AEBC",
        "text_muted": "#848D9C",
        "border_subtle": "#2A2F3A",
        "border_strong": "#39404E",
        "accent": "#0A84FF",
        "accent_hover": "#2997FF",
        "accent_active": "#0071E3",
        "accent_tint": "rgba(10, 132, 255, 0.20)",
        "accent_shadow": QColor(10, 132, 255, 85),
        "control_bg": "#14171D",
        "control_hover": "#262B35",
        "pill_active": "#272B35",
        "success": "#22C55E",
        "table_header_bg": "#252932",
        "scrollbar_thumb": "rgba(236, 239, 244, 0.20)",
        "scrollbar_hover": "rgba(236, 239, 244, 0.35)",
    },
}


def make_vector_icon(name: str, color_hex: str, size: int = 16) -> QIcon:
    """绘制高清抗锯齿矢量线性图标，无外部依赖且兼容高 DPI 与 PyInstaller。"""
    size = max(8, min(int(size), 256))
    screen = QGuiApplication.primaryScreen()
    dpr = max(2.0, float(screen.devicePixelRatio())) if screen else 2.0
    px_size = int(round(size * dpr))
    pm = QPixmap(px_size, px_size)
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.GlobalColor.transparent)

    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(QColor(color_hex), 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)

    s = float(size)
    k = s / 16.0

    def pt(x, y):
        return QPointF(x * k, y * k)

    if name == "smart_layout":
        p.drawLine(pt(2.5, 4), pt(13.5, 4))
        p.drawLine(pt(2.5, 7.5), pt(11, 7.5))
        p.drawLine(pt(2.5, 11), pt(13.5, 11))
        p.drawLine(pt(2.5, 14), pt(9, 14))
    elif name == "raw_layout":
        p.drawLine(pt(2.5, 4), pt(9.5, 4))
        p.drawLine(pt(2.5, 7.5), pt(12.5, 7.5))
        p.drawLine(pt(2.5, 11), pt(8.5, 11))
        p.drawLine(pt(2.5, 14), pt(11.5, 14))
    elif name == "swap_lang":
        p.drawLine(pt(3, 5.5), pt(13, 5.5))
        p.drawLine(pt(10.5, 3), pt(13, 5.5))
        p.drawLine(pt(10.5, 8), pt(13, 5.5))
        p.drawLine(pt(13, 10.5), pt(3, 10.5))
        p.drawLine(pt(5.5, 8), pt(3, 10.5))
        p.drawLine(pt(5.5, 13), pt(3, 10.5))
    elif name == "sun":
        p.drawEllipse(pt(8, 8), 3.0 * k, 3.0 * k)
        for dx, dy in [(0, -1), (0, 1), (-1, 0), (1, 0), (-0.7, -0.7), (0.7, -0.7), (-0.7, 0.7), (0.7, 0.7)]:
            p.drawLine(pt(8 + dx * 4.5, 8 + dy * 4.5), pt(8 + dx * 5.8, 8 + dy * 5.8))
    elif name == "moon":
        path = QPainterPath()
        path.moveTo(pt(11.8, 10.2))
        path.arcTo(QRectF(3.2 * k, 2.8 * k, 9.6 * k, 9.6 * k), -30, -250)
        path.arcTo(QRectF(6.0 * k, 2.2 * k, 7.4 * k, 7.4 * k), 115, 145)
        p.drawPath(path)
    elif name == "copy_text":
        p.drawRoundedRect(QRectF(5.5 * k, 5.5 * k, 8.0 * k, 8.5 * k), 1.3 * k, 1.3 * k)
        path = QPainterPath()
        path.moveTo(pt(10.5, 5.5))
        path.lineTo(pt(10.5, 3.8))
        path.quadTo(pt(10.5, 2.5), pt(9.2, 2.5))
        path.lineTo(pt(3.8, 2.5))
        path.quadTo(pt(2.5, 2.5), pt(2.5, 3.8))
        path.lineTo(pt(2.5, 10.2))
        path.quadTo(pt(2.5, 11.5), pt(3.8, 11.5))
        path.lineTo(pt(5.5, 11.5))
        p.drawPath(path)
    elif name == "check":
        p.drawLine(pt(3.2, 8.4), pt(6.5, 11.7))
        p.drawLine(pt(6.5, 11.7), pt(12.8, 4.5))
    elif name == "image":
        p.drawRoundedRect(QRectF(2.5 * k, 3.5 * k, 11.0 * k, 9.0 * k), 1.5 * k, 1.5 * k)
        p.setBrush(QColor(color_hex))
        p.drawEllipse(pt(5.8, 6.7), 0.9 * k, 0.9 * k)
        p.setBrush(Qt.BrushStyle.NoBrush)
        path = QPainterPath()
        path.moveTo(pt(3.5, 11.2))
        path.lineTo(pt(6.5, 8.5))
        path.lineTo(pt(8.7, 10.4))
        path.lineTo(pt(10.7, 8.7))
        path.lineTo(pt(12.7, 11.2))
        p.drawPath(path)
    elif name == "translate":
        p.drawLine(pt(2.5, 4.2), pt(8.7, 4.2))
        p.drawLine(pt(5.6, 2.8), pt(5.6, 4.2))
        path = QPainterPath()
        path.moveTo(pt(7.4, 4.2))
        path.quadTo(pt(6.6, 7.4), pt(3.7, 9.4))
        p.drawPath(path)
        p.drawLine(pt(4.4, 6.1), pt(7.6, 9.2))
        p.drawLine(pt(9.2, 13.2), pt(11.3, 7.6))
        p.drawLine(pt(11.3, 7.6), pt(13.4, 13.2))
        p.drawLine(pt(9.9, 11.4), pt(12.7, 11.4))
    elif name == "download":
        p.drawLine(pt(8, 2.5), pt(8, 10))
        p.drawLine(pt(5.2, 7.2), pt(8, 10))
        p.drawLine(pt(10.8, 7.2), pt(8, 10))
        path = QPainterPath()
        path.moveTo(pt(3, 10.5))
        path.lineTo(pt(3, 12.5))
        path.quadTo(pt(3, 13.5), pt(4, 13.5))
        path.lineTo(pt(12, 13.5))
        path.quadTo(pt(13, 13.5), pt(13, 12.5))
        path.lineTo(pt(13, 10.5))
        p.drawPath(path)
    elif name == "zoom_in":
        p.drawLine(pt(8, 3.5), pt(8, 12.5))
        p.drawLine(pt(3.5, 8), pt(12.5, 8))
    elif name == "zoom_out":
        p.drawLine(pt(3.5, 8), pt(12.5, 8))
    elif name == "arrow":
        p.drawLine(pt(3.5, 12.5), pt(12.5, 3.5))
        p.drawLine(pt(7, 3.5), pt(12.5, 3.5))
        p.drawLine(pt(12.5, 3.5), pt(12.5, 9))
    elif name == "undo":
        path = QPainterPath()
        path.moveTo(pt(4.5, 6.5))
        path.lineTo(pt(10, 6.5))
        path.arcTo(QRectF(6.5 * k, 6.5 * k, 7.0 * k, 7.0 * k), 90, -180)
        path.lineTo(pt(7.5, 13.5))
        p.drawPath(path)
        p.drawLine(pt(4.5, 6.5), pt(7, 4))
        p.drawLine(pt(4.5, 6.5), pt(7, 9))
    elif name == "scan":
        for pts in [
            [(2.5, 5.5), (2.5, 2.5), (5.5, 2.5)],
            [(10.5, 2.5), (13.5, 2.5), (13.5, 5.5)],
            [(13.5, 10.5), (13.5, 13.5), (10.5, 13.5)],
            [(5.5, 13.5), (2.5, 13.5), (2.5, 10.5)],
        ]:
            p.drawLine(pt(*pts[0]), pt(*pts[1]))
            p.drawLine(pt(*pts[1]), pt(*pts[2]))
        p.drawLine(pt(5.5, 8), pt(10.5, 8))
    elif name == "close":
        p.drawLine(pt(4, 4), pt(12, 12))
        p.drawLine(pt(12, 4), pt(4, 12))

    p.end()
    return QIcon(pm)


def apply_win11_titlebar_theme(hwnd: int, is_dark: bool) -> None:
    """同步 Windows 11 原生标题栏深浅模式，不支持时静默跳过。"""
    if not hwnd:
        return
    try:
        dwmapi = ctypes.windll.dwmapi
        val = ctypes.c_int(1 if is_dark else 0)
        # DWMWA_USE_IMMERSIVE_DARK_MODE = 20 (Win11 / Win10 20H1+), fallback 19
        hr = dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(hwnd), 20, ctypes.byref(val), ctypes.sizeof(val))
        if hr != 0:
            dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(hwnd), 19, ctypes.byref(val), ctypes.sizeof(val))
    except Exception:
        pass


def compute_comfortable_window_size() -> QSize:
    """基于主屏可用工作区计算宽敞舒适的默认窗口尺寸。"""
    screen = QGuiApplication.primaryScreen()
    if not screen:
        return QSize(1280, 760)
    avail = screen.availableGeometry()
    target_w = min(max(1280, int(avail.width() * 0.78)), max(960, avail.width() - 48))
    target_h = min(max(760, int(avail.height() * 0.80)), max(600, avail.height() - 48))
    return QSize(target_w, target_h)

class OCRSignaler(QObject):
    result_ready = pyqtSignal(str)
    # 专门用于热键触发的信号
    hotkey_pressed = pyqtSignal()

# --- 【核心修复】全局热键过滤器 ---
# 这是一个独立于窗口的监听器，挂在 App 上，极其稳定
class GlobalHotkeyFilter(QAbstractNativeEventFilter):
    def __init__(self, signaler):
        super().__init__()
        self.signaler = signaler

    def nativeEventFilter(self, eventType, message):
        # PyQt6 中 eventType 是 bytes 类型
        if eventType == b"windows_generic_MSG":
            try:
                msg = wintypes.MSG.from_address(int(message))
                if msg.message == WM_HOTKEY and msg.wParam == HOTKEY_ID:
                    print("[DEBUG] 收到 Alt+A 热键消息，发射信号！")
                    self.signaler.hotkey_pressed.emit()
                    return True, 0
            except Exception as e:
                print(f"[ERROR] 消息过滤出错: {e}")
        return False, 0

class AutoScalableLabel(QLabel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(400, 320)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMouseTracking(True)
        self._pixmap = None
        self._zoom = 1.0
        self._pan_x = 0.0
        self._pan_y = 0.0
        self._is_panning = False
        self._last_mouse_pos = QPointF(0, 0)
        self._mode_hint = "原图"
        self._theme = UI_THEMES["light"]

        # 内嵌底部悬浮缩放胶囊
        self.zoom_bar = QFrame(self)
        self.zoom_bar.setObjectName("zoomCapsule")
        zb_layout = QHBoxLayout(self.zoom_bar)
        zb_layout.setContentsMargins(6, 4, 6, 4)
        zb_layout.setSpacing(4)

        self.btn_zoom_out = QPushButton()
        self.btn_zoom_out.setObjectName("zoomBtn")
        self.btn_zoom_out.setFixedSize(26, 26)
        self.btn_zoom_out.setToolTip("缩小")
        self.btn_zoom_out.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_zoom_out.clicked.connect(lambda: self.step_zoom(-0.25))

        self.zoom_readout = QLabel("100%")
        self.zoom_readout.setObjectName("zoomReadout")
        self.zoom_readout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.zoom_readout.setFixedWidth(48)

        self.btn_zoom_in = QPushButton()
        self.btn_zoom_in.setObjectName("zoomBtn")
        self.btn_zoom_in.setFixedSize(26, 26)
        self.btn_zoom_in.setToolTip("放大")
        self.btn_zoom_in.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_zoom_in.clicked.connect(lambda: self.step_zoom(0.25))

        self.zoom_sep = QFrame()
        self.zoom_sep.setObjectName("zoomSep")
        self.zoom_sep.setFixedSize(1, 14)

        self.btn_zoom_reset = QPushButton("重置")
        self.btn_zoom_reset.setObjectName("zoomResetBtn")
        self.btn_zoom_reset.setFixedHeight(26)
        self.btn_zoom_reset.setToolTip("重置缩放与位置 (双击画布)")
        self.btn_zoom_reset.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_zoom_reset.clicked.connect(self.reset_zoom_and_update)

        zb_layout.addWidget(self.btn_zoom_out)
        zb_layout.addWidget(self.zoom_readout)
        zb_layout.addWidget(self.btn_zoom_in)
        zb_layout.addWidget(self.zoom_sep)
        zb_layout.addWidget(self.btn_zoom_reset)

        for zbtn in (self.btn_zoom_out, self.btn_zoom_in, self.btn_zoom_reset):
            zbtn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            zbtn.setAutoDefault(False)
            zbtn.setDefault(False)

        self.zoom_bar.hide()
        self.set_theme(self._theme)

    def set_theme(self, palette: dict):
        self._theme = palette
        self.setStyleSheet(f"""
            AutoScalableLabel {{
                background-color: {palette['canvas_bg']};
                border: none;
            }}
            QFrame#zoomCapsule {{
                background-color: {palette['surface']};
                border: 1px solid {palette['border_strong']};
                border-radius: 17px;
            }}
            QPushButton#zoomBtn {{
                background: transparent;
                border: none;
                border-radius: 13px;
            }}
            QPushButton#zoomBtn:hover {{
                background-color: {palette['control_hover']};
            }}
            QLabel#zoomReadout {{
                background: transparent;
                border: none;
                color: {palette['text_primary']};
                font-size: 12px;
                font-weight: 600;
            }}
            QFrame#zoomSep {{
                background-color: {palette['border_subtle']};
                border: none;
            }}
            QPushButton#zoomResetBtn {{
                background: transparent;
                border: none;
                border-radius: 13px;
                color: {palette['text_secondary']};
                font-size: 12px;
                font-weight: 500;
                padding: 0 10px;
            }}
            QPushButton#zoomResetBtn:hover {{
                background-color: {palette['control_hover']};
                color: {palette['text_primary']};
            }}
        """)
        self.btn_zoom_out.setIcon(make_vector_icon("zoom_out", palette["text_secondary"], 14))
        self.btn_zoom_out.setIconSize(QSize(14, 14))
        self.btn_zoom_in.setIcon(make_vector_icon("zoom_in", palette["text_secondary"], 14))
        self.btn_zoom_in.setIconSize(QSize(14, 14))
        self.update()

    def set_mode_hint(self, text: str):
        self._mode_hint = text
        self.update()

    def get_pixmap(self):
        return self._pixmap

    def _update_zoom_bar_position(self):
        if not self._pixmap or self._pixmap.isNull():
            self.zoom_bar.hide()
            return
        self.zoom_bar.adjustSize()
        bw = self.zoom_bar.width()
        bh = self.zoom_bar.height()
        x = max(8, (self.width() - bw) // 2)
        y = max(8, self.height() - bh - 14)
        self.zoom_bar.move(x, y)
        self.zoom_bar.show()
        self.zoom_bar.raise_()

    def _sync_zoom_readout(self):
        self.zoom_readout.setText(f"{int(round(self._zoom * 100))}%")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_zoom_bar_position()

    def set_custom_pixmap(self, pixmap, reset=True):
        self._pixmap = pixmap
        if reset:
            self.reset_zoom()
        self._update_zoom_bar_position()
        self.update()

    def clear_canvas(self):
        self._pixmap = None
        self.reset_zoom()
        self.zoom_bar.hide()
        self.update()

    def reset_zoom(self):
        self._zoom = 1.0
        self._pan_x = 0.0
        self._pan_y = 0.0
        self._is_panning = False
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self._sync_zoom_readout()

    def reset_zoom_and_update(self):
        self.reset_zoom()
        self.update()

    def step_zoom(self, delta: float):
        if not self._pixmap or self._pixmap.isNull():
            return
        new_zoom = max(0.5, min(8.0, round(self._zoom + delta, 2)))
        if abs(new_zoom - 1.0) < 0.04:
            new_zoom = 1.0
        self._zoom = new_zoom
        if self._zoom <= 1.01:
            self._pan_x = 0.0
            self._pan_y = 0.0
            self.setCursor(Qt.CursorShape.ArrowCursor)
        else:
            self.setCursor(Qt.CursorShape.OpenHandCursor)
        self._sync_zoom_readout()
        self.update()

    def wheelEvent(self, event):
        if not self._pixmap or self._pixmap.isNull():
            super().wheelEvent(event)
            return

        delta = event.angleDelta().y()
        if delta == 0:
            return

        old_zoom = self._zoom
        factor = 1.15 if delta > 0 else (1.0 / 1.15)
        new_zoom = max(0.5, min(8.0, old_zoom * factor))
        if abs(new_zoom - 1.0) < 0.04:
            new_zoom = 1.0

        if new_zoom != old_zoom:
            cursor_pos = event.position()
            cx, cy = self.width() / 2.0, self.height() / 2.0

            dx = cursor_pos.x() - cx - self._pan_x
            dy = cursor_pos.y() - cy - self._pan_y

            scale_change = new_zoom / old_zoom
            self._pan_x -= dx * (scale_change - 1.0)
            self._pan_y -= dy * (scale_change - 1.0)
            self._zoom = new_zoom

            if self._zoom <= 1.01:
                self._pan_x = 0.0
                self._pan_y = 0.0
                self.setCursor(Qt.CursorShape.ArrowCursor)
            else:
                self.setCursor(Qt.CursorShape.OpenHandCursor)

            self._sync_zoom_readout()
            self.update()

        event.accept()

    def mousePressEvent(self, event):
        if self.zoom_bar.isVisible() and self.zoom_bar.geometry().contains(event.pos()):
            super().mousePressEvent(event)
            return
        if event.button() == Qt.MouseButton.LeftButton and self._zoom > 1.01:
            self._is_panning = True
            self._last_mouse_pos = event.position()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._is_panning and self._zoom > 1.01:
            cur_pos = event.position()
            diff = cur_pos - self._last_mouse_pos
            self._pan_x += diff.x()
            self._pan_y += diff.y()
            self._last_mouse_pos = cur_pos
            self.update()
            event.accept()
        else:
            if self._zoom > 1.01 and not self._is_panning:
                self.setCursor(Qt.CursorShape.OpenHandCursor)
            else:
                self.setCursor(Qt.CursorShape.ArrowCursor)
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._is_panning:
            self._is_panning = False
            self.setCursor(Qt.CursorShape.OpenHandCursor if self._zoom > 1.01 else Qt.CursorShape.ArrowCursor)
            event.accept()
        else:
            super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.reset_zoom()
            self.update()
            event.accept()
        else:
            super().mouseDoubleClickEvent(event)

    def paintEvent(self, event):
        try:
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

            painter.fillRect(self.rect(), QColor(self._theme["canvas_bg"]))

            if self._pixmap and not self._pixmap.isNull():
                avail_rect = self.rect().adjusted(24, 48, -24, -64)
                if avail_rect.width() < 60 or avail_rect.height() < 60:
                    avail_rect = self.rect().adjusted(8, 8, -8, -8)

                base_scaled = self._pixmap.scaled(
                    avail_rect.size(),
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
                bw = base_scaled.width() * self._zoom
                bh = base_scaled.height() * self._zoom

                bx = avail_rect.center().x() - bw / 2.0 + self._pan_x
                by = avail_rect.center().y() - bh / 2.0 + self._pan_y

                painter.save()
                painter.setClipRect(self.rect().adjusted(4, 4, -4, -4))
                target_rect = QRect(int(round(bx)), int(round(by)), int(round(bw)), int(round(bh)))
                painter.drawPixmap(target_rect, self._pixmap)
                painter.restore()

                if self._mode_hint:
                    font = QFont("Microsoft YaHei UI", 9)
                    painter.setFont(font)
                    fm = QFontMetrics(font)
                    tw = fm.horizontalAdvance(self._mode_hint) + 20
                    th = 24
                    tag_rect = QRect(16, 14, tw, th)
                    painter.setPen(QPen(QColor(self._theme["border_subtle"]), 1))
                    painter.setBrush(QColor(self._theme["surface"]))
                    painter.drawRoundedRect(tag_rect, 6, 6)
                    painter.setPen(QColor(self._theme["text_secondary"]))
                    painter.drawText(tag_rect, Qt.AlignmentFlag.AlignCenter, self._mode_hint)
            else:
                painter.setPen(QColor(self._theme["text_muted"]))
                font = QFont("Microsoft YaHei UI", 11)
                painter.setFont(font)
                painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "等待截图\n按 Alt + A 唤起框选识别")
        except Exception as e:
            print(f"[ERROR] AutoScalableLabel.paintEvent: {e}")

def is_cjk(ch):
    return '\u4e00' <= ch <= '\u9fff'

def merge_text_lines(line1, line2):
    if not line1: return line2
    if not line2: return line1
    last = line1[-1]
    first = line2[0]
    
    if last == '-' and first.isalpha():
        return line1[:-1] + line2
        
    if is_cjk(last) or is_cjk(first) or last in '，。！？、；：“”‘’（）《》【】':
        return line1 + line2
        
    return line1 + ' ' + line2

CONTINUATION_TAIL_WORDS = {
    'and', 'or', 'of', 'to', 'the', 'a', 'an', 'in', 'on', 'for', 'with',
    'by', 'from', 'that', 'as', 'at', 'is', 'are', 'be', 'when', 'which',
    'into', 'behind', 'than', 'but', 'nor', 'yet', 'so', 'vs', 'via',
}


def should_merge_lines(prev_it, cur_it, avg_h, median_gap=None, col_max_w=None):
    gap = cur_it['top'] - prev_it['bottom']

    # 0. 同水平行存在并排兄弟元素（如底部并排按钮 Accept Cookies / Reject All）的块，
    # 绝不与通栏正文或其它非纵向对齐并排块合并
    prev_sib = prev_it.get('has_horizontal_sibling', False)
    cur_sib = cur_it.get('has_horizontal_sibling', False)
    if prev_sib != cur_sib:
        return False
    if prev_sib and cur_sib:
        h_overlap = min(prev_it['right'], cur_it['right']) - max(prev_it['left'], cur_it['left'])
        if gap < -avg_h * 0.2 or h_overlap <= 0:
            return False

    # 仅参考合理的段落内行距（封顶 0.9 * avg_h），防止菜单/列表大间距反向放大阈值
    if median_gap is not None and 0 <= median_gap <= avg_h * 0.9:
        ref_gap = median_gap
    else:
        ref_gap = avg_h * 0.45

    max_normal_gap = min(avg_h * 0.95, max(avg_h * 0.72, ref_gap * 1.45))
    max_cont_gap = min(avg_h * 1.35, max(avg_h * 1.05, ref_gap * 1.85))

    if gap > max_cont_gap:
        return False

    prev_txt = prev_it['text'].strip()
    cur_txt = cur_it['text'].strip()
    if not prev_txt or not cur_txt:
        return False

    # 1. 字高明显变化（标题切换正文，或正文切换小注脚）：不合并
    prev_h = prev_it.get('height', avg_h)
    cur_h = cur_it.get('height', avg_h)
    if prev_h > cur_h * 1.15 or cur_h > prev_h * 1.18:
        return False

    # 2. 序号、列表符、小写字母编号 (如 "a) Item") 或类似 "Action over answers:" 的新列表项
    is_cur_list_or_key = bool(
        re.match(r'^((\d+[\.\、\)])|([a-zA-Z][\.\)]\s+\S)|([一二三四五六七八九十]+[\.\、\)])|([•·●◦▪\-\*\+]))', cur_txt)
        or re.match(r'^[A-Z][A-Za-z0-9\s]{1,28}[:：]\s+\S', cur_txt)
    )
    if is_cur_list_or_key:
        if prev_txt[-1] not in (',', '，', '-', '—', ';', '；'):
            return False

    # 3. 强续行信号（含列表悬挂缩进场景）：优先合并，解决串行断行
    last_word = re.sub(r'[^A-Za-z]', '', prev_txt.split()[-1]).lower() if prev_txt.split() else ''
    is_strong_continuation = (
        prev_txt[-1] in (',', ';', '-', '—', '/', '(', '（')
        or last_word in CONTINUATION_TAIL_WORDS
        or ('a' <= cur_txt[0] <= 'z')
        or cur_txt[0] in (')', '）', ',', '，', '.', '。', ';', '；')
    )
    if is_strong_continuation:
        if abs(cur_it['left'] - prev_it['left']) <= avg_h * 3.5:
            return True

    # 4. 常规换行判定：行距、左对齐、短菜单项/按钮隔离
    if gap > max_normal_gap:
        return False

    if abs(cur_it['left'] - prev_it['left']) > avg_h * 1.8:
        return False

    if prev_txt[-1] in (':', '：', '{', '}'):
        return False

    prev_words = prev_txt.split()
    cur_words = cur_txt.split()
    prev_ends_sentence = prev_txt[-1] in ('。', '！', '？', '.', '!', '?')
    prev_cjk_cnt = sum(1 for ch in prev_txt if is_cjk(ch))

    # 独立短词条 / 导航菜单 / 按钮标签保护（区分中英文，防止误拆正常中文长段落）：
    # - 英文/拉丁短项：<= 4 词且 <= 28 字符，无句末标点/强续行，下一行非小写开头 -> 不合并
    # - 中文短菜单项：<= 8 字符且无逗号/顿号等续行标点 -> 不合并
    if not prev_ends_sentence and prev_txt[-1] not in (',', '，', '、', '-', '—', ';', '；'):
        if prev_cjk_cnt >= 2:
            if len(prev_txt) <= 8:
                return False
        else:
            if len(prev_txt) <= 28 and len(prev_words) <= 4 and not ('a' <= cur_txt[0] <= 'z'):
                return False

    # 短小独立标题（不含逗号/连接词）不与下方长段正文合并（中文仅短标题 <=12 字适用，避免误拆 15~32 字中文自然段）
    is_short_heading = (
        (len(prev_txt) <= 12)
        if prev_cjk_cnt >= 2
        else (len(prev_txt) <= 32 and len(prev_words) <= 6)
    )
    if is_short_heading and not prev_ends_sentence and prev_txt[-1] not in (',', '，', '、', '-', '—'):
        if not ('a' <= cur_txt[0] <= 'z'):
            if len(cur_txt) >= 18 or len(cur_words) >= 4:
                return False

    # 若同栏内有明确的最大行宽参考，且上一行明显远未填满栏宽就换行（< 65% 栏宽），且非强续行 -> 不合并
    if col_max_w and col_max_w > avg_h * 8:
        if prev_it.get('width', 0) < col_max_w * 0.65 and not ('a' <= cur_txt[0] <= 'z'):
            return False

    # 句末标点且有明显换行间距或缩进，开启新段
    if prev_ends_sentence:
        if (cur_it['left'] - prev_it['left']) > avg_h * 0.6 or gap > max(avg_h * 0.6, ref_gap * 1.2):
            return False

    return True

def safe_float(val, default=0.0):
    if val is None:
        return default
    try:
        return float(val)
    except (ValueError, TypeError):
        return default

class LayoutFormatter:
    @classmethod
    def format_blocks(cls, raw_blocks, mode='smart', dark=False):
        '''
        mode:
          'smart': 智能排版 (多栏/表格对齐，段落自动合并)
          'paragraph': 自然段落 (合并换行硬回车)
          'raw': 逐行原始 (按OCR原始分行)
          'markdown': 表格转为 Markdown 格式
        '''
        if not raw_blocks:
            return '', ''
        try:
            return cls._format_blocks_impl(raw_blocks, mode, dark=dark)
        except Exception as e:
            print(f"[WARN] LayoutFormatter.format_blocks error: {e}")
            raw_lines = [str(b.get('text', '')).strip() for b in raw_blocks if isinstance(b, dict) and b.get('text')]
            fallback_text = '\n'.join([l for l in raw_lines if l])
            return fallback_text, cls.to_html_plain(fallback_text, dark=dark)

    @classmethod
    def detect_column_splits(cls, items, avg_h):
        """
        稳健多栏/卡片分栏中轴线检测：
        即使页面中有通栏横幅或按钮，也能通过统计学排除噪点，准确定位多栏分界线
        """
        if len(items) < 4:
            return []
        min_x = max(0.0, min(it['left'] for it in items))
        max_x = max(min_x + 10.0, max(it['right'] for it in items))
        if (max_x - min_x) < avg_h * 5:
            return []

        step = max(5, int(avg_h * 0.4))
        cand_splits = []
        for sx in range(int(min_x + avg_h * 2), int(max_x - avg_h * 2), step):
            cross = [it for it in items if it['left'] < sx < it['right']]
            left = [it for it in items if it['right'] <= sx]
            right = [it for it in items if it['left'] >= sx]
            if len(left) >= 2 and len(right) >= 2 and len(cross) <= max(1, len(items) * 0.15):
                # 至少存在 2 个在同一水平线上左右并排的文本行对，避免单栏中因短行/长行混排误判为两栏
                paired_rows = 0
                for li in left:
                    if any(abs(li['cy'] - ri['cy']) < avg_h * 0.8 for ri in right):
                        paired_rows += 1
                if paired_rows >= 2:
                    cand_splits.append((sx, len(cross), len(left), len(right)))

        if not cand_splits:
            return []

        cand_splits.sort(key=lambda s: s[0])
        merged_splits = []
        g_start = cand_splits[0][0]
        g_end = cand_splits[0][0]
        for s in cand_splits[1:]:
            if s[0] - g_end <= step * 2.5:
                g_end = s[0]
            else:
                merged_splits.append((g_start + g_end) / 2.0)
                g_start = s[0]
                g_end = s[0]
        merged_splits.append((g_start + g_end) / 2.0)
        return merged_splits

    @classmethod
    def extract_paragraphs(cls, raw_blocks):
        """
        按阅读顺序和排版结构聚合成语义完整的自然段落。
        解决断行截断导致的逐词硬翻译、语序混乱问题。
        返回包含完整文本、外接矩形、行数据及对齐方式的段落对象列表。
        """
        items = []
        for b in raw_blocks:
            if not isinstance(b, dict):
                continue
            loc = b.get('location')
            if not isinstance(loc, dict):
                loc = {}
            t = safe_float(loc.get('top'), 0.0)
            bt = safe_float(loc.get('bottom'), 0.0)
            l = safe_float(loc.get('left'), 0.0)
            r = safe_float(loc.get('right'), 0.0)
            txt = str(b.get('text', '')).strip()
            if txt and (r - l) > 0 and (bt - t) > 0:
                items.append({
                    'left': l, 'right': r, 'top': t, 'bottom': bt,
                    'height': max(1.0, bt - t), 'width': max(1.0, r - l),
                    'cy': (t + bt) / 2, 'cx': (l + r) / 2,
                    'text': txt
                })

        if not items:
            return []

        avg_h = sum(it['height'] for it in items) / len(items)
        if avg_h <= 0:
            avg_h = 16.0

        # 预处理：单栏同水平线上的相邻碎片先行横向拼接成完整物理行（仅在左右间距正常时合并，避免跨栏误拼）
        def merge_same_line_fragments(line_items):
            if len(line_items) <= 1:
                return line_items
            sorted_items = sorted(line_items, key=lambda x: (x['cy'], x['left']))
            physical_rows = []
            for it in sorted_items:
                placed = False
                for row in physical_rows:
                    ref = row[-1]
                    if abs(it['cy'] - ref['cy']) <= min(it['height'], ref['height']) * 0.5:
                        row.append(it)
                        placed = True
                        break
                if not placed:
                    physical_rows.append([it])

            merged_lines = []
            for row in physical_rows:
                row.sort(key=lambda x: x['left'])
                cur = dict(row[0])
                for nxt in row[1:]:
                    h_gap = nxt['left'] - cur['right']
                    # 忽略紧随句末标点之后的极小孤立图标误识噪声（如圆角徽标里的 1~2 个小字母 "gy"）
                    if (
                        h_gap > avg_h * 0.3
                        and cur['text'].rstrip().endswith(('.', '。', '!', '！', '?', '？'))
                        and len(nxt['text'].strip()) <= 3
                        and nxt['height'] < cur['height'] * 0.85
                    ):
                        continue
                    if -avg_h * 0.3 <= h_gap <= avg_h * 2.4:
                        cur['text'] = merge_text_lines(cur['text'], nxt['text'])
                        cur['right'] = max(cur['right'], nxt['right'])
                        cur['top'] = min(cur['top'], nxt['top'])
                        cur['bottom'] = max(cur['bottom'], nxt['bottom'])
                        cur['height'] = max(1.0, cur['bottom'] - cur['top'])
                        cur['width'] = max(1.0, cur['right'] - cur['left'])
                        cur['cy'] = (cur['top'] + cur['bottom']) / 2.0
                        cur['cx'] = (cur['left'] + cur['right']) / 2.0
                    else:
                        merged_lines.append(cur)
                        cur = dict(nxt)
                merged_lines.append(cur)
            return merged_lines

        def mark_horizontal_siblings(line_items):
            for it in line_items:
                it['has_horizontal_sibling'] = False
            n = len(line_items)
            for i in range(n):
                a = line_items[i]
                for j in range(i + 1, n):
                    b = line_items[j]
                    if abs(a['cy'] - b['cy']) <= min(a['height'], b['height']) * 0.6:
                        h_gap = max(a['left'] - b['right'], b['left'] - a['right'])
                        if h_gap > 0:
                            a['has_horizontal_sibling'] = True
                            b['has_horizontal_sibling'] = True
            return line_items

        split_x_list = cls.detect_column_splits(items, avg_h)
        is_multi_column = bool(split_x_list)
        if not is_multi_column:
            items = mark_horizontal_siblings(merge_same_line_fragments(items))

        def build_para_obj(para_lines):
            merged = para_lines[0]['text']
            for it in para_lines[1:]:
                merged = merge_text_lines(merged, it['text'])
            # 规范多空格，提升翻译质量
            merged = re.sub(r'[ \t]{2,}', ' ', merged).strip()
            min_l = min(x['left'] for x in para_lines)
            min_t = min(x['top'] for x in para_lines)
            max_r = max(x['right'] for x in para_lines)
            max_b = max(x['bottom'] for x in para_lines)
            lefts = [x['left'] for x in para_lines]
            cxs = [x['cx'] for x in para_lines]
            is_centered = len(para_lines) > 1 and (max(cxs) - min(cxs) < 15) and (max(lefts) - min(lefts) > 20)
            is_horiz_single = (
                len(para_lines) == 1
                and not is_multi_column
                and para_lines[0].get('has_horizontal_sibling', False)
            )
            return {
                'text': merged,
                'lines': para_lines,
                'location': {'left': min_l, 'top': min_t, 'right': max_r, 'bottom': max_b},
                'avg_height': sum(x['height'] for x in para_lines) / len(para_lines),
                'align': 'center' if (is_centered or is_horiz_single) else 'left',
                'is_horizontal_item': is_horiz_single,
            }

        def compute_median_gap(sorted_lines):
            gaps = [
                sorted_lines[i]['top'] - sorted_lines[i - 1]['bottom']
                for i in range(1, len(sorted_lines))
                if 0 <= (sorted_lines[i]['top'] - sorted_lines[i - 1]['bottom']) <= avg_h * 1.2
            ]
            if not gaps:
                return avg_h * 0.45
            gaps.sort()
            return gaps[len(gaps) // 2]

        paragraphs = []
        if is_multi_column:
            def get_col(it):
                for idx, sx in enumerate(split_x_list):
                    if it['cx'] < sx:
                        return idx
                return len(split_x_list)

            for it in items:
                it['col'] = get_col(it)

            num_cols = len(split_x_list) + 1
            for c in range(num_cols):
                c_items = mark_horizontal_siblings(merge_same_line_fragments([it for it in items if it['col'] == c]))
                c_items.sort(key=lambda x: (round(x['top'] / (avg_h * 0.8)), x['left']))
                med_gap = compute_median_gap(c_items)
                col_max_w = max((x['width'] for x in c_items), default=0.0)
                cur_para = []
                for it in c_items:
                    if not cur_para:
                        cur_para.append(it)
                    else:
                        prev = cur_para[-1]
                        if should_merge_lines(prev, it, avg_h, median_gap=med_gap, col_max_w=col_max_w):
                            cur_para.append(it)
                        else:
                            paragraphs.append(build_para_obj(cur_para))
                            cur_para = [it]
                if cur_para:
                    paragraphs.append(build_para_obj(cur_para))
            paragraphs.sort(key=lambda p: (round(p['location']['top'] / (avg_h * 1.2)), p['location']['left']))
        else:
            items.sort(key=lambda x: (round(x['top'] / (avg_h * 0.8)), x['left']))
            med_gap = compute_median_gap(items)
            non_sib_widths = [x['width'] for x in items if not x.get('has_horizontal_sibling', False)]
            col_max_w = max(non_sib_widths, default=max((x['width'] for x in items), default=0.0))
            cur_para = []
            for it in items:
                if not cur_para:
                    cur_para.append(it)
                else:
                    prev = cur_para[-1]
                    if should_merge_lines(prev, it, avg_h, median_gap=med_gap, col_max_w=col_max_w):
                        cur_para.append(it)
                    else:
                        paragraphs.append(build_para_obj(cur_para))
                        cur_para = [it]
            if cur_para:
                paragraphs.append(build_para_obj(cur_para))

        return paragraphs

    @classmethod
    def _format_blocks_impl(cls, raw_blocks, mode='smart', dark=False):
        items = []
        for b in raw_blocks:
            if not isinstance(b, dict):
                continue
            loc = b.get('location')
            if not isinstance(loc, dict):
                loc = {}
            t = safe_float(loc.get('top'), 0.0)
            bt = safe_float(loc.get('bottom'), 0.0)
            l = safe_float(loc.get('left'), 0.0)
            r = safe_float(loc.get('right'), 0.0)
            txt = str(b.get('text', '')).strip()
            if txt:
                items.append({
                    'left': l, 'right': r, 'top': t, 'bottom': bt,
                    'height': max(1.0, bt - t), 'width': max(1.0, r - l),
                    'cy': (t + bt) / 2, 'cx': (l + r) / 2,
                    'text': txt
                })
                
        if not items:
            return '', ''

        if mode == 'raw':
            items.sort(key=lambda x: (round(x['top'] / 15), x['left']))
            raw_text = '\n'.join(it['text'] for it in items)
            return raw_text, cls.to_html_plain(raw_text, dark=dark)

        avg_h = sum(it['height'] for it in items) / len(items)
        if avg_h <= 0:
            avg_h = 16.0

        split_x_list = cls.detect_column_splits(items, avg_h)
        is_multi_column = bool(split_x_list)

        if is_multi_column and mode in ('smart', 'markdown'):
            num_cols = len(split_x_list) + 1
            
            def get_col(it):
                for idx, sx in enumerate(split_x_list):
                    if it['cx'] < sx:
                        return idx
                return len(split_x_list)

            for it in items:
                it['col'] = get_col(it)

            col_cells = []
            for c in range(num_cols):
                c_items = [it for it in items if it['col'] == c]
                c_items.sort(key=lambda x: x['top'])
                
                cells = []
                for it in c_items:
                    if not cells:
                        cells.append([it])
                    else:
                        prev = cells[-1][-1]
                        if should_merge_lines(prev, it, avg_h):
                            cells[-1].append(it)
                        else:
                            cells.append([it])
                            
                cell_objs = []
                for cell in cells:
                    merged = cell[0]['text']
                    for it in cell[1:]:
                        merged = merge_text_lines(merged, it['text'])
                    top_y = min(x['top'] for x in cell)
                    bot_y = max(x['bottom'] for x in cell)
                    cell_objs.append({
                        'top': top_y, 'bottom': bot_y, 'cy': (top_y + bot_y) / 2,
                        'text': merged, 'col': c
                    })
                col_cells.append(cell_objs)

            all_cells = []
            for c in range(num_cols):
                all_cells.extend(col_cells[c])
            all_cells.sort(key=lambda x: x['top'])

            rows = []
            for cell in all_cells:
                placed = False
                for row in rows:
                    r_top = min(x['top'] for x in row)
                    r_bot = max(x['bottom'] for x in row)
                    overlap = min(cell['bottom'], r_bot) - max(cell['top'], r_top)
                    if overlap > 0.3 * min(cell['bottom'] - cell['top'], r_bot - r_top) or abs(cell['cy'] - (r_top + r_bot) / 2) < avg_h * 1.2:
                        if not any(x['col'] == cell['col'] for x in row):
                            row.append(cell)
                            placed = True
                            break
                if not placed:
                    rows.append([cell])

            rows.sort(key=lambda r: min(x['top'] for x in r))
            
            if mode == 'markdown':
                md_lines = []
                header = '| ' + ' | '.join(f'列 {i+1}' for i in range(num_cols)) + ' |'
                sep = '| ' + ' | '.join(['---'] * num_cols) + ' |'
                md_lines.append(header)
                md_lines.append(sep)
                for r in rows:
                    cols_txt = [''] * num_cols
                    for cell in r:
                        cols_txt[cell['col']] = cell['text'].replace('|', '\\|')
                    md_lines.append('| ' + ' | '.join(cols_txt) + ' |')
                plain_res = '\n'.join(md_lines)
                html_res = cls.to_html_table(rows, num_cols, dark=dark)
                return plain_res, html_res
            else:
                plain_lines = []
                for r in rows:
                    cols_txt = [''] * num_cols
                    for cell in r:
                        cols_txt[cell['col']] = cell['text']
                    plain_lines.append('\t'.join(cols_txt))
                plain_res = '\n'.join(plain_lines)
                html_res = cls.to_html_table(rows, num_cols, dark=dark)
                return plain_res, html_res

        else:
            paragraphs = cls.extract_paragraphs(raw_blocks)
            para_texts = [p['text'] for p in paragraphs]
            plain_res = '\n\n'.join(para_texts)
            html_res = cls.to_html_paragraphs(para_texts, dark=dark)
            return plain_res, html_res

    @staticmethod
    def to_html_plain(text, dark=False):
        t = UI_THEMES["dark" if dark else "light"]
        escaped = text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
        return (
            f'<div style="font-family: \'Segoe UI Variable\', \'Microsoft YaHei UI\', sans-serif; '
            f'font-size: 18px; line-height: 1.75; color: {t["text_primary"]};">'
            f'{escaped.replace(chr(10), "<br>")}</div>'
        )

    @staticmethod
    def to_html_paragraphs(paras, dark=False):
        t = UI_THEMES["dark" if dark else "light"]
        html_paras = []
        for p in paras:
            escaped = p.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
            html_paras.append(f'<p style="margin-top: 0; margin-bottom: 16px; line-height: 1.75;">{escaped}</p>')
        return (
            f'<div style="font-family: \'Segoe UI Variable\', \'Microsoft YaHei UI\', sans-serif; '
            f'font-size: 18px; color: {t["text_primary"]};">{"".join(html_paras)}</div>'
        )

    @staticmethod
    def to_html_table(rows, num_cols, dark=False):
        t = UI_THEMES["dark" if dark else "light"]
        rows_html = []
        for r in rows:
            cols_txt = [''] * num_cols
            for cell in r:
                cols_txt[cell['col']] = cell['text']
            cells_html = ''.join(
                f'<td style="border: 1px solid {t["border_subtle"]}; padding: 10px 14px; '
                f'background: {t["table_header_bg"] if i == 0 else t["surface"]}; '
                f'color: {t["text_primary"]}; font-weight: {"600" if i == 0 else "400"}; '
                f'font-size: 16px; vertical-align: top;">'
                f'{txt.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")}</td>'
                for i, txt in enumerate(cols_txt)
            )
            rows_html.append(f'<tr>{cells_html}</tr>')
        table_body = ''.join(rows_html)
        return f'''
        <div style="font-family: 'Segoe UI Variable', 'Microsoft YaHei UI', sans-serif; font-size: 16px; color: {t["text_primary"]};">
            <table style="border-collapse: collapse; width: 100%; border: 1px solid {t["border_subtle"]};">
                {table_body}
            </table>
        </div>
        '''

class TranslationService:
    """
    多引擎高可用翻译服务：
    1. 在线首选：Google Chrome 扩展 API (持久化 HTTP Keep-Alive 连接池，超高限流上限)
    2. 在线备用 1：Google GTX Web API
    3. 在线备用 2：MyMemory 开放翻译 API
    4. 离线兜底：本地 Ollama 大模型
    """
    HEADERS = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36',
        'Accept': '*/*',
        'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8'
    }
    _SESSION_POOL = queue.LifoQueue(maxsize=6)
    _CACHE = OrderedDict()
    _CACHE_MAX = 256
    _CACHE_LOCK = threading.Lock()

    @classmethod
    def _create_session(cls):
        sess = requests.Session()
        sess.headers.update(cls.HEADERS)
        adapter = HTTPAdapter(pool_connections=4, pool_maxsize=4)
        sess.mount('https://', adapter)
        sess.mount('http://', adapter)
        return sess

    @classmethod
    @contextmanager
    def borrow_session(cls):
        """借出独占的持久化 requests.Session（线程安全，且在预热线程与翻译线程之间复用 Keep-Alive 连接）。"""
        try:
            sess = cls._SESSION_POOL.get_nowait()
        except queue.Empty:
            sess = cls._create_session()
        try:
            yield sess
        finally:
            try:
                cls._SESSION_POOL.put_nowait(sess)
            except queue.Full:
                try:
                    sess.close()
                except Exception:
                    pass

    @classmethod
    def warmup_connection(cls):
        """后台轻量预热 TLS/HTTP 连接，减少首次翻译延迟。"""
        try:
            with cls.borrow_session() as sess:
                sess.head('https://clients5.google.com/translate_a/t', timeout=1.8)
        except Exception:
            pass

    @staticmethod
    def is_online(timeout=0.8):
        for host in [('223.5.5.5', 53), ('119.29.29.29', 53), ('1.1.1.1', 53)]:
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                s.settimeout(timeout)
                s.connect(host)
                s.close()
                return True
            except Exception:
                continue
        return False

    @staticmethod
    def get_ollama_model():
        try:
            r = requests.get('http://127.0.0.1:11434/api/tags', timeout=0.8)
            if r.status_code == 200:
                models = [m.get('name', '') for m in r.json().get('models', [])]
                for preferred in ['qwen2.5:7b', 'qwen2.5:latest', 'qwen2.5', 'llama3', 'gemma2']:
                    for m in models:
                        if preferred in m:
                            return m
                if models:
                    return models[0]
        except Exception:
            pass
        return None

    @classmethod
    def translate_google_chrome_batch(cls, items, to_lang='zh-CN'):
        if not items:
            return []
        url = 'https://clients5.google.com/translate_a/t'
        params = {'client': 'dict-chrome-ex', 'sl': 'auto', 'tl': to_lang}
        data = [('q', it) for it in items]
        with cls.borrow_session() as sess:
            r = sess.post(url, params=params, data=data, timeout=4.5)
        if r.status_code == 200:
            data_res = r.json()
            if isinstance(data_res, list):
                results = []
                for idx, entry in enumerate(data_res):
                    if isinstance(entry, list) and len(entry) > 0:
                        results.append(str(entry[0]))
                    elif isinstance(entry, str):
                        results.append(entry)
                    else:
                        results.append(items[idx])
                if len(results) == len(items):
                    return results
        raise Exception(f'Google Chrome API code {r.status_code}')

    @classmethod
    def translate_google_chrome(cls, text, to_lang='zh-CN'):
        res = cls.translate_google_chrome_batch([text], to_lang)
        if res:
            return res[0]
        raise Exception('Google Chrome API failed')

    @classmethod
    def translate_google_gtx(cls, text, to_lang='zh-CN'):
        url = 'https://translate.googleapis.com/translate_a/single'
        params = {'client': 'gtx', 'sl': 'auto', 'tl': to_lang, 'dt': 't'}
        with cls.borrow_session() as sess:
            r = sess.post(url, params=params, data={'q': text}, timeout=4)
        if r.status_code == 200:
            data = r.json()
            return ''.join([x[0] for x in data[0] if x and len(x) > 0 and x[0]])
        raise Exception(f'Google GTX API code {r.status_code}')

    @classmethod
    def translate_mymemory(cls, text, to_lang='zh-CN'):
        url = 'https://api.mymemory.translated.net/get'
        params = {'q': text[:500], 'langpair': f'auto|{to_lang}'}
        with cls.borrow_session() as sess:
            r = sess.get(url, params=params, timeout=4)
        if r.status_code == 200:
            res = r.json().get('responseData', {}).get('translatedText')
            if res:
                return res
        raise Exception('MyMemory API failed')

    @classmethod
    def translate_ollama(cls, text, to_lang='zh-CN', model=None):
        if not model:
            model = cls.get_ollama_model()
        if not model:
            raise Exception('未检测到本地 Ollama 模型')
        
        target_name = 'Simplified Chinese (简体中文)' if to_lang == 'zh-CN' else 'English'
        prompt = (
            f"You are a professional translator. Translate the following text into {target_name}.\n"
            "If any portion of the text is already in the target language, keep it natural and preserve it.\n"
            "Output ONLY the direct translation content, with no explanations, notes, markdown formatting or quotes:\n\n"
            f"{text}"
        )
        r = requests.post('http://127.0.0.1:11434/api/generate', json={
            'model': model,
            'prompt': prompt,
            'stream': False,
            'options': {'temperature': 0.1}
        }, timeout=15)
        if r.status_code == 200:
            return r.json().get('response', '').strip()
        raise Exception(f'Ollama API code {r.status_code}')

    @classmethod
    def _translate_chunk(cls, chunk, to_lang):
        # 直接发请求（利用 Session Keep-Alive 连接池，跳过阻塞的 is_online 探活以压缩延迟）
        try:
            results = cls.translate_google_chrome_batch(chunk, to_lang)
            if results and len(results) == len(chunk):
                return results, 'Google Chrome'
        except Exception:
            pass

        # 备用在线通道：并发独立请求翻译
        for engine_name, engine_func in [
            ('Google GTX', cls.translate_google_gtx),
            ('MyMemory', cls.translate_mymemory)
        ]:
            try:
                with ThreadPoolExecutor(max_workers=min(6, len(chunk))) as executor:
                    futures = [executor.submit(engine_func, item, to_lang) for item in chunk]
                    results = [f.result(timeout=5) for f in futures]
                if results and len(results) == len(chunk):
                    return results, engine_name
            except Exception:
                continue

        # 离线/在线失败时，调度本地 Ollama
        try:
            ollama_model = cls.get_ollama_model()
            if ollama_model:
                with ThreadPoolExecutor(max_workers=min(2, len(chunk))) as executor:
                    futures = [executor.submit(cls.translate_ollama, item, to_lang, ollama_model) for item in chunk]
                    results = [f.result(timeout=15) for f in futures]
                if results and len(results) == len(chunk):
                    return results, f'本地离线大模型 ({ollama_model})'
        except Exception:
            pass

        online = cls.is_online(timeout=0.6)
        if not online:
            raise Exception('网络已断开（离线模式），且未检测到运行中的本地 Ollama 模型。\n已为您保留原始识别文字。')
        else:
            raise Exception('在线翻译接口均受限/超时(429)，且本地未启动 Ollama 模型。\n已为您保留原始识别文字。')

    @classmethod
    def translate_texts(cls, texts, to_lang='zh-CN'):
        if not texts:
            return [], '空文本'

        if not to_lang:
            to_lang = 'zh-CN'

        # 内存级翻译缓存（命中相同段落立即返回，零延迟）
        results = [None] * len(texts)
        miss_indices = []
        miss_texts = []
        with cls._CACHE_LOCK:
            for idx, txt in enumerate(texts):
                key = (to_lang, txt)
                if key in cls._CACHE:
                    cls._CACHE.move_to_end(key)
                    results[idx] = cls._CACHE[key]
                else:
                    miss_indices.append(idx)
                    miss_texts.append(txt)

        if not miss_texts:
            return results, 'Cache'

        batch_size = 40
        last_engine = ''
        translated_misses = []
        for i in range(0, len(miss_texts), batch_size):
            chunk = miss_texts[i:i + batch_size]
            chunk_results, engine_used = cls._translate_chunk(chunk, to_lang)
            translated_misses.extend(chunk_results)
            last_engine = engine_used

        with cls._CACHE_LOCK:
            for idx, txt, res_txt in zip(miss_indices, miss_texts, translated_misses):
                key = (to_lang, txt)
                results[idx] = res_txt
                cls._CACHE[key] = res_txt
                cls._CACHE.move_to_end(key)
                while len(cls._CACHE) > cls._CACHE_MAX:
                    cls._CACHE.popitem(last=False)

        return results, last_engine

class ResultWindow(QWidget):
    def __init__(self, ocr_manager, signaler):
        print("[DEBUG] 1. ResultWindow 开始初始化...")
        super().__init__()
        self.ocr_manager = ocr_manager
        self.signaler = signaler
        self.selector = None

        self.settings = QSettings("OCRCO", "DesktopUI")
        saved_theme = self.settings.value("theme", "light")
        self.current_theme = saved_theme if saved_theme in UI_THEMES else "light"

        saved_lang = self.settings.value("target_lang", "zh-CN")
        self.target_lang = saved_lang if saved_lang in ("zh-CN", "en") else "zh-CN"

        auto_val = self.settings.value("auto_translate", True)
        self.auto_translate_enabled = str(auto_val).lower() not in ("false", "0", "no")

        self._translate_req_id = 0
        self._pending_translations = {}
        self._pending_lock = threading.Lock()
        self._is_translating = False
        self.translated_paragraphs = []

        self.setWindowTitle("OCRCO - 智能识别")
        self.setMinimumSize(960, 600)
        self._init_window_geometry()

        if os.path.exists(ICON_PATH):
            self.setWindowIcon(QIcon(ICON_PATH))

        # 强制创建原生窗口句柄 (这是解决 winId 无效的关键，代替 showMinimized)
        self.setAttribute(Qt.WidgetAttribute.WA_NativeWindow, True)

        # 托盘设置
        self.tray_icon = QSystemTrayIcon(self)
        if os.path.exists(ICON_PATH):
            self.tray_icon.setIcon(QIcon(ICON_PATH))
        else:
            self.tray_icon.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon))

        self.tray_menu = QMenu()
        show_action = QAction("显示主界面", self)
        show_action.triggered.connect(self.show_window)

        self.auto_translate_action = QAction("识别后自动出译图", self)
        self.auto_translate_action.setCheckable(True)
        self.auto_translate_action.setChecked(self.auto_translate_enabled)
        self.auto_translate_action.triggered.connect(self.toggle_auto_translate)

        lang_menu_text = "翻译目标：中文 (点击切英文)" if self.target_lang == "zh-CN" else "翻译目标：英文 (点击切中文)"
        self.target_lang_action = QAction(lang_menu_text, self)
        self.target_lang_action.triggered.connect(self.toggle_target_lang)

        self.dark_mode_action = QAction("深色模式", self)
        self.dark_mode_action.setCheckable(True)
        self.dark_mode_action.setChecked(self.current_theme == "dark")
        self.dark_mode_action.triggered.connect(self.toggle_theme)

        self.autostart_action = QAction("开机自启", self)
        self.autostart_action.setCheckable(True)
        self.autostart_action.setChecked(self.check_autostart_status())
        self.autostart_action.triggered.connect(self.toggle_autostart)

        quit_action = QAction("彻底退出", self)
        quit_action.triggered.connect(self.quit_app)

        self.tray_menu.addAction(show_action)
        self.tray_menu.addSeparator()
        self.tray_menu.addAction(self.auto_translate_action)
        self.tray_menu.addAction(self.target_lang_action)
        self.tray_menu.addAction(self.dark_mode_action)
        self.tray_menu.addSeparator()
        self.tray_menu.addAction(self.autostart_action)
        self.tray_menu.addSeparator()
        self.tray_menu.addAction(quit_action)

        self.tray_icon.setContextMenu(self.tray_menu)
        self.tray_icon.activated.connect(self.on_tray_click)
        self.tray_icon.show()

        self.current_format_mode = 'smart'
        self.current_plain_text = ""
        self.has_translation = False
        self.translated_blocks_cache = []
        self.translated_pixmap = None

        self.setup_ui()
        self.current_pixmap = None
        self.current_ocr_data = []

        self.signaler.result_ready.connect(self.update_ui_with_result)

        if hasattr(self.ocr_manager, 'SetOcrResultCallback'):
            self.ocr_manager.SetOcrResultCallback(self.global_ocr_callback)

        # 延时注册热键与后台连接预热
        print("[DEBUG] 4. 计划在 1 秒后注册系统热键...")
        QTimer.singleShot(1000, self.register_global_hotkey)
        QTimer.singleShot(1500, lambda: threading.Thread(target=TranslationService.warmup_connection, daemon=True).start())

    def _init_window_geometry(self):
        """恢复用户尺寸或采用基于屏幕可用区的宽敞默认尺寸，并自动居中。"""
        default_sz = compute_comfortable_window_size()
        saved_w = None
        saved_h = None
        try:
            raw_w = self.settings.value("win_width")
            raw_h = self.settings.value("win_height")
            if raw_w is not None and raw_h is not None:
                saved_w = int(raw_w)
                saved_h = int(raw_h)
        except (TypeError, ValueError):
            saved_w = None
            saved_h = None

        w = saved_w if (isinstance(saved_w, int) and saved_w >= 960) else default_sz.width()
        h = saved_h if (isinstance(saved_h, int) and saved_h >= 600) else default_sz.height()

        screen = QGuiApplication.primaryScreen()
        if screen:
            avail = screen.availableGeometry()
            w = min(w, max(960, avail.width() - 24))
            h = min(h, max(600, avail.height() - 24))
            self.resize(w, h)
            x = avail.x() + (avail.width() - w) // 2
            y = avail.y() + (avail.height() - h) // 2
            self.move(x, y)
        else:
            self.resize(w, h)

    def register_global_hotkey(self):
        print("[DEBUG] 5. 定时器触发，开始注册热键...")
        try:
            # 此时因为设置了 WA_NativeWindow，winId 一定存在且有效
            hwnd = int(self.winId())
            print(f"[DEBUG] 成功获取窗口句柄: {hwnd}")
            
            # 注册热键 (无需 showMinimized)
            result = user32.RegisterHotKey(ctypes.c_void_p(hwnd), HOTKEY_ID, MOD_ALT, VK_A)
            
            if not result:
                print("[WARNING] API返回失败: 热键可能被占用或句柄无效")
            else:
                print("[SUCCESS] 系统级热键 Alt+A 注册成功! (过滤器模式)")
                
        except Exception as e:
            print(f"[ERROR] RegisterHotKey 调用崩溃: {e}")

    def set_selector_reference(self, selector):
        self.selector = selector

    def setup_ui(self):
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # 上半区：左原图画布 | 右文字/图片译文画布（1:1 齐平对照，零多余顶底栏）
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setObjectName("mainSplitter")
        self.splitter.setHandleWidth(1)
        self.splitter.setChildrenCollapsible(False)

        self.image_label = AutoScalableLabel()
        self.image_label.set_mode_hint("原图")

        self.right_pane = QWidget()
        self.right_pane.setObjectName("rightPane")
        right_layout = QVBoxLayout(self.right_pane)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(0)

        self.text_edit = QTextEdit()
        self.text_edit.setObjectName("ocrTextEdit")
        self.text_edit.setPlaceholderText("等待识别...")
        self.text_edit.setFrameShape(QFrame.Shape.NoFrame)
        self.text_edit.setTabStopDistance(QFontMetrics(self.text_edit.font()).horizontalAdvance(' ') * 8)

        self.trans_image_label = AutoScalableLabel()
        self.trans_image_label.set_mode_hint("图片译文")
        self.trans_image_label.hide()

        right_layout.addWidget(self.text_edit, 1)
        right_layout.addWidget(self.trans_image_label, 1)

        self.splitter.addWidget(self.image_label)
        self.splitter.addWidget(self.right_pane)
        self.splitter.setStretchFactor(0, 1)
        self.splitter.setStretchFactor(1, 1)
        half_w = max(480, self.width() // 2)
        self.splitter.setSizes([half_w, half_w])
        root_layout.addWidget(self.splitter, 1)

        self.bottom_divider = QFrame()
        self.bottom_divider.setObjectName("hDivider")
        self.bottom_divider.setFixedHeight(1)
        root_layout.addWidget(self.bottom_divider)

        # 底部唯一居中 Apple 风格胶囊主按钮（去除多余按钮，保留 Ctrl+S 保存 / Ctrl+T 切文字）
        self.bottom_bar = QWidget()
        self.bottom_bar.setObjectName("bottomBar")
        btn_layout = QHBoxLayout(self.bottom_bar)
        btn_layout.setContentsMargins(20, 14, 20, 18)
        btn_layout.setSpacing(0)

        self.copy_img_btn = QPushButton("复制图片并隐藏")
        self.copy_img_btn.setObjectName("applePillBtn")
        self.copy_img_btn.setFixedHeight(44)
        self.copy_img_btn.setMinimumWidth(216)
        self.copy_img_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.copy_img_btn.setToolTip("复制当前右侧展示内容对应图片并隐藏释放内存（Ctrl+S 保存图片，Ctrl+T 切换文字/译图）")
        self.copy_img_btn.clicked.connect(self.copy_image_action)

        self._pill_shadow = QGraphicsDropShadowEffect(self.copy_img_btn)
        self._pill_shadow.setBlurRadius(20)
        self._pill_shadow.setOffset(0, 6)
        self.copy_img_btn.setGraphicsEffect(self._pill_shadow)

        btn_layout.addStretch(1)
        btn_layout.addWidget(self.copy_img_btn)
        btn_layout.addStretch(1)
        root_layout.addWidget(self.bottom_bar)

        self.apply_theme(self.current_theme, rerender=False)

    def toggle_theme(self):
        next_theme = "dark" if self.current_theme == "light" else "light"
        self.apply_theme(next_theme, rerender=True)

    def apply_theme(self, theme_name: str, rerender: bool = True):
        if theme_name not in UI_THEMES:
            theme_name = "light"
        self.current_theme = theme_name
        self.settings.setValue("theme", theme_name)
        is_dark = (theme_name == "dark")
        t = UI_THEMES[theme_name]

        if hasattr(self, 'dark_mode_action'):
            self.dark_mode_action.setChecked(is_dark)

        self.setStyleSheet(f"""
            QWidget {{
                font-family: 'Segoe UI Variable', 'Segoe UI', 'Microsoft YaHei UI', sans-serif;
                color: {t['text_primary']};
            }}
            ResultWindow, QWidget#bottomBar {{
                background-color: {t['win_bg']};
            }}
            QWidget#rightPane {{
                background-color: {t['surface']};
            }}
            QSplitter#mainSplitter::handle {{
                background-color: {t['border_subtle']};
            }}
            QFrame#hDivider {{
                background-color: {t['border_subtle']};
                border: none;
            }}
            QPushButton#applePillBtn {{
                background-color: {t['accent']};
                border: 1px solid rgba(255, 255, 255, 0.22);
                border-radius: 22px;
                color: #FFFFFF;
                font-size: 14px;
                font-weight: 600;
                padding: 0 28px;
            }}
            QPushButton#applePillBtn:hover:enabled {{
                background-color: {t['accent_hover']};
            }}
            QPushButton#applePillBtn:pressed:enabled {{
                background-color: {t['accent_active']};
            }}
            QTextEdit#ocrTextEdit {{
                background-color: {t['surface']};
                color: {t['text_primary']};
                border: none;
                padding: 24px 28px;
                font-size: 18px;
                selection-background-color: {t['accent_tint']};
            }}
            QScrollBar:vertical {{
                background: transparent;
                width: 8px;
                margin: 6px 2px 6px 0;
            }}
            QScrollBar::handle:vertical {{
                background: {t['scrollbar_thumb']};
                border-radius: 4px;
                min-height: 28px;
            }}
            QScrollBar::handle:vertical:hover {{
                background: {t['scrollbar_hover']};
            }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
                height: 0;
                background: transparent;
            }}
        """)

        if hasattr(self, '_pill_shadow'):
            self._pill_shadow.setColor(t['accent_shadow'])

        self.image_label.set_theme(t)
        self.trans_image_label.set_theme(t)
        self._refresh_icons()

        if self.testAttribute(Qt.WidgetAttribute.WA_WState_Created):
            try:
                apply_win11_titlebar_theme(int(self.winId()), is_dark)
            except Exception:
                pass

        if rerender and self.current_ocr_data:
            self.apply_current_format(copy_clipboard=False)

    def _refresh_icons(self):
        self.copy_img_btn.setIcon(make_vector_icon("image", "#FFFFFF", 16))
        self.copy_img_btn.setIconSize(QSize(16, 16))

    def enter_light_mode(self):
        """深度清理内存"""
        self._translate_req_id += 1
        with self._pending_lock:
            self._pending_translations.clear()
        self._is_translating = False
        self.translated_paragraphs = []
        self.text_edit.clear()
        self.image_label.clear_canvas()
        self.image_label.set_mode_hint("原图")
        self.trans_image_label.clear_canvas()
        self.trans_image_label.set_mode_hint("图片译文")
        self.trans_image_label.hide()
        self.text_edit.show()
        self.current_pixmap = None
        self.current_ocr_data = []
        self.current_plain_text = ""
        self.current_format_mode = 'smart'
        self.has_translation = False
        self.translated_blocks_cache = []
        self.translated_pixmap = None

        if self.selector:
            self.selector.clear_memory()

        self.hide()
        gc.collect()
        self.tray_icon.showMessage("OCRCO", "进入静默模式", QSystemTrayIcon.MessageIcon.Information, 500)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.isVisible() and not self.isMinimized() and not self.isMaximized():
            self.settings.setValue("win_width", self.width())
            self.settings.setValue("win_height", self.height())

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.enter_light_mode()
        elif event.modifiers() == Qt.KeyboardModifier.ControlModifier and event.key() == Qt.Key.Key_S:
            self.save_image_action()
        elif event.modifiers() == Qt.KeyboardModifier.ControlModifier and event.key() == Qt.Key.Key_T:
            self.translate_overlay_action()
        else:
            super().keyPressEvent(event)
    def closeEvent(self, event):
        self.enter_light_mode(); event.ignore()
    @staticmethod
    def get_startup_shortcut_path():
        appdata = os.environ.get('APPDATA', '')
        if not appdata:
            return ""
        return os.path.join(appdata, r"Microsoft\Windows\Start Menu\Programs\Startup", f"{APP_NAME}.lnk")

    def get_run_key(self, write=False):
        access = winreg.KEY_ALL_ACCESS if write else winreg.KEY_READ
        return winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0, access)

    def get_app_paths(self):
        if getattr(sys, 'frozen', False):
            exe_path = sys.executable
            work_dir = os.path.dirname(exe_path)
            cmd = f'"{exe_path}"'
        else:
            main_script = os.path.abspath(__file__)
            work_dir = os.path.dirname(main_script)
            py_exe = sys.executable
            pyw_exe = os.path.join(os.path.dirname(py_exe), "pythonw.exe")
            exe_to_use = pyw_exe if os.path.exists(pyw_exe) else py_exe
            cmd = f'"{exe_to_use}" "{main_script}"'
            exe_path = exe_to_use
        return exe_path, work_dir, cmd

    def check_autostart_status(self):
        # 1. 优先检查注册表 Run 项（主流标准自启位置）
        try:
            key = self.get_run_key(write=False)
            winreg.QueryValueEx(key, APP_NAME)
            winreg.CloseKey(key)
            return True
        except Exception:
            pass
        # 2. 备选检查启动文件夹快捷方式
        lnk_path = self.get_startup_shortcut_path()
        if lnk_path and os.path.exists(lnk_path):
            return True
        return False

    def toggle_autostart(self):
        is_checked = self.autostart_action.isChecked()
        lnk_path = self.get_startup_shortcut_path()
        exe_path, work_dir, cmd = self.get_app_paths()

        if is_checked:
            # 开启开机自启：采用单通道注册规范（优先注册表 Run 项，若失败则降级到快捷方式）
            reg_success = False
            try:
                key = self.get_run_key(write=True)
                winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, cmd)
                winreg.CloseKey(key)
                reg_success = True
                # 注册表写入成功后，确保清理多余快捷方式，避免 Windows 设置中重复出现两个自启项
                if lnk_path and os.path.exists(lnk_path):
                    try:
                        os.remove(lnk_path)
                    except Exception:
                        pass
            except Exception as e:
                print(f"[WARN] 写入注册表自启失败，尝试回退快捷方式模式: {e}")

            if not reg_success and lnk_path:
                try:
                    ps_cmd = (
                        f"$w = New-Object -ComObject WScript.Shell;"
                        f"$s = $w.CreateShortcut('{lnk_path}');"
                        f"$s.TargetPath = '{exe_path}';"
                        f"$s.WorkingDirectory = '{work_dir}';"
                        f"$s.Description = '{APP_NAME} - 智能截图识别';"
                    )
                    if not getattr(sys, 'frozen', False):
                        main_script = os.path.abspath(__file__)
                        ps_cmd += f"$s.Arguments = '\"{main_script}\"';"
                    ps_cmd += "$s.Save()"
                    subprocess.run(
                        ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps_cmd],
                        capture_output=True,
                        creationflags=0x08000000 if hasattr(subprocess, 'CREATE_NO_WINDOW') else 0
                    )
                except Exception as e:
                    print(f"[WARN] 创建自启快捷方式失败: {e}")

            self.tray_icon.showMessage("OCRCO", "已开启开机自启动！\n（已加入 Windows 启动项）", QSystemTrayIcon.MessageIcon.Information, 1500)
        else:
            # 关闭自启动：双重清理，确保彻底注销
            if lnk_path and os.path.exists(lnk_path):
                try:
                    os.remove(lnk_path)
                except Exception:
                    pass

            try:
                key = self.get_run_key(write=True)
                winreg.DeleteValue(key, APP_NAME)
                winreg.CloseKey(key)
            except Exception:
                pass

            self.tray_icon.showMessage("OCRCO", "已关闭开机自启动", QSystemTrayIcon.MessageIcon.Information, 1000)
    def show_window(self):
        screen = QGuiApplication.primaryScreen()
        if screen:
            avail = screen.availableGeometry()
            if not avail.intersects(self.frameGeometry()):
                x = avail.x() + max(0, (avail.width() - self.width()) // 2)
                y = avail.y() + max(0, (avail.height() - self.height()) // 2)
                self.move(x, y)
        self.showNormal()
        self.activateWindow()
        self.setFocus()
        try:
            apply_win11_titlebar_theme(int(self.winId()), self.current_theme == "dark")
        except Exception:
            pass
    def quit_app(self): QApplication.quit()
    def on_tray_click(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.Trigger: self.show_window()

    def process_ocr(self, pixmap, clean_pixmap=None):
        self._translate_req_id += 1
        with self._pending_lock:
            self._pending_translations.clear()
        self._is_translating = False
        self.translated_paragraphs = []
        self.current_pixmap = pixmap
        self.image_label.set_mode_hint("原图")
        self.image_label.set_custom_pixmap(pixmap)

        self.trans_image_label.clear_canvas()
        self.trans_image_label.set_mode_hint("图片译文")
        self.trans_image_label.hide()
        self.text_edit.show()
        self.text_edit.setHtml("")
        self.text_edit.setPlaceholderText("正在识别中...")
        self.has_translation = False
        self.translated_blocks_cache = []
        self.translated_pixmap = None
        self.show_window()
        
        target_ocr_pixmap = clean_pixmap if (clean_pixmap and not clean_pixmap.isNull()) else pixmap
        temp_path = os.path.join(APP_PATH, "temp_ocr.png")
        target_ocr_pixmap.save(temp_path)

        try:
            self.ocr_manager.DoOCRTask(temp_path)
        except Exception as e:
            self.text_edit.setPlainText(f"引擎调用异常: {e}")

    def global_ocr_callback(self, img_path, results):
        try:
            self.current_ocr_data = []
            if isinstance(results, dict):
                if 'ocrResult' in results:
                    self.current_ocr_data = results['ocrResult']
                elif 'ocr_response' in results:
                    self.current_ocr_data = results['ocr_response']
            
            if self.current_ocr_data:
                all_text = ''.join(str(b.get('text', '')) for b in self.current_ocr_data)
                clean_text = all_text.strip()
                if len(clean_text) < 2 and not re.search(r'[\u4e00-\u9fa5a-zA-Z0-9]', clean_text):
                    self.signaler.result_ready.emit("") 
                else:
                    self.signaler.result_ready.emit("APPLY_FORMAT")
            else:
                self.signaler.result_ready.emit("未检测到有效文字") 
                
        except Exception as e:
            self.signaler.result_ready.emit(f"解析错误: {e}")

    def toggle_auto_translate(self):
        self.auto_translate_enabled = self.auto_translate_action.isChecked()
        self.settings.setValue("auto_translate", self.auto_translate_enabled)
        tip = "已开启：识别外文后自动在右侧生成图片译文" if self.auto_translate_enabled else "已关闭：仅识别文字，需手动点击图片翻译"
        self.tray_icon.showMessage("OCRCO", tip, QSystemTrayIcon.MessageIcon.Information, 1000)

    def _should_auto_translate(self, text: str) -> bool:
        if not text or not text.strip():
            return False
        if self.target_lang == 'zh-CN':
            # 目标为中文时，至少包含 2 个拉丁字母或日/韩字符才自动触发翻译
            return len(re.findall(r'[A-Za-z\u3040-\u30ff\uac00-\ud7af]', text)) >= 2
        if self.target_lang == 'en':
            return bool(re.search(r'[\u4e00-\u9fff]', text))
        return False

    def update_ui_with_result(self, text):
        try:
            if text == "APPLY_FORMAT":
                self.apply_current_format()
                if self.auto_translate_enabled and self._should_auto_translate(self.current_plain_text):
                    self.translate_overlay_action()
                return
            elif text.startswith("PAINT_OVERLAY:"):
                rest = text.split(":", 1)[1]
                req_str, engine_info = (rest.split(":", 1) + [""])[:2]
                req_id_int = int(req_str)
                if req_id_int != self._translate_req_id:
                    with self._pending_lock:
                        self._pending_translations.pop(req_id_int, None)
                    return
                self._is_translating = False
                self.paint_translation_overlay(engine_info, req_id=req_id_int)
                return
            elif text.startswith("TRANSLATE_FAILED:"):
                rest = text.split(":", 1)[1]
                if ":" in rest and rest.split(":", 1)[0].isdigit():
                    req_str, error_msg = rest.split(":", 1)
                    if int(req_str) != self._translate_req_id:
                        return
                else:
                    error_msg = rest
                self._is_translating = False
                self.handle_translation_failed(error_msg)
                return
            self.update_text(text)
        except Exception as e:
            print(f"[ERROR] update_ui_with_result error: {e}")
            traceback.print_exc()

    def toggle_target_lang(self):
        if self.target_lang == 'zh-CN':
            self.target_lang = 'en'
            self.target_lang_action.setText("翻译目标：英文 (点击切中文)")
            self.tray_icon.showMessage("OCRCO", "翻译目标已切换为：英文", QSystemTrayIcon.MessageIcon.Information, 800)
        else:
            self.target_lang = 'zh-CN'
            self.target_lang_action.setText("翻译目标：中文 (点击切英文)")
            self.tray_icon.showMessage("OCRCO", "翻译目标已切换为：中文", QSystemTrayIcon.MessageIcon.Information, 800)

        self.settings.setValue("target_lang", self.target_lang)

        # 若已有翻译结果或当前显示译图，自动以新目标语言重新翻译
        if (self.has_translation or self.trans_image_label.isVisible() or self._is_translating) and self.current_ocr_data:
            self._translate_req_id += 1
            with self._pending_lock:
                self._pending_translations.clear()
            self._is_translating = False
            self.translated_paragraphs = []
            self.has_translation = False
            self.translated_blocks_cache = []
            self.translated_pixmap = None
            self.trans_image_label.clear_canvas()
            self.trans_image_label.hide()
            self.text_edit.show()
            self.translate_overlay_action()

    def apply_current_format(self, copy_clipboard=True):
        is_dark = (self.current_theme == "dark")
        if not self.current_ocr_data:
            self.text_edit.setHtml("")
            self.text_edit.setPlaceholderText("未识别到文字 (已过滤杂讯)")
            return

        plain_text, html_content = LayoutFormatter.format_blocks(
            self.current_ocr_data,
            mode=self.current_format_mode,
            dark=is_dark,
        )
        self.current_plain_text = plain_text
        self.text_edit.setHtml(html_content)

        if copy_clipboard and plain_text.strip():
            QApplication.clipboard().setText(plain_text)

    def update_text(self, text):
        if not text:
            self.text_edit.setHtml("")
            self.text_edit.setPlaceholderText("未识别到文字 (已过滤杂讯)")
            return

        html_content = LayoutFormatter.to_html_plain(text, dark=(self.current_theme == "dark"))
        self.text_edit.setHtml(html_content)
        if "未检测到" not in text and "正在识别" not in text:
            QApplication.clipboard().setText(text)

    def copy_image_action(self):
        trans_pm = self.trans_image_label.get_pixmap()
        target_pixmap = trans_pm if (self.trans_image_label.isVisible() and trans_pm) else self.current_pixmap

        if target_pixmap:
            QApplication.clipboard().setPixmap(target_pixmap)
            self.enter_light_mode()

    def save_image_action(self):
        trans_pm = self.trans_image_label.get_pixmap()
        target_pixmap = trans_pm if (self.trans_image_label.isVisible() and trans_pm) else self.current_pixmap

        if target_pixmap:
            path, _ = QFileDialog.getSaveFileName(self, "保存图片", "OCR.png", "PNG (*.png)")
            if path:
                target_pixmap.save(path)

    def translate_overlay_action(self):
        # 左侧永远保留原图；已翻译时在右侧面板切换【图片译文】和【排版文字】(快捷键 Ctrl+T)
        if self.has_translation and self.translated_pixmap:
            if self.trans_image_label.isVisible():
                self.trans_image_label.hide()
                self.text_edit.show()
            else:
                self.text_edit.hide()
                self.trans_image_label.show()
            return

        if not self.current_ocr_data:
            self.tray_icon.showMessage("OCRCO", "没有识别到有效文字，无法进行翻译", QSystemTrayIcon.MessageIcon.Warning, 1500)
            return

        if self._is_translating:
            return

        self._translate_req_id += 1
        req_id = self._translate_req_id
        self._is_translating = True
        ocr_snapshot = list(self.current_ocr_data)
        target_lang_snapshot = self.target_lang

        self.trans_image_label.set_mode_hint("正在翻译...")
        threading.Thread(
            target=self.do_translate_overlay_thread,
            args=(req_id, ocr_snapshot, target_lang_snapshot),
            daemon=True,
        ).start()

    def do_translate_overlay_thread(self, req_id, ocr_data_snapshot, target_lang):
        try:
            paragraphs = LayoutFormatter.extract_paragraphs(ocr_data_snapshot)
            if not paragraphs:
                self.signaler.result_ready.emit(f"TRANSLATE_FAILED:{req_id}:未检测到有效坐标文本")
                return

            texts_to_trans = [p['text'] for p in paragraphs]
            translated_results, engine_used = TranslationService.translate_texts(texts_to_trans, to_lang=target_lang)

            translated_list = []
            for i, p in enumerate(paragraphs):
                trans_text = translated_results[i].strip() if i < len(translated_results) else p['text']
                translated_list.append({
                    'text': trans_text,
                    'location': p['location'],
                    'lines': p['lines'],
                    'avg_height': p.get('avg_height', 20),
                    'align': p.get('align', 'left')
                })
            with self._pending_lock:
                if req_id != self._translate_req_id:
                    return
                self._pending_translations[req_id] = translated_list
            self.signaler.result_ready.emit(f"PAINT_OVERLAY:{req_id}:{engine_used}")

        except Exception as e:
            self.signaler.result_ready.emit(f"TRANSLATE_FAILED:{req_id}:{e}")

    def handle_translation_failed(self, error_msg):
        self.trans_image_label.set_mode_hint("图片译文")
        self.tray_icon.showMessage("翻译未完成", error_msg, QSystemTrayIcon.MessageIcon.Warning, 4500)

    @staticmethod
    def _sample_median_bg_color(src_image, img_w, img_h, x, y, r, b, pad_x, pad_top, pad_bottom):
        """在扩边框外围采样 8 个背景像素并按 RGB 分别取中位数，避免采到字母笔划或单点噪点。"""
        sx1 = max(0, x - pad_x - 4)
        sx2 = min(img_w - 1, r + pad_x + 4)
        sy1 = max(0, y - pad_top - 4)
        sy2 = min(img_h - 1, b + pad_bottom + 4)
        mid_x = max(0, min(img_w - 1, (x + r) // 2))
        mid_y = max(0, min(img_h - 1, (y + b) // 2))

        pts = [
            (sx1, mid_y), (sx1, sy1), (sx1, sy2),
            (sx2, mid_y), (sx2, sy1), (sx2, sy2),
            (mid_x, sy1), (mid_x, sy2),
        ]
        rs, gs, bs = [], [], []
        for px, py in pts:
            c = src_image.pixelColor(int(px), int(py))
            rs.append(c.red())
            gs.append(c.green())
            bs.append(c.blue())
        rs.sort()
        gs.sort()
        bs.sort()
        mid = len(rs) // 2
        return QColor(rs[mid], gs[mid], bs[mid])

    def paint_translation_overlay(self, engine_info="", req_id=None):
        if not self.current_pixmap or self.current_pixmap.isNull():
            return

        if req_id is not None:
            with self._pending_lock:
                target_paras = self._pending_translations.pop(req_id, None)
            if target_paras is None:
                return
            self.translated_paragraphs = target_paras
            self.translated_blocks_cache = target_paras
        else:
            target_paras = self.translated_paragraphs or self.translated_blocks_cache
            if not target_paras:
                return

        src_image = self.current_pixmap.toImage()
        img_w, img_h = src_image.width(), src_image.height()

        # 收集每个段落的原始坐标与中位数背景色（必须在原图上采样）
        render_items = []
        line_heights = []
        for item in target_paras:
            loc = item.get('location') or item.get('rect') or {}
            text = item.get('text', '').strip()
            if not text:
                continue

            x = int(safe_float(loc.get('left'), 0))
            y = int(safe_float(loc.get('top'), 0))
            r = int(safe_float(loc.get('right'), x))
            b = int(safe_float(loc.get('bottom'), y))
            w = max(1, r - x)
            h = max(1, b - y)

            lines = item.get('lines', [])
            orig_line_h = max(12.0, safe_float(item.get('avg_height'), h / max(1, len(lines))))
            line_heights.append(orig_line_h)
            pad_x = max(4, min(8, int(orig_line_h * 0.18)))
            pad_top = max(3, min(7, int(orig_line_h * 0.15)))
            pad_bottom = max(5, min(10, int(orig_line_h * 0.28)))

            bg_color = self._sample_median_bg_color(src_image, img_w, img_h, x, y, r, b, pad_x, pad_top, pad_bottom)
            render_items.append({
                'item': item,
                'text': text,
                'x': x,
                'y': y,
                'r': r,
                'b': b,
                'w': w,
                'h': h,
                'cy': (y + b) / 2.0,
                'cx': (x + r) / 2.0,
                'lines': lines,
                'orig_line_h': orig_line_h,
                'pad_x': pad_x,
                'pad_top': pad_top,
                'pad_bottom': pad_bottom,
                'bg_color': bg_color,
            })

        # 小字或窄图启用最高 2x 高清画布渲染，并限制超大分辨率图的内存膨胀
        med_line_h = sorted(line_heights)[len(line_heights) // 2] if line_heights else 24.0
        want_hi_res = (med_line_h < 24.0 or img_w < 960)
        if want_hi_res and img_w > 0 and img_h > 0:
            max_side_scale = 2600.0 / float(max(img_w, img_h))
            max_area_scale = math.sqrt((2600.0 * 1600.0) / float(img_w * img_h))
            render_scale = min(2.0, max_side_scale, max_area_scale)
            if render_scale < 1.15:
                render_scale = 1.0
        else:
            render_scale = 1.0
        if render_scale > 1.0:
            new_pixmap = self.current_pixmap.scaled(
                int(round(img_w * render_scale)),
                int(round(img_h * render_scale)),
                Qt.AspectRatioMode.IgnoreAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        else:
            new_pixmap = self.current_pixmap.copy()

        canvas_w, canvas_h = new_pixmap.width(), new_pixmap.height()
        painter = QPainter(new_pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)

        def sc(val):
            return int(round(val * render_scale))

        # 阶段一：全量擦除原文字区域（含下伸部与 2x 缩放补偿）
        for ri in render_items:
            bg_color = ri['bg_color']
            px, pt, pb = sc(ri['pad_x']), sc(ri['pad_top']), sc(ri['pad_bottom'])
            for l_info in ri['lines']:
                lx = max(0, sc(safe_float(l_info.get('left'), ri['x'])) - px)
                ly = max(0, sc(safe_float(l_info.get('top'), ri['y'])) - pt)
                lw_raw = sc(safe_float(l_info.get('width'), ri['w']))
                lh_raw = sc(safe_float(l_info.get('height'), ri['h']))
                lw = min(canvas_w - lx, lw_raw + px * 2)
                lh = min(canvas_h - ly, lh_raw + pt + pb)
                painter.fillRect(QRect(lx, ly, lw, lh), bg_color)

            # 仅多行合并段落对整体外框覆平（单行项已由行框精确擦除，避免侵蚀紧凑按钮边框）
            if len(ri['lines']) > 1 or not ri['lines']:
                bg_x = max(0, sc(ri['x']) - px)
                bg_y = max(0, sc(ri['y']) - pt)
                bg_w = min(canvas_w - bg_x, sc(ri['w']) + px * 2)
                bg_h = min(canvas_h - bg_y, sc(ri['h']) + pt + pb)
                painter.fillRect(QRect(bg_x, bg_y, bg_w, bg_h), bg_color)

        # 二次覆平原始 OCR 块：跳过已被阶段一覆盖的块，仅对真正游离的噪声块就地采样背景色擦除
        if self.current_ocr_data:
            def _rect_covered_ratio(ax1, ay1, ax2, ay2, bx1, by1, bx2, by2, area):
                iw = min(ax2, bx2) - max(ax1, bx1)
                ih = min(ay2, by2) - max(ay1, by1)
                return (iw * ih) / area if (iw > 0 and ih > 0) else 0.0

            for b_raw in self.current_ocr_data:
                if not isinstance(b_raw, dict):
                    continue
                b_loc = b_raw.get('location')
                if not isinstance(b_loc, dict):
                    continue
                bx1 = safe_float(b_loc.get('left'), 0)
                by1 = safe_float(b_loc.get('top'), 0)
                bx2 = safe_float(b_loc.get('right'), bx1)
                by2 = safe_float(b_loc.get('bottom'), by1)
                bw_raw = max(1.0, bx2 - bx1)
                bh_raw = max(1.0, by2 - by1)
                b_area = bw_raw * bh_raw

                already_covered = False
                for ri in render_items:
                    if len(ri['lines']) > 1 or not ri['lines']:
                        if _rect_covered_ratio(bx1, by1, bx2, by2, ri['x'], ri['y'], ri['r'], ri['b'], b_area) >= 0.5:
                            already_covered = True
                            break
                    for l_info in ri['lines']:
                        lx1 = safe_float(l_info.get('left'), ri['x'])
                        ly1 = safe_float(l_info.get('top'), ri['y'])
                        lx2 = safe_float(l_info.get('right'), lx1 + safe_float(l_info.get('width'), ri['w']))
                        ly2 = safe_float(l_info.get('bottom'), ly1 + safe_float(l_info.get('height'), ri['h']))
                        if _rect_covered_ratio(bx1, by1, bx2, by2, lx1, ly1, lx2, ly2, b_area) >= 0.5:
                            already_covered = True
                            break
                    if already_covered:
                        break

                if already_covered:
                    continue

                b_h = max(12.0, bh_raw)
                b_pad_x = max(2, min(6, int(b_h * 0.16)))
                b_pad_top = max(2, min(5, int(b_h * 0.14)))
                b_pad_bottom = max(3, min(7, int(b_h * 0.24)))
                b_bg = self._sample_median_bg_color(
                    src_image, img_w, img_h,
                    int(bx1), int(by1), int(bx2), int(by2),
                    b_pad_x, b_pad_top, b_pad_bottom,
                )
                px, pt, pb = sc(b_pad_x), sc(b_pad_top), sc(b_pad_bottom)
                ex = max(0, sc(bx1) - px)
                ey = max(0, sc(by1) - pt)
                ew = min(canvas_w - ex, sc(bw_raw) + px * 2)
                eh = min(canvas_h - ey, sc(bh_raw) + pt + pb)
                painter.fillRect(QRect(ex, ey, ew, eh), b_bg)

        def _doc_line_count(doc_obj: QTextDocument) -> int:
            _ = doc_obj.size()
            total = 0
            blk = doc_obj.begin()
            while blk.isValid():
                lay = blk.layout()
                if lay is not None and lay.lineCount() > 0:
                    total += lay.lineCount()
                else:
                    total += 1
                blk = blk.next()
            return max(1, total)

        # 阶段二：用 QTextDocument 富文本渲染译文（真实行数检测防误缩 + 标题字号层级 + 居中对齐）
        for idx, ri in enumerate(render_items):
            bg_color = ri['bg_color']
            text = ri['text']
            x_s, y_s, w_s, h_s = sc(ri['x']), sc(ri['y']), max(40, sc(ri['w'])), sc(ri['h'])
            orig_lh = ri['orig_line_h']
            orig_lh_s = orig_lh * render_scale
            pb_s = sc(ri['pad_bottom'])
            is_single_line = (len(ri['lines']) <= 1)

            text_hex = "#FFFFFF" if bg_color.lightness() < 128 else "#181A1F"
            escaped_txt = (
                text.replace('&', '&amp;')
                .replace('<', '&lt;')
                .replace('>', '&gt;')
                .replace('\n', '<br>')
            )
            align_css = "center" if ri['item'].get('align') == 'center' else "left"
            if is_single_line and align_css != "center" and ri['w'] < img_w * 0.82:
                has_row_peer = any(
                    j != idx and min(ri['b'], other['b']) > max(ri['y'], other['y']) - orig_lh * 0.4
                    for j, other in enumerate(render_items)
                )
                if not has_row_peer and abs(ri['cx'] - img_w / 2.0) <= max(20.0, img_w * 0.06):
                    align_css = "center"

            is_heading = is_single_line and (orig_lh >= max(26.0, med_line_h * 1.25))
            font_weight = 600 if is_heading else 500

            # 统一字号基准：大标题保持 0.85x 原高、上限放宽到 56px；正文/小字保持清晰舒适
            if is_heading:
                target_logical_px = orig_lh * 0.85
            elif orig_lh >= 18.0:
                target_logical_px = orig_lh * 0.80
            else:
                target_logical_px = max(orig_lh * 0.86, min(14.5, orig_lh * 1.02))
            target_logical_px = max(12.0, min(56.0, target_logical_px))
            font_px = int(round(target_logical_px * render_scale))
            min_font_px = max(11, int(round(11 * render_scale)))
            line_height_pct = 115 if is_single_line else 140

            def build_doc_html(px_size: int) -> str:
                return (
                    f'<div style="font-family: \'Segoe UI Variable\', \'Microsoft YaHei UI\', sans-serif; '
                    f'font-size: {px_size}px; font-weight: {font_weight}; line-height: {line_height_pct}%; '
                    f'color: {text_hex}; text-align: {align_css};">{escaped_txt}</div>'
                )

            draw_x_s = float(x_s)
            text_w_s = float(w_s)
            doc = QTextDocument()
            doc.setDocumentMargin(0)
            doc.setTextWidth(text_w_s)
            doc.setHtml(build_doc_html(font_px))

            if is_single_line:
                if _doc_line_count(doc) > 1:
                    left_bound = float(sc(8))
                    right_bound = float(canvas_w - sc(8))
                    ri_top_s, ri_bot_s = float(y_s), float(y_s + h_s)
                    ri_cx = float(x_s) + float(w_s) / 2.0
                    for j, other in enumerate(render_items):
                        if j == idx:
                            continue
                        oy1 = float(sc(other['y']))
                        oy2 = float(sc(other['b']))
                        if min(ri_bot_s, oy2) > max(ri_top_s, oy1) - orig_lh_s * 0.4:
                            ox1 = float(sc(other['x']))
                            ox2 = float(sc(other['r']))
                            if ox1 >= x_s + w_s:
                                right_bound = min(right_bound, ox1 - float(sc(12)))
                            if ox2 <= x_s:
                                left_bound = max(left_bound, ox2 + float(sc(12)))
                    if align_css == "center":
                        half_room = max(float(w_s) / 2.0, min(ri_cx - left_bound, right_bound - ri_cx))
                        safe_w = min(float(w_s) * 1.35 + float(sc(16)), half_room * 2.0)
                        if safe_w > text_w_s:
                            text_w_s = safe_w
                            draw_x_s = ri_cx - text_w_s / 2.0
                    else:
                        safe_w = min(
                            float(canvas_w - x_s - sc(6)),
                            max(float(w_s), right_bound - float(x_s)),
                            float(w_s) * 1.45 + float(sc(28)),
                        )
                        if safe_w > text_w_s:
                            text_w_s = safe_w
                    doc.setTextWidth(text_w_s)
                    doc.setHtml(build_doc_html(font_px))

                while _doc_line_count(doc) > 1 and font_px > min_font_px:
                    font_px -= 1
                    doc.setHtml(build_doc_html(font_px))

                doc_h = doc.size().height()
                y_offset = (float(h_s) - doc_h) * 0.5
                max_allowed_h = max(float(h_s + pb_s), doc_h)
            else:
                max_allowed_h = float(h_s + max(pb_s, int(round(orig_lh_s * 0.50))))
                while doc.size().height() > max_allowed_h and font_px > min_font_px:
                    font_px -= 1
                    doc.setHtml(build_doc_html(font_px))

                doc_h = doc.size().height()
                y_offset = max(0.0, (float(h_s) - doc_h) * 0.35) if doc_h < h_s else 0.0

            painter.save()
            painter.translate(draw_x_s, float(y_s) + y_offset)
            pad_top_s = sc(ri['pad_top'])
            clip_top = -float(pad_top_s) - abs(y_offset)
            clip_h = max(float(max_allowed_h + pad_top_s), float(doc_h + pad_top_s * 2)) + abs(y_offset)
            painter.setClipRect(QRectF(-float(sc(4)), clip_top, float(text_w_s + sc(ri['pad_x']) + sc(8)), clip_h))
            doc.drawContents(painter)
            painter.restore()

        painter.end()
        self.translated_pixmap = new_pixmap
        # 左侧保持原图不动；译图直接显示在右侧面板，与左侧原图 1:1 并排对照
        self.trans_image_label.set_mode_hint("图片译文")
        self.trans_image_label.set_custom_pixmap(new_pixmap)
        self.text_edit.hide()
        self.trans_image_label.show()

        self.has_translation = True
        info_str = f"({engine_info})" if engine_info else ""
        target_str = "中文" if self.target_lang == 'zh-CN' else "英文"
        self.tray_icon.showMessage("OCRCO", f"翻译完成 {info_str}！\n右侧已显示{target_str}译文图片", QSystemTrayIcon.MessageIcon.Information, 1800)

class ColorButton(QPushButton):
    def __init__(self, color_hex, is_selected=False, parent=None):
        super().__init__(parent)
        self.color = QColor(color_hex)
        self.is_selected = is_selected
        self.setFixedSize(22, 22)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAutoDefault(False)
        self.setDefault(False)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.is_selected:
            painter.setPen(QPen(QColor("#3B82F6"), 1.5))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(1, 1, 20, 20)
        painter.setPen(QPen(QColor(255, 255, 255, 70), 1))
        painter.setBrush(self.color)
        painter.drawEllipse(3, 3, 16, 16)

class WidthButton(QPushButton):
    def __init__(self, width_val, dot_radius, is_selected=False, parent=None):
        super().__init__(parent)
        self.width_val = width_val
        self.dot_radius = dot_radius
        self.is_selected = is_selected
        self.setFixedSize(24, 24)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAutoDefault(False)
        self.setDefault(False)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.is_selected:
            painter.setPen(QPen(QColor("#3B82F6"), 1.3))
            painter.setBrush(QColor(59, 130, 246, 50))
            painter.drawRoundedRect(1, 1, 22, 22, 5, 5)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#E5E9F0"))
        cx, cy = self.width() / 2, self.height() / 2
        painter.drawEllipse(QPointF(cx, cy), self.dot_radius, self.dot_radius)

class ScreenshotToolbar(QWidget):
    tool_changed = pyqtSignal(str)
    color_changed = pyqtSignal(QColor)
    width_changed = pyqtSignal(int)
    undo_clicked = pyqtSignal()
    ocr_clicked = pyqtSignal()
    copy_clicked = pyqtSignal()
    save_clicked = pyqtSignal()
    close_clicked = pyqtSignal()

    COLORS = ['#EF4444', '#F59E0B', '#22C55E', '#3B82F6', '#FFFFFF', '#111318']
    WIDTHS = [(2, 2.5), (4, 4.0), (7, 5.5)]

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.active_tool = None
        self.current_color = QColor(self.COLORS[0])
        self.current_width = self.WIDTHS[1][0]
        self.color_buttons = []
        self.width_buttons = []

        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet('''
            ScreenshotToolbar {
                background-color: rgba(27, 30, 36, 0.96);
                border: 1px solid rgba(255, 255, 255, 0.14);
                border-radius: 9px;
            }
            QPushButton.toolBtn, QPushButton.actionBtn {
                background: transparent;
                color: #D8DEE9;
                border: none;
                border-radius: 6px;
                padding: 4px 10px;
                font-family: 'Segoe UI Variable', 'Microsoft YaHei UI', sans-serif;
                font-size: 12.5px;
                font-weight: 500;
            }
            QPushButton.toolBtn:hover, QPushButton.actionBtn:hover {
                background: rgba(255, 255, 255, 0.10);
                color: #FFFFFF;
            }
            QPushButton.toolBtn:checked {
                background: rgba(59, 130, 246, 0.22);
                color: #93C5FD;
                border: 1px solid rgba(59, 130, 246, 0.55);
            }
            QPushButton#ocrBtn {
                background: #2563EB;
                color: #FFFFFF;
                font-weight: 600;
                padding: 4px 13px;
                border-radius: 6px;
                font-size: 12.5px;
                border: none;
            }
            QPushButton#ocrBtn:hover {
                background: #1D4ED8;
            }
            QPushButton#copyBtn {
                background: rgba(255, 255, 255, 0.10);
                color: #FFFFFF;
                font-weight: 500;
                padding: 4px 12px;
                border-radius: 6px;
                font-size: 12.5px;
                border: 1px solid rgba(255, 255, 255, 0.14);
            }
            QPushButton#copyBtn:hover {
                background: rgba(255, 255, 255, 0.18);
            }
            QFrame.sep {
                background-color: rgba(255, 255, 255, 0.14);
                border: none;
            }
            QWidget#subBar {
                border-top: 1px solid rgba(255, 255, 255, 0.10);
            }
        ''')

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(6, 6, 6, 6)
        main_layout.setSpacing(6)

        row1 = QWidget()
        r1_layout = QHBoxLayout(row1)
        r1_layout.setContentsMargins(0, 0, 0, 0)
        r1_layout.setSpacing(4)

        self.tool_buttons = {}
        tool_defs = [
            ('arrow', '箭头', 'arrow', '箭头标注 (拖拽绘制)')
        ]

        for key, name, icon_name, tip in tool_defs:
            btn = QPushButton(name)
            btn.setProperty('class', 'toolBtn')
            btn.setCheckable(True)
            btn.setFixedHeight(32)
            btn.setIcon(make_vector_icon(icon_name, '#D8DEE9', 14))
            btn.setIconSize(QSize(14, 14))
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setToolTip(tip)
            btn.clicked.connect(lambda checked, k=key: self.on_tool_clicked(k, checked))
            r1_layout.addWidget(btn)
            self.tool_buttons[key] = btn

        self.undo_btn = QPushButton('撤销')
        self.undo_btn.setProperty('class', 'actionBtn')
        self.undo_btn.setFixedHeight(32)
        self.undo_btn.setIcon(make_vector_icon('undo', '#D8DEE9', 14))
        self.undo_btn.setIconSize(QSize(14, 14))
        self.undo_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.undo_btn.setToolTip('撤销上一步操作 (Ctrl+Z)')
        self.undo_btn.clicked.connect(self.undo_clicked.emit)
        r1_layout.addWidget(self.undo_btn)

        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.VLine)
        sep.setProperty('class', 'sep')
        sep.setFixedSize(1, 18)
        r1_layout.addWidget(sep)

        self.ocr_btn = QPushButton('识别文字  Ctrl')
        self.ocr_btn.setObjectName('ocrBtn')
        self.ocr_btn.setFixedHeight(32)
        self.ocr_btn.setIcon(make_vector_icon('scan', '#FFFFFF', 14))
        self.ocr_btn.setIconSize(QSize(14, 14))
        self.ocr_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.ocr_btn.setToolTip('提取图片文字并打开排版/翻译面板 (快捷键: 单按Ctrl / 回车 / 双击选区)')
        self.ocr_btn.clicked.connect(self.ocr_clicked.emit)
        r1_layout.addWidget(self.ocr_btn)

        self.copy_btn = QPushButton('复制图片  空格')
        self.copy_btn.setObjectName('copyBtn')
        self.copy_btn.setFixedHeight(32)
        self.copy_btn.setIcon(make_vector_icon('copy_text', '#FFFFFF', 14))
        self.copy_btn.setIconSize(QSize(14, 14))
        self.copy_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.copy_btn.setToolTip('直接复制截图图片到剪贴板并退出 (快捷键: 空格键 / Ctrl+C)')
        self.copy_btn.clicked.connect(self.copy_clicked.emit)
        r1_layout.addWidget(self.copy_btn)

        sep2 = QFrame()
        sep2.setFrameShape(QFrame.Shape.VLine)
        sep2.setProperty('class', 'sep')
        sep2.setFixedSize(1, 18)
        r1_layout.addWidget(sep2)

        self.save_btn = QPushButton()
        self.save_btn.setProperty('class', 'actionBtn')
        self.save_btn.setFixedSize(32, 32)
        self.save_btn.setIcon(make_vector_icon('download', '#D8DEE9', 14))
        self.save_btn.setIconSize(QSize(14, 14))
        self.save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.save_btn.setToolTip('保存截图到文件')
        self.save_btn.clicked.connect(self.save_clicked.emit)
        r1_layout.addWidget(self.save_btn)

        self.close_btn = QPushButton()
        self.close_btn.setProperty('class', 'actionBtn')
        self.close_btn.setFixedSize(32, 32)
        self.close_btn.setIcon(make_vector_icon('close', '#D8DEE9', 14))
        self.close_btn.setIconSize(QSize(14, 14))
        self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_btn.setToolTip('退出截图 (Esc)')
        self.close_btn.clicked.connect(self.close_clicked.emit)
        r1_layout.addWidget(self.close_btn)

        main_layout.addWidget(row1)

        self.sub_bar = QWidget()
        self.sub_bar.setObjectName('subBar')
        sb_layout = QHBoxLayout(self.sub_bar)
        sb_layout.setContentsMargins(4, 6, 4, 2)
        sb_layout.setSpacing(6)

        for w_val, dot_r in self.WIDTHS:
            w_btn = WidthButton(w_val, dot_r, is_selected=(w_val == self.current_width))
            w_btn.clicked.connect(lambda _, w=w_val: self.set_width(w))
            sb_layout.addWidget(w_btn)
            self.width_buttons.append(w_btn)

        sep_sub = QFrame()
        sep_sub.setFrameShape(QFrame.Shape.VLine)
        sep_sub.setProperty('class', 'sep')
        sep_sub.setFixedSize(1, 16)
        sb_layout.addWidget(sep_sub)

        for c_hex in self.COLORS:
            c_btn = ColorButton(c_hex, is_selected=(c_hex == self.COLORS[0]))
            c_btn.clicked.connect(lambda _, c=c_hex: self.set_color(c))
            sb_layout.addWidget(c_btn)
            self.color_buttons.append(c_btn)

        sb_layout.addStretch()
        main_layout.addWidget(self.sub_bar)
        self.sub_bar.hide()

        for btn in self.findChildren(QPushButton):
            btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            btn.setAutoDefault(False)
            btn.setDefault(False)

    def on_tool_clicked(self, key, checked):
        if checked:
            for k, btn in self.tool_buttons.items():
                if k != key:
                    btn.setChecked(False)
            self.active_tool = key
            self.sub_bar.show()
            self.adjustSize()
        else:
            self.active_tool = None
            self.sub_bar.hide()
            self.adjustSize()
        self.tool_changed.emit(self.active_tool)

    def set_color(self, hex_val):
        self.current_color = QColor(hex_val)
        for btn in self.color_buttons:
            btn.is_selected = (btn.color == self.current_color)
            btn.update()
        self.color_changed.emit(self.current_color)

    def set_width(self, w_val):
        self.current_width = w_val
        for btn in self.width_buttons:
            btn.is_selected = (btn.width_val == w_val)
            btn.update()
        self.width_changed.emit(w_val)

    def reset_tools(self):
        for btn in self.tool_buttons.values():
            btn.setChecked(False)
        self.active_tool = None
        self.sub_bar.hide()
        self.adjustSize()

class BoxDetector:
    IGNORE_CLASSES = {
        'ThumbnailDeviceHelperWnd', 'tooltips_class32', 'DummyDWMListenerWindow',
        'EdgeUiInputTopWndClass', 'Windows.UI.Core.CoreWindow', 'ForegroundStaging',
        'XamlExplorerHostIslandWindow', 'TopLevelWindowForOverflowXamlIsland',
        'Cua.AgentCursorOverlay.default'
    }
    DESKTOP_CLASSES = {'Progman', 'WorkerW'}

    @classmethod
    def get_system_hierarchy(cls, self_hwnd=0):
        windows = []
        user32 = ctypes.windll.user32
        dwmapi = ctypes.windll.dwmapi
        DWMWA_EXTENDED_FRAME_BOUNDS = 9
        WS_EX_TRANSPARENT = 0x00000020

        def get_rect(hwnd):
            rect = wintypes.RECT()
            res = dwmapi.DwmGetWindowAttribute(hwnd, DWMWA_EXTENDED_FRAME_BOUNDS, ctypes.byref(rect), ctypes.sizeof(rect))
            if res != 0 or rect.right - rect.left <= 0:
                user32.GetWindowRect(hwnd, ctypes.byref(rect))
            return rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top

        def get_class_name(hwnd):
            buf = ctypes.create_unicode_buffer(256)
            user32.GetClassNameW(hwnd, buf, 256)
            return buf.value

        hdesk = None
        try:
            hdesk = user32.OpenDesktopW('Default', 0, False, 0x0100)
            raw_windows = []

            def enum_proc(hwnd, _):
                if hwnd == self_hwnd:
                    return True
                if user32.IsWindowVisible(hwnd) and not user32.IsIconic(hwnd):
                    ex_style = user32.GetWindowLongW(hwnd, -20)
                    if not (ex_style & WS_EX_TRANSPARENT):
                        cname = get_class_name(hwnd)
                        if cname not in cls.IGNORE_CLASSES:
                            x, y, w, h = get_rect(hwnd)
                            if w > 40 and h > 40:
                                raw_windows.append((hwnd, cname, (x, y, w, h)))
                return True

            EnumProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)(enum_proc)
            try:
                user32.EnumWindows(EnumProc, 0)
            except Exception:
                pass

            if not raw_windows and hdesk:
                user32.EnumDesktopWindows(hdesk, EnumProc, 0)

            for hwnd, cname, (x, y, w, h) in raw_windows:
                is_desktop = cname in cls.DESKTOP_CLASSES
                children = []
                if not is_desktop:
                    def child_proc(chwnd, _):
                        if user32.IsWindowVisible(chwnd):
                            cx, cy, cw, ch = get_rect(chwnd)
                            if cw >= 60 and ch >= 25 and (cw < w or ch < h):
                                children.append((cx, cy, cw, ch))
                        return True
                    c_cb = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)(child_proc)
                    try:
                        user32.EnumChildWindows(hwnd, c_cb, 0)
                    except Exception:
                        pass
                    children.sort(key=lambda c: c[2] * c[3])

                windows.append({
                    'hwnd': hwnd,
                    'class': cname,
                    'rect': (x, y, w, h),
                    'children': children,
                    'is_desktop': is_desktop
                })
        except Exception as e:
            print(f"[WARN] get_system_hierarchy error: {e}")
        finally:
            if hdesk:
                try:
                    user32.CloseDesktop(hdesk)
                except Exception:
                    pass

        return windows

    @staticmethod
    def get_visual_cards(pixmap, screen_w, screen_h):
        cards = []
        try:
            if not pixmap:
                return []
            qimg = pixmap.toImage().convertToFormat(QImage.Format.Format_Grayscale8)
            w = qimg.width()
            h = qimg.height()
            if w <= 0 or h <= 0:
                return []
            ptr = qimg.bits()
            ptr.setsize(h * qimg.bytesPerLine())
            arr = np.frombuffer(ptr, np.uint8).reshape((h, qimg.bytesPerLine()))[:, :w]

            blurred = cv2.GaussianBlur(arr, (5, 5), 0)
            edges = cv2.Canny(blurred, 40, 120)
            kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))
            closed = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, kernel)
            contours, _ = cv2.findContours(closed, cv2.RETR_TREE, cv2.CHAIN_APPROX_SIMPLE)

            for c in contours:
                bx, by, bw, bh = cv2.boundingRect(c)
                # 排除过小（文字、按钮、图标）或过大（整个屏幕）
                if bw < 100 or bh < 60:
                    continue
                if bw >= screen_w * 0.98 and bh >= screen_h * 0.98:
                    continue
                bbox_area = bw * bh
                if bbox_area < 10000:
                    continue
                aspect = bw / float(bh)
                if aspect < 0.08 or aspect > 12.0:
                    continue
                # 形状必须近似矩形，禁止非矩形噪点
                peri = cv2.arcLength(c, True)
                approx = cv2.approxPolyDP(c, 0.03 * peri, True)
                if len(approx) not in (4, 5, 6):
                    continue
                # 实心度检查：面积占比必须 >= 0.75，彻底排除稀疏文字轮廓
                area = cv2.contourArea(c)
                if (area / bbox_area) < 0.75:
                    continue
                cards.append((bx, by, bw, bh, bbox_area))

            cards.sort(key=lambda item: item[4])
        except Exception as e:
            print(f"[WARN] get_visual_cards error: {e}")
        return cards

    @classmethod
    def find_target(cls, windows, visual_cards, x, y, default_rect):
        # 1. 优先按 Win32 Z-order（从最顶层至底层窗口）匹配
        for win in windows:
            if win['is_desktop']:
                continue
            wx, wy, ww, wh = win['rect']
            if wx <= x < wx + ww and wy <= y < wy + wh:
                # 命中了当前最顶层激活窗口！
                # 优先匹配此窗口内部的大块图片/卡片视觉容器
                for vx, vy, vw, vh, _ in visual_cards:
                    if vx <= x < vx + vw and vy <= y < vy + vh:
                        if vx >= wx - 5 and vy >= wy - 5 and (vx + vw) <= (wx + ww + 5) and (vy + vh) <= (wy + wh + 5):
                            return QRect(vx, vy, vw, vh)

                # 其次匹配该窗口内的子控件/子容器（如编辑区、内容面板、工具栏）
                for cx, cy, cw, ch in win['children']:
                    if cx <= x < cx + cw and cy <= y < cy + ch:
                        return QRect(cx, cy, cw, ch)

                # 最终返回该窗口整体
                return QRect(wx, wy, ww, wh)

        # 2. 如果未命中任何有效应用窗口，检查是否有独立的规整视觉卡片
        for vx, vy, vw, vh, _ in visual_cards:
            if vx <= x < vx + vw and vy <= y < vy + vh:
                return QRect(vx, vy, vw, vh)

        # 3. 兜底返回当前鼠标所在屏幕/主屏幕矩形
        return default_rect

class ScreenshotSelector(QWidget):
    HANDLE_SIZE = 8

    def __init__(self, result_window):
        super().__init__()
        self.result_window = result_window
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, False)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._ctrl_only_pressed = False
        
        self.full_screen_pixmap = None
        self.system_windows = []
        self.visual_cards = []
        
        # State: 'HOVER', 'DRAGGING', 'SELECTED'
        self.state = 'HOVER'
        self.hover_rect = None
        self.selected_rect = None
        
        # Dragging state
        self.is_pressing = False
        self.press_pos = None
        self.current_drag_rect = None
        
        # Handle / Move state
        self.drag_mode = None  # None, 'move', 'resize'
        self.active_handle = None
        self.move_offset = None
        
        # Annotation state
        self.annotations = []
        self.active_tool = None # 'rect', 'ellipse', 'arrow', 'pen', 'text', None
        self.current_shape = None
        self.draw_color = QColor(245, 34, 45) # Red default
        self.line_width = 4                    # Medium default
        self.font_size = 15
        
        # Child widgets: Toolbar & Text Editor
        self.toolbar = ScreenshotToolbar(self)
        self.toolbar.hide()
        self.toolbar.tool_changed.connect(self.on_tool_changed)
        self.toolbar.color_changed.connect(self.on_color_changed)
        self.toolbar.width_changed.connect(self.on_width_changed)
        self.toolbar.undo_clicked.connect(self.undo_annotation)
        self.toolbar.ocr_clicked.connect(self.commit_ocr)
        self.toolbar.copy_clicked.connect(self.copy_to_clipboard)
        self.toolbar.save_clicked.connect(self.save_to_file)
        self.toolbar.close_clicked.connect(self.close_and_clear)
        
        self.text_editor = QLineEdit(self)
        self.text_editor.hide()
        self.text_editor.returnPressed.connect(self.commit_text_editor)
        self.text_editor_pos = None

    def clear_memory(self):
        self._ctrl_only_pressed = False
        self.state = 'HOVER'
        self.is_pressing = False
        self.press_pos = None
        self.current_drag_rect = None
        self.drag_mode = None
        self.active_handle = None
        self.move_offset = None
        self.full_screen_pixmap = None
        self.system_windows = []
        self.visual_cards = []
        self.annotations = []
        self.selected_rect = None
        self.hover_rect = None
        self.active_tool = None
        self.current_shape = None
        if hasattr(self, 'toolbar') and self.toolbar:
            self.toolbar.reset_tools()
            self.toolbar.hide()
        if hasattr(self, 'text_editor') and self.text_editor:
            self.text_editor.clear()
            self.text_editor.hide()

    def get_current_screen_rect(self, pos):
        for s in QGuiApplication.screens():
            if s.geometry().contains(pos):
                return s.geometry()
        return self.rect()

    def _ensure_keyboard_focus(self):
        if not self.isVisible():
            return
        if hasattr(self, 'text_editor') and self.text_editor and self.text_editor.isVisible():
            return
        self.raise_()
        self.activateWindow()
        self.setFocus(Qt.FocusReason.ActiveWindowFocusReason)
        try:
            hwnd = int(self.winId())
            if hwnd:
                user32.SetForegroundWindow(ctypes.c_void_p(hwnd))
        except Exception:
            pass

    def start_capture(self):
        if self.isVisible():
            self.hide()
            QApplication.processEvents()
        self.clear_memory()
        self._ctrl_only_pressed = False
        
        # 1. 优先获取物理屏幕和系统真实窗口层次（在截屏全屏覆盖前获取真实Z序）
        try:
            hwnd_val = int(self.winId()) if self.winId() else 0
        except Exception:
            hwnd_val = 0
            
        self.system_windows = BoxDetector.get_system_hierarchy(self_hwnd=hwnd_val)
        
        v_rect = QRect()
        for s in QGuiApplication.screens():
            v_rect = v_rect.united(s.geometry())
            
        screen = QGuiApplication.primaryScreen()
        self.full_screen_pixmap = screen.grabWindow(0, v_rect.x(), v_rect.y(), v_rect.width(), v_rect.height())
        self.setGeometry(v_rect)
        
        # 2. 提取有效的大块规整卡片/容器（完全过滤孤立文字和杂乱无序的噪点轮廓）
        self.visual_cards = BoxDetector.get_visual_cards(self.full_screen_pixmap, v_rect.width(), v_rect.height())
        
        self.state = 'HOVER'
        cursor_pos = QCursor.pos()
        target_screen_rect = self.get_current_screen_rect(cursor_pos)
        self.hover_rect = BoxDetector.find_target(
            self.system_windows,
            self.visual_cards,
            cursor_pos.x(), cursor_pos.y(),
            target_screen_rect
        )
        self.selected_rect = None
        self.annotations = []
        self.active_tool = None
        self.current_shape = None
        
        if self.toolbar:
            self.toolbar.reset_tools()
            self.toolbar.hide()
            
        self.showFullScreen()
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self._ensure_keyboard_focus()
        QTimer.singleShot(0, self._ensure_keyboard_focus)
        self.update()

    def get_handles(self):
        if not self.selected_rect or self.selected_rect.isNull():
            return {}
        r = self.selected_rect
        hs = self.HANDLE_SIZE
        half = hs // 2
        
        cx = r.center().x()
        cy = r.center().y()
        
        return {
            'TL': QRect(r.left() - half, r.top() - half, hs, hs),
            'T':  QRect(cx - half, r.top() - half, hs, hs),
            'TR': QRect(r.right() - half, r.top() - half, hs, hs),
            'R':  QRect(r.right() - half, cy - half, hs, hs),
            'BR': QRect(r.right() - half, r.bottom() - half, hs, hs),
            'B':  QRect(cx - half, r.bottom() - half, hs, hs),
            'BL': QRect(r.left() - half, r.bottom() - half, hs, hs),
            'L':  QRect(r.left() - half, cy - half, hs, hs),
        }
        
    def get_handle_at(self, pos):
        for name, rect in self.get_handles().items():
            if rect.adjusted(-3, -3, 3, 3).contains(pos):
                return name
        return None

    def get_cursor_for_handle(self, handle):
        if handle in ('TL', 'BR'):
            return Qt.CursorShape.SizeFDiagCursor
        elif handle in ('TR', 'BL'):
            return Qt.CursorShape.SizeBDiagCursor
        elif handle in ('T', 'B'):
            return Qt.CursorShape.SizeVerCursor
        elif handle in ('L', 'R'):
            return Qt.CursorShape.SizeHorCursor
        return Qt.CursorShape.ArrowCursor

    def resize_selected_rect(self, handle, pos):
        r = QRect(self.selected_rect)
        if 'L' in handle:
            r.setLeft(min(pos.x(), r.right() - 20))
        if 'R' in handle:
            r.setRight(max(pos.x(), r.left() + 20))
        if 'T' in handle:
            r.setTop(min(pos.y(), r.bottom() - 20))
        if 'B' in handle:
            r.setBottom(max(pos.y(), r.top() + 20))
        self.selected_rect = r.normalized()
        self.update_toolbar_position()

    def move_selected_rect(self, pos):
        new_top_left = pos - self.move_offset
        r = QRect(new_top_left, self.selected_rect.size())
        
        if r.left() < 0:
            r.moveLeft(0)
        if r.top() < 0:
            r.moveTop(0)
        if r.right() > self.width():
            r.moveRight(self.width())
        if r.bottom() > self.height():
            r.moveBottom(self.height())
            
        self.selected_rect = r
        self.update_toolbar_position()

    def update_toolbar_position(self):
        if not self.selected_rect or self.selected_rect.isNull():
            self.toolbar.hide()
            return

        tb_w = self.toolbar.sizeHint().width()
        tb_h = self.toolbar.sizeHint().height()
        
        x = self.selected_rect.right() - tb_w + 1
        y = self.selected_rect.bottom() + 10
        
        if x + tb_w > self.width() - 8:
            x = self.width() - tb_w - 8
        if x < 8:
            x = 8
            
        if y + tb_h > self.height() - 8:
            y = self.selected_rect.top() - tb_h - 10
            if y < 8:
                y = self.selected_rect.bottom() - tb_h - 8

        self.toolbar.move(x, y)
        self.toolbar.show()
        self.toolbar.raise_()

    def enter_selected_state(self):
        self.state = 'SELECTED'
        self.is_pressing = False
        self.drag_mode = None
        self.active_handle = None
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self.update_toolbar_position()
        self._ensure_keyboard_focus()
        self.update()

    def draw_size_badge(self, painter, rect):
        text = f"{rect.width()} × {rect.height()}"
        font = QFont("Microsoft YaHei UI", 9, QFont.Weight.Medium)
        painter.setFont(font)
        fm = QFontMetrics(font)
        text_w = fm.horizontalAdvance(text)
        badge_w = text_w + 16
        badge_h = 22

        bx = rect.left()
        by = rect.top() - badge_h - 6
        if by < 4:
            by = rect.top() + 6
        if bx + badge_w > self.width() - 4:
            bx = self.width() - badge_w - 4

        badge_rect = QRect(bx, by, badge_w, badge_h)
        painter.setPen(QPen(QColor(255, 255, 255, 36), 1))
        painter.setBrush(QColor(22, 24, 29, 232))
        painter.drawRoundedRect(badge_rect, 4, 4)

        painter.setPen(QColor("#ECEFF4"))
        painter.drawText(badge_rect, Qt.AlignmentFlag.AlignCenter, text)

    def draw_top_hint(self, painter):
        text = "鼠标框选窗口或区域  ·  空格: 复制图片  ·  Ctrl / 回车 / 双击: 识别文字  ·  Esc: 退出"
        font = QFont("Microsoft YaHei UI", 9)
        painter.setFont(font)
        fm = QFontMetrics(font)
        text_w = fm.horizontalAdvance(text)
        badge_w = text_w + 26
        badge_h = 30

        bx = (self.width() - badge_w) // 2
        by = 16

        badge_rect = QRect(bx, by, badge_w, badge_h)
        painter.setPen(QPen(QColor(255, 255, 255, 32), 1))
        painter.setBrush(QColor(22, 24, 29, 224))
        painter.drawRoundedRect(badge_rect, 15, 15)

        painter.setPen(QColor("#CBD5E1"))
        painter.drawText(badge_rect, Qt.AlignmentFlag.AlignCenter, text)

    def draw_annotation(self, painter, ann):
        a_type = ann.get('type')
        color = ann.get('color', self.draw_color)
        width = ann.get('width', self.line_width)
        
        if a_type == 'rect':
            pen = QPen(color, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.SquareCap, Qt.PenJoinStyle.MiterJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(QRect(ann['start'], ann['end']).normalized())
            
        elif a_type == 'ellipse':
            pen = QPen(color, width, Qt.PenStyle.SolidLine)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(QRect(ann['start'], ann['end']).normalized())
            
        elif a_type == 'arrow':
            start_pt = ann['start']
            end_pt = ann['end']
            dx = end_pt.x() - start_pt.x()
            dy = end_pt.y() - start_pt.y()
            dist = math.hypot(dx, dy)
            if dist < 4:
                return
            
            angle = math.atan2(dy, dx)
            head_len = max(14.0, width * 3.5)
            head_angle = math.radians(25)
            
            tip = QPointF(end_pt.x(), end_pt.y())
            p1 = QPointF(
                tip.x() - head_len * math.cos(angle - head_angle),
                tip.y() - head_len * math.sin(angle - head_angle)
            )
            p2 = QPointF(
                tip.x() - head_len * math.cos(angle + head_angle),
                tip.y() - head_len * math.sin(angle + head_angle)
            )
            indent = QPointF(
                tip.x() - (head_len * 0.7) * math.cos(angle),
                tip.y() - (head_len * 0.7) * math.sin(angle)
            )
            
            pen = QPen(color, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.drawLine(QPointF(start_pt.x(), start_pt.y()), indent)
            
            painter.setBrush(color)
            poly = QPolygonF([tip, p1, indent, p2])
            painter.drawPolygon(poly)
            
        elif a_type == 'pen':
            pts = ann.get('points', [])
            if len(pts) >= 2:
                pen = QPen(color, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
                painter.setPen(pen)
                for i in range(len(pts) - 1):
                    painter.drawLine(pts[i], pts[i+1])
                    
        elif a_type == 'text':
            painter.setPen(color)
            font = QFont("Microsoft YaHei", ann.get('font_size', 15), QFont.Weight.Bold)
            painter.setFont(font)
            painter.drawText(ann['pos'], ann['text'])

    def paintEvent(self, event):
        painter = QPainter(self)
        if not self.full_screen_pixmap:
            return
            
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        painter.drawPixmap(0, 0, self.full_screen_pixmap)
        
        mask_color = QColor(0, 0, 0, 95)
        
        if self.state == 'HOVER':
            painter.fillRect(self.rect(), mask_color)
            if self.hover_rect and not self.hover_rect.isNull():
                painter.drawPixmap(self.hover_rect, self.full_screen_pixmap, self.hover_rect)
                pen = QPen(QColor("#3B82F6"), 1.5)
                painter.setPen(pen)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawRect(self.hover_rect)
                self.draw_size_badge(painter, self.hover_rect)
            self.draw_top_hint(painter)
            
        elif self.state == 'DRAGGING':
            painter.fillRect(self.rect(), mask_color)
            if self.current_drag_rect and not self.current_drag_rect.isNull():
                painter.drawPixmap(self.current_drag_rect, self.full_screen_pixmap, self.current_drag_rect)
                pen = QPen(QColor("#3B82F6"), 1.5)
                painter.setPen(pen)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawRect(self.current_drag_rect)
                self.draw_size_badge(painter, self.current_drag_rect)
                
        elif self.state == 'SELECTED':
            if self.selected_rect and not self.selected_rect.isNull():
                r = self.selected_rect
                w_full, h_full = self.width(), self.height()
                painter.fillRect(0, 0, w_full, r.top(), mask_color)
                painter.fillRect(0, r.bottom() + 1, w_full, h_full - r.bottom() - 1, mask_color)
                painter.fillRect(0, r.top(), r.left(), r.height(), mask_color)
                painter.fillRect(r.right() + 1, r.top(), w_full - r.right() - 1, r.height(), mask_color)
                
                painter.save()
                painter.setClipRect(self.selected_rect)
                for ann in self.annotations:
                    self.draw_annotation(painter, ann)
                if self.current_shape:
                    self.draw_annotation(painter, self.current_shape)
                painter.restore()
                
                border_pen = QPen(QColor("#3B82F6"), 1.5)
                painter.setPen(border_pen)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawRect(self.selected_rect)

                handle_pen = QPen(QColor("#3B82F6"), 1.5)
                handle_brush = QBrush(QColor(255, 255, 255))
                painter.setPen(handle_pen)
                painter.setBrush(handle_brush)
                for h_rect in self.get_handles().values():
                    painter.drawRect(h_rect)
                    
                self.draw_size_badge(painter, self.selected_rect)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.RightButton:
            if self.state == 'SELECTED':
                if self.text_editor.isVisible():
                    self.commit_text_editor()
                else:
                    self.selected_rect = None
                    self.annotations.clear()
                    self.active_tool = None
                    if self.toolbar:
                        self.toolbar.reset_tools()
                        self.toolbar.hide()
                    self.state = 'HOVER'
                    self.setCursor(Qt.CursorShape.ArrowCursor)
                    self.update()
            else:
                self.close_and_clear()
            return

        if event.button() == Qt.MouseButton.LeftButton:
            if self.text_editor.isVisible() and not self.text_editor.geometry().contains(event.pos()):
                self.commit_text_editor()

            if self.state == 'HOVER':
                self.press_pos = event.pos()
                self.is_pressing = True
                self.drag_mode = None
                
            elif self.state == 'SELECTED':
                if self.selected_rect.contains(event.pos()):
                    if self.active_tool in ('rect', 'ellipse', 'arrow'):
                        self.current_shape = {
                            'type': self.active_tool,
                            'start': event.pos(),
                            'end': event.pos(),
                            'color': self.draw_color,
                            'width': self.line_width
                        }
                        self.is_pressing = True
                    elif self.active_tool == 'pen':
                        self.current_shape = {
                            'type': 'pen',
                            'points': [event.pos()],
                            'color': self.draw_color,
                            'width': self.line_width
                        }
                        self.is_pressing = True
                    elif self.active_tool == 'text':
                        self.start_text_editor(event.pos())
                    else:
                        handle = self.get_handle_at(event.pos())
                        if handle:
                            self.drag_mode = 'resize'
                            self.active_handle = handle
                        else:
                            self.drag_mode = 'move'
                            self.move_offset = event.pos() - self.selected_rect.topLeft()
                        self.is_pressing = True
                else:
                    handle = self.get_handle_at(event.pos())
                    if handle:
                        self.drag_mode = 'resize'
                        self.active_handle = handle
                        self.is_pressing = True
                    elif self.active_tool is None:
                        self.selected_rect = None
                        self.annotations.clear()
                        self.toolbar.hide()
                        self.state = 'DRAGGING'
                        self.press_pos = event.pos()
                        self.current_drag_rect = QRect(event.pos(), event.pos())
                        self.is_pressing = True
                        self.update()

    def mouseMoveEvent(self, event):
        pos = event.pos()
        
        if self.toolbar and self.toolbar.isVisible() and self.toolbar.geometry().contains(pos):
            return
            
        if self.text_editor and self.text_editor.isVisible() and self.text_editor.geometry().contains(pos):
            return

        if self.state == 'HOVER':
            if self.is_pressing:
                if (pos - self.press_pos).manhattanLength() > 5:
                    self.state = 'DRAGGING'
                    self.current_drag_rect = QRect(self.press_pos, pos).normalized()
                    self.update()
            else:
                target_screen_rect = self.get_current_screen_rect(pos)
                found_rect = BoxDetector.find_target(
                    self.system_windows,
                    self.visual_cards,
                    pos.x(), pos.y(),
                    target_screen_rect
                )
                if found_rect and not found_rect.isNull():
                    self.hover_rect = found_rect
                else:
                    self.hover_rect = target_screen_rect
                self.update()

        elif self.state == 'DRAGGING':
            self.current_drag_rect = QRect(self.press_pos, pos).normalized()
            self.update()

        elif self.state == 'SELECTED':
            if self.is_pressing:
                if self.active_tool in ('rect', 'ellipse', 'arrow') and self.current_shape:
                    self.current_shape['end'] = pos
                    self.update()
                elif self.active_tool == 'pen' and self.current_shape:
                    self.current_shape['points'].append(pos)
                    self.update()
                elif self.drag_mode == 'move':
                    self.move_selected_rect(pos)
                    self.update()
                elif self.drag_mode == 'resize':
                    self.resize_selected_rect(self.active_handle, pos)
                    self.update()
            else:
                if self.active_tool in ('rect', 'ellipse', 'arrow', 'pen'):
                    if self.selected_rect.contains(pos):
                        self.setCursor(Qt.CursorShape.CrossCursor)
                    else:
                        self.setCursor(Qt.CursorShape.ArrowCursor)
                elif self.active_tool == 'text':
                    if self.selected_rect.contains(pos):
                        self.setCursor(Qt.CursorShape.IBeamCursor)
                    else:
                        self.setCursor(Qt.CursorShape.ArrowCursor)
                else:
                    handle = self.get_handle_at(pos)
                    if handle:
                        self.setCursor(self.get_cursor_for_handle(handle))
                    elif self.selected_rect.contains(pos):
                        self.setCursor(Qt.CursorShape.SizeAllCursor)
                    else:
                        self.setCursor(Qt.CursorShape.ArrowCursor)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            if self.state == 'HOVER':
                if self.is_pressing:
                    if (event.pos() - self.press_pos).manhattanLength() <= 5:
                        if self.hover_rect and self.hover_rect.width() > 10 and self.hover_rect.height() > 10:
                            self.selected_rect = self.hover_rect
                            self.enter_selected_state()
                    self.is_pressing = False

            elif self.state == 'DRAGGING':
                self.is_pressing = False
                if self.current_drag_rect and self.current_drag_rect.width() > 10 and self.current_drag_rect.height() > 10:
                    self.selected_rect = self.current_drag_rect
                    self.enter_selected_state()
                else:
                    self.state = 'HOVER'
                    self.update()

            elif self.state == 'SELECTED':
                self.is_pressing = False
                self.drag_mode = None
                self.active_handle = None
                if self.current_shape:
                    if self.current_shape['type'] in ('rect', 'ellipse', 'arrow'):
                        dx = abs(self.current_shape['end'].x() - self.current_shape['start'].x())
                        dy = abs(self.current_shape['end'].y() - self.current_shape['start'].y())
                        if dx > 3 or dy > 3:
                            self.annotations.append(self.current_shape)
                    elif self.current_shape['type'] == 'pen':
                        if len(self.current_shape.get('points', [])) > 1:
                            self.annotations.append(self.current_shape)
                    self.current_shape = None
                    self.update()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self._ctrl_only_pressed = False
            if self.text_editor.isVisible():
                self.text_editor.clear()
                self.text_editor.hide()
                self.setFocus()
                self.update()
            elif self.state == 'SELECTED':
                self.selected_rect = None
                self.annotations.clear()
                self.active_tool = None
                self.toolbar.reset_tools()
                self.toolbar.hide()
                self.state = 'HOVER'
                self.setCursor(Qt.CursorShape.ArrowCursor)
                self.setFocus()
                self.update()
            else:
                self.close_and_clear()
            event.accept()

        elif event.key() == Qt.Key.Key_Space:
            self._ctrl_only_pressed = False
            event.accept()
            if event.isAutoRepeat():
                return
            # 【用户快捷操作】：按空格直接复制图片并退出
            if self.state == 'SELECTED':
                self.copy_to_clipboard()
            elif self.state == 'HOVER' and self.hover_rect and not self.hover_rect.isNull():
                self.selected_rect = self.hover_rect
                self.copy_to_clipboard()

        elif event.key() == Qt.Key.Key_Control:
            event.accept()
            if event.isAutoRepeat():
                return
            other_mods = event.modifiers() & ~Qt.KeyboardModifier.ControlModifier
            self._ctrl_only_pressed = (other_mods == Qt.KeyboardModifier.NoModifier)

        elif event.key() == Qt.Key.Key_Z and (event.modifiers() & Qt.KeyboardModifier.ControlModifier):
            self._ctrl_only_pressed = False
            event.accept()
            self.undo_annotation()

        elif event.key() == Qt.Key.Key_C and (event.modifiers() & Qt.KeyboardModifier.ControlModifier):
            self._ctrl_only_pressed = False
            event.accept()
            if self.state == 'SELECTED':
                self.copy_to_clipboard()
            elif self.state == 'HOVER' and self.hover_rect and not self.hover_rect.isNull():
                self.selected_rect = self.hover_rect
                self.copy_to_clipboard()

        elif event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._ctrl_only_pressed = False
            event.accept()
            if event.isAutoRepeat():
                return
            if self.state == 'SELECTED' and not self.text_editor.hasFocus():
                self.commit_ocr()
            elif self.state == 'HOVER' and self.hover_rect and not self.hover_rect.isNull():
                self.selected_rect = self.hover_rect
                self.commit_ocr()

        else:
            self._ctrl_only_pressed = False
            super().keyPressEvent(event)

    def keyReleaseEvent(self, event):
        if event.key() == Qt.Key.Key_Control and not event.isAutoRepeat() and getattr(self, '_ctrl_only_pressed', False):
            self._ctrl_only_pressed = False
            event.accept()
            # 【用户快捷操作】：单按 Ctrl 键直接触发识别文字并弹出面板
            if self.state == 'SELECTED':
                self.commit_ocr()
            elif self.state == 'HOVER' and self.hover_rect and not self.hover_rect.isNull():
                self.selected_rect = self.hover_rect
                self.commit_ocr()
        else:
            if event.key() == Qt.Key.Key_Control:
                self._ctrl_only_pressed = False
            super().keyReleaseEvent(event)

    def focusOutEvent(self, event):
        self._ctrl_only_pressed = False
        super().focusOutEvent(event)

    def hideEvent(self, event):
        self._ctrl_only_pressed = False
        super().hideEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            # 【用户双击快捷操作】：双击选区直接进入识别文字
            if self.state == 'SELECTED' and self.selected_rect and self.selected_rect.contains(event.pos()):
                self.commit_ocr()
                event.accept()
                return
            elif self.state == 'HOVER' and self.hover_rect and self.hover_rect.contains(event.pos()):
                self.selected_rect = self.hover_rect
                self.commit_ocr()
                event.accept()
                return
        super().mouseDoubleClickEvent(event)

    def on_tool_changed(self, tool):
        if self.text_editor.isVisible():
            self.commit_text_editor()
        self.active_tool = tool
        self.update()

    def on_color_changed(self, color):
        self.draw_color = color

    def on_width_changed(self, width):
        self.line_width = width
        if width <= 2:
            self.font_size = 12
        elif width <= 4:
            self.font_size = 15
        else:
            self.font_size = 20

    def undo_annotation(self):
        if self.annotations:
            self.annotations.pop()
            self.update()

    def start_text_editor(self, pos):
        if self.text_editor.isVisible():
            self.commit_text_editor()
            
        self.text_editor_pos = pos
        ed_w = min(220, self.selected_rect.right() - pos.x() - 4)
        if ed_w < 100:
            ed_w = 120
            pos = QPoint(max(self.selected_rect.left() + 4, pos.x() - 100), pos.y())
            
        self.text_editor.setGeometry(pos.x(), pos.y(), ed_w, 32)
        font = QFont("Microsoft YaHei", self.font_size, QFont.Weight.Bold)
        self.text_editor.setFont(font)
        self.text_editor.setStyleSheet(f"""
            QLineEdit {{
                background-color: rgba(20, 20, 22, 0.85);
                color: {self.draw_color.name()};
                border: 1.5px dashed {self.draw_color.name()};
                border-radius: 4px;
                padding: 2px 6px;
            }}
        """)
        self.text_editor.clear()
        self.text_editor.show()
        self.text_editor.setFocus()

    def commit_text_editor(self):
        if not self.text_editor.isVisible():
            return
        txt = self.text_editor.text().strip()
        if txt and self.text_editor_pos:
            text_pos = self.text_editor.pos() + QPoint(6, self.text_editor.height() - 8)
            self.annotations.append({
                'type': 'text',
                'pos': text_pos,
                'text': txt,
                'color': self.draw_color,
                'font_size': self.font_size
            })
        self.text_editor.clear()
        self.text_editor.hide()
        if self.isVisible():
            self.setFocus()
        self.update()

    def render_final_pixmaps(self):
        crop_rect = self.selected_rect.intersected(QRect(0, 0, self.full_screen_pixmap.width(), self.full_screen_pixmap.height()))
        clean_crop = self.full_screen_pixmap.copy(crop_rect)
        annotated_crop = clean_crop.copy()
        
        if self.annotations:
            p = QPainter(annotated_crop)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
            p.translate(-crop_rect.topLeft())
            for ann in self.annotations:
                self.draw_annotation(p, ann)
            p.end()
            
        return clean_crop, annotated_crop

    def commit_ocr(self):
        self.commit_text_editor()
        clean_crop, annotated_crop = self.render_final_pixmaps()
        self.close_and_clear()
        self.result_window.process_ocr(annotated_crop, clean_pixmap=clean_crop)

    def copy_to_clipboard(self):
        self.commit_text_editor()
        _, annotated_crop = self.render_final_pixmaps()
        QApplication.clipboard().setPixmap(annotated_crop)
        self.close_and_clear()
        if self.result_window and self.result_window.tray_icon.isVisible():
            self.result_window.tray_icon.showMessage("OCRCO", "截图已复制到剪贴板", QSystemTrayIcon.MessageIcon.Information, 800)

    def save_to_file(self):
        self.commit_text_editor()
        _, annotated_crop = self.render_final_pixmaps()
        self.hide()
        path, _ = QFileDialog.getSaveFileName(self, "保存截图", "OCR_Screenshot.png", "PNG (*.png);;JPG (*.jpg)")
        if path:
            annotated_crop.save(path)
            if self.result_window and self.result_window.tray_icon.isVisible():
                self.result_window.tray_icon.showMessage("OCRCO", f"截图已保存到: {os.path.basename(path)}", QSystemTrayIcon.MessageIcon.Information, 800)
        self.close_and_clear()

    def close_and_clear(self):
        self.clear_memory()
        self.repaint()
        QApplication.processEvents()
        self.hide()

if __name__ == "__main__":
    # 单实例运行锁：防止多次启动导致热键冲突或托盘重复
    mutex = ctypes.windll.kernel32.CreateMutexW(None, False, f"Global\\{APP_NAME}_SingleInstance_Mutex")
    if ctypes.windll.kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
        print(f"[INFO] {APP_NAME} 已经在运行中，请勿重复启动。")
        sys.exit(0)

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    if os.path.exists(ICON_PATH):
        app.setWindowIcon(QIcon(ICON_PATH))
    
    signaler = OCRSignaler()
    
    # 【核心修复】安装原生事件过滤器
    # 将热键监听任务交给 App 处理，而不是主窗口
    hotkey_filter = GlobalHotkeyFilter(signaler)
    app.installNativeEventFilter(hotkey_filter)
    
    ocr_manager = None 
    
    try:
        if not os.path.exists(WECHAT_OCR_EXE):
            raise FileNotFoundError(f"找不到OCR引擎文件: {WECHAT_OCR_EXE}")
            
        ocr_manager = OcrManager(WECHAT_LIB_DIR)
        ocr_manager.SetExePath(WECHAT_OCR_EXE)
        ocr_manager.SetUsrLibDir(WECHAT_LIB_DIR)
        ocr_manager.StartWeChatOCR()
        
    except Exception as e:
        QMessageBox.critical(None, "致命错误", f"OCR引擎启动失败！\n\n原因: {str(e)}\n\n请检查 ocr_engine 文件夹是否完整。")
        sys.exit(1)

    if ocr_manager:
        res_win = ResultWindow(ocr_manager, signaler)
        selector = ScreenshotSelector(res_win)
        
        res_win.set_selector_reference(selector) 
        
        # 连接信号：当过滤器收到 Alt+A 时，触发截图
        signaler.hotkey_pressed.connect(selector.start_capture)
        
        if res_win.tray_icon.isVisible():
            res_win.tray_icon.showMessage("OCRCO", "服务已就绪 (按 Alt+A 截图)", QSystemTrayIcon.MessageIcon.Information, 1000)
            
        sys.exit(app.exec())
        
        try: ocr_manager.KillWeChatOCR() 
        except: pass