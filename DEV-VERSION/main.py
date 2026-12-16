
# ============================================================
# BEACON - DEV VERSION 0.2
#
# THIS IS A DEV VERSION SOLELY FOR THE PURPOSE OF TESTING
# THE ESP32 AND THE PREDICTION ALGORITHM.
#
# THIS VERSION IS NOT INTENDED FOR DAILY USE.
# THIS VERSION CAN CONTAIN BUGS.
#
# Started on 13.12.2026 at 17:15 by Levin Boehler
# Updated: 13.12.2026
# ============================================================


# IMPORTS

from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QFrame,
    QPushButton,
    QLabel,
    QVBoxLayout,
    QHBoxLayout,
    QToolBar,
    QComboBox,
    QWidget,
    QTextEdit,
    QGroupBox,
    QFormLayout
)

from PySide6.QtCore import QThread, Signal, Qt

from datetime import datetime

import sys
import json
import html
import serial
import serial.tools.list_ports

class SerialWorker(QThread):

    connected = Signal()
    disconnected = Signal()
    data_received = Signal(object)
    log_message = Signal(str, str)

    def __init__(self, port, baudrate=115200):
        super().__init__()

        self.port = port
        self.baudrate = baudrate

    def run(self):

        connection = None

        try:
            self.log_message.emit(
                f"Connecting to {self.port}...",
                "INFO"
            )

            connection = serial.Serial(
                port=self.port,
                baudrate=self.baudrate,
                timeout=0.2
            )

            self.connected.emit()

            self.log_message.emit(
                f"Connected to {self.port}",
                "SUCCESS"
            )

            while not self.isInterruptionRequested():

                line = connection.readline()

                if not line:
                    continue

                try:
                    decoded = line.decode(
                        "utf-8"
                    ).strip()

                    if not decoded:
                        continue

                    self.data_received.emit(decoded)

                except UnicodeDecodeError:
                    self.log_message.emit(
                        "Invalid serial data received",
                        "WARNING"
                    )

        except serial.SerialException as error:

            self.log_message.emit(
                f"Serial error: {error}",
                "ERROR"
            )

        except Exception as error:

            self.log_message.emit(
                f"Unexpected error: {error}",
                "ERROR"
            )

        finally:

            if connection and connection.is_open:
                connection.close()

            self.disconnected.emit()

            self.log_message.emit(
                "Serial connection closed",
                "INFO"
            )



