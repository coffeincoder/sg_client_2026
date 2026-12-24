import json
import tempfile
import unittest
from pathlib import Path

from src.data.ZoneModel import Orange
from src.operations_with_scenarios.scenario_transfer import build_scenario_map, prepare_scenario_transfer


class TestScenarioMap(unittest.TestCase):
    def test_sparse_lines_keep_numbers_and_repeat_the_filename(self):
        zone = Orange(subzone2_present=True, subzone5_present=True, subzone8_present=True)
        lines = {
            "8": {"filename": "вход.mp3", "header": "Объявление"},
            "2": {"filename": "вход.mp3", "header": "Объявление"},
            "5": {"filename": "pause.mp3", "header": "Объявление"},
        }
        self.assertEqual(build_scenario_map(zone, lines), [
            {"file": "вход.mp3", "line": 2},
            {"file": "pause.mp3", "line": 5},
            {"file": "вход.mp3", "line": 8},
        ])

    def test_hidden_and_cleared_lines_do_not_play(self):
        zone = Orange(subzone1_present=True, subzone4=True, subzone6_present=True)
        lines = {"1": None, "4": {"filename": "old.mp3"}, "6": {"filename": "esp.mp3"}}
        self.assertEqual(build_scenario_map(zone, lines), [{"file": "esp.mp3", "line": 6}])
        self.assertEqual(lines["4"]["filename"], "old.mp3")

    def test_header_alone_is_not_a_filename(self):
        zone = Orange(subzone7_present=True)
        with self.assertRaisesRegex(ValueError, "7"):
            build_scenario_map(zone, {"7": {"header": "Обед"}})

    def test_only_local_mp3_names_are_allowed(self):
        zone = Orange(subzone1_present=True)
        for name in ("../other.mp3", r"C:\temp\other.mp3", "/tmp/a.mp3", "map.json", "", None):
            with self.subTest(name=name), self.assertRaises(ValueError):
                build_scenario_map(zone, {"1": {"filename": name}})


class TestScenarioTransfer(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.audio_dir = Path(directory)
        self.speech = self.audio_dir / "Объявление.mp3"
        self.speech.touch()
        self.zone = Orange(subzone2_present=True, subzone5_present=True, subzone8_present=True)

    def test_three_assignments_only_require_two_local_files(self):
        pause = self.audio_dir / "pause.mp3"
        pause.touch()
        lines = {"2": {"filename": self.speech.name}, "5": {"filename": pause.name},
                 "8": {"filename": self.speech.name}}
        transfer = prepare_scenario_transfer(self.zone, lines, self.audio_dir)
        self.assertEqual(transfer.audio_files, (self.speech, pause))
        self.assertEqual(json.loads(transfer.map_json.decode("utf-8")), [
            {"file": "Объявление.mp3", "line": 2},
            {"file": "pause.mp3", "line": 5},
            {"file": "Объявление.mp3", "line": 8},
        ])

    def test_zone_with_no_assignments_is_skipped(self):
        self.assertIsNone(prepare_scenario_transfer(self.zone, {"5": None}, self.audio_dir))

    def test_missing_file_prevents_partial_transfer(self):
        lines = {"2": {"filename": self.speech.name}, "8": {"filename": "missing.mp3"}}
        with self.assertRaisesRegex(FileNotFoundError, "missing.mp3"):
            prepare_scenario_transfer(self.zone, lines, self.audio_dir)

    def test_link_to_another_file_is_not_sent(self):
        (self.audio_dir / "link.mp3").symlink_to(self.speech)
        with self.assertRaises(ValueError):
            prepare_scenario_transfer(self.zone, {"2": {"filename": "link.mp3"}}, self.audio_dir)
