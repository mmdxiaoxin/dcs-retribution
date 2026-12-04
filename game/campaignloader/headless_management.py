"""Headless campaign operations backed by the same models as the desktop UI."""

from typing import TypeVar

from game import Game
from game.dcs.groundunittype import GroundUnitType
from game.purchaseadapter import (
    AircraftPurchaseAdapter,
    GroundUnitPurchaseAdapter,
    PurchaseAdapter,
)
from game.squadrons import Squadron
from game.theater import ControlPoint

PurchaseItem = TypeVar("PurchaseItem")


def blue_base(game: Game, base_id: str) -> ControlPoint:
    for base in game.theater.player_points():
        if str(base.id) == base_id:
            return base
    raise ValueError(f"Unknown blue base: {base_id}. Use 'bases list --side blue'.")


def blue_squadron(game: Game, squadron_id: str) -> Squadron:
    for squadron in game.blue.air_wing.iter_squadrons():
        if str(squadron.id) == squadron_id:
            return squadron
    raise ValueError(
        f"Unknown blue squadron: {squadron_id}. Use 'squadrons list --side blue'."
    )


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
