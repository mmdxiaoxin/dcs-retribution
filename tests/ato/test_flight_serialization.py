import pickle
from uuid import uuid4

from game.ato import Flight
from game.ato.flightmembers import FlightMembers
from game.ato.flightstate import Uninitialized
from game.db import Database
from game.settings import Settings
from game.squadrons import Squadron


def test_flight_restores_while_its_squadron_is_being_unpickled() -> None:
    squadron = Squadron.__new__(Squadron)
    squadron.settings = Settings()
    squadron.flight_db = Database()

    flight = Flight.__new__(Flight)
    flight.id = uuid4()
    flight.squadron = squadron
    roster = FlightMembers.__new__(FlightMembers)
    roster.flight = flight
    roster.members = []
    flight.roster = roster
    flight.state = Uninitialized(flight, squadron.settings)
    squadron.flight_db.add(flight.id, flight)

    restored = pickle.loads(pickle.dumps(squadron))
    restored_flight = restored.flight_db.get(flight.id)
    assert restored_flight.squadron is restored
    assert restored_flight.state.settings is restored.settings
