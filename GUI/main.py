# ============================================================
# BEACON - DEVELOPMENT VERSION 1.2.0
#
# PROGRAMMERS:
# - Levin Boehler (Main Programmer, PySide6, ESP32 specialist)
# - Dany Da Silva Marques (Co-Programmer, Algorithm specialist)
# - ChatGPT (Mostly debugging and when levin is lazy some of the GUI code)
#
# Please give this project a 60/60 :D - levin & dany
# Started: 13.12.2026
# Updated: 19.12.2026
# At 16.12 on 20:02 this code officially surpassed 1000 lines of code! 🤪🤪🪄
# ============================================================

import csv
import html
import json
import math
import random
import sys
import time

from collections import deque
from datetime import datetime
from pathlib import Path

import serial
import serial.tools.list_ports

from PySide6.QtCore import QThread, Signal, QTimer, Qt
from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QFormLayout,
    QGroupBox,
    QPushButton,
    QLabel,
    QToolBar,
    QComboBox,
    QTextEdit,
    QMessageBox,
    QStackedWidget
)

from PySide6.QtGui import (
    QPixmap
)


APP_NAME = "BEACON - DEV VERSION 1.1.0"
BAUD_RATE = 115200
SERIAL_TIMEOUT = 0.25
APP_HEIGHT = 850
APP_WIDTH = 760
LOG_DIRECTORY = Path(__file__).resolve().parent / "logs"
ASSETS_DIR = Path(__file__).resolve().parent / "assets"

class DataLogger:
    """Writes each accepted sensor message to a timestamped CSV file."""

    COLUMNS = [
        "timestamp",
        "temperature_c",
        "bmp_temperature_c",
        "humidity_percent",
        "pressure_hpa",
        "prediction",
        "confidence_percent",
        "prediction_ms",
        "source",
        "raw_json",
    ]

    def __init__(self, directory=LOG_DIRECTORY):
        # Create the log directory if it does not already exist.
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)

        # Use a new file for each application session to avoid overwriting data.
        session_stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.file_path = self.directory / f"beacon_{session_stamp}.csv"

        # Open the file with UTF-8 encoding and newline handling for CSV.
        self.file = self.file_path.open(
            "w", newline="", encoding="utf-8"
        )
        self.writer = csv.DictWriter(
            self.file, fieldnames=self.COLUMNS
        )

        # Write the column names once at the beginning of the file.
        self.writer.writeheader()
        self.file.flush()

    def write(self, record):
        # Fill missing fields so every row has the same structure.
        row = {column: record.get(column, "") for column in self.COLUMNS}
        self.writer.writerow(row)

        # Flush immediately so recent test data is retained if the app closes.
        self.file.flush()

    def close(self):
        # Close the file only if it is still open.
        if self.file and not self.file.closed:
            self.file.close()


class PredictionEngine:
    """Produces a simple pressure-and-humidity trend estimate for testing."""

    def __init__(self):
        # Keep recent pressure samples with their capture times.
        self.pressure_history = deque(maxlen=40)

    def predict(self, temperature, humidity, pressure):
        # Store the newest pressure sample for trend analysis.
        now = time.monotonic()
        self.pressure_history.append((now, pressure))

        # Use a sample from roughly five minutes ago when enough history exists.
        old_pressure = None
        for sample_time, sample_pressure in self.pressure_history:
            if now - sample_time >= 300:
                old_pressure = sample_pressure
                break

        # A short history cannot provide a reliable pressure trend.
        pressure_change = (
            pressure - old_pressure if old_pressure is not None else 0.0
        )

        # Build a transparent heuristic score from pressure and humidity.
        score = 0
        if pressure < 1000:
            score += 2
        elif pressure < 1010:
            score += 1

        if humidity >= 85:
            score += 2
        elif humidity >= 70:
            score += 1

        if pressure_change <= -2.0:
            score += 2
        elif pressure_change <= -0.8:
            score += 1
        elif pressure_change >= 1.5:
            score -= 1

        # Convert the score into a simple descriptive category.
        if score >= 4:
            prediction = "Rain conditions possible"
            confidence = 75
        elif score >= 2:
            prediction = "Unsettled conditions"
            confidence = 65
        elif score <= 0:
            prediction = "Relatively stable conditions"
            confidence = 60
        else:
            prediction = "Conditions uncertain"
            confidence = 50

        # Return the estimate and diagnostic values for the interface and CSV.
        return {
            "prediction": prediction,
            "confidence": confidence,
            "pressure_change_hpa": round(pressure_change, 2),
        }


