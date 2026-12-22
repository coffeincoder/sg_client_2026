# src/data/ScenarioItemModel.py
from dataclasses import dataclass, field
from typing import Optional


def _read_lines(data):
    """Для группы без индивидуальных назначений читаем старый общий файл."""
    metadata = data.get("file_data") or {}
    zone = data.get("zone_data") or {}
    lines = dict(data.get("line_files") or {})
    for first, header, filename in (
        (1, data.get("file"), metadata.get("filename")),
        (5, data.get("file_esp"), metadata.get("filename_esp")),
    ):
        group = range(first, first + 4)
        # Даже явно пустое поле важнее старого группового значения.
        if not (header or filename) or any(str(n) in lines for n in group):
            continue
        present = [n for n in group if zone.get(f"subzone{n}_present")]
        for number in present or group:
            lines[str(number)] = {"header": header or "", "filename": filename or ""}
    return lines


@dataclass
class ScenarioItemModel:
    zone: str
    file: str = ""
    file_esp: str = ""  # Может быть пустым
    # Ключ — физический номер линии в JSON. None — оператор очистил поле.
    line_files: dict[str, Optional[dict[str, str]]] = field(default_factory=dict)

    def __str__(self):
        return f"{self.zone}: {self.file} | ESP: {self.file_esp}"

    def to_dict(self):
        return {
            "zone": self.zone,
            "file": self.file,
            "file_esp": self.file_esp,
            "line_files": self.line_files,
        }

    @classmethod
    def from_dict(cls, data: dict):
        return cls(
            zone=data.get("zone", ""),
            file=data.get("file", ""),
            file_esp=data.get("file_esp", ""),
            line_files=_read_lines(data),
        )

    def to_record(self, zone_data, files_by_name, previous):
        """Обновить видимые линии и сохранить поля для двухисточникового плеера."""
        old = self.from_dict(previous)
        # У старых сценариев без снимка зоны известны лишь две группы.
        # Не придумываем назначения для отсутствующих линий.
        old_zone = previous.get("zone_data") or {}
        explicit = previous.get("line_files") or {}
        hidden = {n: ref for n, ref in old.line_files.items()
                  if n in explicit or old_zone.get(f"subzone{n}_present")}
        merged = {**hidden, **self.line_files}
        old_metadata = previous.get("file_data") or {}

        def first_visible(start, old_header, old_filename):
            for n in range(start, start + 4):
                if str(n) in self.line_files:
                    return self.line_files[str(n)] or {}
            if old_header and not old_filename:
                old_filename = next((f.filename for f in files_by_name.values()
                                     if f.header == old_header), None)
            return {"header": old_header, "filename": old_filename}

        main = first_visible(1, old.file, old_metadata.get("filename"))
        esp = first_visible(5, old.file_esp, old_metadata.get("filename_esp"))
        audio = files_by_name.get(main.get("filename"))
        metadata = None
        if audio:
            # FileItem.to_json() возвращает сам __dict__ объекта из каталога.
            metadata = dict(audio.to_json())
        elif main.get("filename") and main["filename"] == old_metadata.get("filename"):
            metadata = dict(old_metadata)
        if metadata is not None:
            metadata["filename_esp"] = esp.get("filename") or None
        return {
            **previous,
            "zone": self.zone,
            "zone_data": zone_data,
            "line_files": merged,
            "file": main.get("header", ""),
            "file_esp": esp.get("header", ""),
            "file_data": metadata,
        }
