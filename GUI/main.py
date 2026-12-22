# Written by Levin Boehler, started on 29.09.2026 at 18:36
# Recoded in PySide6 by Levin at 31.10.2026 at 10:51
# Recoded yet again by Levin at 22.12.2026 at 15:45
# 2nd recode well et schäiss ausgesinn huet.
# Happy christmas!

# NOTICE: Most of this is vibe coded but in a way that there is enough comments for almost anyone to understand it.
#         I also made sure that I understand most of what's happening here.

#
# Imports
#

# Graphical User Interface Library
from typing import Optional

from PySide6.QtWidgets import (
    QApplication,
    QWidget,
    QFrame,
    QVBoxLayout,
    QLabel,
    QPushButton,
    QHBoxLayout,
    QGraphicsDropShadowEffect,
    QStyle,
    QFormLayout,
    QStyleOptionButton,
    QComboBox
)
from PySide6.QtCore import (
    QSize,
    Qt,
    QTime,
    QTimer,
    QPropertyAnimation,
    QEasingCurve,
    Property,
    QRectF
)
# System libraries
import sys
from pathlib import Path

# For image loading
# Vum Grafik Design Kuer
# -> Icons fir buttons an esou
# -> PNG fir backgrounds
from PySide6.QtGui import (
    QPixmap, 
    QIcon,
    QFontDatabase,
    QFont,
    QColor,
    QPen,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QIcon
    )
# For image paths
from pathlib import Path

# Other system libraries
import os

# Mäin geilen sorteier programm

import data_handler

# Constants

APP_NAME = "Beacon - Weather Station"
# First number = whole new version, second number = new feature, third number = patches / bug fixing
PROGRAM_VERSION = "0.6.0"
# Get the base folder, the folder that this file is saved in.
# Parent stands for nothing else but the folder which contains this file.
BASE_DIR = Path(__file__).resolve().parent
# Assets folder, it's just a folder named assets in the base folder.
ASSET_DIR = BASE_DIR / "assets"
DEFAULT_PORT = "COM_3"
DEFAULT_BAUDRATE = 115200
REFRESH_INTERVAL_MS = 1000

# Reusable functions / Icon loading, background loading, styles, etc.

def asset_path(*parts: str) -> Path:
    # Return an asset path relative to this file
    return ASSET_DIR.joinpath(*parts)

def apply_glass_button_style(button, radius=18):

    button.setStyleSheet(f"""
        QPushButton {{
            background: qlineargradient(
                x1: 0, y1: 0,
                x2: 0, y2: 1,

                stop: 0 rgba(255, 255, 255, 230),
                stop: 0.25 rgba(220, 248, 255, 195),
                stop: 1 rgba(130, 210, 240, 175)
            );

            border: 1px solid rgba(255, 255, 255, 230);
            border-bottom: 1px solid rgba(75, 155, 190, 110);

            border-radius: {radius}px;
        }}

        QPushButton:hover {{
            background: qlineargradient(
                x1: 0, y1: 0,
                x2: 0, y2: 1,
                stop: 0 rgba(255, 255, 255, 250),
                stop: 1 rgba(190, 235, 250, 220)
            );

            border: 1px solid white;
        }}

        QPushButton:pressed {{
            background-color: rgba(100, 190, 225, 210);
            border: 1px solid rgba(255, 255, 255, 180);
        }}
    """)

def apply_label_style(label: QLabel, *, color: str = "#164D35") -> None:
    label.setStyleSheet(
        f"""
                QLabel {{
                    color: {color};
                    background: rgba(235, 255, 242, 165);
                    border: 1px solid rgba(255, 255, 255, 210);
                    border-radius: 9px;
                    padding: 8px 11px;
                }}
                """
    )

def load_icon(icon):
        BASE_DIR = Path(__file__).resolve().parent
        icon_path = BASE_DIR / "assets" / "icons" / icon
        return icon_path    

def load_fonts():
    fonts_dir = os.path.join(BASE_DIR, "assets", "fonts")

    regular_id = QFontDatabase.addApplicationFont(
        os.path.join(fonts_dir, "FrutigerAero.ttf")
    )

    bold_id = QFontDatabase.addApplicationFont(
        os.path.join(fonts_dir, "Frutiger_bold.ttf")
    )

    regular_font = (
        QFontDatabase.applicationFontFamilies(regular_id)[0]
        if regular_id != -1 else QFont().defaultFamily()
    )

    bold_font = (
        QFontDatabase.applicationFontFamilies(bold_id)[0]
        if bold_id != -1 else regular_font
    )

    return regular_font, bold_font

