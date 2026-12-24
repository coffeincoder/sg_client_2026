"""Подготовка данных для одного Orange без сетевых запросов."""

import json
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath
from typing import Optional

from src.data.ZoneModel import Orange


@dataclass(frozen=True)
class ScenarioTransfer:
    map_json: bytes
    audio_files: tuple[Path, ...]


def build_scenario_map(zone: Orange, line_files: dict) -> list[dict]:
    """Сформировать записи map.json по физическим номерам линий."""
    entries = []
    for number in range(1, 9):
        ref = line_files.get(str(number))
        # У скрытой линии может сохраниться старый выбор в scenario.json.
        if ref is None or not getattr(zone, f"subzone{number}_present"):
            continue
        filename = ref.get("filename") if isinstance(ref, dict) else None
        # PureWindowsPath распознаёт оба разделителя пути и буквы дисков.
        if (not isinstance(filename, str) or "\x00" in filename
                or PureWindowsPath(filename).name != filename
                or PureWindowsPath(filename).suffix.lower() != ".mp3"):
            raise ValueError(f"Зона «{zone.name}», линия {number}. Выберите MP3-файл заново.")
        entries.append({"file": filename, "line": number})
    return entries


def prepare_scenario_transfer(
    zone: Orange, line_files: dict, audio_dir: Path
) -> Optional[ScenarioTransfer]:
    """Подготовить карту и уникальные MP3 для зоны. Пустую зону пропускаем."""
    entries = build_scenario_map(zone, line_files)
    if not entries:
        return None

    # Сохраняем каждое назначение в карте, повторения убираем только у файлов.
    names = dict.fromkeys(entry["file"] for entry in entries)
    audio_files = tuple(Path(audio_dir) / name for name in names)
    for path in audio_files:
        if path.is_symlink():
            raise ValueError(f"Зона «{zone.name}». Вместо файла {path.name} найдена ссылка.")
        if not path.is_file():
            raise FileNotFoundError(f"Зона «{zone.name}». Не найден файл {path.name}.")

    return ScenarioTransfer(json.dumps(entries, ensure_ascii=False).encode("utf-8"), audio_files)
