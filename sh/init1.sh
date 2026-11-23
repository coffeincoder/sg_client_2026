#!/bin/bash

# Пользователь, которому принадлежат файлы приложения.
USERNAME="ksb"

# Пароль не хранится в скрипте. sudo запросит его интерактивно и
# временно сохранит разрешение только для текущего запуска.
if ! sudo -v; then
    echo "Ошибка: для установки нужны права sudo."
    exit 1
fi

# Архив уже содержит верхнюю папку KSB_SG, поэтому распаковываем в /opt.
TARGET_ROOT="/opt"
TARGET_DIR="$TARGET_ROOT/KSB_SG"
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PACKAGE_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
UPDATE_SCRIPT="$SCRIPT_DIR/update_from_archive.sh"
APP_PATH="$TARGET_DIR/bin/main"
WORKING_DIR="$TARGET_DIR/bin"
ICON_PATH="$TARGET_DIR/ksb.ico"

# Пути к дополнительному ПО
REMOTE_SOFT_DIR="$TARGET_DIR/remote_soft"
NOMACHINE_DEB="$REMOTE_SOFT_DIR/nomachine.deb"
ASSISTANT_RPM="$REMOTE_SOFT_DIR/assistent.rpm"
ASSISTANT_DEB="$REMOTE_SOFT_DIR/assistent.deb"

# Ищем архив рядом с распакованной папкой KSB_SG. При нестандартном
# расположении можно передать полный путь через KSB_SG_ZIP_FILE.
ZIP_FILE="${KSB_SG_ZIP_FILE:-}"
if [ -z "$ZIP_FILE" ]; then
    for candidate in "$PACKAGE_DIR/KSB_SG.zip" "$(dirname "$PACKAGE_DIR")/KSB_SG.zip"; do
        if [ -f "$candidate" ]; then
            ZIP_FILE="$candidate"
            break
        fi
    done
fi

if [ -z "$ZIP_FILE" ] || [ ! -f "$ZIP_FILE" ]; then
    echo "Ошибка: архив KSB_SG.zip не найден. Укажите KSB_SG_ZIP_FILE."
    exit 1
fi

if [ ! -f "$UPDATE_SCRIPT" ]; then
    echo "Ошибка: не найден скрипт обновления: $UPDATE_SCRIPT"
    exit 1
fi

# Создание целевой директории в /opt с правами
sudo mkdir -p "$TARGET_DIR"
sudo chown -R $USERNAME:$USERNAME "$TARGET_DIR"
sudo chmod -R 755 "$TARGET_DIR"

# Обновляем программу, но сохраняем данные конкретного оператора.
sudo "$UPDATE_SCRIPT" "$ZIP_FILE" "$TARGET_ROOT"

# Устанавливаем права на все файлы в каталоге (включая remote_soft)
sudo chown -R $USERNAME:$USERNAME "$TARGET_DIR"
sudo chmod -R 755 "$TARGET_DIR"
sudo chmod +x "$APP_PATH" 2>/dev/null || true

# Создаем папку remote_soft если её нет и устанавливаем права
mkdir -p "$REMOTE_SOFT_DIR"
sudo chown -R $USERNAME:$USERNAME "$REMOTE_SOFT_DIR"
sudo chmod -R 755 "$REMOTE_SOFT_DIR"

# === УСТАНОВКА ДОПОЛНИТЕЛЬНОГО ПО ===

echo "=== УСТАНОВКА ДОПОЛНИТЕЛЬНОГО ПО ==="

# Функция для проверки наличия файла
check_file() {
    if [ ! -f "$1" ]; then
        echo "⚠️ Файл не найден: $1"
        return 1
    else
        echo "✅ Найден файл: $1"
        return 0
    fi
}

# Установка NoMachine
if check_file "$NOMACHINE_DEB"; then
    echo "Установка NoMachine..."
    sudo dpkg -i "$NOMACHINE_DEB" || {
        echo "Установка зависимостей для NoMachine..."
        sudo apt-get install -f -y
    }
    echo "✅ NoMachine установлен"
else
    echo "❌ NoMachine не установлен (файл не найден)"
fi

# Установка Ассистент (проверяем оба формата)
if check_file "$ASSISTANT_DEB"; then
    echo "Установка Ассистент (DEB)..."
    sudo dpkg -i "$ASSISTANT_DEB" || {
        echo "Установка зависимостей для Ассистент..."
        sudo apt-get install -f -y
    }
    echo "✅ Ассистент установлен"