#
# Other classes
#

#These classes are a replacement for QFrames, QPushbuttons, etc. automatically adding all styles
# AKA less code Levin happy :D -> Levin faul



class GlassFrame(QFrame):
    def __init__(
        self,
        parent=None,
        radius=16,
        shadow=True,
        hover_effect=True,
        theme="blue"
    ):
        super().__init__(parent)

        self.radius = radius
        self.hover_enabled = hover_effect
        self._glow = 0.0

        # Theme selection
        self.theme = theme.lower()

        if self.theme not in ("blue", "green"):
            self.theme = "blue"

        # Theme colors
        if self.theme == "green":
            self.shadow_color = QColor(30, 160, 90, 90)
            self.glow_color = QColor(120, 255, 165)

            self.glass_colors = [
                QColor(235, 255, 240, 135),
                QColor(160, 235, 185, 100),
                QColor(90, 200, 135, 95),
                QColor(35, 145, 95, 120)
            ]

            self.bottom_color = QColor(0, 120, 65, 50)

        else:
            self.shadow_color = QColor(25, 130, 190, 85)
            self.glow_color = QColor(100, 220, 255)

            self.glass_colors = [
                QColor(220, 250, 255, 125),
                QColor(135, 215, 245, 85),
                QColor(75, 175, 220, 80),
                QColor(30, 130, 195, 115)
            ]

            self.bottom_color = QColor(0, 100, 170, 45)

        self.setAttribute(
            Qt.WidgetAttribute.WA_TranslucentBackground
        )

        self.setFrameShape(QFrame.Shape.NoFrame)

        self.setContentsMargins(14, 12, 14, 12)

        # Glass shadow
        if shadow:
            self.shadow_effect = QGraphicsDropShadowEffect(self)

            self.shadow_effect.setBlurRadius(22)
            self.shadow_effect.setOffset(0, 4)
            self.shadow_effect.setColor(self.shadow_color)

            self.setGraphicsEffect(self.shadow_effect)

        # Hover glow animation
        self.glow_animation = QPropertyAnimation(
            self, b"glow", self
        )

        self.glow_animation.setDuration(180)

        self.glow_animation.setEasingCurve(
            QEasingCurve.Type.OutCubic
        )

    # Animated glow property
    def getGlow(self):
        return self._glow

    def setGlow(self, value):
        self._glow = value
        self.update()

    glow = Property(float, getGlow, setGlow)

    # Hover effects
    def enterEvent(self, event):
        if self.hover_enabled:
            self.glow_animation.stop()

            self.glow_animation.setStartValue(self._glow)
            self.glow_animation.setEndValue(1.0)

            self.glow_animation.start()

        super().enterEvent(event)

    def leaveEvent(self, event):
        if self.hover_enabled:
            self.glow_animation.stop()

            self.glow_animation.setStartValue(self._glow)
            self.glow_animation.setEndValue(0.0)

            self.glow_animation.start()

        super().leaveEvent(event)

    # Glass painting
    def paintEvent(self, event):
        painter = QPainter(self)

        painter.setRenderHint(
            QPainter.RenderHint.Antialiasing
        )

        painter.setRenderHint(
            QPainter.RenderHint.SmoothPixmapTransform
        )

        rect = QRectF(self.rect()).adjusted(
            1, 1, -1, -1
        )

        # Main rounded glass shape
        path = QPainterPath()

        path.addRoundedRect(
            rect,
            self.radius,
            self.radius
        )

        # Main glass gradient
        glass = QLinearGradient(
            rect.topLeft(),
            rect.bottomLeft()
        )

        glass.setColorAt(0.0, self.glass_colors[0])
        glass.setColorAt(0.30, self.glass_colors[1])
        glass.setColorAt(0.65, self.glass_colors[2])
        glass.setColorAt(1.0, self.glass_colors[3])

        painter.fillPath(path, glass)

        # Top reflective shine
        reflection = QLinearGradient(
            rect.topLeft(),
            rect.topLeft() + rect.bottomLeft() * 0.48
        )

        reflection.setColorAt(
            0.0, QColor(255, 255, 255, 115)
        )

        reflection.setColorAt(
            0.45, QColor(255, 255, 255, 35)
        )

        reflection.setColorAt(
            1.0, QColor(255, 255, 255, 0)
        )

        painter.fillPath(path, reflection)

        # Bottom glass depth
        bottom = QLinearGradient(
            rect.center().x(),
            rect.center().y(),
            rect.center().x(),
            rect.bottom()
        )

        bottom.setColorAt(
            0.0, QColor(0, 0, 0, 0)
        )

        bottom.setColorAt(
            1.0, self.bottom_color
        )

        painter.fillPath(path, bottom)

        # Outer reflective border
        painter.setBrush(Qt.BrushStyle.NoBrush)

        painter.setPen(
            QPen(
                QColor(230, 252, 255, 190),
                1.4
            )
        )

        painter.drawPath(path)

        # Inner glass border
        inner_rect = rect.adjusted(
            2, 2, -2, -2
        )

        inner_path = QPainterPath()

        inner_path.addRoundedRect(
            inner_rect,
            max(1, self.radius - 2),
            max(1, self.radius - 2)
        )

        painter.setPen(
            QPen(
                QColor(255, 255, 255, 75),
                1
            )
        )

        painter.drawPath(inner_path)

        # Animated theme-colored hover glow
        if self._glow > 0:
            glow_color = QColor(self.glow_color)

            glow_color.setAlpha(
                int(110 * self._glow)
            )

            painter.setPen(
                QPen(glow_color, 2.5)
            )

            painter.drawPath(path)

            # Subtle inner hover highlight
            painter.setPen(
                QPen(
                    QColor(
                        255, 255, 255,
                        int(65 * self._glow)
                    ),
                    1.5
                )
            )

            painter.drawPath(inner_path)

        painter.end()

