"""Inference selection survives UI settings and precedes model initialization."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(ROOT))
from app.pg_init import normalize_program_config
from app.runtime import AppRuntime
from app.settingsUI import SettingsStore


class CPUOptionTests(unittest.TestCase):
    def test_normalize(self):
        self.assertEqual(normalize_program_config(None)["inference_provider"], "auto")
        self.assertEqual(normalize_program_config({"inference_provider": "cpu"})["inference_provider"], "cpu")
        self.assertEqual(normalize_program_config({"inference_provider": "invalid"})["inference_provider"], "auto")

    def test_settings_persist(self):
        with tempfile.TemporaryDirectory() as directory:
            store = SettingsStore(Path(directory) / "settings.json")
            config = store.load()
            self.assertEqual(config["program"]["inference_provider"], "auto")
            config["program"]["inference_provider"] = "cpu"
            store.save(config)
            self.assertEqual(store.load()["program"]["inference_provider"], "cpu")

    def check_resource(self, provider, available=True):
        runtime = AppRuntime.__new__(AppRuntime)
        runtime.interface_missing = False
        runtime._resource_loaded = False
        runtime.resource = None
        runtime.interface_path = ROOT / "interface.json"
        runtime.resource_config = {"path": ["assets/resources"]}
        runtime._inference_provider = provider
        runtime.log_sink = SimpleNamespace(_emit=lambda message: None)
        calls = []
        resource = MagicMock(loaded=True)
        resource.use_cpu.side_effect = lambda: (calls.append("cpu") or available)
        resource.post_bundle.side_effect = lambda path: (
            calls.append("load") or SimpleNamespace(wait=lambda: SimpleNamespace(succeeded=True))
        )
        with patch("app.runtime.Resource", return_value=resource):
            ok, _message = runtime._load_resource()
        return ok, calls

    def test_cpu_before_load(self):
        self.assertEqual(self.check_resource("cpu"), (True, ["cpu", "load"]))

    def test_auto_unchanged(self):
        self.assertEqual(self.check_resource("auto"), (True, ["load"]))

    def test_cpu_failure_no_silent_gpu_fallback(self):
        self.assertEqual(self.check_resource("cpu", False), (False, ["cpu"]))

    def test_ui_and_execution_snapshot(self):
        import test_runtime_lifecycle as fixture
        fixture.UILifecycleTests.setUpClass()
        window_fixture = fixture.UILifecycleTests()
        try:
            with patch("app.settingsUI.WindowsStartupRegistration.is_enabled", return_value=False):
                window_fixture.setUp(existing_settings=False)
            panel = window_fixture.window.settings_panel
            panel.inference_combo.setCurrentIndex(panel.inference_combo.findData("cpu"))
            self.assertEqual(panel.config["program"]["inference_provider"], "cpu")
            self.assertEqual(panel.program_settings()["inference_provider"], "cpu")
            self.assertEqual(panel.store.load()["program"]["inference_provider"], "cpu")
        finally:
            window_fixture.doCleanups()


if __name__ == "__main__":
    unittest.main()
