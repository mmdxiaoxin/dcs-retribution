"""Inspect and edit waypoints in the current campaign draft."""

from argparse import Namespace
from math import isfinite

from game import Game
from game.ato.flight import Flight
from game.ato.flightplans.custom import CustomFlightPlan
from game.ato.flightplans.formationattack import FormationAttackFlightPlan
from game.ato.flightplans.standard import StandardLayout
from game.ato.flightplans.waypointbuilder import WaypointBuilder
from game.ato.flightwaypoint import FlightWaypoint
from game.ato.routeops import is_bulk_altitude_editable, move_waypoint
from game.ato.waypoint_presets import select_preset_waypoints, waypoint_presets
from game.utils import feet

from .headless_flights import blue_flight, flight_task


def waypoint_list(flight: Flight) -> dict:
    return {
        "flight_id": str(flight.id),
        "custom_plan": flight.flight_plan.is_custom,
        "replan_tasks": [task.value for task in flight.replanning_tasks()],
        "waypoints": [
            {
                "index": index,
                "name": waypoint.display_name,
                "type": waypoint.waypoint_type.name,
                "x": waypoint.x,
                "y": waypoint.y,
                "altitude_feet": waypoint.alt.feet,
                "altitude_reference": waypoint.alt_type,
                "cruise_altitude_editable": is_bulk_altitude_editable(waypoint),
            }
            for index, waypoint in enumerate(flight.flight_plan.waypoints)
        ],
    }


def preset_catalog(game: Game) -> dict:
    return {
        "turn": game.turn,
        "presets": [
            {
                "id": preset.id,
                "category": preset.category,
                "name": preset.waypoint.display_name,
                "location_id": preset.location_id,
                "side": preset.side.name.lower() if preset.side is not None else None,
                "x": preset.waypoint.x,
                "y": preset.waypoint.y,
            }
            for preset in waypoint_presets(game)
        ],
    }


def get_waypoint(flight: Flight, index: int) -> FlightWaypoint:
    waypoints = flight.flight_plan.waypoints
    if not 0 <= index < len(waypoints):
        raise ValueError(f"Unknown waypoint index: {index}. Use 'waypoints list'.")
    return waypoints[index]


def insert_nav(flight: Flight, after: int) -> None:
    waypoint = get_waypoint(flight, after)
    waypoints = flight.flight_plan.waypoints
    following = waypoints[after + 1] if after + 1 < len(waypoints) else None
    layout = flight.flight_plan.layout
    if isinstance(layout, StandardLayout) and layout.add_waypoint(waypoint, following):
        return
    if isinstance(flight.flight_plan, CustomFlightPlan):
        layout.custom_waypoints.insert(
            after, StandardLayout.get_midpoint(waypoint, following)
        )
        return
    raise ValueError("Cannot insert a NAV point after the selected waypoint in this plan.")


def delete_waypoint(flight: Flight, waypoint: FlightWaypoint, allow_custom: bool) -> None:
    plan = flight.flight_plan
    if isinstance(plan, FormationAttackFlightPlan):
        targets = plan.target_area_waypoint.targets
        if len(targets) > 1 and waypoint in targets:
            targets.remove(waypoint)
            return
    if plan.layout.delete_waypoint(waypoint):
        return
    if not plan.is_custom:
        if not allow_custom:
            raise ValueError("This waypoint requires --custom to convert its flight plan.")
        flight.degrade_to_custom_flight_plan()
    flight.flight_plan.layout.custom_waypoints.remove(waypoint)


def edit_waypoints(game: Game, args: Namespace) -> dict:
    flight = blue_flight(game, args.flight)
    affected = [flight]
    if args.action == "insert-nav":
        insert_nav(flight, args.index)
    elif args.action == "replan":
        flight.replan_task(flight_task(args.task), game.conditions.start_time)
    elif args.action == "append-preset":
        waypoints = select_preset_waypoints(
            waypoint_presets(game), args.preset, args.include_location
        )
        if not waypoints:
            raise ValueError("Unknown waypoint preset. Use 'waypoints presets'.")
        flight.flight_plan.layout.custom_waypoints.extend(waypoints)
    elif args.action == "append-rtb":
        if not flight.flight_plan.is_custom:
            flight.degrade_to_custom_flight_plan()
        flight.flight_plan.layout.custom_waypoints.append(
            WaypointBuilder(flight).land(flight.arrival)
        )
    elif args.action == "altitude":
        if not 0 <= args.feet <= 60000:
            raise ValueError("Cruise altitude must be between 0 and 60000 feet.")
        selected = (
            flight.flight_plan.waypoints
            if args.index is None
            else [get_waypoint(flight, args.index)]
        )
        eligible = [waypoint for waypoint in selected if is_bulk_altitude_editable(waypoint)]
        if not eligible:
            raise ValueError("No selected waypoint accepts a cruise altitude edit.")
        for waypoint in eligible:
            waypoint.alt = feet(args.feet)
    else:
        waypoint = get_waypoint(flight, args.index)
        if args.action == "rename":
            waypoint.apply_name_edit(args.name)
        elif args.index == 0:
            raise ValueError("The departure waypoint cannot be moved or deleted.")
        elif args.action == "move":
            if not isfinite(args.x) or not isfinite(args.y):
                raise ValueError("Map coordinates must be finite numbers.")
            affected = move_waypoint(
                flight, waypoint, waypoint.position.new_in_same_map(args.x, args.y)
            )
        else:
            delete_waypoint(flight, waypoint, args.custom)

    if flight.package.auto_asap and args.action != "replan":
        flight.package.set_tot_asap(game.conditions.start_time)
    return {
        **waypoint_list(flight),
        "updated_flights": [str(item.id) for item in affected],
    }
