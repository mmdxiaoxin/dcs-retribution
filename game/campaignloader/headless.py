"""Workspace artifacts for exporting and settling headless campaign turns."""

import json
import pickle
import shutil
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from filelock import FileLock

from game import Game, Migrator, persistency
from game.debriefing import Debriefing
from game.sim import GameUpdateEvents, MissionSimulation
from game.sim.missionresultsprocessor import MissionResultsProcessor

from .creation import inject_custom_payloads


def prepare_profile(profile: Path) -> None:
    persistency.setup(str(profile), prefer_liberation_payloads=False, port=16880)
    inject_custom_payloads(profile, bundled_only=True)


def write_save(game: Game, path: Path) -> None:
    game.savepath = str(path)
    if not persistency.save_game(game):
        raise RuntimeError("Could not write the campaign save")


def write_export(
    game: Game, directory: Path, mission_name: str, *, minimum_slots: int = 0
) -> None:
    mission_id = str(uuid4())
    simulation = MissionSimulation(game)
    simulation.begin_simulation()
    simulation.generate_miz(directory / mission_name, mission_id=mission_id)
    assert simulation.unit_map is not None
    client_slots = sum(
        unit.pilot is not None
        and unit.pilot.player
        and unit.flight.coalition.player.is_blue
        for unit in simulation.unit_map.aircraft.values()
    )
    if client_slots < minimum_slots:
        raise RuntimeError(
            f"The mission exported {client_slots} blue player slots, "
            f"fewer than the requested {minimum_slots}."
        )

    # Keep both objects in one pickle so debriefing resolves units back to the live
    # campaign objects, including any units created during mission generation.
    with (directory / "mission-state.pkl").open("wb") as snapshot:
        pickle.dump(
            (game, simulation.unit_map, simulation.aircraft_simulation.results),
            snapshot,
        )
    metadata = {
        "mission_id": mission_id,
        "turn": game.turn,
        "mission": mission_name,
        "blue_client_slots": client_slots,
    }
    (directory / "mission.json").write_text(json.dumps(metadata), encoding="utf-8")


def read_export(directory: Path) -> dict:
    metadata = json.loads((directory / "mission.json").read_text(encoding="utf-8"))
    return {
        **metadata,
        "mission": str(directory / metadata["mission"]),
        "unit_map": str(directory / "mission-state.pkl"),
    }


