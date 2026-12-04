"""Headless campaign operations backed by the same models as the desktop UI."""

from typing import Any, TypeVar

from game import Game
from game.ato.flighttype import FlightType
from game.ato.launchchecks import packages_starting_before
from game.campaigncheats import (
    cheat_capture,
    cheat_move_front_line,
    cheat_toggle_runway,
)
from game.coalition import Coalition
from game.config import RUNWAY_REPAIR_COST
from game.dcs.groundunittype import GroundUnitType
from game.ground_forces.combat_stance import CombatStance
from game.procurement import order_blue_runway_repair
from game.purchaseadapter import (
    AircraftPurchaseAdapter,
    GroundUnitPurchaseAdapter,
    PurchaseAdapter,
)
from game.sim import GameUpdateEvents
from game.squadrons import Squadron
from game.squadrons.pilot import Pilot, PilotStatus
from game.theater import ControlPoint
from game.theater.player import Player
from game.transfers import TransferOrder

PurchaseItem = TypeVar("PurchaseItem")


def blue_base(game: Game, base_id: str) -> ControlPoint:
    return base_for(game, Player.BLUE, base_id)


def base_for(game: Game, player: Player, base_id: str) -> ControlPoint:
    for base in game.theater.control_points_for(player):
        if str(base.id) == base_id:
            return base
    side = player.name.lower()
    raise ValueError(f"Unknown {side} base: {base_id}. Use 'bases list --side {side}'.")


def repair_runway(game: Game, base_id: str) -> dict:
    base = blue_base(game, base_id)
    order_blue_runway_repair(game, base)
    return {
        "base_id": base_id,
        "cost": RUNWAY_REPAIR_COST,
        "budget": game.blue.budget,
        "repair_turns_remaining": base.runway_status.repair_turns_remaining,
    }


def edit_base_cheat(game: Game, base_id: str, action: str) -> dict:
    base = next(
        (cp for cp in game.theater.controlpoints if str(cp.id) == base_id), None
    )
    if base is None:
        raise ValueError(f"Unknown base: {base_id}. Use 'bases list'.")
    events = GameUpdateEvents()
    if action == "cheat-capture":
        cheat_capture(game, base, events)
    else:
        cheat_toggle_runway(game, base, events)
    return {
        "base_id": base_id,
        "side": base.captured.name.lower(),
        "runway_operational": base.runway_is_operational(),
        "repair_turns_remaining": base.runway_status.repair_turns_remaining,
        "game_state": game.check_win_loss().name.lower(),
    }


def describe_front_line(base: ControlPoint, opponent: ControlPoint) -> dict:
    return {
        "base_id": str(base.id),
        "base": base.name,
        "opponent_id": str(opponent.id),
        "opponent": opponent.name,
        "active": base.front_line_active_with(opponent),
        "stance": base.combat_stance_against(opponent).name,
        "base_strength": base.base.strength,
        "opponent_strength": opponent.base.strength,
    }


def front_lines(game: Game) -> dict:
    return {
        "front_lines": [
            describe_front_line(base, opponent)
            for base in game.theater.player_points()
            for opponent in base.connected_points
            if opponent.captured.is_red
        ],
        "stances": [stance.name for stance in CombatStance],
    }


def front_line_bases(
    game: Game, base_id: str, opponent_id: str
) -> tuple[ControlPoint, ControlPoint]:
    base = blue_base(game, base_id)
    opponent = next(
        (cp for cp in base.connected_points if str(cp.id) == opponent_id), None
    )
    if opponent is None:
        raise ValueError(
            f"Unknown connected opponent: {opponent_id}. Use 'frontlines list'."
        )
    return base, opponent


def set_front_line_stance(
    game: Game, base_id: str, opponent_id: str, stance: CombatStance
) -> dict:
    base, opponent = front_line_bases(game, base_id, opponent_id)
    base.set_blue_combat_stance(opponent, stance)
    return describe_front_line(base, opponent)


