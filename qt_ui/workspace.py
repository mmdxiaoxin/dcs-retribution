"""Start the desktop GUI for a copied headless campaign save."""

import json
import logging
from pathlib import Path
import socket
import sys

from game import persistency
from game.server import Server
from pydcs_extensions import load_mods
from qt_ui import liberation_install
from qt_ui.main import _acquire_single_instance_lock, run_ui
from qt_ui.uiflags import UiFlags


def open_workspace(session: Path) -> None:
    if not _acquire_single_instance_lock():
        raise RuntimeError(
            "Retribution is already running. Close the existing window first."
        )
    options = json.loads((session / "launch.json").read_text(encoding="utf-8"))
    profile = session / "profile"
    profile.mkdir()
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    liberation_install.PREFERENCES_PATH = session / "retribution_preferences.json"
    liberation_install.PREFERENCES_PATH.write_text(
        json.dumps(
            {
                **options,
                "saved_game_dir": str(profile),
                "ignore_empty_install_directory": True,
                "server_port": port,
            }
        ),
        encoding="utf-8",
    )
    liberation_install.init()
    load_mods()
    save = session / "campaign.retribution"
    game = persistency.load_game(str(save))
    if game is None:
        raise RuntimeError(f"Could not load campaign save: {save}")
    with Server(port).run_in_thread():
        run_ui(
            game,
            UiFlags(False, False),
            mission_scripting_backup=session / "MissionScripting.original.lua",
            on_ready=lambda: (session / "ready").touch(),
        )


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    open_workspace(Path(sys.argv[1]))
