"""Translate a headless new-campaign configuration into generator options."""

import logging
from dataclasses import fields
from datetime import time
from pathlib import Path

from game.settings import Settings
from game.settings.preset import read_preset
from game.theater.start_generator import ModSettings

from .campaign import Campaign
from .headless_settings import apply_options


def campaign_options(
    campaign: Campaign, config: object, preset: Path | None = None
) -> tuple[Settings, dict]:
    if not isinstance(config, dict) or config.keys() - {"settings", "generator", "mods"}:
        raise ValueError("Campaign config must be a JSON object with settings, generator, or mods.")
    settings = Settings()
    if preset is not None:
        settings.__setstate__(read_preset(preset))
    for name, value in campaign.settings.items():
        try:
            apply_options(settings, {name: value})
        except ValueError as error:
            logging.warning("Ignoring incompatible campaign default %s: %s", name, error)

    settings.player_income_multiplier = campaign.recommended_player_income_multiplier
    settings.enemy_income_multiplier = campaign.recommended_enemy_income_multiplier
    values = config.get("settings", {})
    generator = config.get("generator", {})
    mods = config.get("mods", {})
    if not all(isinstance(section, dict) for section in (values, generator, mods)):
        raise ValueError("Each campaign config section must be a JSON object.")
    apply_options(settings, values)

    options = {
        "player_budget": campaign.recommended_player_money,
        "enemy_budget": campaign.recommended_enemy_money,
        "advanced_iads": campaign.advanced_iads,
    }
    booleans = {
        "inverted",
        "advanced_iads",
        "squadrons_start_full",
        "no_carrier",
        "no_lha",
        "no_player_navy",
        "no_enemy_navy",
    }
    for name, value in generator.items():
        if name in booleans and type(value) is bool:
            options[name] = value
        elif name in ("player_budget", "enemy_budget") and type(value) is int and value >= 0:
            options[name] = value
        elif name == "start_time" and isinstance(value, str):
            parsed = time.fromisoformat(value)
            if parsed.tzinfo is not None:
                raise ValueError("Generator start_time must be a local time without an offset.")
            options[name] = parsed
        else:
            raise ValueError(f"Unknown or invalid generator setting: {name}.")
    mod_names = {field.name for field in fields(ModSettings)}
    for name, value in mods.items():
        if name not in mod_names or type(value) is not bool:
            raise ValueError(f"Unknown or invalid mod setting: {name}.")
    options["mods"] = ModSettings(**mods)
    return settings, options
