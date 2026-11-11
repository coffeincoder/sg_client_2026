# Шаг 0: установщик не заменяет личные данные — план работ

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Цель:** при обновлении установщик `sh/init.sh` обновляет программу, но не заменяет личные данные оператора.

**Как:** строка 32 `init.sh` (одна команда `unzip -o`) заменяется двумя командами: первая обновляет всё,
кроме личных путей (`-x`), вторая распаковывает личные пути только если их ещё нет (`-n`). Программа не меняется.
Тест на Python собирает архив, выполняет **настоящие** строки из `init.sh` и проверяет результат.

**Инструменты:** bash, Info-ZIP `unzip`, Python `unittest` + `zipfile`.

**Дизайн:** `docs/superpowers/specs/2026-11-09-user-data-dir-design.md`, раздел 7 «Шаг 0» и раздел 11, шаг 0.
Полный переход данных в папку пользователя — **следующий, отдельный план**.

**Исполнитель:** владелец, в режиме обучения. Команды выполняются в терминале из папки `sg_client_2026`.

## Общие ограничения

- В `sh/init.sh` меняются только строки 31–32 (комментарий и команда распаковки). Остальное не трогать.
- Шаблоны личных путей — ровно эти: `'*res/json/*' '*res/yandex/mp3/*' '*INI/grid.txt'`.
- Своя ветка от `dev`: `fix/installer-keep-user-data` (`WORKFLOW.md`).
- В коммиты добавлять только перечисленные в задаче файлы. **Не коммитить** `res/json/scenario.json`
  и `res/json/zones.json` — это локальные изменения от запусков программы.
- Push — только после просмотра всего diff.
- Тесты запускать Python-ом проекта: `.venv/bin/python` (на Mac в PyCharm-терминале можно просто `python`).

## На что смотреть при проверке

1. **Раскладка архива может отличаться** (`res` в корне архива, в `bin/` или в `bin/_internal/` у PyInstaller 6) —
   шаблоны с `*` в начале должны срабатывать при любом префиксе. Тест: `test_update_keeps_operator_data_and_updates_program` (три префикса).
2. **У оператора есть только часть личных файлов** (например, `zones.json` есть, `scenario.json` нет) — недостающий
   берётся из архива, существующий не меняется. Тест: `test_missing_personal_file_is_added_existing_kept`.
3. **В архиве нет личных файлов совсем** (будущий «чистый» архив) — вторая команда завершается с кодом 11
   и пишет `caution: filename not matched`; установщик не прерывается (в `init.sh` нет `set -e`), программа обновлена.
   Тест: `test_archive_without_personal_files_still_updates_program`.
4. **Пробел в пути к папке установки** — кавычки в командах должны это выдержать. Тест: папки `KSB SG 0/1/2`.
5. **Файл оператора с тем же именем, что и в архиве** (mp3, `grid.txt`) — остаётся файл оператора.
   Тест: `same.mp3` и `grid.txt` в `test_update_keeps_operator_data_and_updates_program`.

---

### Task 1 — Задача 1: ветка и документы

**Файлы:**
- Добавить в git: `docs/superpowers/specs/2026-11-09-user-data-dir-design.md`
- Добавить в git: `docs/superpowers/plans/2026-11-10-installer-keep-user-data.md` (этот план)

- [ ] **Шаг 1: Перейти в проект и посмотреть состояние**

```bash
cd ~/Desktop/KSBprojects/sg_client_2026
git status
```
Ожидается: ветка `dev`; изменены `res/json/scenario.json` и `res/json/zones.json` (их не трогаем);
среди новых файлов — дизайн и этот план.

- [ ] **Шаг 2: Забрать свежий `dev` с GitHub**

```bash
git pull
```
Ожидается: `Already up to date.` или список новых коммитов. Если git спросит имя и токен — ввести.
Если появится ошибка про `local changes would be overwritten` — **остановиться** и разобрать вместе.

- [ ] **Шаг 3: Создать ветку**

```bash
git switch -c fix/installer-keep-user-data
```
Ожидается: `Switched to a new branch 'fix/installer-keep-user-data'`.

- [ ] **Шаг 4: Закоммитить только два документа**

```bash
git add docs/superpowers/specs/2026-11-09-user-data-dir-design.md docs/superpowers/plans/2026-11-10-installer-keep-user-data.md
git status
git commit -m "docs: дизайн и план — личные данные оператора отдельно от программы"
```
Перед коммитом в `git status` в разделе `Changes to be committed` должны быть **только эти два файла**.

- [ ] **Шаг 5: Проверить**

```bash
git log --oneline -2
```
Ожидается: сверху новый коммит `docs: дизайн и план…`, под ним `18aadfe Merge feature/orange-test-tone into dev`
(или более новый коммит из `dev`, если `git pull` что-то принёс).

---

### Task 2 — Задача 2: защитить личные данные в установщике

