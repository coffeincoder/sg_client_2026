"""Загрузка одного сценария на один Orange без запуска звука."""

import hashlib
import json
import socket
from io import BytesIO
from typing import BinaryIO, Optional

import paths
from src.operations_with_scenarios.scenario_transfer import ScenarioTransfer

BLOCK_SIZE = 64 * 1024


class ScenarioUploadError(Exception):
    """Orange не подтвердил загрузку сценария."""


def _send_json(sock: socket.socket, message: dict):
    sock.sendall(json.dumps(message, ensure_ascii=False).encode("utf-8") + b"\n")


def _send_file(sock: socket.socket, name: str, source: BinaryIO):
    # Считаем размер и контрольную сумму, не загружая весь MP3 в память.
    digest = hashlib.sha256()
    for block in iter(lambda: source.read(BLOCK_SIZE), b""):
        digest.update(block)
    size = source.tell()
    if not size:
        raise ScenarioUploadError(f"Файл {name} пуст.")
    _send_json(sock, {"filename": name, "filesize": size, "crc": digest.hexdigest()})

    source.seek(0)
    remaining = size
    while remaining:
        block = source.read(min(remaining, BLOCK_SIZE))
        if not block:
            raise ScenarioUploadError(f"Файл {name} изменился при отправке.")
        sock.sendall(block)
        remaining -= len(block)


def send_scenario(ip: str, transfer: ScenarioTransfer, *, timeout: float, port: Optional[int] = None):
    """Дождаться подтверждения записи. Вызывать вне потока интерфейса."""
    if port is None:
        port = paths.get_tcp_port()
    command = {"command": "load_scenario", "version": 1, "audio_count": len(transfer.audio_files)}
    with socket.create_connection((ip, port), timeout=timeout) as sock, sock.makefile("rb") as replies:
        _send_json(sock, command)
        # Старый сервер закрывает соединение после Wrong command без перевода строки.
        reply = replies.readline(128)
        if reply == b"Wrong command":
            raise ScenarioUploadError("Эта версия Orange не поддерживает загрузку сценариев.")
        if reply != b"ready\n":
            raise ScenarioUploadError("Orange не подтвердил готовность принять сценарий.")

        for path in transfer.audio_files:
            with path.open("rb") as audio:
                _send_file(sock, path.name, audio)
        _send_file(sock, "map.json", BytesIO(transfer.map_json))
        if replies.readline(128) != b"stored\n":
            raise ScenarioUploadError("Orange не подтвердил сохранение сценария.")
