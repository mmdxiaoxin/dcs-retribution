"""Inspect and edit theater ground objects in a campaign draft."""

from argparse import Namespace
from uuid import UUID

from game import Game
from game.config import REWARDS
from game.theater.groundobject_management import (
    can_trade_ground_object,
    disband_ground_object,
    repair_ground_unit,
    update_ground_object,
)
from game.theater.theatergroundobject import TheaterGroundObject
from game.utils import Heading


def ground_object(game: Game, identifier: str) -> TheaterGroundObject:
    try:
        return game.db.tgos.get(UUID(identifier))
    except (KeyError, ValueError) as exc:
        raise ValueError(
            f"Unknown ground object: {identifier}. Use 'map show'."
        ) from exc


def describe_ground_object(game: Game, target: TheaterGroundObject) -> dict:
    units = []
    for unit in target.units:
        unit_type = unit.unit_type
        units.append(
            {
                "id": unit.id,
                "name": unit.unit_name,
                "type": unit.type.id,
                "alive": unit.alive,
                "repair_cost": (
                    unit_type.price
                    if not unit.alive and unit.repairable and unit_type is not None
                    else None
                ),
            }
        )
    return {
        "id": str(target.id),
        "name": target.name,
        "side": target.control_point.captured.name.lower(),
        "category": target.category,
        "heading": target.heading.degrees,
        "hidden_on_mfd": target.hide_on_mfd,
        "value": target.value,
        "can_trade": can_trade_ground_object(game, target),
        "income": REWARDS.get(target.category, 0)
        * sum(static.alive for static in target.statics),
        "units": units,
    }


def edit_ground_object(game: Game, args: Namespace) -> dict:
    target = ground_object(game, args.object)
    change = {}
    if args.action == "repair":
        unit = next((unit for unit in target.units if unit.id == args.unit), None)
        if unit is None:
            raise ValueError(f"Unknown unit {args.unit} in {target.name}.")
        change["repair_cost"] = repair_ground_unit(game, unit)
    elif args.action == "disband":
        change["sale_value"] = disband_ground_object(game, target)
    else:
        if args.heading is None and not args.face_conflict and args.hidden is None:
            raise ValueError("Provide a heading or MFD visibility change.")
        if args.heading is not None or args.face_conflict:
            if target.control_point.captured.name.lower() != args.side:
                raise ValueError("Select a ground object held by the requested side.")
            if args.face_conflict:
                heading = game.theater.heading_to_conflict_from(target.position)
                if heading is None:
                    raise ValueError("There is no active front to face.")
            else:
                if not 0 <= args.heading <= 359:
                    raise ValueError("Heading must be from 0 through 359 degrees.")
                heading = Heading.from_degrees(args.heading)
            target.rotate(heading)
        if args.hidden is not None:
            target.hide_on_mfd = args.hidden
    update_ground_object(game, target)
    return {
        **describe_ground_object(game, target),
        **change,
        "budget": target.coalition.budget,
    }
