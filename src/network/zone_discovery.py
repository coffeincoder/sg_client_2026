"""Автопоиск с той же настройкой порта, что и команды Orange."""

import subprocess
from pathlib import Path

import paths


def search_zone_ips() -> list[str]:
    port = paths.get_tcp_port()
    script = Path("src/SCAN.sh")
    try:
        # При частичном обновлении старый скрипт проигнорирует переданный порт.
        if port != paths.DEFAULT_TCP_PORT and b"KSB_TCP_PORT_V1" not in script.read_bytes():
            raise ValueError("Для выбранного порта обновите src/SCAN.sh вместе с клиентом.")
        result = subprocess.run(
            ["bash", str(script), str(port)], capture_output=True, text=True, check=True
        )
    except (OSError, subprocess.CalledProcessError) as error:
        raise OSError("Не удалось выполнить поиск зон. Проверьте наличие Bash, SCAN.sh и nmap.") from error
    return result.stdout.splitlines()
