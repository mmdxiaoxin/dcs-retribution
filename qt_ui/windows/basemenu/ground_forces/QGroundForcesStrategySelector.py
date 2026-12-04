from PySide6.QtWidgets import QComboBox

from game.theater import CombatStance, ControlPoint


class QGroundForcesStrategySelector(QComboBox):
    def __init__(self, cp: ControlPoint, enemy_cp: ControlPoint):
        super(QGroundForcesStrategySelector, self).__init__()
        self.cp = cp
        self.enemy_cp = enemy_cp

        current = self.cp.combat_stance_against(enemy_cp)
        for i, stance in enumerate(CombatStance):
            self.addItem(stance.name, userData=stance)
            if current == stance:
                self.setCurrentIndex(i)

        self.currentTextChanged.connect(self.on_change)

    def on_change(self):
        self.cp.set_blue_combat_stance(self.enemy_cp, self.currentData())