class AeroButton(QPushButton):
    def __init__(
        self,
        text="",
        parent=None,
        radius=10,
        shadow=True,
        hover=True,
        hover_effect=None
    ):
        super().__init__(text, parent)

        if hover_effect is not None:
            hover = hover_effect

        self.radius = radius
        self.hover_enabled = hover
        self._glow = 0.0

        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)

        self.setMinimumHeight(34)

        # Smooth hover animation
        self.glow_animation = QPropertyAnimation(
            self, b"glow", self
        )
        self.glow_animation.setDuration(200)
        self.glow_animation.setEasingCurve(
            QEasingCurve.Type.OutCubic
        )

        # Soft blue shadow
        if shadow:
            self.shadow_effect = QGraphicsDropShadowEffect(self)
            self.shadow_effect.setBlurRadius(15)
            self.shadow_effect.setOffset(0, 3)
            self.shadow_effect.setColor(
                QColor(25, 125, 190, 90)
            )
            self.setGraphicsEffect(self.shadow_effect)

    # Animated glow property
    def getGlow(self):
        return self._glow

    def setGlow(self, value):
        self._glow = value
        self.update()

    glow = Property(float, getGlow, setGlow)

    # Hover animation
    def enterEvent(self, event):
        if self.hover_enabled and self.isEnabled():
            self.glow_animation.stop()
            self.glow_animation.setStartValue(self._glow)
            self.glow_animation.setEndValue(1.0)
            self.glow_animation.start()

        super().enterEvent(event)

    def leaveEvent(self, event):
        if self.hover_enabled:
            self.glow_animation.stop()
            self.glow_animation.setStartValue(self._glow)
            self.glow_animation.setEndValue(0.0)
            self.glow_animation.start()

        super().leaveEvent(event)

    # Custom Aero painting
    def paintEvent(self, event):
        painter = QPainter(self)

        painter.setRenderHint(
            QPainter.RenderHint.Antialiasing
        )

        painter.setRenderHint(
            QPainter.RenderHint.SmoothPixmapTransform
        )

        rect = QRectF(self.rect()).adjusted(
            1, 1, -1, -1
        )

        path = QPainterPath()
        path.addRoundedRect(
            rect,
            self.radius,
            self.radius
        )

        # Button state
        pressed = self.isDown()
        enabled = self.isEnabled()
        checked = self.isCheckable() and self.isChecked()

        # Main glass gradient
        gradient = QLinearGradient(
            rect.topLeft(),
            rect.bottomLeft()
        )

        if not enabled:
            gradient.setColorAt(
                0.0, QColor(185, 205, 215, 130)
            )
            gradient.setColorAt(
                1.0, QColor(115, 150, 170, 110)
            )

        elif pressed or checked:
            gradient.setColorAt(
                0.0, QColor(45, 145, 195, 220)
            )
            gradient.setColorAt(
                0.5, QColor(35, 125, 185, 225)
            )
            gradient.setColorAt(
                1.0, QColor(20, 95, 155, 235)
            )

        else:
            gradient.setColorAt(
                0.0, QColor(235, 252, 255, 220)
            )
            gradient.setColorAt(
                0.35, QColor(145, 220, 250, 190)
            )
            gradient.setColorAt(
                0.7, QColor(80, 180, 225, 185)
            )
            gradient.setColorAt(
                1.0, QColor(40, 135, 195, 210)
            )

        painter.fillPath(path, gradient)

        # Top glossy reflection
        if not pressed:
            reflection = QLinearGradient(
                rect.topLeft(),
                rect.topLeft() + rect.bottomLeft() * 0.55
            )

            reflection.setColorAt(
                0.0, QColor(255, 255, 255, 145)
            )
            reflection.setColorAt(
                0.45, QColor(255, 255, 255, 45)
            )
            reflection.setColorAt(
                1.0, QColor(255, 255, 255, 0)
            )

            painter.fillPath(path, reflection)

        # Outer glass border
        painter.setBrush(Qt.BrushStyle.NoBrush)

        border_color = (
            QColor(255, 255, 255, 115)
            if not enabled
            else QColor(235, 252, 255, 220)
        )

        painter.setPen(
            QPen(border_color, 1.2)
        )

        painter.drawPath(path)

        # Inner border
        inner_rect = rect.adjusted(2, 2, -2, -2)

        inner_path = QPainterPath()
        inner_path.addRoundedRect(
            inner_rect,
            max(1, self.radius - 2),
            max(1, self.radius - 2)
        )

        painter.setPen(
            QPen(
                QColor(255, 255, 255, 85),
                1
            )
        )

        painter.drawPath(inner_path)

        # Animated hover glow
        if self._glow > 0 and enabled:
            glow_color = QColor(
                100,
                225,
                255,
                int(150 * self._glow)
            )

            painter.setPen(
                QPen(glow_color, 2.2)
            )

            painter.drawPath(path)

        # Preserve native button text and icons
        option = QStyleOptionButton()
        self.initStyleOption(option)

        painter.setPen(Qt.PenStyle.NoPen)

        self.style().drawControl(
            QStyle.ControlElement.CE_PushButtonLabel,
            option,
            painter,
            self
        )

        painter.end()

