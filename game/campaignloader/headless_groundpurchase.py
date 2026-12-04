"""Choose and purchase a theater ground-object layout from the CLI."""

from __future__ import annotations

import json
from argparse import Namespace
from typing import TYPE_CHECKING

from game.theater.groundobject_management import (
    GroundObjectOrder,
    can_trade_ground_object,
    replace_ground_object,
    replacement_force_groups,
    update_ground_object,
)

from .headless_groundobjects import describe_ground_object, ground_object

if TYPE_CHECKING:
    from game import Game


def ground_purchase(game: Game, args: Namespace) -> dict:
    target = ground_object(game, args.object)
    groups = replacement_force_groups(target)
    if args.action == "options":
        return {
            "object_id": str(target.id),
            "can_trade": can_trade_ground_object(game, target),
            "groups": [
                {
                    "name": group.name,
                    "layouts": sorted(layout.name for layout in group.layouts),
                }
                for group in groups
            ],
        }
    matching = [group for group in groups if group.name == args.group]
    if len(matching) != 1:
        raise ValueError(
            "Choose a unique compatible group from 'ground-objects options'."
        )
    force_group = matching[0]
    layouts = [layout for layout in force_group.layouts if layout.name == args.layout]
    if len(layouts) != 1:
        raise ValueError(
            "Choose a unique layout for that group from 'ground-objects options'."
        )
    layout = layouts[0]
    slots = [
        (group.group_name, slot)
        for group in layout.groups
        for slot in group.unit_groups
    ]
    selected = slot_overrides(args, len(slots))
    orders = []
    details = []
    for number, (group_name, slot) in enumerate(slots, start=1):
        options = {
            **{
                unit.variant_id: (unit.dcs_unit_type, unit.price)
                for unit in force_group.unit_types_for_group(slot)
            },
            **{unit.id: (unit, 0) for unit in force_group.statics_for_group(slot)},
        }
        row = selected.get(number, {})
        unit = row.get("unit", min(options, default=None))
        default_count = min(slot.unit_count) if slot.unit_count else slot.max_size
        count = row.get("count", default_count if options else 0)
        if type(count) is not int or not 0 <= count <= slot.max_size:
            raise ValueError(
                f"Slot {number} count must be from zero through {slot.max_size}."
            )
        if not count and not slot.optional:
            raise ValueError(f"Slot {number} is required and needs at least one unit.")
        if count:
            if not isinstance(unit, str) or unit not in options:
                raise ValueError(
                    f"Selected unit is unavailable in slot {number}. Run 'ground-objects quote'."
                )
            unit_type, price = options[unit]
            orders.append(GroundObjectOrder(group_name, slot, unit_type, count, price))
        details.append(
            {
                "slot": number,
                "group": group_name,
                "name": slot.name,
                "optional": slot.optional,
                "max_count": slot.max_size,
                "unit": unit if count else None,
                "count": count,
                "options": [
                    {"unit": option, "price": options[option][1]}
                    for option in sorted(options)
                ],
            }
        )
    if not orders:
        raise ValueError("The replacement needs at least one enabled group.")
    cost = sum(order.count * order.unit_price for order in orders)
    charged = cost - target.value if game.turn else 0
    result = {
        "object_id": str(target.id),
        "group": force_group.name,
        "layout": layout.name,
        "slots": details,
        "price": cost,
        "trade_in": target.value,
        "charged": charged,
        "affordable": charged <= target.coalition.budget
        and can_trade_ground_object(game, target),
    }
    if args.action == "replace":
        replace_ground_object(game, target, force_group, orders)
        update_ground_object(game, target)
        result.update(
            budget=target.coalition.budget,
            ground_object=describe_ground_object(game, target),
        )
    return result


def slot_overrides(args: Namespace, size: int) -> dict[int, dict]:
    if args.selection is None:
        return {}
    rows = json.loads(args.selection.read_text(encoding="utf-8-sig"))
    if not isinstance(rows, list):
        raise ValueError("The selection file must contain an array of slot overrides.")
    result = {}
    for row in rows:
        if not isinstance(row, dict) or row.keys() - {"slot", "unit", "count"}:
            raise ValueError(
                "A slot override must contain slot and optional unit and count."
            )
        number = row.get("slot")
        if type(number) is not int or not 1 <= number <= size or number in result:
            raise ValueError(
                "Each override must select a different slot from the quote."
            )
        result[number] = row
    return result