def move_front_line(game: Game, base_id: str, opponent_id: str, advance: bool) -> dict:
    base, opponent = front_line_bases(game, base_id, opponent_id)
    cheat_move_front_line(game, base, opponent, GameUpdateEvents(), advance=advance)
    return describe_front_line(base, opponent)


def blue_squadron(game: Game, squadron_id: str) -> Squadron:
    return squadron_for(game.blue, squadron_id)


def squadron_for(coalition: Coalition, squadron_id: str) -> Squadron:
    for squadron in coalition.air_wing.iter_squadrons():
        if str(squadron.id) == squadron_id:
            return squadron
    side = coalition.player.name.lower()
    raise ValueError(
        f"Unknown {side} squadron: {squadron_id}. Use 'squadrons list --side {side}'."
    )


def describe_squadron(squadron: Squadron) -> dict:
    preset = squadron.coalition.air_wing.preset_for(squadron)
    return {
        "squadron_id": str(squadron.id),
        "name": squadron.name,
        "preset": preset.name if preset is not None else None,
        "nickname": squadron.nickname,
        "aircraft": squadron.aircraft.variant_id,
        "base_id": str(squadron.location.id),
        "max_size": squadron.max_size,
        "owned_aircraft": squadron.owned_aircraft,
        "pending_deliveries": squadron.pending_deliveries,
        "primary_task": squadron.primary_task.value,
        "auto_tasks": sorted(
            task.value for task in squadron.auto_assignable_mission_types
        ),
        "supported_tasks": [
            task.value for task in FlightType if squadron.capable_of(task)
        ],
        "livery": squadron.livery,
        "has_livery_set": bool(squadron.livery_set),
        "use_livery_set": squadron.use_livery_set,
    }


def configure_squadron(
    game: Game,
    squadron_id: str,
    *,
    name: str | None,
    nickname: str | None,
    max_size: int | None,
    primary_task: str | None,
    auto_tasks: list[str] | None,
    livery: str | None,
    use_livery_set: bool | None,
    side: Player = Player.BLUE,
) -> dict:
    if all(
        value is None
        for value in (
            name,
            nickname,
            max_size,
            primary_task,
            auto_tasks,
            livery,
            use_livery_set,
        )
    ):
        raise ValueError("Provide at least one squadron setting to change.")
    squadron = squadron_for(game.coalition_for(side), squadron_id)
    if name is not None and not name.strip():
        raise ValueError("Squadron name cannot be empty.")
    if max_size is not None and max_size < 1:
        raise ValueError("Maximum squadron size must be at least one.")
    supported = {task.value: task for task in FlightType if squadron.capable_of(task)}
    for task in [primary_task, *(auto_tasks or [])]:
        if task is not None and task not in supported:
            raise ValueError(f"{squadron.aircraft.variant_id} cannot perform {task}.")
    if use_livery_set and not squadron.livery_set:
        raise ValueError("This squadron has no configured livery set.")
    if name is not None:
        squadron.name = name
    if nickname is not None:
        squadron.nickname = nickname or None
    if max_size is not None:
        squadron.max_size = max_size
    if primary_task is not None:
        squadron.primary_task = supported[primary_task]
    if auto_tasks is not None:
        squadron.set_auto_assignable_mission_types(
            supported[task] for task in auto_tasks
        )
    if livery is not None:
        squadron.livery = None if livery == "auto" else livery
        squadron.use_livery_set = False
    if use_livery_set is not None:
        squadron.use_livery_set = use_livery_set
    return describe_squadron(squadron)


def ground_catalog(game: Game) -> dict[str, GroundUnitType]:
    return {unit.variant_id: unit for unit in game.blue.faction.ground_units}


def purchase_info(adapter: PurchaseAdapter[PurchaseItem], item: PurchaseItem) -> dict:
    return {
        "price": adapter.price_of(item),
        "owned": adapter.current_quantity_of(item),
        "pending": adapter.pending_delivery_quantity(item),
        "can_buy": adapter.can_buy(item),
        "can_sell": adapter.can_sell_or_cancel(item),
    }


