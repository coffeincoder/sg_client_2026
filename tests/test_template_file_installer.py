import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PyQt5.QtWidgets import QMessageBox

import paths
from src.data.FileModel import FileItem
from src.ui.root.MainWindow import MainWindow
from src.viewmodel.files_viewmodel import FilesViewModel

try:
    from src.operations_with_files.TemplateFileInstaller import (
        TemplateFileInstaller,
        TemplateFileInstallerError,
    )
except ModuleNotFoundError:
    TemplateFileInstaller = None
    TemplateFileInstallerError = None


def _template_entry(filename: str) -> dict:
    return {
        "header": f"Шаблон {filename}",
        "filename": filename,
        "text": f"Текст {filename}",
        "duration": 3,
        "create_date": "01.01.2026  12:00",
        "current_voice": "fg",
        "tag": 0,
        "yandex_file": False,
        "recognized_file": False,
    }


class TestTemplateFileInstaller(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.template_root = self.root / "templates"
        self.template_mp3_dir = self.template_root / "yandex" / "mp3"
        self.target_mp3_dir = self.root / "operator" / "yandex" / "mp3"
        self.target_metadata_path = self.root / "operator" / "json" / "data_scenaries.json"

        self.template_mp3_dir.mkdir(parents=True)
        self.target_metadata_path.parent.mkdir(parents=True)
        self.target_metadata_path.write_text("[]", encoding="utf-8")

        self.entries = [_template_entry("first.mp3"), _template_entry("second.mp3")]
        (self.template_root / "json").mkdir()
        (self.template_root / "json" / "data_scenaries.json").write_text(
            json.dumps(self.entries, ensure_ascii=False), encoding="utf-8"
        )
        (self.template_mp3_dir / "first.mp3").write_bytes(b"first template audio")
        (self.template_mp3_dir / "second.mp3").write_bytes(b"second template audio")

    def tearDown(self):
        self.temp_dir.cleanup()

    def _assert_controlled_install_error(self, installer):
        try:
            installer.install_missing()
        except TemplateFileInstallerError:
            return
        except Exception as error:
            self.fail(f"ожидалась понятная ошибка загрузчика, а получено {type(error).__name__}: {error}")
        self.fail("повреждённый набор не был отклонён")

    def test_install_missing_copies_audio_and_metadata_to_empty_operator_data(self):
        """Удаление копирования MP3 или JSON-записей должно сломать этот тест."""
        self.assertIsNotNone(TemplateFileInstaller, "нужен локальный загрузчик шаблонов")
        installer = TemplateFileInstaller(
            self.template_root,
            self.target_mp3_dir,
            self.target_metadata_path,
            expected_filenames=frozenset({"first.mp3", "second.mp3"}),
        )

        installed = installer.install_missing()

        self.assertEqual([file_item.filename for file_item in installed], ["first.mp3", "second.mp3"])
        self.assertEqual((self.target_mp3_dir / "first.mp3").read_bytes(), b"first template audio")
        self.assertEqual((self.target_mp3_dir / "second.mp3").read_bytes(), b"second template audio")
        metadata = json.loads(self.target_metadata_path.read_text(encoding="utf-8"))
        self.assertEqual([entry["filename"] for entry in metadata], ["first.mp3", "second.mp3"])

    def test_install_missing_preserves_operator_file_and_metadata_with_same_filename(self):
        """Возврат к перезаписи или дублированию данных оператора должен сломать тест."""
        self.target_mp3_dir.mkdir(parents=True)
        (self.target_mp3_dir / "first.mp3").write_bytes(b"operator audio")
        operator_entry = _template_entry("second.mp3")
        operator_entry["text"] = "Текст оператора"
        self.target_metadata_path.write_text(
            json.dumps([operator_entry], ensure_ascii=False), encoding="utf-8"
        )

        installed = TemplateFileInstaller(
            self.template_root,
            self.target_mp3_dir,
            self.target_metadata_path,
        ).install_missing()

        self.assertEqual(installed, [])
        self.assertEqual((self.target_mp3_dir / "first.mp3").read_bytes(), b"operator audio")
        metadata = json.loads(self.target_metadata_path.read_text(encoding="utf-8"))
        self.assertEqual(metadata, [operator_entry])
        self.assertFalse((self.target_mp3_dir / "second.mp3").exists())

    def test_install_missing_rejects_incomplete_template_set_without_changing_operator_data(self):
        """Копирование до проверки всего набора оставит оператору неполный комплект."""
        self.assertIsNotNone(TemplateFileInstallerError, "нужна понятная ошибка повреждённого набора")
        (self.template_mp3_dir / "second.mp3").unlink()
        metadata_before = self.target_metadata_path.read_text(encoding="utf-8")

        installer = TemplateFileInstaller(
            self.template_root,
            self.target_mp3_dir,
            self.target_metadata_path,
            expected_filenames=frozenset({"first.mp3", "second.mp3"}),
        )

        with self.assertRaises(TemplateFileInstallerError):
            installer.install_missing()

        self.assertEqual(self.target_metadata_path.read_text(encoding="utf-8"), metadata_before)
        self.assertFalse(self.target_mp3_dir.exists())

    def test_install_missing_rejects_template_set_with_unexpected_filename(self):
        """Пять файлов с неверным составом не должны считаться шаблонным набором КСБ."""
        unexpected_name = "unexpected.mp3"
        original_name = self.entries[-1]["filename"]
        (self.template_mp3_dir / original_name).rename(self.template_mp3_dir / unexpected_name)
        self.entries[-1]["filename"] = unexpected_name
        (self.template_root / "json" / "data_scenaries.json").write_text(
            json.dumps(self.entries, ensure_ascii=False), encoding="utf-8"
        )

        installer = TemplateFileInstaller(
            self.template_root,
            self.target_mp3_dir,
            self.target_metadata_path,
            expected_filenames=frozenset({"first.mp3", "second.mp3"}),
        )

        self._assert_controlled_install_error(installer)
        self.assertEqual(self.target_metadata_path.read_text(encoding="utf-8"), "[]")
        self.assertFalse(self.target_mp3_dir.exists())

    def test_install_missing_rejects_invalid_metadata_entry_with_controlled_error(self):
        """Повреждённый JSON не должен обрушить окно необработанным исключением."""
        self.target_metadata_path.write_text(json.dumps(["not-an-object"]), encoding="utf-8")
        installer = TemplateFileInstaller(
            self.template_root,
            self.target_mp3_dir,
            self.target_metadata_path,
        )

        self._assert_controlled_install_error(installer)
        self.assertEqual(
            self.target_metadata_path.read_text(encoding="utf-8"),
            json.dumps(["not-an-object"]),
        )

    def test_install_missing_rejects_template_entry_without_filename(self):
        """Запись без имени MP3 должна давать понятную ошибку до любых копирований."""
        self.entries[0]["filename"] = None
        (self.template_root / "json" / "data_scenaries.json").write_text(
            json.dumps(self.entries, ensure_ascii=False), encoding="utf-8"
        )
        installer = TemplateFileInstaller(
            self.template_root,
            self.target_mp3_dir,
            self.target_metadata_path,
        )

        self._assert_controlled_install_error(installer)
        self.assertEqual(self.target_metadata_path.read_text(encoding="utf-8"), "[]")
        self.assertFalse(self.target_mp3_dir.exists())

    def test_install_missing_rejects_duplicate_template_filenames(self):
        """Повторное имя MP3 не должно создать дублирующиеся метаданные."""
        self.entries.append(_template_entry("first.mp3"))
        (self.template_root / "json" / "data_scenaries.json").write_text(
            json.dumps(self.entries, ensure_ascii=False), encoding="utf-8"
        )
        installer = TemplateFileInstaller(
            self.template_root,
            self.target_mp3_dir,
            self.target_metadata_path,
            expected_filenames=frozenset({"first.mp3", "second.mp3"}),
        )

        self._assert_controlled_install_error(installer)
        self.assertEqual(self.target_metadata_path.read_text(encoding="utf-8"), "[]")
        self.assertFalse(self.target_mp3_dir.exists())

    def test_install_missing_keeps_metadata_when_atomic_replace_fails(self):
        """Сбой замены JSON не должен повредить старые метаданные оператора."""
        metadata_before = self.target_metadata_path.read_text(encoding="utf-8")
        installer = TemplateFileInstaller(
            self.template_root,
            self.target_mp3_dir,
            self.target_metadata_path,
        )

        with patch.object(Path, "replace", side_effect=OSError("disk error")):
            self._assert_controlled_install_error(installer)

        self.assertEqual(self.target_metadata_path.read_text(encoding="utf-8"), metadata_before)
        self.assertFalse(self.target_mp3_dir.exists())

    def test_bundled_template_set_has_five_described_audio_files(self):
        """Удаление MP3 или рассинхронизация JSON с ресурсами должна сломать тест."""
        project_root = Path(__file__).resolve().parents[1]
        template_root = project_root / "res" / "templates"
        metadata_path = template_root / "json" / "data_scenaries.json"
        self.assertTrue(metadata_path.is_file(), "в поставке нужен JSON шаблонных файлов")

        entries = json.loads(metadata_path.read_text(encoding="utf-8"))

        self.assertEqual(len(entries), 5)
        for entry in entries:
            filename = entry["filename"]
            self.assertTrue(
                (template_root / "yandex" / "mp3" / filename).is_file(),
                f"для шаблона {filename} отсутствует MP3",
            )

    def test_files_viewmodel_installs_templates_and_refreshes_file_cards(self):
        """Удаление перечитывания репозитория или обновления списка должно сломать тест."""

        class _ProgressIndicator:
            def stopIndicate(self):
                pass

        class _FileListWidget:
            def __init__(self):
                self.updated_with = None

            def update_file_list(self, file_list, grid_size):
                self.updated_with = (file_list, grid_size)

        class _FilesRepository:
            def __init__(self, metadata_path):
                self.metadata_path = metadata_path
                self.file_list = []
                self.get_calls = 0

            def get(self):
                self.get_calls += 1
                entries = json.loads(self.metadata_path.read_text(encoding="utf-8"))
                self.file_list = [FileItem.from_json(entry) for entry in entries]
                return self.file_list

        class _View:
            def __init__(self, repository):
                self.files_repo = repository
                self.FILE_LIST = []
                self.grid_size = 80
                self.progress_indicator = _ProgressIndicator()
                self.file_list_widget = _FileListWidget()

        repository = _FilesRepository(self.target_metadata_path)
        view = _View(repository)
        view_model = FilesViewModel(view)
        self.assertTrue(
            hasattr(view_model, "install_local_templates"),
            "FilesViewModel должен уметь загрузить локальные шаблоны",
        )

        with (
            patch.object(paths, "templates_dir", str(self.template_root), create=True),
            patch.object(paths, "mp3_files", str(self.target_mp3_dir)),
            patch.object(paths, "data_scenaries_json", str(self.target_metadata_path)),
            patch("src.viewmodel.files_viewmodel.DEFAULT_TEMPLATE_FILENAMES", frozenset({"first.mp3", "second.mp3"})),
        ):
            installed = view_model.install_local_templates()

        self.assertEqual([file_item.filename for file_item in installed], ["first.mp3", "second.mp3"])
        self.assertEqual(repository.get_calls, 1)
        self.assertEqual([file_item.filename for file_item in view.FILE_LIST], ["first.mp3", "second.mp3"])
        self.assertEqual(view.file_list_widget.updated_with[1], 80)

    def test_empty_startup_confirmation_loads_local_templates(self):
        """Возврат к сетевой загрузке или пропуск обновления должен сломать тест."""

        class _FileListWidget:
            def rowCount(self):
                return 0

        class _Files:
            def __init__(self):
                self.calls = 0

            def install_local_templates(self):
                self.calls += 1
                return [FileItem.from_json(self_entry) for self_entry in self.entries]

            entries = [_template_entry("first.mp3"), _template_entry("second.mp3")]

        class _Window:
            def __init__(self):
                self.file_list_widget = _FileListWidget()
                self.vm = type("VM", (), {"files": _Files()})()

        window = _Window()
        self.assertTrue(
            hasattr(MainWindow, "_offer_local_templates_if_empty"),
            "стартовое окно должно предлагать локальные шаблоны",
        )

        with (
            patch("src.ui.root.MainWindow.QMessageBox.question", return_value=QMessageBox.Yes),
            patch("src.ui.root.MainWindow.QMessageBox.information") as information,
        ):
            MainWindow._offer_local_templates_if_empty(window)

        self.assertEqual(window.vm.files.calls, 1)
        self.assertIn("2", information.call_args.args[2])

    def test_empty_startup_decline_does_not_load_templates(self):
        class _FileListWidget:
            def rowCount(self):
                return 0

        class _Files:
            def __init__(self):
                self.calls = 0

            def install_local_templates(self):
                self.calls += 1
                return []

        class _Window:
            def __init__(self):
                self.file_list_widget = _FileListWidget()
                self.vm = type("VM", (), {"files": _Files()})()

        window = _Window()
        self.assertTrue(
            hasattr(MainWindow, "_offer_local_templates_if_empty"),
            "стартовое окно должно предлагать локальные шаблоны",
        )
        with patch("src.ui.root.MainWindow.QMessageBox.question", return_value=QMessageBox.No):
            MainWindow._offer_local_templates_if_empty(window)

        self.assertEqual(window.vm.files.calls, 0)

    def test_empty_startup_shows_error_when_template_set_is_invalid(self):
        class _FileListWidget:
            def rowCount(self):
                return 0

        class _Files:
            def install_local_templates(self):
                raise TemplateFileInstallerError("Нет одного MP3")

        class _Window:
            def __init__(self):
                self.file_list_widget = _FileListWidget()
                self.vm = type("VM", (), {"files": _Files()})()

        self.assertTrue(
            hasattr(MainWindow, "_offer_local_templates_if_empty"),
            "стартовое окно должно обрабатывать ошибку локального набора",
        )
        with (
            patch("src.ui.root.MainWindow.QMessageBox.question", return_value=QMessageBox.Yes),
            patch("src.ui.root.MainWindow.QMessageBox.information") as information,
        ):
            MainWindow._offer_local_templates_if_empty(_Window())

        self.assertIn("Нет одного MP3", information.call_args.args[2])


if __name__ == "__main__":
    unittest.main()