class HeadlessCampaign:
    def __init__(self, work_dir: Path) -> None:
        self.directory = work_dir.resolve()
        self.initial_turn = self.directory / "output"
        self.turns = self.directory / "turns"
        if not (self.initial_turn / "campaign.retribution").is_file():
            raise ValueError(
                f"No campaign found in {self.directory}. Run generate or import-save first."
            )
        self.lock = FileLock(self.directory / ".campaign.lock", timeout=0)

    @classmethod
    def import_save(cls, work_dir: Path, source: Path) -> dict:
        directory = work_dir.resolve()
        directory.mkdir(parents=True, exist_ok=True)
        if any(directory.iterdir()):
            raise ValueError(f"Work directory must be empty: {directory}")
        if source.suffix.lower() not in (".retribution", ".liberation"):
            raise ValueError("Expected a local .retribution or .liberation save.")

        with TemporaryDirectory(prefix=".import-", dir=directory) as staging:
            staging_dir = Path(staging)
            prepare_profile(staging_dir / "profile")
            game = persistency.load_game(str(source.resolve()))
            if game is None:
                raise ValueError(f"Could not load campaign save: {source}")
            Migrator(game, is_liberation=source.suffix.lower() == ".liberation")
            artifacts = staging_dir / "output"
            artifacts.mkdir()
            write_save(game, artifacts / "campaign.retribution")
            artifacts.rename(directory / "output")
        return {
            "turn": game.turn,
            "save": str(directory / "output" / "campaign.retribution"),
        }

    def settled_turns(self) -> list[Path]:
        return sorted(
            (receipt.parent for receipt in self.turns.glob("*/settlement.json")),
            key=lambda path: int(path.name),
        )

    def export_directory(self, turn: Path) -> Path:
        if turn == self.initial_turn and (turn / "mission.json").is_file():
            return turn
        return turn / "export"

    @contextmanager
    def inspect(self) -> Iterator[tuple[Game, Path, dict | None]]:
        with self.lock, TemporaryDirectory(prefix="retribution-inspect-") as profile:
            prepare_profile(Path(profile))
            turns = self.settled_turns()
            current_turn = turns[-1] if turns else self.initial_turn
            export = self.export_directory(current_turn)
            save = current_turn / "campaign.retribution"
            game = persistency.load_game(str(save))
            if game is None:
                raise RuntimeError(f"Could not load the current campaign save: {save}")
            mission = read_export(export) if (export / "mission.json").is_file() else None
            yield game, save, mission

    def export_save(self, destination: Path) -> dict:
        destination = destination.resolve()
        if destination.suffix.lower() != ".retribution":
            raise ValueError("The output file must end in .retribution.")
        with self.inspect() as (game, source, _):
            with source.open("rb") as source_file:
                target_file = destination.open("xb")
                try:
                    with target_file:
                        shutil.copyfileobj(source_file, target_file)
                except OSError:
                    destination.unlink(missing_ok=True)
                    raise
        return {"turn": game.turn, "save": str(destination)}

    def export_mission(self) -> dict:
        with self.lock:
            turns = self.settled_turns()
            current_turn = turns[-1] if turns else self.initial_turn
            export = self.export_directory(current_turn)
            if export.exists():
                return read_export(export)

            with TemporaryDirectory(prefix=".export-", dir=self.directory) as staging:
                staging_dir = Path(staging)
                prepare_profile(staging_dir / "profile")
                game = persistency.load_game(str(current_turn / "campaign.retribution"))
                if game is None:
                    raise RuntimeError("Could not load the current campaign save")
                artifacts = staging_dir / "export"
                artifacts.mkdir()
                write_export(game, artifacts, f"turn-{game.turn}.miz")
                artifacts.rename(export)
            return read_export(export)

    def apply_results(self, results: Path) -> dict:
        data = json.loads(results.read_text(encoding="utf-8-sig"))
        if not isinstance(data, dict) or not isinstance(data.get("mission_id"), str):
            raise ValueError(
                "Results must include the mission_id written by the exported mission."
            )
        mission_id = data["mission_id"]
        if data.get("mission_ended") is not True:
            raise ValueError("Results must report mission_ended: true.")

        with self.lock:
            turns = self.settled_turns()
            for turn in turns:
                receipt = json.loads(
                    (turn / "settlement.json").read_text(encoding="utf-8")
                )
                if receipt["mission_id"] == mission_id:
                    raise ValueError(f"Results for mission {mission_id} were already applied.")

            export = self.export_directory(turns[-1] if turns else self.initial_turn)
            if not export.is_dir():
                raise ValueError(
                    "Run export-mission for the current turn before applying results."
                )
            metadata = read_export(export)
            if mission_id != metadata["mission_id"]:
                raise ValueError("Results do not match the exported mission for the current turn.")

            with TemporaryDirectory(prefix=".settle-", dir=self.directory) as staging:
                staging_dir = Path(staging)
                prepare_profile(staging_dir / "profile")
                # Load only the snapshot created by this workspace's own export.
                with (export / "mission-state.pkl").open("rb") as snapshot:
                    unpickler = persistency.MigrationUnpickler(snapshot)
                    game, unit_map, simulation_results = unpickler.load()
                if game.turn != metadata["turn"]:
                    raise RuntimeError("The mission snapshot is for a different turn")
                debriefing = Debriefing(data, game, unit_map)
                debriefing.merge_simulation_results(simulation_results)
                events = GameUpdateEvents()
                MissionResultsProcessor(game).commit(debriefing, events)
                finished_turn = game.turn
                game.finish_turn(events)
                game.initialize_turn(events)

                next_turn = self.turns / str(game.turn)
                save = next_turn / "campaign.retribution"
                artifacts = staging_dir / "turn"
                artifacts.mkdir()
                write_save(game, artifacts / save.name)
                receipt = {
                    "mission_id": mission_id,
                    "finished_turn": finished_turn,
                    "turn": game.turn,
                }
                (artifacts / "settlement.json").write_text(
                    json.dumps(receipt), encoding="utf-8"
                )
                self.turns.mkdir(exist_ok=True)
                # Publish the save and receipt together. A failed run leaves the
                # previous turn current and allows the same results to be retried.
                artifacts.rename(next_turn)
            return {**receipt, "save": str(save)}
