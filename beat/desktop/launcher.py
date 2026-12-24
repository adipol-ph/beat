"""Adds BEAT to the desktop's app menu."""

from importlib.resources import files
import os
from pathlib import Path
import sys

APP_ID = "beat-pulsar"

ENTRY = """[Desktop Entry]
Type=Application
Name=BEAT
Comment=Measure the spin of a model pulsar
Exec="{python}" -m beat.desktop
Icon={icon}
Terminal=false
Categories=Education;
"""


def launcher_path() -> Path:
    """Return where the current user's menu entry belongs."""
    data_home = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    return data_home / "applications" / f"{APP_ID}.desktop"


def is_in_menu() -> bool:
    """Return whether the app menu has an entry, from `install_launcher` or from the installer."""
    return launcher_path().exists() or Path(f"/usr/share/applications/{APP_ID}.desktop").exists()


def install_launcher() -> Path:
    """Write the menu entry for the current user and return its path."""
    entry = launcher_path()
    entry.parent.mkdir(parents=True, exist_ok=True)
    entry.write_text(ENTRY.format(python=sys.executable, icon=files("beat.desktop") / "icon.svg"))
    return entry