class StatusIndicator(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)

        self.connected = False
        self.setFixedSize(32, 32)

        self.icon_connected = QIcon(os.path.join(
                    BASE_DIR, "assets", "icons", "Net046.ico"
        ))
        self.icon_disconnected = QIcon(os.path.join(
                    BASE_DIR, "assets", "icons", "Net052.ico"
        ))

        self.setConnected(False)

    def setConnected(self, connected):
        self.connected = connected

        self.icon = (
            self.icon_connected if connected
            else self.icon_disconnected
        )

        print("Icon loaded:", not self.icon.isNull())
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        self.icon.paint(
            painter,
            self.rect(),
            Qt.AlignmentFlag.AlignCenter
        )

# Notice: 2nd recode restructured all of this crappy code to be more organized.
# I also used Upper CamelCase this time for the window names.
#
# WINDOWS
#

# Background window
# This is basically used in every window next just to not repeat the background creation process.
# Because yet again, Levin = faul :D

class BackgroundWindow(QWidget):
    def __init__(self, background_name: str, parent: Optional[QWidget] = None):
        super().__init__(parent)
        # Put the image into a pixmap
        self.background_pixmap = QPixmap(str(asset_path("backgrounds", background_name)))
        # Create a label to put the image inside of
        self.background_label = QLabel(self)
        self.background_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        # Put the label in the background
        self.background_label.lower()
        # Make the image scalable to a ratio that it isn't stretched.
        self.background_label.setScaledContents(True)
        # Detect if the image got loaded or not. To prevent crashes :D
        if self.background_pixmap.isNull():
            # Hide the background if it isn't loaded
            self.background_label.hide()
        else:
            # Load the background if it is loaded
            self.background_label.setPixmap(self.background_pixmap)

    def resizeEvent(self, event) -> None:
        self.background_label.setGeometry(self.rect())
        super().resizeEvent(event)

# Settings window

class SettingsWindow(BackgroundWindow):
    def __init__(self, regular_font: str, bold_font: str):
        # Just call the imported class in this class and it'll create the background for you with the corresponding file name
        # Easy peasy
        super().__init__("b2.jpg")
        self.setWindowTitle("Settings")
        self.resize(600, 400)
        self.regular_font = regular_font
        self.bold_font = bold_font

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 20, 22, 20)
        root.setSpacing(16)

        header = QHBoxLayout()
        close_button = AeroButton()
        close_button.setIcon(load_icon("Sign026.ico"))
        close_button.setIconSize(QSize(24, 24))
        close_button.setFixedSize(42, 42)
        close_button.setToolTip("Close Settings")
        close_button.clicked.connect(self.hide)

        title = QLabel("Settings")
        title.setFont(QFont(regular_font, 26))
        title.setStyleSheet("color: #164D35; background: transparent;")
        header.addWidget(close_button)
        header.addWidget(title)
        header.addStretch()
        root.addLayout(header)

        panel = GlassFrame(theme="green", radius=20)
        panel_layout = QVBoxLayout(panel)
        heading = QLabel("Application settings")
        heading.setFont(QFont(bold_font, 16))
        heading.setStyleSheet("color: #155C38; background: transparent;")
        description = QLabel("Serial Port and baud-rate settings are available in Connection.")
        description.setWordWrap(True)
        description.setStyleSheet("color: #245B43; background: transparent;")
        panel_layout.addWidget(heading)
        panel_layout.addWidget(description)
        panel_layout.addStretch()
        root.addWidget(panel)

