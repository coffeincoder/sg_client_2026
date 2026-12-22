# src/ui/ZoneLayoutManager.py
from collections import Counter
from datetime import datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from PyQt5.QtCore import Qt, QSize, QSignalBlocker
from PyQt5.QtGui import QFont, QFontMetrics
from PyQt5.QtWidgets import (
    QPushButton, QListWidget, QHBoxLayout, QLabel, QLineEdit, QVBoxLayout,
    QComboBox, QListView, QGroupBox, QDialog, QDialogButtonBox,
    QMessageBox, QCheckBox, QScrollArea, QSizePolicy, QWidget, QBoxLayout
)
import json
import paths
from src.data.ScenarioItemModel import ScenarioItemModel
from src.data.ScenarioModel import ScenarioModel
from src.ui.custom.ElidingLabel import ElidingLabel
from src.ui.custom.zone.channel_label import channel_label
from src.ui.fragments.SheduleWindow import ScheduleWindow


def _write_scenarios(scenarios):
    """Заменяем файл только после успешной записи всех сценариев."""
    target = Path(paths.scenario)
    stream = NamedTemporaryFile(mode="w", encoding="utf-8", dir=target.parent,
                                prefix=".scenario-", delete=False)
    temp = Path(stream.name)
    try:
        with stream:
            json.dump(scenarios, stream, ensure_ascii=False, indent=4)
        if target.exists():
            temp.chmod(target.stat().st_mode & 0o777)
        temp.replace(target)
    finally:
        temp.unlink(missing_ok=True)


class ScenarioLineFields(QWidget):
    """На узкой вкладке переносит вторую группу целиком, сохраняя выбор."""

    def __init__(self):
        super().__init__()
        self.rows = QBoxLayout(QBoxLayout.LeftToRight, self)
        self.rows.setContentsMargins(0, 0, 0, 0)
        self.rows.setSpacing(12)
        self.field_count = 0

    def add_group(self, layout):
        self.field_count += layout.count()
        self.rows.addLayout(layout, layout.count())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        stack = self.field_count > 4 and event.size().width() < 140 * self.field_count
        self.rows.setDirection(QBoxLayout.TopToBottom if stack else QBoxLayout.LeftToRight)


