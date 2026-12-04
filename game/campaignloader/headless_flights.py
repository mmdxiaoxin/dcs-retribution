"""Create and edit the campaign's planned blue flights."""

from collections.abc import Iterator
from datetime import datetime, timedelta

from game import Game
from game.ato import Flight, FlightType, Package
from game.ato.flightmember import apply_default_player_laser_code
from game.ato.reassignment import reassign_flight, reassignment_candidates
from game.ato.starttype import StartType
from game.commander.manualpackage import (
    NO_CAS_SUPPORT,
    PRIMARY_TASKS,
    SUPPORT_TASKS,
    plan_requested_package,
)
from game.commander.missionproposals import ProposedFlight
from game.dcs.aircrafttype import AircraftType
from game.squadrons.pilot import PilotStatus
from game.theater import ControlPoint, FrontLine, OffMapSpawn
from game.theater.player import Player
from game.theater.theatergroundobject import TheaterGroundObject

from .headless_management import blue_base, blue_squadron, roster_pilot

Target = ControlPoint | FrontLine | TheaterGroundObject


def targets(game: Game) -> Iterator[Target]:
    yield from game.theater.controlpoints
    yield from game.theater.conflicts()
    yield from game.theater.ground_objects


def target_catalog(game: Game, side: Player = Player.BLUE) -> dict:
    entries = []
    for target in targets(game):
        tasks = list(target.mission_types(side))
        entries.append(
            {
                "id": str(target.id),
                "name": target.name,
                "tasks": [task.value for task in tasks],
                "automatic_package_tasks": [
                    task.value for task in tasks if task in PRIMARY_TASKS
                ],
            }
        )
    return {
        "turn": game.turn,
        "side": side.name.lower(),
        "automatic_package_support": sorted(task.value for task in SUPPORT_TASKS),
        "unavailable_for_cas": sorted(task.value for task in NO_CAS_SUPPORT),
        "targets": entries,
    }


def blue_package(game: Game, index: int) -> Package:
    if not 0 <= index < len(game.blue.ato.packages):
        raise ValueError(f"Unknown blue package index: {index}. Use 'packages list'.")
    return game.blue.ato.packages[index]


def blue_flight(game: Game, flight_id: str) -> Flight:
    for package in game.blue.ato.packages:
        for flight in package.flights:
            if str(flight.id) == flight_id:
                return flight
    raise ValueError(f"Unknown blue flight: {flight_id}. Use 'packages list'.")


def package_details(game: Game, package: Package, side: Player = Player.BLUE) -> dict:
    return {
        "index": game.coalition_for(side).ato.packages.index(package),
        "name": package.custom_name,
        "target": package.target.name,
        "time_over_target": package.time_over_target.isoformat(),
        "auto_asap": package.auto_asap,
    }


def configure_package(
    game: Game, package: Package, name: str | None, tot: datetime | None, asap: bool
) -> dict:
    now = game.conditions.start_time
    if name is not None:
        package.custom_name = name or None
    if tot is not None:
        if (tot.utcoffset() is None) != (now.utcoffset() is None):
            raise ValueError("Use the same timezone convention as the campaign start time.")
        package.auto_asap = False
        package.time_over_target = tot
    elif asap:
        package.auto_asap = True
        package.set_tot_asap(now)
    return {"package": package_details(game, package)}


def target_for(game: Game, target_id: str) -> Target:
    target = next((item for item in targets(game) if str(item.id) == target_id), None)
    if target is None:
        raise ValueError(f"Unknown target: {target_id}. Use 'plan targets'.")
    return target


def create_package(
    game: Game, target_id: str, name: str | None, tot: datetime | None
) -> dict:
    package = Package(target_for(game, target_id), game.db.flights)
    game.blue.ato.add_package(package)
    return configure_package(game, package, name, tot, asap=tot is None)


def auto_create_package(
    game: Game, side: Player, target_id: str, name: str | None, rows: object
) -> dict:
    if not isinstance(rows, list) or not rows:
        raise ValueError("Provide a JSON array of flights, starting with the primary flight.")
    flights = []
    for index, row in enumerate(rows, start=1):
        if not isinstance(row, dict) or not isinstance(row.get("task"), str):
            raise ValueError(f"Flight {index} needs a task name and aircraft count.")
        if row.keys() - {"task", "count", "aircraft"}:
            raise ValueError(f"Flight {index} accepts only task, count and aircraft.")
        count = row.get("count")
        if type(count) is not int or not 1 <= count <= 4:
            raise ValueError(f"Flight {index} must request between one and four aircraft.")
        aircraft = row.get("aircraft")
        if aircraft is not None and not isinstance(aircraft, str):
            raise ValueError(f"Flight {index} aircraft must be an aircraft variant ID.")
        try:
            preferred = AircraftType.named(aircraft) if aircraft else None
        except KeyError as exc:
            raise ValueError(f"Unknown aircraft type: {aircraft}.") from exc
        flights.append(
            ProposedFlight(flight_task(row["task"]), count, preferred_type=preferred)
        )
    coalition = game.coalition_for(side)
    package = plan_requested_package(
        coalition, target_for(game, target_id), flights, game.conditions.start_time
    )
    if package is None:
        raise ValueError("Automatic package planning could not allocate aircraft or pilots.")
    package.custom_name = name or None
    coalition.ato.add_package(package)
    return {
        "side": side.name.lower(),
        "package": package_details(game, package, side),
        "flights": [
            {
                "flight_id": str(flight.id),
                "task": flight.flight_type.value,
                "aircraft": flight.unit_type.variant_id,
                "count": flight.count,
                "player_slots": flight.client_count,
            }
            for flight in package.flights
        ],
    }


