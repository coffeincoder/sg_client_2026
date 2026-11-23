#!/bin/bash

set -euo pipefail

if [ "$#" -ne 2 ]; then
    echo "Использование: $0 <путь-к-KSB_SG.zip> <папка-назначения>" >&2
    exit 2
fi

ZIP_FILE="$1"
TARGET_ROOT="$2"

if [ ! -f "$ZIP_FILE" ]; then
    echo "Ошибка: архив не найден: $ZIP_FILE" >&2
    exit 1
fi

# Обновляем программу, но не заменяем данные конкретного оператора.
unzip -o "$ZIP_FILE" \
    -x "KSB_SG/bin/res/json/*" \
       "KSB_SG/bin/res/yandex/mp3/*" \
       "KSB_SG/bin/INI/grid.txt" \
       "KSB_SG/bin/logs/*" \
    -d "$TARGET_ROOT"

# Добавляем только отсутствующие файлы. -n никогда не заменяет существующие.
unzip -n "$ZIP_FILE" -d "$TARGET_ROOT"
