"""Read and write the settings ZIP format used by the campaign GUI."""

import json
from dataclasses import asdict, fields
from pathlib import Path
from typing import get_args
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile

from .settings import Settings


def preset_entry(path: Path) -> str:
    if path.suffix.lower() != ".zip":
        raise ValueError("Settings presets must use a .zip extension.")
    return path.with_suffix(".json").name


def read_preset(path: Path) -> dict:
    expected = preset_entry(path)
    try:
        with ZipFile(path, "r") as archive:
            entries = [
                entry
                for entry in archive.namelist()
                if entry.lower() == expected.lower()
            ]
            if len(entries) != 1:
                raise ValueError(f"Expected a single {expected} entry in {path.name}.")
            values = json.loads(archive.read(entries[0]).decode("utf-8-sig"))
    except BadZipFile as exc:
        raise ValueError(f"Invalid settings preset ZIP: {path.name}.") from exc
    if not isinstance(values, dict):
        raise ValueError("A settings preset must contain a JSON object.")
    try:
        state = Settings.deserialize_state_dict(values)
    except OverflowError as exc:
        raise ValueError("The preset contains an out-of-range duration.") from exc
    defaults = Settings()
    result = {}
    for field in fields(Settings):
        name = field.name
        if name not in state:
            continue
        default = getattr(defaults, name)
        value = state[name]
        if default is None:
            valid = type(value) in get_args(field.type)
        elif type(default) is float:
            valid = type(value) in (float, int)
        else:
            valid = type(value) is type(default)
        if not valid:
            raise ValueError(f"Invalid preset value for {name}.")
        result[name] = value
    return result


def write_preset(path: Path, settings: Settings, *, overwrite: bool = False) -> None:
    entry = preset_entry(path)
    contents = json.dumps(asdict(settings), default=Settings.default_json, indent=2)
    with ZipFile(path, "w" if overwrite else "x", ZIP_DEFLATED) as archive:
        archive.writestr(entry, contents)
