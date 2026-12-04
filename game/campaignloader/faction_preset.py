import json
from copy import deepcopy
from pathlib import Path

from game.armedforces.forcegroup import ForceGroup
from game.factions import FACTIONS, Faction, FactionLoader


def resolve_faction(
    name: str, file: Path | None, custom_groups: list[ForceGroup] | None = None
) -> Faction:
    if file is not None:
        try:
            faction = FactionLoader.load_file(
                file, {group.name: group for group in custom_groups or []}
            )
        except (AssertionError, AttributeError, KeyError, TypeError) as error:
            raise ValueError(f"Invalid faction preset {file}: {error}") from error
    else:
        try:
            faction = FACTIONS[name]
        except KeyError as error:
            raise ValueError(
                f"Unknown faction {name!r}. Use 'catalog' to list factions."
            ) from error
        if custom_groups:
            faction = deepcopy(faction)
    for group in custom_groups or []:
        faction.set_preset_group(group)
    return faction


def edit_faction(faction: Faction, overrides: Path) -> Faction:
    changes = json.loads(overrides.read_text(encoding="utf-8-sig"))
    if not isinstance(changes, dict):
        raise ValueError("Faction overrides must be a JSON object.")
    data = faction.to_dict()
    unknown = changes.keys() - data.keys()
    if unknown:
        raise ValueError(f"Unknown faction fields: {', '.join(sorted(unknown))}")
    for key, value in changes.items():
        allowed_type = type(data[key])
        if key == "locales":
            valid = value is None or isinstance(value, list)
        elif key == "jtac_unit":
            valid = value is None or isinstance(value, str)
        elif key == "building_set":
            valid = isinstance(value, list) or value in (
                "default",
                "ww2free",
                "ww2ally",
                "ww2germany",
            )
        else:
            valid = type(value) is allowed_type
        if not valid or (
            isinstance(value, list) and any(not isinstance(item, str) for item in value)
        ):
            raise ValueError(f"Invalid value for faction field {key!r}.")
    if "doctrine" in changes and changes["doctrine"] not in (
        "modern",
        "coldwar",
        "ww2",
    ):
        raise ValueError("Faction doctrine must be modern, coldwar or ww2.")
    try:
        return Faction.from_dict(
            data | changes, {group.name: group for group in faction.preset_groups}
        )
    except (AssertionError, AttributeError, KeyError, TypeError) as error:
        raise ValueError(f"Invalid faction overrides {overrides}: {error}") from error