def cancel_package(game: Game, index: int) -> dict:
    package = blue_package(game, index)
    details = package_details(game, package)
    game.blue.ato.remove_package(package)
    return {"canceled": details}


def clone_package(game: Game, index: int) -> dict:
    clone = Package.clone_package(blue_package(game, index))
    game.blue.ato.add_package(clone)
    return {
        "package": package_details(game, clone),
        "flights": [flight_details(game, flight) for flight in clone.flights],
    }


def clone_flight(game: Game, flight_id: str) -> dict:
    source = blue_flight(game, flight_id)
    clone = Flight.clone_flight(source)
    source.package.add_flight(clone)
    return flight_details(game, clone)


def squadron_options(game: Game, flight_id: str) -> dict:
    flight = blue_flight(game, flight_id)
    return {
        "flight_id": flight_id,
        "squadrons": [
            {
                "id": str(squadron.id),
                "name": squadron.name,
                "aircraft": squadron.aircraft.variant_id,
                "base": squadron.location.name,
            }
            for squadron in reassignment_candidates(flight)
        ],
    }


def change_squadron(game: Game, flight_id: str, squadron_id: str) -> dict:
    flight = blue_flight(game, flight_id)
    squadron = blue_squadron(game, squadron_id)
    replacement = reassign_flight(flight, squadron, game.conditions.start_time)
    return {**flight_details(game, replacement), "replaced_flight_id": flight_id}


def flight_task(name: str) -> FlightType:
    try:
        return FlightType.from_name(name)
    except KeyError as error:
        raise ValueError(f"Unknown flight task: {name}.") from error


def set_player_slots(game: Game, flight: Flight, slots: int) -> None:
    if not 0 <= slots <= flight.count:
        raise ValueError("Player slots must be between zero and the flight size.")
    if slots and not flight.unit_type.flyable:
        raise ValueError(f"{flight.unit_type} is not player-flyable.")
    for index, member in enumerate(flight.iter_members()):
        pilot = member.pilot
        if pilot is None:
            if index < slots:
                raise ValueError("An assigned pilot is required for every player slot.")
            continue
        if pilot.player == (index < slots):
            continue
        pilot.player = index < slots
        if pilot.player:
            if member.tgp_laser_code is None:
                apply_default_player_laser_code(member, game.settings, game.laser_code_registry)
        elif member.tgp_laser_code is not None:
            member.release_tgp_laser_code()


def flight_details(game: Game, flight: Flight) -> dict:
    plan = flight.flight_plan
    return {
        "flight_id": str(flight.id),
        "name": flight.custom_name,
        "package": package_details(game, flight.package),
        "squadron_id": str(flight.squadron.id),
        "type": flight.flight_type.value,
        "start_type": flight.start_type.value,
        "aircraft_count": flight.count,
        "player_slots": flight.client_count,
        "departure_id": str(flight.departure.id),
        "arrival_id": str(flight.arrival.id),
        "divert_id": str(flight.divert.id) if flight.divert else None,
        "tot_offset_seconds": int(plan.tot_offset.total_seconds()),
        "time_over_target": plan.tot.isoformat(),
        "startup_time": plan.startup_time().isoformat(),
    }