class SerialWorker(QThread):
    """Reads newline-delimited JSON messages from an ESP32 in a worker thread."""

    connected = Signal(str)
    disconnected = Signal()
    data_received = Signal(str)
    log_message = Signal(str, str)

    def __init__(self, port, baudrate=BAUD_RATE):
        super().__init__()

        # Save the selected serial settings for the worker thread.
        self.port = port
        self.baudrate = baudrate

    def run(self):
        connection = None
        

        try:
            # Open the selected serial port from this worker thread.
            self.log_message.emit(
                f"Opening {self.port} at {self.baudrate} baud",
                "INFO",
            )
            connection = serial.Serial(
                port=self.port,
                baudrate=self.baudrate,
                timeout=SERIAL_TIMEOUT,
            )

            # Clear any partial bytes left in the input buffer on connection.
            connection.reset_input_buffer()
            self.connected.emit(self.port)
            self.log_message.emit(
                f"Serial connection established on {self.port}",
                "SUCCESS",
            )

            # Read one line at a time until disconnection is requested.
            while not self.isInterruptionRequested():
                raw_line = connection.readline()

                # A timeout returns an empty byte string; continue waiting.
                if not raw_line:
                    continue

                try:
                    # ESP32 messages must be UTF-8 and end with a newline.
                    decoded_line = raw_line.decode("utf-8").strip()
                except UnicodeDecodeError:
                    self.log_message.emit(
                        "Received a line that is not valid UTF-8",
                        "WARNING",
                    )
                    continue

                # Ignore blank lines instead of passing them to the JSON parser.
                if decoded_line:
                    self.data_received.emit(decoded_line)

        except serial.SerialException as error:
            # Report port, cable, driver, and device errors to the GUI.
            self.log_message.emit(
                f"Serial connection error: {error}",
                "ERROR",
                QMessageBox.critical(self, "Error", f"Connection failed!\n Serial connection error:{error}")
            )
        except Exception as error:
            # Keep unexpected worker errors visible during development.
            self.log_message.emit(
                f"Unexpected serial worker error: {error}",
                "ERROR",
            )
        finally:
            # Release the serial port even when an exception occurs.
            if connection is not None and connection.is_open:
                try:
                    connection.close()
                except serial.SerialException as error:
                    self.log_message.emit(
                        f"Error while closing serial port: {error}",
                        "WARNING",
                    )

            # Notify the GUI that this worker is no longer connected.
            self.disconnected.emit()
            self.log_message.emit("Serial worker stopped", "INFO")


