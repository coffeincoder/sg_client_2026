import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path


class TestInstallerUpdate(unittest.TestCase):
    def test_init_script_does_not_store_password_or_regenerate_reinstaller(self):
        project_root = Path(__file__).resolve().parents[1]
        init_script = (project_root / "sh/init1.sh").read_text(encoding="utf-8")

        self.assertNotIn("PASSWORD=", init_script)
        self.assertNotIn("sudo -S", init_script)
        self.assertIn("sudo -v", init_script)
        self.assertNotIn("cat > $REINSTALL_SCRIPT", init_script)
        self.assertIn('REINSTALL_SCRIPT="$TARGET_DIR/reinstall_ksb.sh"', init_script)
        self.assertIn("update_from_archive.sh", init_script)
        self.assertNotIn('unzip -o "$ZIP_FILE"', init_script)

    def test_legacy_init_script_does_not_store_password(self):
        project_root = Path(__file__).resolve().parents[1]
        legacy_script = (project_root / "sh/init.sh").read_text(encoding="utf-8")

        self.assertNotIn("PASSWORD=", legacy_script)
        self.assertNotIn("sudo -S", legacy_script)
        self.assertIn("sudo -v", legacy_script)
        self.assertIn("update_from_archive.sh", legacy_script)
        self.assertNotIn('unzip -o "$ZIP_FILE"', legacy_script)

    def test_reinstaller_uses_the_shared_update_script(self):
        project_root = Path(__file__).resolve().parents[1]
        reinstaller = (project_root / "reinstall_ksb.sh").read_text(encoding="utf-8")

        self.assertIn("update_from_archive.sh", reinstaller)
        self.assertNotIn("unzip -o", reinstaller)

    def test_update_script_preserves_operator_data_and_adds_missing_defaults(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            archive = root / "KSB_SG.zip"
            install_directory = root / "opt"
            project_root = Path(__file__).resolve().parents[1]
            update_script = project_root / "sh/update_from_archive.sh"

            # Создаём «новую версию программы» с её данными по умолчанию.
            with zipfile.ZipFile(archive, "w") as zip_file:
                zip_file.writestr("KSB_SG/bin/main", "new program")
                zip_file.writestr("KSB_SG/bin/res/json/zones.json", "release zones")
                zip_file.writestr("KSB_SG/bin/res/json/settings.json", "default settings")
                zip_file.writestr("KSB_SG/bin/res/yandex/mp3/alert.mp3", "release audio")
                zip_file.writestr("KSB_SG/bin/INI/grid.txt", "release grid")
                zip_file.writestr("KSB_SG/bin/logs/ksb.log", "release log")

            operator_data = {
                "res/json/zones.json": "operator zones",
                "res/yandex/mp3/alert.mp3": "operator audio",
                "INI/grid.txt": "operator grid",
                "logs/ksb.log": "operator log",
            }
            for relative_path, contents in operator_data.items():
                destination = install_directory / "KSB_SG/bin" / relative_path
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_text(contents, encoding="utf-8")

            subprocess.run(
                ["/bin/bash", str(update_script), str(archive), str(install_directory)],
                check=True,
                capture_output=True,
                text=True,
            )

            for relative_path, contents in operator_data.items():
                self.assertEqual(
                    (install_directory / "KSB_SG/bin" / relative_path).read_text(
                        encoding="utf-8"
                    ),
                    contents,
                )

            self.assertEqual(
                (
                    install_directory / "KSB_SG/bin/res/json/settings.json"
                ).read_text(encoding="utf-8"),
                "default settings",
            )
            self.assertEqual(
                (install_directory / "KSB_SG/bin/main").read_text(encoding="utf-8"),
                "new program",
            )

    def test_update_script_creates_a_clean_install(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            archive = root / "KSB_SG.zip"
            install_directory = root / "opt"
            project_root = Path(__file__).resolve().parents[1]
            update_script = project_root / "sh/update_from_archive.sh"

            with zipfile.ZipFile(archive, "w") as zip_file:
                zip_file.writestr("KSB_SG/bin/main", "new program")
                zip_file.writestr("KSB_SG/bin/res/json/zones.json", "[]")

            subprocess.run(
                ["/bin/bash", str(update_script), str(archive), str(install_directory)],
                check=True,
                capture_output=True,
                text=True,
            )

            self.assertEqual(
                (install_directory / "KSB_SG/bin/main").read_text(encoding="utf-8"),
                "new program",
            )
            self.assertEqual(
                (
                    install_directory / "KSB_SG/bin/res/json/zones.json"
                ).read_text(encoding="utf-8"),
                "[]",
            )
