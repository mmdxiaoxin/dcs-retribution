from collections.abc import Iterator

from game.ato.flighttype import FlightType
from game.data.units import UnitClass
from game.dcs.aircrafttype import AircraftType
from game.dcs.groundunittype import GroundUnitType
from game.dcs.shipunittype import ShipUnitType
from game.dcs.unittype import UnitType
from game.factions.faction import Faction

AIRCRAFT_CATEGORIES = ("aircraft", "awacs", "tankers")
GROUND_CLASSES = {
    "frontline_units": (),
    "artillery_units": (UnitClass.ARTILLERY,),
    "logistics_units": (UnitClass.LOGISTICS,),
    "infantry_units": (UnitClass.INFANTRY,),
    "air_defense_units": (
        UnitClass.EARLY_WARNING_RADAR,
        UnitClass.AAA,
        UnitClass.SHORAD,
    ),
    "missiles": (UnitClass.MISSILE,),
}
EQUIPMENT_CATEGORIES = (*AIRCRAFT_CATEGORIES, *GROUND_CLASSES, "naval_units")


def equipment_options(faction: Faction, category: str) -> Iterator[UnitType]:
    if category in AIRCRAFT_CATEGORIES:
        assigned = set(faction.all_aircrafts)
        for dcs_type in sorted(AircraftType.each_dcs_type(), key=lambda unit: unit.id):
            for aircraft in AircraftType.for_dcs_type(dcs_type):
                if aircraft in assigned:
                    continue
                tasks = aircraft.task_priorities
                if (
                    (
                        category == "aircraft"
                        and FlightType.AEWC not in tasks
                        and FlightType.REFUELING not in tasks
                    )
                    or (category == "awacs" and FlightType.AEWC in tasks)
                    or (category == "tankers" and FlightType.REFUELING in tasks)
                ):
                    yield aircraft
    elif category == "naval_units":
        for dcs_type in sorted(ShipUnitType.each_dcs_type(), key=lambda unit: unit.id):
            for ship in ShipUnitType.for_dcs_type(dcs_type):
                if ship not in faction.naval_units:
                    yield ship
    elif category in GROUND_CLASSES:
        classes = GROUND_CLASSES[category]
        assigned = getattr(faction, category)
        for dcs_type in sorted(
            GroundUnitType.each_dcs_type(), key=lambda unit: unit.id
        ):
            if dcs_type not in faction.country.vehicles:
                continue
            for unit in GroundUnitType.for_dcs_type(dcs_type):
                if unit not in assigned and (not classes or unit.unit_class in classes):
                    yield unit
    else:
        raise ValueError(f"Unknown faction equipment category {category!r}.")


def add_equipment(faction: Faction, category: str, variant_id: str) -> UnitType:
    unit = next(
        (
            unit
            for unit in equipment_options(faction, category)
            if unit.variant_id == variant_id
        ),
        None,
    )
    if unit is None:
        raise ValueError(
            f"{variant_id!r} is unavailable for {category} in {faction.name}."
        )
    getattr(faction, category).add(unit)
    faction.__dict__.pop("all_aircrafts", None)
    faction.__dict__.pop("accessible_units", None)
    return unit
