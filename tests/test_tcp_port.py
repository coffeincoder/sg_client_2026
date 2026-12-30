import json
import os
import socket
import subprocess
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import chdir
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtTest import QSignalSpy
from PyQt5.QtWidgets import QApplication, QProgressBar, QPushButton, QStatusBar

import paths
from src.data.ZoneModel import Orange
from src.network.OrangeWorkerTCP import OrangeWorkerTCP, create_socket
from src.viewmodel.playback_viewmodel import PlaybackViewModel
from src.viewmodel.zones_viewmodel import ZonesViewModel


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


class TestDiscoveryPort(PortConfigCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        super().setUp()
        self.zones = []
        self.view = SimpleNamespace(
            app=self.app, progressBar=QProgressBar(), statusbar=QStatusBar(),
            zones_repo=SimpleNamespace(add_zone=self.zones.append),
            ZONE_LIST=self.zones, zone_list_widget=SimpleNamespace(update_zones=lambda zones: None),
        )
        self.vm = ZonesViewModel(self.view)
        self.button = QPushButton("Найти")
        self.button.clicked.connect(self.vm.auto_search_zones)
        # Скрипт видит только тестовую программу поиска и нужные утилиты.
        folder = self.config.parent
        for name in ("bash", "awk"):
            (folder / name).symlink_to("/bin/bash" if name == "bash" else "/usr/bin/awk")
        fake = folder / "nmap"
        fake.write_text(
            '#!/bin/bash\n'
            'echo "$2" > "$PORT_LOG"\n'
            'echo "Host: 127.0.0.1 () Status: Up"\n',
            encoding="utf-8",
        )
        fake.chmod(0o700)
        self.port_log = folder / "used_port"
        self.enterContext(patch.dict(os.environ, PATH=str(folder), PORT_LOG=str(self.port_log)))

    def test_find_button_passes_config_to_script(self):
        self.config.write_text("4321", encoding="utf-8")
        self.button.click()
        self.assertEqual(self.port_log.read_text().strip(), "4321")
        self.assertEqual([zone.ip for zone in self.zones], ["127.0.0.1"])
        self.assertEqual(self.view.progressBar.maximum(), 100)

    def test_previous_client_can_call_new_script_without_arguments(self):
        result = subprocess.run(["bash", "src/SCAN.sh"], capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.port_log.read_text().strip(), "1234")

    def test_old_script_cannot_silently_ignore_custom_port(self):
        self.config.write_text("4321", encoding="utf-8")
        with chdir(self.config.parent):
            Path("src").mkdir()
            Path("src/SCAN.sh").write_text("echo 127.0.0.1", encoding="utf-8")
            self.button.click()
        self.assertEqual(self.zones, [])
        self.assertIn("SCAN.sh", self.view.statusbar.currentMessage())

    def test_invalid_value_reports_problem_without_search(self):
        self.config.write_text("0", encoding="utf-8")
        with patch("subprocess.run", return_value=subprocess.CompletedProcess([], 0, b"")) as run:
            self.button.click()
            run.assert_not_called()
        self.assertIn("tcp_port.txt", self.view.statusbar.currentMessage())
        self.assertEqual(self.view.progressBar.maximum(), 100)
        self.assertEqual(self.view.progressBar.value(), 0)

    def test_missing_search_tool_reports_an_error(self):
        with patch("subprocess.run", side_effect=OSError("missing")):
            self.vm.auto_search_zones()
        self.assertTrue(self.view.statusbar.currentMessage())
        self.assertEqual(self.view.progressBar.maximum(), 100)
        self.assertEqual(self.zones, [])

    def test_dialog_uses_same_port_and_displays_results(self):
        from src.utils.SearhDevices import SearchDevices
        self.config.write_text("65535", encoding="utf-8")
        dialog = SearchDevices(self.view)
        self.addCleanup(dialog.close)
        self.assertEqual(self.port_log.read_text().strip(), "65535")
        self.assertEqual(dialog.list_widget.item(0).text(), "127.0.0.1")

    def test_dialog_offers_selected_address_to_current_zone_editor(self):
        from PyQt5.QtWidgets import QDialog
        from src.utils.SearhDevices import SearchDevices
        self.view.vm = SimpleNamespace(zones=self.vm)
        dialog = SearchDevices(self.view)
        self.addCleanup(dialog.close)
        self.assertFalse(dialog.add_button.isEnabled())
        dialog.list_widget.setCurrentRow(0)
        self.assertTrue(dialog.add_button.isEnabled())
        with patch("src.viewmodel.zones_viewmodel.UI_AddZoneWindow", autospec=True) as editor:
            editor.return_value.exec.return_value = QDialog.Rejected
            dialog.add()
            self.assertEqual(editor.call_args.args[1], "127.0.0.1")
        self.assertFalse(self.zones)


class TestPlaybackPort(PortConfigCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        super().setUp()
        self.config.write_text("70000", encoding="utf-8")
        self.view = SimpleNamespace(
            ZONE_LIST=[Orange(ip=ip, isChecked=True) for ip in ("127.0.0.1", "127.0.0.2")],
            statusbar=QStatusBar(), progress_indicator=Mock(), mic_usage_indicator=Mock(),
            progress_update=Mock(), update_online_status=Mock(), success_IPs=[],
            realtime_play_threads=[], stop_realtime_threads=[], play_threads=[], stop_threads=[],
        )
        self.vm = PlaybackViewModel(self.view)
        self.messages = QSignalSpy(self.view.statusbar.messageChanged)
        self.enterContext(patch.object(OrangeWorkerTCP, "start"))

    def test_bad_port_is_visible_for_esp_only_scenario(self):
        item = SimpleNamespace(zone=self.view.ZONE_LIST[0], file=None, file_esp_filename="esp.mp3")
        self.view.load_scenarios = lambda: {"Тест": SimpleNamespace(ScenarioItems=[item])}
        self.vm.commit_orange_command_scenario("Тест", "play", self.view.play_threads)
        self.assertIn("tcp_port.txt", self.view.statusbar.currentMessage())
        self.assertEqual(self.view.play_threads, [])

    def test_multiple_zones_report_one_error_before_start(self):
        self.vm.commit_orange_command("status", self.view.play_threads)
        self.assertEqual(len(self.messages), 1)
        self.assertIn("tcp_port.txt", self.messages[0][0])
        self.assertEqual(self.view.play_threads, [])

    def test_each_action_reads_one_port_for_both_zones(self):
        for port in (4321, 4322):
            self.config.write_text(str(port), encoding="utf-8")
            with patch("builtins.print"):
                self.vm.commit_orange_command("status", self.view.play_threads)
            self.assertEqual([worker.port for worker in self.view.play_threads], [port, port])
