"""Headless communication settings for packages and flights."""

from argparse import Namespace

from dcs.task import Modulation

from game import Game
from game.ato import Flight, FlightType, Package
from game.radio.CallsignContainer import Callsign
from game.radio.missioncomms import frequency_ranges, unavailable_blue_tacan
from game.radio.radios import MHz, RadioFrequency
from game.radio.tacan import TacanChannel
from game.theater import NavalControlPoint

from .headless_flights import blue_flight, blue_package


def comms_target(game: Game, args: Namespace) -> Flight | Package:
    if args.flight is not None:
        return blue_flight(game, args.flight)
    return blue_package(game, args.package)


def comms_info(container: Flight | Package) -> dict:
    result = {
        "frequency": str(container.frequency) if container.frequency else None,
        "radio_ranges": [
            {
                "minimum_mhz": band.minimum.mhz,
                "maximum_mhz_exclusive": band.maximum.mhz,
                "step_mhz": band.step.mhz,
                "modulation": band.modulation.name,
            }
            for band in frequency_ranges(container)
        ],
    }
    if isinstance(container, Flight):
        callsign = container.callsign
        result.update(
            callsign={"name": callsign.name, "number": callsign.nr} if callsign else None,
            available_callsigns=container.available_callsigns,
            tacan=str(container.tacan) if container.tacan else None,
            tacan_name=container.tcn_name,
            can_set_tacan=(
                container.flight_type is FlightType.REFUELING
                and container.unit_type.dcs_unit_type.tacan
            ),
        )
    return result


def update_frequency(container: Flight | Package, value: str, modulation: str | None) -> None:
    if value.casefold() == "auto":
        if modulation:
            raise ValueError("Automatic frequency does not take a modulation.")
        container.frequency = None
        return
    frequency = RadioFrequency.parse(value, Modulation[modulation or "AM"])
    if not any(
        band.modulation is frequency.modulation
        and band.minimum.hertz <= frequency.hertz < band.maximum.hertz
        for band in frequency_ranges(container)
    ):
        raise ValueError("Frequency or modulation is outside the available radio bands.")
    container.frequency = frequency


def shared_frequency(
    game: Game, container: Flight | Package, frequency: RadioFrequency
) -> bool:
    for coalition in game.coalitions:
        for package in coalition.ato.packages:
            if any(
                item is not container and item.frequency == frequency
                for item in (package, *package.flights)
            ):
                return True
    return any(
        getattr(base, "frequency", None) == frequency
        or isinstance(base, NavalControlPoint) and base.link4 == frequency
        for base in game.theater.controlpoints
    )


def set_flight_comms(flight: Flight, args: Namespace) -> None:
    if args.callsign is not None:
        if args.callsign.casefold() == "auto":
            if args.callsign_number is not None:
                raise ValueError("Automatic callsign does not take a number.")
            flight.callsign = None
        else:
            if args.callsign not in flight.available_callsigns:
                raise ValueError("Choose a callsign from the available list.")
            if args.callsign_number is None or not 1 <= args.callsign_number <= 9:
                raise ValueError("A manual callsign requires a number from 1 through 9.")
            flight.callsign = Callsign(args.callsign, args.callsign_number)
    elif args.callsign_number is not None:
        raise ValueError("Supply --callsign with the callsign number.")

    if args.tacan is not None or args.tacan_name is not None:
        if (
            flight.flight_type is not FlightType.REFUELING
            or not flight.unit_type.dcs_unit_type.tacan
        ):
            raise ValueError("Manual flight TACAN requires a compatible refueling aircraft.")
        if args.tacan is not None:
            if args.tacan.casefold() == "auto":
                flight.tacan = None
                flight.tcn_name = None
            else:
                flight.tacan = TacanChannel.parse(args.tacan.upper())
        if args.tacan_name is not None:
            name = args.tacan_name.upper()
            if len(name) > 3 or (name and (not name.isascii() or not name.isalnum())):
                raise ValueError("A TACAN name takes up to three ASCII letters or digits.")
            flight.tcn_name = name or None


def set_comms(game: Game, args: Namespace) -> dict:
    if all(
        value is None
        for value in (
            args.frequency,
            args.modulation,
            args.callsign,
            args.callsign_number,
            args.tacan,
            args.tacan_name,
        )
    ):
        raise ValueError("Provide a frequency, callsign, or TACAN change.")
    container = comms_target(game, args)
    if args.frequency is not None:
        update_frequency(container, args.frequency, args.modulation)
    elif args.modulation is not None:
        raise ValueError("Supply --frequency with the modulation.")

    warnings = []
    if container.frequency is not None:
        if shared_frequency(game, container, container.frequency):
            warnings.append("This frequency is already assigned elsewhere in the mission.")
        if container.frequency in (MHz(243), MHz(121, 500)):
            warnings.append("A guard frequency is assigned.")
    if isinstance(container, Flight):
        set_flight_comms(container, args)
        if container.tacan in unavailable_blue_tacan(game, container):
            warnings.append("This TACAN channel is already reserved by another unit or map beacon.")
    elif any(
        value is not None
        for value in (args.callsign, args.callsign_number, args.tacan, args.tacan_name)
    ):
        raise ValueError("Callsigns and TACAN apply to individual flights.")
    return {**comms_info(container), "warnings": warnings}
