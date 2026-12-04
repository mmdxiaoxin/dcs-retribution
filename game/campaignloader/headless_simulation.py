"""Persist the live state of a paused mission simulation in a workspace."""

import pickle
import random
from pathlib import Path

from game import Game, persistency
from game.ato import Flight
from game.ato.flightstate import InFlight
from game.settings.settings import FastForwardStopCondition
from game.sim import GameUpdateEvents, MissionSimulation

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


def flight_status(flight: Flight) -> dict:
    state = flight.state
    status = {
        "id": str(flight.id),
        "side": flight.coalition.player.name.lower(),
        "state": type(state).__name__,
        "in_flight": state.in_flight,
    }
    if isinstance(state, InFlight):
        position = state.estimate_position()
        status.update(
            waypoint_index=state.waypoint_index,
            position={"x": position.x, "y": position.y},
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
            flight_status(flight)
            for flight in simulation.aircraft_simulation.iter_flights()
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
