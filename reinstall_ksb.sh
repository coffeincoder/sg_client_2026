#!/bin/bash

set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
UPDATE_SCRIPT="$SCRIPT_DIR/sh/update_from_archive.sh"
ZIP_FILE="/home/ksb/KSB_SG.zip"

echo "Переустановка KSB_SG из архива..."

if [ -f "$ZIP_FILE" ]; then
    echo "Найден архив KSB_SG.zip"

    if [ ! -f "$UPDATE_SCRIPT" ]; then
        echo "Ошибка: не найден $UPDATE_SCRIPT"
        exit 1
    fi

    sudo "$UPDATE_SCRIPT" "$ZIP_FILE" /opt

    sudo chown -R ksb:ksb /opt/KSB_SG
    sudo chmod -R 755 /opt/KSB_SG
    sudo chmod +x /opt/KSB_SG/bin/main 2>/dev/null || true
    echo "Приложение переустановлено в /opt/KSB_SG"
else
    echo "Ошибка: архив KSB_SG.zip не найден в /home/ksb/"
    exit 1
fi
