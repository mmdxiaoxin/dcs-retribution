import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import mkdtemp
from time import monotonic, sleep

from .headless import HeadlessCampaign


def launch_gui(campaign: HeadlessCampaign, dcs_install: Path | None) -> dict:
    if not Path("client/build/index.html").is_file():
        raise ValueError(
            "The GUI map is missing. Build the client before running 'gui'."
        )
    if dcs_install is not None:
        dcs_install = dcs_install.resolve()
        if not (dcs_install / "Scripts/MissionScripting.lua").is_file():
            raise ValueError(f"MissionScripting.lua was not found under {dcs_install}.")
        if os.name == "nt":
            processes = subprocess.run(
                ["tasklist", "/FI", "IMAGENAME eq DCS.exe", "/FO", "CSV", "/NH"],
                capture_output=True,
            )
            if processes.returncode:
                raise RuntimeError("Could not check whether DCS is running.")
            if b'"dcs.exe"' in processes.stdout.lower():
                raise ValueError("Exit DCS before opening the GUI with --dcs-install.")

    gui_directory = campaign.directory / "gui"
    gui_directory.mkdir(exist_ok=True)
    session = Path(mkdtemp(prefix="session-", dir=gui_directory))
    save = session / "campaign.retribution"
    result = campaign.export_save(save)
    (session / "launch.json").write_text(
        json.dumps({"dcs_install_dir": str(dcs_install) if dcs_install else ""}),
        encoding="utf-8",
    )
    log_path = session / "gui.log"
    with log_path.open("wb") as log:
        process = subprocess.Popen(
            [sys.executable, "-m", "qt_ui.workspace", str(session)],
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=log,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            start_new_session=os.name != "nt",
            env={**os.environ, "SERVER_BIND_ADDRESS": "127.0.0.1"},
        )
    deadline = monotonic() + 40
    while not (session / "ready").exists():
        if process.poll() is not None:
            raise RuntimeError(f"Could not open the Retribution GUI. See {log_path}")
        if monotonic() >= deadline:
            raise RuntimeError(
                f"GUI startup is still unconfirmed (PID {process.pid}). See {log_path}"
            )
        sleep(0.1)
    return {
        **result,
        "pid": process.pid,
        "log": str(log_path),
        "mission_scripting_backup": (
            str(session / "MissionScripting.original.lua") if dcs_install else None
        ),
    }
