import json
import shutil
from pathlib import Path

from src.data.FileModel import FileItem


class TemplateFileInstallerError(RuntimeError):
    """Шаблонный набор нельзя безопасно установить."""


class TemplateFileInstaller:
    def __init__(self, template_root: Path, target_mp3_dir: Path, target_metadata_path: Path):
        self.template_root = Path(template_root)
        self.template_mp3_dir = self.template_root / "yandex" / "mp3"
        self.template_metadata_path = self.template_root / "json" / "data_scenaries.json"
        self.target_mp3_dir = Path(target_mp3_dir)
        self.target_metadata_path = Path(target_metadata_path)

    def install_missing(self) -> list[FileItem]:
        template_entries = self._read_entries(self.template_metadata_path)
        template_files = [FileItem.from_json(entry) for entry in template_entries]
        self._validate_template_audio(template_files)

        target_entries = self._read_target_entries()
        existing_filenames = {
            entry.get("filename") for entry in target_entries if entry.get("filename")
        }
        existing_audio_filenames = (
            {path.name for path in self.target_mp3_dir.iterdir() if path.is_file()}
            if self.target_mp3_dir.exists()
            else set()
        )
        files_to_install = [
            file_item
            for file_item in template_files
            if file_item.filename not in existing_filenames
            and file_item.filename not in existing_audio_filenames
        ]

        self.target_mp3_dir.mkdir(parents=True, exist_ok=True)
        self.target_metadata_path.parent.mkdir(parents=True, exist_ok=True)
        copied_paths = []
        try:
            for file_item in files_to_install:
                source = self.template_mp3_dir / file_item.filename
                target = self.target_mp3_dir / file_item.filename
                shutil.copy2(source, target)
                copied_paths.append(target)

            combined_entries = target_entries + [file_item.to_json() for file_item in files_to_install]
            self.target_metadata_path.write_text(
                json.dumps(combined_entries, ensure_ascii=False, indent=4), encoding="utf-8"
            )
        except OSError as error:
            for copied_path in copied_paths:
                copied_path.unlink(missing_ok=True)
            raise TemplateFileInstallerError(f"Не удалось скопировать шаблонные файлы: {error}") from error

        return files_to_install

    @staticmethod
    def _read_entries(path: Path) -> list[dict]:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise TemplateFileInstallerError(f"Не удалось прочитать шаблонные метаданные: {error}") from error
        if not isinstance(data, list):
            raise TemplateFileInstallerError("Шаблонные метаданные должны быть списком файлов")
        return data

    def _read_target_entries(self) -> list[dict]:
        if not self.target_metadata_path.exists():
            return []
        return self._read_entries(self.target_metadata_path)

    def _validate_template_audio(self, template_files: list[FileItem]) -> None:
        for file_item in template_files:
            source = self.template_mp3_dir / file_item.filename
            if not source.is_file():
                raise TemplateFileInstallerError(f"В шаблонном наборе отсутствует {file_item.filename}")
