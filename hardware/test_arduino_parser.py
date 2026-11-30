import logging
import threading
import unittest
from unittest import mock
import sys
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parent))

from pranataru_gateway import (
    HybridPmsArduinoSensor,
    PmsReading,
    SerialArduinoSensor,
    build_iot_sensor_payload,
    notify_shutdown_buzzer,
    parse_arduino_json_line,
)


class ArduinoParserTest(unittest.TestCase):
    def test_parses_prefixed_json_line(self):
        payload = parse_arduino_json_line(
            'JSON:{"sensor_source":"arduino-soil-light","soil_raw":512,'
            '"soil_moisture_percent":47,"soil_status":"LEMBAP","light_lux":120.5}'
        )

        self.assertIsNotNone(payload)
        self.assertEqual(payload["soil_raw"], 512)
        self.assertEqual(payload["soil_status"], "LEMBAP")
        self.assertEqual(payload["light_lux"], 120.5)

    def test_ignores_human_debug_lines(self):
        self.assertIsNone(parse_arduino_json_line("Soil Raw    : 512"))
        self.assertIsNone(parse_arduino_json_line("--------------------------------------"))

    def test_maps_arduino_environment_payload_to_reading(self):
        sensor = object.__new__(SerialArduinoSensor)
        sensor._backend_pm25 = None

        reading = sensor._reading_from_payload({
            "sensor_source": "arduino-soil-light",
            "soil_raw": 512,
            "soil_moisture_percent": 47,
            "soil_status": "LEMBAP",
            "light_lux": 120.5,
            "light_status": "OK",
            "temperature_c": 28.75,
            "humidity_percent": 70.25,
            "pressure_hpa": 1008.5,
            "uptime_ms": 12345,
        })

        self.assertEqual(reading.soil_raw, 512)
        self.assertEqual(reading.soil_moisture_percent, 47)
        self.assertEqual(reading.light_lux, 120.5)
        self.assertEqual(reading.temperature_c, 28.75)
        self.assertEqual(reading.humidity_percent, 70.25)
        self.assertEqual(reading.pressure_hpa, 1008.5)
        self.assertEqual(reading.arduino_uptime_ms, 12345)

    def test_send_command_writes_newline_delimited_ascii(self):
        sensor = object.__new__(SerialArduinoSensor)
        sensor._serial = mock.Mock()
        sensor._write_lock = threading.Lock()

        sent = sensor.send_command("CMD:SHUTDOWN")

        self.assertTrue(sent)
        sensor._serial.write.assert_called_once_with(b"CMD:SHUTDOWN\n")
        sensor._serial.flush.assert_called_once_with()

    def test_notify_shutdown_buzzer_fires_only_once(self):
        sensor = mock.Mock()
        sensor.send_command.return_value = True
        flag = threading.Event()
        log = logging.getLogger("test.buzzer")

        first = notify_shutdown_buzzer(sensor, log, flag, wait_seconds=0.0)
        second = notify_shutdown_buzzer(sensor, log, flag, wait_seconds=0.0)

        self.assertTrue(first)
        self.assertFalse(second)
        sensor.send_command.assert_called_once_with("CMD:SHUTDOWN")

    def test_hybrid_sensor_merges_pms_and_arduino_into_iot_payload(self):
        pms_stub = mock.Mock()
        pms_stub.read.return_value = PmsReading(
            pm1_0=12.0,
            pm2_5=18.0,
            pm10=24.0,
            pm1_0_cf1=12.0,
            pm2_5_cf1=18.0,
            pm10_cf1=24.0,
            particles_03um=1500,
            particles_05um=400,
            particles_10um=90,
            particles_25um=15,
            particles_50um=3,
            particles_100um=1,
            raw_reserved=0,
            recorded_at="2026-11-28T00:00:00+00:00",
        )
        arduino_stub = mock.Mock()
        arduino_stub.read.return_value = PmsReading(
            pm1_0=0.0,
            pm2_5=0.0,
            pm10=0.0,
            pm1_0_cf1=0.0,
            pm2_5_cf1=0.0,
            pm10_cf1=0.0,
            particles_03um=0,
            particles_05um=0,
            particles_10um=0,
            particles_25um=0,
            particles_50um=0,
            particles_100um=0,
            raw_reserved=0,
            recorded_at="2026-11-28T00:00:00+00:00",
            backend_pm_enabled=False,
            soil_raw=512,
            soil_moisture_percent=47.0,
            soil_status="LEMBAP",
            light_lux=120.5,
            light_status="OK",
            temperature_c=29.1,
            humidity_percent=68.5,
            pressure_hpa=999.2,
        )
        arduino_stub.send_command.return_value = True

        hybrid = HybridPmsArduinoSensor(pms_stub, arduino_stub)
        merged = hybrid.read()
        payload = build_iot_sensor_payload(merged)

        self.assertTrue(merged.backend_pm_enabled)
        self.assertEqual(payload["pm1_0"], 12.0)
        self.assertEqual(payload["pm2_5"], 18.0)
        self.assertEqual(payload["pm10"], 24.0)
        self.assertEqual(payload["soil_moisture_percent"], 47.0)
        self.assertEqual(payload["light_lux"], 120.5)
        self.assertEqual(payload["temperature_c"], 29.1)
        self.assertTrue(hybrid.send_command("CMD:SHUTDOWN"))
        arduino_stub.send_command.assert_called_once_with("CMD:SHUTDOWN")


if __name__ == "__main__":
    unittest.main()
