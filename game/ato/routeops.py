"""Waypoint edits shared by the map server and campaign commands."""

from __future__ import annotations

from typing import TYPE_CHECKING

from .flightwaypointtype import FlightWaypointType

if TYPE_CHECKING:
    from dcs import Point

    from .flight import Flight
    from .flightwaypoint import FlightWaypoint


BULK_ALTITUDE_SKIP_TYPES = frozenset(
    {
        FlightWaypointType.TAKEOFF,
        FlightWaypointType.DESCENT_POINT,
        FlightWaypointType.LANDING_POINT,
        FlightWaypointType.DIVERT,
        FlightWaypointType.CARGO_STOP,
        FlightWaypointType.TARGET_POINT,
        FlightWaypointType.TARGET_GROUP_LOC,
        FlightWaypointType.TARGET_SHIP,
        FlightWaypointType.PICKUP_ZONE,
        FlightWaypointType.DROPOFF_ZONE,
        FlightWaypointType.REFUEL,
        FlightWaypointType.RECOVERY_TANKER,
        FlightWaypointType.BULLSEYE,
    }
)


def is_bulk_altitude_editable(waypoint: FlightWaypoint) -> bool:
    return (
        waypoint.waypoint_type not in BULK_ALTITUDE_SKIP_TYPES
        and waypoint.alt_type != "RADIO"
    )


def move_waypoint(flight: Flight, waypoint: FlightWaypoint, point: Point) -> list[Flight]:
    waypoint.position = point
    updated = [flight]
    shared = flight.package.waypoints
    if flight is not flight.package.primary_flight or shared is None:
        return updated

    kind = waypoint.waypoint_type
    ingress = "INGRESS" in kind.name
    if kind is FlightWaypointType.JOIN:
        shared.join = point
    elif kind is FlightWaypointType.SPLIT:
        shared.split = point
    elif kind is FlightWaypointType.REFUEL:
        shared.refuel = point
    elif ingress:
        shared.ingress = point
        shared.initial = shared.get_initial_point(point, flight.package.target.position)
    else:
        return updated

    for other in flight.package.flights:
        if other is flight:
            continue
        for other_waypoint in other.flight_plan.iter_waypoints():
            other_kind = other_waypoint.waypoint_type
            if other_kind is kind or (ingress and "INGRESS" in other_kind.name):
                other_waypoint.position = point.new_in_same_map(point.x, point.y)
                updated.append(other)
                break
    return updated