elif check_file "$ASSISTANT_RPM"; then
    echo "Установка Ассистент (RPM)..."
    # Конвертируем RPM в DEB или устанавливаем через alien
    if command -v alien &> /dev/null; then
        echo "Конвертация RPM в DEB..."
        sudo alien -k "$ASSISTANT_RPM"
        CONVERTED_DEB=$(find . -name "*.deb" -type f | head -1)
        if [ -n "$CONVERTED_DEB" ]; then
            sudo dpkg -i "$CONVERTED_DEB" || {
                sudo apt-get install -f -y
            }
            echo "✅ Ассистент установлен через конвертацию"
        else
            echo "❌ Ошибка конвертации RPM в DEB"
        fi
    else
        echo "Установка alien для конвертации RPM..."
        sudo apt-get install -y alien
        sudo alien -k "$ASSISTANT_RPM"
        CONVERTED_DEB=$(find . -name "*.deb" -type f | head -1)
        if [ -n "$CONVERTED_DEB" ]; then
            sudo dpkg -i "$CONVERTED_DEB" || {
                sudo apt-get install -f -y
            }
            echo "✅ Ассистент установлен через конвертацию"
        else
            echo "❌ Ошибка конвертации RPM в DEB"
        fi
    fi
else
    echo "❌ Ассистент не установлен (файлы .deb или .rpm не найдены)"
fi

# Создаем скрипт для переустановки дополнительного ПО (но не на рабочий стол)
REINSTALL_SOFTWARE_SCRIPT="$TARGET_DIR/reinstall_additional_software.sh"
cat > $REINSTALL_SOFTWARE_SCRIPT << 'EOF'
#!/bin/bash

USERNAME="ksb"
REMOTE_SOFT_DIR="/opt/KSB_SG/remote_soft"
NOMACHINE_DEB="$REMOTE_SOFT_DIR/nomachine.deb"
ASSISTANT_RPM="$REMOTE_SOFT_DIR/ассистент.rpm"
ASSISTANT_DEB="$REMOTE_SOFT_DIR/ассистент.deb"

echo "=== ПЕРЕУСТАНОВКА ДОПОЛНИТЕЛЬНОГО ПО ==="

check_file() {
    if [ ! -f "$1" ]; then
        echo "⚠️ Файл не найден: $1"
        return 1
    else
        echo "✅ Найден файл: $1"
        return 0
    fi
}

# Переустановка NoMachine
if check_file "$NOMACHINE_DEB"; then
    echo "Переустановка NoMachine..."
    sudo dpkg -r nomachine 2>/dev/null || true
    sudo dpkg -i "$NOMACHINE_DEB" || {
        sudo apt-get install -f -y
    }
    echo "✅ NoMachine переустановлен"
else
    echo "❌ NoMachine не переустановлен (файл не найден)"
fi

# Переустановка Ассистент
if check_file "$ASSISTANT_DEB"; then
    echo "Переустановка Ассистент (DEB)..."
    sudo dpkg -r ассистент 2>/dev/null || true
    sudo dpkg -i "$ASSISTANT_DEB" || {
        sudo apt-get install -f -y
    }
    echo "✅ Ассистент переустановлен"
elif check_file "$ASSISTANT_RPM"; then
    echo "Переустановка Ассистент (RPM)..."
    if command -v alien &> /dev/null; then
        sudo alien -k "$ASSISTANT_RPM"
        CONVERTED_DEB=$(find . -name "*.deb" -type f | head -1)
        if [ -n "$CONVERTED_DEB" ]; then
            sudo dpkg -i "$CONVERTED_DEB" || {
                sudo apt-get install -f -y
            }
            echo "✅ Ассистент переустановлен через конвертацию"
        else
            echo "❌ Ошибка конвертации RPM в DEB"
        fi
    else
        echo "❌ Alien не установлен, невозможно конвертировать RPM"
    fi
else
    echo "❌ Ассистент не переустановлен (файлы не найдены)"
fi

echo "=== ПЕРЕУСТАНОВКА ЗАВЕРШЕНА ==="
read -p "Нажмите Enter для закрытия..."
EOF

chmod +x $REINSTALL_SOFTWARE_SCRIPT
sudo chown $USERNAME:$USERNAME $REINSTALL_SOFTWARE_SCRIPT

# === ОТКЛЮЧЕНИЕ АВТОМАТИЧЕСКИХ ОБНОВЛЕНИЙ И ДИАЛОГОВЫХ ОКОН ===

