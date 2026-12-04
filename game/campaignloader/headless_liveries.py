from pathlib import Path

from dcs.liveries.liveryscanner import LiveryScanner

from game.ato import Flight
from game.squadrons import Squadron
from game.squadrons.liveries import available_liveries


def squadron_livery_options(
    squadron: Squadron, dcs_install: Path | None, dcs_saved_games: Path | None
) -> dict:
    scanner = LiveryScanner()
    if dcs_install is not None:
        if not dcs_install.is_dir():
            raise ValueError(
                f"DCS installation directory does not exist: {dcs_install}"
            )
        scanner.scan_dcs_installation(str(dcs_install.resolve()))
    if dcs_saved_games is not None:
        if not dcs_saved_games.is_dir():
            raise ValueError(
                f"DCS Saved Games directory does not exist: {dcs_saved_games}"
            )
        scanner.scan_custom_liveries(str(dcs_saved_games.resolve()))
    aircraft = squadron.aircraft
    livery_name = aircraft.dcs_unit_type.livery_name
    liveries = available_liveries(
        squadron, scanner.map.get((livery_name or "").upper(), ())
    )
    return {
        "squadron_id": str(squadron.id),
        "side": squadron.player.name.lower(),
        "aircraft": aircraft.variant_id,
        "installed_liveries": [
            {"id": livery.id, "name": livery.name} for livery in liveries
        ],
        "selected_livery": squadron.livery,
        "default_livery": aircraft.default_livery,
        "faction_overrides": squadron.coalition.faction.liveries_overrides.get(
            aircraft, []
        ),
        "livery_set": squadron.livery_set,
        "use_livery_set": squadron.use_livery_set,
    }


def flight_livery_options(
    flight: Flight, dcs_install: Path | None, dcs_saved_games: Path | None
) -> dict:
    return {
        **squadron_livery_options(flight.squadron, dcs_install, dcs_saved_games),
        "flight_id": str(flight.id),
        "same_livery": flight.use_same_livery_for_all_members,
        "members": [
            {
                "slot": slot,
                "livery": member.livery,
                "use_livery_set": member.use_livery_set,
            }
            for slot, member in enumerate(flight.iter_members(), 1)
        ],
    }
