"""Improvement plan 3.7: one save folder per game and player, so progress survives publishing a new version."""
import pytest

from conftest import make_settings
from quanta_api.bridge import BridgeError, RuntimeBridge


def test_saves_are_kept_per_game_and_an_old_per_version_save_is_copied_over(tmp_path):
    settings = make_settings(tmp_path)
    bridge = RuntimeBridge(settings, None)
    old_hash, new_hash = "a" * 64, "b" * 64
    legacy = settings.data_dir / "saves" / old_hash / "local-dev"
    legacy.mkdir(parents=True)
    (legacy / "save.json").write_text('{"n": 1}', encoding="utf-8")
    (legacy / "save.json.bak").write_text('{"n": 0}', encoding="utf-8")

    path = bridge.save_dir("p-salt", "local-dev", old_hash)
    assert path == settings.data_dir / "saves" / "games" / "p-salt" / "local-dev"
    assert (path / "save.json").read_text(encoding="utf-8") == '{"n": 1}' and (path / "save.json.bak").is_file()
    assert (legacy / "save.json").is_file()                       # the old folder is left as it was

    (path / "save.json").write_text('{"n": 2}', encoding="utf-8")   # played on
    assert bridge.save_dir("p-salt", "local-dev", new_hash) == path  # the next version uses the same folder...
    assert (path / "save.json").read_text(encoding="utf-8") == '{"n": 2}'
    assert bridge.save_dir("p-salt", "local-dev", old_hash) == path  # ...and an old save never overwrites newer progress
    assert (path / "save.json").read_text(encoding="utf-8") == '{"n": 2}'
    assert bridge.save_dir("p-other", "local-dev") != path           # another game has its own


@pytest.mark.parametrize("project_id, owner, manifest_hash", [
    ("../escape", "local-dev", None), ("p-salt", "../x", None), ("p-salt", "local-dev", "not-a-hash"), ("", "local-dev", None),
])
def test_save_references_are_checked(tmp_path, project_id, owner, manifest_hash):
    with pytest.raises(BridgeError):
        RuntimeBridge(make_settings(tmp_path), None).save_dir(project_id, owner, manifest_hash)
