
#Beacon - Weather Station
#========================
#A small desktop app that shows temperature, humidity and air pressure
#from our ESP32 sensor
#Written by Levin Boehler (started 29.09.2026, PySide6 rewrite 31.10.2026)



# Lets us write type hints such as 'int | None' on older Python versions.
from __future__ import annotations

# Imports bring in ready-made tools so we don't have to write them ourselves.
import csv
import math
import os
import platform
import random
import sys
import time
from collections import deque
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import (
    Property,
    QEasingCurve,
    QObject,
    QPointF,
    QPropertyAnimation,
    QRectF,
    QSettings,
    QSize,
    Qt,
    QThread,
    QTimer,
    QUrl,
    Signal,
    Slot,
    qVersion,
)
from PySide6.QtGui import (
    QColor,
    QDesktopServices,
    QFont,
    QFontDatabase,
    QFontMetrics,
    QIcon,
    QKeySequence,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
    QShortcut,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QButtonGroup,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QGraphicsDropShadowEffect,
    QGraphicsOpacityEffect,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

# Hardware layer. The app still runs without it
# try/except: if an import fails, carry on instead of crashing.
try:
    import data_handler
except Exception:  # pragma: no cover
    data_handler = None

try:
    from serial.tools import list_ports  # optional: pyserial
except Exception:  # pragma: no cover
    list_ports = None


# ============================================================================
# Constants & small helpers
# ============================================================================

# Names in CAPITALS are constants: values that never change.
APP_NAME = "Beacon - Weather Station"
PROGRAM_VERSION = "1.0"
CREATORS = "Levin Boehler & Dany Da Silva Marques"
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

WHITE = QColor(255, 255, 255)
BLACK = QColor(0, 0, 0)
NAVY = "#0F3550"


# Builds the path to a file inside the 'assets' folder.
def asset(*parts) -> Path:
    return Path(BASE_DIR, "assets", *parts)


# Loads a picture file as an icon. An empty icon is returned if it is missing.
def load_icon(name: str) -> QIcon:
    path = asset("icons", name)
    return QIcon(str(path)) if path.exists() else QIcon()


# Same idea, but returns a picture (pixmap) instead of an icon.
def load_pixmap(name: str) -> QPixmap:
    path = asset("icons", name)
    return QPixmap(str(path)) if path.exists() else QPixmap()


# Picks a folder we are allowed to save files in.
def get_log_dir() -> Path:
    for base in (Path(BASE_DIR) / "logs", Path.home() / "Beacon logs"):
        try:
            base.mkdir(parents=True, exist_ok=True)
            return base
        except OSError:
            continue
    return Path.home()


# Copies a colour and sets how see-through it is (0 = invisible, 255 = solid).
def with_alpha(color, alpha: int) -> QColor:
    c = QColor(color)
    c.setAlpha(int(max(0, min(255, alpha))))
    return c


# Blends two colours. t=0 gives the first, t=1 gives the second.
def mix(c1: QColor, c2: QColor, t: float, alpha: int | None = None) -> QColor:
    r = c1.red() + (c2.red() - c1.red()) * t
    g = c1.green() + (c2.green() - c1.green()) * t
    b = c1.blue() + (c2.blue() - c1.blue()) * t
    return QColor(int(r), int(g), int(b), 255 if alpha is None else alpha)


def show_window(win: QWidget):
    win.show()
    win.setWindowState(win.windowState() & ~Qt.WindowState.WindowMinimized)
    win.raise_()
    win.activateWindow()


# A class groups related data and functions together.
class Fonts:
    """Central place for the Frutiger Aero fonts (with safe fallbacks)."""

    regular = "Segoe UI"
    bold = "Segoe UI"

    # A class method is called on the class itself, e.g. Fonts.load().
    @classmethod
    # Try to load our own fonts; keep a standard font if that fails.
    def load(cls):
        fonts_dir = asset("fonts")
        fallback = "Segoe UI" if "Segoe UI" in QFontDatabase.families() else QFont().defaultFamily()
        cls.regular = cls.bold = fallback

        reg_id = QFontDatabase.addApplicationFont(str(fonts_dir / "FrutigerAero.ttf"))
        if reg_id != -1:
            families = QFontDatabase.applicationFontFamilies(reg_id)
            if families:
                cls.regular = cls.bold = families[0]
        bold_id = QFontDatabase.addApplicationFont(str(fonts_dir / "Frutiger_bold.ttf"))
        if bold_id != -1:
            families = QFontDatabase.applicationFontFamilies(bold_id)
            if families:
                cls.bold = families[0]

    @classmethod
    # Gives back a font in the wanted size, optionally bold.
    def get(cls, size: float, bold: bool = False) -> QFont:
        font = QFont(cls.bold if bold else cls.regular)
        font.setPointSizeF(size)
        if bold and cls.bold == cls.regular:
            font.setBold(True)
        return font


# ============================================================================
# Themes (glass colours)
# ============================================================================

# Makes a whole colour theme from one base colour.
# A leading _ means 'for internal use'.
def _derive_theme(base_rgb, text=None):
    base = QColor(*base_rgb)
    return {
        "shadow": mix(base, BLACK, 0.45, 90),
        "glow": mix(base, WHITE, 0.35),
        "glass": [
            mix(base, WHITE, 0.88, 135),
            mix(base, WHITE, 0.50, 100),
            with_alpha(base, 95),
            mix(base, BLACK, 0.30, 120),
        ],
        "bottom": mix(base, BLACK, 0.5, 50),
        "text": QColor(text) if text else mix(base, BLACK, 0.72),
        "pill_bg": mix(base, WHITE, 0.70, 155),
        "accent": base,
    }


# Each theme is a set of matching colours. QColor(red, green, blue, see-through).
THEMES = {
    "blue": {
        "shadow": QColor(25, 130, 190, 85),
        "glow": QColor(100, 220, 255),
        "glass": [QColor(220, 250, 255, 125), QColor(135, 215, 245, 85),
                  QColor(75, 175, 220, 80), QColor(30, 130, 195, 115)],
        "bottom": QColor(0, 100, 170, 45),
        "text": QColor(NAVY),
        "pill_bg": QColor(190, 235, 255, 155),
        "accent": QColor(40, 150, 210),
    },
    "green": {
        "shadow": QColor(30, 160, 90, 90),
        "glow": QColor(120, 255, 165),
        "glass": [QColor(235, 255, 240, 135), QColor(160, 235, 185, 100),
                  QColor(90, 200, 135, 95), QColor(35, 145, 95, 120)],
        "bottom": QColor(0, 120, 65, 50),
        "text": QColor("#164D35"),
        "pill_bg": QColor(190, 255, 210, 155),
        "accent": QColor(40, 160, 100),
    },
    "orange": _derive_theme((255, 150, 50)),
    "purple": _derive_theme((150, 110, 230)),
    "red": _derive_theme((230, 80, 80)),
}


# A 'pill' is a small rounded label. This builds its style text.
def pill_style(theme="green", extra="") -> str:
    t = THEMES[theme]
    bg = t["pill_bg"]
    return (
        f"QLabel {{ color: {t['text'].name()}; border: 1px solid rgba(255,255,255,210);"
        f" border-radius: 8px; padding: 4px 9px;"
        f" background-color: rgba({bg.red()},{bg.green()},{bg.blue()},{bg.alpha()}); {extra} }}"
    )


# Helper so we don't repeat the same label setup everywhere.
def make_label(text="", size=11, bold=False, color=NAVY, wrap=False, align=None) -> QLabel:
    lbl = QLabel(text)
    lbl.setFont(Fonts.get(size, bold))
    lbl.setStyleSheet(f"color: {color}; background: transparent;")
    lbl.setWordWrap(wrap)
    if align is not None:
        lbl.setAlignment(align)
    return lbl


# Like make_label, but with the rounded background.
def make_pill(text="", theme="green", size=11, wrap=False) -> QLabel:
    lbl = QLabel(text)
    lbl.setFont(Fonts.get(size))
    lbl.setStyleSheet(pill_style(theme))
    lbl.setWordWrap(wrap)
    return lbl


# ============================================================================
# Settings (persistent)
# ============================================================================

# A dictionary stores pairs of name: value. These are the starting settings.
DEFAULTS = {
    # display
    "temp_unit": "C",
    "press_unit": "hPa",
    "clock_24h": True,
    "show_seconds": True,
    "always_on_top": False,
    # measurement
    "interval": 2,
    "history_minutes": 60,
    # connection
    "port": "COM3",
    "baud": 115200,
    "auto_reconnect": True,
    # alerts
    "alerts_enabled": True,
    "alert_sound": True,
    "temp_high": 35.0,
    "temp_low": 0.0,
    "hum_high": 80.0,
    "hum_low": 20.0,
    "press_low": 990.0,
    "press_high": 1040.0,
    # calibration
    "temp_offset": 0.0,
    "hum_offset": 0.0,
    "press_offset": 0.0,
    # data
    "autostart_recording": False,
}


# Saves settings on the computer so they survive a restart.
class Settings(QObject):
    # A Signal is an announcement. Other code 'connects' to it and runs when it is 'emitted'.
    changed = Signal(str)

    # __init__ runs automatically when a new object is created. 'self' is that object.
    def __init__(self):
        super().__init__()
        self._q = QSettings("Beacon", "WeatherStation")

    # Read one setting and make sure it has the right type.
    def get(self, key):
        default = DEFAULTS[key]
        value = self._q.value(key, default)
        try:
            if isinstance(default, bool):
                if isinstance(value, str):
                    return value.lower() in ("true", "1", "yes")
                return bool(value)
            if isinstance(default, int):
                return int(value)
            if isinstance(default, float):
                return float(value)
            return str(value)
        except (TypeError, ValueError):
            return default

    # Store a setting and announce it, but only if it really changed.
    def set(self, key, value):
        if self.get(key) == value:
            return
        self._q.setValue(key, value)
        self.changed.emit(key)

    # Go back to the default for every setting.
    def reset(self):
        for key, default in DEFAULTS.items():
            if self.get(key) != default:
                self._q.remove(key)
                self.changed.emit(key)

    def load_blob(self, key):
        return self._q.value(key)

    def save_blob(self, key, value):
        self._q.setValue(key, value)


# ============================================================================
# Units & weather maths
# ============================================================================

# Maps the short unit code to the text shown on screen.
TEMP_UNITS = {"C": "°C", "F": "°F", "K": "K"}
PRESS_UNITS = {"hPa": "hPa", "kPa": "kPa", "mmHg": "mmHg", "inHg": "inHg"}


# The sensor gives Celsius and hPa. These functions convert them for display.
def convert_temp(c: float, unit: str) -> float:
    if unit == "F":
        return c * 9 / 5 + 32
    if unit == "K":
        return c + 273.15
    return c


# For a temperature *difference* there is no +32 to add.
def convert_temp_delta(dc: float, unit: str) -> float:
    return dc * 9 / 5 if unit == "F" else dc


def convert_press(hpa: float, unit: str) -> float:
    return {"hPa": hpa, "kPa": hpa / 10, "mmHg": hpa * 0.750062, "inHg": hpa * 0.0295300}[unit]


# How many digits to show after the decimal point.
def press_decimals(unit: str) -> int:
    return {"hPa": 1, "kPa": 2, "mmHg": 1, "inHg": 2}[unit]


# Dew point: the temperature at which water droplets start to form (Magnus formula).
def dew_point(t: float, rh: float) -> float:
    a, b = 17.62, 243.12
    rh = max(rh, 0.1)
    g = math.log(rh / 100.0) + a * t / (b + t)
    return b * g / (a - g)


# How warm it feels. Humidity makes heat feel stronger.
def feels_like(t: float, rh: float) -> float:
    e = rh / 100.0 * 6.105 * math.exp(17.27 * t / (237.7 + t))
    apparent = t + 0.33 * e - 4.0
    if t >= 27.0 and rh >= 40:
        tf = t * 9 / 5 + 32
        hi = (-42.379 + 2.04901523 * tf + 10.14333127 * rh - 0.22475541 * tf * rh
              - 6.83783e-3 * tf * tf - 5.481717e-2 * rh * rh + 1.22874e-3 * tf * tf * rh
              + 8.5282e-4 * tf * rh * rh - 1.99e-6 * tf * tf * rh * rh)
        apparent = max(apparent, (hi - 32) * 5 / 9)
    return apparent


# Turns numbers into a word. The first matching 'if' wins.
def comfort_text(t: float, rh: float, dp: float) -> str:
    if t < 0:
        return "Freezing"
    if t < 10:
        return "Cold"
    if t < 18:
        return "Cool"
    if t <= 25:
        if dp < 10:
            return "Comfortable (dry air)"
        if dp < 16:
            return "Comfortable"
        if dp < 18:
            return "Slightly humid"
        return "Humid"
    if t <= 30:
        return "Warm & humid" if dp >= 18 else "Warm"
    return "Hot & oppressive" if dp >= 20 else "Hot"


# Guesses the weather from how fast air pressure changed (up to the last 3 hours).
def pressure_forecast(history, current_hpa: float):
    """Return (rate hPa/3h or None, forecast text) from the stored history."""
    if len(history) < 2:
        return None, "Collecting data…"
    newest = history[-1]
    cutoff = newest.ts - 3 * 3600
    window = []
    for r in reversed(history):
        if r.ts < cutoff:
            break
        window.append(r)
    window.reverse()
    span = window[-1].ts - window[0].ts
    if span < 300:
        return None, f"Needs about 5 min of data ({int(span // 60)} min so far)"
    k = max(1, min(5, len(window) // 2))
    p_old = sum(r.pressure for r in window[:k]) / k
    p_new = sum(r.pressure for r in window[-k:]) / k
    rate = (p_new - p_old) / span * 10800
    if rate >= 6:
        text = "Rapidly rising – windy, then clearing"
    elif rate >= 1.6:
        text = "Rising – improving weather"
    elif rate >= 0.5:
        text = "Slowly rising – staying fair"
    elif rate > -0.5:
        if current_hpa >= 1020:
            text = "Stable – fair weather"
        elif current_hpa >= 1000:
            text = "Stable – little change"
        else:
            text = "Stable – unsettled"
    elif rate > -1.6:
        text = "Slowly falling – clouds increasing"
    elif rate > -6:
        text = "Falling – rain likely"
    else:
        text = "Rapidly falling – storm warning"
    return rate, text


# Chooses round numbers for the lines on a chart.
def nice_ticks(lo: float, hi: float, n: int = 5):
    span = (hi - lo) or 1.0
    raw = span / n
    mag = 10 ** math.floor(math.log10(raw))
    step = mag * 10
    for m in (1, 2, 2.5, 5, 10):
        if raw <= m * mag:
            step = m * mag
            break
    v = math.floor(lo / step) * step
    ticks = []
    while v <= hi + 1e-9:
        if v >= lo - 1e-9:
            ticks.append(v)
        v += step
    return ticks, step


# A dataclass is a simple container. Each Reading is one measurement.
@dataclass
class Reading:
    ts: float
    temperature: float  # °C
    humidity: float     # %RH
    pressure: float     # hPa


# Look and gauge range for each of the three measurements.
METRICS = {
    "temperature": dict(
        title="Temperature", theme="orange",
        color=QColor(255, 165, 80), gauge=(-10.0, 40.0),
        stops=[(0, QColor(80, 140, 255)), (0.35, QColor(80, 220, 200)),
               (0.6, QColor(250, 220, 70)), (1, QColor(240, 70, 50))],
    ),
    "humidity": dict(
        title="Humidity", theme="blue",
        color=QColor(90, 195, 255), gauge=(0.0, 100.0),
        stops=[(0, QColor(240, 200, 90)), (0.5, QColor(90, 200, 200)), (1, QColor(40, 110, 220))],
    ),
    "pressure": dict(
        title="Pressure", theme="green",
        color=QColor(110, 230, 160), gauge=(960.0, 1060.0),
        stops=[(0, QColor(160, 110, 230)), (0.5, QColor(90, 200, 140)), (1, QColor(240, 190, 70))],
    ),
}


# ============================================================================
# Device worker (runs in its own thread)
# ============================================================================

# Runs in a second thread, so waiting for the sensor never freezes the window.
class DeviceWorker(QObject):
    """Talks to the ESP32 without blocking the UI."""

    reading = Signal(object)
    state = Signal(str, str)   # mode: "online" | "offline", message
    log = Signal(str)

    cmd_connect = Signal(str, int)
    cmd_disconnect = Signal()
    cmd_interval = Signal(int)
    cmd_auto = Signal(bool)
    cmd_shutdown = Signal()

    def __init__(self, port, baud, interval_s, auto_reconnect):
        super().__init__()
        self.port = port
        self.baud = baud
        self.interval_ms = int(interval_s * 1000)
        self.auto = auto_reconnect
        self.want = auto_reconnect   # connect on start-up only if auto-connect is enabled

        self.dev = None
        self.mode = ""
        self._msg = ""
        self.timer = None
        self._attempt_now = self.want
        self._last_attempt = 0.0
        self._last_error = ""
        self._bad_packets = 0
        self._t0 = time.time()
        self._temp_walk = 0.0
        self._hum_walk = 0.0

        self.cmd_connect.connect(self._on_connect)
        self.cmd_disconnect.connect(self._on_disconnect)
        self.cmd_interval.connect(self._on_interval)
        self.cmd_auto.connect(self._on_auto)
        self.cmd_shutdown.connect(self._on_shutdown)

    # -- lifecycle ----------------------------------------------------------
    # A Slot is a function that a Signal can call.
    @Slot()
    # Runs once when the thread starts, and starts the repeating timer.
    def start(self):
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(self.interval_ms)
        self._tick()

    @Slot()
    # Stop the timer, close the device and end the thread.
    def _on_shutdown(self):
        if self.timer:
            self.timer.stop()
        self._close()
        QThread.currentThread().quit()

    # -- commands -----------------------------------------------------------
    @Slot(str, int)
    # The user pressed Connect.
    def _on_connect(self, port, baud):
        self.port, self.baud = port, baud
        self.want = True
        self._close()
        self._attempt_now = True
        self._last_error = ""
        self._tick()

    @Slot()
    # The user pressed Disconnect.
    def _on_disconnect(self):
        self.want = False
        self._close()
        self.log.emit("Disconnected by user")
        self._tick()

    @Slot(int)
    # Change how often the timer fires (in milliseconds).
    def _on_interval(self, ms):
        self.interval_ms = ms
        if self.timer:
            self.timer.start(ms)

    @Slot(bool)
    def _on_auto(self, on):
        self.auto = on

    # -- helpers ------------------------------------------------------------
    # Report the connection state only when it changes.
    def _set_state(self, mode, msg):
        if mode != self.mode or msg != self._msg:
            self.mode, self._msg = mode, msg
            self.state.emit(mode, msg)

    # Safely close the device. getattr looks up a function that might not exist.
    def _close(self):
        dev, self.dev = self.dev, None
        if dev is None:
            return
        for obj in (getattr(dev, "connection", None), dev):
            if obj is None:
                continue
            for name in ("close", "disconnect"):
                fn = getattr(obj, name, None)
                if callable(fn):
                    try:
                        fn()
                    except Exception:
                        pass
                    break

    # Log an error once, not again on every retry.
    def _fail(self, msg):
        if msg != self._last_error:
            self.log.emit(msg)
            self._last_error = msg
        self._set_state("offline", msg)

    # Try to open the serial port. 'return' leaves the function early.
    def _try_connect(self):
        self._last_attempt = time.time()
        if data_handler is None:
            self._fail("data_handler module not found")
            return
        self._set_state("offline", f"Connecting to {self.port}…")
        try:
            dev = data_handler.ESP32(self.port, self.baud)
        except Exception as exc:
            self._fail(f"Could not open {self.port}: {exc}")
            return
        if getattr(dev, "connection", None) is None:
            self._fail(f"No device found on {self.port}")
            return
        self.dev = dev
        self._last_error = ""
        self.log.emit(f"Connected to {self.port} @ {self.baud} baud")
        self._set_state("online", f"Connected · {self.port} @ {self.baud}")

    # The connection broke: close it and remember when, so we can retry.
    def _drop(self, msg):
        self._close()
        self.log.emit(msg)
        self._last_attempt = time.time()
        self._last_error = msg
        self._set_state("offline", msg)

    # -- main polling tick --------------------------------------------------
    # Called by a timer: connect if needed, read the sensor, send the result on.
    def _tick(self):
        try:
            if not self.want:
                self._set_state("offline", "Disconnected")
                return
            if self.dev is None:
                due = time.time() - self._last_attempt >= 5
                if self._attempt_now or (self.auto and due):
                    self._attempt_now = False
                    self._try_connect()
                if self.dev is None:
                    return
            try:
                data = self.dev.read_data()
            except Exception as exc:
                self._drop(f"Read error: {exc}")
                return
            if getattr(self.dev, "connection", None) is None:
                self._drop("Connection lost")
                return
            if not data:
                return
            try:
                r = Reading(time.time(), float(data["temperature"]),
                            float(data["humidity"]), float(data["pressure"]))
                if any(math.isnan(v) for v in (r.temperature, r.humidity, r.pressure)):
                    raise ValueError("NaN")
            except (KeyError, TypeError, ValueError):
                self._bad_packets += 1
                if self._bad_packets <= 3 or self._bad_packets % 50 == 0:
                    self.log.emit(f"Ignored malformed packet #{self._bad_packets}: {data!r}")
                return
            self.reading.emit(r)
        except Exception as exc:  # never let the timer die
            self.log.emit(f"Worker error: {exc}")


# ============================================================================
# Drawing helpers & custom widgets
# ============================================================================

# Draws the simple button icons with lines and shapes.
def draw_glyph(p: QPainter, name: str, r: QRectF, color: QColor):
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    s = min(r.width(), r.height())
    cx, cy = r.center().x(), r.center().y()
    pen = QPen(color, max(1.8, s * 0.075))
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)

    if name == "grid":
        u, gap = s * 0.24, s * 0.08
        x0, y0 = cx - u - gap / 2, cy - u - gap / 2
        p.setBrush(color)
        p.setPen(Qt.PenStyle.NoPen)
        for i in range(2):
            for j in range(2):
                p.drawRoundedRect(QRectF(x0 + i * (u + gap), y0 + j * (u + gap), u, u), 3, 3)
    elif name == "chart":
        w = s * 0.56
        left, top, bottom = cx - w / 2, cy - w / 2, cy + w / 2
        axes = QPainterPath()
        axes.moveTo(left, top)
        axes.lineTo(left, bottom)
        axes.lineTo(left + w, bottom)
        p.drawPath(axes)
        line = QPainterPath()
        line.moveTo(left + w * 0.12, bottom - w * 0.25)
        line.lineTo(left + w * 0.40, bottom - w * 0.55)
        line.lineTo(left + w * 0.62, bottom - w * 0.38)
        line.lineTo(left + w * 0.95, bottom - w * 0.92)
        p.drawPath(line)
    elif name == "record":
        p.drawEllipse(QPointF(cx, cy), s * 0.30, s * 0.30)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 70, 70))
        p.drawEllipse(QPointF(cx, cy), s * 0.15, s * 0.15)
    elif name == "export":
        w = s * 0.52
        tray = QPainterPath()
        tray.moveTo(cx - w / 2, cy + w * 0.05)
        tray.lineTo(cx - w / 2, cy + w / 2)
        tray.lineTo(cx + w / 2, cy + w / 2)
        tray.lineTo(cx + w / 2, cy + w * 0.05)
        p.drawPath(tray)
        arrow = QPainterPath()
        arrow.moveTo(cx, cy - w / 2)
        arrow.lineTo(cx, cy + w * 0.22)
        arrow.moveTo(cx - w * 0.22, cy)
        arrow.lineTo(cx, cy + w * 0.22)
        arrow.lineTo(cx + w * 0.22, cy)
        p.drawPath(arrow)
    elif name == "camera":
        w = s * 0.58
        p.drawRoundedRect(QRectF(cx - w / 2, cy - w * 0.28, w, w * 0.70), 4, 4)
        p.drawLine(QPointF(cx - w * 0.18, cy - w * 0.28), QPointF(cx - w * 0.10, cy - w * 0.42))
        p.drawLine(QPointF(cx - w * 0.10, cy - w * 0.42), QPointF(cx + w * 0.10, cy - w * 0.42))
        p.drawLine(QPointF(cx + w * 0.10, cy - w * 0.42), QPointF(cx + w * 0.18, cy - w * 0.28))
        p.drawEllipse(QPointF(cx, cy + w * 0.07), w * 0.19, w * 0.19)
    p.restore()


