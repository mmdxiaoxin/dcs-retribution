"""Workspace artifacts for exporting and settling headless campaign turns."""

import json
import pickle
import shutil
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from filelock import FileLock

from game import Game, Migrator, persistency
from game.ato.launchchecks import flights_missing_pilots
from game.debriefing import Debriefing
from game.sim import GameUpdateEvents, MissionSimulation
from game.sim.missionresultsprocessor import MissionResultsProcessor
from game.theater.player import Player
from game.unitmap import UnitMap

from .creation import inject_custom_payloads
from .headless_simulation import (
    SIMULATION_CHECKPOINT,
    advance_simulation,
    load_simulation,
    save_simulation,
    sim_status,
    start_simulation,
)


def prepare_profile(profile: Path) -> None:
    persistency.setup(str(profile), prefer_liberation_payloads=False, port=16880)
    inject_custom_payloads(profile, bundled_only=True)


def write_save(game: Game, path: Path) -> None:
    game.savepath = str(path)
    if not persistency.save_game(game):
        raise RuntimeError("Could not write the campaign save")


def count_blue_player_slots(unit_map: UnitMap) -> int:
    return sum(
        unit.pilot is not None
        and unit.pilot.player
        and unit.flight.coalition.player.is_blue
        for unit in unit_map.aircraft.values()
    )


def write_export(
    game: Game,
    directory: Path,
    mission_name: str,
    *,
    minimum_slots: int = 0,
    simulate_seconds: int = 0,
    checkpoint: MissionSimulation | None = None,
) -> None:
    if checkpoint is not None:
        game = checkpoint.game
    if missing := flights_missing_pilots(game.blue.ato):
        ids = ", ".join(str(flight.id) for flight in missing)
        raise ValueError(f"Blue flights are missing pilots: {ids}. Use 'plan validate'.")
    mission_id = str(uuid4())
    simulation = checkpoint or start_simulation(game)
    advance_simulation(simulation, simulate_seconds)
    simulation.generate_miz(directory / mission_name, mission_id=mission_id)
    assert simulation.unit_map is not None
    client_slots = count_blue_player_slots(simulation.unit_map)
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
        "mission_start_time": simulation.time.isoformat(),
        "simulation": {
            "requested_seconds": simulate_seconds,
            "elapsed_seconds": int(
                (simulation.time - game.conditions.start_time).total_seconds()
            ),
            "reached_stop_condition": simulation.completed,
        },
    }
    if checkpoint is not None:
        metadata["simulation"]["source"] = "checkpoint"
    (directory / "mission.json").write_text(json.dumps(metadata), encoding="utf-8")


def read_export(directory: Path) -> dict:
    metadata = json.loads((directory / "mission.json").read_text(encoding="utf-8"))
    return {
        **metadata,
        "mission": str(directory / metadata["mission"]),
        "unit_map": str(directory / "mission-state.pkl"),
    }


def read_results(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict) or not isinstance(data.get("mission_id"), str):
        raise ValueError("Results must include the mission_id written by the exported mission.")
    return data


