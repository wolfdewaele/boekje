"""Device-local files: stay on this computer, not in the shared app folder."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LEGACY_DIR = ROOT / "data"


def local_dir() -> Path:
    # On the family website each signed-in person gets their own temp folder.
    from boekje import cloud

    hosted = cloud.folder()
    if hosted is not None:
        return hosted
    override = os.environ.get("BOEKJE_HOME")
    if override:
        path = Path(override)
    elif sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
        path = Path(base) / "Boekje" if base else Path.home() / "AppData" / "Local" / "Boekje"
    elif sys.platform == "darwin":
        path = Path.home() / "Library" / "Application Support" / "Boekje"
    else:
        xdg = os.environ.get("XDG_CONFIG_HOME")
        path = Path(xdg) / "boekje" if xdg else Path.home() / ".config" / "boekje"
    path.mkdir(parents=True, exist_ok=True)
    _migrate_legacy(path)
    return path


def categories_path() -> Path:
    return local_dir() / "categories.json"


def settings_path() -> Path:
    return local_dir() / "settings.json"


def lookups_path() -> Path:
    return local_dir() / "lookups.json"


def secrets_path() -> Path:
    return local_dir() / "secrets.json"


def _migrate_legacy(dest: Path) -> None:
    old = LEGACY_DIR / "categories.json"
    new = dest / "categories.json"
    if old.exists() and not new.exists():
        shutil.copy2(old, new)