class main_window(QMainWindow):

    def __init__(self):

        super().__init__()

        # Application settings

        self.setWindowTitle("BEACON - DEV VERSION")
        self.setFixedSize(800, 700)

        self.worker = None


        toolbar = QToolBar("Main Toolbar")

        toolbar.setMovable(False)

        self.addToolBar(toolbar)

        # Refresh button

        self.refreshButton = QPushButton("Refresh")
        self.refreshButton.clicked.connect(
            self.refresh_ports
        )

        toolbar.addWidget(self.refreshButton)

        # COM PORT chooser

        self.ComPortBox = QComboBox()

        toolbar.addWidget(self.ComPortBox)

        # Connect button

        self.connectButton = QPushButton("Connect")

        self.connectButton.clicked.connect(
            self.toggle_connection
        )

        toolbar.addWidget(self.connectButton)

        # Connection status

        self.connectionLabel = QLabel("● Disconnected")

        self.connectionLabel.setStyleSheet(
            "color: red; padding: 5px;"
        )

        toolbar.addWidget(self.connectionLabel)


        centralWidget = QWidget()

        centralLayout = QVBoxLayout(centralWidget)


        statisticsFrame = QGroupBox("Sensor Statistics")

        statisticsLayout = QFormLayout(statisticsFrame)

        # Temperature

        self.tempLabel = QLabel("-- °C")

        statisticsLayout.addRow(
            "Temperature:",
            self.tempLabel
        )

        # Humidity

        self.humidLabel = QLabel("-- %")

        statisticsLayout.addRow(
            "Humidity:",
            self.humidLabel
        )

        # Air pressure

        self.pressureLabel = QLabel("-- hPa")

        statisticsLayout.addRow(
            "Air pressure:",
            self.pressureLabel
        )

        # Last update

        self.updateLabel = QLabel("No data received")

        statisticsLayout.addRow(
            "Last update:",
            self.updateLabel
        )

        centralLayout.addWidget(statisticsFrame)


        predictionFrame = QGroupBox("Prediction Algorithm")

        predictionLayout = QFormLayout(predictionFrame)

        # Prediction result

        self.predictionLabel = QLabel("Waiting...")

        predictionLayout.addRow(
            "Prediction:",
            self.predictionLabel
        )

        # Confidence

        self.confidenceLabel = QLabel("--")

        predictionLayout.addRow(
            "Confidence:",
            self.confidenceLabel
        )

        # Execution time

        self.executionLabel = QLabel("-- ms")

        predictionLayout.addRow(
            "Execution time:",
            self.executionLabel
        )

        centralLayout.addWidget(predictionFrame)


        consoleFrame = QGroupBox("Debug Console")

        consoleLayout = QVBoxLayout(consoleFrame)

        self.console = QTextEdit()

        self.console.setReadOnly(True)

        self.console.setPlaceholderText(
            "Waiting for debug messages..."
        )

        self.console.setStyleSheet("""
            QTextEdit {
                background-color: #171717;
                color: white;
                font-family: Consolas;
                font-size: 10pt;
                border: 1px solid #444444;
            }
        """)

        consoleLayout.addWidget(self.console)

        # Console buttons

        consoleButtons = QHBoxLayout()

        clearButton = QPushButton("Clear Console")

        clearButton.clicked.connect(
            self.console.clear
        )

        consoleButtons.addWidget(clearButton)

        consoleLayout.addLayout(consoleButtons)

        centralLayout.addWidget(consoleFrame)


        self.setCentralWidget(centralWidget)



        self.refresh_ports()

        self.log(
            "BEACON DEV initialized",
            "SUCCESS"
        )

        self.log(
            "Waiting for ESP32 connection..."
        )

        self.show()



    def log(self, message, level="INFO"):

        timestamp = datetime.now().strftime(
            "%H:%M:%S"
        )

        colors = {
            "INFO": "white",
            "WARNING": "orange",
            "ERROR": "red",
            "SUCCESS": "lightgreen"
        }

        color = colors.get(level, "white")

        safe_message = html.escape(str(message))
        safe_level = html.escape(level)

        self.console.append(
            f'<span style="color:gray;">'
            f'[{timestamp}]</span> '
            f'<span style="color:{color};">'
            f'[{safe_level}]</span> '
            f'<span style="color:white;">'
            f'{safe_message}</span>'
        )



    def refresh_ports(self):

        self.ComPortBox.clear()

        ports = serial.tools.list_ports.comports()

        for port in ports:

            self.ComPortBox.addItem(
                port.device
            )

        if not ports:

            self.ComPortBox.addItem(
                "No ports found"
            )

            self.log(
                "No COM ports detected",
                "WARNING"
            )

        else:

            self.log(
                f"Found {len(ports)} serial port(s)",
                "SUCCESS"
            )



    def toggle_connection(self):

        if self.worker is not None:

            self.log(
                "Disconnect requested..."
            )

            self.connectButton.setEnabled(False)
            self.connectButton.setText("Disconnecting...")

            self.worker.requestInterruption()

            return

        port = self.ComPortBox.currentText()

        if port == "No ports found" or not port:

            self.log(
                "Please select a valid COM port",
                "WARNING"
            )

            return

        self.worker = SerialWorker(port)

        self.worker.connected.connect(
            self.on_connected
        )

        self.worker.disconnected.connect(
            self.on_disconnected
        )

        self.worker.data_received.connect(
            self.process_data
        )

        self.worker.log_message.connect(
            self.log
        )

        self.worker.finished.connect(
            self.on_worker_finished
        )

        self.connectButton.setText("Disconnect")

        self.connectionLabel.setText(
            "● Connecting..."
        )

        self.connectionLabel.setStyleSheet(
            "color: orange; padding: 5px;"
        )

        self.log(
            f"Starting connection to {port}..."
        )

        self.worker.start()

    def on_connected(self):

        self.connectionLabel.setText(
            "● Connected"
        )

        self.connectionLabel.setStyleSheet(
            "color: lightgreen; padding: 5px;"
        )

    def on_disconnected(self):

        self.connectionLabel.setText(
            "● Disconnected"
        )

        self.connectionLabel.setStyleSheet(
            "color: red; padding: 5px;"
        )

    def on_worker_finished(self):

        self.worker = None

        self.connectButton.setEnabled(True)
        self.connectButton.setText("Connect")


    def process_data(self, raw_data):

        self.log(
            f"ESP32: {raw_data}"
        )

        try:

            data = json.loads(raw_data)

            if not isinstance(data, dict):
                raise ValueError(
                    "Expected a JSON object"
                )

            # Temperature

            if "temperature" in data:

                self.tempLabel.setText(
                    f"{data['temperature']} °C"
                )

            # Humidity

            if "humidity" in data:

                self.humidLabel.setText(
                    f"{data['humidity']} %"
                )

            # Air pressure

            if "pressure" in data:

                self.pressureLabel.setText(
                    f"{data['pressure']} hPa"
                )

            # Prediction

            if "prediction" in data:

                self.predictionLabel.setText(
                    str(data["prediction"])
                )

            # Prediction confidence

            if "confidence" in data:

                self.confidenceLabel.setText(
                    f"{data['confidence']} %"
                )

            # Algorithm execution time

            if "prediction_ms" in data:

                self.executionLabel.setText(
                    f"{data['prediction_ms']} ms"
                )

            # Last update

            self.updateLabel.setText(
                datetime.now().strftime("%H:%M:%S")
            )

            self.log(
                "Sensor data updated",
                "SUCCESS"
            )

        except (json.JSONDecodeError, ValueError):

            self.log(
                "Invalid JSON data received",
                "WARNING"
            )

        except Exception as error:

            self.log(
                f"Data processing error: {error}",
                "ERROR"
            )


    def closeEvent(self, event):

        if self.worker is not None:

            self.log(
                "Stopping serial worker..."
            )

            self.worker.requestInterruption()

            if not self.worker.wait(1500):

                self.log(
                    "Serial worker did not stop in time",
                    "ERROR"
                )

                event.ignore()
                return

            self.worker = None

        event.accept()


if __name__ == "__main__":

    app = QApplication(sys.argv)

    m_window = main_window()

    sys.exit(app.exec())
