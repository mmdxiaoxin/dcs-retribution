"""Launch checks shared by the desktop UI and headless commands."""

from datetime import datetime

from .airtaaskingorder import AirTaskingOrder
from .flight import Flight
from .package import Package


def flights_missing_pilots(ato: AirTaskingOrder) -> list[Flight]:
    return [
        flight
        for package in ato.packages
        for flight in package.flights
        if flight.missing_pilots
    ]


def packages_starting_before(ato: AirTaskingOrder, now: datetime) -> list[Package]:
    return [
        package
        for package in ato.packages
        if any(
            flight.state.is_waiting_for_start and flight.flight_plan.startup_time() < now
            for flight in package.flights
        )
    ]