class AboutWindow(BackgroundWindow):
    def __init__(self, regular_font: str, bold_font: str):
        # This is basically just a copy of the settingswindow just with modified parameters
        super().__init__("b3.jpg")
        self.setWindowTitle("About")
        self.resize(600, 400)
        self.regular_font = regular_font
        self.bold_font = bold_font

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 20, 22, 20)

        header = QHBoxLayout()
        close_button = AeroButton()
        close_button.setIcon(load_icon("Sign026.ico"))
        close_button.setIconSize(QSize(24, 24))
        close_button.setFixedSize(42, 42)
        close_button.setToolTip("Close about window")
        close_button.clicked.connect(self.hide)

        title = QLabel("About Beacon")
        title.setFont(QFont(regular_font, 25))
        title.setStyleSheet("color: #164D35; background: transparent;")
        header.addWidget(close_button)
        header.addWidget(title)
        header.addStretch()
        root.addLayout(header)

        panel = GlassFrame(theme="green", radius=20)
        panel.setMaximumWidth(540)
        panel_layout = QVBoxLayout(panel)

        version = QLabel("Program version: " + PROGRAM_VERSION)
        creator = QLabel("Created by: Levin Boehler & Dany Da Silva Marques")
        for label in (version, creator):
            apply_label_style(label)
        
        panel_layout.addWidget(title)
        panel_layout.addWidget(version)
        panel_layout.addWidget(creator)
        panel_layout.addStretch()

        root.addStretch()
        root.addWidget(panel, alignment=Qt.AlignmentFlag.AlignCenter)
        root.addStretch()

class ConnectionWindow(BackgroundWindow):
    def __init__(self, regular_font: str, bold_font: str):
        # This is basically just a copy of the settingswindow just with modified parameters
        super().__init__("b4.jpg")
        self.setWindowTitle("Device connection")
        self.resize(600, 400)
        self.regular_font = regular_font
        self.bold_font = bold_font

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 20, 22, 20)
        root.setSpacing(16)

        header = QHBoxLayout()
        close_button = AeroButton()
        close_button.setIcon(load_icon("Sign026.ico"))
        close_button.setIconSize(QSize(24, 24))
        close_button.setFixedSize(42, 42)
        close_button.setToolTip("Close connection settings")
        close_button.clicked.connect(self.hide)

        title = QLabel("Connection settings")
        title.setFont(QFont(regular_font, 24))
        title.setStyleSheet("color: #164D35; background: transparent;")
        header.addWidget(close_button)
        header.addWidget(title)
        header.addStretch()
        root.addLayout(header)

        panel = GlassFrame(theme="blue", radius=20)
        panel.setMaximumWidth(540)
        form = QFormLayout(panel)
        form.setContentsMargins(22, 20, 22, 20)
        form.setSpacing(14)

        # Add device detection here

        self.baud_combo = QComboBox()
        self.baud_combo.addItems(["9600", "57600", "115200", "230400"])
        self.baud_combo.setcurrentText(str(DEFAULT_BAUDRATE))
        self.baud_combo.setMinimumHeight(36)

        form.addRow("Baud rate:", self.baud_combo)

        root.addWidget(panel, alignment=Qt.AlignmentFlag.AlignCenter)

        note = QLabel("Select your ESP32, then choose Connect.")
        note.setWordWrap(True)
        note.setStyleSheet("color: #164D35; background: transparent;")
        root.addWidget(note)

        self.connect_button = AeroButton("Connect to ESP32")
        self.connect_button.clicked.connect(self._request_connection)
        root.addWidget(self.connect_button, alignment=Qt.AlignmentFlag.AlignRight)

    def _request_connection(self) -> None:
        pass        



def main() -> int:
    regular_font, bold_font = load_fonts()
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName("Beacon Weather Station")

    return app.exec()

if __name__ == "__main__":
    main()