"""Validate headless setting edits against the GUI option descriptions."""

from dataclasses import fields
from datetime import timedelta
from enum import Enum
from typing import Any

from game import Game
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
from game.sim import GameUpdateEvents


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


def apply_settings(game: Game, values: Any) -> dict:
    if not isinstance(values, dict) or not values:
        raise ValueError("Settings must be a nonempty JSON object.")
    descriptions = {
        field.name: field.metadata[SETTING_DESCRIPTION_KEY]
        for field in fields(game.settings)
        if SETTING_DESCRIPTION_KEY in field.metadata
    }
    edits = {}
    for name, value in values.items():
        if name not in descriptions:
            raise ValueError(f"Unknown campaign setting: {name}.")
        edits[name] = setting_value(name, descriptions[name], value)
    for name, value in edits.items():
        setattr(game.settings, name, value)
    if any(descriptions[name].causes_expensive_game_update for name in edits):
        game.compute_threat_zones(GameUpdateEvents())
    return {
        "settings": {name: Settings.default_json(value) for name, value in edits.items()}
    }
