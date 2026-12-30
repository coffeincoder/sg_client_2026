"""Фоновая отправка сценария для одной зоны."""

from copy import deepcopy
from pathlib import Path

from PyQt5.QtCore import QThread, pyqtSignal

import paths
from src.data.ZoneModel import Orange
from src.network.scenario_sender import ScenarioUploadError, send_scenario
from src.operations_with_scenarios.scenario_transfer import prepare_scenario_transfer


class ScenarioUploadWorker(QThread):
    stored = pyqtSignal(str)
    failed = pyqtSignal(str, str)
    skipped = pyqtSignal(str)

    def __init__(self, zone: Orange, line_files: dict, *, port=None):
        super().__init__()
        # Пока идёт передача, оператор может переключить сценарий или изменить зону.
        self.zone = deepcopy(zone)
        self.line_files = deepcopy(line_files)
        self.port = port

    def run(self):
        ip = self.zone.ip
        try:
            transfer = prepare_scenario_transfer(self.zone, self.line_files, Path(paths.mp3_files))
            if transfer is None:
                self.skipped.emit(ip)
                return
            timeout = int(Path(paths.tcp_timeout).read_text(encoding="utf-8"))
            if timeout <= 0:
                raise ValueError("Время ожидания ответа Orange должно быть больше нуля.")
            send_scenario(ip, transfer, timeout=timeout, port=self.port)
        except (OSError, ValueError, ScenarioUploadError) as error:
            self.failed.emit(ip, str(error))
        else:
            self.stored.emit(ip)
