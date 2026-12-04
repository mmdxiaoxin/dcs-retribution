"""Headless communication settings for packages and flights."""

from argparse import Namespace

from dcs.task import Modulation

from game import Game
from game.ato import Flight, FlightType
from game.radio.CallsignContainer import Callsign
from game.radio.RadioFrequencyContainer import RadioFrequencyContainer
from game.radio.TacanContainer import TacanContainer
from game.radio.missioncomms import (
    frequency_ranges,
    link4_ranges,
    unavailable_blue_tacan,
)
from game.radio.radios import MHz, RadioFrequency, RadioRange
from game.radio.tacan import TacanChannel
from game.theater import NavalControlPoint

from .headless_flights import blue_flight, blue_package
from .headless_management import blue_base


def comms_target(game: Game, args: Namespace) -> RadioFrequencyContainer:
    if args.flight is not None:
        return blue_flight(game, args.flight)
    if args.base is not None:
        base = blue_base(game, args.base)
        if not isinstance(base, RadioFrequencyContainer):
            raise ValueError(f"{base.name} does not support manual radio assignments.")
        return base
    return blue_package(game, args.package)


def describe_ranges(ranges: list[RadioRange]) -> list[dict]:
    return [
        {
            "minimum_mhz": band.minimum.mhz,
            "maximum_mhz_exclusive": band.maximum.mhz,
            "step_mhz": band.step.mhz,
            "modulation": band.modulation.name,
        }
        for band in ranges
    ]


def comms_info(container: RadioFrequencyContainer) -> dict:
    result = {
        "frequency": str(container.frequency) if container.frequency else None,
        "radio_ranges": describe_ranges(frequency_ranges(container)),
    }
    if isinstance(container, Flight):
        callsign = container.callsign
        result.update(
            callsign=(
                {"name": callsign.name, "number": callsign.nr} if callsign else None
            ),
            available_callsigns=container.available_callsigns,
            tacan=str(container.tacan) if container.tacan else None,
            tacan_name=container.tcn_name,
            can_set_tacan=(
                container.flight_type is FlightType.REFUELING
                and container.unit_type.dcs_unit_type.tacan
            ),
        )
    if isinstance(container, NavalControlPoint):
        result.update(
            tacan=str(container.tacan) if container.tacan else None,
            tacan_name=container.tcn_name,
            can_set_tacan=True,
            link4=str(container.link4) if container.link4 else None,
            link4_ranges=describe_ranges(link4_ranges()),
            icls=container.icls_channel,
            icls_name=container.icls_name,
        )
    return result


def frequency_value(
    value: str, modulation: str | None, ranges: list[RadioRange]
) -> RadioFrequency | None:
    if value.casefold() == "auto":
        if modulation:
            raise ValueError("Automatic frequency does not take a modulation.")
        return None
    frequency = RadioFrequency.parse(value, Modulation[modulation or "AM"])
    if not any(
        band.modulation is frequency.modulation
        and band.minimum.hertz <= frequency.hertz < band.maximum.hertz
        for band in ranges
    ):
        raise ValueError(
            "Frequency or modulation is outside the available radio bands."
        )
    return frequency


def shared_frequency(
    game: Game,
    container: RadioFrequencyContainer,
    field: str,
    frequency: RadioFrequency,
) -> bool:
    for coalition in game.coalitions:
        for package in coalition.ato.packages:
            if any(
                item is not container and item.frequency == frequency
                for item in (package, *package.flights)
            ):
                return True
    return any(
        (base is not container or field != attribute)
        and getattr(base, attribute, None) == frequency
        for base in game.theater.controlpoints
        for attribute in ("frequency", "link4")
    )


def set_tacan(container: TacanContainer, value: str | None, name: str | None) -> None:
    if value is not None:
        if value.casefold() == "auto":
            container.tacan = None
            container.tcn_name = None
        else:
            container.tacan = TacanChannel.parse(value.upper())
    if name is not None:
        name = name.upper()
        if len(name) > 3 or (name and (not name.isascii() or not name.isalnum())):
            raise ValueError("A TACAN name takes up to three ASCII letters or digits.")
        container.tcn_name = name or None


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
                raise ValueError(
                    "A manual callsign requires a number from 1 through 9."
                )
            flight.callsign = Callsign(args.callsign, args.callsign_number)
    elif args.callsign_number is not None:
        raise ValueError("Supply --callsign with the callsign number.")

    if args.tacan is not None or args.tacan_name is not None:
        if (
            flight.flight_type is not FlightType.REFUELING
            or not flight.unit_type.dcs_unit_type.tacan
        ):
            raise ValueError(
                "Manual flight TACAN requires a compatible refueling aircraft."
            )
        set_tacan(flight, args.tacan, args.tacan_name)


def set_naval_comms(base: NavalControlPoint, args: Namespace) -> None:
    set_tacan(base, args.tacan, args.tacan_name)
    if args.link4 is not None:
        base.link4 = frequency_value(args.link4, None, link4_ranges())
    if args.icls is not None:
        if args.icls.casefold() == "auto":
            base.icls_channel = None
            base.icls_name = None
        elif args.icls.isdecimal() and 1 <= int(args.icls) <= 20:
            base.icls_channel = int(args.icls)
        else:
            raise ValueError("Choose an ICLS channel from 1 through 20 or 'auto'.")
    if args.icls_name is not None:
        name = args.icls_name.upper()
        if len(name) > 3:
            raise ValueError("An ICLS name takes up to three characters.")
        base.icls_name = name or None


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
            args.link4,
            args.icls,
            args.icls_name,
        )
    ):
        raise ValueError("Provide at least one communication setting to change.")
    container = comms_target(game, args)
    if not isinstance(container, Flight) and (
        args.callsign is not None or args.callsign_number is not None
    ):
        raise ValueError("Callsigns apply to individual flights.")
    if not isinstance(container, NavalControlPoint) and (
        args.link4 is not None or args.icls is not None or args.icls_name is not None
    ):
        raise ValueError("Link 4 and ICLS apply to naval bases.")
    if not isinstance(container, (Flight, NavalControlPoint)) and (
        args.tacan is not None or args.tacan_name is not None
    ):
        raise ValueError("TACAN applies to compatible flights and naval bases.")

    if args.frequency is not None:
        container.frequency = frequency_value(
            args.frequency, args.modulation, frequency_ranges(container)
        )
    elif args.modulation is not None:
        raise ValueError("Supply --frequency with the modulation.")

    if isinstance(container, Flight):
        set_flight_comms(container, args)
    if isinstance(container, NavalControlPoint):
        set_naval_comms(container, args)

    warnings = []
    for field in ("frequency", "link4"):
        frequency = getattr(container, field, None)
        if frequency is not None and shared_frequency(
            game, container, field, frequency
        ):
            warnings.append(
                f"{frequency} is already assigned elsewhere in the mission."
            )
        if frequency in (MHz(243), MHz(121, 500)):
            warnings.append(f"A guard frequency ({frequency}) is assigned.")
    if isinstance(container, TacanContainer):
        if container.tacan and container.tacan in unavailable_blue_tacan(
            game, container
        ):
            warnings.append(
                "This TACAN channel is already reserved by another unit or map beacon."
            )
    if (
        isinstance(container, NavalControlPoint)
        and container.icls_channel
        and any(
            base is not container
            and isinstance(base, NavalControlPoint)
            and base.icls_channel == container.icls_channel
            for base in game.theater.controlpoints
        )
    ):
        warnings.append("This ICLS channel is already assigned to another naval base.")
    return {**comms_info(container), "warnings": warnings}
