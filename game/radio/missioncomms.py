"""Radio choices reused by Qt and headless mission editors."""

from __future__ import annotations

from typing import TYPE_CHECKING

from game.ato import Flight
from game.dcs.beacons import Beacons
from game.theater import NavalControlPoint

from .radios import MHz, RadioRange, kHz
from .tacan import TacanChannel

if TYPE_CHECKING:
    from game import Game


def frequency_ranges(container: object) -> list[RadioRange]:
    if (
        isinstance(container, Flight)
        and container.unit_type.intra_flight_radio is not None
    ):
        return list(container.unit_type.intra_flight_radio.ranges)
    return [RadioRange(MHz(30), MHz(400), kHz(25))]


def link4_ranges() -> list[RadioRange]:
    return [RadioRange(MHz(225), MHz(400), kHz(25))]


def unavailable_blue_tacan(game: Game, exclude: object = None) -> set[TacanChannel]:
    channels = set()
    for package in game.blue.ato.packages:
        for flight in package.flights:
            if flight is not exclude and flight.tacan is not None:
                channels.add(flight.tacan)
    for base in game.theater.player_points():
        if base is not exclude and isinstance(base, NavalControlPoint) and base.tacan:
            channels.add(base.tacan)
    for beacon in Beacons.iter_theater(game.theater):
        if beacon.occupies_tacan_channel and beacon.tacan_channel is not None:
            channels.add(beacon.tacan_channel)
    return channels
