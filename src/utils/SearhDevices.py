import re

from PyQt5.QtWidgets import QDialog, QLabel, QListWidget, QPushButton, QVBoxLayout

from src.network.zone_discovery import search_zone_ips


def get_mac_address(s):
    mac_address_pattern = r'\b([0-9A-Fa-f]{2}[:-]){5}([0-9A-Fa-f]{2})\b'
    match = re.search(mac_address_pattern, s)
    if match:
        return match.group()
    return None


def get_ip_address(s):
    ip_address_pattern = r'\b(?:[0-9]{1,3}\.){3}[0-9]{1,3}\b'
    match = re.search(ip_address_pattern, s)
    if match:
        return match.group()
    return None


class SearchDevices(QDialog):

    def add(self):
        item = self.list_widget.currentItem()
        if item is not None:
            self.main_window.vm.zones.add_zone(ip=item.text())

    def __init__(self, main_window):
        super().__init__()
        self.main_window = main_window

        # Создание кнопки "Добавить"
        self.list_widget = QListWidget()
        self.add_button = QPushButton('Добавить')
        self.add_button.setEnabled(False)
        self.list_widget.currentRowChanged.connect(lambda row: self.add_button.setEnabled(row >= 0))
        self.add_button.clicked.connect(self.add)
        # Создание кнопки "Закрыть"
        self.close_button = QPushButton('Закрыть')
        self.close_button.clicked.connect(self.close)

        # Создание вертикального макета и добавление виджетов
        layout = QVBoxLayout()
        layout.addWidget(self.list_widget)
        layout.addWidget(self.add_button)
        layout.addWidget(self.close_button)

        self.setLayout(layout)
        self.setWindowTitle('Устройства в локальной сети')
        try:
            self.list_widget.addItems(search_zone_ips())
        except (ValueError, OSError) as error:
            layout.insertWidget(0, QLabel(str(error)))
