"""Автопоиск с той же настройкой порта, что и команды Orange."""

import subprocess

import paths


def search_zone_ips() -> list[str]:
    port = paths.get_tcp_port()
    try:
        result = subprocess.run(
            ["bash", "src/SCAN.sh", str(port)], capture_output=True, text=True, check=True
        )
    except (OSError, subprocess.CalledProcessError) as error:
        raise OSError("Не удалось выполнить поиск зон. Проверьте наличие Bash, SCAN.sh и nmap.") from error
    return result.stdout.splitlines()
