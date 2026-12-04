"""Campaign waypoint presets shared by CLI and GUI editors."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from game.missiongenerator.frontlineconflictdescription import (
    FrontLineConflictDescription,
)
from game.theater.controlpoint import ControlPointType
from game.theater.player import Player
from game.utils import meters

from .flightwaypoint import FlightWaypoint
from .flightwaypointtype import FlightWaypointType

if TYPE_CHECKING:
    from game import Game


@dataclass(frozen=True)
class WaypointPreset:
    id: str
    category: str
    waypoint: FlightWaypoint
    location_id: str | None = None
    side: Player | None = None


def waypoint_presets(game: Game) -> list[WaypointPreset]:
    presets = []
    for front in game.theater.conflicts():
        position, *_ = FrontLineConflictDescription.frontline_position(
            front, game.theater, game.settings
        )
        name = f"Frontline {front.name} [CAS]"
        waypoint = FlightWaypoint(
            name,
            FlightWaypointType.CUSTOM,
            position,
            meters(800),
            alt_type="RADIO",
            pretty_name=name,
            description="Frontline",
        )
        presets.append(WaypointPreset(f"frontline:{front.id}", "frontline", waypoint))

    for tgo in game.theater.ground_objects:
        friendly = tgo.is_friendly(to_player=Player.BLUE)
        for number, target in enumerate(tgo.strike_targets):
            name = f"[{tgo.obj_name}] : {target.name} #{number}"
            waypoint = FlightWaypoint(
                name,
                (
                    FlightWaypointType.CUSTOM
                    if friendly
                    else FlightWaypointType.TARGET_POINT
                ),
                target.position,
                meters(0),
                alt_type="RADIO",
                pretty_name=name,
                description=f"{'Friendly' if friendly else 'Enemy'} unit: {target.name}",
                targets=[target],
                obj_name=tgo.obj_name,
            )
            presets.append(
                WaypointPreset(
                    f"unit:{tgo.id}:{target.id}",
                    "unit",
                    waypoint,
                    str(tgo.id),
                    tgo.control_point.captured,
                )
            )

    for base in game.theater.controlpoints:
        if base.captured.is_neutral:
            continue
        kind = {
            ControlPointType.AIRCRAFT_CARRIER_GROUP: "Aircraft Carrier Group",
            ControlPointType.LHA_GROUP: "LHA Group",
        }.get(base.cptype, "Airbase")
        friendly = "Friendly" if base.captured.is_blue else "Enemy"
        waypoint = FlightWaypoint(
            base.name,
            FlightWaypointType.CUSTOM,
            base.position,
            meters(0),
            alt_type="RADIO",
            pretty_name=f"{base.name} ({kind})",
            description=f"Position of {base.name} [{friendly} Airbase]",
        )
        presets.append(
            WaypointPreset(
                f"airbase:{base.id}", "airbase", waypoint, side=base.captured
            )
        )
    return presets


def select_preset_waypoints(
    presets: list[WaypointPreset], identifier: str, include_location: bool
) -> list[FlightWaypoint]:
    selected = next((preset for preset in presets if preset.id == identifier), None)
    if selected is None:
        return []
    waypoints = [selected.waypoint]
    if include_location and selected.location_id is not None:
        waypoints.extend(
            preset.waypoint
            for preset in presets
            if preset.id != identifier and preset.location_id == selected.location_id
        )
    return waypoints
