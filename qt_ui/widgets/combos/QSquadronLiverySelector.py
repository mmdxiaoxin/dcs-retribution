import logging

from PySide6.QtWidgets import QComboBox

from game.squadrons import Squadron
from game.squadrons.liveries import available_liveries

LIVERY_SET_TEXT = "Use livery-set from squadron's yaml"


class SquadronLiverySelector(QComboBox):
    """
    A combo box for selecting a squadron's livery.
    The combo box will automatically be populated with all available liveries.
    """

    def __init__(self, squadron: Squadron, update_squadron: bool = True) -> None:
        super().__init__()
        self.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)

        self.squadron = squadron
        self.aircraft_type = squadron.aircraft
        selected_livery = squadron.livery

        if update_squadron:
            self.currentTextChanged.connect(self.on_change)

        liveries = available_liveries(squadron)
        if not liveries:
            logging.info(f"Liveries for {self.aircraft_type} is empty!")
        livery_ids = {livery.id.lower() for livery in liveries}
        faction = squadron.coalition.faction
        overrides = [
            x
            for x in faction.liveries_overrides.get(self.aircraft_type, [])
            if x in livery_ids
        ]
        if selected_livery and selected_livery.lower() not in livery_ids:
            # squadron livery not found, or incompatible with faction
            # => attempt to use the unit's default-livery as a fallback
            selected_livery = None
        if squadron.livery_set:
            self.addItem(LIVERY_SET_TEXT, userData=None)
        if len(overrides) > 0:
            self.addItem("Use livery overrides", userData=None)
        if (
            selected_livery is None
            and not squadron.livery_set
            and squadron.aircraft.default_livery
        ):
            selected_livery = squadron.aircraft.default_livery
        for livery in liveries:
            self.addItem(livery.name, userData=livery.id)
            if selected_livery is not None and not squadron.livery_set:
                if selected_livery.lower() == livery.id:
                    self.setCurrentText(livery.name)
        if len(liveries) == 0:
            self.addItem("No available liveries (using DCS default)")
            self.setEnabled(False)

    @property
    def using_livery_set(self) -> bool:
        return self.currentText() == LIVERY_SET_TEXT

    def on_change(self, text: str) -> None:
        self.squadron.livery = self.currentData()
        if text == LIVERY_SET_TEXT:
            self.squadron.use_livery_set = True
        else:
            self.squadron.use_livery_set = False
