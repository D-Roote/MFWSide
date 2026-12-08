"""Only temporary files are removed; live project/session data is never changed."""
import json
import os
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace
from unittest.mock import patch
import unittest

import test_runtime_lifecycle as fixtures
from app.storageManagement import (
    cleanup_storage, format_size, reset_settings_files, scan_storage, storage_groups,
)
from app.settingsUI import DEFAULT_MAA_CONFIG


class StorageManagementTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.user = self.root / "user"
        self.user.mkdir(parents=True)
        self.groups = storage_groups(self.user, self.root, self.root / "app", self.root / "resource")

    def put(self, name, data=b"1234567890"):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def scan(self):
        return scan_storage(self.groups, self.user)

    def test_declared_overlay_and_agent_paths_share_manual_and_exit_policy(self):
        from app.exitCleanup import cleanup_generated_files
        from app.paths import ApplicationPaths
        self.put("interface.json", json.dumps({
            "resource": [{"path": ["packs/base", "packs/extra", "packs/base"]}],
            "agent": {"child_exec": ".venv/Scripts/python.exe", "child_args": ["-u", "scripts/custom/main.py"]}
        }).encode())
        removable = [self.put(name) for name in (
            "packs/base/debug/old.log", "packs/extra/debug/old.png",
            "scripts/custom/__pycache__/main.pyc")]
        protected = [self.put(name) for name in (
            "packs/base/image/template.png", "packs/base/model/ocr.bin",
            "scripts/custom/main.py", "scripts/custom/accounts/saved.json",
            "scripts/custom/.venv/__pycache__/keep.pyc")]
        groups = storage_groups(self.user, self.root, self.root / "app", self.root / "resource")
        self.assertEqual(sum(item.removable_files for item in scan_storage(groups, self.user)), 3)
        result = cleanup_generated_files(ApplicationPaths(self.root, self.root / "app"))
        self.assertEqual(result.files, 3)
        self.assertTrue(all(not path.exists() for path in removable))
        self.assertTrue(all(path.exists() for path in protected))

    def test_external_and_development_paths_are_not_added(self):
        self.put("custom_python/pyvenv.cfg")
        self.put("interface.json", json.dumps({
            "resource": [{"path": ["../outside", ".cache/project", ".venv/package", "user/sessions/live/run"]}],
            "agent": [{"child_exec": "python", "child_args": ["../agent/main.py"]},
                      {"child_exec": "python", "child_args": ["custom_python/scripts/main.py"]}]
        }).encode())
        groups = storage_groups(self.user, self.root, self.root / "app", self.root / "resource")
        self.assertFalse(any(item.key.startswith("declared_") for item in groups))

    def test_generated_data_are_counted(self):
        for name in ("user/debug/maafw.log", "user/debug/maafw.bak.old.log",
                     "user/debug/error/shot.png", "app/__pycache__/main.cpython-310.pyc"):
            self.put(name)
        usage = {entry.group.key: entry for entry in self.scan()}
        self.assertEqual(usage["debug"].bytes, 30)
        self.assertEqual(usage["debug"].removable_bytes, 20)
        self.assertEqual(usage["app_cache"].bytes, 10)

    def test_content_labels_describe_the_record_not_its_folder_name(self):
        directory = self.user / "arbitrary-name"
        directory.mkdir()
        groups = storage_groups(self.user, self.root, self.root / "app", self.root / "resource")
        labels = {group.key: group.label for group in groups}
        self.assertEqual(labels["app_cache"], "Python 캐시")
        self.assertEqual(labels["resource_debug"], "작업 로그")
        self.assertEqual(labels["sessions"], "다중 실행 로그")
        self.assertEqual(labels["user_arbitrary-name"], "기타 실행 로그")
        self.assertFalse(any("arbitrary-name" in label or ".cache" in label for label in labels.values()))

    def test_development_cache_is_neither_inventoried_nor_deleted(self):
        protected = [self.put(name) for name in (".cache/test_diagnostics/python_fault_1.log", ".cache/suite.log",
                     "user/.cache/debug/keep.log", "app/.cache/__pycache__/keep.pyc",
                     "user/debug/.cache/keep.log")]
        groups = storage_groups(self.user, self.root, self.root / "app", self.root / "resource")
        self.assertFalse(any(group.key in {"test_logs", "dev_logs", "user_.cache"} for group in groups))
        self.assertEqual(sum(usage.bytes for usage in scan_storage(groups, self.user)), 0)
        self.assertEqual(cleanup_storage(scan_storage(groups, self.user), self.user).files, 0)
        self.assertTrue(all(path.exists() for path in protected))

    def test_resource_model_accounts_config_and_source_are_not_removed(self):
        protected = [self.put(name) for name in ("resource/image/test.png", "resource/model/ocr.bin",
                     "saved/account.json", "user/config/user_config.json", "app/main.py",
                     ".cache/MaaReroll/debug/example.log", ".git/test.log", ".venv/test.log")]
        log = self.put("user/sessions/instance/run/debug/maafw.log")
        config = self.put("user/sessions/instance/run/config/maa_option.json")
        report = cleanup_storage(self.scan(), self.user)
        self.assertEqual(report.files, 1)
        self.assertFalse(log.exists())
        self.assertTrue(config.exists())
        self.assertTrue(all(path.exists() for path in protected))

    def test_active_run_and_discovery_are_preserved(self):
        live = self.put(f"user/sessions/live/run/python_fault_{os.getpid()}.log")
        log = self.put("user/sessions/live/run/debug/maafw.log")
        discovery = self.put("user/sessions/discovery/debug/maafw.log")
        report = cleanup_storage(self.scan(), self.user)
        self.assertEqual(report.files, 0)
        self.assertTrue(live.exists() and log.exists() and discovery.exists())

    def test_prune_empty_log_descendants_only(self):
        from app.exitCleanup import cleanup_generated_files
        from app.paths import ApplicationPaths
        for automatic in (False, True):
            with self.subTest(automatic=automatic):
                log = self.put("user/debug/agents/ended/agent.log")
                empty = self.user / "debug" / "already-empty"
                empty.mkdir()
                saved = self.put("user/debug/keep/result.json")
                active = self.put(f"user/Sessions/live/run/python_fault_{os.getpid()}.log")
                active_folder = active.parent / "debug"
                active_folder.mkdir(exist_ok=True)
                source = self.root / "app/empty-package"
                source.mkdir(parents=True, exist_ok=True)
                if automatic:
                    report = cleanup_generated_files(ApplicationPaths(self.root, self.root / "app"))
                else:
                    groups = storage_groups(self.user, self.root, self.root / "app", self.root / "resource")
                    usages = scan_storage(groups, self.user)
                    self.assertTrue(next(u for u in usages if u.group.key == "debug").has_empty_log_folder)
                    report = cleanup_storage(usages, self.user)
                self.assertFalse(report.errors)
                self.assertEqual(report.folders, 3)
                self.assertFalse(log.parent.parent.exists())
                self.assertFalse(empty.exists())
                self.assertTrue((self.user / "debug").is_dir())
                self.assertTrue(saved.is_file())
                self.assertTrue(active_folder.is_dir())
                self.assertTrue(source.is_dir())

    def test_inactive_pid_run_can_be_cleaned(self):
        marker = self.put("user/sessions/old/run/python_fault_12345.log")
        self.put("user/sessions/old/run/debug/maafw.log")
        with patch("app.storageManagement.process_active", return_value=False):
            report = cleanup_storage(self.scan(), self.user)
        self.assertEqual(report.files, 2)
        self.assertFalse(marker.exists())

    def test_log_updated_after_scan_is_not_deleted(self):
        path = self.put("user/debug/old.log")
        usages = self.scan()
        future = time.time() + 3
        os.utime(path, (future, future))
        result = cleanup_storage(usages, self.user)
        self.assertTrue(path.exists())
        self.assertEqual(result.skipped, 1)

    def test_symlink_is_not_followed_or_deleted(self):
        target = self.put("outside/keep.log")
        link = self.user / "debug"
        try:
            link.symlink_to(target.parent, target_is_directory=True)
        except OSError:
            self.skipTest("Windows symlink creation is not permitted")
        report = cleanup_storage(self.scan(), self.user)
        self.assertEqual(report.files, 0)
        self.assertTrue(target.exists())
        self.assertTrue(link.is_symlink())

    def test_reparse_directory_is_skipped_without_following(self):
        path = self.put("user/debug/junction/keep.log")
        original = Path.lstat
        def lstat(candidate):
            if candidate == path.parent:
                return SimpleNamespace(st_mode=0o040755, st_file_attributes=0x400)
            return original(candidate)
        with patch.object(Path, "lstat", lstat):
            result = cleanup_storage(self.scan(), self.user)
        self.assertEqual(result.files, 0)
        self.assertTrue(path.exists())

    def test_reset_rolls_back_completed_writes_on_failure(self):
        from app.settingsUI import SettingsStore
        path = self.put("user/config/maa_config.json", b'{"custom": true}')
        original = SettingsStore._write_json
        def write(target, value):
            if target.name == "user_config.json":
                raise OSError("full disk")
            original(target, value)
        with patch.object(SettingsStore, "_write_json", side_effect=write), self.assertRaises(OSError):
            reset_settings_files(self.user, DEFAULT_MAA_CONFIG)
        self.assertEqual(path.read_bytes(), b'{"custom": true}')

    def test_missing_folders_and_cancel_are_safe(self):
        self.assertEqual(sum(usage.bytes for usage in self.scan()), 0)
        self.assertEqual(scan_storage(self.groups, self.user, lambda: True), [])
        self.assertEqual(cleanup_storage(self.scan(), self.user, lambda: True).files, 0)
        self.assertEqual(format_size(1024 ** 3), "1.0 GiB")

    def test_reset_only_application_config_files(self):
        saved = self.put("saved/account.json")
        resource = self.put("interface.json")
        self.put("user/config/user_config.json", b'{"tasks": ["custom"]}')
        reset_settings_files(self.user, DEFAULT_MAA_CONFIG)
        config = self.user / "config"
        self.assertEqual(json.loads((config / "user_config.json").read_text()), {})
        self.assertEqual(json.loads((config / "maa_config.json").read_text()), DEFAULT_MAA_CONFIG)
        self.assertTrue(saved.exists() and resource.exists())

    def test_permission_failure_is_reported_not_silenced(self):
        path = self.put("user/debug/old.log")
        usages = self.scan()
        with patch.object(Path, "unlink", side_effect=PermissionError("locked")):
            report = cleanup_storage(usages, self.user)
        self.assertEqual(report.files, 0)
        self.assertTrue(report.errors)
        self.assertTrue(path.exists())


if __name__ == "__main__":
    unittest.main()
