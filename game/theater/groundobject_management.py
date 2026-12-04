"""Campaign operations used when editing a theater ground object."""

from __future__ import annotations

from typing import TYPE_CHECKING

from game.sim.gameupdateevents import GameUpdateEvents
from game.spatialindex import LiveUnitIndex

if TYPE_CHECKING:
    from game import Game
    from game.theater.theatergroundobject import TheaterGroundObject
    from game.theater.theatergroup import TheaterUnit


def can_trade_ground_object(game: Game, ground_object: TheaterGroundObject) -> bool:
    owner = ground_object.control_point.captured
    return ground_object.purchasable and (
        owner.is_blue or (owner.is_red and game.settings.enable_enemy_buy_sell)
    )


def repair_ground_unit(game: Game, unit: TheaterUnit) -> int:
    ground_object = unit.ground_object
    if not ground_object.control_point.captured.is_blue:
        raise ValueError("Only blue ground units can be repaired.")
    unit_type = unit.unit_type
    if unit.alive or not unit.repairable or unit_type is None:
        raise ValueError(f"{unit.unit_name} is not a damaged, repairable unit.")
    cost = unit_type.price
    if game.blue.budget < cost:
        raise ValueError(f"Repair costs {cost}M and exceeds the blue budget.")
    game.blue.adjust_budget(-cost)
    ground_object.invalidate_threat_poly()
    unit.alive = True
    game.prune_destroyed_units(LiveUnitIndex([(unit.position.x, unit.position.y)], 15))
    return cost


def disband_ground_object(game: Game, ground_object: TheaterGroundObject) -> int:
    if not can_trade_ground_object(game, ground_object):
        raise ValueError("This ground object cannot be disbanded.")
    value = ground_object.value
    ground_object.coalition.adjust_budget(value)
    ground_object.clear()
    return value


def update_ground_object(
    game: Game, ground_object: TheaterGroundObject
) -> GameUpdateEvents:
    ground_object.invalidate_threat_poly()
    events = GameUpdateEvents()
    events.update_tgo(ground_object)
    game.theater.iads_network.update_tgo(ground_object, events)
    if any(package.target == ground_object for package in game.red.ato.packages):
        game.initialize_turn(events, for_red=True, for_blue=False)
    else:
        game.compute_threat_zones(events)
    return events
