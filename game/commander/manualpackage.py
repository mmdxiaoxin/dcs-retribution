"""Allocate and schedule a manually requested automatic package."""

from __future__ import annotations

from typing import TYPE_CHECKING

from game.ato.flighttype import FlightType
from game.profiling import MultiEventTracer

from .missionproposals import ProposedFlight, ProposedMission
from .packagefulfiller import PackageFulfiller

if TYPE_CHECKING:
    from datetime import datetime

    from game.ato.package import Package
    from game.coalition import Coalition
    from game.theater import MissionTarget


PRIMARY_TASKS = frozenset(
    (
        FlightType.STRIKE,
        FlightType.OCA_AIRCRAFT,
        FlightType.OCA_RUNWAY,
        FlightType.DEAD,
        FlightType.ANTISHIP,
        FlightType.BAI,
        FlightType.CAS,
        FlightType.ARMED_RECON,
        FlightType.AIR_ASSAULT,
    )
)
SUPPORT_TASKS = frozenset(
    (
        FlightType.TARCAP,
        FlightType.ESCORT,
        FlightType.SEAD_ESCORT,
        FlightType.SEAD,
        FlightType.SEAD_SWEEP,
        FlightType.ARMED_RECON,
        FlightType.REFUELING,
        FlightType.RECOVERY,
    )
)
NO_CAS_SUPPORT = frozenset((FlightType.ESCORT, FlightType.SEAD_ESCORT, FlightType.SEAD))


def plan_requested_package(
    coalition: Coalition,
    target: MissionTarget,
    flights: list[ProposedFlight],
    now: datetime,
) -> Package | None:
    if not flights:
        raise ValueError("An automatic package needs a primary flight.")
    primary = flights[0].task
    if primary not in PRIMARY_TASKS or primary not in target.mission_types(
        coalition.player
    ):
        raise ValueError(
            f"{primary.value} is not an automatic primary task for {target.name}."
        )
    support = (
        SUPPORT_TASKS - NO_CAS_SUPPORT if primary is FlightType.CAS else SUPPORT_TASKS
    )
    for flight in flights[1:]:
        if flight.task not in support:
            raise ValueError(
                f"{flight.task.value} is unavailable as support for {primary.value}."
            )
    game = coalition.game
    planner = PackageFulfiller(coalition, game.theater, game.db.flights, game.settings)
    with MultiEventTracer() as tracer:
        with tracer.trace("Auto-plan package"):
            mission = ProposedMission(target, flights, asap=True)
            package = planner.plan_mission(mission, 1, now, tracer, ignore_range=True)
    if package is not None:
        package.set_tot_asap(now)
    return package