**Файлы:**
- Создать: `tests/test_init_unzip.py`
- Изменить: `sh/init.sh:31-32`

**Интерфейсы:**
- Тест читает из `sh/init.sh` все строки, которые начинаются с `unzip `, и выполняет их через `bash -c`
  с переменными окружения `ZIP_FILE` и `TARGET_DIR` — так же, как их выполняет установщик.

- [ ] **Шаг 1: Написать тест** — создать `tests/test_init_unzip.py`:

```python
"""Распаковка архива в sh/init.sh: программа обновляется, личные данные оператора — нет."""
import os
import shutil
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path

INIT_SH = Path(__file__).resolve().parent.parent / "sh" / "init.sh"
PATTERNS = "'*res/json/*' '*res/yandex/mp3/*' '*INI/grid.txt'"
EXPECTED_LINES = [
    'unzip -o "$ZIP_FILE" -d "$TARGET_DIR" -x ' + PATTERNS,
    'unzip -n "$ZIP_FILE" ' + PATTERNS + ' -d "$TARGET_DIR"',
]


def unzip_lines():
    """Строки init.sh, которые распаковывают архив."""
    text = INIT_SH.read_text(encoding="utf-8")
    return [line.strip() for line in text.splitlines() if line.strip().startswith("unzip ")]


def make_zip(zip_path, files):
    with zipfile.ZipFile(zip_path, "w") as z:
        for name, content in files.items():
            z.writestr(name, content)


def write_files(root, files):
    for name, content in files.items():
        path = Path(root, name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")


def read(root, name):
    return Path(root, name).read_text(encoding="utf-8")


def run_installer_unzip(zip_path, target):
    """Выполнить строки распаковки из init.sh так же, как их выполняет bash."""
    env = dict(os.environ, ZIP_FILE=str(zip_path), TARGET_DIR=str(target))
    for line in unzip_lines():
        subprocess.run(["bash", "-c", line], env=env, capture_output=True)


@unittest.skipUnless(shutil.which("unzip") and shutil.which("bash"), "нужны unzip и bash")
class TestInitUnzip(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.zip = self.tmp / "KSB_SG.zip"

    def release(self, prefix=""):
        """Архив новой версии: программа, иконка и личные файлы «по умолчанию»."""
        return {
            prefix + "main": "v2",
            prefix + "res/IMAGES/icon.png": "icon2",
            prefix + "res/json/zones.json": "DEFAULT",
            prefix + "res/json/scenario.json": "DEFAULT",
            prefix + "res/yandex/mp3/same.mp3": "DEFAULT",
            prefix + "INI/grid.txt": "2",
        }

    def test_installer_has_new_unzip_commands(self):
        self.assertEqual(unzip_lines(), EXPECTED_LINES)

    def test_update_keeps_operator_data_and_updates_program(self):
        for i, prefix in enumerate(("", "bin/", "bin/_internal/")):
            with self.subTest(prefix=prefix):
                target = self.tmp / f"KSB SG {i}"  # пробел в пути — специально
                make_zip(self.zip, self.release(prefix))
                write_files(target, {
                    prefix + "main": "v1",
                    prefix + "res/json/zones.json": "OPERATOR",
                    prefix + "res/yandex/mp3/same.mp3": "OPERATOR",
                    prefix + "INI/grid.txt": "5",
                })
                run_installer_unzip(self.zip, target)
                self.assertEqual(read(target, prefix + "main"), "v2")
                self.assertEqual(read(target, prefix + "res/IMAGES/icon.png"), "icon2")
                self.assertEqual(read(target, prefix + "res/json/zones.json"), "OPERATOR")
                self.assertEqual(read(target, prefix + "res/yandex/mp3/same.mp3"), "OPERATOR")
                self.assertEqual(read(target, prefix + "INI/grid.txt"), "5")

    def test_missing_personal_file_is_added_existing_kept(self):
        target = self.tmp / "KSB_SG"
        make_zip(self.zip, self.release("bin/"))
        write_files(target, {"bin/res/json/zones.json": "OPERATOR"})
        run_installer_unzip(self.zip, target)
        self.assertEqual(read(target, "bin/res/json/zones.json"), "OPERATOR")
        self.assertEqual(read(target, "bin/res/json/scenario.json"), "DEFAULT")

    def test_fresh_install_gets_everything_from_archive(self):
        target = self.tmp / "KSB_SG"
        make_zip(self.zip, self.release("bin/"))
        run_installer_unzip(self.zip, target)
        self.assertEqual(read(target, "bin/main"), "v2")
        self.assertEqual(read(target, "bin/res/json/zones.json"), "DEFAULT")
        self.assertEqual(read(target, "bin/INI/grid.txt"), "2")

    def test_archive_without_personal_files_still_updates_program(self):
        target = self.tmp / "KSB_SG"
        make_zip(self.zip, {"bin/main": "v2", "bin/res/IMAGES/icon.png": "icon2"})
        write_files(target, {"bin/main": "v1", "bin/res/json/zones.json": "OPERATOR"})
        run_installer_unzip(self.zip, target)
        self.assertEqual(read(target, "bin/main"), "v2")
        self.assertEqual(read(target, "bin/res/json/zones.json"), "OPERATOR")


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Шаг 2: Запустить тест и убедиться, что он падает**

```bash
.venv/bin/python -m unittest tests.test_init_unzip -v
```
Ожидается: `FAILED (failures=5)`. Падают `test_installer_has_new_unzip_commands`,
`test_missing_personal_file_is_added_existing_kept` и три варианта `test_update_keeps_operator_data_and_updates_program`
(в них `zones.json` оператора заменился на `DEFAULT` — это и есть сегодняшняя проблема).
Два теста проходят уже сейчас: новая установка и архив без личных файлов работают и со старой командой.

- [ ] **Шаг 3: Изменить `sh/init.sh`** — строки 31–32

Было:
```bash
# Разархивирование ZIP-архива в целевую директорию
unzip -o "$ZIP_FILE" -d "$TARGET_DIR"
```
Стало:
```bash
# Разархивирование ZIP-архива в целевую директорию.
# 1) Программу и общие файлы — обновить; личные данные оператора — пропустить.
unzip -o "$ZIP_FILE" -d "$TARGET_DIR" -x '*res/json/*' '*res/yandex/mp3/*' '*INI/grid.txt'
# 2) Личные данные — распаковать, только если их ещё нет (новая установка).
#    Код 11 и «caution: filename not matched» — норма, если таких файлов нет в архиве.
unzip -n "$ZIP_FILE" '*res/json/*' '*res/yandex/mp3/*' '*INI/grid.txt' -d "$TARGET_DIR"
```

- [ ] **Шаг 4: Запустить тест и убедиться, что он проходит**

```bash
.venv/bin/python -m unittest tests.test_init_unzip -v
```
Ожидается: `Ran 5 tests` и `OK`.

- [ ] **Шаг 5: Проверить синтаксис установщика и все тесты проекта**

```bash
bash -n sh/init.sh && echo "синтаксис OK"
QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest discover -s tests
```
Ожидается: `синтаксис OK`; `Ran 45 tests` (было 40, добавилось 5) и `OK`.

- [ ] **Шаг 6: Закоммитить**

```bash
git add tests/test_init_unzip.py sh/init.sh
git status
git commit -m "fix(installer): обновление не заменяет личные данные оператора (res/json, mp3, grid.txt)"
```
Перед коммитом в `Changes to be committed` — только `sh/init.sh` и `tests/test_init_unzip.py`.

---

### Task 3 — Задача 3: проверка и выпуск

- [ ] **Шаг 1: Посмотреть весь diff ветки**

```bash
git diff dev --stat
git diff dev -- sh/init.sh
```
Ожидается в `--stat`: 4 файла — дизайн, план, тест, `sh/init.sh`. В diff `init.sh` — только строки 31–32,
заменённые на 6 строк из задачи 2.

- [ ] **Шаг 2: Влить ветку в `dev`**

```bash
git switch dev
git pull
git merge --no-ff fix/installer-keep-user-data -m "merge: установщик не заменяет личные данные оператора"
```
Ожидается: `Merge made by the 'ort' strategy.` Если git сообщит о конфликте — **остановиться** и разобрать вместе.

- [ ] **Шаг 3: Тесты на `dev`**

```bash
QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest discover -s tests
```
Ожидается: `Ran 45 tests` и `OK`.

- [ ] **Шаг 4: Отправить на GitHub**

```bash
git log --oneline -4
git push origin dev
```
Ожидается в `git log`: сверху коммит слияния, под ним `fix(installer)…` и `docs: дизайн и план…`.
После push: строка вида `18aadfe..xxxxxxx  dev -> dev`; затем `git status -sb` показывает `## dev...origin/dev` без `ahead`.

- [ ] **Шаг 5: Сообщить Диме** (текст можно поправить)

> Дима, в `dev` обновлён `sh/init.sh`: при обновлении он больше не заменяет у оператора `res/json`,
> `res/yandex/mp3` и `INI/grid.txt` — зоны, список файлов, настройки, сценарии, расписание, записи.
> На новой установке всё как раньше: эти файлы берутся из архива. Для следующих обновлений, пожалуйста,
> используй `init.sh` из `dev`. Сообщения `caution: filename not matched` при установке — это нормально.

- [ ] **Шаг 6 (если есть доступ к Linux): тот же тест на Ubuntu**

```bash
python3 -m unittest tests.test_init_unzip -v
```
Ожидается: `Ran 5 tests` и `OK`. Проверка показана на macOS; на Linux стоит тот же Info-ZIP, но подтвердить стоит.
Можно попросить Диму запустить на его Ubuntu.
