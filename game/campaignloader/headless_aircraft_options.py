"""Validate editable aircraft and store options against their DCS metadata."""

import json
from argparse import Namespace
from math import isfinite
from pathlib import Path
from typing import Any

from dcs.unitpropertydescription import UnitPropertyDescription
from dcs.weapon_settings import WeaponSettings

from game import Game
from game.ato import Flight
from game.ato.flightmember import FlightMember
from game.data.weapons import Weapon

from .headless_flights import blue_flight


def editable_properties(flight: Flight) -> dict[str, UnitPropertyDescription]:
    return {
        prop.identifier: prop
        for prop in flight.unit_type.iter_props()
        if prop.label is not None
        and prop.control in {"checkbox", "comboList", "slider", "spinbox", "editbox"}
        and (not prop.player_only or flight.client_count)
        and flight.unit_type.should_show_prop(prop.identifier)
    }


def property_choices(
    game: Game, flight: Flight, prop: UnitPropertyDescription
) -> dict:
    values = prop.values or {}
    if game.settings.restrict_props_by_date:
        identifiers = flight.unit_type.property_date_gate.available_value_ids(prop, game.date)
        return {identifier: values[identifier] for identifier in identifiers}
    return values


def read_edits(path: Path) -> dict:
    values = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(values, dict) or not values:
        raise ValueError("Option edits must be a nonempty JSON object.")
    return values


def describe_properties(game: Game, flight: Flight, member: FlightMember) -> list[dict]:
    return [
        {
            "id": identifier,
            "label": prop.label,
            "control": prop.control,
            "value": member.properties.get(identifier, prop.default),
            "override": identifier in member.properties,
            "choices": [
                {"value": value, "label": label}
                for value, label in property_choices(game, flight, prop).items()
            ],
            "minimum": prop.minimum,
            "maximum": prop.maximum,
        }
        for identifier, prop in editable_properties(flight).items()
    ]


def edit_properties(game: Game, flight: Flight, member: FlightMember, edits: dict) -> None:
    definitions = editable_properties(flight)
    for identifier, value in edits.items():
        prop = definitions.get(identifier)
        if prop is None:
            raise ValueError(f"Unknown aircraft property: {identifier}.")
        if value is None:
            member.properties.pop(identifier, None)
            continue
        if prop.control == "comboList":
            choices = property_choices(game, flight, prop)
            valid = any(type(key) is type(value) and key == value for key in choices)
        elif prop.control in ("slider", "spinbox"):
            valid = (
                type(value) is int
                and prop.minimum is not None
                and prop.maximum is not None
                and prop.minimum <= value <= prop.maximum
            )
        elif prop.control == "checkbox":
            valid = type(value) is bool
        else:
            valid = isinstance(value, str) and all(char.isprintable() for char in value)
        if not valid:
            raise ValueError(f"Invalid value for aircraft property {identifier}.")
        member.properties[identifier] = value


def visible_settings(settings: WeaponSettings) -> dict:
    return {
        setting.id: setting
        for setting in settings.get_visible_settings()
        if setting.control in ("comboList", "spinbox", "doubleSpinbox")
        and (setting.max_value is None or setting.max_value < 1000000000000)
    }


def pylon_settings(member: FlightMember, pylon: int) -> tuple[Weapon, WeaponSettings]:
    store = member.loadout.pylons.get(pylon)
    if store is None:
        raise ValueError(f"Pylon {pylon} has no selected DCS store.")
    settings = store.create_settings(member.loadout.pylon_settings.get(pylon))
    if settings is None:
        raise ValueError(f"The DCS store on pylon {pylon} has no editable settings.")
    return store, settings


def edit_pylon_options(settings: WeaponSettings, edits: dict) -> None:
    for name, value in edits.items():
        setting = visible_settings(settings).get(name)
        if setting is None or setting.read_only:
            raise ValueError(f"Unknown or read-only pylon option: {name}.")
        if setting.control == "comboList":
            valid = any(
                type(item["id"]) is type(value) and item["id"] == value
                for item in setting.values
            )
        elif setting.control == "spinbox":
            valid = type(value) is int
        else:
            valid = type(value) in (int, float) and isfinite(value)
        if not valid:
            raise ValueError(f"Invalid value for pylon option {name}.")
        settings.set_value(name, value)


def aircraft_options(game: Game, args: Namespace) -> dict:
    flight = blue_flight(game, args.flight)
    if not 1 <= args.slot <= flight.count:
        raise ValueError(f"Choose a flight seat from 1 to {flight.count}.")
    member = list(flight.iter_members())[args.slot - 1]
    output = {"flight_id": str(flight.id), "slot": args.slot}
    if args.action == "properties":
        if args.file is not None:
            edit_properties(game, flight, member, read_edits(args.file))
        return {**output, "properties": describe_properties(game, flight, member)}

    store, settings = pylon_settings(member, args.pylon)
    if args.file is not None or args.reset:
        if args.reset:
            settings.reset_to_defaults()
        else:
            edit_pylon_options(settings, read_edits(args.file))
        # Changing a setting for one seat must not mutate a shared loadout.
        member.loadout = member.loadout.clone()
        member.loadout.pylon_settings[args.pylon] = settings.to_dict()
        flight.use_same_loadout_for_all_members = False
    return {
        **output,
        "pylon": args.pylon,
        "store": store.clsid,
        "settings": [
            {
                "id": setting.id,
                "label": setting.label,
                "value": setting.current_value,
                "read_only": setting.read_only,
                "choices": setting.values,
                "minimum": setting.min_value,
                "maximum": setting.max_value,
            }
            for setting in visible_settings(settings).values()
        ],
    }
