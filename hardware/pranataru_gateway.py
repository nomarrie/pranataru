#!/usr/bin/env python3
"""
PranaTaru Raspberry Pi hardware gateway.

Reads PMS7003 particulate data, renders an ILI9341 TFT dashboard, logs CSV
locally, and posts PM2.5 readings to the PranaTaru backend.
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import logging.handlers
import math
import os
import queue
import random
import secrets
import signal
import string
import socket
import sqlite3
import struct
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent
DEFAULT_CSV = ROOT / "data" / "readings.csv"
DEFAULT_DB = ROOT / "data" / "gateway.db"
DEFAULT_LOG = ROOT / "logs" / "gateway.log"
DEFAULT_DEMO_LAT = -8.6705
DEFAULT_DEMO_LON = 115.2126
DEFAULT_DEMO_LABEL = "PranaTaru Mobile Unit"
GATEWAY_VERSION = "1.1.0-prod-pilot"


@dataclass
class PmsReading:
    pm1_0: float
    pm2_5: float
    pm10: float
    pm1_0_cf1: float
    pm2_5_cf1: float
    pm10_cf1: float
    particles_03um: int
    particles_05um: int
    particles_10um: int
    particles_25um: int
    particles_50um: int
    particles_100um: int
    raw_reserved: int
    recorded_at: str
    sensor_source: str = "pms7003"
    quality_flag: str = "pilot"
    backend_pm_enabled: bool = True
    soil_raw: int | None = None
    soil_moisture_percent: float | None = None
    soil_status: str | None = None
    light_lux: float | None = None
    light_status: str | None = None
    temperature_c: float | None = None
    humidity_percent: float | None = None
    pressure_hpa: float | None = None
    arduino_uptime_ms: int | None = None


@dataclass
class LocationState:
    lat: float | None = None
    lon: float | None = None
    accuracy: float | None = None
    label: str = ""
    updated_at: str | None = None


@dataclass
class BackendState:
    online: bool = False
    last_sent_at: str | None = None
    last_error: str = ""
    location_id: str | None = None
    score: float | None = None
    status: str | None = None
    pm25_avg: float | None = None
    ndvi: float | None = None
    area_type: str | None = None



@dataclass
class MobileEnvData:
    """Environmental + GPS data pushed from paired phone."""
    lat: float | None = None
    lon: float | None = None
    accuracy: float | None = None
    heading: float | None = None
    ndvi: float | None = None
    lst: float | None = None
    no2: float | None = None
    pm25_gee: float | None = None
    score: float | None = None
    status: str | None = None
    area_type: str | None = None
    updated_at: str | None = None


@dataclass
class RuntimeState:
    reading: PmsReading | None = None
    location: LocationState = field(default_factory=LocationState)
    backend: BackendState = field(default_factory=BackendState)
    mobile_env: MobileEnvData = field(default_factory=MobileEnvData)
    web_url: str = ""
    buffered_count: int = 0


class SharedState:
    def __init__(self, initial_label: str = "") -> None:
        self._lock = threading.Lock()
        self._state = RuntimeState(location=LocationState(label=initial_label))

    def update_reading(self, reading: PmsReading) -> None:
        with self._lock:
            self._state.reading = reading

    def update_location(self, lat: float, lon: float, accuracy: float | None, label: str | None) -> None:
        with self._lock:
            self._state.location.lat = lat
            self._state.location.lon = lon
            self._state.location.accuracy = accuracy
            if label is not None:
                self._state.location.label = label.strip()
            self._state.location.updated_at = now_iso()

    def update_backend(self, **kwargs: Any) -> None:
        with self._lock:
            for key, value in kwargs.items():
                if hasattr(self._state.backend, key):
                    setattr(self._state.backend, key, value)

    def update_mobile_env(self, **kwargs: Any) -> None:
        with self._lock:
            for key, value in kwargs.items():
                if hasattr(self._state.mobile_env, key):
                    setattr(self._state.mobile_env, key, value)
            self._state.mobile_env.updated_at = now_iso()

    def set_web_url(self, web_url: str) -> None:
        with self._lock:
            self._state.web_url = web_url

    def set_buffered_count(self, count: int) -> None:
        with self._lock:
            self._state.buffered_count = count

    def snapshot(self) -> RuntimeState:
        with self._lock:
            return RuntimeState(
                reading=self._state.reading,
                location=LocationState(**asdict(self._state.location)),
                backend=BackendState(**asdict(self._state.backend)),
                mobile_env=MobileEnvData(**asdict(self._state.mobile_env)),
                web_url=self._state.web_url,
                buffered_count=self._state.buffered_count,
            )


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def setup_logging(log_path: Path) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    formatter = logging.Formatter(
        fmt="%(asctime)s %(levelname)s %(name)s %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S%z",
    )
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.handlers.clear()

    console = logging.StreamHandler()
    console.setFormatter(formatter)
    file_handler = logging.handlers.RotatingFileHandler(
        log_path,
        maxBytes=1_000_000,
        backupCount=5,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)

    root.addHandler(console)
    root.addHandler(file_handler)


def load_env_file(path: str | None) -> None:
    if not path:
        return
    env_path = Path(path)
    if not env_path.exists():
        raise FileNotFoundError(f"Config file not found: {env_path}")
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def parse_pms7003_frame(frame: bytes, recorded_at: str | None = None) -> PmsReading:
    if len(frame) != 32:
        raise ValueError(f"PMS7003 frame must be 32 bytes, got {len(frame)}")
    if frame[0:2] != b"\x42\x4d":
        raise ValueError("PMS7003 frame header mismatch")
    frame_length = struct.unpack(">H", frame[2:4])[0]
    if frame_length != 28:
        raise ValueError(f"PMS7003 frame length mismatch: {frame_length}")

    expected_checksum = struct.unpack(">H", frame[30:32])[0]
    actual_checksum = sum(frame[:30]) & 0xFFFF
    if actual_checksum != expected_checksum:
        raise ValueError(f"PMS7003 checksum mismatch: expected {expected_checksum}, got {actual_checksum}")

    values = struct.unpack(">13H", frame[4:30])
    return PmsReading(
        pm1_0_cf1=float(values[0]),
        pm2_5_cf1=float(values[1]),
        pm10_cf1=float(values[2]),
        pm1_0=float(values[3]),
        pm2_5=float(values[4]),
        pm10=float(values[5]),
        particles_03um=values[6],
        particles_05um=values[7],
        particles_10um=values[8],
        particles_25um=values[9],
        particles_50um=values[10],
        particles_100um=values[11],
        raw_reserved=values[12],
        recorded_at=recorded_at or now_iso(),
    )


class PMS7003FrameParser:
    def __init__(self) -> None:
        self._buffer = bytearray()

    def feed(self, chunk: bytes) -> list[PmsReading]:
        self._buffer.extend(chunk)
        readings: list[PmsReading] = []

        while True:
            header_index = self._buffer.find(b"\x42\x4d")
            if header_index < 0:
                self._buffer.clear()
                break
            if header_index > 0:
                del self._buffer[:header_index]
            if len(self._buffer) < 32:
                break

            frame = bytes(self._buffer[:32])
            try:
                readings.append(parse_pms7003_frame(frame))
                del self._buffer[:32]
            except ValueError:
                del self._buffer[0]

        return readings


class PmsSensor:
    def read(self) -> PmsReading:
        raise NotImplementedError

    def send_command(self, command: str) -> bool:
        return False

    def close(self) -> None:
        return


class SerialPmsSensor(PmsSensor):
    def __init__(self, port: str, baudrate: int = 9600, timeout: float = 2.0) -> None:
        try:
            import serial  # type: ignore
        except ImportError as exc:
            raise RuntimeError("pyserial belum terinstall. Jalankan: pip install -r hardware/requirements.txt") from exc

        self._serial = serial.Serial(port=port, baudrate=baudrate, timeout=timeout)
        self._parser = PMS7003FrameParser()

    def read(self) -> PmsReading:
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            chunk = self._serial.read(32)
            if not chunk:
                continue
            readings = self._parser.feed(chunk)
            if readings:
                return readings[-1]
        raise TimeoutError("Tidak ada frame PMS7003 valid dalam 5 detik")

    def close(self) -> None:
        self._serial.close()


def parse_arduino_json_line(line: str) -> dict[str, Any] | None:
    stripped = line.strip()
    if not stripped:
        return None
    if stripped.startswith("JSON:"):
        stripped = stripped[5:].strip()
    if not stripped.startswith("{"):
        return None
    payload = json.loads(stripped)
    if not isinstance(payload, dict):
        raise ValueError("Payload Arduino bukan object JSON")
    return payload


class SerialArduinoSensor(PmsSensor):
    def __init__(
        self,
        port: str,
        baudrate: int = 9600,
        timeout: float = 2.0,
        backend_pm25: float | None = None,
    ) -> None:
        try:
            import serial  # type: ignore
        except ImportError as exc:
            raise RuntimeError("pyserial belum terinstall. Jalankan: pip install -r hardware/requirements.txt") from exc

        self._serial = serial.Serial(port=port, baudrate=baudrate, timeout=timeout)
        self._write_lock = threading.Lock()
        self._backend_pm25 = backend_pm25

    def send_command(self, command: str) -> bool:
        clean = command.strip()
        if not clean:
            return False
        payload = f"{clean}\n".encode("ascii", errors="ignore")
        with self._write_lock:
            self._serial.write(payload)
            self._serial.flush()
        return True

    def read(self) -> PmsReading:
        deadline = time.monotonic() + 8
        last_error = ""
        while time.monotonic() < deadline:
            raw = self._serial.readline()
            if not raw:
                continue
            line = raw.decode("utf-8", errors="replace").strip()
            try:
                payload = parse_arduino_json_line(line)
            except (json.JSONDecodeError, ValueError) as exc:
                last_error = str(exc)
                continue
            if payload is None:
                continue
            return self._reading_from_payload(payload)
        message = "Tidak ada JSON valid dari Arduino dalam 8 detik"
        if last_error:
            message = f"{message}: {last_error}"
        raise TimeoutError(message)

    def _reading_from_payload(self, payload: dict[str, Any]) -> PmsReading:
        pm25 = float(self._backend_pm25) if self._backend_pm25 is not None else 0.0
        soil_raw = _optional_int(payload.get("soil_raw"))
        soil_percent = _optional_float(payload.get("soil_moisture_percent"))
        light_lux = _optional_float(payload.get("light_lux"))
        temperature_c = _optional_float(payload.get("temperature_c"))
        humidity_percent = _optional_float(payload.get("humidity_percent"))
        pressure_hpa = _optional_float(payload.get("pressure_hpa"))
        return PmsReading(
            pm1_0=pm25,
            pm2_5=pm25,
            pm10=pm25,
            pm1_0_cf1=pm25,
            pm2_5_cf1=pm25,
            pm10_cf1=pm25,
            particles_03um=0,
            particles_05um=0,
            particles_10um=0,
            particles_25um=0,
            particles_50um=0,
            particles_100um=0,
            raw_reserved=0,
            recorded_at=now_iso(),
            sensor_source=str(payload.get("sensor_source") or "arduino-soil-light"),
            quality_flag="demo" if self._backend_pm25 is not None else "pilot",
            backend_pm_enabled=self._backend_pm25 is not None,
            soil_raw=soil_raw,
            soil_moisture_percent=soil_percent,
            soil_status=_optional_str(payload.get("soil_status")),
            light_lux=light_lux,
            light_status=_optional_str(payload.get("light_status")),
            temperature_c=temperature_c,
            humidity_percent=humidity_percent,
            pressure_hpa=pressure_hpa,
            arduino_uptime_ms=_optional_int(payload.get("uptime_ms")),
        )

    def close(self) -> None:
        self._serial.close()


class HybridPmsArduinoSensor(PmsSensor):
    """Combines live PMS5003/PMS7003 particulate data with Arduino soil/light/BME280 data."""

    def __init__(self, pms_sensor: PmsSensor, arduino_sensor: PmsSensor) -> None:
        self._pms = pms_sensor
        self._arduino = arduino_sensor
        self._last_pms: PmsReading | None = None
        self._last_arduino: PmsReading | None = None
        self._log = logging.getLogger("gateway.hybrid")

    def read(self) -> PmsReading:
        pms_reading: PmsReading | None = None
        arduino_reading: PmsReading | None = None
        errors: list[str] = []

        try:
            pms_reading = self._pms.read()
            self._last_pms = pms_reading
        except Exception as exc:
            errors.append(f"PMS: {exc}")
            self._log.warning("[hybrid] PMS read failed: %s", exc)
            pms_reading = self._last_pms

        try:
            arduino_reading = self._arduino.read()
            self._last_arduino = arduino_reading
        except Exception as exc:
            errors.append(f"Arduino: {exc}")
            self._log.warning("[hybrid] Arduino read failed: %s", exc)
            arduino_reading = self._last_arduino

        if pms_reading is None and arduino_reading is None:
            raise TimeoutError("Tidak ada data dari PMS maupun Arduino: " + "; ".join(errors))

        if pms_reading is not None and arduino_reading is not None:
            return PmsReading(
                pm1_0=pms_reading.pm1_0,
                pm2_5=pms_reading.pm2_5,
                pm10=pms_reading.pm10,
                pm1_0_cf1=pms_reading.pm1_0_cf1,
                pm2_5_cf1=pms_reading.pm2_5_cf1,
                pm10_cf1=pms_reading.pm10_cf1,
                particles_03um=pms_reading.particles_03um,
                particles_05um=pms_reading.particles_05um,
                particles_10um=pms_reading.particles_10um,
                particles_25um=pms_reading.particles_25um,
                particles_50um=pms_reading.particles_50um,
                particles_100um=pms_reading.particles_100um,
                raw_reserved=pms_reading.raw_reserved,
                recorded_at=now_iso(),
                sensor_source="pms-arduino-hybrid",
                quality_flag="pilot",
                backend_pm_enabled=True,
                soil_raw=arduino_reading.soil_raw,
                soil_moisture_percent=arduino_reading.soil_moisture_percent,
                soil_status=arduino_reading.soil_status,
                light_lux=arduino_reading.light_lux,
                light_status=arduino_reading.light_status,
                temperature_c=arduino_reading.temperature_c,
                humidity_percent=arduino_reading.humidity_percent,
                pressure_hpa=arduino_reading.pressure_hpa,
                arduino_uptime_ms=arduino_reading.arduino_uptime_ms,
            )

        return pms_reading if pms_reading is not None else arduino_reading  # type: ignore[return-value]

    def send_command(self, command: str) -> bool:
        return self._arduino.send_command(command)

    def close(self) -> None:
        try:
            self._pms.close()
        finally:
            self._arduino.close()


class MockPmsSensor(PmsSensor):
    def __init__(self) -> None:
        self._start = time.monotonic()

    def read(self) -> PmsReading:
        t = time.monotonic() - self._start
        pm2_5 = max(3.0, 42 + math.sin(t / 17) * 18 + random.uniform(-3, 3))
        pm1_0 = max(1.0, pm2_5 * 0.48 + random.uniform(-1, 1))
        pm10 = max(pm2_5 + 2, pm2_5 * 1.55 + random.uniform(-4, 4))
        return PmsReading(
            pm1_0=round(pm1_0, 1),
            pm2_5=round(pm2_5, 1),
            pm10=round(pm10, 1),
            pm1_0_cf1=round(pm1_0, 1),
            pm2_5_cf1=round(pm2_5, 1),
            pm10_cf1=round(pm10, 1),
            particles_03um=int(pm2_5 * 150),
            particles_05um=int(pm2_5 * 75),
            particles_10um=int(pm2_5 * 28),
            particles_25um=int(pm2_5 * 9),
            particles_50um=int(pm2_5 * 2),
            particles_100um=max(0, int(pm2_5 / 3)),
            raw_reserved=0,
            recorded_at=now_iso(),
            sensor_source="mock-pms7003",
            quality_flag="demo",
        )


def air_status(pm25: float) -> tuple[str, str]:
    if pm25 <= 15:
        return "Baik", "#10B981"
    if pm25 <= 35:
        return "Sedang", "#F59E0B"
    if pm25 <= 55:
        return "Tidak Sehat", "#F97316"
    return "Buruk", "#EF4444"


def build_iot_sensor_payload(reading: PmsReading) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "sensor_source": reading.sensor_source,
        "backend_pm_enabled": reading.backend_pm_enabled,
        "status": air_status(reading.pm2_5)[0] if reading.backend_pm_enabled else reading.soil_status,
        "soil_raw": reading.soil_raw,
        "soil_moisture_percent": reading.soil_moisture_percent,
        "soil_status": reading.soil_status,
        "light_lux": reading.light_lux,
        "light_status": reading.light_status,
        "temperature_c": reading.temperature_c,
        "humidity_percent": reading.humidity_percent,
        "pressure_hpa": reading.pressure_hpa,
    }
    if reading.backend_pm_enabled:
        payload.update({
            "pm1_0": reading.pm1_0,
            "pm2_5": reading.pm2_5,
            "pm10": reading.pm10,
            "pm1_0_cf1": reading.pm1_0_cf1,
            "pm2_5_cf1": reading.pm2_5_cf1,
        })
    return {key: value for key, value in payload.items() if value is not None}


class CsvLogger:
    HEADERS = [
        "recorded_at", "pm1_0", "pm2_5", "pm10", "pm1_0_cf1", "pm2_5_cf1", "pm10_cf1",
        "particles_03um", "particles_05um", "particles_10um", "particles_25um",
        "particles_50um", "particles_100um", "lat", "lon", "accuracy", "label",
        "sensor_source", "quality_flag", "soil_raw", "soil_moisture_percent",
        "soil_status", "light_lux", "light_status", "temperature_c",
        "humidity_percent", "pressure_hpa", "backend_online", "backend_location_id",
        "green_priority_score", "status",
    ]

    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._headers = self.HEADERS
        if not self.path.exists():
            with self.path.open("w", newline="", encoding="utf-8") as handle:
                csv.DictWriter(handle, fieldnames=self._headers).writeheader()
        else:
            with self.path.open("r", newline="", encoding="utf-8") as handle:
                reader = csv.reader(handle)
                existing_headers = next(reader, None)
                if existing_headers:
                    self._headers = existing_headers

    def append(self, reading: PmsReading, snapshot: RuntimeState) -> None:
        row = asdict(reading)
        row.update({
            "lat": snapshot.location.lat,
            "lon": snapshot.location.lon,
            "accuracy": snapshot.location.accuracy,
            "label": snapshot.location.label,
            "backend_online": int(snapshot.backend.online),
            "backend_location_id": snapshot.backend.location_id,
            "green_priority_score": snapshot.backend.score,
            "status": snapshot.backend.status,
        })
        with self._lock, self.path.open("a", newline="", encoding="utf-8") as handle:
            csv.DictWriter(handle, fieldnames=self._headers, extrasaction="ignore").writerow(row)


class GatewayStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA synchronous=NORMAL")
        self._migrate()

    def _migrate(self) -> None:
        with self._conn:
            self._conn.execute("""
                CREATE TABLE IF NOT EXISTS sensor_samples (
                  id INTEGER PRIMARY KEY AUTOINCREMENT,
                  recorded_at TEXT NOT NULL,
                  pm1_0 REAL NOT NULL,
                  pm2_5 REAL NOT NULL,
                  pm10 REAL NOT NULL,
                  payload_json TEXT NOT NULL,
                  backend_payload_json TEXT,
                  created_at TEXT NOT NULL
                )
            """)
            self._conn.execute("""
                CREATE TABLE IF NOT EXISTS readings_outbox (
                  id INTEGER PRIMARY KEY AUTOINCREMENT,
                  payload_json TEXT NOT NULL,
                  status TEXT NOT NULL DEFAULT 'pending',
                  attempts INTEGER NOT NULL DEFAULT 0,
                  last_error TEXT,
                  created_at TEXT NOT NULL,
                  updated_at TEXT NOT NULL,
                  sent_at TEXT
                )
            """)
            self._conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_readings_outbox_status_id
                  ON readings_outbox(status, id)
            """)
            self._conn.execute("""
                CREATE TABLE IF NOT EXISTS device_events (
                  id INTEGER PRIMARY KEY AUTOINCREMENT,
                  level TEXT NOT NULL,
                  event_type TEXT NOT NULL,
                  message TEXT NOT NULL,
                  metadata_json TEXT,
                  created_at TEXT NOT NULL
                )
            """)

    def record_sample(self, reading: PmsReading, backend_payload: dict[str, Any] | None) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                """
                INSERT INTO sensor_samples (
                  recorded_at, pm1_0, pm2_5, pm10, payload_json, backend_payload_json, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    reading.recorded_at,
                    reading.pm1_0,
                    reading.pm2_5,
                    reading.pm10,
                    json.dumps(asdict(reading), separators=(",", ":")),
                    json.dumps(backend_payload, separators=(",", ":")) if backend_payload else None,
                    now_iso(),
                ),
            )

    def enqueue(self, payload: dict[str, Any]) -> None:
        timestamp = now_iso()
        with self._lock, self._conn:
            self._conn.execute(
                """
                INSERT INTO readings_outbox (payload_json, status, created_at, updated_at)
                VALUES (?, 'pending', ?, ?)
                """,
                (json.dumps(payload, separators=(",", ":")), timestamp, timestamp),
            )

    def pending_batch(self, limit: int = 5) -> list[tuple[int, dict[str, Any]]]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT id, payload_json
                FROM readings_outbox
                WHERE status = 'pending'
                ORDER BY id ASC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        batch: list[tuple[int, dict[str, Any]]] = []
        for row in rows:
            try:
                batch.append((int(row["id"]), json.loads(row["payload_json"])))
            except json.JSONDecodeError:
                self.mark_failed(int(row["id"]), "Payload JSON lokal corrupt")
        return batch

    def mark_sent(self, row_id: int) -> None:
        timestamp = now_iso()
        with self._lock, self._conn:
            self._conn.execute(
                """
                UPDATE readings_outbox
                SET status = 'sent', sent_at = ?, updated_at = ?
                WHERE id = ?
                """,
                (timestamp, timestamp, row_id),
            )

    def mark_failed(self, row_id: int, error: str) -> None:
        with self._lock, self._conn:
            row = self._conn.execute(
                "SELECT attempts FROM readings_outbox WHERE id = ?",
                (row_id,),
            ).fetchone()
            attempts = int(row["attempts"] or 0) if row else 0
            status = "failed" if attempts + 1 >= 20 else "pending"
            self._conn.execute(
                """
                UPDATE readings_outbox
                SET status = ?, attempts = attempts + 1, last_error = ?, updated_at = ?
                WHERE id = ?
                """,
                (status, error[:240], now_iso(), row_id),
            )

    def count_pending(self) -> int:
        with self._lock:
            row = self._conn.execute(
                "SELECT COUNT(*) AS count FROM readings_outbox WHERE status = 'pending'",
            ).fetchone()
        return int(row["count"] if row else 0)

    def add_event(self, level: str, event_type: str, message: str, metadata: dict[str, Any] | None = None) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                """
                INSERT INTO device_events (level, event_type, message, metadata_json, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (level, event_type, message, json.dumps(metadata or {}, separators=(",", ":")), now_iso()),
            )

    def close(self) -> None:
        with self._lock:
            self._conn.close()


