"""Map data and planned destinations for a campaign workspace."""

from argparse import Namespace
from math import isfinite
from pathlib import Path
from uuid import UUID

from dcs.mapping import LatLng, Point

from game import Game
from game.server.combat.models import FrozenCombatJs
from game.server.game.models import GameJs
from game.theater.controlpoint import ControlPoint
from game.theater.mapmovement import movable_subject, set_map_destination
from game.theater.theatergroundobject import TheaterGroundObject

from .headless_simulation import SIMULATION_CHECKPOINT, load_simulation


def map_snapshot(game: Game) -> dict:
    return {"turn": game.turn, **GameJs.from_game(game).model_dump(mode="json")}


def simulation_map_snapshot(revision: Path) -> dict:
    checkpoint = revision / SIMULATION_CHECKPOINT
    if not checkpoint.is_file():
        raise ValueError("No paused simulation. Use 'simulation start' first.")
    simulation = load_simulation(checkpoint)
    game = simulation.game
    return {
        **map_snapshot(game),
        "simulation_time": simulation.time.isoformat(),
        "combats": [
            FrozenCombatJs.for_combat(combat, game.theater).model_dump(mode="json")
            for combat in simulation.aircraft_simulation.combats
        ],
    }


def map_object(game: Game, args: Namespace) -> ControlPoint | TheaterGroundObject:
    try:
        if args.base is not None:
            return game.theater.find_control_point_by_id(UUID(args.base))
        return game.db.tgos.get(UUID(args.object))
    except (KeyError, ValueError) as error:
        identifier = args.base if args.base is not None else args.object
        raise ValueError(
            f"Unknown map object: {identifier}. Use 'map show'."
        ) from error


def map_point(game: Game, args: Namespace) -> Point:
    if (
        args.x is not None
        and args.y is not None
        and args.lat is None
        and args.lng is None
    ):
        if not isfinite(args.x) or not isfinite(args.y):
            raise ValueError("Map coordinates must be finite numbers.")
        return game.point_in_world(args.x, args.y)
    if (
        args.lat is not None
        and args.lng is not None
        and args.x is None
        and args.y is None
    ):
        if not (-90 <= args.lat <= 90 and -180 <= args.lng <= 180):
            raise ValueError("Latitude or longitude is outside its range.")
        return Point.from_latlng(LatLng(args.lat, args.lng), game.theater.terrain)
    raise ValueError("Provide either --x and --y or --lat and --lng.")


def destination_range(game: Game, args: Namespace) -> dict:
    subject = movable_subject(map_object(game, args))
    return {
        "id": str(subject.id),
        "in_range": subject.destination_in_range(map_point(game, args)),
    }


def edit_destination(game: Game, args: Namespace) -> dict:
    subject = map_object(game, args)
    point = map_point(game, args) if args.action == "move" else None
    set_map_destination(game.theater, subject, point)
    return {
        "id": str(subject.id),
        "destination": {"x": point.x, "y": point.y} if point is not None else None,
    }