# The glassy panel. 'class A(B)' means A gets everything B has, plus extras.
class GlassFrame(QFrame):
    """Frutiger-Aero glass panel with animated hover glow."""

    def __init__(self, parent=None, radius=16, shadow=True, hover_effect=True,
                 theme="blue", padding=(14, 12, 14, 12)):
        super().__init__(parent)
        self.radius = radius
        self.hover_enabled = hover_effect
        self._glow = 0.0
        self.shadow_effect = None

        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setContentsMargins(*padding)

        if shadow:
            self.shadow_effect = QGraphicsDropShadowEffect(self)
            self.shadow_effect.setBlurRadius(22)
            self.shadow_effect.setOffset(0, 4)
            self.setGraphicsEffect(self.shadow_effect)

        self.glow_animation = QPropertyAnimation(self, b"glow", self)
        self.glow_animation.setDuration(180)
        self.glow_animation.setEasingCurve(QEasingCurve.Type.OutCubic)

        self.apply_theme(theme)

    # Change the panel's colours.
    def apply_theme(self, theme):
        self.theme = theme if theme in THEMES else "blue"
        t = THEMES[self.theme]
        self.shadow_color = t["shadow"]
        self.glow_color = t["glow"]
        self.glass_colors = t["glass"]
        self.bottom_color = t["bottom"]
        if self.shadow_effect:
            self.shadow_effect.setColor(self.shadow_color)
        self.update()

    def getGlow(self):
        return self._glow

    # Store the new glow strength and ask Qt to redraw.
    def setGlow(self, value):
        self._glow = value
        self.update()

    # A Property lets an animation change this value smoothly.
    glow = Property(float, getGlow, setGlow)

    # Fade the glow towards the target value.
    def _animate_glow(self, target):
        self.glow_animation.stop()
        self.glow_animation.setStartValue(self._glow)
        self.glow_animation.setEndValue(target)
        self.glow_animation.start()

    # Runs when the mouse moves onto the widget.
    def enterEvent(self, event):
        if self.hover_enabled:
            self._animate_glow(1.0)
        super().enterEvent(event)

    # Runs when the mouse leaves the widget.
    def leaveEvent(self, event):
        if self.hover_enabled:
            self._animate_glow(0.0)
        super().leaveEvent(event)

    # Qt calls paintEvent whenever a widget must be redrawn.
    # QPainter is the 'brush'; later layers are drawn on top of earlier ones.
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        path = QPainterPath()
        path.addRoundedRect(rect, self.radius, self.radius)

        glass = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        glass.setColorAt(0.0, self.glass_colors[0])
        glass.setColorAt(0.30, self.glass_colors[1])
        glass.setColorAt(0.65, self.glass_colors[2])
        glass.setColorAt(1.0, self.glass_colors[3])
        painter.fillPath(path, glass)

        reflection = QLinearGradient(
            QPointF(rect.left(), rect.top()),
            QPointF(rect.left(), rect.top() + rect.height() * 0.48),
        )
        reflection.setColorAt(0.0, QColor(255, 255, 255, 115))
        reflection.setColorAt(0.45, QColor(255, 255, 255, 35))
        reflection.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.fillPath(path, reflection)

        bottom = QLinearGradient(rect.center().x(), rect.center().y(), rect.center().x(), rect.bottom())
        bottom.setColorAt(0.0, QColor(0, 0, 0, 0))
        bottom.setColorAt(1.0, self.bottom_color)
        painter.fillPath(path, bottom)

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(230, 252, 255, 190), 1.4))
        painter.drawPath(path)

        inner_path = QPainterPath()
        inner_path.addRoundedRect(rect.adjusted(2, 2, -2, -2),
                                  max(1, self.radius - 2), max(1, self.radius - 2))
        painter.setPen(QPen(QColor(255, 255, 255, 75), 1))
        painter.drawPath(inner_path)

        if self._glow > 0:
            painter.setPen(QPen(with_alpha(self.glow_color, 110 * self._glow), 2.5))
            painter.drawPath(path)
            painter.setPen(QPen(QColor(255, 255, 255, int(65 * self._glow)), 1.5))
            painter.drawPath(inner_path)
        painter.end()


