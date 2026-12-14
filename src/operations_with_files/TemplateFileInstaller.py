import json
import os
import shutil
import tempfile
from pathlib import Path

from src.data.FileModel import FileItem


DEFAULT_TEMPLATE_FILENAMES = frozenset(
    {
        "fg40479ПроизводитсяпроверкасистемыоповещенияЗамерьтеуровенгром.mp3",
        "fg95722ВниманиеЭкстремальныепогодныеусловияОставайтесьвздании.mp3",
        "fg84665ВниманиеУгрозатерактаПокиньтезданиенемедленноСледуйте.mp3",
        "fg71971ВниманиеУтечкахимикатовСрочнопокиньтезданиеПрикройте.mp3",
        "fg52741ВниманиеОпасностьобрушенияВсемвыйтииззданияДвигайтес.mp3",
    }
)


class TemplateFileInstallerError(RuntimeError):
    """Шаблонный набор нельзя безопасно установить."""


class TemplateFileInstaller:
    def __init__(
        self,
        template_root: Path,
        target_mp3_dir: Path,
        target_metadata_path: Path,
        expected_filenames: frozenset[str] | None = None,
    ):
        self.template_root = Path(template_root)
        self.template_mp3_dir = self.template_root / "yandex" / "mp3"
        self.template_metadata_path = self.template_root / "json" / "data_scenaries.json"
        self.target_mp3_dir = Path(target_mp3_dir)
        self.target_metadata_path = Path(target_metadata_path)
        self.expected_filenames = expected_filenames

    def install_missing(self) -> list[FileItem]:
        template_entries = self._read_entries(self.template_metadata_path)
        template_files = self._to_file_items(template_entries)
        self._validate_template_set(template_files)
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

        target_mp3_dir_existed = self.target_mp3_dir.exists()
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
            self._write_metadata_atomically(combined_entries)
        except OSError as error:
            for copied_path in copied_paths:
                copied_path.unlink(missing_ok=True)
            if not target_mp3_dir_existed and self.target_mp3_dir.exists():
                try:
                    self.target_mp3_dir.rmdir()
                except OSError:
                    pass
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
        if any(not isinstance(entry, dict) for entry in data):
            raise TemplateFileInstallerError("Каждая запись метаданных должна быть объектом")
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

    def _validate_template_set(self, template_files: list[FileItem]) -> None:
        filenames = [file_item.filename for file_item in template_files]
        if any(
            not isinstance(filename, str)
            or not filename.strip()
            or Path(filename).name != filename
            or "\\" in filename
            for filename in filenames
        ):
            raise TemplateFileInstallerError("В шаблонных метаданных указано некорректное имя MP3")
        if len(filenames) != len(set(filenames)):
            raise TemplateFileInstallerError("В шаблонных метаданных повторяется имя MP3")
        if self.expected_filenames is None:
            return
        if set(filenames) != self.expected_filenames:
            raise TemplateFileInstallerError("Состав шаблонного набора не соответствует поставке КСБ")

    @staticmethod
    def _to_file_items(entries: list[dict]) -> list[FileItem]:
        try:
            return [FileItem.from_json(entry) for entry in entries]
        except (AttributeError, TypeError, ValueError) as error:
            raise TemplateFileInstallerError(f"Некорректная запись шаблонных метаданных: {error}") from error

    def _write_metadata_atomically(self, entries: list[dict]) -> None:
        temporary_path = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=self.target_metadata_path.parent,
                prefix=f".{self.target_metadata_path.name}.",
                suffix=".tmp",
                delete=False,
            ) as temporary_file:
                json.dump(entries, temporary_file, ensure_ascii=False, indent=4)
                temporary_file.flush()
                os.fsync(temporary_file.fileno())
                temporary_path = Path(temporary_file.name)
            temporary_path.replace(self.target_metadata_path)
        except OSError:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)
            raise
