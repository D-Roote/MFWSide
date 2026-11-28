"""Apply one process-wide MaaFW logging policy without changing native preferences."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock

from maa.tasker import Tasker
from maa.toolkit import Toolkit


_init_lock = Lock()


def _read_options(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def read_user_setting(user_dir):
    config = _read_options(Path(user_dir) / "config" / "maa_config.json")
    general = config.get("general")
    return isinstance(general, dict) and general.get("maa_logging") is True


def initialize_toolkit(user_dir, enabled, defaults=None):
    user_dir = Path(user_dir)
    options_path = user_dir / "config" / "maa_option.json"
    options = dict(defaults or {})
    options.update(logging=enabled, save_on_error=enabled)
    with _init_lock:
        if not enabled:
            if not Tasker.set_log_dir("") or not Tasker.set_save_on_error(False):
                return False
        if options_path.exists():
            # Toolkit gives an existing option file precedence over its defaults.
            # Use a temporary copy of the effective options so it never opens the
            # project's file log using a stale logging=true preference.
            options.update(_read_options(options_path))
            options.update(logging=False, save_on_error=enabled)
            with TemporaryDirectory(prefix="mfwside-toolkit-") as temporary:
                initialized = Toolkit.init_option(temporary, options)
        else:
            initialized = Toolkit.init_option(str(user_dir), options)
        if not initialized:
            return False
        return Tasker.set_log_dir(str(user_dir / "debug") if enabled else "") and Tasker.set_save_on_error(enabled)