BUTTON_VARIANTS = {
    "blue": (75, 175, 225),
    "green": (70, 190, 120),
    "red": (225, 80, 80),
    "orange": (245, 150, 60),
}


# Our own glossy button.
class AeroButton(QPushButton):
    """Glossy glass button. Supports icons, vector glyphs, text and variants."""

    def __init__(self, text="", parent=None, radius=10, shadow=True, hover=True,
                 hover_effect=None, glyph=None, variant="blue"):
        super().__init__(text, parent)
        if hover_effect is not None:
            hover = hover_effect
        self.radius = radius
        self.hover_enabled = hover
        self.glyph = glyph
        self.variant = variant if variant in BUTTON_VARIANTS else "blue"
        self._glow = 0.0

        self.setFont(Fonts.get(10.5, bold=True))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self.setMinimumHeight(34)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)

        self.glow_animation = QPropertyAnimation(self, b"glow", self)
        self.glow_animation.setDuration(200)
        self.glow_animation.setEasingCurve(QEasingCurve.Type.OutCubic)

        if shadow:
            self.shadow_effect = QGraphicsDropShadowEffect(self)
            self.shadow_effect.setBlurRadius(15)
            self.shadow_effect.setOffset(0, 3)
            self.shadow_effect.setColor(QColor(25, 125, 190, 90))
            self.setGraphicsEffect(self.shadow_effect)

    def getGlow(self):
        return self._glow

    def setGlow(self, value):
        self._glow = value
        self.update()

    glow = Property(float, getGlow, setGlow)

    def _animate_glow(self, target):
        self.glow_animation.stop()
        self.glow_animation.setStartValue(self._glow)
        self.glow_animation.setEndValue(target)
        self.glow_animation.start()

    def enterEvent(self, event):
        if self.hover_enabled and self.isEnabled():
            self._animate_glow(1.0)
        super().enterEvent(event)

    def leaveEvent(self, event):
        if self.hover_enabled:
            self._animate_glow(0.0)
        super().leaveEvent(event)

    # Tells Qt how big the button would like to be.
    def sizeHint(self):
        fm = self.fontMetrics()
        w = fm.horizontalAdvance(self.text()) + 28 if self.text() else 0
        if self.glyph or not self.icon().isNull():
            w += self.iconSize().width() + (8 if self.text() else 0)
        return QSize(max(w, 40), 36)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        path = QPainterPath()
        path.addRoundedRect(rect, self.radius, self.radius)

        pressed = self.isDown()
        enabled = self.isEnabled()
        checked = self.isCheckable() and self.isChecked()
        base = QColor(*BUTTON_VARIANTS[self.variant])

        if not enabled:
            stops = [(0.0, QColor(185, 205, 215, 130)), (1.0, QColor(115, 150, 170, 110))]
            fg = QColor(90, 110, 125, 190)
        elif pressed or checked:
            stops = [(0.0, mix(base, BLACK, 0.25, 220)), (0.5, mix(base, BLACK, 0.35, 225)),
                     (1.0, mix(base, BLACK, 0.50, 235))]
            fg = QColor(255, 255, 255)
        else:
            stops = [(0.0, mix(base, WHITE, 0.88, 220)), (0.35, mix(base, WHITE, 0.45, 190)),
                     (0.7, with_alpha(base, 185)), (1.0, mix(base, BLACK, 0.2, 210))]
            fg = mix(base, BLACK, 0.78)

        gradient = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        for pos, col in stops:
            gradient.setColorAt(pos, col)
        painter.fillPath(path, gradient)

        if not pressed and not checked:
            reflection = QLinearGradient(QPointF(rect.left(), rect.top()),
                                         QPointF(rect.left(), rect.top() + rect.height() * 0.55))
            reflection.setColorAt(0.0, QColor(255, 255, 255, 145))
            reflection.setColorAt(0.45, QColor(255, 255, 255, 45))
            reflection.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.fillPath(path, reflection)

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 115) if not enabled else QColor(235, 252, 255, 220), 1.2))
        painter.drawPath(path)

        inner = QPainterPath()
        inner.addRoundedRect(rect.adjusted(2, 2, -2, -2), max(1, self.radius - 2), max(1, self.radius - 2))
        painter.setPen(QPen(QColor(255, 255, 255, 85), 1))
        painter.drawPath(inner)

        if self._glow > 0 and enabled:
            painter.setPen(QPen(QColor(100, 225, 255, int(150 * self._glow)), 2.2))
            painter.drawPath(path)

        if self.hasFocus() and enabled:
            painter.setPen(QPen(QColor(255, 255, 255, 200), 1, Qt.PenStyle.DotLine))
            painter.drawPath(inner)

        # ---- content: icon / glyph + text ----
        text = self.text()
        icon = self.icon()
        has_icon = bool(self.glyph) or not icon.isNull()
        isz = self.iconSize()
        painter.setFont(self.font())
        tw = self.fontMetrics().horizontalAdvance(text) if text else 0
        total = (isz.width() if has_icon else 0) + (8 if has_icon and text else 0) + tw
        x = rect.center().x() - total / 2
        cy = rect.center().y()

        if has_icon:
            ir = QRectF(x, cy - isz.height() / 2, isz.width(), isz.height())
            if self.glyph:
                draw_glyph(painter, self.glyph, ir, fg)
            else:
                icon.paint(painter, ir.toRect(), Qt.AlignmentFlag.AlignCenter,
                           QIcon.Mode.Normal if enabled else QIcon.Mode.Disabled)
            x += isz.width() + (8 if text else 0)
        if text:
            painter.setPen(fg)
            painter.drawText(QRectF(x, rect.top(), tw + 4, rect.height()),
                             Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, text)
        painter.end()


# An on/off toggle.
class AeroSwitch(QAbstractButton):
    """iOS-style toggle in glass look."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(50, 26)
        self._pos = 0.0
        self._anim = QPropertyAnimation(self, b"knob", self)
        self._anim.setDuration(140)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.toggled.connect(self._on_toggled)

    def getKnob(self):
        return self._pos

    def setKnob(self, v):
        self._pos = v
        self.update()

    knob = Property(float, getKnob, setKnob)

    def _on_toggled(self, checked):
        self._anim.stop()
        self._anim.setStartValue(self._pos)
        self._anim.setEndValue(1.0 if checked else 0.0)
        self._anim.start()

    def setChecked(self, checked):
        super().setChecked(checked)
        self._anim.stop()
        self._pos = 1.0 if checked else 0.0
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        on = QColor(55, 190, 115)
        off = QColor(150, 175, 190)
        track = mix(off, on, self._pos)
        g = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        g.setColorAt(0, mix(track, BLACK, 0.18, 230))
        g.setColorAt(1, mix(track, WHITE, 0.25, 230))
        path = QPainterPath()
        path.addRoundedRect(rect, rect.height() / 2, rect.height() / 2)
        p.fillPath(path, g)
        p.setPen(QPen(QColor(255, 255, 255, 200), 1.2))
        p.drawPath(path)

        d = rect.height() - 4
        x = rect.left() + 2 + (rect.width() - d - 4) * self._pos
        knob = QRectF(x, rect.top() + 2, d, d)
        kg = QLinearGradient(knob.topLeft(), knob.bottomLeft())
        kg.setColorAt(0, QColor(255, 255, 255))
        kg.setColorAt(1, QColor(215, 235, 245))
        p.setPen(QPen(QColor(60, 120, 150, 120), 1))
        p.setBrush(kg)
        p.drawEllipse(knob)
        p.end()


# A drop-down list.
class AeroCombo(QComboBox):
    """Glass-styled combo box (custom painted, native popup list)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFont(Fonts.get(10.5))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(34)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setStyleSheet(
            "QComboBox QAbstractItemView { background: #EAF8FF; color: #0F3550;"
            " border: 1px solid #7CC4E4; selection-background-color: #59B7E8;"
            " selection-color: white; outline: 0; padding: 3px; }"
        )

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        path = QPainterPath()
        path.addRoundedRect(rect, 9, 9)
        enabled = self.isEnabled()
        hover = self.underMouse() and enabled
        g = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        if enabled:
            g.setColorAt(0, QColor(255, 255, 255, 245 if hover else 230))
            g.setColorAt(1, QColor(190, 232, 250, 235 if hover else 215))
        else:
            g.setColorAt(0, QColor(220, 230, 235, 150))
            g.setColorAt(1, QColor(180, 200, 210, 140))
        p.fillPath(path, g)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(100, 200, 240, 230) if hover else QColor(255, 255, 255, 230), 1.4))
        p.drawPath(path)

        p.setFont(self.font())
        p.setPen(QColor(NAVY) if enabled else QColor(100, 120, 135))
        fm = QFontMetrics(self.font())
        text = fm.elidedText(self.currentText(), Qt.TextElideMode.ElideRight, int(rect.width() - 44))
        p.drawText(QRectF(rect.left() + 12, rect.top(), rect.width() - 36, rect.height()),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, text)

        cx, cy = rect.right() - 16, rect.center().y()
        chevron = QPainterPath()
        chevron.moveTo(cx - 5, cy - 2)
        chevron.lineTo(cx, cy + 3)
        chevron.lineTo(cx + 5, cy - 2)
        pen = QPen(QColor(NAVY) if enabled else QColor(120, 140, 150), 2)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.drawPath(chevron)
        p.end()


