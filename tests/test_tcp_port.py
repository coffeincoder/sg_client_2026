import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import paths


class PortConfigCase(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.config = Path(folder) / "tcp_port.txt"
        self.enterContext(patch.object(paths, "tcp_port", str(self.config)))


class TestTcpPort(PortConfigCase):
    def test_missing_file(self):
        self.assertEqual(paths.get_tcp_port(), 1234)
        self.assertFalse(self.config.exists())

    def test_read_again_after_edit_and_accept_inclusive_limits(self):
        for value in (1, 4321, 65535):
            self.config.write_text(f"  {value}\r\n", encoding="utf-8")
            self.assertEqual(paths.get_tcp_port(), value)

    def test_invalid_port(self):
        for value in ("", " ", "0", "65536", "-1", "2.5", "abc", "12\n34", "1_234", "5" * 5000):
            with self.subTest(value=value[:20]):
                self.config.write_text(value, encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "tcp_port.txt"):
                    paths.get_tcp_port()

    def test_bad_encoding_is_not_a_missing_file(self):
        self.config.write_bytes(b"\xff")
        with self.assertRaisesRegex(ValueError, "tcp_port.txt"):
            paths.get_tcp_port()

    def test_read_failure_is_not_a_missing_file(self):
        self.config.mkdir()
        with self.assertRaisesRegex(ValueError, "tcp_port.txt"):
            paths.get_tcp_port()