def add_flight(
    game: Game,
    index: int,
    squadron_id: str,
    task_name: str,
    count: int,
    slots: int | None,
    start: str | None,
    divert_id: str | None,
    name: str | None,
) -> dict:
    package = blue_package(game, index)
    squadron = blue_squadron(game, squadron_id)
    task = flight_task(task_name)
    if not squadron.capable_of(task) or task not in package.target.mission_types(
        game.blue.player
    ):
        raise ValueError(f"{squadron.name} cannot use task {task.value} for this objective.")
    if (
        not 1 <= count <= squadron.aircraft.max_group_size
        or not squadron.can_fulfill_flight(count)
    ):
        raise ValueError(f"{squadron.name} cannot supply a flight of {count} aircraft and pilots.")
    if name and "|" in name:
        raise ValueError("A flight name cannot contain '|'.")
    required = squadron.location.required_aircraft_start_type
    if required and start is not None and StartType(start) is not required:
        raise ValueError(f"{squadron.location.name} requires the start type {required.value}.")
    start_type = required or (StartType(start) if start else game.settings.default_start_type)
    divert = blue_base(game, divert_id) if divert_id is not None else None
    if divert and (isinstance(divert, OffMapSpawn) or not divert.can_operate(squadron.aircraft)):
        raise ValueError(f"{divert.name} cannot serve as this flight's divert.")
    flight = Flight(package, squadron, count, task, start_type, divert, custom_name=name)
    if slots is not None:
        set_player_slots(game, flight, slots)
    if start is None and required is None and flight.client_count:
        flight.start_type = game.settings.default_start_type_client
    for member in flight.iter_members():
        if member.tgp_laser_code is None:
            apply_default_player_laser_code(member, game.settings, game.laser_code_registry)
    package.add_flight(flight)
    flight.recreate_flight_plan()
    if package.auto_asap:
        package.set_tot_asap(game.conditions.start_time)
    return flight_details(game, flight)


def update_flight(
    game: Game,
    flight_id: str,
    count: int | None,
    slots: int | None,
    start: str | None,
    *,
    name: str | None,
    divert: str | None,
    clear_divert: bool,
    tot_offset_seconds: int | None,
) -> dict:
    if (
        all(
            value is None
            for value in (count, slots, start, name, divert, tot_offset_seconds)
        )
        and not clear_divert
    ):
        raise ValueError("Provide at least one flight setting to change.")
    flight = blue_flight(game, flight_id)
    if count is not None:
        growth = count - flight.count
        if not 1 <= count <= flight.unit_type.max_group_size or (
            growth > 0 and not flight.squadron.can_fulfill_flight(growth)
        ):
            raise ValueError(
                f"{flight.squadron.name} cannot resize this flight to {count}."
            )
        flight.resize(count)
    if slots is not None:
        set_player_slots(game, flight, slots)
        if start is None and flight.departure.required_aircraft_start_type is None:
            flight.start_type = (
                game.settings.default_start_type_client
                if flight.client_count
                else game.settings.default_start_type
            )
    if start is not None:
        required = flight.departure.required_aircraft_start_type
        if required and StartType(start) is not required:
            raise ValueError(
                f"{flight.departure.name} requires the start type {required.value}."
            )
        flight.start_type = StartType(start)
    if name is not None:
        flight.rename(name)
    if clear_divert:
        flight.set_divert(None)
    elif divert is not None:
        flight.set_divert(blue_base(game, divert))
    if tot_offset_seconds is not None:
        if abs(tot_offset_seconds) > 59 * 60:
            raise ValueError(
                "Flight TOT offset must be within 59 minutes of package TOT."
            )
        flight.flight_plan.tot_offset = timedelta(seconds=tot_offset_seconds)
    if flight.package.auto_asap:
        flight.package.set_tot_asap(game.conditions.start_time)
    return flight_details(game, flight)


def remove_flight(game: Game, flight_id: str) -> dict:
    flight = blue_flight(game, flight_id)
    package = flight.package
    package.remove_flight(flight)
    if package.auto_asap:
        package.set_tot_asap(game.conditions.start_time)
    return {"removed_flight_id": flight_id, "package": package_details(game, package)}


def assign_pilot(game: Game, flight_id: str, slot: int, pilot_index: int | None) -> dict:
    flight = blue_flight(game, flight_id)
    if not 1 <= slot <= flight.count:
        raise ValueError(f"Choose a flight seat from 1 to {flight.count}.")
    pilot = roster_pilot(flight.squadron, pilot_index) if pilot_index is not None else None
    member = list(flight.iter_members())[slot - 1]
    if member.pilot is not pilot:
        if pilot is not None and pilot.status is not PilotStatus.Active:
            raise ValueError(f"{pilot.name} is not active.")
        flight.set_pilot(slot - 1, pilot)
        if member.is_player and member.tgp_laser_code is None:
            apply_default_player_laser_code(member, game.settings, game.laser_code_registry)
        elif not member.is_player and member.tgp_laser_code is not None:
            member.release_tgp_laser_code()
        if flight.departure.required_aircraft_start_type is None:
            flight.start_type = (
                game.settings.default_start_type_client
                if flight.client_count
                else game.settings.default_start_type
            )
        if flight.package.auto_asap:
            flight.package.set_tot_asap(game.conditions.start_time)
    return {**flight_details(game, flight), "slot": slot, "pilot_index": pilot_index}