# A number box with - and + buttons.
class NumberField(QWidget):
    """[-] value [+] control that works well with the glass theme."""

    valueChanged = Signal(float)

    def __init__(self, minimum, maximum, step, decimals=1, suffix="", parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        self.minus = AeroButton("−", radius=8, shadow=False)
        self.plus = AeroButton("+", radius=8, shadow=False)
        for b in (self.minus, self.plus):
            b.setFixedSize(30, 30)
        self.spin = QDoubleSpinBox()
        self.spin.setRange(minimum, maximum)
        self.spin.setSingleStep(step)
        self.spin.setDecimals(decimals)
        if suffix:
            self.spin.setSuffix(f" {suffix}")
        self.spin.setButtonSymbols(QDoubleSpinBox.ButtonSymbols.NoButtons)
        self.spin.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.spin.setFixedWidth(104)
        self.spin.setFont(Fonts.get(10.5))
        self.minus.clicked.connect(lambda: self.spin.stepBy(-1))
        self.plus.clicked.connect(lambda: self.spin.stepBy(1))
        self.spin.valueChanged.connect(self.valueChanged)
        lay.addWidget(self.minus)
        lay.addWidget(self.spin)
        lay.addWidget(self.plus)

    def value(self):
        return self.spin.value()

    def setValue(self, v):
        self.spin.setValue(v)


# The small connection light.
class StatusIndicator(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.mode = "offline"
        self.setFixedSize(32, 32)
        self.icon_online = load_icon("Net046.ico")
        self.icon_offline = load_icon("Net052.ico")

    def set_mode(self, mode):
        self.mode = mode
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        icon = self.icon_offline if self.mode == "offline" else self.icon_online
        color = {"online": QColor(60, 200, 110)}.get(self.mode, QColor(225, 80, 80))
        if icon.isNull():
            c = QPointF(self.width() / 2, self.height() / 2)
            rg = QRadialGradient(c, 14)
            rg.setColorAt(0, mix(color, WHITE, 0.6))
            rg.setColorAt(0.6, color)
            rg.setColorAt(1, with_alpha(color, 0))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(rg)
            p.drawEllipse(c, 14, 14)
            p.setBrush(color)
            p.setPen(QPen(WHITE, 1.5))
            p.drawEllipse(c, 7, 7)
        else:
            icon.paint(p, self.rect(), Qt.AlignmentFlag.AlignCenter)
        p.end()


# A coloured bar with a dot showing where the value lies.
class GaugeBar(QWidget):
    """Thin gradient bar with a marker showing where a value sits in its range."""

    def __init__(self, stops, parent=None):
        super().__init__(parent)
        self.stops = stops
        self.fraction = None
        self.setFixedHeight(14)

    # fraction goes from 0 (left end) to 1 (right end).
    def set_fraction(self, f):
        self.fraction = None if f is None else max(0.0, min(1.0, f))
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        track = QRectF(2, self.height() / 2 - 3, self.width() - 4, 6)
        g = QLinearGradient(track.topLeft(), track.topRight())
        for pos, col in self.stops:
            g.setColorAt(pos, with_alpha(col, 215))
        path = QPainterPath()
        path.addRoundedRect(track, 3, 3)
        p.fillPath(path, g)
        p.setPen(QPen(QColor(255, 255, 255, 190), 1))
        p.drawPath(path)
        if self.fraction is not None:
            x = track.left() + track.width() * self.fraction
            p.setPen(QPen(QColor(20, 60, 90, 200), 1.5))
            p.setBrush(WHITE)
            p.drawEllipse(QPointF(x, track.center().y()), 5.5, 5.5)
        p.end()


# The line chart. compact=True makes the tiny version on the cards.
class LiveChart(QWidget):
    """Time-series chart. `compact=True` gives a sparkline."""

    def __init__(self, parent=None, compact=False):
        super().__init__(parent)
        self.compact = compact
        self.points: list[tuple[float, float]] = []
        self.window_s: float | None = None
        self.unit = ""
        self.decimals = 1
        self.color = QColor(60, 170, 230)
        self.thresholds: list[tuple[float, str]] = []
        self.min_span = 1.0
        self._hover_x: float | None = None
        self.setMouseTracking(not compact)
        self.setMinimumHeight(38 if compact else 220)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    # Hand the chart new points; update() asks for a redraw.
    def set_data(self, points, window_s=None, unit="", decimals=1, color=None,
                 thresholds=(), min_span=1.0):
        self.points = points
        self.window_s = window_s
        self.unit = unit
        self.decimals = decimals
        if color is not None:
            self.color = color
        self.thresholds = list(thresholds)
        self.min_span = min_span
        self.update()

    # Remember the mouse position to show the value under it.
    def mouseMoveEvent(self, event):
        self._hover_x = event.position().x()
        self.update()

    def leaveEvent(self, event):
        self._hover_x = None
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        compact = self.compact

        if compact:
            plot = QRectF(2, 4, w - 4, h - 8)
        else:
            panel = QPainterPath()
            panel.addRoundedRect(QRectF(0, 0, w, h).adjusted(1, 1, -1, -1), 14, 14)
            bg = QLinearGradient(0, 0, 0, h)
            bg.setColorAt(0, QColor(10, 40, 66, 165))
            bg.setColorAt(1, QColor(6, 26, 46, 150))
            p.fillPath(panel, bg)
            p.setPen(QPen(QColor(255, 255, 255, 90), 1.2))
            p.drawPath(panel)
            plot = QRectF(64, 18, w - 64 - 20, h - 18 - 36)

        pts = self.points
        now = time.time()
        if not pts:
            if not compact:
                p.setPen(QColor(210, 235, 250))
                p.setFont(Fonts.get(11))
                p.drawText(QRectF(0, 0, w, h), Qt.AlignmentFlag.AlignCenter, "Waiting for data…")
            p.end()
            return

        if self.window_s:
            t1 = now
            t0 = now - self.window_s
        else:
            t0 = pts[0][0]
            t1 = max(pts[-1][0], t0 + 1)
        vis = [pt for pt in pts if pt[0] >= t0]
        if not vis:
            if not compact:
                p.setPen(QColor(210, 235, 250))
                p.setFont(Fonts.get(11))
                p.drawText(QRectF(0, 0, w, h), Qt.AlignmentFlag.AlignCenter, "No data in this range")
            p.end()
            return
        max_pts = max(50, int(plot.width() * 2))
        if len(vis) > max_pts:
            step = len(vis) // max_pts + 1
            vis = vis[::step] + [vis[-1]]

        vals = [v for _, v in vis]
        vmin, vmax = min(vals), max(vals)
        span = max(vmax - vmin, self.min_span)
        mid = (vmin + vmax) / 2
        lo, hi = mid - span * 0.65, mid + span * 0.65

        # X and Y turn a time and a value into a position in pixels.
        def X(t):
            return plot.left() + (t - t0) / (t1 - t0) * plot.width()

        def Y(v):
            return plot.bottom() - (v - lo) / (hi - lo) * plot.height()

        color = self.color
        label_color = QColor(215, 238, 252)

        if not compact:
            ticks, step = nice_ticks(lo, hi, 5)
            dec = 0 if step >= 1 else min(3, int(math.ceil(-math.log10(step))))
            p.setFont(Fonts.get(8.5))
            for tv in ticks:
                y = Y(tv)
                p.setPen(QPen(QColor(255, 255, 255, 38), 1))
                p.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
                p.setPen(label_color)
                p.drawText(QRectF(0, y - 9, plot.left() - 8, 18),
                           Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, f"{tv:.{dec}f}")
            span_t = t1 - t0
            fmt = "%H:%M:%S" if span_t <= 900 else ("%H:%M" if span_t <= 86400 else "%d.%m %H:%M")
            for i in range(5):
                t = t0 + span_t * i / 4
                x = X(t)
                p.setPen(QPen(QColor(255, 255, 255, 26), 1))
                p.drawLine(QPointF(x, plot.top()), QPointF(x, plot.bottom()))
                p.setPen(label_color)
                rx = min(max(x - 40, 2), w - 82)
                p.drawText(QRectF(rx, plot.bottom() + 8, 80, 18), Qt.AlignmentFlag.AlignCenter,
                           datetime.fromtimestamp(t).strftime(fmt))
            if self.unit:
                p.setFont(Fonts.get(9, bold=True))
                p.drawText(QRectF(10, 0, 120, 18), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self.unit)

            for val, name in self.thresholds:
                if lo <= val <= hi:
                    y = Y(val)
                    p.setPen(QPen(QColor(255, 120, 100, 200), 1.3, Qt.PenStyle.DashLine))
                    p.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
                    p.setFont(Fonts.get(8))
                    p.drawText(QRectF(plot.right() - 120, y - 15, 118, 14),
                               Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, name)

        # --- series ---
        if len(vis) == 1:
            x, y = X(vis[0][0]), Y(vis[0][1])
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(color)
            p.drawEllipse(QPointF(x, y), 4, 4)
        else:
            path = QPainterPath()
            for i, (t, v) in enumerate(vis):
                if i == 0:
                    path.moveTo(X(t), Y(v))
                else:
                    path.lineTo(X(t), Y(v))
            fill = QPainterPath(path)
            fill.lineTo(X(vis[-1][0]), plot.bottom())
            fill.lineTo(X(vis[0][0]), plot.bottom())
            fill.closeSubpath()
            fg = QLinearGradient(0, plot.top(), 0, plot.bottom())
            fg.setColorAt(0, with_alpha(color, 105 if not compact else 130))
            fg.setColorAt(1, with_alpha(color, 0))
            p.fillPath(fill, fg)
            if not compact:
                glow = QPen(with_alpha(color, 55), 6)
                glow.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
                p.setPen(glow)
                p.drawPath(path)
            pen = QPen(color, 2.3 if not compact else 1.8)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.drawPath(path)

        # latest point
        lx, ly = X(vis[-1][0]), Y(vis[-1][1])
        p.setPen(QPen(color, 2))
        p.setBrush(WHITE)
        p.drawEllipse(QPointF(lx, ly), 3.8 if not compact else 3, 3.8 if not compact else 3)

        if not compact:
            # min / max markers
            imin = min(range(len(vis)), key=lambda i: vis[i][1])
            imax = max(range(len(vis)), key=lambda i: vis[i][1])
            p.setFont(Fonts.get(8.5, bold=True))
            for idx, above in ((imax, True), (imin, False)):
                if idx == imin and imin == imax:
                    continue
                t, v = vis[idx]
                x, y = X(t), Y(v)
                p.setPen(QPen(WHITE, 1.3))
                p.setBrush(with_alpha(color, 255))
                p.drawEllipse(QPointF(x, y), 3.5, 3.5)
                p.setPen(WHITE)
                ty = y - 19 if above else y + 5
                tx = min(max(x - 30, plot.left()), plot.right() - 60)
                p.drawText(QRectF(tx, ty, 60, 14), Qt.AlignmentFlag.AlignCenter, f"{v:.{self.decimals}f}")

            # hover crosshair
            hx = self._hover_x
            if hx is not None and plot.left() <= hx <= plot.right():
                t, v = min(vis, key=lambda pt: abs(X(pt[0]) - hx))
                x, y = X(t), Y(v)
                p.setPen(QPen(QColor(255, 255, 255, 140), 1, Qt.PenStyle.DashLine))
                p.drawLine(QPointF(x, plot.top()), QPointF(x, plot.bottom()))
                p.setPen(QPen(WHITE, 2))
                p.setBrush(color)
                p.drawEllipse(QPointF(x, y), 5, 5)
                l1 = f"{v:.{self.decimals}f} {self.unit}"
                l2 = datetime.fromtimestamp(t).strftime("%d.%m.%Y  %H:%M:%S")
                f1, f2 = Fonts.get(10.5, bold=True), Fonts.get(8.5)
                bw = max(QFontMetrics(f1).horizontalAdvance(l1), QFontMetrics(f2).horizontalAdvance(l2)) + 20
                bh = 44
                bx = x + 12 if x + 12 + bw < w - 4 else x - 12 - bw
                by = min(max(y - bh / 2, 4), h - bh - 4)
                box = QPainterPath()
                box.addRoundedRect(QRectF(bx, by, bw, bh), 8, 8)
                p.fillPath(box, QColor(235, 249, 255, 240))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(with_alpha(color, 255), 1.4))
                p.drawPath(box)
                p.setPen(QColor(NAVY))
                p.setFont(f1)
                p.drawText(QRectF(bx, by + 4, bw, 18), Qt.AlignmentFlag.AlignCenter, l1)
                p.setFont(f2)
                p.drawText(QRectF(bx, by + 23, bw, 16), Qt.AlignmentFlag.AlignCenter, l2)
        p.end()


# A short status message that fades in and out.
class Toast(QLabel):
    """Small fading notification at the bottom of its parent window."""

    STYLES = {
        "info": "rgba(15, 50, 80, 225)",
        "success": "rgba(22, 110, 70, 230)",
        "warn": "rgba(190, 110, 20, 235)",
        "error": "rgba(170, 40, 40, 235)",
    }

    def __init__(self, parent):
        super().__init__(parent)
        self.setFont(Fonts.get(11, bold=True))
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.effect = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self.effect)
        self.anim = QPropertyAnimation(self.effect, b"opacity", self)
        self.anim.setDuration(220)
        self.anim.finished.connect(self._finished)
        self._hide_when_done = False
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._fade_out)
        self.hide()

    # Show a message, then start a timer that fades it out.
    def show_message(self, text, kind="info", ms=3200):
        self.setStyleSheet(
            f"QLabel {{ color: white; background: {self.STYLES.get(kind, self.STYLES['info'])};"
            f" border: 1px solid rgba(255,255,255,170); border-radius: 15px; padding: 10px 20px; }}"
        )
        self.setText(text)
        self.adjustSize()
        self.reposition()
        self._hide_when_done = False
        self.show()
        self.raise_()
        self.anim.stop()
        self.anim.setStartValue(self.effect.opacity() if self.isVisible() else 0.0)
        self.anim.setEndValue(1.0)
        self.anim.start()
        self.timer.start(ms)

    # Keep the message centred near the bottom.
    def reposition(self):
        p = self.parentWidget()
        if p:
            self.move((p.width() - self.width()) // 2, p.height() - self.height() - 100)

    def _fade_out(self):
        self._hide_when_done = True
        self.anim.stop()
        self.anim.setStartValue(self.effect.opacity())
        self.anim.setEndValue(0.0)
        self.anim.start()

    def _finished(self):
        if self._hide_when_done:
            self.hide()


# ============================================================================
# Window bases
# ============================================================================

# A window with a background picture.
class BackgroundWidget(QWidget):
    """Window with a 'cover' scaled background image (gradient fallback)."""

    def __init__(self, bg_name):
        super().__init__()
        self._bg = QPixmap(str(asset("backgrounds", bg_name)))
        self._cache = None

    def paintEvent(self, event):
        p = QPainter(self)
        if self._bg.isNull():
            g = QLinearGradient(0, 0, 0, self.height())
            g.setColorAt(0, QColor(135, 208, 247))
            g.setColorAt(0.55, QColor(70, 160, 215))
            g.setColorAt(1, QColor(22, 100, 165))
            p.fillRect(self.rect(), g)
            rg = QRadialGradient(self.width() * 0.25, self.height() * 0.1, self.width() * 0.7)
            rg.setColorAt(0, QColor(255, 255, 255, 120))
            rg.setColorAt(1, QColor(255, 255, 255, 0))
            p.fillRect(self.rect(), rg)
        else:
            if self._cache is None or self._cache.size() != self.size():
                scaled = self._bg.scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                         Qt.TransformationMode.SmoothTransformation)
                x = (scaled.width() - self.width()) // 2
                y = (scaled.height() - self.height()) // 2
                self._cache = scaled.copy(x, y, self.width(), self.height())
            p.drawPixmap(0, 0, self._cache)
        p.end()


