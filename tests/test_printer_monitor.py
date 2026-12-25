import unittest
from printer_discovery import parse_packet
from printer_service import clean_report


class PrinterTests(unittest.TestCase):
    def test_discovery(self):
        packet = b"NOTIFY * HTTP/1.1\r\nNT: urn:bambulab-com:device:3dprinter:1\r\nUSN: uuid:ABC123\r\nDevName.bambu.com: Printer\r\n"
        self.assertEqual(parse_packet(packet, "10.10.0.71")["serial"], "ABC123")
        self.assertEqual(parse_packet(packet, "10.10.0.71")["name"], "Printer")
        self.assertIsNone(parse_packet(packet, "8.8.8.8"))
        self.assertIsNone(parse_packet(b"invalid", "10.10.0.71"))

    def test_invalid_telemetry(self):
        fields = {"mc_percent": float("nan"), "bed_temper": float("inf"),
                  "layer_num": 10**100, "nozzle_temper": 220.5,
                  "subtask_name": "a"*300}
        result = clean_report(fields, tuple(fields))
        self.assertEqual(result, {"nozzle_temper": 220.5, "subtask_name": "a"*200})


if __name__ == "__main__":
    unittest.main()


class FileTelemetryTests(unittest.TestCase):
    def test_file_fields(self):
        from printer_service import clean_report
        self.assertEqual(clean_report({"gcode_file": "plate_1.gcode", "subtask_name": "Plate 1", "task_id": "123"}, ("gcode_file", "subtask_name", "task_id")), {"gcode_file": "plate_1.gcode", "subtask_name": "Plate 1", "task_id": "123"})
        self.assertEqual(clean_report({"gcode_file": 123}, ("gcode_file",)), {})
