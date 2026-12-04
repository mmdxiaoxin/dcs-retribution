from __future__ import annotations

from typing import TYPE_CHECKING

from game.sim.missionresultsprocessor import MissionResultsProcessor

MONEY_CHEAT_AMOUNTS = (25, 50, 100, 200, 500, 1000, -25, -50, -100, -200)

if TYPE_CHECKING:
    from game import Game
    from game.sim import GameUpdateEvents
    from game.theater import ControlPoint


def cheat_capture(game: Game, base: ControlPoint, events: GameUpdateEvents) -> None:
    if not game.settings.enable_base_capture_cheat:
        raise ValueError("Enable the base capture cheat in campaign settings first.")
    if base.is_offmap:
        raise ValueError("Off-map control points cannot be captured.")
    if base.is_fleet:
        for obj in base.ground_objects:
            if obj.is_naval_control_point:
                sink = obj.alive_unit_count > 0
                for unit in obj.units:
                    if sink:
                        unit.kill(events)
                    else:
                        unit.revive(events)
    else:
        base.capture(game, events, for_player=base.captured.opponent)
        MissionResultsProcessor(game).redeploy_units(base)
    game.initialize_turn(events)


def cheat_toggle_runway(
    game: Game, base: ControlPoint, events: GameUpdateEvents
) -> None:
    if not game.settings.enable_runway_state_cheat:
        raise ValueError("Enable the runway state cheat in campaign settings first.")
    if not base.runway_is_destroyable:
        raise ValueError(f"The runway at {base.name} does not support this operation.")
    if base.runway_can_be_repaired:
        base.runway_status.repair()
    else:
        base.runway_status.damage()
    events.update_control_point(base)


def cheat_move_front_line(
    game: Game,
    base: ControlPoint,
    opponent: ControlPoint,
    events: GameUpdateEvents,
    *,
    advance: bool,
) -> None:
    if not game.settings.enable_frontline_cheats:
        raise ValueError("Enable the frontline cheats in campaign settings first.")
    if (
        not base.captured.is_blue
        or not opponent.captured.is_red
        or not base.front_line_active_with(opponent)
    ):
        raise ValueError("Select an active frontline between a blue and a red base.")
    amount = 0.2 if advance else -0.2
    base.base.affect_strength(amount)
    opponent.base.affect_strength(-amount)
    front_line = base.front_line_with(opponent)
    front_line.update_position()
    events.update_front_line(front_line)
    game.initialize_turn(events)