class BeaconWindow(QMainWindow):
    """Main application window and coordinator for serial, prediction, and logs."""

    def __init__(self):
        super().__init__()

        # Set the main window properties.
        self.setWindowTitle(APP_NAME)
        self.setFixedSize(APP_HEIGHT, APP_WIDTH)

        # Keep references to background and test-mode objects.
        self.worker = None
        self.test_timer = QTimer(self)
        self.test_timer.setInterval(2000)
        self.test_timer.timeout.connect(self.generate_test_reading)
        self.test_mode_active = False
        self.closing = False

        # Create the prediction engine and persistent CSV logger.
        self.prediction_engine = PredictionEngine()
        self.data_logger = DataLogger()

        # Keep the latest accepted sensor values for partial JSON updates.
        self.latest_values = {
            "temperature": None,
            "bmp_temperature": None,
            "humidity": None,
            "pressure": None,
        }

        # Track the simulated environment so test readings change gradually.
        self.test_temperature = 20.0
        self.test_humidity = 65.0
        self.test_pressure = 1013.0

        # Build the toolbar and the main application panels.
        self.create_background()
        self.build_toolbar()
        self.build_interface()

        # Detect serial ports when the application starts.
        self.refresh_ports()

        # Report startup information and the active CSV file.
        self.log("BEACON development application initialized", "SUCCESS")
        self.log(f"CSV logging to: {self.data_logger.file_path}", "INFO")
        self.log("Select a serial port or start Test Mode", "INFO")

    def build_toolbar(self):
        # Create a toolbar that cannot be moved away from the main window.
        toolbar = QToolBar("Connection Controls")
        toolbar.setMovable(False)
        self.addToolBar(toolbar)

        # Add a button to rescan available serial ports.
        self.refresh_button = QPushButton("Refresh Ports")
        self.refresh_button.clicked.connect(self.refresh_ports)
        toolbar.addWidget(self.refresh_button)

        # Populate this combo box with detected serial devices.
        self.port_box = QComboBox()
        self.port_box.setMinimumWidth(150)
        toolbar.addWidget(self.port_box)

        # Add the connect/disconnect control.
        self.connect_button = QPushButton("Connect")
        self.connect_button.clicked.connect(self.toggle_connection)
        toolbar.addWidget(self.connect_button)

        # Add a separate control for testing without physical hardware.
        self.test_button = QPushButton("Start Test Mode")
        self.test_button.clicked.connect(self.toggle_test_mode)
        toolbar.addWidget(self.test_button)

        # Show the current connection state in the toolbar.
        self.connection_label = QLabel("● Disconnected")
        self.set_connection_status("Disconnected", "red")
        toolbar.addWidget(self.connection_label)

    def build_interface(self):
        # Create Stacked Widgets which allows to switch between pages, dashboard and health for now.

        # Create the buttons to switch from

        dashboard_button = QPushButton("Dashboard")
        health_button = QPushButton("Health")

        # Create the page manager

        pages = QStackedWidget()

        # Create the pages

        dashboard_page = QWidget()
        health_page = QWidget()

        # Create both layouts

        dashboard_layout = QVBoxLayout(dashboard_page)
        health_layout = QVBoxLayout(health_page)

        # Add the pages to the page manager

        pages.addWidget(dashboard_page)
        pages.addWidget(health_page)

        # Make the buttons change the pages

        dashboard_button.clicked.connect(
            lambda: pages.setCurrentIndex(0)
        )

        health_button.clicked.connect(
            lambda: pages.setCurrentIndex(1)
        )

        # Create the central widget and vertical layout.
        central_widget = QWidget()
        central_layout = QVBoxLayout(central_widget)

        # Add the page buttons to the central layout

        page_button_layout = QHBoxLayout()
        page_button_layout.addWidget(dashboard_button)
        page_button_layout.addWidget(health_button)

        central_layout.addLayout(page_button_layout)
        central_layout.addWidget(pages)

        #
        # Dashboard page
        #

        # Display ESP32 firmware identification.
        firmware_group = QGroupBox("ESP32 Firmware")
        firmware_layout = QHBoxLayout(firmware_group)

        self.firmware_name_label = QLabel("Unknown")
        self.firmware_version_label = QLabel("Unknown")

        firmware_layout.addWidget(QLabel("Firmware:"))
        firmware_layout.addWidget(self.firmware_name_label)
        firmware_layout.addStretch()

        firmware_layout.addWidget(QLabel("Version:"))
        firmware_layout.addWidget(self.firmware_version_label)

        dashboard_layout.addWidget(firmware_group)

        # Display the most recently received sensor measurements.
        statistics_group = QGroupBox("Sensor Statistics")
        statistics_layout = QFormLayout(statistics_group)

        self.temp_label = QLabel("-- °C")
        self.bmp_temp_label = QLabel("-- °C")
        self.humidity_label = QLabel("-- %")
        self.pressure_label = QLabel("-- hPa")
        self.update_label = QLabel("No data received")

        statistics_layout.addRow("Temperature:", self.temp_label)
        statistics_layout.addRow("BMP temperature:", self.bmp_temp_label)
        statistics_layout.addRow("Humidity:", self.humidity_label)
        statistics_layout.addRow("Air pressure:", self.pressure_label)
        statistics_layout.addRow("Last update:", self.update_label)
        dashboard_layout.addWidget(statistics_group)

        # Display the prediction supplied by the ESP32 or calculated locally.
        prediction_group = QGroupBox("Prediction")
        prediction_layout = QFormLayout(prediction_group)

        self.prediction_label = QLabel("Waiting for sensor data")
        self.confidence_label = QLabel("--")
        self.execution_label = QLabel("-- ms")
        self.pressure_trend_label = QLabel("--")

        prediction_layout.addRow("Result:", self.prediction_label)
        prediction_layout.addRow("Confidence:", self.confidence_label)
        prediction_layout.addRow("Execution time:", self.execution_label)
        prediction_layout.addRow("Pressure change:", self.pressure_trend_label)
        dashboard_layout.addWidget(prediction_group)

        # Provide a read-only console for serial messages and diagnostic events.
        console_group = QGroupBox("Debug Console")
        console_layout = QVBoxLayout(console_group)

        self.console = QTextEdit()
        self.console.setReadOnly(True)
        self.console.setPlaceholderText("Waiting for debug messages...")
        self.console.setStyleSheet(
            "QTextEdit {"
            "background-color: #171717;"
            "color: white;"
            "font-family: Consolas, monospace;"
            "font-size: 10pt;"
            "border: 1px solid #444444;"
            "}"
        )
        console_layout.addWidget(self.console)

        # Add controls for clearing the console and running internal checks.
        console_buttons = QHBoxLayout()

        self.clear_button = QPushButton("Clear Console")
        self.clear_button.clicked.connect(self.console.clear)
        console_buttons.addWidget(self.clear_button)

        self.self_test_button = QPushButton("Run Self-Test")
        self.self_test_button.clicked.connect(self.run_self_test)
        console_buttons.addWidget(self.self_test_button)

        console_layout.addLayout(console_buttons)
        dashboard_layout.addWidget(console_group)

        # Install the central widget after all panels have been created.
        self.setCentralWidget(central_widget)

        #
        # Health page
        #

        # Create the group box, because levin thinks it looks cool 😍😍😱😱😱👌👌😒😒🤪🤪🤪

        sensor_group = QGroupBox("Sensor health")
        sensor_layout = QFormLayout(sensor_group)

        # Create the title and manage the font size etc.

        health_title = QLabel("Beacon Sensor Health")
        health_title.setStyleSheet("font-size: 22px; font-weight: bold; color: green;")

        # Create the labels for the sensor statuses

        dht_status = QLabel("Waiting for data...")
        bmp_status = QLabel("Waiting for data...")

        # Enter the labels and title into the group

        sensor_layout.addWidget(health_title)
        sensor_layout.addRow("DHT22: ", dht_status)
        sensor_layout.addRow("BMP180: ", bmp_status)

        # Add all of them to the layout

        health_layout.addWidget(sensor_group)

    def create_background(self):
        # Get the image path
        image_path = ASSETS_DIR / "backgrounds" / "b1.jpg"
        # Create a Pixel Map of the image
        background_image = QPixmap(str(image_path))
        # Create a Label where the image will be inserted
        background = QLabel(self)
        background.setPixmap(background_image)
        background.setScaledContents(True)
        # Put the background into the background 😁
        background.lower()
        background.setGeometry(0, 0, APP_HEIGHT, APP_WIDTH)

    def log(self, message, level="INFO"):
        # Create a local timestamp for every diagnostic message.
        timestamp = datetime.now().strftime("%H:%M:%S")

        # Map log levels to readable console colors.
        colors = {
            "INFO": "white",
            "WARNING": "orange",
            "ERROR": "red",
            "SUCCESS": "lightgreen",
            "DEBUG": "lightblue",
        }
        color = colors.get(level, "white")

        # Escape all message text before inserting it as HTML.
        safe_message = html.escape(str(message))
        safe_level = html.escape(str(level))

        # Append a colored line to the read-only console.
        self.console.append(
            f'<span style="color:gray;">[{timestamp}]</span> '
            f'<span style="color:{color};">[{safe_level}]</span> '
            f'<span style="color:white;">{safe_message}</span>'
        )

    def set_connection_status(self, text, color):
        # Update both the displayed state and its text color.
        self.connection_label.setText(f"● {text}")
        self.connection_label.setStyleSheet(
            f"color: {color}; padding: 5px;"
        )

    def refresh_ports(self):
        # Do not change the selected port while a worker is using it.
        if self.worker is not None:
            self.log("Disconnect before refreshing serial ports", "WARNING")
            return

        # Remember the previous selection when it is still available.
        previous_port = self.port_box.currentText()
        self.port_box.clear()

        # Ask pySerial for the serial devices currently visible to the OS.
        ports = list(serial.tools.list_ports.comports())

        for port in ports:
            # Show the device name and a useful description in the list.
            label = f"{port.device} - {port.description}"
            self.port_box.addItem(label, port.device)

        if not ports:
            # Display a clear empty state if no serial device was detected.
            self.port_box.addItem("No ports found", "")
            self.log("No serial ports detected", "WARNING")
            return

        # Restore the previous device selection if it still exists.
        previous_index = self.port_box.findData(previous_port)
        if previous_index >= 0:
            self.port_box.setCurrentIndex(previous_index)

        self.log(f"Detected {len(ports)} serial port(s)", "SUCCESS")

    def toggle_connection(self):
        # Ignore connection actions while simulated data is being generated.
        if self.test_mode_active:
            self.log("Stop Test Mode before connecting to the ESP32", "WARNING")
            return

        if self.worker is not None:
            # Request a graceful stop; the worker exits after its read timeout.
            self.log("Disconnect requested", "INFO")
            self.connect_button.setEnabled(False)
            self.connect_button.setText("Disconnecting...")
            self.set_connection_status("Disconnecting", "orange")
            self.worker.requestInterruption()
            return

        # Read the actual device path stored as combo-box item data.
        port = self.port_box.currentData()
        if not port:
            self.log("Select an available serial port first", "WARNING")
            return

        # Create the worker and connect its signals to GUI-thread handlers.
        self.worker = SerialWorker(port)
        self.worker.connected.connect(self.on_connected)
        self.worker.disconnected.connect(self.on_disconnected)
        self.worker.data_received.connect(self.process_data)
        self.worker.log_message.connect(self.log)
        self.worker.finished.connect(self.on_worker_finished)

        # Update the interface before starting the background thread.
        self.connect_button.setText("Disconnect")
        self.set_connection_status("Connecting", "orange")
        self.log(f"Starting serial worker for {port}", "INFO")
        self.worker.start()

    def on_connected(self, port):
        # Show the active port after the worker opens it successfully.
        self.set_connection_status(f"Connected: {port}", "lightgreen")
        self.log(f"Connected to {port}", "SUCCESS")

    def on_disconnected(self):
        # A worker can stop after either a user request or a serial error.
        self.set_connection_status("Disconnected", "red")

    def on_worker_finished(self):
        # Clear the worker reference only after the QThread has finished.
        self.worker = None
        self.connect_button.setEnabled(True)
        self.connect_button.setText("Connect")
        self.log("Serial worker finished", "INFO")

    def toggle_test_mode(self):
        # Stop the simulation if it is already running.
        if self.test_mode_active:
            self.test_timer.stop()
            self.test_mode_active = False
            self.test_button.setText("Start Test Mode")
            self.set_connection_status("Disconnected", "red")
            self.log("Test Mode stopped", "INFO")
            return

        # Do not allow simulated data and a real serial connection at once.
        if self.worker is not None:
            self.log("Disconnect from the ESP32 before starting Test Mode", "WARNING")
            return

        # Reset simulated sensor values and start periodic test readings.
        self.test_mode_active = True
        self.test_button.setText("Stop Test Mode")
        self.set_connection_status("Test Mode", "lightblue")
        self.log("Test Mode started; simulated readings arrive every 2 seconds", "SUCCESS")
        self.generate_test_reading()
        self.test_timer.start()

    def generate_test_reading(self):
        # Apply small random changes so the display behaves like live sensors.
        self.test_temperature += random.uniform(-0.25, 0.25)
        self.test_humidity += random.uniform(-1.5, 1.5)
        self.test_pressure += random.uniform(-0.35, 0.35)

        # Keep simulated values within plausible sensor ranges.
        self.test_temperature = max(-20.0, min(55.0, self.test_temperature))
        self.test_humidity = max(10.0, min(100.0, self.test_humidity))
        self.test_pressure = max(900.0, min(1100.0, self.test_pressure))

        # Build the same JSON structure expected from the ESP32.
        test_message = {
            "temperature": round(self.test_temperature, 2),
            "humidity": round(self.test_humidity, 2),
            "pressure": round(self.test_pressure, 2),
        }

        # Send simulated data through the normal processing pipeline.
        self.process_data(json.dumps(test_message), source="TEST")

    @staticmethod
    def parse_number(data, key, minimum, maximum):
        # Return None when the field is absent so partial updates are supported.
        if key not in data:
            return None

        value = data[key]

        # Reject booleans, strings, null values, and other non-numeric inputs.
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"'{key}' must be a number")

        # Convert to float and reject NaN or infinite values.
        value = float(value)
        if not math.isfinite(value):
            raise ValueError(f"'{key}' must be finite")

        # Reject values outside broad sensor sanity limits.
        if not minimum <= value <= maximum:
            raise ValueError(
                f"'{key}' value {value} is outside {minimum} to {maximum}"
            )

        return value

    @staticmethod
    def parse_sensor_message(raw_data):
        # Remove surrounding whitespace before detecting the message format.
        message = raw_data.strip()

        # Reject empty lines because they do not contain a sensor message.
        if not message:
            raise ValueError("Received an empty sensor message")

        # Parse JSON messages when the first non-whitespace character is an opening brace.
        if message.startswith("{"):
            parsed = json.loads(message)

            # Require a JSON object because sensor fields are stored by name.
            if not isinstance(parsed, dict):
                raise ValueError("Expected a JSON object")
            return parsed

        # Parse comma-separated key:value messages used by the current ESP32 firmware.
        parsed = {}
        for item in message.split(","):
            # Ignore empty items, including an optional trailing comma.
            item = item.strip()
            if not item:
                continue

            # Require a colon between every sensor name and its value.
            if ":" not in item:
                raise ValueError(f"Invalid key:value field: '{item}'")

            # Split only at the first colon so additional colons are not silently discarded.
            key, value = item.split(":", 1)
            key = key.strip()
            value = value.strip()

            # Reject missing names or values before converting the numeric value.
            if not key:
                raise ValueError("Sensor field has an empty name")
            if not value:
                raise ValueError(f"Sensor field '{key}' has an empty value")

            # Reject duplicate keys because their intended value would be ambiguous.
            if key in parsed:
                raise ValueError(f"Duplicate sensor field: '{key}'")
            #Firmware name is text, so I need to put an if statement for this special case

            if key in ("FM_NAME", "FM_VERSION"):
                parsed[key] = value

            else:
            # Convert the sensor value to a number and report malformed values clearly.
                try:
                    parsed[key] = float(value)
                except ValueError as error:
                    raise ValueError(
                        f"Sensor field '{key}' must contain a numeric value"
                    ) from error

        # Reject messages that contained no usable key:value pairs.
        if not parsed:
            raise ValueError("No sensor fields were found in the message")

        return parsed

    def process_data(self, raw_data, source="ESP32"):
        # Keep the original line visible so malformed device output can be diagnosed.
        self.log(f"{source}: {raw_data}", "DEBUG")

        try:
            # Parse either a JSON object or the ESP32's comma-separated key:value format.
            data = self.parse_sensor_message(raw_data)

            # Update firmware identification only when supplied.
            firmware_name = data.get("FM_NAME")
            firmware_version = data.get("FM_VERSION")

            if firmware_name is not None:
                self.firmware_name_label.setText(str(firmware_name))
                self.log(f"Firmware name: {firmware_name}", "SUCCESS")

            if firmware_version is not None:
                self.firmware_version_label.setText(f"v{firmware_version}")
                self.log(f"Firmware version: {firmware_version}", "SUCCESS")

            # Skip sensor processing for firmware-only messages.
            if all(key in ("FM_NAME", "FM_VERSION") for key in data):
                return

            # Parse known sensor fields and validate their physical input ranges.
            temperature = self.parse_number(data, "temperature", -80, 100)
            bmp_temperature = self.parse_number(data, "bmp_temperature", -80, 100)
            humidity = self.parse_number(data, "humidity", 0, 100)
            pressure = self.parse_number(data, "pressure", 300, 1200)

            # Update stored sensor values without discarding fields omitted in this message.
            if temperature is not None:
                self.latest_values["temperature"] = temperature
            if bmp_temperature is not None:
                self.latest_values["bmp_temperature"] = bmp_temperature
            if humidity is not None:
                self.latest_values["humidity"] = humidity
            if pressure is not None:
                self.latest_values["pressure"] = pressure

            # Refresh each measurement label only when a new value was supplied.
            if temperature is not None:
                self.temp_label.setText(f"{temperature:.2f} °C")
            if bmp_temperature is not None:
                self.bmp_temp_label.setText(f"{bmp_temperature:.2f} °C")
            if humidity is not None:
                self.humidity_label.setText(f"{humidity:.2f} %")
            if pressure is not None:
                self.pressure_label.setText(f"{pressure:.2f} hPa")

            # Use an ESP32 prediction when supplied; otherwise calculate one locally.
            prediction = data.get("prediction")
            confidence = data.get("confidence")
            prediction_ms = data.get("prediction_ms")
            pressure_change = None

            # Run the local algorithm only when all three sensor values are available.
            if prediction is None:
                values = self.latest_values
                if all(value is not None for value in values.values()):
                    start_time = time.perf_counter()
                    result = self.prediction_engine.predict(
                        values["temperature"],
                        values["humidity"],
                        values["pressure"],
                    )
                    measured_ms = (time.perf_counter() - start_time) * 1000.0
                    prediction = result["prediction"]
                    confidence = result["confidence"]
                    pressure_change = result["pressure_change_hpa"]

                    # Use measured local execution time unless the device supplied one.
                    if prediction_ms is None:
                        prediction_ms = measured_ms

            # Validate and display prediction fields when they are present.
            if prediction is not None:
                if not isinstance(prediction, (str, int, float)):
                    raise ValueError("'prediction' must be text or a number")
                self.prediction_label.setText(str(prediction))

            if confidence is not None:
                confidence_value = self.parse_optional_percentage(confidence)
                self.confidence_label.setText(f"{confidence_value:.1f} %")

            if prediction_ms is not None:
                execution_value = self.parse_optional_nonnegative(prediction_ms, "prediction_ms")
                self.execution_label.setText(f"{execution_value:.3f} ms")

            if pressure_change is not None:
                self.pressure_trend_label.setText(
                    f"{pressure_change:+.2f} hPa (since available trend sample)"
                )

            # Record the receipt time after a valid JSON message was processed.
            timestamp = datetime.now().astimezone().isoformat(timespec="seconds")
            self.update_label.setText(datetime.now().strftime("%H:%M:%S"))

            # Write one CSV row for every valid JSON message.
            values = self.latest_values
            self.data_logger.write({
                "timestamp": timestamp,
                "temperature_c": values["temperature"] if values["temperature"] is not None else "",
                "bmp_temperature_c": values["bmp_temperature"] if values["bmp_temperature"] is not None else "",
                "humidity_percent": values["humidity"] if values["humidity"] is not None else "",
                "pressure_hpa": values["pressure"] if values["pressure"] is not None else "",
                "prediction": self.prediction_label.text(),
                "confidence_percent": self.confidence_label.text().replace(" %", ""),
                "prediction_ms": self.execution_label.text().replace(" ms", ""),
                "source": source,
                "raw_json": raw_data,
            })

            self.log("Sensor message processed and saved to CSV", "SUCCESS")

        except json.JSONDecodeError as error:
            # JSON parsing errors commonly indicate an incorrect serial message format.
            self.log(
                f"Invalid JSON at character {error.pos}: {error.msg}",
                "WARNING",
            )
        except (ValueError, TypeError) as error:
            # Invalid values are rejected instead of being displayed or logged as readings.
            self.log(f"Rejected sensor message: {error}", "WARNING")
        except Exception as error:
            # Keep unexpected processing failures visible without crashing the GUI.
            self.log(f"Data processing error: {error}", "ERROR")

    @staticmethod
    def parse_optional_percentage(value):
        # Validate a percentage field received from the ESP32.
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError("'confidence' must be a number")
        value = float(value)
        if not math.isfinite(value) or not 0 <= value <= 100:
            raise ValueError("'confidence' must be between 0 and 100")
        return value

    @staticmethod
    def parse_optional_nonnegative(value, field_name):
        # Validate an execution-time field received from the ESP32.
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"'{field_name}' must be a number")
        value = float(value)
        if not math.isfinite(value) or value < 0:
            raise ValueError(f"'{field_name}' must be a finite non-negative number")
        return value

    def run_self_test(self):
        # Run checks without changing the live sensor display or writing fake CSV rows.
        self.log("Starting internal self-test", "INFO")
        checks_passed = 0
        checks_total = 0

        def check(name, condition):
            # Count and report each independent test.
            nonlocal checks_passed, checks_total
            checks_total += 1
            if condition:
                checks_passed += 1
                self.log(f"PASS: {name}", "SUCCESS")
            else:
                self.log(f"FAIL: {name}", "ERROR")

        # Verify that a valid sensor JSON message can be decoded.
        try:
            sample = json.loads(
                '{"temperature": 21.5, "humidity": 60, "pressure": 1012}'
            )
            check("JSON decoding", isinstance(sample, dict))
        except json.JSONDecodeError:
            check("JSON decoding", False)
            sample = {}

        # Verify numeric range validation.
        try:
            valid_temperature = self.parse_number(
                sample, "temperature", -80, 100
            )
            check("Temperature validation", valid_temperature == 21.5)
        except ValueError:
            check("Temperature validation", False)

        # Verify that invalid sensor values are rejected.
        try:
            self.parse_number({"humidity": 150}, "humidity", 0, 100)
            check("Humidity range rejection", False)
        except ValueError:
            check("Humidity range rejection", True)

        # Verify that the ESP32's comma-separated key:value format is supported.
        try:
            legacy_message = self.parse_sensor_message(
                "temperature:21.70,humidity:63.50,pressure:979.80,bmp_temperature:22.00"
            )
            legacy_ok = (
                legacy_message.get("temperature") == 21.70
                and legacy_message.get("bmp_temperature") == 22.00
            )
            check("ESP32 key:value parser", legacy_ok)
        except Exception:
            check("ESP32 key:value parser", False)

        # Verify that JSON messages remain supported for future firmware versions.
        try:
            json_message = self.parse_sensor_message(
                '{"temperature": 21.7, "humidity": 63.5, "pressure": 979.8}'
            )
            check("JSON parser", json_message.get("pressure") == 979.8)
        except Exception:
            check("JSON parser", False)

        # Verify that the prediction engine returns the expected result fields.
        try:
            engine = PredictionEngine()
            result = engine.predict(21.5, 60.0, 1012.0)
            prediction_ok = (
                isinstance(result.get("prediction"), str)
                and 0 <= result.get("confidence", -1) <= 100
            )
            check("Prediction engine", prediction_ok)
        except Exception:
            check("Prediction engine", False)

        # Verify that the CSV logger can write a temporary row and close cleanly.
        temporary_logger = None
        try:
            temporary_logger = DataLogger(
                self.data_logger.directory / "self_test"
            )
            temporary_logger.write({
                "timestamp": datetime.now().astimezone().isoformat(),
                "source": "SELF_TEST",
                "raw_json": '{"self_test": true}',
            })
            check("CSV logging", temporary_logger.file_path.exists())
        except Exception as error:
            check("CSV logging", False)
            self.log(f"CSV self-test detail: {error}", "ERROR")
        finally:
            if temporary_logger is not None:
                temporary_logger.close()

        # Summarize the test results in the console.
        self.log(
            f"Self-test completed: {checks_passed}/{checks_total} checks passed",
            "SUCCESS" if checks_passed == checks_total else "WARNING",
        )

    def closeEvent(self, event):
        # Stop the simulation timer before closing application resources.
        self.closing = True
        self.test_timer.stop()

        # Ask the serial worker to stop and wait for its read timeout to finish.
        if self.worker is not None:
            self.log("Stopping serial worker before shutdown", "INFO")
            self.worker.requestInterruption()

            if not self.worker.wait(2500):
                # Do not destroy a running QThread; let the user retry closing.
                self.log(
                    "Serial worker has not stopped yet; close the window again shortly",
                    "ERROR",
                )
                event.ignore()
                return

            self.worker = None

        # Flush and close the CSV file after the serial worker has stopped.
        self.data_logger.close()
        self.log("CSV logger closed", "INFO")
        event.accept()


def main():
    # Create the Qt application object before constructing any widgets.
    app = QApplication(sys.argv)

    # Construct and display the main BEACON window.
    window = BeaconWindow()
    window.show()

    # Start Qt's event loop and return its exit code to the operating system.
    return app.exec()


if __name__ == "__main__":
    # Run the application only when this file is executed directly.
    sys.exit(main())
