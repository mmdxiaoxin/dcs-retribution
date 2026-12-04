from PySide6.QtCore import Qt
from PySide6.QtGui import QStandardItem, QStandardItemModel

from game import Game
from game.ato.waypoint_presets import (
    select_preset_waypoints,
    waypoint_presets,
)
from game.theater.player import Player
from qt_ui.widgets.combos.QFilteredComboBox import QFilteredComboBox


class QPredefinedWaypointSelectionComboBox(QFilteredComboBox):
    def __init__(
        self,
        game: Game,
        parent=None,
        include_targets=True,
        include_airbases=True,
        include_frontlines=True,
        include_units=True,
        include_enemy=True,
        include_friendly=True,
    ):
        super(QPredefinedWaypointSelectionComboBox, self).__init__(parent)
        self.game = game
        self.include_targets = include_targets
        self.include_airbases = include_airbases
        self.include_frontlines = include_frontlines
        self.include_units = include_units
        self.include_enemy = include_enemy
        self.include_friendly = include_friendly
        self.find_possible_waypoints()

    def get_selected_waypoints(self, include_all_from_same_location=False):
        index = self.currentIndex()
        if index < 0 or self.itemText(index) != self.currentText():
            return []
        return select_preset_waypoints(
            self.presets, self.itemData(index), include_all_from_same_location
        )

    def find_possible_waypoints(self):
        self.presets = [
            preset
            for preset in waypoint_presets(self.game)
            if self.includes_preset(preset.category, preset.side)
        ]
        model = QStandardItemModel()
        for preset in self.presets:
            item = QStandardItem(preset.waypoint.pretty_name)
            item.setData(preset.id, Qt.ItemDataRole.UserRole)
            model.appendRow(item)
        self.setModel(model)

    def includes_preset(self, category, side):
        if category == "frontline":
            return self.include_frontlines
        if category == "unit":
            return self.include_units and self.include_targets
        return self.include_airbases and (
            (self.include_enemy and side is Player.RED)
            or (self.include_friendly and side is Player.BLUE)
        )