class BackendClient:
    def __init__(self, api_base: str, api_key: str, timeout: float = 8.0) -> None:
        self.api_base = api_base.rstrip("/")
        self.api_key = api_key
        self.timeout = timeout

    def _request_json(self, method: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        data = None if body is None else json.dumps(body).encode("utf-8")
        req = urllib.request.Request(
            f"{self.api_base}{path}",
            data=data,
            method=method,
            headers={
                "Content-Type": "application/json",
                "x-api-key": self.api_key,
                "User-Agent": "PranaTaruHardwareGateway/1.0",
            },
        )
        with urllib.request.urlopen(req, timeout=self.timeout) as response:
            try:
                payload = json.loads(response.read().decode("utf-8"))
            except json.JSONDecodeError as exc:
                raise RuntimeError("Backend response bukan JSON valid") from exc
        if not payload.get("success", True):
            message = payload.get("error", {}).get("message") or "Backend returned success=false"
            raise RuntimeError(message)
        return payload.get("data", payload)

    def post_reading(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request_json("POST", "/readings", payload)

    def post_heartbeat(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request_json("POST", "/devices/heartbeat", payload)

    def get_location(self, location_id: str) -> dict[str, Any]:
        return self._request_json("GET", f"/locations/{location_id}")

    def post_and_poll_score(self, payload: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any] | None]:
        reading = self.post_reading(payload)
        location_id = reading.get("location_id")
        if not location_id:
            return reading, None

        detail = None
        for delay in (0.7, 1.3, 2.0):
            time.sleep(delay)
            detail = self.get_location(location_id)
            if detail.get("latest_score"):
                break
        return reading, detail

    # ── IoT relay endpoints ────────────────────────────────────────────────

    def iot_register(self) -> dict[str, Any]:
        """Register Pi on server and get a pairing code."""
        return self._request_json("POST", "/iot/register")

    def iot_get_mobile_env(self) -> dict[str, Any] | None:
        """Poll GPS + env data pushed by the paired phone."""
        try:
            result = self._request_json("GET", "/iot/mobile-env")
            return result  # may be None if no phone paired yet
        except Exception:
            return None

    def iot_push_sensor(self, reading: "PmsReading") -> None:
        """Push latest hardware reading to server for phone to read."""
        self._request_json("POST", "/iot/sensor", build_iot_sensor_payload(reading))

    def iot_get_shutdown_command(self) -> dict[str, Any] | None:
        """Poll a short-lived shutdown command as a realtime fallback."""
        result = self._request_json("GET", "/iot/commands/shutdown")
        return result if isinstance(result, dict) else None

    def iot_ack_shutdown(self, command_id: str) -> bool:
        encoded = urllib.parse.quote(command_id, safe="")
        result = self._request_json("POST", f"/iot/commands/shutdown/{encoded}/ack")
        return bool(result and result.get("status") == "accepted")


def socket_origin_from_api_base(api_base: str) -> str:
    parsed = urllib.parse.urlparse(api_base)
    if not parsed.scheme or not parsed.netloc:
        return api_base.rstrip("/")
    return urllib.parse.urlunparse((parsed.scheme, parsed.netloc, "", "", "", ""))


class IotRealtimeClient:
    def __init__(
        self,
        api_base: str,
        api_key: str,
        state: SharedState,
        pairing_mgr: PairingManager,
        shutdown_requests: "queue.Queue[str]",
    ) -> None:
        try:
            import socketio  # type: ignore
        except ImportError as exc:
            raise RuntimeError("python-socketio belum terinstall; realtime IoT memakai REST fallback") from exc

        self._socketio = socketio
        self._origin = socket_origin_from_api_base(api_base)
        self._api_key = api_key
        self._state = state
        self._pairing_mgr = pairing_mgr
        self._shutdown_requests = shutdown_requests
        self._client = socketio.Client(reconnection=True, logger=False, engineio_logger=False)
        self._connected = False
        self._joined = False
        self._log = logging.getLogger("gateway.iot.ws")
        self._setup_handlers()

    @property
    def connected(self) -> bool:
        return self._connected and self._joined and self._client.connected

    def _setup_handlers(self) -> None:
        @self._client.event
        def connect() -> None:
            self._connected = True
            self._joined = False
            self._log.info("iot ws connected origin=%s", self._origin)
            self._client.emit("iot:pi:join", {"api_key": self._api_key}, callback=self._on_join_ack)

        @self._client.event
        def disconnect() -> None:
            self._connected = False
            self._joined = False
            self._log.warning("iot ws disconnected")

        @self._client.on("iot:paired")
        def on_paired(data: dict[str, Any] | None = None) -> None:
            payload = data or {}
            peer_label = str(payload.get("peer_label") or "HP")
            self._pairing_mgr.update_from_server("", 0, paired=True, peer_label=peer_label)
            self._log.info("iot paired peer=%s", peer_label)

        @self._client.on("iot:unpaired")
        def on_unpaired(_data: dict[str, Any] | None = None) -> None:
            self._pairing_mgr.update_from_server("", 0, paired=False, peer_label="")
            self._log.info("iot unpaired; waiting for fresh pairing code")

        @self._client.on("iot:pairing")
        def on_pairing(data: dict[str, Any] | None = None) -> None:
            payload = data or {}
            self._pairing_mgr.update_from_server(
                str(payload.get("code") or ""),
                int(payload.get("expires_in") or 0),
                paired=bool(payload.get("paired")),
                peer_label=str(payload.get("peer_label") or ""),
            )

        @self._client.on("iot:env")
        def on_env(data: dict[str, Any] | None = None) -> None:
            mobile = data or {}
            if mobile.get("lat") is None or mobile.get("lon") is None:
                return
            self._state.update_location(
                float(mobile["lat"]), float(mobile["lon"]),
                mobile.get("accuracy"), None,
            )
            self._state.update_mobile_env(**{
                key: mobile.get(key) for key in (
                    "lat", "lon", "accuracy", "heading",
                    "ndvi", "lst", "no2", "pm25_gee",
                    "score", "status", "area_type",
                )
            })

        @self._client.on("iot:error")
        def on_error(data: dict[str, Any] | None = None) -> None:
            self._log.warning("iot ws error=%s", data)

        @self._client.on("iot:shutdown-request")
        def on_shutdown_request(data: dict[str, Any] | None = None) -> None:
            command_id = str((data or {}).get("command_id") or "").strip()
            if not command_id:
                self._log.warning("iot shutdown request missing command_id")
                return
            self._shutdown_requests.put(command_id)
            self._log.warning("iot remote shutdown queued command_id=%s", command_id)

    def _on_join_ack(self, ack: dict[str, Any] | None = None) -> None:
        if not ack or not ack.get("success"):
            self._joined = False
            self._log.warning("iot ws join failed ack=%s", ack)
            return
        self._joined = True
        data = ack.get("data") or {}
        if data.get("paired"):
            self._pairing_mgr.update_from_server("", 0, paired=True, peer_label=str(data.get("peer_label") or "HP"))

    def start(self, stop: threading.Event) -> None:
        def run() -> None:
            while not stop.is_set():
                try:
                    if not self._client.connected:
                        self._client.connect(self._origin, transports=["websocket", "polling"], wait_timeout=8)
                    stop.wait(5.0)
                except Exception as exc:
                    self._connected = False
                    self._log.warning("iot ws connect failed error=%s", exc)
                    stop.wait(10.0)
            try:
                self._client.disconnect()
            except Exception:
                pass

        threading.Thread(target=run, daemon=True).start()

    def emit_sensor(self, reading: PmsReading) -> bool:
        if not self.connected:
            return False
        try:
            self._client.emit("iot:sensor", build_iot_sensor_payload(reading))
            return True
        except Exception as exc:
            self._log.debug("iot ws sensor emit failed: %s", exc)
            return False


def _gen_pairing_code() -> str:
    alphabet = string.ascii_uppercase + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(6))


class PairingManager:
    """Manages pairing state between Pi and a mobile phone. Now acts as a synced copy of the Node.js server state."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._code = ""
        self._expires_in = 0
        self._updated_at = time.monotonic()
        self._paired = False
        self._session_id: str | None = None
        self._peer_label: str = ""

    def update_from_server(self, code: str, expires_in: int, paired: bool = False, peer_label: str = "") -> None:
        """Syncs the pairing state from the Node.js server."""
        with self._lock:
            self._code = code
            self._expires_in = expires_in
            self._updated_at = time.monotonic()
            self._paired = paired
            self._peer_label = peer_label

    def get_code_for_display(self) -> tuple[str, int]:
        """Returns (code, seconds_remaining) based on last server sync."""
        with self._lock:
            if self._paired or not self._code:
                return ("", 0)
            elapsed = time.monotonic() - self._updated_at
            remaining = max(0, int(self._expires_in - elapsed))
            return (self._code, remaining)

    def get_status(self) -> dict:
        """Local HTTP status (if still used) just mirrors the server state."""
        with self._lock:
            elapsed = time.monotonic() - self._updated_at
            remaining = max(0, int(self._expires_in - elapsed))
            return {
                "paired": self._paired,
                "code_valid": not self._paired and remaining > 0,
                "expires_in": remaining,
                "peer_label": self._peer_label,
            }

    @property
    def is_paired(self) -> bool:
        with self._lock:
            return self._paired

    @property
    def peer_label(self) -> str:
        with self._lock:
            return self._peer_label


class Display:
    def render(self, snapshot: RuntimeState) -> None:
        raise NotImplementedError



class ConsoleDisplay(Display):
    def __init__(self) -> None:
        self._last_line = ""

    def render(self, snapshot: RuntimeState) -> None:
        reading = snapshot.reading
        if not reading:
            return
        score = snapshot.backend.score if snapshot.backend.score is not None else "-"
        location = snapshot.location.label or "no-location"
        if reading.soil_moisture_percent is not None or reading.light_lux is not None:
            line = (
                f"Soil={_fmt_optional(reading.soil_moisture_percent, 0)}% "
                f"{reading.soil_status or '-'} | Lux={_fmt_optional(reading.light_lux, 1)} | "
                f"PM backend={'on' if reading.backend_pm_enabled else 'off'} | "
                f"loc={location} | buffer={snapshot.buffered_count}"
            )
        else:
            status, _ = air_status(reading.pm2_5)
            line = (
                f"PM2.5={reading.pm2_5:.1f} {status} | PM1={reading.pm1_0:.1f} "
                f"PM10={reading.pm10:.1f} | score={score} | loc={location} | "
                f"buffer={snapshot.buffered_count}"
            )
        if line != self._last_line:
            print(line, flush=True)
            self._last_line = line


class LcdDisplay(Display):
    PANEL_WIDTH = 320
    PANEL_HEIGHT = 240

    def __init__(self, rotate: int = 0, page_seconds: float = 5.0,
                 pairing_mgr: "PairingManager | None" = None,
                 web_ip: str = "", web_port: int = 8765) -> None:
        try:
            from luma.core.interface.serial import spi  # type: ignore
            from luma.lcd.device import ili9341  # type: ignore
            from PIL import Image, ImageDraw, ImageFont  # type: ignore
        except ImportError as exc:
            raise RuntimeError("LCD dependency belum terinstall. Jalankan: pip install -r hardware/requirements.txt") from exc

        serial = spi(port=0, device=0, gpio_DC=24, gpio_RST=25, bus_speed_hz=32_000_000)
        self._device = ili9341(serial, width=self.PANEL_WIDTH, height=self.PANEL_HEIGHT, rotate=rotate)
        self.WIDTH, self.HEIGHT = self._device.size
        self._portrait = self.HEIGHT > self.WIDTH
        self._Image = Image
        self._ImageDraw = ImageDraw
        self._font_small = ImageFont.load_default()
        self._font = ImageFont.load_default()
        self._font_big = ImageFont.load_default()
        self._page = 0
        self._page_seconds = max(2.0, page_seconds)
        self._last_switch = 0.0
        self._pairing_mgr = pairing_mgr
        self._web_ip = web_ip
        self._web_port = web_port
        self._history: list[dict[str, float | str | None]] = []
        self._last_history_at = ""

    def render(self, snapshot: RuntimeState) -> None:
        now = time.monotonic()
        self._record_history(snapshot)
        image = self._Image.new("RGB", (self.WIDTH, self.HEIGHT), "#0B1121")
        draw = self._ImageDraw.Draw(image)

        # If pairing not done — lock LCD to pairing page only
        if self._pairing_mgr is not None and not self._pairing_mgr.is_paired:
            self._draw_pairing(draw)
            self._device.display(image)
            return

        if now - self._last_switch >= self._page_seconds:
            self._page = (self._page + 1) % 5
            self._last_switch = now

        if self._page == 0:
            if self._has_arduino_env(snapshot):
                self._draw_env_live(draw, snapshot)
            else:
                self._draw_air_live(draw, snapshot)
        elif self._page == 1:
            if self._has_arduino_env(snapshot):
                self._draw_env_details(draw, snapshot)
            else:
                self._draw_particles(draw, snapshot)
        elif self._page == 2:
            self._draw_trends(draw, snapshot)
        elif self._page == 3:
            self._draw_priority_cards(draw, snapshot)
        else:
            self._draw_iot_sync(draw, snapshot)
        self._device.display(image)

    def _header(self, draw: Any, title: str, snapshot: RuntimeState | None = None) -> None:
        draw.rectangle((0, 0, self.WIDTH, 28), fill="#111827")
        draw.text((10, 8), "PranaTaru", fill="#10B981", font=self._font)
        draw.text((self.WIDTH - 88, 8), title[:12], fill="#CBD5E1", font=self._font)
        if snapshot is not None:
            reading = snapshot.reading
            led_color = "#10B981" if reading else "#EF4444"
            if reading and not snapshot.backend.online and reading.backend_pm_enabled:
                led_color = "#F59E0B"
            draw.ellipse((self.WIDTH - 104, 9, self.WIDTH - 96, 17), fill=led_color)

    def _reading_or_wait(self, draw: Any, snapshot: RuntimeState) -> PmsReading | None:
        if snapshot.reading:
            return snapshot.reading
        draw.text((14, self.HEIGHT // 2 - 10), "Menunggu data sensor...", fill="#CBD5E1", font=self._font)
        return None

    def _has_arduino_env(self, snapshot: RuntimeState) -> bool:
        reading = snapshot.reading
        if reading is None:
            return False
        return reading.soil_moisture_percent is not None or reading.light_lux is not None

    def _record_history(self, snapshot: RuntimeState) -> None:
        reading = snapshot.reading
        if reading is None or reading.recorded_at == self._last_history_at:
            return
        self._last_history_at = reading.recorded_at
        self._history.append({
            "recorded_at": reading.recorded_at,
            "pm1_0": reading.pm1_0,
            "pm2_5": reading.pm2_5,
            "pm10": reading.pm10,
            "soil": reading.soil_moisture_percent,
            "lux": reading.light_lux,
            "temp": reading.temperature_c,
            "humidity": reading.humidity_percent,
            "pressure": reading.pressure_hpa,
        })
        if len(self._history) > 48:
            del self._history[:-48]

    def _fmt_num(self, value: float | int | None, digits: int = 1, fallback: str = "-") -> str:
        if value is None:
            return fallback
        try:
            return f"{float(value):.{digits}f}"
        except (TypeError, ValueError):
            return fallback

    def _latest_score(self, snapshot: RuntimeState) -> float | None:
        return snapshot.mobile_env.score if snapshot.mobile_env.score is not None else snapshot.backend.score

    def _latest_status(self, snapshot: RuntimeState) -> str:
        return snapshot.mobile_env.status or snapshot.backend.status or "Menunggu scoring"

    def _latest_ndvi(self, snapshot: RuntimeState) -> float | None:
        return snapshot.mobile_env.ndvi if snapshot.mobile_env.ndvi is not None else snapshot.backend.ndvi

    def _latest_area(self, snapshot: RuntimeState) -> str:
        return snapshot.mobile_env.area_type or snapshot.backend.area_type or snapshot.location.label or "-"

    def _score_color(self, score: float | None) -> str:
        if score is None:
            return "#E2E8F0"
        if score < 40:
            return "#10B981"
        if score < 70:
            return "#F59E0B"
        return "#EF4444"

    def _soil_color(self, percent: float | None, status: str) -> str:
        normalized = status.upper()
        if normalized.startswith("ERROR"):
            return "#EF4444"
        if normalized == "KERING":
            return "#F97316"
        if normalized == "BASAH":
            return "#38BDF8"
        if percent is None:
            return "#E2E8F0"
        if percent < 30:
            return "#F97316"
        if percent > 80:
            return "#38BDF8"
        return "#10B981"

    def _card(
        self, draw: Any, x: int, y: int, width: int, height: int,
        label: str, value: str, accent: str = "#E2E8F0", sub: str = "",
    ) -> None:
        draw.rounded_rectangle((x, y, x + width, y + height), radius=6, outline="#1E293B", fill="#111827")
        draw.text((x + 8, y + 7), label[:18], fill="#94A3B8", font=self._font_small)
        draw.text((x + 8, y + 28), str(value)[:18], fill=accent, font=self._font)
        if sub:
            draw.text((x + 8, y + height - 14), sub[:22], fill="#64748B", font=self._font_small)

    def _series(self, key: str) -> list[float]:
        values: list[float] = []
        for item in self._history:
            value = item.get(key)
            if isinstance(value, (float, int)):
                values.append(float(value))
        return values

    def _sparkline(
        self, draw: Any, box: tuple[int, int, int, int], values: list[float],
        color: str, label: str, unit: str = "",
    ) -> None:
        x1, y1, x2, y2 = box
        draw.rounded_rectangle(box, radius=6, outline="#1E293B", fill="#111827")
        latest = "-"
        if values:
            latest = f"{values[-1]:.0f}" if abs(values[-1]) >= 10 else f"{values[-1]:.1f}"
        draw.text((x1 + 8, y1 + 6), label[:16], fill="#94A3B8", font=self._font_small)
        draw.text((x2 - 62, y1 + 6), f"{latest}{unit}"[:10], fill=color, font=self._font_small)
        chart = (x1 + 8, y1 + 24, x2 - 8, y2 - 9)
        draw.line((chart[0], chart[3], chart[2], chart[3]), fill="#1E293B")
        if len(values) < 2:
            draw.text((chart[0], chart[1] + 8), "collecting...", fill="#64748B", font=self._font_small)
            return
        window = values[-24:]
        min_v = min(window)
        max_v = max(window)
        if max_v - min_v < 0.01:
            max_v = min_v + 1.0
        points: list[tuple[int, int]] = []
        span_x = max(1, chart[2] - chart[0])
        span_y = max(1, chart[3] - chart[1])
        for idx, value in enumerate(window):
            x = chart[0] + int((idx / max(1, len(window) - 1)) * span_x)
            y = chart[3] - int(((value - min_v) / (max_v - min_v)) * span_y)
            points.append((x, y))
        for grid_idx in range(1, 3):
            gy = chart[1] + int((span_y / 3) * grid_idx)
            draw.line((chart[0], gy, chart[2], gy), fill="#172033")
        draw.line(points, fill=color, width=2)
        for point in points[-3:]:
            draw.ellipse((point[0] - 2, point[1] - 2, point[0] + 2, point[1] + 2), fill=color)

    def _gauge(
        self, draw: Any, x: int, y: int, width: int, label: str,
        value: float | None, max_value: float, color: str, unit: str = "",
    ) -> None:
        draw.text((x, y), label[:10], fill="#94A3B8", font=self._font_small)
        draw.rounded_rectangle((x, y + 16, x + width, y + 25), radius=4, fill="#1E293B")
        if value is not None:
            ratio = max(0.0, min(1.0, float(value) / max_value))
            draw.rounded_rectangle((x, y + 16, x + int(width * ratio), y + 25), radius=4, fill=color)
            text = f"{value:.0f}{unit}" if abs(value) >= 10 else f"{value:.1f}{unit}"
        else:
            text = "-"
        draw.text((x + width + 6, y + 13), text[:8], fill=color, font=self._font_small)

    def _draw_air_live(self, draw: Any, snapshot: RuntimeState) -> None:
        self._header(draw, "Air Live", snapshot)
        reading = self._reading_or_wait(draw, snapshot)
        if not reading:
            return
        status, color = air_status(reading.pm2_5)
        draw.text((14, 48), "PM2.5", fill="#94A3B8", font=self._font)
        draw.text((14, 72), f"{reading.pm2_5:.1f}", fill=color, font=self._font_big)
        draw.text((114, 86), "ug/m3", fill="#64748B", font=self._font)

        if self._portrait:
            draw.rounded_rectangle((14, 108, self.WIDTH - 14, 142), radius=6, outline=color, fill="#111827")
            draw.text((28, 120), status, fill=color, font=self._font)
            card_w = (self.WIDTH - 36) // 2
            self._metric(draw, 14, 162, "PM1.0", f"{reading.pm1_0:.1f}", width=card_w)
            self._metric(draw, 26 + card_w, 162, "PM10", f"{reading.pm10:.1f}", width=card_w)
            self._metric(draw, 14, 220, "Update", reading.recorded_at[11:19], width=self.WIDTH - 28)
            footer_y = self.HEIGHT - 30
        else:
            score = self._latest_score(snapshot)
            gps_text = "GPS HP: wait"
            if snapshot.mobile_env.lat is not None and snapshot.mobile_env.lon is not None:
                gps_text = f"{snapshot.mobile_env.lat:.4f}, {snapshot.mobile_env.lon:.4f}"
            elif snapshot.location.lat is not None and snapshot.location.lon is not None:
                gps_text = f"{snapshot.location.lat:.4f}, {snapshot.location.lon:.4f}"

            draw.rounded_rectangle((180, 48, 306, 92), radius=6, outline=color, fill="#111827")
            draw.text((190, 61), status[:16], fill=color, font=self._font)
            self._card(draw, 14, 124, 88, 58, "PM1.0", f"{reading.pm1_0:.1f}", "#E2E8F0", "ug/m3")
            self._card(draw, 112, 124, 88, 58, "PM10", f"{reading.pm10:.1f}", "#E2E8F0", "ug/m3")
            self._card(
                draw, 210, 124, 96, 58, "Score",
                "-" if score is None else f"{score:.0f}",
                self._score_color(score),
                self._latest_status(snapshot),
            )
            draw.text((14, 192), gps_text[:42], fill="#94A3B8", font=self._font_small)
            draw.text((230, 192), reading.recorded_at[11:19], fill="#64748B", font=self._font_small)
            footer_y = 206

        if snapshot.location.lat is None:
            draw.text((14, footer_y), f"Buka {snapshot.web_url}"[:38], fill="#F59E0B", font=self._font_small)
        else:
            label = self._latest_area(snapshot)
            draw.text((14, footer_y), label[:38], fill="#CBD5E1", font=self._font_small)

    def _draw_particles(self, draw: Any, snapshot: RuntimeState) -> None:
        self._header(draw, "Particles", snapshot)
        reading = self._reading_or_wait(draw, snapshot)
        if not reading:
            return
        items = [
            (">0.3um", reading.particles_03um),
            (">0.5um", reading.particles_05um),
            (">1.0um", reading.particles_10um),
            (">2.5um", reading.particles_25um),
            (">5.0um", reading.particles_50um),
            (">10um", reading.particles_100um),
        ]
        cols = 2
        card_w = (self.WIDTH - 36) // cols
        step_y = 58 if not self._portrait else 52
        for idx, (label, value) in enumerate(items):
            x = 14 + (idx % cols) * (card_w + 12)
            y = 48 + (idx // cols) * step_y
            self._metric(draw, x, y, label, str(value), width=card_w)
        draw.text((14, self.HEIGHT - 20), "count per 0.1L air - PMS7003", fill="#64748B", font=self._font_small)

    def _draw_env_live(self, draw: Any, snapshot: RuntimeState) -> None:
        self._header(draw, "Garden", snapshot)
        reading = self._reading_or_wait(draw, snapshot)
        if not reading:
            return
        soil = reading.soil_moisture_percent
        status = reading.soil_status or "-"
        color = self._soil_color(soil, status)
        draw.text((14, 48), "Soil Moist", fill="#94A3B8", font=self._font)
        draw.text((14, 72), self._fmt_num(soil, 0), fill=color, font=self._font_big)
        draw.text((86, 86), "%", fill="#64748B", font=self._font)
        draw.rounded_rectangle((180, 48, 306, 92), radius=6, outline=color, fill="#111827")
        draw.text((190, 61), status[:16], fill=color, font=self._font)

        self._card(draw, 14, 124, 88, 58, "Raw A0", "-" if reading.soil_raw is None else str(reading.soil_raw))
        self._card(draw, 112, 124, 88, 58, "Cahaya", self._fmt_num(reading.light_lux, 1), "#E2E8F0", "lux")
        self._card(draw, 210, 124, 96, 58, "BH1750", reading.light_status or "-")
        draw.text((14, 192), f"Arduino {reading.arduino_uptime_ms or 0}ms"[:32], fill="#94A3B8", font=self._font_small)
        draw.text((230, 192), reading.recorded_at[11:19], fill="#64748B", font=self._font_small)
        footer = "PM backend aktif" if reading.backend_pm_enabled else "PM backend off - soil/lux lokal"
        draw.text((14, 212), footer[:42], fill="#CBD5E1", font=self._font_small)

    def _draw_env_details(self, draw: Any, snapshot: RuntimeState) -> None:
        self._header(draw, "Soil Light", snapshot)
        reading = self._reading_or_wait(draw, snapshot)
        if not reading:
            return
        cards = [
            ("Soil", f"{self._fmt_num(reading.soil_moisture_percent, 0)}%"),
            ("Status", reading.soil_status or "-"),
            ("Raw A0", "-" if reading.soil_raw is None else str(reading.soil_raw)),
            ("Lux", self._fmt_num(reading.light_lux, 1)),
            ("Temp", self._fmt_num(reading.temperature_c, 1)),
            ("Humid", f"{self._fmt_num(reading.humidity_percent, 0)}%"),
        ]
        cols = 2 if self._portrait else 3
        card_w = (self.WIDTH - 24 - (cols - 1) * 10) // cols
        card_h = 58
        row_gap = 12 if self._portrait else 16
        for idx, (label, value) in enumerate(cards):
            x = 12 + (idx % cols) * (card_w + 10)
            y = 45 + (idx // cols) * (card_h + row_gap)
            self._card(draw, x, y, card_w, card_h, label, str(value)[:12])
        draw.text((14, self.HEIGHT - 20), "USB serial Arduino -> Raspberry Pi", fill="#64748B", font=self._font_small)

    def _draw_trends(self, draw: Any, snapshot: RuntimeState) -> None:
        self._header(draw, "Trend", snapshot)
        reading = self._reading_or_wait(draw, snapshot)
        if not reading:
            return

        if self._has_arduino_env(snapshot):
            if self._portrait:
                self._sparkline(draw, (10, 42, self.WIDTH - 10, 98), self._series("soil"), "#10B981", "Soil", "%")
                self._sparkline(draw, (10, 108, self.WIDTH - 10, 164), self._series("lux"), "#F59E0B", "Lux")
                self._sparkline(draw, (10, 174, self.WIDTH - 10, 230), self._series("temp"), "#38BDF8", "Temp", "C")
                return
            self._sparkline(draw, (12, 42, 156, 108), self._series("soil"), "#10B981", "Soil", "%")
            self._sparkline(draw, (164, 42, 308, 108), self._series("lux"), "#F59E0B", "Lux")
            self._sparkline(draw, (12, 118, 156, 184), self._series("temp"), "#38BDF8", "Temp", "C")
            self._sparkline(draw, (164, 118, 308, 184), self._series("humidity"), "#A78BFA", "Humidity", "%")
            self._gauge(draw, 14, 198, 76, "Soil", reading.soil_moisture_percent, 100, self._soil_color(reading.soil_moisture_percent, reading.soil_status or ""), "%")
            self._gauge(draw, 134, 198, 76, "Lux", reading.light_lux, 1200, "#F59E0B")
            self._gauge(draw, 244, 198, 42, "Temp", reading.temperature_c, 45, "#38BDF8", "C")
            return

        if self._portrait:
            self._sparkline(draw, (10, 42, self.WIDTH - 10, 98), self._series("pm2_5"), "#F59E0B", "PM2.5")
            self._sparkline(draw, (10, 108, self.WIDTH - 10, 164), self._series("pm10"), "#EF4444", "PM10")
            self._sparkline(draw, (10, 174, self.WIDTH - 10, 230), self._series("pm1_0"), "#38BDF8", "PM1.0")
            return
        self._sparkline(draw, (12, 42, 308, 108), self._series("pm2_5"), "#F59E0B", "PM2.5", " ug")
        self._sparkline(draw, (12, 118, 156, 184), self._series("pm10"), "#EF4444", "PM10", " ug")
        self._sparkline(draw, (164, 118, 308, 184), self._series("pm1_0"), "#38BDF8", "PM1.0", " ug")
        status, color = air_status(reading.pm2_5)
        self._gauge(draw, 14, 198, 180, status, reading.pm2_5, 100, color, " ug")
        draw.text((224, 211), reading.recorded_at[11:19], fill="#64748B", font=self._font_small)

    def _draw_priority_cards(self, draw: Any, snapshot: RuntimeState) -> None:
        self._header(draw, "Priority", snapshot)
        reading = self._reading_or_wait(draw, snapshot)
        if not reading:
            return
        score = self._latest_score(snapshot)
        ndvi = self._latest_ndvi(snapshot)
        if self._has_arduino_env(snapshot):
            cards = [
                ("Soil", f"{self._fmt_num(reading.soil_moisture_percent, 0)}%"),
                ("Lux", self._fmt_num(reading.light_lux, 1)),
                ("Status", reading.soil_status or "-"),
                ("Score", "-" if score is None else f"{score:.0f}"),
                ("NDVI", "-" if ndvi is None else f"{ndvi:.2f}"),
                ("Area", self._latest_area(snapshot)),
            ]
        else:
            cards = [
                ("PM2.5", f"{reading.pm2_5:.1f}"),
                ("PM10", f"{reading.pm10:.1f}"),
                ("PM1.0", f"{reading.pm1_0:.1f}"),
                ("Score", "-" if score is None else f"{score:.0f}"),
                ("NDVI", "-" if ndvi is None else f"{ndvi:.2f}"),
                ("Area", self._latest_area(snapshot)),
            ]
        cols = 2 if self._portrait else 3
        card_w = (self.WIDTH - 24 - (cols - 1) * 10) // cols
        card_h = 62
        row_gap = 12 if self._portrait else 16
        for idx, (label, value) in enumerate(cards):
            x = 12 + (idx % cols) * (card_w + 10)
            y = 45 + (idx // cols) * (card_h + row_gap)
            self._card(draw, x, y, card_w, card_h, label, str(value)[:12])
        status = self._latest_status(snapshot)
        draw.text((14, self.HEIGHT - 24), status[:34], fill="#CBD5E1", font=self._font_small)

    def _draw_pairing(self, draw: Any) -> None:
        """Full-screen pairing page shown before a phone pairs."""
        self._header(draw, "Pairing")
        if self._pairing_mgr is None:
            return
        code, remaining = self._pairing_mgr.get_code_for_display()
        mins, secs = divmod(remaining, 60)

        # Big code box
        box_x1, box_y1, box_x2, box_y2 = 18, 44, self.WIDTH - 18, 100
        draw.rounded_rectangle((box_x1, box_y1, box_x2, box_y2), radius=8,
                                outline="#10B981", fill="#111827")
        draw.text((box_x1 + 14, box_y1 + 10), "Kode Pairing:", fill="#94A3B8", font=self._font_small)
        draw.text((box_x1 + 14, box_y1 + 28), code or "------", fill="#10B981", font=self._font_big)

        # Instructions
        draw.text((14, 112), "Buka PranaTaru > Kompas", fill="#CBD5E1", font=self._font_small)
        draw.text((14, 128), "Tab IoT > Hubungkan", fill="#CBD5E1", font=self._font_small)

        # IP address
        ip_str = f"IP: {self._web_ip}:{self._web_port}" if self._web_ip else ""
        draw.text((14, 148), ip_str[:40], fill="#94A3B8", font=self._font_small)

        # Countdown timer
        timer_color = "#10B981" if remaining > 60 else "#F59E0B" if remaining > 0 else "#EF4444"
        draw.text((14, self.HEIGHT - 24), f"Expires: {mins}:{secs:02d}", fill=timer_color,
                  font=self._font_small)

    def _draw_iot_sync(self, draw: Any, snapshot: RuntimeState) -> None:
        """IoT Sync page — GPS + env data received from paired phone."""
        peer = self._pairing_mgr.peer_label if self._pairing_mgr else "HP"
        self._header(draw, "IoT Sync", snapshot)
        mob = snapshot.mobile_env
        score = self._latest_score(snapshot)
        score_color = self._score_color(score)
        gps_ok = mob.lat is not None and mob.lon is not None

        if not self._portrait:
            draw.text((14, 38), f"HP: {peer or 'PranaTaru HP'}"[:28], fill="#10B981", font=self._font)
            draw.text((210, 38), "LIVE" if gps_ok else "WAIT GPS", fill="#10B981" if gps_ok else "#F59E0B", font=self._font_small)

            latlon = "Menunggu GPS HP"
            if gps_ok:
                latlon = f"{mob.lat:.5f}, {mob.lon:.5f}"
            self._card(draw, 12, 62, 142, 54, "Koordinat HP", latlon, "#E2E8F0")
            self._card(draw, 166, 62, 68, 54, "Akurasi", "-" if mob.accuracy is None else f"{mob.accuracy:.0f}m")
            self._card(draw, 242, 62, 66, 54, "Score", "-" if score is None else f"{score:.0f}", score_color, self._latest_status(snapshot))

            self._card(draw, 12, 128, 68, 54, "NDVI", self._fmt_num(self._latest_ndvi(snapshot), 2))
            self._card(draw, 88, 128, 68, 54, "Suhu", self._fmt_num(mob.lst, 1), "#E2E8F0", "C")
            self._card(draw, 164, 128, 68, 54, "NO2", self._fmt_num(mob.no2, 1))
            self._card(draw, 240, 128, 68, 54, "PM GEE", self._fmt_num(mob.pm25_gee, 1), "#E2E8F0", "ug/m3")

            draw.text((14, 196), f"Area: {self._latest_area(snapshot)}"[:44], fill="#CBD5E1", font=self._font_small)
            updated = mob.updated_at[11:19] if mob.updated_at else "-"
            draw.text((230, 196), f"Upd {updated}", fill="#64748B", font=self._font_small)
            return

        y = 36
        draw.text((14, y), f"HP: {peer or 'PranaTaru HP'}", fill="#10B981", font=self._font)
        y += 22
        if gps_ok:
            draw.text((14, y), f"Lat {mob.lat:.5f}", fill="#CBD5E1", font=self._font)
            y += 18
            draw.text((14, y), f"Lon {mob.lon:.5f}", fill="#CBD5E1", font=self._font)
            y += 18
            if mob.accuracy is not None:
                draw.text((14, y), f"Akurasi {mob.accuracy:.0f}m", fill="#64748B", font=self._font_small)
                y += 16
        else:
            draw.text((14, y), "Menunggu GPS HP...", fill="#F59E0B", font=self._font)
            y += 28
        score_text = "-" if score is None else f"{score:.0f}"
        draw.text((14, y), f"Score {score_text}  {self._latest_status(snapshot)}"[:30], fill=score_color, font=self._font_small)
        y += 16
        draw.text((14, y), f"NDVI {self._fmt_num(self._latest_ndvi(snapshot), 2)}  LST {self._fmt_num(mob.lst, 1)}C", fill="#CBD5E1", font=self._font_small)
        if mob.updated_at:
            draw.text((14, self.HEIGHT - 20), f"Upd: {mob.updated_at[11:19]}", fill="#475569", font=self._font_small)

    def _metric(self, draw: Any, x: int, y: int, label: str, value: str, width: int = 88, height: int = 44) -> None:
        draw.rounded_rectangle((x, y, x + width, y + height), radius=6, outline="#1E293B", fill="#111827")
        draw.text((x + 8, y + 7), label, fill="#94A3B8", font=self._font_small)
        draw.text((x + 8, y + 25), value, fill="#E2E8F0", font=self._font)


def html_page() -> bytes:
    return b"""<!doctype html>
<html lang="id">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>PranaTaru GPS</title>
  <style>
    body{margin:0;font-family:system-ui,-apple-system,Segoe UI,sans-serif;background:#0b1121;color:#e2e8f0}
    main{max-width:520px;margin:0 auto;padding:22px}
    h1{font-size:24px;margin:0 0 8px;color:#10b981}
    p{color:#94a3b8;line-height:1.45}
    label{display:block;font-size:12px;color:#94a3b8;margin:14px 0 6px}
    input{width:100%;box-sizing:border-box;border:1px solid #334155;background:#111827;color:#e2e8f0;border-radius:8px;padding:12px;font-size:16px}
    button{width:100%;border:0;border-radius:8px;padding:13px 14px;margin-top:14px;font-size:16px;font-weight:700;background:#10b981;color:#06281d}
    button.secondary{background:#1e293b;color:#cbd5e1}
    pre{white-space:pre-wrap;background:#111827;border:1px solid #1e293b;border-radius:8px;padding:12px;min-height:72px}
  </style>
</head>
<body>
  <main>
    <h1>PranaTaru GPS</h1>
    <p>Kirim lokasi HP ke Raspberry Pi untuk dipakai oleh gateway sensor.</p>
    <label>Label lokasi / jalan / kecamatan</label>
    <input id="label" placeholder="Contoh: Jl. Sunset Road, Kuta" autocomplete="street-address">
    <label>Latitude</label>
    <input id="lat" inputmode="decimal" placeholder="-8.6705">
    <label>Longitude</label>
    <input id="lon" inputmode="decimal" placeholder="115.2126">
    <button onclick="useGps()">Ambil GPS HP & Kirim</button>
    <button class="secondary" onclick="sendManual()">Kirim Manual</button>
    <pre id="out">Menunggu lokasi...</pre>
  </main>
  <script>
    const out = document.getElementById('out');
    function show(msg){ out.textContent = msg; }
    async function send(payload){
      const res = await fetch('/api/location', {
        method:'POST',
        headers:{'Content-Type':'application/json'},
        body:JSON.stringify(payload)
      });
      const json = await res.json();
      show(JSON.stringify(json, null, 2));
    }
    function payload(lat, lon, accuracy){
      return { lat, lon, accuracy, label: document.getElementById('label').value };
    }
    function useGps(){
      if(!navigator.geolocation){
        show('Browser tidak mendukung geolocation. Isi manual lat/lon.');
        return;
      }
      show('Meminta izin GPS...');
      navigator.geolocation.getCurrentPosition(
        pos => {
          const lat = pos.coords.latitude;
          const lon = pos.coords.longitude;
          document.getElementById('lat').value = lat.toFixed(6);
          document.getElementById('lon').value = lon.toFixed(6);
          send(payload(lat, lon, pos.coords.accuracy));
        },
        err => show('GPS gagal: ' + err.message + '\\nIsi manual jika browser memblokir GPS di HTTP lokal.'),
        {enableHighAccuracy:true, timeout:15000, maximumAge:5000}
      );
    }
    function sendManual(){
      const lat = Number(document.getElementById('lat').value);
      const lon = Number(document.getElementById('lon').value);
      if(!Number.isFinite(lat) || !Number.isFinite(lon)){
        show('Latitude/longitude tidak valid.');
        return;
      }
      send(payload(lat, lon, null));
    }
  </script>
</body>
</html>
"""


def make_handler(
    state: SharedState, pairing_mgr: PairingManager,
) -> type[BaseHTTPRequestHandler]:
    class GatewayHandler(BaseHTTPRequestHandler):
        server_version = "PranaTaruGateway/2.0"

        def log_message(self, fmt: str, *args: Any) -> None:
            print(f"[web] {self.address_string()} - {fmt % args}", file=sys.stderr)

        def _cors(self) -> None:
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, DELETE, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Session-Id")

        def _send_json(self, status: int, payload: dict[str, Any]) -> None:
            body = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self._cors()
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _read_json(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0"))
            return json.loads(self.rfile.read(length).decode("utf-8"))

        def do_OPTIONS(self) -> None:
            self.send_response(204)
            self._cors()
            self.send_header("Content-Length", "0")
            self.end_headers()

        def do_GET(self) -> None:
            if self.path in ("/", "/index.html"):
                body = html_page()
                self.send_response(200)
                self._cors()
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if self.path == "/api/state":
                self._send_json(200, {"success": True, "data": asdict(state.snapshot())})
                return
            if self.path == "/api/pair/status":
                self._send_json(200, {"success": True, "data": pairing_mgr.get_status()})
                return
            if self.path == "/api/sensor":
                # Local sensor read (no auth required for local network debug)
                snap = state.snapshot()
                r = snap.reading
                if r is None:
                    self._send_json(200, {"success": True, "data": None})
                    return
                data = {
                    "pm1_0": r.pm1_0, "pm2_5": r.pm2_5, "pm10": r.pm10,
                    "status": air_status(r.pm2_5)[0],
                    "sensor_source": r.sensor_source,
                    "backend_pm_enabled": r.backend_pm_enabled,
                    "soil_raw": r.soil_raw,
                    "soil_moisture_percent": r.soil_moisture_percent,
                    "soil_status": r.soil_status,
                    "light_lux": r.light_lux,
                    "light_status": r.light_status,
                    "temperature_c": r.temperature_c,
                    "humidity_percent": r.humidity_percent,
                    "pressure_hpa": r.pressure_hpa,
                    "recorded_at": r.recorded_at,
                }
                self._send_json(200, {"success": True, "data": data})
                return
            self.send_error(404)

        def do_POST(self) -> None:
            try:
                body = self._read_json()
            except (json.JSONDecodeError, ValueError) as exc:
                self._send_json(400, {"success": False, "error": {"message": str(exc)}})
                return

            # Legacy GPS endpoint (kept for backward compat)
            if self.path == "/api/location":
                try:
                    lat = float(body["lat"])
                    lon = float(body["lon"])
                    acc = body.get("accuracy")
                    if acc is not None:
                        acc = float(acc)
                    lbl = body.get("label")
                    if lbl is not None:
                        lbl = str(lbl)
                    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                        raise ValueError("Koordinat di luar rentang valid")
                except (KeyError, ValueError) as exc:
                    self._send_json(400, {"success": False, "error": {"message": str(exc)}})
                    return
                state.update_location(lat, lon, acc, lbl)
                self._send_json(200, {"success": True, "data": asdict(state.snapshot().location)})
                return

            self.send_error(404)

        def do_DELETE(self) -> None:
            self.send_error(404)

    return GatewayHandler


def start_location_server(
    state: SharedState, pairing_mgr: PairingManager, host: str, port: int,
) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer((host, port), make_handler(state, pairing_mgr))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server



def local_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("8.8.8.8", 80))
            return sock.getsockname()[0]
    except OSError:
        try:
            return socket.gethostbyname(socket.gethostname())
        except OSError:
            return "127.0.0.1"


def build_payload(reading: PmsReading, location: LocationState) -> dict[str, Any] | None:
    if not reading.backend_pm_enabled:
        return None
    if location.lat is None or location.lon is None:
        return None
    return {
        "pm25": reading.pm2_5,
        "pm1": reading.pm1_0,
        "pm10": reading.pm10,
        "pm1_cf1": reading.pm1_0_cf1,
        "pm25_cf1": reading.pm2_5_cf1,
        "pm10_cf1": reading.pm10_cf1,
        "particles_03um": reading.particles_03um,
        "particles_05um": reading.particles_05um,
        "particles_10um": reading.particles_10um,
        "particles_25um": reading.particles_25um,
        "particles_50um": reading.particles_50um,
        "particles_100um": reading.particles_100um,
        "lat": location.lat,
        "lon": location.lon,
        "recorded_at": reading.recorded_at,
        "gateway_version": GATEWAY_VERSION,
        "sensor_source": reading.sensor_source,
        "quality_flag": reading.quality_flag,
    }


def apply_backend_detail(state: SharedState, detail: dict[str, Any] | None) -> None:
    if not detail:
        return
    latest_score = detail.get("latest_score") or {}
    state.update_backend(
        score=latest_score.get("green_priority_score"),
        status=latest_score.get("status"),
        pm25_avg=latest_score.get("pm25_avg"),
        ndvi=latest_score.get("ndvi_value"),
        area_type=detail.get("area_type"),
    )


def sender_loop(
    state: SharedState,
    client: BackendClient,
    store: GatewayStore,
    stop: threading.Event,
) -> None:
    log = logging.getLogger("gateway.sender")
    while not stop.is_set():
        state.set_buffered_count(store.count_pending())
        batch = store.pending_batch(limit=5)
        for row_id, payload in batch:
            try:
                reading, detail = client.post_and_poll_score(payload)
                store.mark_sent(row_id)
                state.update_backend(
                    online=True,
                    last_sent_at=now_iso()[11:19],
                    last_error="",
                    location_id=reading.get("location_id"),
                )
                apply_backend_detail(state, detail)
            except (urllib.error.URLError, TimeoutError, RuntimeError, OSError, ValueError) as exc:
                store.mark_failed(row_id, str(exc))
                log.warning("backend send failed row_id=%s error=%s", row_id, exc)
                state.update_backend(online=False, last_error=str(exc)[:80])
                break
        state.set_buffered_count(store.count_pending())
        stop.wait(3)


def heartbeat_loop(
    state: SharedState,
    client: BackendClient,
    store: GatewayStore,
    started_at: float,
    stop: threading.Event,
    interval_seconds: float,
) -> None:
    log = logging.getLogger("gateway.heartbeat")
    while not stop.wait(max(10.0, interval_seconds)):
        snapshot = state.snapshot()
        payload = {
            "gateway_version": GATEWAY_VERSION,
            "sensor_status": "ok" if snapshot.reading else "unknown",
            "backend_status": "ok" if snapshot.backend.online else "offline",
            "buffer_count": store.count_pending(),
            "uptime_seconds": int(time.monotonic() - started_at),
            "local_ip": local_ip(),
            "label": snapshot.location.label or DEFAULT_DEMO_LABEL,
            "reported_at": now_iso(),
            "metadata": {
                "lcd": "enabled",
                "mode": "sensor-only",
                "sensor_source": snapshot.reading.sensor_source if snapshot.reading else "unknown",
                "quality_flag": snapshot.reading.quality_flag if snapshot.reading else "pilot",
            },
        }
        try:
            client.post_heartbeat(payload)
            log.info("heartbeat sent buffer_count=%s", payload["buffer_count"])
        except (urllib.error.URLError, TimeoutError, RuntimeError, OSError, ValueError) as exc:
            store.add_event("warning", "heartbeat_failed", str(exc), {"buffer_count": payload["buffer_count"]})
            log.warning("heartbeat failed error=%s", exc)


def system_shutdown_ready(dry_run: bool = False) -> bool:
    """Verify the exact NOPASSWD rule before acknowledging the web request."""
    if dry_run:
        return True
    command = ["/usr/bin/sudo", "-n", "-l", "/usr/sbin/shutdown", "-h", "now"]
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=5, check=False)
    except (OSError, subprocess.SubprocessError):
        return False
    return result.returncode == 0


def execute_system_shutdown(dry_run: bool = False) -> bool:
    """Request an OS-managed shutdown without invoking a shell."""
    log = logging.getLogger("gateway.shutdown")
    if dry_run:
        log.warning("shutdown dry-run accepted; OS poweroff skipped")
        return True

    command = ["/usr/bin/sudo", "-n", "/usr/sbin/shutdown", "-h", "now"]
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=10, check=False)
    except (OSError, subprocess.SubprocessError) as exc:
        log.error("failed to start shutdown command: %s", exc)
        return False
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "unknown error").strip()
        log.error("shutdown command rejected exit=%s detail=%s", result.returncode, detail)
        return False
    log.warning("OS shutdown command accepted")
    return True


def notify_shutdown_buzzer(
    sensor: PmsSensor | None,
    log: logging.Logger,
    sent_flag: threading.Event | None = None,
    wait_seconds: float = 0.45,
) -> bool:
    """Send CMD:SHUTDOWN once to Arduino so the buzzer beeps once before poweroff."""
    if sensor is None:
        return False
    if sent_flag is not None:
        if sent_flag.is_set():
            return False
        sent_flag.set()
    try:
        sent = sensor.send_command("CMD:SHUTDOWN")
    except Exception as exc:
        log.warning("[buzzer] failed to send CMD:SHUTDOWN: %s", exc)
        return False
    if sent:
        log.info("[buzzer] sent CMD:SHUTDOWN to sensor")
        if wait_seconds > 0:
            time.sleep(wait_seconds)
    return sent


def iot_relay_loop(
    state: SharedState,
    pairing_mgr: PairingManager,
    client: BackendClient,
    realtime: IotRealtimeClient | None,
    shutdown_requests: "queue.Queue[str]",
    stop: threading.Event,
    shutdown_dry_run: bool = False,
    sensor: PmsSensor | None = None,
    shutdown_beep_sent: threading.Event | None = None,
) -> None:
    """
    Relay loop: Pi ↔ Server ↔ HP.
    - Registers Pi with server to get pairing code (updates PairingManager display code).
    - Pushes latest PM sensor data through WS when available, REST as fallback.
    - Polls GPS + env data through REST only when WS is unavailable.
    """
    log = logging.getLogger("gateway.iot")
    register_interval = 60  # re-register every 60s to refresh code TTL
    last_register = 0.0
    last_logged_code = ""
    last_sensor_recorded_at = ""
    last_mobile_poll = 0.0
    last_shutdown_poll = 0.0

    while not stop.is_set():
        snap = state.snapshot()
        now = time.monotonic()
        code, remaining = pairing_mgr.get_code_for_display()
        should_register = (
            last_register == 0
            or now - last_register >= register_interval
            or (not pairing_mgr.is_paired and (not code or remaining <= 10))
        )

        # Remote shutdown is delivered immediately over Socket.IO and also
        # polled so a brief realtime outage cannot strand the command.
        command_id = ""
        try:
            command_id = shutdown_requests.get_nowait()
        except queue.Empty:
            pass
        if not command_id and now - last_shutdown_poll >= 2:
            try:
                command = client.iot_get_shutdown_command()
                command_id = str((command or {}).get("command_id") or "").strip()
            except Exception as exc:
                log.debug("iot shutdown poll failed: %s", exc)
            last_shutdown_poll = now

        if command_id:
            try:
                if not system_shutdown_ready(shutdown_dry_run):
                    raise RuntimeError("sudo shutdown permission is not installed")
                if not client.iot_ack_shutdown(command_id):
                    raise RuntimeError("backend did not accept shutdown ACK")
                log.warning("remote shutdown accepted command_id=%s", command_id)
                notify_shutdown_buzzer(sensor, log, shutdown_beep_sent)
                # Give the waiting phone request time to receive its success
                # response and clear the pairing before systemd stops networking.
                time.sleep(1.5)
                if execute_system_shutdown(shutdown_dry_run):
                    return
                log.error("OS shutdown was not started; gateway will keep running")
            except Exception as exc:
                log.error("remote shutdown failed command_id=%s error=%s", command_id, exc)

        # 1. Push latest PM sensor to server (for HP to read)
        if snap.reading and snap.reading.recorded_at != last_sensor_recorded_at:
            try:
                if not (realtime and realtime.emit_sensor(snap.reading)):
                    client.iot_push_sensor(snap.reading)
                last_sensor_recorded_at = snap.reading.recorded_at
            except Exception as exc:
                log.debug("iot push_sensor failed: %s", exc)

        # 2. Poll GPS + env data only as REST fallback when WS is unavailable.
        if (not realtime or not realtime.connected) and now - last_mobile_poll >= 5:
            try:
                mobile = client.iot_get_mobile_env()
                if mobile and isinstance(mobile, dict) and mobile.get("lat") is not None:
                    state.update_location(
                        float(mobile["lat"]), float(mobile["lon"]),
                        mobile.get("accuracy"), None,
                    )
                    state.update_mobile_env(**{
                        k: mobile.get(k) for k in (
                            "lat", "lon", "accuracy", "heading",
                            "ndvi", "lst", "no2", "pm25_gee",
                            "score", "status", "area_type",
                        )
                    })
                last_mobile_poll = now
            except Exception as exc:
                log.debug("iot get_mobile_env failed: %s", exc)

        # 3. Re-register periodically to get fresh code + sync pairing state
        try:
            if should_register:
                result = client.iot_register()
                if result and ("code" in result or result.get("paired")):
                    new_code = result.get("code", "")
                    expires_in = result.get("expires_in", 0)
                    paired = bool(result.get("paired"))
                    peer_label = str(result.get("peer_label") or "")
                    pairing_mgr.update_from_server(
                        code=new_code,
                        expires_in=expires_in,
                        paired=paired,
                        peer_label=peer_label,
                    )

                    if new_code and new_code != last_logged_code:
                        print(f"\n{'='*48}", flush=True)
                        print(f"  KODE PAIRING : {new_code}", flush=True)
                        print(f"  Expires in   : {expires_in // 60}:{expires_in % 60:02d}", flush=True)
                        print(f"{'='*48}\n", flush=True)
                        log.info("pairing code refreshed code=%s expires_in=%ss", new_code, expires_in)
                        last_logged_code = new_code
                    elif paired:
                        log.info("iot already paired peer=%s", peer_label or "HP")
                else:
                    log.warning("iot register response missing code: %s", result)

                last_register = now
        except Exception as exc:
            last_register = now
            log.warning("iot register failed error=%s", exc)

        stop.wait(1.0)


def create_display(
    no_lcd: bool, rotate: int, page_seconds: float,
    pairing_mgr: PairingManager | None = None,
    web_ip: str = "", web_port: int = 8765,
) -> Display:
    if no_lcd:
        return ConsoleDisplay()
    try:
        return LcdDisplay(rotate=rotate, page_seconds=page_seconds,
                          pairing_mgr=pairing_mgr, web_ip=web_ip, web_port=web_port)
    except RuntimeError as exc:
        print(f"[lcd] {exc}. Fallback ke console display.", file=sys.stderr)
        return ConsoleDisplay()


def read_float_env(name: str, default: float | None = None) -> float | None:
    value = os.getenv(name)
    if value is None or value.strip() == "":
        return default
    try:
        return float(value)
    except ValueError:
        return default


def read_int_env(name: str, default: int = 0) -> int:
    value = os.getenv(name)
    if value is None or value.strip() == "":
        return default
    try:
        return int(value)
    except ValueError:
        return default


def _optional_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    return float(value)


def _optional_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    return int(value)


def _optional_str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _fmt_optional(value: float | int | None, digits: int = 1) -> str:
    if value is None:
        return "-"
    try:
        return f"{float(value):.{digits}f}"
    except (TypeError, ValueError):
        return "-"


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="PranaTaru Raspberry Pi hardware gateway")
    parser.add_argument("--config", default=os.getenv("PRANATARU_HW_CONFIG"), help="Path file env config")
    parser.add_argument("--mock", action="store_true", default=os.getenv("PRANATARU_HW_MOCK") == "1")
    parser.add_argument("--no-lcd", action="store_true", default=os.getenv("PRANATARU_HW_NO_LCD") == "1")
    parser.add_argument("--disable-gps-web", action="store_true", default=os.getenv("PRANATARU_DISABLE_GPS_WEB", "1") != "0")
    parser.add_argument(
        "--sensor-mode",
        choices=("pms7003", "arduino", "hybrid", "mock"),
        default=os.getenv("PRANATARU_SENSOR_MODE", "pms7003"),
    )
    parser.add_argument("--serial-port", default=os.getenv("PRANATARU_SERIAL_PORT", "/dev/ttyAMA0"))
    parser.add_argument("--serial-baudrate", type=int, default=read_int_env("PRANATARU_SERIAL_BAUDRATE", 9600))
    parser.add_argument("--pms-port", default=os.getenv("PRANATARU_PMS_PORT", "auto"))
    parser.add_argument("--pms-baudrate", type=int, default=read_int_env("PRANATARU_PMS_BAUDRATE", 9600))
    parser.add_argument("--arduino-backend-pm25", type=float, default=read_float_env("PRANATARU_ARDUINO_BACKEND_PM25"))
    parser.add_argument("--api-base", default=os.getenv("PRANATARU_API_BASE", "http://localhost:3000/api/v1"))
    parser.add_argument("--api-key", default=os.getenv("PRANATARU_API_KEY", "pranataru-denpasar"))
    parser.add_argument("--interval", type=float, default=read_float_env("PRANATARU_SEND_INTERVAL", 30.0))
    parser.add_argument("--read-interval", type=float, default=read_float_env("PRANATARU_READ_INTERVAL", 1.0))
    parser.add_argument("--web-host", default=os.getenv("PRANATARU_WEB_HOST", "0.0.0.0"))
    parser.add_argument("--web-port", type=int, default=read_int_env("PRANATARU_WEB_PORT", 8765))
    parser.add_argument("--csv-path", default=os.getenv("PRANATARU_CSV_PATH", str(DEFAULT_CSV)))
    parser.add_argument("--db-path", default=os.getenv("PRANATARU_DB_PATH", str(DEFAULT_DB)))
    parser.add_argument("--log-path", default=os.getenv("PRANATARU_LOG_PATH", str(DEFAULT_LOG)))
    parser.add_argument("--location-label", default=os.getenv("PRANATARU_LOCATION_LABEL", DEFAULT_DEMO_LABEL))
    parser.add_argument("--lat", type=float, default=read_float_env("PRANATARU_LAT"))
    parser.add_argument("--lon", type=float, default=read_float_env("PRANATARU_LON"))
    parser.add_argument("--lcd-rotate", type=int, default=read_int_env("PRANATARU_LCD_ROTATE", 0))
    parser.add_argument("--lcd-page-seconds", type=float, default=read_float_env("PRANATARU_LCD_PAGE_SECONDS", 5.0))
    parser.add_argument("--heartbeat-interval", type=float, default=read_float_env("PRANATARU_HEARTBEAT_INTERVAL", 60.0))
    parser.add_argument("--wifi-ssid", default=os.getenv("PRANATARU_WIFI_SSID", ""))
    parser.add_argument("--wifi-password", default=os.getenv("PRANATARU_WIFI_PASSWORD", ""))
    parser.add_argument(
        "--shutdown-dry-run",
        action="store_true",
        default=os.getenv("PRANATARU_SHUTDOWN_DRY_RUN") == "1",
        help="ACK remote shutdown without powering off the OS (testing only)",
    )
    return parser.parse_args(argv)

def connect_to_wifi(ssid: str, password: str) -> None:
    """Attempts to connect to Wi-Fi using nmcli.

    Steps:
    1. Check nmcli is available.
    2. Bring up the wifi interface if it is down (handles Pi where wlan0 starts down).
    3. Rescan so NetworkManager knows about hidden/nearby networks.
    4. Connect — if a saved profile exists just activate it; otherwise create a new one.
    """
    log = logging.getLogger("gateway.wifi")
    if not ssid:
        return
    log.info("Mencoba connect ke Wi-Fi SSID='%s'", ssid)
    try:
        import subprocess

        # 0. Make sure nmcli is present.
        subprocess.run(
            ["nmcli", "--version"],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )

        # 1. Find the first available wifi interface.
        iface_result = subprocess.run(
            ["nmcli", "-t", "-f", "DEVICE,TYPE", "device"],
            capture_output=True,
            text=True,
        )
        wifi_iface = ""
        for dev_line in iface_result.stdout.splitlines():
            parts = dev_line.split(":")
            if len(parts) >= 2 and parts[1].strip() == "wifi":
                wifi_iface = parts[0].strip()
                break

        if not wifi_iface:
            log.warning("Tidak ada interface Wi-Fi ditemukan oleh NetworkManager. Lewati auto-connect.")
            return

        log.info("Interface Wi-Fi: %s", wifi_iface)

        # 2. Bring the interface up (no-op if already up, safe to call always).
        subprocess.run(
            ["nmcli", "device", "set", wifi_iface, "managed", "yes"],
            capture_output=True,
        )
        subprocess.run(
            ["nmcli", "device", "connect", wifi_iface],
            capture_output=True,
        )

        # 3. Rescan so NetworkManager discovers nearby SSIDs.
        log.info("Rescan Wi-Fi networks...")
        subprocess.run(
            ["nmcli", "device", "wifi", "rescan", "ifname", wifi_iface],
            capture_output=True,
        )
        # Give the scan a moment to complete.
        time.sleep(3)

        # 4. Connect: prefer activating an existing saved profile to avoid
        #    creating duplicate connection entries.
        saved_result = subprocess.run(
            ["nmcli", "-t", "-f", "NAME,TYPE", "connection", "show"],
            capture_output=True,
            text=True,
        )
        profile_exists = any(
            line.split(":")[0].strip() == ssid
            for line in saved_result.stdout.splitlines()
            if ":wifi" in line
        )

        if profile_exists:
            log.info("Profil tersimpan ditemukan untuk SSID '%s'; mengaktifkan.", ssid)
            cmd = ["nmcli", "connection", "up", ssid, "ifname", wifi_iface]
        else:
            log.info("Tidak ada profil tersimpan; membuat koneksi baru ke SSID '%s'.", ssid)
            cmd = ["nmcli", "device", "wifi", "connect", ssid, "ifname", wifi_iface]
            if password:
                cmd.extend(["password", password])

        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode == 0:
            log.info("Berhasil connect ke Wi-Fi: %s", ssid)
        else:
            err_msg = result.stderr.strip() or result.stdout.strip()
            log.error("Gagal connect ke Wi-Fi '%s': %s", ssid, err_msg)

    except FileNotFoundError:
        log.warning(
            "nmcli tidak ditemukan. Auto-connect Wi-Fi hanya support OS dengan "
            "NetworkManager (Raspberry Pi OS Bookworm+)."
        )
    except Exception as exc:
        log.error("Error saat mencoba connect Wi-Fi: %s", exc)


def resolve_serial_port(sensor_mode: str, configured_port: str) -> str:
    if configured_port and configured_port.lower() != "auto":
        return configured_port

    candidates = (
        ["/dev/ttyACM0", "/dev/ttyUSB0", "/dev/ttyACM1", "/dev/ttyUSB1"]
        if sensor_mode == "arduino"
        else ["/dev/serial0", "/dev/ttyAMA0", "/dev/ttyS0"]
    )
    for path in candidates:
        if Path(path).exists():
            return path

    raise FileNotFoundError(
        "Serial port auto tidak menemukan device. "
        f"Coba cek: ls {' '.join(candidates)}"
    )


def wait_for_serial_port(sensor_mode: str, configured_port: str, log: logging.Logger) -> str:
    while True:
        try:
            return resolve_serial_port(sensor_mode, configured_port)
        except FileNotFoundError as exc:
            log.warning("[serial] %s. Menunggu device serial...", exc)
            time.sleep(5)


def main(argv: list[str] | None = None) -> int:
    pre_args = argparse.ArgumentParser(add_help=False)
    pre_args.add_argument("--config", default=os.getenv("PRANATARU_HW_CONFIG"))
    known, _ = pre_args.parse_known_args(argv)
    load_env_file(known.config)
    args = parse_args(sys.argv[1:] if argv is None else argv)
    setup_logging(Path(args.log_path))
    log = logging.getLogger("gateway")

    if args.wifi_ssid:
        connect_to_wifi(args.wifi_ssid, args.wifi_password)

    state = SharedState(initial_label=args.location_label)
    pairing_mgr = PairingManager()

    if args.disable_gps_web and (args.lat is None or args.lon is None):
        args.lat = DEFAULT_DEMO_LAT
        args.lon = DEFAULT_DEMO_LON
        if not args.location_label:
            args.location_label = DEFAULT_DEMO_LABEL
        log.info(
            "[gateway] PRANATARU_LAT/LON kosong; memakai titik demo default "
            f"{args.lat}, {args.lon} supaya backend bisa menerima reading."
        )

    if args.lat is not None and args.lon is not None:
        state.update_location(args.lat, args.lon, None, args.location_label)

    server: ThreadingHTTPServer | None = None
    web_ip = local_ip() if args.web_host == "0.0.0.0" else args.web_host
    web_url = f"http://{web_ip}:{args.web_port}"
    state.set_web_url(web_url)
    # Always start the pairing web server regardless of disable_gps_web
    server = start_location_server(state, pairing_mgr, args.web_host, args.web_port)
    log.info("[web] Pairing server: %s", web_url)
    if args.disable_gps_web:
        log.info("[web] GPS web lokal dimatikan; pairing tetap aktif untuk HP.")

    # Note: Pairing code is now printed by iot_relay_loop as soon as it fetches from the server.

    sensor_mode = "mock" if args.mock else args.sensor_mode
    if sensor_mode == "hybrid":
        arduino_port = wait_for_serial_port("arduino", args.serial_port, log)
        pms_port = wait_for_serial_port("pms7003", args.pms_port, log)
        args.serial_port = f"arduino={arduino_port},pms={pms_port}"
        log.info(
            "[serial] hybrid mode: arduino=%s@%s + pms=%s@%s",
            arduino_port, args.serial_baudrate, pms_port, args.pms_baudrate,
        )
        sensor: PmsSensor = HybridPmsArduinoSensor(
            pms_sensor=SerialPmsSensor(pms_port, baudrate=args.pms_baudrate),
            arduino_sensor=SerialArduinoSensor(
                arduino_port,
                baudrate=args.serial_baudrate,
                backend_pm25=args.arduino_backend_pm25,
            ),
        )
    elif sensor_mode != "mock":
        args.serial_port = wait_for_serial_port(sensor_mode, args.serial_port, log)
        log.info("[serial] using port %s for mode=%s", args.serial_port, sensor_mode)
        if sensor_mode == "arduino":
            sensor = SerialArduinoSensor(
                args.serial_port,
                baudrate=args.serial_baudrate,
                backend_pm25=args.arduino_backend_pm25,
            )
        else:
            sensor = SerialPmsSensor(args.serial_port, baudrate=args.serial_baudrate)
    else:
        sensor = MockPmsSensor()
    display = create_display(
        no_lcd=args.no_lcd, rotate=args.lcd_rotate, page_seconds=args.lcd_page_seconds,
        pairing_mgr=pairing_mgr, web_ip=web_ip, web_port=args.web_port,
    )
    csv_logger = CsvLogger(Path(args.csv_path))
    store = GatewayStore(Path(args.db_path))
    client = BackendClient(args.api_base, args.api_key)

    stop = threading.Event()
    shutdown_beep_sent = threading.Event()
    shutdown_requests: queue.Queue[str] = queue.Queue()

    def handle_stop_signal(signum: int, _frame: Any) -> None:
        log.warning("[gateway] received signal=%s; stopping cleanly", signum)
        stop.set()

    signal.signal(signal.SIGTERM, handle_stop_signal)
    signal.signal(signal.SIGINT, handle_stop_signal)

    realtime: IotRealtimeClient | None = None
    try:
        realtime = IotRealtimeClient(
            args.api_base,
            args.api_key,
            state,
            pairing_mgr,
            shutdown_requests,
        )
        realtime.start(stop)
    except RuntimeError as exc:
        log.warning("[iot] %s", exc)

    started_at = time.monotonic()
    sender = threading.Thread(target=sender_loop, args=(state, client, store, stop), daemon=True)
    sender.start()
    heartbeat = threading.Thread(
        target=heartbeat_loop,
        args=(state, client, store, started_at, stop, args.heartbeat_interval),
        daemon=True,
    )
    heartbeat.start()
    iot_relay = threading.Thread(
        target=iot_relay_loop,
        args=(
            state,
            pairing_mgr,
            client,
            realtime,
            shutdown_requests,
            stop,
            args.shutdown_dry_run,
            sensor,
            shutdown_beep_sent,
        ),
        daemon=True,
    )
    iot_relay.start()

    next_send_at = 0.0

    log.info(
        f"[gateway] mode={sensor_mode} api={args.api_base} serial={args.serial_port}@{args.serial_baudrate} "
        f"send_interval={args.interval}s read_interval={args.read_interval}s "
        f"page_seconds={args.lcd_page_seconds}s"
    )
    try:
        while not stop.is_set():
            try:
                reading = sensor.read()
                state.update_reading(reading)
                snapshot = state.snapshot()
                payload = build_payload(reading, snapshot.location)
                now = time.monotonic()
                if payload and now >= next_send_at:
                    store.enqueue(payload)
                    next_send_at = now + max(5.0, args.interval)
                elif payload is None:
                    if not reading.backend_pm_enabled:
                        state.update_backend(online=False, last_error="PM backend off untuk mode Arduino")
                    else:
                        state.update_backend(online=False, last_error="Koordinat backend belum siap")
                else:
                    state.update_backend(last_error="")
                state.set_buffered_count(store.count_pending())
                store.record_sample(reading, payload)
                csv_logger.append(reading, state.snapshot())
                display.render(state.snapshot())
            except Exception as exc:  # keep hardware demo alive even when one subsystem stumbles
                state.update_backend(online=False, last_error=str(exc)[:80])
                store.add_event("error", "gateway_loop_error", str(exc))
                log.exception("gateway loop error")
                display.render(state.snapshot())
            stop.wait(max(0.5, args.read_interval))
    except KeyboardInterrupt:
        log.info("[gateway] stopping...")
    finally:
        stop.set()
        if server:
            server.shutdown()
            server.server_close()
        for worker in (sender, heartbeat, iot_relay):
            worker.join(timeout=3)
        notify_shutdown_buzzer(sensor, log, shutdown_beep_sent)
        try:
            sensor.close()
        except Exception as exc:
            log.warning("[sensor] close failed: %s", exc)
        if any(worker.is_alive() for worker in (sender, heartbeat, iot_relay)):
            log.warning("[gateway] worker still stopping; SQLite will be closed by OS")
        else:
            store.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
