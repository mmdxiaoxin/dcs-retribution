import json
from copy import deepcopy
from pathlib import Path

from game import Game
from game.armedforces.forcegroup import ForceGroup
from game.data.doctrine import ALL_DOCTRINES
from game.factions import FACTIONS, Faction, FactionLoader
from game.factions.equipment import add_equipment, equipment_options
from game.theater.player import Player


def show_campaign_faction(game: Game, side: Player) -> dict:
    return {
        "turn": game.turn,
        "side": side.name.lower(),
        "faction": game.coalition_for(side).faction.to_dict(),
        "doctrine_options": [doctrine.name for doctrine in ALL_DOCTRINES],
    }


def edit_campaign_faction(
    game: Game,
    side: Player,
    doctrine: str | None,
    has_jtac: bool | None,
    equipment: list[tuple[str, str]],
) -> dict:
    if doctrine is None and has_jtac is None and not equipment:
        raise ValueError("Specify --doctrine, --jtac, --no-jtac or --add-equipment.")
    coalition = game.coalition_for(side)
    faction = coalition.faction
    if doctrine is not None:
        matching = next(
            (option for option in ALL_DOCTRINES if option.name == doctrine), None
        )
        if matching is None:
            raise ValueError(f"Unknown doctrine {doctrine!r}.")
        faction.doctrine = matching
    if has_jtac is not None:
        faction.has_jtac = has_jtac
    for category, variant_id in equipment:
        add_equipment(faction, category, variant_id)
    if equipment:
        coalition.rebuild_armed_forces()
    return show_campaign_faction(game, side)


def campaign_equipment_options(game: Game, side: Player, category: str) -> dict:
    faction = game.coalition_for(side).faction
    return {
        "turn": game.turn,
        "side": side.name.lower(),
        "category": category,
        "options": [
            {"variant_id": unit.variant_id, "name": unit.display_name}
            for unit in equipment_options(faction, category)
        ],
    }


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
