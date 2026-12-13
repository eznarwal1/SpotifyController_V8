from __future__ import annotations

import asyncio
import json
import threading
import time
from typing import Any

import serial
from serial import SerialException, SerialTimeoutException
from serial.tools import list_ports

from protocol import (
    make_artwork_packet,
    make_background_packet,
    make_metadata_packet,
    make_source_packet,
    make_view_packet,
    parse_command_message,
)


class SerialManager:
    """Manage and automatically reconnect the USB serial display."""

    READY_PROTOCOL = 2

    def __init__(
        self,
        port: str | None = None,
        baudrate: int = 2000000,
    ) -> None:
        self._preferred_port = port
        self._baudrate = baudrate
        self._serial: serial.Serial | None = None
        self._last_port: str | None = None
        self._display_usb: tuple[int, int, str | None, str | None] | None = None
        self._write_lock = threading.Lock()
        self._latency_lock = threading.Lock()
        self._view_sent_at: float | None = None
        self._view_latency_seconds: float | None = None

    @property
    def is_connected(self) -> bool:
        return self._serial is not None and self._serial.is_open

    @property
    def port_name(self) -> str | None:
        if self._serial is not None:
            return self._serial.port
        return self._last_port

    @property
    def view_latency_seconds(self) -> float | None:
        with self._latency_lock:
            return self._view_latency_seconds

    def record_view_applied(self) -> tuple[float, float] | None:
        """Record an ESP32 acknowledgement and return (sample, average)."""
        now = time.monotonic()
        with self._latency_lock:
            if self._view_sent_at is None:
                return None
            sample = now - self._view_sent_at
            self._view_sent_at = None
            if self._view_latency_seconds is None:
                self._view_latency_seconds = sample
            else:
                self._view_latency_seconds = (
                    self._view_latency_seconds * 0.75 + sample * 0.25
                )
            return sample, self._view_latency_seconds

    @staticmethod
    def list_available_ports() -> list[tuple[str, str]]:
        return [
            (port.device, port.description or "Unknown device")
            for port in list_ports.comports()
        ]

    @staticmethod
    def _looks_like_display(port: Any) -> bool:
        likely_terms = (
            "esp32",
            "usb serial",
            "usb-serial",
            "cp210",
            "ch340",
            "ch910",
            "jtag",
            "uart",
        )
        searchable = " ".join(
            [
                getattr(port, "device", "") or "",
                getattr(port, "description", "") or "",
                getattr(port, "manufacturer", "") or "",
                getattr(port, "product", "") or "",
            ]
        ).lower()
        return any(term in searchable for term in likely_terms)

    @staticmethod
    def _usb_identity(port: Any) -> tuple[int, int, str | None, str | None] | None:
        if port.vid is None or port.pid is None:
            return None
        return port.vid, port.pid, port.serial_number or None, port.location or None

    def _matching_display_ports(self, ports: list[Any]) -> list[Any]:
        if self._display_usb is None:
            return [port for port in ports if self._looks_like_display(port)]

        vid, pid, serial_number, location = self._display_usb
        matches = []
        for port in ports:
            identity = self._usb_identity(port)
            if identity is None or identity[:2] != (vid, pid):
                continue
            if serial_number and identity[2] != serial_number:
                continue
            matches.append(port)

        if not serial_number and location:
            same_location = [port for port in matches if port.location == location]
            if same_location:
                return same_location
        return matches

    def _candidate_ports(self, ports: list[Any]) -> list[str]:
        if self._preferred_port:
            return [self._preferred_port]

        likely = [port.device for port in self._matching_display_ports(ports)]
        other = [port.device for port in ports if port.device not in likely]

        if self._last_port in likely:
            likely.remove(self._last_port)
            likely.insert(0, self._last_port)
        elif self._last_port in other:
            other.remove(self._last_port)
            other.insert(0, self._last_port)

        return likely + other

    @staticmethod
    def _is_ready_message(line: str) -> bool:
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            return False

        return (
            isinstance(message, dict)
            and message.get("type") == "ready"
            and message.get("protocol") in (SerialManager.READY_PROTOCOL, "2")
        )

    def _open_port(self, port: str) -> serial.Serial | None:
        try:
            connection = serial.Serial(
                port=port,
                baudrate=self._baudrate,
                timeout=0.10,
                write_timeout=5,
            )
        except (SerialException, OSError):
            return None

        deadline = time.monotonic() + 3.0

        try:
            while time.monotonic() < deadline:
                raw = connection.readline()
                if not raw:
                    continue

                try:
                    line = raw.decode("utf-8").strip()
                except UnicodeDecodeError:
                    continue

                if not line:
                    continue

                if self._is_ready_message(line):
                    connection.reset_input_buffer()
                    return connection

        except (SerialException, SerialTimeoutException, OSError):
            pass

        try:
            connection.close()
        except OSError:
            pass
        return None

    def connect(self) -> bool:
        if self.is_connected:
            return True

        ports = list(list_ports.comports())
        for port in self._candidate_ports(ports):
            connection = self._open_port(port)
            if connection is None:
                continue

            self._serial = connection
            self._last_port = port
            device = next((device for device in ports if device.device == port), None)
            if device is not None:
                self._display_usb = self._usb_identity(device)
            return True

        # Firmware sends ready only at boot, so an already-running panel can
        # be silent. Fall back only to an unambiguous USB candidate.
        likely_ports = self._matching_display_ports(ports)
        if self._preferred_port:
            likely_ports = [port for port in likely_ports if port.device == self._preferred_port]
        if len(likely_ports) == 1:
            device = likely_ports[0]
            connection = None
            try:
                connection = serial.Serial(
                    port=device.device,
                    baudrate=self._baudrate,
                    timeout=0.10,
                    write_timeout=5,
                )
                time.sleep(0.20)
                connection.reset_input_buffer()
                self._last_port = device.device
                self._display_usb = self._usb_identity(device)
                self._serial = connection
                return True
            except (SerialException, OSError):
                if connection is not None:
                    connection.close()

        return False

    def disconnect(self) -> None:
        if self._serial is not None:
            try:
                if self._serial.is_open:
                    self._serial.close()
            finally:
                self._serial = None

    def send_line(self, message: str) -> bool:
        if not self.is_connected or self._serial is None:
            return False

        payload = (message.rstrip("\r\n") + "\n").encode("utf-8")

        try:
            with self._write_lock:
                self._serial.write(payload)
            return True
        except (SerialException, SerialTimeoutException, OSError):
            self.disconnect()
            return False

    def send_artwork(
        self,
        rgb565_bytes: bytes,
        width: int,
        height: int,
        chunk_size: int = 16384,
    ) -> bool:
        packet = make_artwork_packet(rgb565_bytes, width, height)

        if not self.is_connected or self._serial is None:
            return False

        try:
            with self._write_lock:
                for offset in range(0, len(packet), chunk_size):
                    self._serial.write(packet[offset : offset + chunk_size])
                self._serial.flush()
            return True
        except (SerialException, SerialTimeoutException, OSError):
            self.disconnect()
            return False

    def send_metadata_image(
        self,
        rgb565_bytes: bytes,
        width: int,
        height: int,
        chunk_size: int = 16384,
    ) -> bool:
        """Send one PC-rendered metadata panel."""
        packet = make_metadata_packet(rgb565_bytes, width, height)

        if not self.is_connected or self._serial is None:
            return False

        try:
            with self._write_lock:
                for offset in range(0, len(packet), chunk_size):
                    self._serial.write(packet[offset : offset + chunk_size])
                self._serial.flush()
            return True
        except (SerialException, SerialTimeoutException, OSError):
            self.disconnect()
            return False

    def send_source_image(
        self,
        rgb565_bytes: bytes,
        width: int,
        height: int,
        chunk_size: int = 16384,
    ) -> bool:
        """Send one PC-rendered source-selector label."""
        packet = make_source_packet(rgb565_bytes, width, height)

        if not self.is_connected or self._serial is None:
            return False

        try:
            with self._write_lock:
                for offset in range(0, len(packet), chunk_size):
                    self._serial.write(packet[offset : offset + chunk_size])
                self._serial.flush()
            return True
        except (SerialException, SerialTimeoutException, OSError):
            self.disconnect()
            return False

    def send_view_image(
        self,
        rgb565_bytes: bytes,
        width: int,
        height: int,
        chunk_size: int = 16384,
    ) -> bool:
        packet = make_view_packet(rgb565_bytes, width, height)

        if not self.is_connected or self._serial is None:
            return False

        try:
            with self._latency_lock:
                self._view_sent_at = time.monotonic()
            with self._write_lock:
                for offset in range(0, len(packet), chunk_size):
                    self._serial.write(packet[offset : offset + chunk_size])
                self._serial.flush()
            return True
        except (SerialException, SerialTimeoutException, OSError):
            self.disconnect()
            return False

    def send_background_image(
        self,
        rgb565_bytes: bytes,
        width: int,
        height: int,
        chunk_size: int = 16384,
    ) -> bool:
        packet = make_background_packet(
            rgb565_bytes,
            width,
            height,
        )

        if not self.is_connected or self._serial is None:
            return False

        try:
            with self._write_lock:
                for offset in range(0, len(packet), chunk_size):
                    self._serial.write(
                        packet[offset : offset + chunk_size]
                    )
                self._serial.flush()
            return True
        except (
            SerialException,
            SerialTimeoutException,
            OSError,
        ):
            self.disconnect()
            return False

    def read_command(self) -> dict[str, Any] | None:
        if not self.is_connected or self._serial is None:
            return None

        try:
            raw_bytes = self._serial.readline()
        except (SerialException, OSError):
            self.disconnect()
            return None

        if not raw_bytes:
            return None

        try:
            raw_message = raw_bytes.decode("utf-8").strip()
        except UnicodeDecodeError:
            return None

        return parse_command_message(raw_message)

    async def maintain_connection(
        self,
        stop_event: asyncio.Event,
        retry_seconds: float = 2.0,
    ) -> None:
        while not stop_event.is_set():
            if not self.is_connected:
                await asyncio.to_thread(self.connect)
            await asyncio.sleep(retry_seconds)
