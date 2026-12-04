from collections.abc import Iterable

from dcs.liveries.livery import Livery

from game.squadrons.squadron import Squadron


def available_liveries(
    squadron: Squadron, liveries: Iterable[Livery] | None = None
) -> list[Livery]:
    if liveries is None:
        liveries = squadron.aircraft.dcs_unit_type.iter_liveries()
    country = squadron.coalition.faction.country.shortname
    return sorted(
        {
            livery
            for livery in liveries
            if country in ("BLUE", "RED") or livery.valid_for_country(country)
        }
    )
