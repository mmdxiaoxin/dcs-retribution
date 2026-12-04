from pathlib import Path

from game import Game
from game.layout import LayoutLoader


def list_layouts(game: Game) -> dict:
    layouts = game.custom_ground_layouts
    by_side = {
        coalition.player.name.lower(): {
            layout.name
            for group in coalition.armed_forces.forces
            for layout in group.layouts
        }
        for coalition in (game.blue, game.red)
    }
    return {
        "turn": game.turn,
        "layouts": [
            {
                "name": name,
                "tasks": [task.description for task in layout.tasks],
                "generic": layout.generic,
                "available_sides": [
                    side for side, names in by_side.items() if name in names
                ],
            }
            for name, layout in sorted(layouts.items())
        ],
    }


def import_layouts(game: Game, directory: Path | None) -> dict:
    layouts = LayoutLoader.read_directory(directory) if directory else {}
    game.set_custom_ground_layouts(layouts)
    return list_layouts(game)