def procurement_catalog(game: Game, base_id: str) -> dict:
    base = blue_base(game, base_id)
    ground = GroundUnitPurchaseAdapter(base, game.blue, game)
    aircraft = AircraftPurchaseAdapter(base)
    return {
        "turn": game.turn,
        "base_id": base_id,
        "budget": game.blue.budget,
        "ground_units": [
            {"unit": id_, "name": unit.display_name, **purchase_info(ground, unit)}
            for id_, unit in sorted(ground_catalog(game).items())
        ],
        "squadrons": [
            {"squadron_id": str(s.id), "name": s.name, **purchase_info(aircraft, s)}
            for s in sorted(base.squadrons, key=lambda squadron: squadron.name)
        ],
    }


def purchase_transaction(
    adapter: PurchaseAdapter[PurchaseItem], item: PurchaseItem, action: str, count: int
) -> dict:
    operation = adapter.buy if action == "buy" else adapter.sell
    operation(item, count)
    return {
        **purchase_info(adapter, item),
        "count": count,
        "action": action,
        "budget": adapter.coalition.budget,
    }


def procure(
    game: Game,
    action: str,
    count: int,
    base_id: str | None,
    unit_id: str | None,
    squadron_id: str | None,
) -> dict:
    if count < 1:
        raise ValueError("Quantity must be positive.")
    if squadron_id is not None:
        if unit_id is not None:
            raise ValueError("Use --unit with --base for ground orders.")
        squadron = blue_squadron(game, squadron_id)
        return {
            "squadron_id": squadron_id,
            **purchase_transaction(
                AircraftPurchaseAdapter(squadron.location), squadron, action, count
            ),
        }

    if base_id is None or unit_id is None:
        raise ValueError("Ground orders require --base and --unit.")
    base = blue_base(game, base_id)
    unit = ground_catalog(game).get(unit_id)
    if unit is None:
        raise ValueError(f"Unknown ground unit: {unit_id}. Use 'procure list'.")
    return {
        "base_id": base_id,
        "unit": unit_id,
        **purchase_transaction(
            GroundUnitPurchaseAdapter(base, game.blue, game), unit, action, count
        ),
    }


def describe_transfer(index: int, transfer: TransferOrder) -> dict:
    return {
        "index": index,
        "origin_id": str(transfer.origin.id),
        "destination_id": str(transfer.destination.id),
        "position_id": str(transfer.position.id),
        "origin": transfer.origin.name,
        "destination": transfer.destination.name,
        "airlift_requested": transfer.request_airflift,
        "transport": transfer.description,
        "units": {unit.variant_id: count for unit, count in transfer.units.items()},
    }


def transfers(game: Game) -> list[dict]:
    return [
        describe_transfer(index, order)
        for index, order in enumerate(game.blue.transfers)
    ]


def create_transfer(
    game: Game,
    origin_id: str,
    destination_id: str,
    quantities: Any,
    *,
    airlift: bool,
) -> dict:
    origin = blue_base(game, origin_id)
    destination = blue_base(game, destination_id)
    if origin == destination or not destination.can_deploy_ground_units:
        raise ValueError("Choose a different destination that can deploy ground units.")
    if not game.blue.transit_network.has_path_between(origin, destination):
        raise ValueError(f"No supply route from {origin.name} to {destination.name}.")
    if not isinstance(quantities, dict) or not quantities:
        raise ValueError(
            "Transfer units must be a nonempty JSON object of unit IDs and quantities."
        )
    catalog = ground_catalog(game)
    units = {}
    for unit_id, quantity in quantities.items():
        unit = catalog.get(unit_id)
        if unit is None or type(quantity) is not int or quantity < 1:
            raise ValueError(f"Invalid unit or quantity: {unit_id} = {quantity!r}.")
        if origin.base.total_units_of_type(unit) < quantity:
            raise ValueError(
                f"{origin.name} does not have {quantity} available {unit_id}."
            )
        units[unit] = quantity

    order = TransferOrder(origin, destination, units, request_airflift=airlift)
    pending = game.blue.transfers
    pending.new_transfer(order, game.conditions.start_time)
    return {"transfer": describe_transfer(pending.index_of_transfer(order), order)}


