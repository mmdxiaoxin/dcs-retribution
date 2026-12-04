"""Campaign operations used when editing a theater ground object."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Iterable

from game.data.groups import GroupRole, GroupTask
from game.sim.gameupdateevents import GameUpdateEvents
from game.spatialindex import LiveUnitIndex
from game.theater.theatergroundobject import (
    CoastalSiteGroundObject,
    EwrGroundObject,
    MissileSiteGroundObject,
    SamGroundObject,
    ShipGroundObject,
    VehicleGroupGroundObject,
)

if TYPE_CHECKING:
    from dcs.unittype import UnitType
    from game import Game
    from game.armedforces.forcegroup import ForceGroup
    from game.layout.layout import TgoLayoutUnitGroup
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


def replacement_force_groups(ground_object: TheaterGroundObject) -> list[ForceGroup]:
    if isinstance(ground_object, SamGroundObject):
        tasks = GroupRole.AIR_DEFENSE.tasks
    elif isinstance(ground_object, VehicleGroupGroundObject):
        tasks = GroupRole.GROUND_FORCE.tasks
    elif isinstance(ground_object, EwrGroundObject):
        tasks = [GroupTask.EARLY_WARNING_RADAR]
    elif isinstance(ground_object, ShipGroundObject):
        tasks = [GroupTask.NAVY]
    elif isinstance(ground_object, MissileSiteGroundObject):
        tasks = [GroupTask.MISSILE]
    elif isinstance(ground_object, CoastalSiteGroundObject):
        tasks = [GroupTask.COASTAL]
    else:
        return []
    return ground_object.coalition.armed_forces.groups_for_tasks(tasks)


@dataclass(frozen=True)
class GroundObjectOrder:
    group_name: str
    slot: TgoLayoutUnitGroup
    unit_type: type[UnitType]
    count: int
    unit_price: int


def replace_ground_object(
    game: Game,
    ground_object: TheaterGroundObject,
    force_group: ForceGroup,
    orders: Iterable[GroundObjectOrder],
) -> int:
    if not can_trade_ground_object(game, ground_object):
        raise ValueError("This ground object cannot be replaced.")
    orders = list(orders)
    if not orders:
        raise ValueError("The replacement needs at least one enabled group.")
    price = (
        sum(order.count * order.unit_price for order in orders) - ground_object.value
    )
    charged = price if game.turn else 0
    coalition = ground_object.coalition
    if charged > coalition.budget:
        raise ValueError(f"The replacement costs {charged}M and exceeds the budget.")

    previous_groups = ground_object.groups
    previous_heading = ground_object.heading
    ground_object.heading = (
        game.theater.heading_to_conflict_from(ground_object.position)
        or previous_heading
    )
    ground_object.clear()
    try:
        for order in orders:
            force_group.create_theater_group_for_tgo(
                ground_object,
                order.slot,
                f"{ground_object.name} ({order.group_name})",
                game,
                order.unit_type,
                order.count,
            )
    except Exception:
        ground_object.groups = previous_groups
        ground_object.heading = previous_heading
        raise
    coalition.adjust_budget(-charged)
    return charged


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
