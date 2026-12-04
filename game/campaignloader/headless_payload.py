"""Edit the DCS configuration of aircraft and crew positions in a flight."""

import json
from argparse import Namespace

from game import Game
from game.ato import Flight
from game.ato.flightmember import FlightMember
from game.ato.loadouts import Loadout
from game.data.weapons import Pylon

from .headless_flights import blue_flight


def describe_member(index: int, member: FlightMember) -> dict:
    return {
        "slot": index,
        "loadout": member.loadout.name,
        "custom_loadout": member.use_custom_loadout,
        "pylons": {
            number: weapon.clsid if weapon else None
            for number, weapon in sorted(member.loadout.pylons.items())
        },
        "livery": member.livery,
        "use_livery_set": member.use_livery_set,
        "properties": member.properties,
    }


def loadout_info(flight: Flight) -> dict:
    return {
        "flight_id": str(flight.id),
        "fuel_kg": flight.fuel,
        "max_fuel_kg": flight.unit_type.max_fuel,
        "same_loadout": flight.use_same_loadout_for_all_members,
        "same_livery": flight.use_same_livery_for_all_members,
        "members": [
            describe_member(index, member)
            for index, member in enumerate(flight.iter_members(), 1)
        ],
    }


def pylon_options(game: Game, flight: Flight, pylon: Pylon) -> dict:
    options = (
        pylon.available_on(game.date, flight.coalition.faction)
        if game.settings.restrict_weapons_by_date
        else pylon.allowed
    )
    return {
        "pylon": pylon.number,
        "options": [
            {"id": store.clsid, "name": store.name}
            for store in sorted(options, key=lambda item: (item.name, item.clsid))
        ],
    }


def payload_catalog(game: Game, flight: Flight) -> dict:
    return {
        "flight_id": str(flight.id),
        "presets": sorted({loadout.name for loadout in Loadout.iter_for(flight)}),
        "pylons": [
            pylon_options(game, flight, pylon)
            for pylon in Pylon.iter_pylons(flight.unit_type)
        ],
    }


def select_loadout(flight: Flight, preset: str) -> Loadout:
    if preset == "default":
        return Loadout.default_for(flight)
    if preset == "empty":
        return Loadout.empty_loadout()
    matches = [
        loadout for loadout in Loadout.iter_for(flight) if loadout.name == preset
    ]
    if len(matches) != 1:
        raise ValueError(f"Unknown or ambiguous loadout preset: {preset}.")
    return matches[0]


def edit_pylons(game: Game, flight: Flight, loadout: Loadout, edits: dict) -> Loadout:
    pylons = {str(pylon.number): pylon for pylon in Pylon.iter_pylons(flight.unit_type)}
    loadout = loadout.derive_custom("Custom")
    for number, clsid in edits.items():
        if number not in pylons:
            raise ValueError(f"Unknown pylon: {number}.")
        pylon = pylons[number]
        loadout.pylon_settings.pop(pylon.number, None)
        if clsid is None:
            loadout.pylons.pop(pylon.number, None)
            continue
        candidates = (
            pylon.available_on(game.date, flight.coalition.faction)
            if game.settings.restrict_weapons_by_date
            else pylon.allowed
        )
        store = next((item for item in candidates if item.clsid == clsid), None)
        if store is None:
            raise ValueError(
                f"The selected DCS store is unavailable for pylon {number}."
            )
        loadout.pylons[pylon.number] = store
    return loadout


def set_payload(game: Game, args: Namespace) -> dict:
    flight = blue_flight(game, args.flight)
    edit_loadout = args.preset is not None or args.pylons_file is not None
    edit_livery = args.livery is not None or args.livery_set is not None
    if not (edit_loadout or edit_livery) and all(
        value is None for value in (args.fuel_kg, args.same_loadout, args.same_livery)
    ):
        raise ValueError("Provide a loadout, livery, fuel, or sharing change.")
    members = list(flight.iter_members())
    if args.slot is not None:
        if not 1 <= args.slot <= len(members):
            raise ValueError(f"Choose a flight seat from 1 to {len(members)}.")
        members = [members[args.slot - 1]]
        if (edit_loadout and args.same_loadout) or (edit_livery and args.same_livery):
            raise ValueError(
                "Use a flight-wide edit to change a shared loadout or livery."
            )
    if args.same_loadout is not None:
        flight.set_same_loadout(args.same_loadout)
    if args.same_livery is not None:
        flight.set_same_livery(args.same_livery)
    if args.fuel_kg is not None:
        if args.slot is not None:
            raise ValueError(
                "Internal fuel is set for the whole flight, without --slot."
            )
        if not 0 <= args.fuel_kg <= flight.unit_type.max_fuel:
            raise ValueError("Internal fuel is outside the aircraft's range.")
        flight.fuel = args.fuel_kg
    if edit_loadout:
        edits = None
        if args.pylons_file is not None:
            edits = json.loads(args.pylons_file.read_text(encoding="utf-8-sig"))
            if not isinstance(edits, dict) or not edits:
                raise ValueError(
                    "Pylon edits must be a nonempty object of pylon numbers and store IDs."
                )
        preset = (
            select_loadout(flight, args.preset) if args.preset is not None else None
        )
        if args.slot is not None and flight.use_same_loadout_for_all_members:
            flight.set_same_loadout(False)
        for member in members:
            loadout = (preset if preset is not None else member.loadout).clone()
            if edits is not None:
                loadout = edit_pylons(game, flight, loadout, edits)
            member.loadout = loadout
            member.use_custom_loadout = loadout.is_custom
        if flight.use_same_loadout_for_all_members:
            flight.roster.use_same_loadout_for_all_members()
    if edit_livery:
        if args.slot is not None:
            flight.set_same_livery(False)
        for member in members:
            if args.livery is not None:
                member.livery = None if args.livery == "auto" else args.livery
            if args.livery_set is not None:
                member.use_livery_set = args.livery_set
    return loadout_info(flight)