def loss_summary(debriefing: Debriefing) -> dict:
    return {
        player.name.lower(): asdict(debriefing.loss_counts(player))
        for player in (Player.BLUE, Player.RED)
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

    def current_turn(self, settled: list[Path]) -> Path:
        return settled[-1] if settled else self.initial_turn

    def current_revision(self, turn: Path) -> Path:
        revisions = [
            save.parent
            for save in (turn / "drafts").glob("*/campaign.retribution")
            if save.parent.name.isdecimal()
        ]
        return max(revisions, key=lambda path: int(path.name), default=turn)

    @staticmethod
    def next_revision(turn: Path, revision: Path) -> Path:
        return turn / "drafts" / str(1 if revision == turn else int(revision.name) + 1)

    def load_save(self, directory: Path) -> Game:
        save = directory / "campaign.retribution"
        game = persistency.load_game(str(save))
        if game is None:
            raise RuntimeError(f"Could not load the current campaign save: {save}")
        return game

    def publish_revision(
        self, game: Game, turn: Path, revision: Path, staging: Path
    ) -> dict:
        destination = self.next_revision(turn, revision)
        artifacts = staging / "draft"
        artifacts.mkdir()
        write_save(game, artifacts / "campaign.retribution")
        destination.parent.mkdir(exist_ok=True)
        artifacts.rename(destination)
        return {
            "turn": game.turn,
            "revision": int(destination.name),
            "save": str(destination / "campaign.retribution"),
        }

    def import_gui_save(self, source: Path, *, invalidate_export: bool = False) -> dict:
        if source.suffix.lower() != ".retribution":
            raise ValueError("Expected a local .retribution save from the GUI.")
        with (
            self.lock,
            TemporaryDirectory(prefix=".gui-import-", dir=self.directory) as staging,
        ):
            turn = self.current_turn(self.settled_turns())
            revision = self.current_revision(turn)
            export = self.export_directory(revision)
            previous = read_export(export) if (export / "mission.json").is_file() else None
            if previous is not None and not invalidate_export:
                raise ValueError(
                    "The current mission is already exported. Use --invalidate-export "
                    "to import the edited save and retire that mission ID."
                )
            staging_dir = Path(staging)
            prepare_profile(staging_dir / "profile")
            current = self.load_save(revision)
            edited = persistency.load_game(str(source.resolve()))
            if edited is None:
                raise ValueError(f"Could not load the GUI save: {source}")
            if edited.turn != current.turn:
                raise ValueError(
                    f"The GUI save is for turn {edited.turn}, but the workspace is on "
                    f"turn {current.turn}."
                )
            if (
                edited.theater.terrain.name != current.theater.terrain.name
                or {base.id for base in edited.theater.controlpoints}
                != {base.id for base in current.theater.controlpoints}
            ):
                raise ValueError("The GUI save belongs to a different campaign.")
            result = self.publish_revision(edited, turn, revision, staging_dir)
        return {
            **result,
            "retired_mission_id": previous["mission_id"] if previous else None,
        }

    @contextmanager
    def inspect(self) -> Iterator[tuple[Game, Path, dict | None]]:
        with self.lock, TemporaryDirectory(prefix="retribution-inspect-") as profile:
            prepare_profile(Path(profile))
            revision = self.current_revision(self.current_turn(self.settled_turns()))
            export = self.export_directory(revision)
            mission = read_export(export) if (export / "mission.json").is_file() else None
            yield self.load_save(revision), revision / "campaign.retribution", mission

    def edit(
        self, change: Callable[[Game], dict], *, invalidate_export: bool = False
    ) -> dict:
        with (
            self.lock,
            TemporaryDirectory(prefix=".edit-", dir=self.directory) as staging,
        ):
            turn = self.current_turn(self.settled_turns())
            revision = self.current_revision(turn)
            exported = (self.export_directory(revision) / "mission.json").is_file()
            if exported and not invalidate_export:
                raise ValueError(
                    "The current mission is already exported. Use --invalidate-export "
                    "to edit this turn and retire that mission ID."
                )

            staging_dir = Path(staging)
            prepare_profile(staging_dir / "profile")
            game = self.load_save(revision)
            result = change(game)
            return {**result, **self.publish_revision(game, turn, revision, staging_dir)}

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

    def simulation_status(self) -> dict:
        with self.inspect() as (game, save, _export):
            path = save.parent / SIMULATION_CHECKPOINT
            if path.is_file():
                return sim_status(load_simulation(path))
            return {"started": False, "turn": game.turn}

    def update_simulation(
        self,
        change: Callable[[MissionSimulation], dict] | None = None,
        *,
        reset: bool = False,
        invalidate_export: bool = False,
    ) -> dict:
        with (
            self.lock,
            TemporaryDirectory(prefix=".simulation-", dir=self.directory) as staging,
        ):
            turn = self.current_turn(self.settled_turns())
            revision = self.current_revision(turn)
            exported = (self.export_directory(revision) / "mission.json").is_file()
            if exported and not invalidate_export:
                raise ValueError(
                    "The current mission is already exported. Use --invalidate-export "
                    "to change the simulation and retire that mission ID."
                )
            staging_dir = Path(staging)
            prepare_profile(staging_dir / "profile")
            checkpoint = revision / SIMULATION_CHECKPOINT
            if checkpoint.is_file() and not reset:
                simulation = load_simulation(checkpoint)
            else:
                simulation = start_simulation(self.load_save(revision))
            result = change(simulation) if change else {}

            if exported:
                destination = self.next_revision(turn, revision)
                draft = staging_dir / "draft"
                draft.mkdir()
                shutil.copyfile(
                    revision / "campaign.retribution", draft / "campaign.retribution"
                )
                save_simulation(draft / SIMULATION_CHECKPOINT, simulation)
                destination.parent.mkdir(exist_ok=True)
                draft.rename(destination)
            else:
                temporary = staging_dir / SIMULATION_CHECKPOINT
                save_simulation(temporary, simulation)
                temporary.replace(checkpoint)
            return {**sim_status(simulation), **result}

    def export_mission(
        self, *, simulate_seconds: int | None = None, invalidate_export: bool = False
    ) -> dict:
        if simulate_seconds is not None and simulate_seconds < 0:
            raise ValueError("Simulation duration must be nonnegative.")
        with self.lock:
            turn = self.current_turn(self.settled_turns())
            revision = self.current_revision(turn)
            checkpoint = revision / SIMULATION_CHECKPOINT
            if checkpoint.is_file() and simulate_seconds is not None:
                raise ValueError(
                    "Use 'simulation step' to advance the paused simulation before export."
                )
            export = self.export_directory(revision)
            replace = export.is_dir()
            if replace and not invalidate_export:
                current = read_export(export)
                previously_requested = current.get("simulation", {}).get(
                    "requested_seconds", 0
                )
                if simulate_seconds is not None and simulate_seconds != previously_requested:
                    raise ValueError(
                        "The current mission used different simulation options. "
                        "Use --invalidate-export to publish a replacement."
                    )
                return current

            with TemporaryDirectory(prefix=".export-", dir=self.directory) as staging:
                staging_dir = Path(staging)
                prepare_profile(staging_dir / "profile")
                game = self.load_save(revision)
                if replace:
                    destination = self.next_revision(turn, revision)
                    draft = staging_dir / "draft"
                    draft.mkdir()
                    write_save(game, draft / "campaign.retribution")
                    if checkpoint.is_file():
                        shutil.copyfile(checkpoint, draft / SIMULATION_CHECKPOINT)
                    artifacts = draft / "export"
                    export = destination / "export"
                else:
                    artifacts = staging_dir / "export"
                artifacts.mkdir()
                write_export(
                    game,
                    artifacts,
                    f"turn-{game.turn}.miz",
                    simulate_seconds=simulate_seconds or 0,
                    checkpoint=load_simulation(checkpoint) if checkpoint.is_file() else None,
                )
                if replace:
                    destination.parent.mkdir(exist_ok=True)
                    draft.rename(destination)
                else:
                    artifacts.rename(export)
            return read_export(export)

    def export_pretense(self) -> dict:
        from game.pretense.pretensemissiongenerator import PretenseMissionGenerator

        with (
            self.lock,
            TemporaryDirectory(prefix=".pretense-", dir=self.directory) as staging,
        ):
            revision = self.current_revision(self.current_turn(self.settled_turns()))
            staging_dir = Path(staging)
            prepare_profile(staging_dir / "profile")
            game = self.load_save(revision)
            artifacts = staging_dir / "export"
            artifacts.mkdir()

            export_id = str(uuid4())
            mission_name = "pretense.miz"
            generator = PretenseMissionGenerator(game, game.conditions.start_time)
            unit_map = generator.generate_miz(
                artifacts / mission_name, mission_id=export_id
            )
            with (artifacts / "mission-state.pkl").open("wb") as snapshot:
                pickle.dump((game, unit_map), snapshot)
            metadata = {
                "kind": "pretense",
                "export_id": export_id,
                "turn": game.turn,
                "mission": mission_name,
                "blue_client_slots": count_blue_player_slots(unit_map),
                "runtime_save": f"pretense_retribution_{export_id}.json",
            }
            (artifacts / "mission.json").write_text(
                json.dumps(metadata), encoding="utf-8"
            )
            destination = revision / "pretense" / export_id
            destination.parent.mkdir(exist_ok=True)
            artifacts.rename(destination)
            return read_export(destination)

    def skip_turn(
        self, *, invalidate_export: bool = False, expect_turn: int | None = None
    ) -> dict:
        with (
            self.lock,
            TemporaryDirectory(prefix=".skip-", dir=self.directory) as staging,
        ):
            revision = self.current_revision(self.current_turn(self.settled_turns()))
            export = self.export_directory(revision)
            mission_id = None
            if (export / "mission.json").is_file():
                if not invalidate_export:
                    raise ValueError(
                        "The current mission is already exported. Use --invalidate-export "
                        "to skip this turn and retire that mission ID."
                    )
                mission_id = read_export(export)["mission_id"]
            staging_dir = Path(staging)
            prepare_profile(staging_dir / "profile")
            game = self.load_save(revision)
            if expect_turn is not None and expect_turn != game.turn:
                raise ValueError(
                    f"Expected turn {expect_turn}, but the current turn is {game.turn}."
                )
            return self.advance_turn(
                game,
                GameUpdateEvents(),
                staging_dir,
                mission_id=mission_id,
                skipped=True,
            )

    def advance_turn(
        self,
        game: Game,
        events: GameUpdateEvents,
        staging_dir: Path,
        *,
        mission_id: str | None,
        skipped: bool = False,
        result_summary: dict | None = None,
    ) -> dict:
        finished_turn = game.turn
        game.finish_turn(events, skipped=skipped)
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
            "skipped": skipped,
        }
        if result_summary is not None:
            receipt.update(result_summary)
        (artifacts / "settlement.json").write_text(json.dumps(receipt), encoding="utf-8")
        self.turns.mkdir(exist_ok=True)
        # Publish the save and receipt together so failed updates can be retried.
        artifacts.rename(next_turn)
        return {**receipt, "save": str(save)}

    def load_debriefing(self, data: dict, profile: Path) -> Debriefing:
        mission_id = data["mission_id"]
        turns = self.settled_turns()
        for turn in turns:
            receipt = json.loads((turn / "settlement.json").read_text(encoding="utf-8"))
            if receipt["mission_id"] == mission_id:
                if receipt.get("skipped"):
                    raise ValueError(f"Mission {mission_id} was retired when its turn was skipped.")
                raise ValueError(f"Results for mission {mission_id} were already applied.")

        revision = self.current_revision(self.current_turn(turns))
        export = self.export_directory(revision)
        if not export.is_dir():
            raise ValueError("Run export-mission for the current turn before reading results.")
        metadata = read_export(export)
        if mission_id != metadata["mission_id"]:
            raise ValueError("Results do not match the exported mission for the current turn.")

        prepare_profile(profile)
        # The workspace's own export preserves shared campaign and unit objects.
        with (export / "mission-state.pkl").open("rb") as snapshot:
            unpickler = persistency.MigrationUnpickler(snapshot)
            game, unit_map, simulation_results = unpickler.load()
        if game.turn != metadata["turn"]:
            raise RuntimeError("The mission snapshot is for a different turn")
        debriefing = Debriefing(data, game, unit_map)
        debriefing.merge_simulation_results(simulation_results)
        return debriefing

    def preview_results(self, results: Path) -> dict:
        data = read_results(results)
        with self.lock, TemporaryDirectory(prefix="retribution-preview-") as profile:
            debriefing = self.load_debriefing(data, Path(profile))
            return {
                "turn": debriefing.game.turn,
                "mission_id": data["mission_id"],
                "mission_ended": debriefing.state_data.mission_ended is True,
                "losses": loss_summary(debriefing),
            }

    def apply_results(self, results: Path, *, force_end: bool = False) -> dict:
        data = read_results(results)
        forced = data.get("mission_ended") is not True
        if forced and not force_end:
            raise ValueError("Results must report mission_ended: true.")
        data["mission_ended"] = True

        with (
            self.lock,
            TemporaryDirectory(prefix=".settle-", dir=self.directory) as staging,
        ):
            staging_dir = Path(staging)
            debriefing = self.load_debriefing(data, staging_dir / "profile")
            game = debriefing.game
            summary = {"forced_end": forced, "losses": loss_summary(debriefing)}
            events = GameUpdateEvents()
            MissionResultsProcessor(game).commit(debriefing, events)
            return self.advance_turn(
                game,
                events,
                staging_dir,
                mission_id=data["mission_id"],
                result_summary=summary,
            )
