"""Validate headless setting edits against the GUI option descriptions."""

from dataclasses import fields
from datetime import timedelta
from enum import Enum
from pathlib import Path
from typing import Any

from game import Game
from game.plugins import LuaPluginManager
from game.settings import (
    BooleanOption,
    BoundedFloatOption,
    BoundedIntOption,
    ChoicesOption,
    MinutesOption,
    OptionDescription,
    Settings,
)
from game.settings.optiondescription import SETTING_DESCRIPTION_KEY
from game.settings.preset import read_preset
from game.sim import GameUpdateEvents


CHEAT_OPTIONS = {
    "enable_air_wing_adjustments",
    "enable_base_capture_cheat",
    "enable_enemy_buy_sell",
    "enable_frontline_cheats",
    "enable_runway_state_cheat",
    "enable_transfer_cheat",
}


def setting_value(name: str, description: OptionDescription, value: Any) -> Any:
    if isinstance(description, BooleanOption) and type(value) is bool:
        return value

    if isinstance(description, ChoicesOption):
        for label, choice in description.choices.items():
            if value == label or (type(value) is type(choice) and value == choice):
                return choice
            if isinstance(choice, Enum) and (
                value == choice.name or value == Settings.default_json(choice)
            ):
                return choice
        raise ValueError(f"Invalid {name}. Choices: {', '.join(description.choices)}.")

    if isinstance(description, MinutesOption):
        if isinstance(value, dict) and set(value) == {"timedelta"}:
            value = value["timedelta"]
        if type(value) is int and description.min <= value <= description.max:
            return timedelta(minutes=value)

    if isinstance(description, BoundedIntOption):
        if type(value) is int and description.min <= value <= description.max:
            return value

    if isinstance(description, BoundedFloatOption):
        if type(value) in (int, float) and description.min <= value <= description.max:
            return float(value)

    raise ValueError(f"Invalid value for {name}: {value!r}.")


def apply_options(settings: Settings, values: dict) -> bool:
    descriptions = {
        field.name: field.metadata[SETTING_DESCRIPTION_KEY]
        for field in fields(settings)
        if SETTING_DESCRIPTION_KEY in field.metadata
    }
    edits = {}
    for name, value in values.items():
        if name == "plugins":
            apply_plugins(settings, value)
            continue
        if name in CHEAT_OPTIONS:
            if type(value) is not bool:
                raise ValueError(f"{name} must be a boolean.")
            edits[name] = value
            continue
        if name not in descriptions:
            raise ValueError(f"Unknown campaign setting: {name}.")
        edits[name] = setting_value(name, descriptions[name], value)
    for name, value in edits.items():
        setattr(settings, name, value)
    return any(
        descriptions[name].causes_expensive_game_update
        for name in edits.keys() & descriptions.keys()
    )


def apply_plugins(settings: Settings, values: Any) -> None:
    if not isinstance(values, dict):
        raise ValueError("Plugin settings must be a JSON object.")
    plugins = LuaPluginManager.plugins()
    toggles = {plugin.identifier for plugin in plugins}
    options = {option.identifier: option for plugin in plugins for option in plugin.options}
    for name, value in values.items():
        option = options.get(name)
        if name in toggles and type(value) is bool:
            settings.set_plugin_option(name, value)
        elif option is not None and (
            (type(option.value) is bool and type(value) is bool)
            or (
                type(option.value) in (int, float)
                and type(value) in (int, float)
                and (type(option.value) is float or type(value) is int)
                and option.min <= value <= option.max
            )
        ):
            settings.set_plugin_option(name, value)
        else:
            raise ValueError(f"Unknown or invalid plugin setting: {name}.")


def apply_settings(game: Game, values: Any) -> dict:
    if not isinstance(values, dict) or not values:
        raise ValueError("Settings must be a nonempty JSON object.")
    if apply_options(game.settings, values):
        game.compute_threat_zones(GameUpdateEvents())
    return {
        "settings": {
            name: Settings.default_json(getattr(game.settings, name)) for name in values
        }
    }


def import_settings_preset(game: Game, path: Path) -> dict:
    state = read_preset(path)
    settings = game.settings
    expensive_before = {
        field.name: getattr(settings, field.name)
        for field in fields(settings)
        if (description := field.metadata.get(SETTING_DESCRIPTION_KEY))
        and description.causes_expensive_game_update
    }
    settings.__setstate__(state)
    if any(
        getattr(settings, name) != value for name, value in expensive_before.items()
    ):
        game.compute_threat_zones(GameUpdateEvents())
    return {"preset": str(path.resolve())}