# The shared layout for Settings, About and Connection.
class AeroWindow(BackgroundWidget):
    """Secondary window: background, back button and title in the header."""

    def __init__(self, title, bg, size, heading, icon_name=None, title_color="#000000"):
        super().__init__(bg)
        self.setWindowTitle(f"Beacon - {title}")
        self.resize(*size)
        self.setMinimumSize(560, 440)
        self.setWindowIcon(load_icon("LM004.ico"))

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 20)
        root.setSpacing(14)

        header = QHBoxLayout()
        header.setSpacing(12)
        self.exit_button = AeroButton(radius=10)
        icon = load_icon("Sign026.ico")
        if icon.isNull():
            self.exit_button.setText("✕")
        else:
            self.exit_button.setIcon(icon)
        self.exit_button.setIconSize(QSize(26, 26))
        self.exit_button.setFixedSize(40, 40)
        self.exit_button.setToolTip("Close (Esc)")
        self.exit_button.clicked.connect(self.hide)

        self.title_label = make_label(heading, 24, color=title_color)
        header.addWidget(self.exit_button)
        header.addWidget(self.title_label)
        if icon_name:
            pm = load_pixmap(icon_name)
            if not pm.isNull():
                img = QLabel()
                img.setPixmap(pm.scaled(30, 30, Qt.AspectRatioMode.KeepAspectRatio,
                                        Qt.TransformationMode.SmoothTransformation))
                header.addWidget(img)
        header.addStretch()

        self.body = QVBoxLayout()
        self.body.setSpacing(14)
        root.addLayout(header)
        root.addLayout(self.body, 1)

        esc = QShortcut(QKeySequence("Esc"), self)
        esc.activated.connect(self.hide)

    # A scroll area lets the page be longer than the window.
    def scroll_area(self):
        """Transparent scroll area to hold sections; returns (area, layout)."""
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.setStyleSheet("QScrollArea { background: transparent; }")
        area.viewport().setAutoFillBackground(False)
        content = QWidget()
        content.setObjectName("scrollContent")
        content.setStyleSheet("QWidget#scrollContent { background: transparent; }")
        lay = QVBoxLayout(content)
        lay.setContentsMargins(6, 6, 14, 14)
        lay.setSpacing(16)
        area.setWidget(content)
        return area, lay


# Qt style sheet: works much like CSS on websites.
APP_STYLE = """
QToolTip { color: #0F3550; background: #EAF8FF; border: 1px solid #7CC4E4;
           padding: 4px 8px; border-radius: 5px; }
QAbstractSpinBox {
    color: #0F3550;
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 rgba(255,255,255,240), stop:1 rgba(195,234,250,225));
    border: 1px solid rgba(255,255,255,230); border-bottom: 1px solid rgba(60,140,180,150);
    border-radius: 9px; padding: 3px 6px; min-height: 22px; selection-background-color: #3AA0D8; }
QScrollBar:vertical { background: transparent; width: 12px; margin: 2px; }
QScrollBar::handle:vertical { background: rgba(255,255,255,170); border: 1px solid rgba(60,140,180,120);
    border-radius: 5px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: rgba(255,255,255,230); }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QPlainTextEdit { background: rgba(8,32,54,175); color: #CFEFFF; border: 1px solid rgba(255,255,255,100);
    border-radius: 10px; padding: 6px; font-family: Consolas, 'Courier New', monospace; font-size: 9pt; }
"""


# ============================================================================
# Settings window
# ============================================================================

