"""Persist the live state of a paused mission simulation in a workspace."""

import pickle
import random
from pathlib import Path

from game import Game, persistency
from game.ato import Flight
from game.ato.flightplans.rtb import RtbFlightPlan
from game.ato.flightstate import InFlight
from game.settings.settings import FastForwardStopCondition
from game.sim import GameUpdateEvents, MissionSimulation
from game.theater.player import Player

SIMULATION_CHECKPOINT = "simulation.pkl"


def advance_simulation(
    simulation: MissionSimulation, seconds: int, *, force_continue: bool = False
) -> None:
    if seconds < 0:
        raise ValueError("Simulation duration must be nonnegative.")
    if not seconds:
        return
    game = simulation.game
    if game.settings.fast_forward_stop_condition is FastForwardStopCondition.DISABLED:
        raise ValueError("Fast forward is disabled in this campaign's settings.")
    if simulation.completed and not force_continue:
        raise ValueError(
            "Simulation reached its stop condition. Use --continue-past-stop."
        )
    if force_continue:
        simulation.completed = False
    for _ in range(seconds):
        events = simulation.tick(
            GameUpdateEvents(),
            game.settings.combat_resolution_method,
            force_continue=force_continue,
        )
        if events.simulation_complete:
            break


def flight_status(flight: Flight, package_index: int) -> dict:
    state = flight.state
    status = {
        "id": str(flight.id),
        "side": flight.coalition.player.name.lower(),
        "package_index": package_index,
        "state": type(state).__name__,
        "in_flight": state.in_flight,
    }
    if isinstance(state, InFlight):
        position = state.estimate_position()
        status.update(
            waypoint_index=state.waypoint_index,
            position={"x": position.x, "y": position.y},
            returning=isinstance(flight.flight_plan, RtbFlightPlan),
        )
    return status


def sim_status(simulation: MissionSimulation) -> dict:
    return {
        "started": True,
        "turn": simulation.game.turn,
        "time": simulation.time.isoformat(),
        "elapsed_seconds": int(
            (simulation.time - simulation.game.conditions.start_time).total_seconds()
        ),
        "reached_stop_condition": simulation.completed,
        "active_combats": len(simulation.aircraft_simulation.combats),
        "flights": [
            flight_status(flight, index)
            for coalition in simulation.game.coalitions
            for index, package in enumerate(coalition.ato.packages)
            for flight in package.flights
        ],
    }


def start_simulation(game: Game) -> MissionSimulation:
    simulation = MissionSimulation(game)
    simulation.begin_simulation()
    return simulation


def save_simulation(path: Path, simulation: MissionSimulation) -> None:
    # Campaign saves intentionally reset flight states on load. Keep those states
    # in this workspace snapshot alongside the simulation that owns the flights.
    states = [flight.state for flight in simulation.aircraft_simulation.iter_flights()]
    with path.open("wb") as output:
        pickle.dump((simulation, states, random.getstate()), output)


def load_simulation(path: Path) -> MissionSimulation:
    with path.open("rb") as source:
        simulation, states, random_state = persistency.MigrationUnpickler(source).load()
    for state in states:
        state.flight.set_state(state)
    random.setstate(random_state)
    return simulation


def cancel_simulated_flight(simulation: MissionSimulation, flight_id: str) -> dict:
    for flight in simulation.aircraft_simulation.iter_flights():
        if str(flight.id) == flight_id:
            return cancel_simulated_flights(simulation, [flight])
    raise ValueError(
        "Unknown simulated flight. Use 'simulation status' to list flights."
    )


def cancel_simulated_package(
    simulation: MissionSimulation, side: Player, index: int
) -> dict:
    packages = simulation.game.coalition_for(side).ato.packages
    if not 0 <= index < len(packages):
        raise ValueError("Unknown simulated package index. Use 'simulation status'.")
    return cancel_simulated_flights(simulation, list(packages[index].flights))


def cancel_simulated_flights(
    simulation: MissionSimulation, flights: list[Flight]
) -> dict:
    events = GameUpdateEvents()
    canceled = []
    returning = []
    inactive = []
    for flight in flights:
        if flight.state.cancelable:
            package = flight.package
            package.remove_flight(flight)
            if not package.flights:
                flight.coalition.ato.remove_package(package)
            events.delete_flight(flight)
            canceled.append(str(flight.id))
        elif flight.state.in_flight:
            simulation.aircraft_simulation.abort_flight(flight, events)
            returning.append(str(flight.id))
        else:
            inactive.append(str(flight.id))
    for package in {flight.package for flight in flights}:
        if (
            package.flights
            and package.auto_asap
            and all(flight.state.cancelable for flight in package.flights)
        ):
            package.set_tot_asap(simulation.time)
    return {"canceled": canceled, "returning": returning, "inactive": inactive}
