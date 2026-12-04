"""Campaign destination checks for the map server and CLI."""

from __future__ import annotations

from typing import TYPE_CHECKING

from .controlpoint import ControlPoint
from .theatergroundobject import ShipGroundObject, TheaterGroundObject

if TYPE_CHECKING:
    from dcs import Point

    from .conflicttheater import ConflictTheater


def movable_subject(
    subject: ControlPoint | TheaterGroundObject,
) -> ControlPoint | ShipGroundObject:
    if isinstance(subject, ControlPoint):
        if not subject.moveable:
            raise PermissionError(f"{subject} is not mobile")
        owner = subject.captured
    elif isinstance(subject, ShipGroundObject):
        owner = subject.control_point.captured
    else:
        raise ValueError(f"{subject} is not a movable ship")
    if not owner.is_blue:
        raise PermissionError(f"{subject} is not owned by the player")
    return subject


def set_map_destination(
    theater: ConflictTheater,
    subject: ControlPoint | TheaterGroundObject,
    point: Point | None,
) -> None:
    entity = movable_subject(subject)
    if point is not None:
        if not entity.destination_in_range(point):
            raise ValueError(
                f"Cannot move {entity} more than {entity.max_move_distance.nautical_miles}nm."
            )
        if theater.landmap:
            if isinstance(entity, ShipGroundObject) and (
                not theater.is_in_sea(point)
                or theater.landmap.land_inbetween(entity.position, point)
            ):
                raise ValueError(f"Cannot move {entity} over land or out of the sea.")
            if (
                isinstance(entity, ControlPoint)
                and entity.is_fleet
                and theater.landmap.land_inbetween(entity.position, point)
            ):
                raise ValueError(f"Cannot move {entity} over land.")
    entity.target_position = point
