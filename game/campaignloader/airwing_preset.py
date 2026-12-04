"""Exchange air-wing composition with the desktop campaign editor."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from typing import TYPE_CHECKING

import yaml

from game.squadrons.airwing import AirWing

from .campaignairwingconfig import CampaignAirWingConfig, SquadronConfig

if TYPE_CHECKING:
    from game.coalition import Coalition


def write_air_wing_preset(
    path: Path, coalition: Coalition, *, overwrite: bool = False
) -> None:
    bases: dict[str | int, list[dict]] = {}
    for squadron in coalition.air_wing.iter_squadrons():
        airport = squadron.location.dcs_airport
        key = squadron.location.full_name if airport is None else airport.id
        names = coalition.air_wing.squadron_defs.get(squadron.aircraft, [])
        entry = {
            "primary": squadron.primary_task.value,
            "secondary": sorted(
                task.value
                for task in squadron.auto_assignable_mission_types
                if task != squadron.primary_task
            ),
            "aircraft": [
                (
                    squadron.name
                    if any(definition.name == squadron.name for definition in names)
                    else squadron.aircraft.variant_id
                )
            ],
            "aircraft_type": squadron.aircraft.variant_id,
            "size": squadron.max_size,
            "name": squadron.name,
            "female_pilot_percentage": squadron.female_pilot_percentage,
        }
        if squadron.nickname is not None:
            entry["nickname"] = squadron.nickname
        if not squadron.can_auto_assign(squadron.primary_task):
            entry["auto_assign_primary"] = False
        bases.setdefault(key, []).append(entry)
    data = yaml.safe_dump(bases, sort_keys=False, allow_unicode=True)
    with path.open("w" if overwrite else "x", encoding="utf-8") as file:
        file.write(data)


def read_air_wing_preset(path: Path, coalition: Coalition) -> CampaignAirWingConfig:
    raw = yaml.safe_load(path.read_text(encoding="utf-8-sig"))
    if not isinstance(raw, dict):
        raise ValueError("An air-wing preset must map bases to squadron lists.")
    by_location = defaultdict(list)
    theater = coalition.game.theater
    for key, entries in raw.items():
        if type(key) is int:
            try:
                base = theater.find_control_point_by_airport_id(key)
            except KeyError as exc:
                raise ValueError(f"Unknown air-wing preset airport ID: {key}.") from exc
        elif isinstance(key, str):
            try:
                base = theater.control_point_by_full_name(key)
            except KeyError:
                try:
                    base = theater.control_point_named(key)
                except KeyError as exc:
                    raise ValueError(f"Unknown air-wing preset base: {key}.") from exc
        else:
            raise ValueError("An air-wing base must be an airport ID or base name.")
        if base.captured != coalition.player:
            raise ValueError(
                f"Air-wing preset base {base.name} is held by another side."
            )
        if not isinstance(entries, list):
            raise ValueError(f"Expected a squadron list at {base.name}.")
        for entry in entries:
            if not isinstance(entry, dict):
                raise ValueError(f"Expected a squadron mapping at {base.name}.")
            try:
                squadron = SquadronConfig.from_data(entry)
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError(f"Invalid squadron at {base.name}: {exc}.") from exc
            if type(squadron.max_size) is not int or squadron.max_size < 1:
                raise ValueError(
                    f"Squadron size at {base.name} must be a positive integer."
                )
            if not isinstance(squadron.aircraft, list) or any(
                not isinstance(aircraft, str) for aircraft in squadron.aircraft
            ):
                raise ValueError(
                    f"Expected a list of aircraft or squadron names at {base.name}."
                )
            if type(squadron.auto_assign_primary) is not bool:
                raise ValueError(
                    f"auto_assign_primary at {base.name} must be a boolean."
                )
            if squadron.female_pilot_percentage is not None and (
                type(squadron.female_pilot_percentage) is not int
                or not 0 <= squadron.female_pilot_percentage <= 100
            ):
                raise ValueError(
                    f"Pilot percentage at {base.name} must be from zero to 100."
                )
            if any(
                value is not None and not isinstance(value, str)
                for value in (squadron.name, squadron.nickname, squadron.aircraft_type)
            ):
                raise ValueError(
                    f"Expected text squadron names and aircraft type at {base.name}."
                )
            by_location[base].append(squadron)
    return CampaignAirWingConfig(by_location, exact_aircraft_types=True)


def import_air_wing_preset(path: Path, coalition: Coalition) -> None:
    game = coalition.game
    if game.turn != 0 and not game.settings.enable_air_wing_adjustments:
        raise ValueError("Enable air-wing adjustments in the campaign settings first.")
    config = read_air_wing_preset(path, coalition)
    expected = sum(map(len, config.by_location.values()))
    previous = coalition.air_wing
    coalition.air_wing = AirWing(coalition.player, game, coalition.faction)
    try:
        coalition.configure_default_air_wing(config)
        if coalition.air_wing.size != expected:
            raise ValueError("The faction could not fill every squadron in the preset.")
    except Exception:
        coalition.air_wing = previous
        raise
    if game.turn != 0:
        coalition.initialize_turn(False)
