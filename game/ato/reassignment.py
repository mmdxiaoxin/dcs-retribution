"""Shared planning operation for moving a flight to another squadron."""

from __future__ import annotations

from typing import TYPE_CHECKING

from game.ato.closestairfields import ObjectiveDistanceCache
from game.ato.flight import Flight
from game.ato.flightmember import apply_default_player_laser_code
from game.theater import OffMapSpawn
from game.utils import nautical_miles

if TYPE_CHECKING:
    from datetime import datetime

    from game.squadrons import Squadron
    from game.theater import ControlPoint


def reassignment_candidates(flight: Flight) -> list[Squadron]:
    if not flight.state.cancelable:
        return []
    candidates = flight.coalition.air_wing.best_squadrons_for(
        flight.package.target,
        flight.flight_type,
        flight.count,
        flight.is_helo,
        this_turn=True,
        ignore_range=True,
    )
    return [
        squadron
        for squadron in candidates
        if squadron is not flight.squadron
        and flight.count <= squadron.aircraft.max_group_size
        and (not flight.client_count or squadron.aircraft.flyable)
        and (flight.cargo is None or squadron.location == flight.departure)
    ]


def reassignment_divert(flight: Flight, squadron: Squadron) -> ControlPoint | None:
    closest = ObjectiveDistanceCache.get_closest_airfields(flight.package.target)
    return next(
        (
            base
            for base in closest.operational_airfields_within(nautical_miles(150))
            if base.captured == flight.coalition.player
            and base != squadron.location
            and base.can_operate(squadron.aircraft)
            and not isinstance(base, OffMapSpawn)
        ),
        None,
    )


def reassign_flight(flight: Flight, squadron: Squadron, now: datetime) -> Flight:
    if squadron not in reassignment_candidates(flight):
        raise ValueError("The selected squadron cannot take over this flight.")
    from game.transfers import Airlift

    package = flight.package
    index = package.flights.index(flight)
    offset = flight.flight_plan.tot_offset
    previous_waypoints, previous_tot = package.waypoints, package.time_over_target
    game = flight.coalition.game
    replacement = Flight(
        package,
        squadron,
        flight.count,
        flight.flight_type,
        squadron.location.required_aircraft_start_type or flight.start_type,
        reassignment_divert(flight, squadron),
        custom_name=flight.custom_name,
        cargo=flight.cargo,
        frequency=flight.frequency,
        channel=flight.tacan,
        callsign_tcn=flight.tcn_name,
    )
    role_changes = []
    package.flights[index] = replacement
    try:
        for before, after in zip(flight.iter_members(), replacement.iter_members()):
            if after.pilot is None:
                raise ValueError("The selected squadron cannot supply all pilots.")
            role_changes.append((after.pilot, after.pilot.player))
            after.pilot.player = before.is_player
            apply_default_player_laser_code(
                after, game.settings, game.laser_code_registry
            )
        replacement.recreate_flight_plan()
        replacement.flight_plan.tot_offset = offset
        if package.auto_asap:
            package.set_tot_asap(now)
        game.db.flights.add(replacement.id, replacement)
    except Exception:
        package.flights[index] = flight
        package.waypoints, package.time_over_target = previous_waypoints, previous_tot
        for pilot, old_role in role_changes:
            pilot.player = old_role
        replacement.return_pilots_and_aircraft()
        raise
    game.db.flights.remove(flight.id)
    flight.return_pilots_and_aircraft()
    if flight.cargo is not None and isinstance(flight.cargo.transport, Airlift):
        flight.cargo.transport.flight = replacement
    return replacement
