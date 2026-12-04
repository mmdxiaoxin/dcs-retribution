"""Edit individual air-wing entries in a campaign draft."""

from game.ato.flighttype import FlightType
from game.coalition import Coalition
from game.dcs.aircrafttype import AircraftType
from game.squadrons import Squadron
from game.squadrons.airwing import require_air_wing_adjustments

from .campaignairwingconfig import DEFAULT_SQUADRON_SIZE
from .headless_management import describe_squadron, squadron_for


def squadron_catalog(coalition: Coalition) -> dict:
    wing = coalition.air_wing
    bases = list(coalition.game.theater.control_points_for(coalition.player))
    return {
        "side": coalition.player.name.lower(),
        "aircraft": [
            {
                "id": aircraft.variant_id,
                "tasks": [task.value for task in aircraft.iter_task_capabilities()],
                "bases": [
                    {"id": str(base.id), "name": base.name}
                    for base in bases
                    if base.can_operate(aircraft)
                ],
                "presets": [
                    {"name": definition.name, "claimed": definition.claimed}
                    for definition in wing.squadron_defs.get(aircraft, [])
                ],
            }
            for aircraft in sorted(
                (
                    aircraft
                    for aircraft in coalition.faction.all_aircrafts
                    if isinstance(aircraft, AircraftType)
                ),
                key=lambda item: item.variant_id,
            )
        ],
    }


def add_squadron(
    coalition: Coalition,
    aircraft_id: str,
    base_id: str,
    task: FlightType,
    size: int = DEFAULT_SQUADRON_SIZE,
    preset: str | None = None,
) -> dict:
    game = coalition.game
    require_air_wing_adjustments(game)
    wing = coalition.air_wing
    try:
        aircraft = AircraftType.named(aircraft_id)
    except KeyError as exc:
        raise ValueError(f"Unknown aircraft type: {aircraft_id}.") from exc
    if aircraft not in coalition.faction.all_aircrafts or not aircraft.capable_of(task):
        raise ValueError(f"The faction cannot field {aircraft_id} for {task.value}.")
    base = next(
        (
            base
            for base in game.theater.control_points_for(coalition.player)
            if str(base.id) == base_id
        ),
        None,
    )
    if base is None or not base.can_operate(aircraft):
        raise ValueError(f"{aircraft_id} cannot operate from that friendly base.")
    if size < 1:
        raise ValueError("Squadron size must be a positive integer.")
    if preset is None:
        definition = wing.squadron_def_generator.generate_for_aircraft(aircraft)
    else:
        definition = wing.available_definition(aircraft, preset)
    squadron = Squadron.create_from(definition, task, size, base, coalition, game)
    squadron.populate_for_turn_0(squadrons_start_full=False)
    wing.add_squadron(squadron)
    return describe_squadron(squadron)


def replace_squadron(coalition: Coalition, squadron_id: str, preset: str) -> dict:
    require_air_wing_adjustments(coalition.game)
    squadron = squadron_for(coalition, squadron_id)
    definition = coalition.air_wing.available_definition(squadron.aircraft, preset)
    squadron.apply_definition(definition)
    return describe_squadron(squadron)


def remove_squadron(coalition: Coalition, squadron_id: str) -> dict:
    game = coalition.game
    require_air_wing_adjustments(game)
    squadron = squadron_for(coalition, squadron_id)
    canceled_flights = []
    for package in list(coalition.ato.packages):
        flights = [flight for flight in package.flights if flight.squadron is squadron]
        if not flights:
            continue
        for flight in flights:
            canceled_flights.append(str(flight.id))
            package.remove_flight(flight)
        if not package.flights:
            coalition.ato.remove_package(package)
        elif package.auto_asap:
            package.set_tot_asap(game.conditions.start_time)
    refund = squadron.pending_deliveries * squadron.aircraft.price
    squadron.refund_orders()
    coalition.air_wing.remove_squadron(squadron)
    return {
        "removed_squadron_id": squadron_id,
        "retired_aircraft": squadron.owned_aircraft,
        "refunded": refund,
        "canceled_flights": canceled_flights,
    }
