from boekje.device import categories_path, settings_path
from boekje.settings import boekje_title, load_settings, normalize_name, save_settings


def test_title_is_names_boekje():
    assert boekje_title("Wolf") == "Wolf's boekje"
    assert boekje_title("Arwen") == "Arwen's boekje"
    assert boekje_title("Wolf's") == "Wolf's boekje"
    assert normalize_name("  ") == "Wolf"


def test_settings_roundtrip_on_this_device(isolated_device):
    saved = save_settings({"name": "Arwen", "colors": {"accent": "#1d4e89"}})
    assert saved["title"] == "Arwen's boekje"
    assert saved["colors"]["accent"] == "#1d4e89"
    loaded = load_settings()
    assert loaded["name"] == "Arwen"
    assert loaded["title"] == "Arwen's boekje"
    assert settings_path().parent == isolated_device


def test_categories_live_in_device_folder(isolated_device):
    assert categories_path().parent == isolated_device
    assert categories_path().name == "categories.json"


def test_settings_api_defaults_to_wolf():
    from fastapi.testclient import TestClient
    from app import app

    client = TestClient(app)
    data = client.get("/api/status").json()
    assert data["settings"]["title"] == "Wolf's boekje"
    assert data["settings"]["name"] == "Wolf"
    updated = client.post("/api/settings", json={"name": "Mila", "colors": {"accent": "#8b2942"}}).json()
    assert updated["settings"]["title"] == "Mila's boekje"
    assert updated["settings"]["colors"]["accent"] == "#8b2942"
