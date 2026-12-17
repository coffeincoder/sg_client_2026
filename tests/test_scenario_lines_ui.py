import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtWidgets import QApplication, QComboBox, QLabel, QMainWindow, QScrollArea

import paths
from src.data.FileModel import FileItem
from src.data.ZoneModel import Orange
from src.ui.fragments.ZoneLayoutManager import ZoneLayoutManager
from src.ui.root.UI_MainWindow import Ui_MainWindow


class ScenarioWindow(QMainWindow, Ui_MainWindow):
    pass


class TestScenarioLinesUI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.enterContext(patch.object(paths, "scenario", str(Path(folder.name) / "scenario.json")))
        self.win = ScenarioWindow()
        self.win.setupUi(self.win)
        self.addCleanup(self.win.close)
        self.win.files_repo = SimpleNamespace(file_list=[SimpleNamespace(header="А" * 120)])
        self.manager = ZoneLayoutManager(self.win)

    def show_zones(self, *zones, width=1300):
        self.win.zones_repo = SimpleNamespace(get_all=lambda: zones)
        self.manager.create_layouts()
        self.win.filelist_tab_widget.setCurrentWidget(self.win.scenarios_tab)
        self.win.resize(width, 760)
        self.win.show()
        self.app.processEvents()
        self.app.processEvents()
        self.scroll = self.win.scenarios_tab.findChild(QScrollArea)
        return [cb for cb in self.scroll.findChildren(QComboBox) if cb.isVisible()]

    def test_presence_not_playback_selection_controls_fields(self):
        zone = Orange(name="Корпус", subzone2_present=True, subzone2_name="Холл",
                      subzone3=True, subzone7_present=True)
        fields = self.show_zones(zone)
        self.assertEqual([cb.accessibleName() for cb in fields], ["Холл", "Канал 7"])
        self.assertEqual([cb.property("lineNumber") for cb in fields], [2, 7])

    def test_legacy_numbers_use_the_same_labels_as_unnamed_channels(self):
        zone = Orange(subzone1_name="1", subzone2_name="2",
                      **{f"subzone{n}_present": True for n in range(1, 9)})
        fields = self.show_zones(zone)
        expected = [f"Канал {n}" for n in range(1, 9)]
        self.assertEqual([cb.accessibleName() for cb in fields], expected)
        labels = [label.text() for label in self.scroll.findChildren(QLabel)]
        for name in expected:
            self.assertIn(name, labels)
        self.assertEqual((zone.subzone1_name, zone.subzone2_name), ("1", "2"))

    def test_each_zone_has_its_own_labels_and_only_configured_lines(self):
        zones = [
            Orange(name="А", subzone1_present=True, subzone1_name="Вход"),
            Orange(name="Б", subzone1_present=True, subzone1_name="Выход"),
            Orange(name="В"),
        ]
        fields = self.show_zones(*zones)
        labels = [label.text() for label in self.scroll.findChildren(QLabel) if label.isVisible()]
        self.assertIn("Вход", labels)
        self.assertIn("Выход", labels)
        self.assertEqual(len(fields), 2)

    def test_wide_tab_uses_available_width(self):
        self.show_zones(Orange(subzone1_present=True), width=1920)
        self.assertGreater(self.win.scenarios_tab.width(), self.win.filelist_tab_widget.width() - 30)

    def test_eight_lines_fit_at_minimum_window_width_with_long_names(self):
        zone = Orange(**{f"subzone{n}_present": True for n in range(1, 9)})
        zone.subzone1_name = "Северный корпус " * 10
        fields = self.show_zones(zone)
        self.assertEqual(len(fields), 8)
        self.assertEqual(self.scroll.horizontalScrollBar().maximum(), 0)
        self.assertIn(zone.subzone1_name.strip(), fields[0].toolTip())
        self.assertGreater(fields[4].y(), fields[0].y())
        fields[0].setCurrentIndex(1)
        self.win.resize(1920, 950)
        self.app.processEvents()
        self.app.processEvents()
        self.assertEqual(fields[4].y(), fields[0].y())
        self.assertEqual(fields[0].currentIndex(), 1)

    def test_hidden_group_keeps_its_file_only_in_original_scenario(self):
        self.win.files_repo.file_list = [
            FileItem("Текст", "speech.mp3", "", 5, ""),
            FileItem("Музыка", "music.mp3", "", 5, ""),
        ]
        path = Path(paths.scenario)
        path.write_text(json.dumps({"Тест": {
            "scenarioName": "Тест",
            "ScenarioItems": [{"zone": "А", "file": "Текст", "file_esp": "Музыка"}],
        }}), encoding="utf-8")
        fields = self.show_zones(Orange(name="А", subzone2_present=True))
        self.win.scenario_listwidget.setCurrentRow(0)
        self.assertEqual(fields[0].currentText(), "Текст")
        self.manager.scen_save()
        self.win.scenario_title_edit.setText("Другой")
        self.manager.scen_save()
        saved = json.loads(path.read_text(encoding="utf-8"))
        original = saved["Тест"]["ScenarioItems"][0]
        self.assertEqual(original["file_esp"], "Музыка")
        self.assertEqual(original["file_data"]["filename_esp"], "music.mp3")
        self.assertEqual(saved["Другой"]["ScenarioItems"][0]["file_esp"], "")

    def test_four_fields_keep_group_autofill_for_nonconsecutive_lines(self):
        zone = Orange(subzone2_present=True, subzone4_present=True,
                      subzone5_present=True, subzone8_present=True)
        fields = self.show_zones(zone)
        self.assertEqual(len(fields), 4)
        fields[0].setCurrentIndex(1)
        self.assertEqual([cb.currentIndex() for cb in fields], [1, 1, 0, 0])
        fields[1].setCurrentIndex(0)
        self.assertEqual([cb.currentIndex() for cb in fields], [1, 0, 0, 0])
