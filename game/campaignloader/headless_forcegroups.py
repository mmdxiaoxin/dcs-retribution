from pathlib import Path

from game import Game
from game.armedforces.forcegroup import ForceGroup
from game.theater.player import Player


def list_force_groups(game: Game, player: Player) -> dict:
    faction = game.coalition_for(player).faction
    return {
        "turn": game.turn,
        "side": player.name.lower(),
        "faction": faction.name,
        "groups": [
            {
                "name": group.name,
                "tasks": [task.description for task in group.tasks],
                "units": [unit.variant_id for unit in group.units],
                "statics": [static.id for static in group.statics],
                "layouts": [layout.name for layout in group.layouts],
            }
            for group in faction.preset_groups
        ],
        "available_presets": ForceGroup.preset_names(),
    }


def edit_force_groups(
    game: Game, player: Player, action: str, name: str | None, file: Path | None
) -> dict:
    coalition = game.coalition_for(player)
    faction = coalition.faction
    if name is None and file is None:
        raise ValueError("Specify a preset name or a force group file.")
    if action == "remove":
        assert name is not None
        if not any(group.name == name for group in faction.preset_groups):
            raise ValueError(f"Force group {name!r} is not assigned to {faction.name}.")
        faction.remove_preset(name)
    elif file is not None:
        faction.set_preset_group(ForceGroup.load_file(file, game.custom_ground_layouts))
    else:
        assert name is not None
        try:
            group = ForceGroup.from_preset_group(name)
        except KeyError as error:
            raise ValueError(f"Unknown preset force group {name!r}.") from error
        faction.set_preset_group(group)
    coalition.rebuild_armed_forces()
    return list_force_groups(game, player)