# Layouts (QVBoxLayout = top to bottom, QHBoxLayout = left to right) arrange widgets.
class SettingsWindow(AeroWindow):
    def __init__(self, settings: Settings):
        super().__init__("Settings", "b2.jpg", (680, 640), "Settings", title_color="#164D35")
        self.settings = settings
        self._loaders = []

        area, self.content = self.scroll_area()
        self.body.addWidget(area, 1)

        # ---- Display ----
        lay = self.section("Display")
        self.add_combo(lay, "Temperature unit", "temp_unit",
                       [("Celsius (°C)", "C"), ("Fahrenheit (°F)", "F"), ("Kelvin (K)", "K")])
        self.add_combo(lay, "Pressure unit", "press_unit",
                       [("Hectopascal (hPa)", "hPa"), ("Kilopascal (kPa)", "kPa"),
                        ("Millimetres of mercury (mmHg)", "mmHg"), ("Inches of mercury (inHg)", "inHg")])
        self.add_switch(lay, "24-hour clock", "clock_24h")
        self.add_switch(lay, "Show seconds", "show_seconds")
        self.add_switch(lay, "Keep window on top", "always_on_top")

        # ---- Measurement ----
        lay = self.section("Measurement")
        self.add_combo(lay, "Update interval", "interval",
                       [("1 second", 1), ("2 seconds", 2), ("5 seconds", 5), ("10 seconds", 10),
                        ("30 seconds", 30), ("1 minute", 60)],
                       hint="How often the station is polled")
        self.add_combo(lay, "History length", "history_minutes",
                       [("5 minutes", 5), ("15 minutes", 15), ("30 minutes", 30), ("1 hour", 60),
                        ("3 hours", 180), ("6 hours", 360), ("12 hours", 720), ("24 hours", 1440)],
                       hint="How much data is kept in memory")

        # ---- Alerts ----
        lay = self.section("Alerts", "orange")
        self.add_switch(lay, "Enable alerts", "alerts_enabled")
        self.add_switch(lay, "Play sound on new alert", "alert_sound")
        self.add_number(lay, "Temperature – high", "temp_high", -50, 80, 0.5, 1, "°C")
        self.add_number(lay, "Temperature – low", "temp_low", -50, 80, 0.5, 1, "°C")
        self.add_number(lay, "Humidity – high", "hum_high", 0, 100, 1, 0, "%")
        self.add_number(lay, "Humidity – low", "hum_low", 0, 100, 1, 0, "%")
        self.add_number(lay, "Pressure – high", "press_high", 850, 1100, 1, 0, "hPa")
        self.add_number(lay, "Pressure – low", "press_low", 850, 1100, 1, 0, "hPa")

        # ---- Calibration ----
        lay = self.section("Sensor calibration", "green")
        note = make_label("Offsets are added to every new reading.", 10, color="#286C49")
        lay.addWidget(note)
        self.add_number(lay, "Temperature offset", "temp_offset", -10, 10, 0.1, 1, "°C")
        self.add_number(lay, "Humidity offset", "hum_offset", -30, 30, 0.5, 1, "%")
        self.add_number(lay, "Pressure offset", "press_offset", -50, 50, 0.1, 1, "hPa")

        # ---- Data ----
        lay = self.section("Data & maintenance", "purple")
        self.add_switch(lay, "Start recording to CSV on launch", "autostart_recording")
        btn_row = QHBoxLayout()
        open_logs = AeroButton("Open logs folder", radius=10)
        open_logs.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(get_log_dir()))))
        reset = AeroButton("Reset all settings", radius=10, variant="red")
        reset.clicked.connect(self.confirm_reset)
        btn_row.addWidget(open_logs)
        btn_row.addWidget(reset)
        btn_row.addStretch()
        lay.addLayout(btn_row)

        self.content.addStretch()
        self.settings.changed.connect(lambda _k: self.sync_all())

    # ---- builders ----
    # Creates one titled box on the settings page.
    def section(self, title, theme="blue"):
        frame = GlassFrame(radius=18, theme=theme, hover_effect=False, padding=(18, 14, 18, 14))
        lay = QVBoxLayout(frame)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        lay.addWidget(make_label(title, 15, bold=True, color=THEMES[theme]["text"].name()))
        self.content.addWidget(frame)
        frame._text_color = THEMES[theme]["text"].name()
        lay._frame = frame
        return lay

    # One line: description on the left, control on the right.
    def _row(self, lay, text, widget, hint=None):
        row = QHBoxLayout()
        color = lay._frame._text_color
        left = QVBoxLayout()
        left.setSpacing(0)
        left.addWidget(make_label(text, 11, color=color))
        if hint:
            left.addWidget(make_label(hint, 8.5, color=color))
        row.addLayout(left, 1)
        row.addWidget(widget, 0, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        lay.addLayout(row)

    # Adds a drop-down that is linked to a setting.
    def add_combo(self, lay, text, key, items, hint=None):
        combo = AeroCombo()
        combo.setMinimumWidth(230)
        for label, data in items:
            combo.addItem(label, data)

        def load():
            combo.blockSignals(True)
            combo.setCurrentIndex(max(0, combo.findData(self.settings.get(key))))
            combo.blockSignals(False)

        # lambda is a tiny unnamed function. Here it saves the new choice.
        combo.currentIndexChanged.connect(lambda _i: self.settings.set(key, combo.currentData()))
        self._loaders.append(load)
        load()
        self._row(lay, text, combo, hint)

    # Adds an on/off switch that is linked to a setting.
    def add_switch(self, lay, text, key, hint=None):
        sw = AeroSwitch()

        def load():
            sw.blockSignals(True)
            sw.setChecked(self.settings.get(key))
            sw.blockSignals(False)

        sw.toggled.connect(lambda v: self.settings.set(key, bool(v)))
        self._loaders.append(load)
        load()
        self._row(lay, text, sw, hint)

    # Adds a number box that is linked to a setting.
    def add_number(self, lay, text, key, lo, hi, step, decimals, suffix):
        field = NumberField(lo, hi, step, decimals, suffix)

        def load():
            field.blockSignals(True)
            field.setValue(self.settings.get(key))
            field.blockSignals(False)

        field.valueChanged.connect(lambda v: self.settings.set(key, float(round(v, 3))))
        self._loaders.append(load)
        load()
        self._row(lay, text, field)

    # Refresh every control from the stored settings.
    def sync_all(self):
        for fn in self._loaders:
            fn()

    # Ask before resetting everything.
    def confirm_reset(self):
        ans = QMessageBox.question(self, "Reset settings",
                                   "Reset all settings to their default values?")
        if ans == QMessageBox.StandardButton.Yes:
            self.settings.reset()


# ============================================================================
# About window
# ============================================================================

class AboutWindow(AeroWindow):
    def __init__(self):
        super().__init__("About", "b3.jpg", (680, 600), "About this program",
                         icon_name="Alert002.ico", title_color="#164D35")
        area, lay = self.scroll_area()
        self.body.addWidget(area, 1)

        frame = GlassFrame(radius=20, theme="green", hover_effect=True, padding=(22, 18, 22, 18))
        fl = QVBoxLayout(frame)
        fl.setContentsMargins(0, 0, 0, 0)
        fl.setSpacing(12)
        fl.addWidget(make_label(APP_NAME, 20, color="#155C38"))
        fl.addWidget(make_pill(f"Program version: {PROGRAM_VERSION}", "green", 12))
        fl.addWidget(make_pill(f"Created by: {CREATORS}", "green", 12))
        fl.addWidget(make_pill(
            f"Qt {qVersion()} · Python {platform.python_version()} · {platform.system()} {platform.release()}",
            "green", 10))
        lay.addWidget(frame)

        feat = GlassFrame(radius=20, theme="blue", hover_effect=False, padding=(22, 16, 22, 16))
        feat_l = QVBoxLayout(feat)
        feat_l.setContentsMargins(0, 0, 0, 0)
        feat_l.addWidget(make_label("Keyboard shortcuts", 15, bold=True))
        rows = [
            ("Ctrl+1 / Ctrl+2", "Dashboard / History"),
            ("Ctrl+R", "Start / stop CSV recording"),
            ("Ctrl+E", "Export history as CSV"),
            ("Ctrl+P", "Save a screenshot"),
            ("Ctrl+K", "Connection settings"),
            ("Ctrl+,", "Settings"),
            ("F1", "About"),
            ("F11", "Fullscreen"),
            ("Esc", "Close dialog window"),
            ("Ctrl+Q", "Quit"),
        ]
        html = "<table cellspacing='6'>" + "".join(
            f"<tr><td style='padding-right:18px'><b>{k}</b></td><td>{v}</td></tr>" for k, v in rows
        ) + "</table>"
        lbl = make_label(html, 10.5)
        lbl.setTextFormat(Qt.TextFormat.RichText)
        feat_l.addWidget(lbl)
        lay.addWidget(feat)

        tips = GlassFrame(radius=20, theme="purple", hover_effect=False, padding=(22, 16, 22, 16))
        tl = QVBoxLayout(tips)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.addWidget(make_label("Tips", 15, bold=True))
        tl.addWidget(make_label(
            "• Hover over the history chart to read exact values.<br>"
            "• The pressure forecast needs roughly 5 minutes of data to appear and gets better over a few hours.<br>"
            "• Alert thresholds and calibration offsets live in the settings.",
            10.5, wrap=True))
        tips.findChildren(QLabel)[-1].setTextFormat(Qt.TextFormat.RichText)
        lay.addWidget(tips)
        lay.addStretch()


# ============================================================================
# Connection window
# ============================================================================

class ConnectionWindow(AeroWindow):
    BAUDS = [9600, 19200, 38400, 57600, 115200, 230400, 460800, 921600]

    def __init__(self, settings: Settings, worker: DeviceWorker):
        super().__init__("Connection", "b4.jpg", (680, 680), "Connection settings",
                         icon_name="Net028.ico")
        self.settings = settings
        self.worker = worker
        self.mode = "offline"

        frame = GlassFrame(radius=20, theme="blue", hover_effect=False, padding=(20, 16, 20, 16))
        fl = QVBoxLayout(frame)
        fl.setContentsMargins(0, 0, 0, 0)
        fl.setSpacing(12)

        # Port row
        fl.addWidget(make_label("Serial port", 11, bold=True))
        row = QHBoxLayout()
        self.port_combo = AeroCombo()
        self.refresh_btn = AeroButton("Refresh", radius=10)
        self.refresh_btn.clicked.connect(self.refresh_ports)
        row.addWidget(self.port_combo, 1)
        row.addWidget(self.refresh_btn)
        fl.addLayout(row)

        # Baud row
        fl.addWidget(make_label("Baud rate", 11, bold=True))
        self.baud_combo = AeroCombo()
        for b in self.BAUDS:
            self.baud_combo.addItem(str(b), b)
        self.baud_combo.setCurrentIndex(max(0, self.baud_combo.findData(settings.get("baud"))))
        fl.addWidget(self.baud_combo)

        # Switches

        auto_row = QHBoxLayout()
        auto_row.addWidget(make_label("Reconnect automatically", 11), 1)
        self.auto_switch = AeroSwitch()
        self.auto_switch.setChecked(settings.get("auto_reconnect"))
        auto_row.addWidget(self.auto_switch)
        fl.addLayout(auto_row)

        # Status + buttons
        self.status_pill = make_pill("Not connected", "red", 11, wrap=True)
        fl.addWidget(self.status_pill)
        btns = QHBoxLayout()
        self.connect_btn = AeroButton("Connect", radius=10, variant="green")
        self.disconnect_btn = AeroButton("Disconnect", radius=10, variant="red")
        btns.addWidget(self.connect_btn)
        btns.addWidget(self.disconnect_btn)
        btns.addStretch()
        fl.addLayout(btns)
        self.body.addWidget(frame)

        # Log
        log_head = QHBoxLayout()
        log_head.addWidget(make_label("Event log", 13, bold=True))
        log_head.addStretch()
        clear = AeroButton("Clear", radius=8, shadow=False)
        clear.setFixedHeight(30)
        log_head.addWidget(clear)
        self.body.addLayout(log_head)
        self.console = QPlainTextEdit()
        self.console.setReadOnly(True)
        self.console.setMaximumBlockCount(500)
        self.body.addWidget(self.console, 1)
        clear.clicked.connect(self.console.clear)

        # Wiring
        self.connect_btn.clicked.connect(self.do_connect)
        self.disconnect_btn.clicked.connect(self.worker.cmd_disconnect.emit)
        self.auto_switch.toggled.connect(lambda v: self.settings.set("auto_reconnect", bool(v)))
        self.baud_combo.currentIndexChanged.connect(
            lambda _i: self.settings.set("baud", int(self.baud_combo.currentData())))
        self.port_combo.currentIndexChanged.connect(self._port_changed)
        worker.log.connect(self.add_log)
        worker.state.connect(self.on_state)
        settings.changed.connect(self._on_setting)

        self.refresh_ports(log=False)
        self._update_buttons()
        self.add_log("Ready")

    def _on_setting(self, key):
        self.auto_switch.blockSignals(True)
        self.auto_switch.setChecked(self.settings.get("auto_reconnect"))
        self.auto_switch.blockSignals(False)

    # Fill the list with the serial ports found on this computer.
    def refresh_ports(self, log=True):
        current = self.settings.get("port")
        items = []
        if list_ports is not None:
            try:
                for p in list_ports.comports():
                    items.append((p.device, f"{p.device} – {p.description}"))
            except Exception:
                pass
        detected = len(items)
        if not items:
            names = [f"COM{i}" for i in range(1, 9)] if sys.platform.startswith("win") else \
                ["/dev/ttyUSB0", "/dev/ttyUSB1", "/dev/ttyACM0", "/dev/ttyACM1"]
            items = [(n, f"{n} (not detected)") for n in names]
        if current not in [d for d, _ in items]:
            items.insert(0, (current, f"{current} (saved)"))
        self.port_combo.blockSignals(True)
        self.port_combo.clear()
        for dev, label in items:
            self.port_combo.addItem(label, dev)
        self.port_combo.setCurrentIndex(max(0, self.port_combo.findData(current)))
        self.port_combo.blockSignals(False)
        if log:
            self.add_log(f"Port scan finished – {detected} port(s) detected"
                         + ("" if list_ports else " (install pyserial for port detection)"))

    def _port_changed(self, _i):
        dev = self.port_combo.currentData()
        if dev:
            self.settings.set("port", str(dev))

    # Save the chosen port and speed, then ask the worker to connect.
    def do_connect(self):
        port = self.port_combo.currentData() or self.settings.get("port")
        baud = int(self.baud_combo.currentData())
        self.settings.set("port", str(port))
        self.settings.set("baud", baud)
        self.add_log(f"Connecting to {port} @ {baud}…")
        self.worker.cmd_connect.emit(str(port), baud)

    # Grey out buttons that make no sense right now.
    def _update_buttons(self):
        self.connect_btn.setEnabled(self.mode != "online")
        self.disconnect_btn.setEnabled(self.mode == "online")
        busy = self.mode == "online"
        for w in (self.port_combo, self.baud_combo, self.refresh_btn):
            w.setEnabled(not busy)

    @Slot(str, str)
    # Runs when the connection state changes.
    def on_state(self, mode, msg):
        self.mode = mode
        theme = {"online": "green", "offline": "red"}.get(mode, "red")
        self.status_pill.setStyleSheet(pill_style(theme))
        self.status_pill.setText(msg)
        self._update_buttons()

    @Slot(str)
    # Add a line with the current time to the event log.
    def add_log(self, text):
        self.console.appendPlainText(f"[{datetime.now():%H:%M:%S}] {text}")


# ============================================================================
# Main window
# ============================================================================

# The column titles and row layout used by both recording and export.
CSV_HEADER = ["timestamp", "temperature_c", "humidity_pct", "pressure_hpa"]


def csv_row(r):
    """Turn one Reading into a list of text values for a CSV file."""
    when = datetime.fromtimestamp(r.ts).isoformat(timespec="seconds")
    return [when, f"{r.temperature:.2f}", f"{r.humidity:.2f}", f"{r.pressure:.2f}"]


# The main window. It connects all the other parts.
class MainWindow(BackgroundWidget):
    CARD_ORDER = ("temperature", "humidity", "pressure")

    def __init__(self, settings: Settings):
        super().__init__("b1.jpg")
        self.settings = settings
        self.setWindowTitle(f"Beacon - Weather Station V{PROGRAM_VERSION}")
        self.setWindowIcon(load_icon("LM004.ico"))
        self.resize(1040, 690)
        self.setMinimumSize(940, 640)

        # state
        # A deque is a list that can quickly drop its oldest item.
        self.history: deque[Reading] = deque()
        self.latest: Reading | None = None
        self.stats = {k: {"min": None, "max": None, "sum": 0.0, "n": 0} for k in METRICS}
        self.session_start = time.time()
        self.total_readings = 0
        self.mode = "offline"
        self.status_message = "Starting…"
        self.active_alerts: dict[str, str] = {}
        self._rec_file = None
        self._rec_writer = None
        self._rec_start = 0.0
        self._rec_rows = 0
        self._rec_path: Path | None = None
        self._history_key = "temperature"

        # worker thread
        # Create the second thread and move the worker into it.
        self.thread = QThread()
        self.worker = DeviceWorker(
            settings.get("port"), settings.get("baud"), settings.get("interval"),
            settings.get("auto_reconnect"))
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.start)

        # secondary windows
        self.settings_win = SettingsWindow(settings)
        self.about_win = AboutWindow()
        self.conn_win = ConnectionWindow(settings, self.worker)

        self._build_ui()
        self._build_shortcuts()

        self.worker.reading.connect(self.on_reading)
        self.worker.state.connect(self.on_state)
        
        settings.changed.connect(self.on_setting_changed)

        geo = settings.load_blob("main_geometry")
        if geo:
            self.restoreGeometry(geo)
        if settings.get("always_on_top"):
            self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)

        self.clock_timer = QTimer(self)
        self.clock_timer.timeout.connect(self.on_second)
        self.clock_timer.start(1000)
        self.on_second()

        self.thread.start()
        if settings.get("autostart_recording"):
            QTimer.singleShot(500, lambda: self.record_btn.setChecked(True))

    # ------------------------------------------------------------------ UI
    # Creates the sidebar, the pages and the status bar.
    def _build_ui(self):
        root = QHBoxLayout(self)
        root.setContentsMargins(20, 20, 20, 20)
        root.setSpacing(18)

        root.addWidget(self._build_sidebar())

        right = QVBoxLayout()
        right.setSpacing(14)
        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_dashboard())
        self.stack.addWidget(self._build_history())
        right.addWidget(self.stack, 1)
        right.addWidget(self._build_status_bar())
        root.addLayout(right, 1)

        self.toast = Toast(self)

    # The row of buttons on the left.
    def _build_sidebar(self):
        self.sidebar = GlassFrame(radius=22, theme="blue", hover_effect=False, padding=(10, 14, 10, 14))
        self.sidebar.setFixedWidth(84)
        lay = QVBoxLayout(self.sidebar)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(9)

        def side_button(tooltip, glyph=None, icon_name=None, fallback="", checkable=False, size=32):
            b = AeroButton(glyph=glyph)
            b.setFixedSize(56, 56)
            b.setToolTip(tooltip)
            b.setCheckable(checkable)
            if icon_name:
                icon = load_icon(icon_name)
                if icon.isNull():
                    b.setText(fallback)
                else:
                    b.setIcon(icon)
                    size = 44
            b.setIconSize(QSize(size, size))
            return b

        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        self.nav_dash = side_button("Dashboard  (Ctrl+1)", glyph="grid", checkable=True)
        self.nav_hist = side_button("History  (Ctrl+2)", glyph="chart", checkable=True)
        self.nav_dash.setChecked(True)
        self.nav_group.addButton(self.nav_dash, 0)
        self.nav_group.addButton(self.nav_hist, 1)
        self.nav_group.idClicked.connect(self.switch_page)

        self.record_btn = side_button("Record to CSV  (Ctrl+R)", glyph="record", checkable=True)
        self.record_btn.toggled.connect(self.set_recording)
        self.export_btn = side_button("Export history as CSV  (Ctrl+E)", glyph="export")
        self.export_btn.clicked.connect(self.export_history)
        self.shot_btn = side_button("Save screenshot  (Ctrl+P)", glyph="camera")
        self.shot_btn.clicked.connect(self.save_screenshot)

        self.conn_btn = side_button("Connection  (Ctrl+K)", icon_name="Net028.ico", fallback="COM")
        self.conn_btn.clicked.connect(lambda: show_window(self.conn_win))
        self.set_btn = side_button("Settings  (Ctrl+,)", icon_name="Settings.png", fallback="⚙")
        self.set_btn.clicked.connect(lambda: show_window(self.settings_win))
        self.about_btn = side_button("About  (F1)", icon_name="Alert002.ico", fallback="i")
        self.about_btn.clicked.connect(lambda: show_window(self.about_win))

        def divider():
            d = QFrame()
            d.setFixedHeight(2)
            d.setStyleSheet("background: rgba(255,255,255,130); border-radius: 1px;")
            return d

        for w in (self.nav_dash, self.nav_hist):
            lay.addWidget(w, 0, Qt.AlignmentFlag.AlignHCenter)
        lay.addWidget(divider())
        for w in (self.record_btn, self.export_btn, self.shot_btn):
            lay.addWidget(w, 0, Qt.AlignmentFlag.AlignHCenter)
        lay.addStretch()
        lay.addWidget(divider())
        for w in (self.conn_btn, self.set_btn, self.about_btn):
            lay.addWidget(w, 0, Qt.AlignmentFlag.AlignHCenter)
        return self.sidebar

    def _title(self, text):
        lbl = QLabel(text)
        lbl.setFont(Fonts.get(28))
        lbl.setStyleSheet("color: #06263d; background: transparent;")
        glow = QGraphicsDropShadowEffect(lbl)
        glow.setBlurRadius(22)
        glow.setColor(QColor(80, 190, 255, 170))
        glow.setOffset(0, 0)
        lbl.setGraphicsEffect(glow)
        return lbl

    # ---- Dashboard ----
    # The first page: cards, conditions and alerts.
    def _build_dashboard(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(14)

        top = QHBoxLayout()
        top.addWidget(self._title("Beacon - Weather Station"))
        pm = load_pixmap("LM004.ico")
        if not pm.isNull():
            img = QLabel()
            img.setPixmap(pm.scaled(52, 52, Qt.AspectRatioMode.KeepAspectRatio,
                                    Qt.TransformationMode.SmoothTransformation))
            top.addWidget(img)
        top.addStretch()
        self.badge = QLabel("● OFFLINE")
        self.badge.setFont(Fonts.get(11, bold=True))
        top.addWidget(self.badge)
        lay.addLayout(top)

        cards = QHBoxLayout()
        cards.setSpacing(16)
        self.cards: dict[str, MetricCard] = {}
        for key in self.CARD_ORDER:
            card = MetricCard(key)
            self.cards[key] = card
            cards.addWidget(card, 1)
        lay.addLayout(cards, 1)

        lower = QHBoxLayout()
        lower.setSpacing(16)

        # conditions
        self.cond_frame = GlassFrame(radius=20, theme="green", padding=(18, 14, 18, 14))
        cl = QVBoxLayout(self.cond_frame)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(10)
        cl.addWidget(make_label("Conditions", 15, bold=True, color="#164D35"))
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)
        self.pill_dew = make_pill("–", "green")
        self.pill_feels = make_pill("–", "green")
        self.pill_comfort = make_pill("–", "green")
        self.pill_trend = make_pill("–", "green")
        self.pill_forecast = make_pill("–", "green", wrap=True)
        for r, (a, pa, b, pb) in enumerate([
            ("Dew point", self.pill_dew, "Feels like", self.pill_feels),
            ("Comfort", self.pill_comfort, "Pressure trend", self.pill_trend),
        ]):
            grid.addWidget(make_label(a, 10.5, color="#164D35"), r, 0)
            grid.addWidget(pa, r, 1)
            grid.addWidget(make_label(b, 10.5, color="#164D35"), r, 2)
            grid.addWidget(pb, r, 3)
        grid.addWidget(make_label("Forecast", 10.5, color="#164D35"), 2, 0)
        grid.addWidget(self.pill_forecast, 2, 1, 1, 3)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)
        cl.addLayout(grid)
        cl.addStretch()
        lower.addWidget(self.cond_frame, 3)

        # alerts & session
        self.alert_frame = GlassFrame(radius=20, theme="blue", padding=(18, 14, 18, 14))
        al = QVBoxLayout(self.alert_frame)
        al.setContentsMargins(0, 0, 0, 0)
        al.setSpacing(8)
        al.addWidget(make_label("Alerts & session", 15, bold=True))
        self.ok_pill = make_pill("✔ All readings within limits", "green", 10.5)
        al.addWidget(self.ok_pill)
        self.alert_pills = []
        for _ in range(6):
            pl = make_pill("", "red", 10.5)
            pl.hide()
            al.addWidget(pl)
            self.alert_pills.append(pl)
        al.addStretch()
        self.session_label = make_label("", 10, color=NAVY)
        al.addWidget(self.session_label)
        lower.addWidget(self.alert_frame, 2)
        lay.addLayout(lower)
        return page

    # ---- History ----
    # The second page: the big chart and its controls.
    def _build_history(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(14)
        lay.addWidget(self._title("History"))

        frame = GlassFrame(radius=20, theme="blue", hover_effect=False, padding=(16, 14, 16, 14))
        fl = QVBoxLayout(frame)
        fl.setContentsMargins(0, 0, 0, 0)
        fl.setSpacing(12)

        controls = QHBoxLayout()
        controls.setSpacing(8)
        self.hist_group = QButtonGroup(self)
        self.hist_group.setExclusive(True)
        for key in self.CARD_ORDER:
            b = AeroButton(METRICS[key]["title"], radius=10)
            b.setCheckable(True)
            b.setProperty("metric", key)
            if key == self._history_key:
                b.setChecked(True)
            self.hist_group.addButton(b)
            controls.addWidget(b)
        self.hist_group.buttonClicked.connect(self._history_metric_changed)
        controls.addStretch()
        controls.addWidget(make_label("Range", 10.5))
        self.range_combo = AeroCombo()
        self.range_combo.setMinimumWidth(130)
        for text, secs in [("Last 1 min", 60), ("Last 5 min", 300), ("Last 15 min", 900),
                           ("Last hour", 3600), ("Last 6 hours", 21600), ("Everything", 0)]:
            self.range_combo.addItem(text, secs)
        self.range_combo.setCurrentIndex(1)
        self.range_combo.currentIndexChanged.connect(lambda _i: self.refresh_history())
        controls.addWidget(self.range_combo)
        fl.addLayout(controls)

        self.big_chart = LiveChart()
        fl.addWidget(self.big_chart, 1)

        stats = QHBoxLayout()
        stats.setSpacing(8)
        self.hist_pills = {}
        for name in ("Min", "Max", "Average", "Samples"):
            pl = make_pill(f"{name}: –", "blue", 10.5)
            self.hist_pills[name] = pl
            stats.addWidget(pl)
        stats.addStretch()
        reset_btn = AeroButton("Reset session", radius=10)
        reset_btn.setToolTip("Reset min / max / average statistics")
        reset_btn.clicked.connect(self.reset_stats)
        clear_btn = AeroButton("Clear history", radius=10, variant="red")
        clear_btn.clicked.connect(self.clear_history)
        stats.addWidget(reset_btn)
        stats.addWidget(clear_btn)
        fl.addLayout(stats)
        lay.addWidget(frame, 1)
        return page

    # ---- status bar ----
    # The bottom bar with status and clock.
    def _build_status_bar(self):
        sb = GlassFrame(radius=22, theme="blue", hover_effect=False, padding=(16, 8, 16, 8))
        sb.setFixedHeight(68)
        lay = QHBoxLayout(sb)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        self.indicator = StatusIndicator()
        lay.addWidget(self.indicator)
        col = QVBoxLayout()
        col.setSpacing(0)
        self.status_label = make_label("Starting…", 11, bold=True)
        self.age_label = make_label("Waiting for data…", 9.5)
        col.addWidget(self.status_label)
        col.addWidget(self.age_label)
        lay.addLayout(col)
        lay.addStretch()
        self.rec_label = make_pill("● REC 00:00", "red", 10.5)
        self.rec_label.hide()
        lay.addWidget(self.rec_label)
        clock_col = QVBoxLayout()
        clock_col.setSpacing(0)
        self.time_label = make_label("", 20, align=Qt.AlignmentFlag.AlignRight)
        self.date_label = make_label("", 9.5, align=Qt.AlignmentFlag.AlignRight)
        clock_col.addWidget(self.time_label)
        clock_col.addWidget(self.date_label)
        lay.addLayout(clock_col)
        return sb

    # Connect keyboard keys to functions.
    def _build_shortcuts(self):
        def sc(keys, fn):
            s = QShortcut(QKeySequence(keys), self)
            s.setContext(Qt.ShortcutContext.ApplicationShortcut)
            s.activated.connect(fn)

        sc("Ctrl+1", lambda: self.goto_page(0))
        sc("Ctrl+2", lambda: self.goto_page(1))
        sc("Ctrl+R", lambda: self.record_btn.toggle())
        sc("Ctrl+E", self.export_history)
        sc("Ctrl+P", self.save_screenshot)
        sc("Ctrl+K", lambda: show_window(self.conn_win))
        sc("Ctrl+,", lambda: show_window(self.settings_win))
        sc("F1", lambda: show_window(self.about_win))
        sc("F11", self.toggle_fullscreen)
        sc("Ctrl+Q", self.close)

    # ------------------------------------------------------- conversions
    # Convert a value into the unit the user picked.
    def disp(self, key, value):
        if key == "temperature":
            return convert_temp(value, self.settings.get("temp_unit"))
        if key == "pressure":
            return convert_press(value, self.settings.get("press_unit"))
        return value

    def unit_label(self, key):
        if key == "temperature":
            return TEMP_UNITS[self.settings.get("temp_unit")]
        if key == "pressure":
            return PRESS_UNITS[self.settings.get("press_unit")]
        return "%"

    def decimals(self, key):
        return press_decimals(self.settings.get("press_unit")) if key == "pressure" else 1

    def fmt_temp(self, c):
        u = self.settings.get("temp_unit")
        return f"{convert_temp(c, u):.1f} {TEMP_UNITS[u]}"

    def fmt(self, key, value):
        return f"{self.disp(key, value):.{self.decimals(key)}f}"

    # --------------------------------------------------------- navigation
    def goto_page(self, idx):
        self.nav_group.button(idx).setChecked(True)
        self.switch_page(idx)

    # 0 is the dashboard, 1 is the history.
    def switch_page(self, idx):
        self.stack.setCurrentIndex(idx)
        if idx == 1:
            self.refresh_history()

    def toggle_fullscreen(self):
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    def _history_metric_changed(self, button):
        self._history_key = button.property("metric")
        self.refresh_history()

    # ------------------------------------------------------ incoming data
    @Slot(object)
    # Runs for every new measurement: calibrate, store, check alerts, redraw.
    def on_reading(self, r: Reading):
        s = self.settings
        r = Reading(r.ts, r.temperature + s.get("temp_offset"),
                    max(0.0, min(100.0, r.humidity + s.get("hum_offset"))),
                    r.pressure + s.get("press_offset"))
        self.latest = r
        self.history.append(r)
        self.total_readings += 1
        self._prune_history()
        for key in METRICS:
            v = getattr(r, key)
            st = self.stats[key]
            st["min"] = v if st["min"] is None else min(st["min"], v)
            st["max"] = v if st["max"] is None else max(st["max"], v)
            st["sum"] += v
            st["n"] += 1
        self._evaluate_alerts(r)
        self._write_record(r)
        self.refresh_dashboard()
        if self.stack.currentIndex() == 1:
            self.refresh_history()

    @Slot(str, str)
    def on_state(self, mode, msg):
        prev = self.mode
        self.mode = mode
        self.status_message = msg
        self.indicator.set_mode(mode)
        self.status_label.setText(msg)
        self.refresh_badge()
        if prev != mode and prev:
            if mode == "online":
                self.toast.show_message("Station connected", "success")
            elif mode == "offline" and prev == "online":
                self.toast.show_message("Connection lost", "error")

    

    # Update the LIVE / OFFLINE / ALERT label.
    def refresh_badge(self):
        n = len(self.active_alerts)
        if n and self.mode in ("online"):
            text, bg = f"⚠ {n} ALERT{'S' if n > 1 else ''}", "rgba(215,60,60,225)"
        elif self.mode == "online":
            text, bg = "● LIVE", "rgba(35,150,90,225)"
        else:
            text, bg = "● OFFLINE", "rgba(190,60,60,225)"
        self.badge.setText(text)
        self.badge.setStyleSheet(
            f"color: white; background: {bg}; border: 1px solid rgba(255,255,255,200);"
            " border-radius: 12px; padding: 4px 14px;")

    # Throw away readings that are too old.
    def _prune_history(self):
        cutoff = time.time() - self.settings.get("history_minutes") * 60
        while self.history and self.history[0].ts < cutoff:
            self.history.popleft()
        while len(self.history) > 120000:
            self.history.popleft()

    # ---------------------------------------------------------- alerts
    # Compare the reading with the limits. 'fresh' holds alerts that just started.
    def _evaluate_alerts(self, r: Reading):
        s = self.settings
        new: dict[str, str] = {}
        if s.get("alerts_enabled"):
            if r.temperature >= s.get("temp_high"):
                new["temp_high"] = f"High temperature: {self.fmt_temp(r.temperature)}"
            if r.temperature <= s.get("temp_low"):
                new["temp_low"] = f"Low temperature: {self.fmt_temp(r.temperature)}"
            if r.humidity >= s.get("hum_high"):
                new["hum_high"] = f"High humidity: {r.humidity:.1f} %"
            if r.humidity <= s.get("hum_low"):
                new["hum_low"] = f"Low humidity: {r.humidity:.1f} %"
            if r.pressure >= s.get("press_high"):
                new["press_high"] = f"High pressure: {self.fmt('pressure', r.pressure)} {self.unit_label('pressure')}"
            if r.pressure <= s.get("press_low"):
                new["press_low"] = f"Low pressure: {self.fmt('pressure', r.pressure)} {self.unit_label('pressure')}"
        fresh = [k for k in new if k not in self.active_alerts]
        for k in fresh:
            
            self.conn_win.add_log("ALERT – " + new[k])
        if fresh and s.get("alert_sound"):
            QApplication.beep()
        cleared = [k for k in self.active_alerts if k not in new]
        for k in cleared:
            self.conn_win.add_log("Alert cleared – " + self.active_alerts[k].split(":")[0])
        self.active_alerts = new
        self.refresh_badge()

    # ------------------------------------------------------- recording
    # Start or stop writing readings to a CSV file.
    def set_recording(self, on):
        if on:
            try:
                path = get_log_dir() / f"beacon_{datetime.now():%Y%m%d_%H%M%S}.csv"
                self._rec_file = open(path, "w", newline="", encoding="utf-8")
                self._rec_writer = csv.writer(self._rec_file)
                self._rec_writer.writerow(CSV_HEADER)
            except OSError as exc:
                self.toast.show_message(f"Cannot record: {exc}", "error")
                self.record_btn.blockSignals(True)
                self.record_btn.setChecked(False)
                self.record_btn.blockSignals(False)
                return
            self._rec_path = path
            self._rec_start = time.time()
            self._rec_rows = 0
            self.rec_label.show()
            self.toast.show_message(f"Recording to {path.name}", "success")
        else:
            if self._rec_file:
                try:
                    self._rec_file.close()
                except OSError:
                    pass
                self.toast.show_message(f"Recording saved ({self._rec_rows} rows)", "success")
            self._rec_file = self._rec_writer = None
            self.rec_label.hide()

    # If recording is on, add this reading to the file.
    def _write_record(self, r: Reading):
        if self._rec_writer:
            try:
                self._rec_writer.writerow(csv_row(r))
                self._rec_file.flush()
                self._rec_rows += 1
            except (OSError, ValueError):
                self.record_btn.setChecked(False)
                self.toast.show_message("Recording stopped: write error", "error")

    # Save everything in memory to a CSV file chosen by the user.
    def export_history(self):
        if not self.history:
            self.toast.show_message("Nothing to export yet", "warn")
            return
        default = str(get_log_dir() / f"beacon_history_{datetime.now():%Y%m%d_%H%M%S}.csv")
        path, _ = QFileDialog.getSaveFileName(self, "Export history", default, "CSV files (*.csv)")
        if not path:
            return
        try:
            with open(path, "w", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh)
                w.writerow(CSV_HEADER)
                for r in self.history:
                    w.writerow(csv_row(r))
            self.toast.show_message(f"Exported {len(self.history)} rows", "success")
        except OSError as exc:
            self.toast.show_message(f"Export failed: {exc}", "error")

    # Save a picture of the window.
    def save_screenshot(self):
        default = str(get_log_dir() / f"beacon_{datetime.now():%Y%m%d_%H%M%S}.png")
        path, _ = QFileDialog.getSaveFileName(self, "Save screenshot", default, "PNG image (*.png)")
        if path:
            ok = self.grab().save(path, "PNG")
            self.toast.show_message("Screenshot saved" if ok else "Could not save screenshot",
                                    "success" if ok else "error")

    # Start min / max / average again.
    def reset_stats(self):
        self.stats = {k: {"min": None, "max": None, "sum": 0.0, "n": 0} for k in METRICS}
        self.session_start = time.time()
        self.total_readings = 0
        self.refresh_dashboard()
        self.refresh_history()
        self.toast.show_message("Session statistics reset", "info")

    # Forget all stored readings.
    def clear_history(self):
        self.history.clear()
        self.refresh_dashboard()
        self.refresh_history()
        self.toast.show_message("History cleared", "info")

    # ----------------------------------------------------- UI refreshing
    # How much a value changed over roughly the last 5 minutes.
    def _delta(self, key, seconds=300):
        if len(self.history) < 2:
            return None
        new = self.history[-1]
        target = new.ts - seconds
        old = new
        for r in reversed(self.history):
            old = r
            if r.ts <= target:
                break
        span = new.ts - old.ts
        if span < 30:
            return None
        return getattr(new, key) - getattr(old, key), span

    # Put the latest numbers on the dashboard.
    def refresh_dashboard(self):
        r = self.latest
        s = self.settings
        thresholds = {"temperature": 0.2, "humidity": 1.0, "pressure": 0.2}
        for key, card in self.cards.items():
            card.set_unit(self.unit_label(key))
            st = self.stats[key]
            if r is None:
                card.set_value("–")
                card.set_trend("waiting for data")
                card.set_stats("Min –   Max –   Avg –")
                card.set_gauge(None)
                card.set_series([], key)
                continue
            v = getattr(r, key)
            card.set_value(self.fmt(key, v))
            lo, hi = METRICS[key]["gauge"]
            card.set_gauge((v - lo) / (hi - lo))
            d = self._delta(key)
            if d is None:
                card.set_trend("● measuring trend…")
            else:
                dv, span = d
                if key == "temperature":
                    shown = convert_temp_delta(dv, s.get("temp_unit"))
                elif key == "pressure":
                    shown = convert_press(dv, s.get("press_unit"))
                else:
                    shown = dv
                span_txt = "5 min" if span >= 270 else (f"{span / 60:.1f} min" if span >= 90 else f"{int(span)} s")
                dec = self.decimals(key) if key != "pressure" else max(1, press_decimals(s.get("press_unit")))
                if abs(dv) < thresholds[key]:
                    card.set_trend(f"● steady · {span_txt}")
                else:
                    arrow = "▲" if dv > 0 else "▼"
                    card.set_trend(f"{arrow} {shown:+.{dec}f} {self.unit_label(key)} · {span_txt}")
            dec = self.decimals(key)
            card.set_stats(f"Min {self.disp(key, st['min']):.{dec}f}   "
                           f"Max {self.disp(key, st['max']):.{dec}f}   "
                           f"Avg {self.disp(key, st['sum'] / st['n']):.{dec}f}")
            recent = [(x.ts, self.disp(key, getattr(x, key))) for x in list(self.history)[-300:]]
            card.set_series(recent, key, self.unit_label(key), dec)

        if r is not None:
            dp = dew_point(r.temperature, r.humidity)
            self.pill_dew.setText(self.fmt_temp(dp))
            self.pill_feels.setText(self.fmt_temp(feels_like(r.temperature, r.humidity)))
            self.pill_comfort.setText(comfort_text(r.temperature, r.humidity, dp))
            rate, forecast = pressure_forecast(self.history, r.pressure)
            if rate is None:
                self.pill_trend.setText("calculating…")
            else:
                shown = convert_press(rate, s.get("press_unit"))
                word = "Rising" if rate >= 0.5 else ("Falling" if rate <= -0.5 else "Steady")
                self.pill_trend.setText(f"{word} {shown:+.{max(1, press_decimals(s.get('press_unit')))}f} "
                                        f"{self.unit_label('pressure')}/3h")
            self.pill_forecast.setText(forecast)
        else:
            for pl in (self.pill_dew, self.pill_feels, self.pill_comfort, self.pill_trend, self.pill_forecast):
                pl.setText("–")

        # alerts
        items = list(self.active_alerts.values())
        self.ok_pill.setVisible(not items)
        for i, pl in enumerate(self.alert_pills):
            if i < len(items):
                pl.setText("⚠ " + items[i])
                pl.show()
            else:
                pl.hide()
        self.alert_frame.apply_theme("red" if items else "blue")
        self.update_session_label()

    def update_session_label(self):
        """Show how long the app has run and how many readings arrived."""
        up = int(time.time() - self.session_start)
        self.session_label.setText(
            f"Session {up // 3600:02d}:{up % 3600 // 60:02d}:{up % 60:02d}  ·  "
            f"{self.total_readings} readings  ·  every {self.settings.get('interval')} s")

    # Redraw the history chart and its numbers.
    def refresh_history(self):
        key = self._history_key
        meta = METRICS[key]
        secs = self.range_combo.currentData()
        # A cutoff of 0 means "keep everything".
        cutoff = time.time() - secs if secs else 0
        pts = [(r.ts, self.disp(key, getattr(r, key))) for r in self.history if r.ts >= cutoff]
        s = self.settings
        th = []
        if s.get("alerts_enabled"):
            if key == "temperature":
                th = [(convert_temp(s.get("temp_high"), s.get("temp_unit")), "alert high"),
                      (convert_temp(s.get("temp_low"), s.get("temp_unit")), "alert low")]
            elif key == "humidity":
                th = [(s.get("hum_high"), "alert high"), (s.get("hum_low"), "alert low")]
            else:
                th = [(convert_press(s.get("press_high"), s.get("press_unit")), "alert high"),
                      (convert_press(s.get("press_low"), s.get("press_unit")), "alert low")]
        min_span = {"temperature": 1.0 if s.get("temp_unit") != "F" else 2.0,
                    "humidity": 4.0,
                    "pressure": {"hPa": 2.0, "kPa": 0.2, "mmHg": 1.5, "inHg": 0.06}[s.get("press_unit")]}[key]
        self.big_chart.set_data(pts, secs or None, self.unit_label(key), self.decimals(key),
                                meta["color"], th, min_span)
        dec = self.decimals(key)
        if pts:
            vals = [v for _, v in pts]
            self.hist_pills["Min"].setText(f"Min: {min(vals):.{dec}f}")
            self.hist_pills["Max"].setText(f"Max: {max(vals):.{dec}f}")
            self.hist_pills["Average"].setText(f"Average: {sum(vals) / len(vals):.{dec}f}")
            self.hist_pills["Samples"].setText(f"Samples: {len(vals)}")
        else:
            for name, pl in self.hist_pills.items():
                pl.setText(f"{name}: –")

    # Runs once per second to update the clock and timers.
    def on_second(self):
        s = self.settings
        now = datetime.now()
        seconds = ":%S" if s.get("show_seconds") else ""
        if s.get("clock_24h"):
            txt = now.strftime(f"%H:%M{seconds}")
        else:
            txt = now.strftime(f"%I:%M{seconds} %p").lstrip("0")
        self.time_label.setText(txt)
        self.date_label.setText(now.strftime("%A, %d %B %Y"))

        if self.latest:
            age = int(time.time() - self.latest.ts)
            stale = age > max(6, 3 * s.get("interval")) and self.mode == "online"
            self.age_label.setText(f"No new data for {age} s" if stale else f"Last update {age} s ago")
        else:
            self.age_label.setText("Waiting for data…")

        if self._rec_file:
            e = int(time.time() - self._rec_start)
            self.rec_label.setText(f"● REC {e // 60:02d}:{e % 60:02d}  ·  {self._rec_rows} rows")

        if self.stack.currentIndex() == 1:
            self.refresh_history()
        if self.latest:
            self.update_session_label()

    # React immediately when the user changes a setting.
    def on_setting_changed(self, key):
        s = self.settings
        if key == "interval":
            self.worker.cmd_interval.emit(int(s.get("interval")) * 1000)
        elif key == "auto_reconnect":
            self.worker.cmd_auto.emit(s.get("auto_reconnect"))
        elif key == "history_minutes":
            self._prune_history()
        elif key == "always_on_top":
            was_visible = self.isVisible()
            self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, s.get("always_on_top"))
            if was_visible:
                self.show()
        if self.latest:
            self._evaluate_alerts(self.latest)
        self.refresh_dashboard()
        self.refresh_history()
        self.on_second()

    # ------------------------------------------------------------ events
    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "toast"):
            self.toast.reposition()

    # Tidy up before closing: save the window position and stop the thread.
    def closeEvent(self, event):
        self.settings.save_blob("main_geometry", self.saveGeometry())
        if self._rec_file:
            self.record_btn.setChecked(False)
        for w in (self.settings_win, self.about_win, self.conn_win):
            w.close()
        self.worker.cmd_shutdown.emit()
        self.thread.wait(3000)
        super().closeEvent(event)


