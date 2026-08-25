from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def isolated_device(tmp_path, monkeypatch):
    monkeypatch.setattr("boekje.device.local_dir", lambda: tmp_path)
    return tmp_path