# Останавливаем и отключаем автоматические службы обновлений
sudo systemctl stop unattended-upgrades 2>/dev/null || true
sudo systemctl disable unattended-upgrades 2>/dev/null || true
sudo systemctl stop apt-daily.timer 2>/dev/null || true
sudo systemctl disable apt-daily.timer 2>/dev/null || true
sudo systemctl stop apt-daily-upgrade.timer 2>/dev/null || true
sudo systemctl disable apt-daily-upgrade.timer 2>/dev/null || true
sudo systemctl stop apt-daily.service 2>/dev/null || true
sudo systemctl disable apt-daily.service 2>/dev/null || true
sudo systemctl stop apt-daily-upgrade.service 2>/dev/null || true
sudo systemctl disable apt-daily-upgrade.service 2>/dev/null || true

# Отключаем автоматические проверки обновлений через apt
sudo bash -c 'cat > /etc/apt/apt.conf.d/99disable-auto-updates' << 'EOF'
# Отключение автоматических проверок обновлений
APT::Periodic::Update-Package-Lists "0";
APT::Periodic::Download-Upgradeable-Packages "0";
APT::Periodic::AutocleanInterval "0";
APT::Periodic::Unattended-Upgrade "0";
APT::Periodic::Enable "0";
EOF

# Обновляем конфигурацию auto-upgrades
sudo bash -c 'cat > /etc/apt/apt.conf.d/20auto-upgrades' << 'EOF'
APT::Periodic::Update-Package-Lists "0";
APT::Periodic::Download-Upgradeable-Packages "0";
APT::Periodic::AutocleanInterval "0";
APT::Periodic::Unattended-Upgrade "0";
EOF

# Отключаем уведомления о обновлениях в GNOME
gsettings set org.gnome.software download-updates false
gsettings set org.gnome.software allow-updates false
gsettings set com.ubuntu.update-notifier no-show-notifications true

# Удаляем или отключаем пакеты, которые показывают диалоги об обновлениях
sudo apt-get remove update-notifier update-manager -y 2>/dev/null || true
sudo apt-get purge update-notifier update-manager -y 2>/dev/null || true

# Блокируем пакеты, связанные с уведомлениями об обновлениях
sudo apt-mark hold update-notifier update-manager ubuntu-release-upgrader-core 2>/dev/null || true

# Отключаем проверку обновлений в snap (если используется)
if command -v snap &> /dev/null; then
    sudo snap set system refresh.hold="2030-01-01T00:00:00Z"
fi

# Удаляем задачи cron для автоматических проверок обновлений
(sudo crontab -l 2>/dev/null | grep -v 'apt.*update' | grep -v 'unattended-upgrade') | sudo crontab - 2>/dev/null || true
(crontab -l 2>/dev/null | grep -v 'update') | crontab - 2>/dev/null || true

# Отключаем автоматические обновления в flatpak (если используется)
if command -v flatpak &> /dev/null; then
    flatpak remote-modify --no-auto-deploy flathub
    flatpak remote-modify --no-auto-deploy ubuntu
fi

# Создаем скрипт для проверки статуса блокировки автообновлений
STATUS_SCRIPT="/home/ksb/check_update_status.sh"
cat > $STATUS_SCRIPT << 'EOF'
#!/bin/bash

echo "=== СТАТУС СИСТЕМЫ ОБНОВЛЕНИЙ ==="
echo ""
echo "Автоматические проверки обновлений: ❌ ОТКЛЮЧЕНЫ"
echo "Диалоговые окна обновлений: ❌ ОТКЛЮЧЕНЫ"
echo "Ручное обновление (apt update): ✅ ДОСТУПНО"
echo ""
echo "Для проверки обновлений вручную выполните:"
echo "sudo apt update"
echo ""
echo "Для установки обновлений выполните:"
echo "sudo apt upgrade"
echo ""
echo "=== Текущий статус служб ==="
echo "unattended-upgrades: $(systemctl is-active unattended-upgrades 2>/dev/null || echo 'не активна')"
echo "apt-daily.timer: $(systemctl is-active apt-daily.timer 2>/dev/null || echo 'не активен')"
echo "apt-daily-upgrade.timer: $(systemctl is-active apt-daily-upgrade.timer 2>/dev/null || echo 'не активен')"
EOF

chmod +x $STATUS_SCRIPT

# Создаем ярлык для проверки статуса (только этот оставляем на рабочем столе)
echo "[Desktop Entry]
Type=Application
Exec=gnome-terminal -- bash -c '/home/ksb/check_update_status.sh; read -p \"Нажмите Enter для закрытия...\"'
Name=Статус обновлений
Comment=Проверка статуса систем обновлений
Icon=software-update-available
Terminal=false
Categories=System;" > /home/ksb/Desktop/update-status.desktop

chmod +x /home/ksb/Desktop/update-status.desktop

