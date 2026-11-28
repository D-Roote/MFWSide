"""Cover the process-wide MaaFW policy and the settings persisted for restart."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import test_runtime_lifecycle as fixtures
from app.agentRuntime import agent_environment
from app.maaLogging import initialize_toolkit, read_user_setting
from app.monitoring import MonitoringService


class MaaLoggingTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.user = Path(directory.name)

    def test_fresh_worker_defaults_override_snapshot(self):
        defaults = {"logging": True, "save_on_error": True, "draw_quality": 71}
        with patch("app.maaLogging.Toolkit.init_option", return_value=True) as init, \
                patch("app.maaLogging.Tasker.set_log_dir", return_value=True) as log_dir, \
                patch("app.maaLogging.Tasker.set_save_on_error", return_value=True) as errors:
            self.assertTrue(initialize_toolkit(self.user, False, defaults))
        init.assert_called_once_with(str(self.user), {
            "logging": False, "save_on_error": False, "draw_quality": 71,
        })
        self.assertTrue(defaults["logging"])
        self.assertEqual([call.args for call in log_dir.call_args_list], [("",), ("",)])
        self.assertEqual([call.args for call in errors.call_args_list], [(False,), (False,)])

    def test_monitoring_preserves_native_file_and_restores_diagnostics(self):
        path = self.user / "config" / "maa_option.json"
        path.parent.mkdir()
        original = '{"logging": true,"save_on_error":false,"save_draw":true,"draw_quality":72}'
        path.write_text(original, encoding="utf-8")
        for enabled in (False, True):
            with self.subTest(enabled=enabled), \
                    patch("app.maaLogging.Toolkit.init_option", return_value=True) as init, \
                    patch("app.maaLogging.Tasker.set_log_dir", return_value=True) as log_dir, \
                    patch("app.maaLogging.Tasker.set_save_on_error", return_value=True) as errors:
                service = MonitoringService({}, {}, self.user, maa_logging=enabled)
                service._init_toolkit()
                service._init_toolkit()
                init.assert_called_once()
                folder, config = init.call_args.args
                self.assertNotEqual(Path(folder), self.user)
                self.assertEqual(config, {
                    "logging": False, "save_on_error": enabled, "save_draw": True, "draw_quality": 72,
                })
                self.assertEqual(log_dir.call_args.args, (str(self.user / "debug") if enabled else "",))
                self.assertEqual(errors.call_args.args, (enabled,))
                self.assertEqual(path.read_text(encoding="utf-8"), original)

    def test_agent_environment_is_local_to_the_child(self):
        with patch.dict("os.environ", {"MFWSIDE_MAAFW_LOGGING": "inherited"}), \
                patch("app.agentRuntime.Library.version", return_value="v5.12.3"):
            off = agent_environment({}, {}, {}, maa_logging=False)
            on = agent_environment({}, {}, {}, maa_logging=True)
            inherited = agent_environment({}, {}, {})
        self.assertEqual(off["MFWSIDE_MAAFW_LOGGING"], "0")
        self.assertEqual(on["MFWSIDE_MAAFW_LOGGING"], "1")
        self.assertEqual(inherited["MFWSIDE_MAAFW_LOGGING"], "inherited")


class MaaLoggingSettingsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.UILifecycleTests.setUpClass()

    def test_settings_persist_without_switching_the_running_process(self):
        fixture = fixtures.UILifecycleTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp(existing_settings=False)
        window = fixture.window
        window.runtime.maa_logging = False
        settings = window.settings_panel
        box = settings.maa_logging_checkbox
        self.assertFalse(settings.maa_logging_enabled())
        self.assertFalse(read_user_setting(window.runtime.user_dir))
        management = settings._section_widgets["management"].layout()
        position = management.indexOf(box.parentWidget())
        self.assertGreaterEqual(position, 0)
        self.assertEqual(position + 1, management.indexOf(settings.auto_cleanup_row))
        box.setChecked(True)
        self.assertTrue(settings.maa_logging_enabled())
        self.assertTrue(read_user_setting(window.runtime.user_dir))
        self.assertFalse(window.multi_execution_snapshot(include_tasks=False)["maa_logging"])
        self.assertFalse(window.monitor.service.maa_logging)
        config = json.loads((window.runtime.user_dir / "config" / "maa_config.json").read_text(encoding="utf-8"))
        self.assertIs(config["general"]["maa_logging"], True)
