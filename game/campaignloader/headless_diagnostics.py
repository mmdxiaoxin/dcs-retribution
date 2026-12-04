"""Inspect DCS result collection without changing the installed simulator."""

import json
import re
from pathlib import Path


def inspect_scripting(dcs_install: Path) -> dict:
    path = dcs_install.resolve() / "Scripts" / "MissionScripting.lua"
    if not path.is_file():
        return {"script": str(path), "configuration": "not_found"}

    contents = path.read_text(encoding="utf-8-sig")
    sanitized = set()
    configured = set()
    for line in contents.splitlines():
        match = re.match(r"\s*(--\s*)?sanitizeModule\(['\"](io|os|lfs)['\"]\)", line)
        if match is None:
            continue
        comment, module = match.groups()
        if comment:
            configured.add(module)
        else:
            sanitized.add(module)

    if "io" in sanitized or {"os", "lfs"} <= sanitized:
        configuration = "blocked"
    elif "io" in configured and configured.intersection({"os", "lfs"}) - sanitized:
        configuration = "configured_but_unverified"
    else:
        configuration = "undetermined"
    return {
        "script": str(path),
        "configuration": configuration,
        "sanitized_modules": sorted(sanitized),
    }


def inspect_results(path: Path, expected_mission: str | None) -> dict:
    path = path.resolve()
    if not path.is_file():
        return {"path": str(path), "status": "not_found"}
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (UnicodeError, ValueError) as error:
        return {"path": str(path), "status": "invalid_json", "error": str(error)}
    if not isinstance(data, dict) or not isinstance(data.get("mission_id"), str):
        return {"path": str(path), "status": "missing_mission_id"}
    mission_id = data["mission_id"]
    ended = data.get("mission_ended") is True
    if expected_mission is None:
        status = "unchecked_mission"
    elif mission_id != expected_mission:
        status = "wrong_mission"
    else:
        status = "ready" if ended else "unfinished"
    return {
        "path": str(path),
        "status": status,
        "mission_id": mission_id,
        "mission_ended": ended,
    }
