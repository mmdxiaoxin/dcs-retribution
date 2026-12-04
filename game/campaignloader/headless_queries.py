"""Serializable views of a campaign save for the CLI."""

from dataclasses import asdict
from pathlib import Path

from game import Game
from game.ato.launchchecks import flights_missing_pilots, packages_starting_before
from game.income import Income
from game.settings import Settings
from game.theater import ControlPoint
from game.theater.player import Player


def inventory(base: ControlPoint) -> dict[str, int]:
    return {unit.variant_id: count for unit, count in base.base.armor.items()}


def status(game: Game, save: Path, export: dict | None) -> dict:
    return {
        "campaign": game.campaign_name,
        "theater": game.theater.terrain.name,
        "turn": game.turn,
        "state": game.check_win_loss().name.lower(),
        "start_time": game.conditions.start_time.isoformat(),
        "save": str(save),
        "export": export,
        "coalitions": {
            coalition.player.name.lower(): {
                "faction": coalition.faction.name,
                "budget": coalition.budget,
                "packages": len(coalition.ato.packages),
            }
            for coalition in game.coalitions
        },
        "front_lines": [
            {
                "id": str(front.id),
                "blue_base": front.blue_cp.name,
                "red_base": front.red_cp.name,
                "blue_armor": front.blue_cp.base.total_armor,
                "red_armor": front.red_cp.base.total_armor,
            }
            for front in game.theater.conflicts()
        ],
    }


def finances(game: Game, side: Player) -> dict:
    income = Income(game, side)
    return {
        "turn": game.turn,
        "side": side.name.lower(),
        "budget": game.coalition_for(side).budget,
        "income_per_turn": income.total,
        "multiplier": income.multiplier,
        "income_from_bases": income.from_bases,
        "income_from_buildings": income.total_buildings,
        "bases": [
            {"id": str(base.id), "name": base.name, "income": base.income_per_turn}
            for base in sorted(
                income.control_points, key=lambda base: -base.income_per_turn
            )
        ],
        "buildings": [
            {**asdict(building), "income": building.income}
            for building in sorted(
                income.buildings, key=lambda building: -building.income
            )
        ],
    }


def stats(game: Game) -> dict:
    return {
        "turn": game.turn,
        "history": [
            {
                "turn": turn,
                "blue": {
                    "aircraft": entry.allied_units.aircraft_count,
                    "vehicles": entry.allied_units.vehicles_count,
                },
                "red": {
                    "aircraft": entry.enemy_units.aircraft_count,
                    "vehicles": entry.enemy_units.vehicles_count,
                },
            }
            for turn, entry in enumerate(game.game_stats.data_per_turn)
        ],
    }


def messages(game: Game, limit: int | None) -> dict:
    if limit is not None and limit < 1:
        raise ValueError("The message limit must be positive.")
    newest = list(reversed(game.informations))
    return {
        "turn": game.turn,
        "messages": [
            {
                "turn": item.turn,
                "title": item.title,
                "text": item.text,
                "timestamp": (
                    item.timestamp.isoformat() if item.timestamp is not None else None
                ),
            }
            for item in newest[:limit]
        ],
    }


def bases(game: Game, side: str) -> list[dict]:
    return [
        {
            "id": str(base.id),
            "name": base.name,
            "side": base.captured.name.lower(),
            "is_fleet": base.is_fleet,
            "is_offmap": base.is_offmap,
            "runway_is_destroyable": base.runway_is_destroyable,
            "runway_operational": base.runway_is_operational(),
            "runway_can_be_repaired": base.runway_can_be_repaired,
            "repair_turns_remaining": base.runway_status.repair_turns_remaining,
            "armor": inventory(base),
            "ground_orders": {
                unit.variant_id: count
                for unit, count in base.ground_unit_orders.units.items()
            },
        }
        for base in game.theater.controlpoints
        if side in ("all", base.captured.name.lower())
    ]


def squadrons(game: Game, side: str) -> list[dict]:
    return [
        {
            "id": str(squadron.id),
            "name": squadron.name,
            "side": coalition.player.name.lower(),
            "aircraft": squadron.aircraft.variant_id,
            "flyable": squadron.aircraft.flyable,
            "base_id": str(squadron.location.id),
            "base": squadron.location.name,
            "destination_id": (
                str(squadron.destination.id) if squadron.destination else None
            ),
            "owned_aircraft": squadron.owned_aircraft,
            "untasked_aircraft": squadron.untasked_aircraft,
            "pending_deliveries": squadron.pending_deliveries,
            "available_pilots": squadron.number_of_available_pilots,
        }
        for coalition in game.coalitions
        if side in ("all", coalition.player.name.lower())
        for squadron in coalition.air_wing.iter_squadrons()
    ]


def packages(game: Game, side: str) -> list[dict]:
    return [
        {
            "index": index,
            "side": coalition.player.name.lower(),
            "name": package.custom_name,
            "target": package.target.name,
            "time_over_target": package.time_over_target.isoformat(),
            "flights": [
                {
                    "id": str(flight.id),
                    "type": flight.flight_type.value,
                    "aircraft": flight.unit_type.variant_id,
                    "squadron_id": str(flight.squadron.id),
                    "departure_id": str(flight.departure.id),
                    "start_type": flight.start_type.value,
                    "aircraft_count": flight.count,
                    "player_slots": flight.client_count,
                    "missing_pilots": flight.missing_pilots,
                    "pilots": [
                        pilot.name if pilot else None
                        for pilot in flight.roster.iter_pilots()
                    ],
                }
                for flight in package.flights
            ],
        }
        for coalition in game.coalitions
        if side in ("all", coalition.player.name.lower())
        for index, package in enumerate(coalition.ato.packages)
    ]


def settings(game: Game) -> dict:
    return {
        key: Settings.default_json(value)
        for key, value in asdict(game.settings).items()
    }


def validate_plan(game: Game) -> dict:
    missing = flights_missing_pilots(game.blue.ato)
    late = packages_starting_before(game.blue.ato, game.conditions.start_time)
    clients = sum(
        flight.client_count
        for package in game.blue.ato.packages
        for flight in package.flights
    )
    return {
        "turn": game.turn,
        "can_export": not missing,
        "blue_client_slots": clients,
        "flights_missing_pilots": [
            {"id": str(flight.id), "missing_pilots": flight.missing_pilots}
            for flight in missing
        ],
        "packages_starting_before_mission": [
            {
                "target": package.target.name,
                "time_over_target": package.time_over_target.isoformat(),
            }
            for package in late
        ],
    }