class ZoneLayoutManager:
    LINE_GROUPS = {'g1': range(1, 5), 'g2': range(5, 9)}

    @classmethod
    def _present_lines(cls, zone, group):
        return [n for n in cls.LINE_GROUPS[group] if getattr(zone, f"subzone{n}_present")]

    def __init__(self, main_window):
        self.main_window = main_window
        self.is_layout_created = False
        self.clear_layout(self.main_window.scenarios_layout)

    def sizeHint(self, option, index):
        fm = QFontMetrics(index.data(Qt.FontRole) or option.font)
        text = index.data(Qt.DisplayRole)
        size = fm.boundingRect(option.rect, Qt.TextWordWrap, text).size()
        size.setWidth(option.rect.width())
        return QSize(size.width(), size.height() + 10)

    def paint(self, painter, option, index):
        fm = QFontMetrics(index.data(Qt.FontRole) or option.font)
        text = index.data(Qt.DisplayRole)
        painter.drawText(option.rect, Qt.TextWordWrap, text)

    def setup_combobox_style(self, combobox):
        """Применяет стиль и настраивает QListView для переноса текста."""
        combobox.setStyleSheet("""
            QComboBox {
                color: #D8DEE9;
                background-color: #3B4252;
                border: 1px solid #4C566A;
                border-radius: 3px;
                padding: 3px;
            }
            QComboBox::drop-down {
                border: none;
                background: transparent;
            }
            QComboBox QAbstractItemView {
                color: #D8DEE9;
                background-color: #3B4252;
                selection-background-color: #4C566A;
                border: 1px solid #4C566A;
            }
        """)
        list_view = QListView()
        list_view.setWordWrap(True)
        list_view.setStyleSheet("""
            QListView {
                color: #D8DEE9;
                background-color: #3B4252;
                border: 1px solid #4C566A;
                show-decoration-selected: 1;
            }
            QListView::item {
                padding: 5px;
            }
            QListView::item:selected {
                background-color: #4C566A;
            }
        """)
        combobox.setView(list_view)

    @staticmethod
    def _bind_group(group):
        """Предложить один файл для новой группы до первой ручной правки."""
        first = group[0]

        def on_change(combo):
            if first.property("edited"):
                return
            first.setProperty("edited", True)
            if combo is first:
                for other in group[1:]:
                    other.setCurrentIndex(first.currentIndex())

        for combo in group:
            combo.currentIndexChanged.connect(lambda _, cb=combo: on_change(cb))

    def _read_form(self):
        scenario_name = self.main_window.scenario_title_edit.text().strip()
        items = []
        for group in self.main_window.scen_group_combos:
            line_files = {
                str(combo.property("lineNumber")): combo.currentData()
                for combo in group["g1"] + group["g2"]
            }
            items.append(ScenarioItemModel(zone=group["zone"].text(), line_files=line_files))
        return ScenarioModel(scenarioName=scenario_name, ScenarioItems=items)

    def scen_save(self, *, select=True):
        scenario = self._read_form()
        if not scenario.scenarioName:
            return
        if not select and scenario == self._saved_form:
            return
        self.save_scen(scenario)
        self._saved_form = scenario
        if select:
            self.update_listwidget(scenario.scenarioName)

    @staticmethod
    def _restore_combo(combo, saved):
        # Не запускаем автозаполнение при чтении или смене сценария.
        with QSignalBlocker(combo):
            if combo.property("missing"):
                combo.removeItem(combo.count() - 1)
                combo.setProperty("missing", False)
            combo.setCurrentIndex(0)
            if not saved:
                return
            filename = saved.get("filename")
            header = saved.get("header")
            key = "filename" if filename else "header"
            for index in range(1, combo.count()):
                if combo.itemData(index)[key] == saved[key]:
                    combo.setCurrentIndex(index)
                    return
            # Не подменяем пропавший файл одноимённым при автосохранении.
            combo.addItem(f"Нет в списке: {filename or header}", saved)
            combo.setProperty("missing", True)
            combo.setCurrentIndex(combo.count() - 1)

    def _show_items(self, items):
        by_zone = {item.zone: item.line_files for item in items}
        for group in self.main_window.scen_group_combos:
            lines = by_zone.get(group["zone"].text(), {})
            for key in self.LINE_GROUPS:
                combos = group[key]
                for combo in combos:
                    number = str(combo.property("lineNumber"))
                    self._restore_combo(combo, lines.get(number))
                if combos:
                    combos[0].setProperty("edited", any(cb.currentIndex() > 0 for cb in combos))

    def scen_load(self):
        selected = self.main_window.scenario_listwidget.currentItem()
        if not selected:
            return
        self.scen_save(select=False)
        scenario = self.load_scen(selected.text())
        if scenario:
            self._show_items(scenario.ScenarioItems)
            self.main_window.scenario_title_edit.setText(selected.text())
            self._saved_form = self._read_form()

    def save_scen(self, scenario: ScenarioModel):
        try:
            with open(paths.scenario, 'r', encoding='utf-8') as f:
                all_scenarios = json.load(f)
        except FileNotFoundError:
            all_scenarios = {}

        previous = all_scenarios.get(scenario.scenarioName, {})
        previous_by_zone = {row["zone"]: row for row in previous.get("ScenarioItems", [])}
        zones = {z.name: z for z in self.main_window.zones_repo.get_all()}
        files = {f.filename: f for f in self.main_window.files_repo.file_list}
        rows = []
        for item in scenario.ScenarioItems:
            zone = zones[item.zone]
            rows.append(item.to_record(zone.to_json(), files, previous_by_zone.get(item.zone, {})))
        all_scenarios[scenario.scenarioName] = {
            **previous, "scenarioName": scenario.scenarioName, "ScenarioItems": rows
        }

        _write_scenarios(all_scenarios)

    def load_scen(self, scenario_name):
        try:
            with open(paths.scenario, 'r', encoding='utf-8') as f:
                all_scenarios = json.load(f)

            if scenario_name in all_scenarios:
                scenario_dict = all_scenarios[scenario_name]
                return ScenarioModel.from_json(json.dumps(scenario_dict))
            else:
                print(f"Сценарий '{scenario_name}' не найден.")
                return None
        except FileNotFoundError:
            print("Файл scenarios.json не найден.")
            return None

    def _add_zone_fields(self, layout, zone, choices):
        title = QLabel(zone.name)
        title.setTextFormat(Qt.PlainText)
        title.setStyleSheet("font-weight: bold; color: #ECEFF4; padding-top: 6px;")
        title.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        title.setToolTip(zone.name)
        layout.addWidget(title)

        fields = ScenarioLineFields()
        groups = {'zone': title, 'g1': [], 'g2': []}
        for key in self.LINE_GROUPS:
            row = QHBoxLayout()
            row.setSpacing(10)
            for number in self._present_lines(zone, key):
                name = channel_label(zone, number)
                label = ElidingLabel(name)
                label.setTextFormat(Qt.PlainText)
                label.setStyleSheet("color: #D8DEE9;")
                combo = QComboBox()
                combo.setProperty("lineNumber", number)
                combo.setAccessibleName(name)
                combo.setToolTip(f"{name} · Линия {number}")
                combo.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
                combo.setMinimumHeight(32)
                self.setup_combobox_style(combo)
                combo.addItem("")
                for label_text, ref in choices:
                    combo.addItem(label_text, ref)

                cell = QVBoxLayout()
                cell.setSpacing(4)
                cell.addWidget(label)
                cell.addWidget(combo)
                row.addLayout(cell, 1)
                groups[key].append(combo)

            if groups[key]:
                self._bind_group(groups[key])
                fields.add_group(row)

        if fields.field_count:
            layout.addWidget(fields)
        else:
            layout.addWidget(QLabel("Нет настроенных линий"))
        self.main_window.scen_group_combos.append(groups)

    def create_layouts(self):
        self.clear_layout(self.main_window.scenarios_layout)
        self.is_layout_created = False

        if self.is_layout_created:
            return

        self.main_window.scen_group_combos = []
        self._saved_form = None

        layout = QVBoxLayout()
        layout.setAlignment(Qt.AlignTop)
        layout.setSpacing(12)
        layout.setContentsMargins(8, 8, 8, 8)

        # --- Список сценариев и кнопки ---
        list_buttons_layout = QHBoxLayout()
        list_buttons_layout.setSpacing(8)
        list_buttons_layout.setContentsMargins(0, 0, 0, 0)

        self.main_window.scenario_listwidget = QListWidget()
        self.main_window.scenario_listwidget.setFont(QFont("Arial", 11))  # Увеличен шрифт
        self.main_window.scenario_listwidget.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.main_window.scenario_listwidget.setStyleSheet("""
            QListWidget {
                color: #ECEFF4;
                border: 1px solid #4C566A;
                border-radius: 5px;
                padding: 4px;
                background-color: #2E3440;
                alternate-background-color: #3B4252;
            }
            QListWidget::item {
                padding: 8px;
                margin: 2px 0;
                border-bottom: 1px solid #434C5E;
                border-radius: 4px;
                background-color: #3B4252;
            }
            QListWidget::item:selected {
                color: #ECEFF4;
                background-color: #4C566A;
            }
            QListWidget::item:hover {
                background-color: #434C5E;
            }
        """)
        self.main_window.scenario_listwidget.itemSelectionChanged.connect(self.scen_load)

        buttons_layout = QVBoxLayout()
        buttons_layout.setSpacing(8)
        buttons_layout.setContentsMargins(0, 0, 0, 0)

        buttons = [
            ('Добавить', self.add_scenario, "#5E81AC"),
            ('Удалить', self.delete_scenario, "#5E81AC"),
            ('Переименовать', self.rename_scenario, "#5E81AC"),
            ('Сохранить', self.scen_save, "#5E81AC")
        ]

        for text, callback, color in buttons:
            btn = QPushButton(text)
            btn.setFont(QFont("Arial", 11))
            btn.setMinimumHeight(36)
            btn.setStyleSheet(f"""
                QPushButton {{
                    background-color: {color};
                    color: #ECEFF4;
                    border: 1px solid #4C566A;
                    border-radius: 6px;
                    padding: 8px 12px;
                    font-weight: normal;
                }}
                QPushButton:hover {{
                    background-color: #81A1C1;
                    color: #ECEFF4;
                }}
                QPushButton:pressed {{
                    background-color: #4C566A;
                }}
                QPushButton:disabled {{
                    background-color: #4C566A;
                    color: #AEB5C0;
                    border-color: #3B4252;
                }}
            """)
            btn.clicked.connect(callback)
            buttons_layout.addWidget(btn)

        buttons_layout.addStretch()

        list_buttons_layout.addWidget(self.main_window.scenario_listwidget, 3)
        list_buttons_layout.addLayout(buttons_layout, 1)

        # --- Поле названия сценария ---
        self.main_window.scenario_title_edit = QLineEdit()
        self.main_window.scenario_title_edit.setFont(QFont("Arial", 13))  # Увеличен
        self.main_window.scenario_title_edit.setPlaceholderText("Название сценария")
        self.main_window.scenario_title_edit.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.main_window.scenario_title_edit.setStyleSheet("""
            QLineEdit {
                color: #ECEFF4;
                background-color: #3B4252;
                border: 1px solid #4C566A;
                border-radius: 6px;
                padding: 8px;
                font-size: 13pt;
            }
            QLineEdit:focus {
                border: 1px solid #81A1C1;
            }
        """)

        # --- Группа зон и каналов с прокруткой ---
        group = QGroupBox("Зоны и аудиоканалы")
        group.setStyleSheet("""
            QGroupBox {
                color: #ECEFF4;
                border: 1px solid #4C566A;
                border-radius: 6px;
                margin-top: 8px;
                padding: 12px 6px 10px 6px;
                background-color: #2E3440;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 6px;
                font-weight: bold;
                font-size: 12pt;
            }
        """)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(group)
        scroll.setStyleSheet("""
            QScrollArea {
                border: none;
                background: transparent;
            }
            QScrollBar:vertical {
                border: none;
                background: #3B4252;
                width: 12px;
                margin: 0px;
            }
            QScrollBar::handle:vertical {
                background: #4C566A;
                min-height: 30px;
                border-radius: 6px;
            }
            QScrollBar::handle:vertical:hover {
                background: #5E81AC;
            }
        """)

        group_layout = QVBoxLayout()
        group_layout.setSpacing(8)
        group_layout.setContentsMargins(6, 6, 6, 6)
        group.setLayout(group_layout)

        files = self.main_window.files_repo.file_list
        counts = Counter(item.header for item in files)
        choices = []
        for item in files:
            label = item.header if counts[item.header] == 1 else f"{item.header} ({item.filename})"
            choices.append((label, {"header": item.header, "filename": item.filename}))
        for zone in self.main_window.zones_repo.get_all():
            self._add_zone_fields(group_layout, zone, choices)
        group_layout.addStretch()

        # --- Расписание ---
        schedule_layout = QHBoxLayout()
        schedule_layout.setSpacing(10)
        schedule_layout.setContentsMargins(0, 0, 0, 0)

        schedule_checkbox = QCheckBox("По расписанию")
        schedule_checkbox.setFont(QFont("Arial", 11))
        schedule_checkbox.setStyleSheet("""
            QCheckBox {
                color: #D8DEE9;
                spacing: 8px;
                padding: 4px;
            }
            QCheckBox::indicator {
                width: 18px;
                height: 18px;
                border: 1px solid #4C566A;
                border-radius: 4px;
                background: #3B4252;
            }
            QCheckBox::indicator:checked {
                background: #81A1C1;
                border: 1px solid #5E81AC;
            }
        """)

        schedule_button = QPushButton("Задать")
        schedule_button.setFont(QFont("Arial", 11))
        schedule_button.setVisible(False)
        schedule_button.setStyleSheet("""
            QPushButton {
                background-color: #81A1C1;
                color: #ECEFF4;
                border: 1px solid #4C566A;
                border-radius: 6px;
                padding: 6px 12px;
                min-width: 90px;
            }
            QPushButton:hover {
                background-color: #5E81AC;
            }
        """)
        schedule_button.clicked.connect(self.schedule_button_clicked)

        schedule_checkbox.stateChanged.connect(
            lambda state: schedule_button.setVisible(state == Qt.Checked)
        )

        schedule_layout.addWidget(schedule_checkbox)
        schedule_layout.addWidget(schedule_button)
        schedule_layout.addStretch()

        # --- Сборка всего ---
        layout.addLayout(list_buttons_layout, 1)
        layout.addWidget(self.main_window.scenario_title_edit, 0)
        layout.addWidget(scroll, 3)
        layout.addLayout(schedule_layout, 0)

        self.main_window.scenarios_layout.addLayout(layout)
        self.is_layout_created = True
        self.update_listwidget()
    def schedule_button_clicked(self):
        selected_item = self.main_window.scenario_listwidget.currentItem()
        if selected_item:
            scenario_name = selected_item.text()
            self.schedule_window = ScheduleWindow(self.main_window, scenario_name)
            self.schedule_window.showMaximized()

    def update_listwidget(self, selected_name=None):
        try:
            with open(paths.scenario, 'r', encoding='utf-8') as f:
                all_scenarios = json.load(f)
            scenario_names = list(all_scenarios.keys())
        except FileNotFoundError:
            scenario_names = []

        widget = self.main_window.scenario_listwidget
        with QSignalBlocker(widget):
            widget.clear()
            widget.addItems([name for name in scenario_names if name.strip()])
            if selected_name:
                matches = widget.findItems(selected_name, Qt.MatchExactly)
                if matches:
                    widget.setCurrentItem(matches[0])

    def clear_layout(self, layout):
        while layout.count():
            child = layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()
            elif child.layout():
                self.clear_layout(child.layout())

    def add_scenario(self):
        self.scen_save(select=False)
        # Несколько нажатий за одну секунду должны создать разные записи.
        now = datetime.now()
        formatted_datetime = now.strftime("%Y-%m-%d %H:%M:%S")
        scenario_name = 'Новый сценарий от ' + formatted_datetime
        base_name = scenario_name
        suffix = 2
        while self.main_window.scenario_listwidget.findItems(scenario_name, Qt.MatchExactly):
            scenario_name = f"{base_name} ({suffix})"
            suffix += 1
        scenario = ScenarioModel(scenarioName=scenario_name, ScenarioItems=[])
        self.save_scen(scenario)
        self._show_items([])
        self.main_window.scenario_title_edit.setText(scenario_name)
        self._saved_form = self._read_form()
        self.update_listwidget(scenario_name)

    def delete_scenario(self):
        scenario_name = self.main_window.scenario_title_edit.text().strip()
        if not scenario_name:
            return

        try:
            with open(paths.scenario, 'r', encoding='utf-8') as f:
                all_scenarios = json.load(f)
            if scenario_name in all_scenarios:
                del all_scenarios[scenario_name]
                _write_scenarios(all_scenarios)
            self.main_window.scenario_title_edit.clear()
            self._show_items([])
            self.update_listwidget()
        except FileNotFoundError:
            pass

    def rename_scenario(self):
        current_name = self.main_window.scenario_title_edit.text().strip()
        if not current_name:
            return

        dialog = QDialog(self.main_window)
        dialog.setWindowTitle('Переименовать сценарий')
        dialog.setStyleSheet("""
            QDialog {
                background-color: #2E3440;
            }
            QLabel {
                color: #D8DEE9;
            }
        """)

        layout = QVBoxLayout()
        line_edit = QLineEdit(current_name)
        line_edit.setStyleSheet("""
            QLineEdit {
                color: #D8DEE9;
                background-color: #3B4252;
                border: 1px solid #4C566A;
                border-radius: 3px;
                padding: 5px;
            }
        """)

        layout.addWidget(QLabel("Новое название:"))
        layout.addWidget(line_edit)

        button_box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        button_box.setStyleSheet("""
            QPushButton {
                background-color: #5E81AC;
                color: #ECEFF4;
                border: 1px solid #4C566A;
                border-radius: 3px;
                padding: 5px;
                min-width: 80px;
            }
            QPushButton:hover {
                background-color: #434C5E;
            }
        """)
        button_box.accepted.connect(dialog.accept)
        button_box.rejected.connect(dialog.reject)
        layout.addWidget(button_box)
        dialog.setLayout(layout)

        if dialog.exec_() == QDialog.Accepted:
            new_name = line_edit.text().strip()
            if not new_name:
                QMessageBox.warning(dialog, "Ошибка", "Имя не может быть пустым.")
                return

            try:
                with open(paths.scenario, 'r', encoding='utf-8') as f:
                    all_scenarios = json.load(f)
                if current_name in all_scenarios:
                    all_scenarios[new_name] = all_scenarios.pop(current_name)
                    all_scenarios[new_name]["scenarioName"] = new_name
                    _write_scenarios(all_scenarios)
                self.main_window.scenario_title_edit.setText(new_name)
                self.update_listwidget(new_name)
            except FileNotFoundError:
                pass