# One big card on the dashboard.
class MetricCard(GlassFrame):
    """One big measurement card: title, value, trend, gauge, stats, sparkline."""

    def __init__(self, key):
        meta = METRICS[key]
        super().__init__(radius=22, theme=meta["theme"], padding=(18, 14, 18, 12))
        self.key = key
        self.meta = meta
        text = THEMES[meta["theme"]]["text"].name()
        self._text = text
        self._unit = ""
        self.setMinimumHeight(250)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)

        head = QHBoxLayout()
        head.addWidget(make_label(meta["title"].upper(), 11.5, bold=True, color=text))
        head.addStretch()
        lay.addLayout(head)

        self.value_label = QLabel("–")
        self.value_label.setFont(Fonts.get(38))
        self.value_label.setTextFormat(Qt.TextFormat.RichText)
        self.value_label.setStyleSheet(f"color: {text}; background: transparent;")
        lay.addWidget(self.value_label)

        self.trend_label = make_pill("waiting for data", meta["theme"], 10)
        self.trend_label.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        lay.addWidget(self.trend_label, 0, Qt.AlignmentFlag.AlignLeft)

        self.gauge = GaugeBar(meta["stops"])
        lay.addWidget(self.gauge)

        self.stats_label = make_label("Min –   Max –   Avg –", 10, color=text)
        lay.addWidget(self.stats_label)

        self.spark = LiveChart(compact=True)
        lay.addWidget(self.spark, 1)

    def set_unit(self, unit):
        self._unit = unit

    # Show the big number with its unit (uses a bit of HTML).
    def set_value(self, text):
        unit = f"<span style='font-size:16pt'> {self._unit}</span>" if text != "–" else ""
        self.value_label.setText(f"{text}{unit}")

    def set_trend(self, text):
        self.trend_label.setText(text)

    def set_stats(self, text):
        self.stats_label.setText(text)

    def set_gauge(self, fraction):
        self.gauge.set_fraction(fraction)

    # Give the small chart its points.
    def set_series(self, points, key, unit="", decimals=1):
        color = mix(self.meta["color"], BLACK, 0.35)
        span = {"temperature": 1.0, "humidity": 4.0, "pressure": 0.6}[key]
        self.spark.set_data(points, 300, unit, decimals, color, (), span)


# ============================================================================
# Entry point
# ============================================================================

# The program starts here.
def main():
    # Every Qt program needs exactly one QApplication.
    app = QApplication(sys.argv)
    app.setApplicationName("Beacon")
    app.setOrganizationName("Beacon")
    app.setStyleSheet(APP_STYLE)
    Fonts.load()
    app.setWindowIcon(load_icon("LM004.ico"))

    settings = Settings()
    window = MainWindow(settings)
    window.show()
    # app.exec() keeps the window open until the user quits.
    sys.exit(app.exec())


# Only start the app when this file is run directly.
if __name__ == "__main__":
    main()
