import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtCore import QEvent
from PyQt5.QtWidgets import QApplication, QComboBox, QLabel, QMainWindow, QPushButton, QScrollArea

import paths
from src.data.FileModel import FileItem
from src.data.ZoneModel import Orange
from src.operations_with_scenarios.scenario_transfer import prepare_scenario_transfer
from src.ui.fragments.ZoneLayoutManager import ZoneLayoutManager
from src.ui.root.UI_MainWindow import Ui_MainWindow
from src.viewmodel.scenarios_viewmodel import ScenariosViewModel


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
        self.win.files_repo = SimpleNamespace(file_list=[FileItem("А" * 120, "long.mp3", "", 1, "")])
        self.manager = ZoneLayoutManager(self.win)

    def show_zones(self, *zones, width=1300):
        self.win.zones_repo = SimpleNamespace(get_all=lambda: zones)
        self.manager.create_layouts()
        self.app.sendPostedEvents(None, QEvent.DeferredDelete)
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
        fields = self.reopen(Orange(name="А", subzone2_present=True, subzone7_present=True))
        self.assertEqual([cb.currentText() for cb in fields], ["Текст", "Музыка"])

    def test_four_fields_keep_group_autofill_for_nonconsecutive_lines(self):
        zone = Orange(subzone2_present=True, subzone4_present=True,
                      subzone5_present=True, subzone8_present=True)
        fields = self.show_zones(zone)
        self.assertEqual(len(fields), 4)
        fields[0].setCurrentIndex(1)
        self.assertEqual([cb.currentIndex() for cb in fields], [1, 1, 0, 0])
        fields[1].setCurrentIndex(0)
        self.assertEqual([cb.currentIndex() for cb in fields], [1, 0, 0, 0])

    def save_as(self, name):
        self.win.scenario_title_edit.setText(name)
        save = next(b for b in self.win.scenarios_tab.findChildren(QPushButton)
                    if b.text() == "Сохранить" and b.isVisible())
        save.click()
        return json.loads(Path(paths.scenario).read_text(encoding="utf-8"))[name]["ScenarioItems"]

    def reopen(self, *zones, row=0):
        fields = self.show_zones(*zones)
        self.win.scenario_listwidget.setCurrentRow(row)
        return fields

    def test_save_and_reopen_eight_independent_files(self):
        zone = Orange(**{f"subzone{n}_present": True for n in range(1, 9)})
        files = [FileItem(f"Текст {n}", f"{n}.mp3", "", 5, "") for n in range(1, 9)]
        self.win.files_repo.file_list = files
        fields = self.show_zones(zone)
        for n, combo in enumerate(fields, 1):
            combo.setCurrentIndex(n)
        row, = self.save_as("Восемь")
        self.win.files_repo.file_list = list(reversed(files))
        fields = self.reopen(zone)
        self.assertEqual([cb.currentText() for cb in fields], [f.header for f in files])
        self.assertEqual([row["line_files"][str(n)]["filename"] for n in range(1, 9)],
                         [f.filename for f in files])
        self.assertEqual((row["file"], row["file_esp"]), ("Текст 1", "Текст 5"))
        self.assertEqual(row["file_data"]["filename_esp"], "5.mp3")
        self.assertNotIn("filename_esp", vars(files[0]))
        fields[0].setCurrentIndex(0)
        fields[5].setCurrentIndex(0)
        self.manager.scen_save()
        fields = self.reopen(zone)
        self.assertEqual([cb.currentText() for cb in fields],
                         ["", "Текст 2", "Текст 3", "Текст 4", "Текст 5", "", "Текст 7", "Текст 8"])

    def test_saved_scenario_and_form_give_same_map_for_current_zone(self):
        zone = Orange(name="Корпус А", subzone2_present=True, subzone5_present=True,
                      subzone8_present=True)
        audio_dir = Path(paths.scenario).parent
        self.win.files_repo.file_list = [
            FileItem("Вход", "start.mp3", "", 5, ""),
            FileItem("Перерыв", "pause.mp3", "", 5, ""),
        ]
        for file in self.win.files_repo.file_list:
            (audio_dir / file.filename).touch()
        fields = self.show_zones(zone)
        for combo, index in zip(fields, [1, 2, 1]):
            combo.setCurrentIndex(index)
        self.save_as("Перемена")
        form, = self.manager._read_form().ScenarioItems
        saved, = ScenariosViewModel(self.win).load_scenarios()["Перемена"].ScenarioItems
        for item in (form, saved):
            transfer = prepare_scenario_transfer(zone, item.line_files, audio_dir)
            self.assertEqual(json.loads(transfer.map_json), [
                {"file": "start.mp3", "line": 2},
                {"file": "pause.mp3", "line": 5},
                {"file": "start.mp3", "line": 8},
            ])
            self.assertEqual(transfer.audio_files, (audio_dir / "start.mp3", audio_dir / "pause.mp3"))

    def test_legacy_groups_migrate_on_save_and_keep_hidden_lines(self):
        self.win.files_repo.file_list = [FileItem(h, h + ".mp3", "", 5, "") for h in ("А", "Б")]
        path = Path(paths.scenario)
        legacy = {"Тест": {"scenarioName": "Тест", "ScenarioItems": [
            {"zone": "Зона", "file": "А", "file_esp": "Б"}]}}
        path.write_text(json.dumps(legacy), encoding="utf-8")
        zone = Orange(name="Зона", subzone2_present=True, subzone4_present=True,
                      subzone7_present=True)
        fields = self.reopen(zone)
        self.assertEqual([cb.currentText() for cb in fields], ["А", "А", "Б"])
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), legacy)
        fields[1].setCurrentIndex(2)
        self.manager.scen_save()
        zone.subzone4_present = False
        fields = self.reopen(zone)
        fields[0].setCurrentIndex(0)
        self.manager.scen_save()
        zone.subzone4_present = True
        fields = self.reopen(zone)
        self.assertEqual([cb.currentText() for cb in fields], ["", "Б", "Б"])

    def test_sparse_lines_two_zones_and_equal_headers(self):
        files = [FileItem("Общее", f"{n}.mp3", "", 5, "") for n in (1, 2)]
        self.win.files_repo.file_list = files
        zones = [Orange(name=name, subzone2_present=True, subzone7_present=True)
                 for name in ("А", "Б")]
        fields = self.show_zones(*zones)
        for cb, index in zip(fields, [1, 2, 1, 1]):
            cb.setCurrentIndex(index)
        a, b = self.save_as("Две зоны")
        self.assertEqual(set(a["line_files"]), {"2", "7"})
        self.assertEqual(a["file_data"]["filename_esp"], "2.mp3")
        self.assertEqual(b["file_data"]["filename_esp"], "1.mp3")
        files[1].header = "Новое имя"
        fields = self.reopen(*zones)
        self.assertEqual([cb.currentIndex() for cb in fields], [1, 2, 1, 1])
        self.assertEqual(fields[1].currentText(), "Новое имя")

    def test_switching_scenarios_clears_absent_zones_and_keeps_missing_file(self):
        self.win.files_repo.file_list = [FileItem("Текст", "one.mp3", "", 5, "")]
        a = Orange(name="А", subzone1_present=True)
        b = Orange(name="Б", subzone5_present=True)
        fields = self.show_zones(a, b)
        fields[1].setCurrentIndex(1)
        self.save_as("Первый")
        self.show_zones(a)
        self.save_as("Второй")
        self.win.files_repo.file_list = [FileItem("Текст", "other.mp3", "", 5, "")]
        fields = self.reopen(a, b)
        self.assertIn("one.mp3", fields[1].currentText())
        self.win.scenario_listwidget.setCurrentRow(1)
        self.assertEqual([cb.currentIndex() for cb in fields], [0, 0])
        data = json.loads(Path(paths.scenario).read_text(encoding="utf-8"))
        self.assertEqual(data["Первый"]["ScenarioItems"][1]["line_files"]["5"]["filename"], "one.mp3")

    def test_playback_reader_sees_both_formats_including_esp_only(self):
        zone = Orange(name="А", subzone2_present=True, subzone7_present=True)
        self.win.files_repo.file_list = [FileItem("Текст", "one.mp3", "", 5, "")]
        fields = self.show_zones(zone)
        fields[1].setCurrentIndex(1)
        self.save_as("Только ESP")
        fields[0].setCurrentIndex(1)
        self.save_as("Оба")
        reader = ScenariosViewModel(self.win)
        scenes = reader.load_scenarios()
        esp = scenes["Только ESP"].ScenarioItems[0]
        self.assertIsNone(esp.file)
        self.assertIsNone(esp.line_files["2"])
        self.assertEqual(esp.line_files["7"]["filename"], "one.mp3")
        both = scenes["Оба"].ScenarioItems[0]
        self.assertEqual(both.file.filename, "one.mp3")
        self.assertEqual(both.file_esp_filename, "one.mp3")
        path = Path(paths.scenario)
        data = json.loads(path.read_text(encoding="utf-8"))
        del data["Оба"]["ScenarioItems"][0]["line_files"]
        path.write_text(json.dumps(data), encoding="utf-8")
        legacy = reader.load_scenarios()["Оба"].ScenarioItems[0]
        self.assertEqual(legacy.line_files["2"]["filename"], "one.mp3")
        self.assertEqual(legacy.line_files["7"]["filename"], "one.mp3")

    def test_add_new_scenario_preserves_previous_and_selects_empty_form(self):
        zone = Orange(name="А", subzone1_present=True, subzone3_present=True)
        fields = self.show_zones(zone)
        fields[1].setCurrentIndex(1)
        self.save_as("Первый")
        self.assertEqual(self.win.scenario_listwidget.currentItem().text(), "Первый")
        fields[0].setCurrentIndex(1)
        self.manager.add_scenario()
        self.assertEqual(self.win.scenario_listwidget.currentRow(), 1)
        self.assertEqual([cb.currentIndex() for cb in fields], [0, 0])
        self.win.scenario_listwidget.setCurrentRow(0)
        self.assertEqual([cb.currentIndex() for cb in fields], [1, 1])

    def test_manual_change_survives_edit_to_first_field(self):
        zone = Orange(subzone1_present=True, subzone3_present=True)
        self.win.files_repo.file_list = [FileItem(h, h + ".mp3", "", 5, "") for h in ("А", "Б")]
        fields = self.show_zones(zone)
        fields[1].setCurrentIndex(2)
        fields[0].setCurrentIndex(1)
        self.assertEqual([cb.currentIndex() for cb in fields], [1, 2])

    def test_browsing_legacy_scenarios_does_not_rewrite_them(self):
        path = Path(paths.scenario)
        data = {name: {"scenarioName": name, "ScenarioItems": [
            {"zone": "А", "file": "Старый", "file_esp": ""}
        ]} for name in ("Утро", "Вечер")}
        before = json.dumps(data).encode()
        path.write_bytes(before)
        zone = Orange(name="А", subzone2_present=True, subzone7_present=True)
        fields = self.reopen(zone)
        self.win.scenario_listwidget.setCurrentRow(1)
        self.assertEqual(path.read_bytes(), before)
        fields[0].setCurrentIndex(1)
        self.win.scenario_listwidget.setCurrentRow(0)
        saved = json.loads(path.read_bytes())
        self.assertEqual(saved["Утро"], data["Утро"])
        self.assertEqual(set(saved["Вечер"]["ScenarioItems"][0]["line_files"]), {"2", "7"})

    def test_failed_write_keeps_previous_scenarios(self):
        self.show_zones(Orange(subzone1_present=True))
        self.save_as("Тест")
        path = Path(paths.scenario)
        before = path.read_bytes()
        with patch("json.dump", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                self.manager.scen_save()
        self.assertEqual(path.read_bytes(), before)
