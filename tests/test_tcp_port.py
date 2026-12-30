import json
import socket
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from PyQt5.QtTest import QSignalSpy

import paths
from src.network.OrangeWorkerTCP import OrangeWorkerTCP, create_socket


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


class TestCommandPort(PortConfigCase):
    def test_failed_connection_closes_socket(self):
        class RefusedSocket(socket.socket):
            def connect(self, address):
                raise ConnectionRefusedError()

        sock = self.enterContext(RefusedSocket())
        with patch("socket.socket", return_value=sock), self.assertRaises(ConnectionRefusedError):
            create_socket("127.0.0.1", 4321, 2)
        self.assertEqual(sock.fileno(), -1)

    def test_status_uses_configured_tcp_port(self):
        listener = self.enterContext(socket.socket())
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        listener.settimeout(2)
        host, port = listener.getsockname()
        self.config.write_text(str(port), encoding="utf-8")
        timeout = self.config.with_name("tcp_timeout.txt")
        timeout.write_text("2", encoding="utf-8")
        self.enterContext(patch.object(paths, "tcp_timeout", str(timeout)))

        def receive():
            with listener.accept()[0] as conn:
                conn.settimeout(2)
                data = b""
                while not data.endswith(b"}"):
                    chunk = conn.recv(1024)
                    if not chunk:
                        break
                    data += chunk
                conn.sendall(b"OK")
                return json.loads(data)

        worker = OrangeWorkerTCP("status", host, "")
        online = QSignalSpy(worker.online_check)
        with ThreadPoolExecutor(max_workers=1) as pool:
            receiver = pool.submit(receive)
            worker.run()
            self.assertEqual(list(online), [[True, host]])
            command = receiver.result(timeout=3)
        self.assertEqual(command, {"command": "hello"})

    def test_bad_port_reports_problem_before_connecting(self):
        self.config.write_text("0", encoding="utf-8")
        worker = OrangeWorkerTCP("status", "127.0.0.1", "")
        errors = QSignalSpy(worker.status)
        finished = QSignalSpy(worker.final_signal)
        with patch("src.network.OrangeWorkerTCP.create_socket") as connect:
            worker.run()
            connect.assert_not_called()
        self.assertEqual(len(errors), 1)
        self.assertIn("tcp_port.txt", errors[0][0])
        self.assertEqual(len(finished), 1)