def cancel_transfer(game: Game, index: int) -> dict:
    pending = game.blue.transfers
    if not 0 <= index < pending.pending_transfer_count:
        raise ValueError(f"Unknown transfer index {index}. Use 'transfers list'.")
    order = pending.transfer_at_index(index)
    details = describe_transfer(index, order)
    pending.cancel_transfer(order)
    return {"canceled": details}


def relocate_squadron(
    game: Game,
    squadron_id: str,
    destination_id: str | None,
    *,
    instant: bool = False,
    side: Player = Player.BLUE,
) -> dict:
    squadron = squadron_for(game.coalition_for(side), squadron_id)
    if destination_id is None:
        squadron.cancel_relocation()
    else:
        destination = base_for(game, side, destination_id)
        if instant:
            squadron.relocate_immediately(destination, GameUpdateEvents())
        elif squadron.location == destination:
            raise ValueError(f"{squadron.name} is already based at {destination.name}.")
        else:
            squadron.plan_relocation(destination, game.conditions.start_time)
    return {
        "squadron_id": squadron_id,
        "base_id": str(squadron.location.id),
        "destination_id": (
            str(squadron.destination.id) if squadron.destination else None
        ),
    }


def reschedule_plan(game: Game) -> dict:
    now = game.conditions.start_time
    updated = packages_starting_before(game.blue.ato, now)
    for package in updated:
        package.set_tot_asap(now)
    return {
        "rescheduled": [
            {
                "target": package.target.name,
                "time_over_target": package.time_over_target.isoformat(),
            }
            for package in updated
        ]
    }


def roster_pilot(squadron: Squadron, index: int) -> Pilot:
    if not 0 <= index < len(squadron.current_roster):
        raise ValueError(f"Unknown pilot index {index} in {squadron.name}.")
    return squadron.current_roster[index]


def describe_pilot(squadron: Squadron, index: int, pilot: Pilot) -> dict:
    return {
        "index": index,
        "name": pilot.name,
        "player": pilot.player,
        "status": pilot.status.value,
        "available": pilot.status is PilotStatus.Active
        and any(available is pilot for available in squadron.available_pilots),
        "missions_flown": pilot.record.missions_flown,
    }


def squadron_roster(
    game: Game, squadron_id: str, *, side: Player = Player.BLUE
) -> dict:
    squadron = squadron_for(game.coalition_for(side), squadron_id)
    return {
        "turn": game.turn,
        "squadron_id": squadron_id,
        "pilots": [
            describe_pilot(squadron, index, pilot)
            for index, pilot in enumerate(squadron.current_roster)
        ],
    }


def update_pilot(
    game: Game,
    squadron_id: str,
    index: int,
    name: str | None,
    player: bool | None,
    leave: bool | None,
    *,
    side: Player = Player.BLUE,
) -> dict:
    squadron = squadron_for(game.coalition_for(side), squadron_id)
    pilot = roster_pilot(squadron, index)
    if name is not None:
        if not name.strip():
            raise ValueError("Pilot name cannot be blank.")
        pilot.name = name
    if player is not None:
        if not pilot.alive or not squadron.aircraft.flyable:
            raise ValueError(
                "Only living pilots with player-flyable aircraft can change role."
            )
        pilot.player = player
    if leave is not None and leave != pilot.on_leave:
        if leave:
            squadron.send_on_leave(pilot)
        else:
            squadron.return_from_leave(pilot)
    return {"squadron_id": squadron_id, "pilot": describe_pilot(squadron, index, pilot)}
