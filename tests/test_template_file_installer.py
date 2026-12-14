import json
import tempfile
import unittest
from pathlib import Path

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

    def test_install_missing_copies_audio_and_metadata_to_empty_operator_data(self):
        """Удаление копирования MP3 или JSON-записей должно сломать этот тест."""
        self.assertIsNotNone(TemplateFileInstaller, "нужен локальный загрузчик шаблонов")
        installer = TemplateFileInstaller(
            self.template_root,
            self.target_mp3_dir,
            self.target_metadata_path,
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
        )

        with self.assertRaises(TemplateFileInstallerError):
            installer.install_missing()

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


if __name__ == "__main__":
    unittest.main()