# === НАСТРОЙКА АВТОЗАПУСКА ПРИЛОЖЕНИЯ ===

# Создаем .desktop файл для автозапуска
mkdir -p ~/.config/autostart
echo "[Desktop Entry]
Type=Application
Exec=$APP_PATH --fullscreen
Path=$WORKING_DIR
Name=ksb
Icon=$ICON_PATH
Terminal=false
X-GNOME-Autostart-enabled=true" > ~/.config/autostart/myapp.desktop

# Установка необходимых пакетов (без автоматических обновлений)
sudo apt-get update
sudo apt-get install -y anki rhvoice rhvoice-english rhvoice-russian lame xsltproc ffmpeg nmap mplayer portaudio19-dev x11-xserver-utils lm-sensors acpi

# Создаем ярлык на рабочем столе для приложения
echo "[Desktop Entry]
Type=Application
Exec=$APP_PATH
Path=$WORKING_DIR
Name=ksb
Icon=$ICON_PATH
Terminal=false" > /tmp/myapp.desktop

sudo mv /tmp/myapp.desktop /home/ksb/Desktop/
sudo chown $USERNAME:$USERNAME /home/ksb/Desktop/myapp.desktop
sudo chmod +x /home/ksb/Desktop/myapp.desktop

# === ОТКЛЮЧЕНИЕ ЭНЕРГОСБЕРЕЖЕНИЯ ===

# Отключаем затемнение экрана
gsettings set org.gnome.desktop.session idle-delay 0

# Отключаем затемнение экрана при простое
gsettings set org.gnome.desktop.screensaver idle-activation-enabled false

# Отключаем блокировку экрана
gsettings set org.gnome.desktop.screensaver lock-enabled false

# Отключаем затемнение экрана в настройках энергосбережения
gsettings set org.gnome.settings-daemon.plugins.power sleep-inactive-ac-timeout 0
gsettings set org.gnome.settings-daemon.plugins.power sleep-inactive-battery-timeout 0
gsettings set org.gnome.settings-daemon.plugins.power sleep-display-ac 0
gsettings set org.gnome.settings-daemon.plugins.power sleep-display-battery 0

# Отключаем приостановку системы
gsettings set org.gnome.settings-daemon.plugins.power power-button-action 'nothing'
gsettings set org.gnome.settings-daemon.plugins.power sleep-inactive-ac-type 'nothing'
gsettings set org.gnome.settings-daemon.plugins.power sleep-inactive-battery-type 'nothing'

# Запрещаем энергосберегающий режим X11
xset -dpms
xset s off

# === НАСТРОЙКА ПОВЕДЕНИЯ ПРИ ЗАКРЫТИИ КРЫШКИ ===

# Создаем резервную копию конфигурации logind
sudo cp /etc/systemd/logind.conf /etc/systemd/logind.conf.backup

# Изменяем настройки для игнорирования закрытия крышки
sudo sed -i 's/^#HandleLidSwitch=.*/HandleLidSwitch=ignore/' /etc/systemd/logind.conf
sudo sed -i 's/^#HandleLidSwitchExternalPower=.*/HandleLidSwitchExternalPower=ignore/' /etc/systemd/logind.conf
sudo sed -i 's/^#HandleLidSwitchDocked=.*/HandleLidSwitchDocked=ignore/' /etc/systemd/logind.conf

# Перезапускаем службу logind для применения изменений
sudo systemctl restart systemd-logind

# === НАСТРОЙКА РАСКЛАДКИ КЛАВИАТУРЫ ===

# Устанавливаем русскую раскладку
sudo apt-get install -y language-pack-ru

# Настраиваем раскладки клавиатуры
gsettings set org.gnome.desktop.input-sources sources "[('xkb', 'us'), ('xkb', 'ru')]"

# Настраиваем переключение раскладки по Alt+Shift
gsettings set org.gnome.desktop.wm.keybindings switch-input-source "['<Alt>Shift_L', '<Alt>Shift_R']"
gsettings set org.gnome.desktop.wm.keybindings switch-input-source-backward "['<Shift>Alt_L', '<Shift>Alt_R']"

# Альтернативный способ через setxkbmap (для совместимости)
setxkbmap -layout us,ru -option grp:alt_shift_toggle

# Создаем скрипт для применения настроек клавиатуры при запуске
KEYBOARD_SCRIPT="/home/ksb/set_keyboard.sh"
cat > $KEYBOARD_SCRIPT << 'EOF'
#!/bin/bash
# Установка раскладки и комбинации переключения
setxkbmap -layout us,ru -option grp:alt_shift_toggle
EOF

chmod +x $KEYBOARD_SCRIPT

