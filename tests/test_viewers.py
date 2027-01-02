"""The two viewers of the app: what they start with, and that they only show what they were given."""
import json

import pytest
from fastapi.testclient import TestClient

from bsgen2 import paths, relay, server

paths.ensure()
view = TestClient(relay.make(None, lambda *a: None, lambda p: None))
app = TestClient(server.app)


@pytest.fixture(autouse=True)
def built_in():
    relay.drop_look()
    yield
    relay.drop_look()


def send(body, name="mine.json"):
    return app.post("/api/viewer-settings", files=dict(file=(name, body)))


def test_the_settings_that_come_with_the_app_say_nothing_about_anyone():
    text = json.dumps(relay.LOOK).lower()
    assert not any(x in text for x in ("http", "token", "folder", ":\\", "/users/", "@"))


def test_a_viewer_opens_only_with_something_to_show():
    page = view.get("/?map=x").text
    assert "#homeButton,#startPage{display:none!important}" in page and "localStorage.setItem(k" in page and "window.stop()" in page
    assert "chroviewer.settings" in view.get("/chro/?map=x").text
    for bare in ("/chro/", "/chro/index.html"):
        assert "Open a map or a replay" in view.get(bare).text
    assert view.get("/chro/environments/%2e%2e%2fstages.json").status_code == 404 and view.get("/chro/environments/nope.json").status_code == 404


def test_a_settings_file_can_be_brought_in_and_dropped():
    mine = dict(relay.LOOK, volume=0.9, saberAColor="#123456", customLevelsFolderPath="C:\\Users\\me", hitsoundName="</script><b>")
    before = view.get("/?map=x").text
    assert send(json.dumps(mine)).json()["name"] == "mine.json" and app.get("/api/viewer-settings").json()["name"] == "mine.json"
    page, chro = view.get("/?map=x").text, view.get("/chro/?map=x").text
    assert '"volume": 0.9' in page and "Users" not in page and "</script><b>" not in page and page != before
    assert '"masterVolume": 0.9' in chro and "#123456" in chro
    assert app.delete("/api/viewer-settings").json()["name"] is None and view.get("/?map=x").text == before


@pytest.mark.parametrize("body", ["", "[]", "{}", "{not json", '{"volume": 1}', b"\xff\xfe\x00"])
def test_other_files_are_turned_down(body):
    assert send(body).status_code == 400 and relay.own_look() is None


def test_odd_values_do_not_reach_chroviewer():
    got = relay.for_chro(dict(volume="loud", musicMix=99, saberAColor="red", hitSoundMix=None))
    assert got["masterVolume"] == relay.LOOK["volume"] and got["songVolume"] == 1 and got["leftColor"] == relay.LOOK["saberAColor"]
