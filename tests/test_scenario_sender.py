"""Вместо оборудования используем настоящий TCP-сервер на этом компьютере."""

import hashlib
import json
import socket
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from PyQt5.QtTest import QSignalSpy

import paths
from src.data.ZoneModel import Orange
from src.network.ScenarioUploadWorker import ScenarioUploadWorker
from src.network.scenario_sender import ScenarioUploadError, send_scenario
from src.operations_with_scenarios.scenario_transfer import prepare_scenario_transfer


class TestScenarioSender(unittest.TestCase):
    def setUp(self):
        self.listener = self.enterContext(socket.socket())
        self.listener.settimeout(3)
        self.listener.bind(("127.0.0.1", 0))
        self.listener.listen()
        self.host, self.port = self.listener.getsockname()
        self.pool = self.enterContext(ThreadPoolExecutor(max_workers=1))
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.start = b"ID3\x00\xff\n" * 25000
        self.pause = b"\x00{}\n"
        (folder / "Вход.mp3").write_bytes(self.start)
        (folder / "pause.mp3").write_bytes(self.pause)
        self.zone = Orange(ip=self.host, subzone2_present=True, subzone5_present=True, subzone8_present=True)
        self.lines = {"2": {"filename": "Вход.mp3"}, "5": {"filename": "pause.mp3"},
                      "8": {"filename": "Вход.mp3"}}
        self.transfer = prepare_scenario_transfer(self.zone, self.lines, folder)
        self.enterContext(patch.object(paths, "mp3_files", str(folder)))
        timeout_file = folder / "timeout.txt"
        timeout_file.write_text("2", encoding="utf-8")
        self.enterContext(patch.object(paths, "tcp_timeout", str(timeout_file)))
        self.port_file = folder / "tcp_port.txt"
        self.enterContext(patch.object(paths, "tcp_port", str(self.port_file)))

    def receive(self, final_reply=b"stored\n"):
        with self.listener.accept()[0] as conn, conn.makefile("rb") as stream:
            conn.settimeout(3)
            command = json.loads(stream.readline(1024))
            self.assertEqual(command, {"command": "load_scenario", "version": 1, "audio_count": 2})
            # TCP может разбить ответ на несколько частей.
            conn.sendall(b"rea")
            conn.sendall(b"dy\n")
            files = []
            for _ in range(3):
                header = json.loads(stream.readline(4096))
                data = stream.read(header["filesize"])
                self.assertEqual(len(data), header["filesize"])
                self.assertEqual(hashlib.sha256(data).hexdigest(), header["crc"])
                files.append((header["filename"], data))
            conn.sendall(final_reply)
            conn.shutdown(socket.SHUT_WR)
            self.assertEqual(stream.read(1), b"")
            return files

    def test_three_lines_send_two_files_and_map_without_playback(self):
        receiver = self.pool.submit(self.receive)
        send_scenario(self.host, self.transfer, port=self.port, timeout=2)
        files = receiver.result(timeout=4)
        self.assertEqual(files[:2], [("Вход.mp3", self.start), ("pause.mp3", self.pause)])
        self.assertEqual(files[2][0], "map.json")
        self.assertEqual(json.loads(files[2][1]), [
            {"file": "Вход.mp3", "line": 2},
            {"file": "pause.mp3", "line": 5},
            {"file": "Вход.mp3", "line": 8},
        ])

    def test_old_orange_receives_only_the_command(self):
        def old_server():
            with self.listener.accept()[0] as conn, conn.makefile("rb") as stream:
                conn.settimeout(3)
                command = json.loads(stream.readline(1024))
                conn.sendall(b"Wrong command")
                conn.shutdown(socket.SHUT_WR)
                return command, stream.read()

        receiver = self.pool.submit(old_server)
        with self.assertRaisesRegex(ScenarioUploadError, "не поддерживает"):
            send_scenario(self.host, self.transfer, port=self.port, timeout=2)
        command, payload = receiver.result(timeout=4)
        self.assertEqual(command, {"command": "load_scenario", "version": 1, "audio_count": 2})
        self.assertEqual(payload, b"")

    def test_unconfirmed_or_rejected_upload_is_not_success(self):
        for reply in (b"", b"stored", b"crc_error\n", b"not stored\n"):
            with self.subTest(reply=reply):
                receiver = self.pool.submit(self.receive, reply)
                with self.assertRaises(ScenarioUploadError):
                    send_scenario(self.host, self.transfer, port=self.port, timeout=2)
                receiver.result(timeout=4)

    def test_silent_server_times_out(self):
        # Очередь TCP принимает подключение, но никто не отвечает на команду.
        with self.assertRaises(socket.timeout):
            send_scenario(self.host, self.transfer, port=self.port, timeout=0.1)

    def test_worker_reports_confirmation_for_the_original_selection(self):
        self.port_file.write_text(str(self.port), encoding="utf-8")
        worker = ScenarioUploadWorker(self.zone, self.lines)
        self.lines["5"]["filename"] = "changed.mp3"
        stored = QSignalSpy(worker.stored)
        failed = QSignalSpy(worker.failed)
        receiver = self.pool.submit(self.receive)
        worker.start()
        self.assertTrue(worker.wait(5000))
        self.assertEqual(list(failed), [])
        self.assertEqual(list(stored), [[self.host]])
        self.assertEqual(receiver.result(timeout=4)[1], ("pause.mp3", self.pause))

    def test_invalid_config_fails_before_upload(self):
        self.port_file.write_text("wrong", encoding="utf-8")
        worker = ScenarioUploadWorker(self.zone, self.lines)
        failed = QSignalSpy(worker.failed)
        with patch("socket.create_connection") as connect:
            worker.run()
            connect.assert_not_called()
        self.assertEqual(len(failed), 1)
        self.assertIn("tcp_port.txt", failed[0][1])

    def test_explicit_port_overrides_invalid_config(self):
        self.port_file.write_text("wrong", encoding="utf-8")
        receiver = self.pool.submit(self.receive)
        send_scenario(self.host, self.transfer, port=self.port, timeout=2)
        self.assertEqual(receiver.result(timeout=4)[0], ("Вход.mp3", self.start))

    def test_worker_reports_rejection_only_as_failure(self):
        worker = ScenarioUploadWorker(self.zone, self.lines, port=self.port)
        stored = QSignalSpy(worker.stored)
        failed = QSignalSpy(worker.failed)
        receiver = self.pool.submit(self.receive, b"crc_error\n")
        worker.start()
        self.assertTrue(worker.wait(5000))
        self.assertEqual(list(stored), [])
        self.assertEqual(len(failed), 1)
        self.assertEqual(failed[0][0], self.host)
        receiver.result(timeout=4)

    def test_empty_zone_skips_connection(self):
        worker = ScenarioUploadWorker(self.zone, {"5": None}, port=self.port)
        skipped = QSignalSpy(worker.skipped)
        worker.start()
        self.assertTrue(worker.wait(5000))
        self.assertEqual(list(skipped), [[self.host]])
        self.listener.setblocking(False)
        with self.assertRaises(BlockingIOError):
            self.listener.accept()