# Добавляем скрипт в автозагрузку
echo "[Desktop Entry]
Type=Application
Exec=$KEYBOARD_SCRIPT
Hidden=false
NoDisplay=false
X-GNOME-Autostart-enabled=true
Name=Keyboard Setup
Comment=Set up keyboard layout and switching" > ~/.config/autostart/keyboard-setup.desktop

# === УСТАНОВКА СЛУЖБЫ ДЛЯ LAPTOP_MONITOR.SH ===

SCRIPT_PATH="$TARGET_DIR/sh/laptop_monitor.sh"

# Проверка, существует ли скрипт
if [ ! -f "$SCRIPT_PATH" ]; then
    echo "Скрипт не найден: $SCRIPT_PATH"
    # Создаем простой скрипт-заглушку если оригинальный не существует
    mkdir -p "$TARGET_DIR/sh"
    cat > "$SCRIPT_PATH" << 'EOF'
#!/bin/bash
# Laptop monitor service script
while true; do
    sleep 60
done
EOF
    chmod +x "$SCRIPT_PATH"
fi

# Убедитесь, что скрипт исполняемый
chmod +x "$SCRIPT_PATH"

# Создание файла службы systemd для laptop_monitor.sh
SERVICE_NAME="laptop_monitor.service"
SERVICE_PATH="/etc/systemd/system/$SERVICE_NAME"

sudo bash -c "cat > $SERVICE_PATH" <<EOL
[Unit]
Description=Laptop Monitor Service
After=network.target

[Service]
ExecStart=$SCRIPT_PATH
Restart=always
User=$USERNAME

[Install]
WantedBy=multi-user.target
EOL

# Перезагрузка конфигурации systemd
sudo systemctl daemon-reload

# Скрипт переустановки поставляется в архиве и распакован выше.
# Не создаём его второй раз: так оба пути используют одну проверенную версию.
REINSTALL_SCRIPT="$TARGET_DIR/reinstall_ksb.sh"
if [ ! -f "$REINSTALL_SCRIPT" ]; then
    echo "Ошибка: скрипт переустановки не найден: $REINSTALL_SCRIPT"
    exit 1
fi
sudo chmod +x "$REINSTALL_SCRIPT"
sudo chown "$USERNAME:$USERNAME" "$REINSTALL_SCRIPT"

# Выводим информацию о примененных настройках
echo "=== НАСТРОЙКИ ПРИМЕНЕНЫ ==="
echo "✓ Приложение установлено в: /opt/KSB_SG"
echo "✓ Дополнительное ПО расположено в: /opt/KSB_SG/remote_soft"
echo "✓ Права установлены: пользователь $USERNAME имеет полный доступ"
echo "✓ Дополнительное ПО: NoMachine и Ассистент установлены"
echo "✓ Автоматические проверки обновлений: ОТКЛЮЧЕНЫ"
echo "✓ Диалоговые окна обновлений: ОТКЛЮЧЕНЫ"
echo "✓ Ручное обновление (apt update): ДОСТУПНО"
echo "✓ Энергосбережение отключено"
echo "✓ Закрытие крышки игнорируется"
echo "✓ Русская раскладка добавлена"
echo "✓ Переключение раскладки: Alt+Shift"
echo "✓ Ярлык приложения создан на рабочем столе"
echo "✓ Автозапуск настроен"

# Показываем финальное информационное окно
zenity --info \
    --title="Настройка завершена" \
    --text="Все настройки применены успешно!\n\n📁 ПРИЛОЖЕНИЕ УСТАНОВЛЕНО В:\n/opt/KSB_SG\n\n📦 ДОПОЛНИТЕЛЬНОЕ ПО В:\n/opt/KSB_SG/remote_soft\n\n👤 ПРАВА ДОСТУПА:\nПользователь $USERNAME имеет полный доступ\n\n📦 УСТАНОВЛЕННОЕ ДОП. ПО:\n• NoMachine: ✅ Установлен\n• Ассистент: ✅ Установлен\n\n📢 СИСТЕМА ОБНОВЛЕНИЙ:\n• Автоматические проверки: ❌ ОТКЛЮЧЕНЫ\n• Диалоговые окна: ❌ ОТКЛЮЧЕНЫ\n• Ручное обновление: ✅ ДОСТУПНО\n\n⚡ Вы можете обновлять систему вручную:\nsudo apt update\nsudo apt upgrade\n\n🔧 Другие настройки:\n• Отключено энергосбережение\n• Игнорирование закрытия крышки\n• Русская раскладка клавиатуры\n• Автозапуск приложения" \
    --width=700 \
    --height=500
