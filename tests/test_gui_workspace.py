from pathlib import Path

import pytest

from qt_ui import liberation_install


@pytest.fixture
def scripts(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    install = tmp_path / "DCS"
    target = install / "Scripts/MissionScripting.lua"
    target.parent.mkdir(parents=True)
    target.write_bytes(b"-- original mission script\r\n")
    packaged = Path("resources/scripts/MissionScripting.lua")
    packaged.parent.mkdir(parents=True)
    packaged.write_bytes(b"-- Retribution mission script\n")
    monkeypatch.setattr(
        liberation_install, "get_dcs_install_directory", lambda: str(install)
    )
    return target, packaged, tmp_path / "session-backup.lua"


def test_gui_session_restores_the_exact_original(scripts):
    target, packaged, backup = scripts
    original = target.read_bytes()

    liberation_install.replace_mission_scripting_file(backup)
    assert target.read_bytes() == packaged.read_bytes()
    assert backup.read_bytes() == original

    liberation_install.restore_original_mission_scripting(backup)
    assert target.read_bytes() == original


def test_gui_session_preserves_an_external_script_update(scripts):
    target, _, backup = scripts
    original = target.read_bytes()
    liberation_install.replace_mission_scripting_file(backup)
    target.write_bytes(b"-- externally updated mission script")

    liberation_install.restore_original_mission_scripting(backup)

    assert target.read_bytes() == b"-- externally updated mission script"
    assert backup.read_bytes() == original
