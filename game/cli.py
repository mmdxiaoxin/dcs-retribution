"""Generate a DCS Retribution campaign and its first mission from a terminal."""

import argparse
import json
import logging
import sys
from contextlib import redirect_stdout
from datetime import date, datetime, time
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from filelock import Timeout
from yaml import YAMLError

from game import Game, persistency
from game.armedforces.forcegroup import ForceGroup
from game.ato import Flight, FlightType, Package
from game.ato.flightmember import apply_default_player_laser_code
from game.ato.flightplans.waypointbuilder import WaypointBuilder
from game.ato.starttype import StartType
from game.campaigncheats import MONEY_CHEAT_AMOUNTS
from game.campaignloader import (
    headless_aircraft_options,
    headless_airwing,
    headless_comms,
    headless_diagnostics,
    headless_flights,
    headless_forcegroups,
    headless_groundobjects,
    headless_groundpurchase,
    headless_gui,
    headless_layouts,
    headless_liveries,
    headless_management,
    headless_map,
    headless_payload,
    headless_queries,
    headless_waypoints,
)
from game.campaignloader.airwing_preset import (
    import_air_wing_preset,
    write_air_wing_preset,
)
from game.campaignloader.campaign import Campaign
from game.campaignloader.campaignairwingconfig import DEFAULT_SQUADRON_SIZE
from game.campaignloader.creation import create_campaign_game
from game.campaignloader.faction_preset import (
    campaign_equipment_options,
    edit_campaign_faction,
    edit_faction,
    resolve_faction,
    show_campaign_faction,
)
from game.campaignloader.headless_generation import campaign_options
from game.campaignloader.headless import (
    HeadlessCampaign,
    prepare_profile,
    read_export,
    write_export,
    write_save,
)
from game.campaignloader.headless_settings import apply_settings, import_settings_preset
from game.campaignloader.headless_simulation import (
    advance_simulation,
    cancel_simulated_flight,
    cancel_simulated_package,
)
from game.factions import FACTIONS
from game.factions.equipment import EQUIPMENT_CATEGORIES
from game.layout import LayoutLoader
from game.ground_forces.combat_stance import CombatStance
from game.settings.preset import write_preset
from game.sim import MissionSimulation
from game.theater import OffMapSpawn
from game.theater.controlpoint import ParkingType
from game.theater.player import Player
from pydcs_extensions import load_mods


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("catalog", help="List bundled campaigns and faction names.")
    factions = commands.add_parser(
        "factions", help="Inspect and edit campaign factions and presets."
    )
    faction_actions = factions.add_subparsers(dest="action", required=True)
    for action in ("show", "export"):
        faction = faction_actions.add_parser(action)
        source = faction.add_mutually_exclusive_group(required=True)
        source.add_argument("--name", help="Faction name from catalog.")
        source.add_argument("--from-file", type=Path, help="Existing faction preset.")
        faction.add_argument("--layouts-dir", type=Path, help="Custom ground layouts.")
        faction.add_argument(
            "--force-group",
            type=Path,
            action="append",
            default=[],
            help="Custom preset group YAML. Repeatable.",
        )
        if action == "export":
            faction.add_argument(
                "--overrides", type=Path, help="JSON fields to replace."
            )
            faction.add_argument(
                "--file", type=Path, required=True, help="Output JSON."
            )
    for action in ("campaign-show", "campaign-edit", "campaign-equipment"):
        faction = faction_actions.add_parser(action)
        faction.add_argument("--work-dir", required=True, type=Path)
        faction.add_argument("--side", choices=("blue", "red"), default="blue")
        if action == "campaign-edit":
            faction.add_argument("--doctrine", help="Doctrine name from campaign-show.")
            faction.add_argument("--jtac", action=argparse.BooleanOptionalAction)
            faction.add_argument(
                "--add-equipment",
                nargs=2,
                metavar=("CATEGORY", "VARIANT"),
                action="append",
                default=[],
                help="Add a faction unit. Repeatable.",
            )
            faction.add_argument("--invalidate-export", action="store_true")
        if action == "campaign-equipment":
            faction.add_argument(
                "--category", choices=EQUIPMENT_CATEGORIES, required=True
            )
    generate = commands.add_parser(
        "generate", help="Create a save and first-turn .miz."
    )
    generate.add_argument("--campaign", required=True, type=Path, help="Campaign file.")
    generate.add_argument(
        "--config", type=Path, help="Optional JSON campaign configuration."
    )
    generate.add_argument(
        "--settings-preset",
        type=Path,
        help="Use a GUI settings ZIP as the default profile.",
    )
    generate.add_argument(
        "--layouts-dir", type=Path, help="Custom ground layout templates."
    )
    generate.add_argument(
        "--blue-air-wing", type=Path, help="Blue air-wing preset YAML."
    )
    generate.add_argument("--red-air-wing", type=Path, help="Red air-wing preset YAML.")
    for side in ("blue", "red"):
        generate.add_argument(
            f"--{side}-force-group",
            type=Path,
            action="append",
            default=[],
            help=f"Import a preset group YAML into the {side} faction. Repeatable.",
        )
        faction = generate.add_mutually_exclusive_group()
        faction.add_argument(
            f"--{side}", help=f"Override the campaign's recommended {side} faction."
        )
        faction.add_argument(
            f"--{side}-faction-file",
            type=Path,
            help=f"Use a custom {side} faction preset.",
        )
    generate.add_argument(
        "--date", type=date.fromisoformat, help="Start date (YYYY-MM-DD)."
    )
    generate.add_argument(
        "--blue-player-slots",
        type=int,
        default=0,
        metavar="COUNT",
        help="Ensure at least COUNT blue player slots (default: 0).",
    )
    generate.add_argument(
        "--work-dir",
        required=True,
        type=Path,
        help="New or empty directory for this run.",
    )
    export = commands.add_parser(
        "export-mission", help="Export the current turn's .miz."
    )
    export.add_argument("--work-dir", required=True, type=Path)
    export.add_argument(
        "--simulate-seconds",
        type=int,
        help="Advance up to this many simulation seconds.",
    )
    export.add_argument("--invalidate-export", action="store_true")
    simulation = commands.add_parser(
        "simulation", help="Run and inspect a paused pre-mission simulation."
    )
    simulation_actions = simulation.add_subparsers(dest="action", required=True)
    for action in (
        "start",
        "step",
        "status",
        "reset",
        "cancel-flight",
        "cancel-package",
    ):
        sim = simulation_actions.add_parser(action)
        sim.add_argument("--work-dir", required=True, type=Path)
        if action != "status":
            sim.add_argument("--invalidate-export", action="store_true")
        if action == "step":
            sim.add_argument("--seconds", required=True, type=int)
            sim.add_argument("--continue-past-stop", action="store_true")
        if action == "cancel-flight":
            sim.add_argument("--flight", required=True)
        if action == "cancel-package":
            sim.add_argument("--side", choices=("blue", "red"), default="blue")
            sim.add_argument("--index", required=True, type=int)
    pretense = commands.add_parser(
        "export-pretense", help="Export a standalone Pretense campaign mission."
    )
    pretense.add_argument("--work-dir", required=True, type=Path)
    apply = commands.add_parser("apply-results", help="Settle a finished mission.")
    apply.add_argument("--work-dir", required=True, type=Path)
    apply.add_argument(
        "--results", required=True, type=Path, help="DCS state JSON file."
    )
    apply.add_argument(
        "--force-end", action="store_true", help="Settle an unfinished result."
    )
    preview = commands.add_parser(
        "preview-results", help="Show losses before settlement."
    )
    preview.add_argument("--work-dir", required=True, type=Path)
    preview.add_argument("--results", required=True, type=Path)
    skip = commands.add_parser(
        "skip-turn", help="Advance the campaign without a mission."
    )
    skip.add_argument("--work-dir", required=True, type=Path)
    skip.add_argument("--expect-turn", type=int)
    skip.add_argument("--invalidate-export", action="store_true")
    import_save = commands.add_parser(
        "import-save", help="Import a local campaign save."
    )
    import_save.add_argument("--work-dir", required=True, type=Path)
    import_save.add_argument("--save", required=True, type=Path)
    import_gui = commands.add_parser(
        "import-gui-save", help="Bring an edited GUI save back into the current turn."
    )
    import_gui.add_argument("--work-dir", required=True, type=Path)
    import_gui.add_argument("--save", required=True, type=Path)
    import_gui.add_argument("--invalidate-export", action="store_true")
    layouts = commands.add_parser(
        "layouts", help="Manage campaign ground layout templates."
    )
    layout_actions = layouts.add_subparsers(dest="action", required=True)
    layout_list = layout_actions.add_parser("list")
    layout_list.add_argument("--work-dir", required=True, type=Path)
    layout_import = layout_actions.add_parser("import")
    layout_import.add_argument("--work-dir", required=True, type=Path)
    layout_source = layout_import.add_mutually_exclusive_group(required=True)
    layout_source.add_argument("--directory", type=Path)
    layout_source.add_argument(
        "--reset", action="store_true", help="Clear custom layouts."
    )
    layout_import.add_argument("--invalidate-export", action="store_true")
    force_groups = commands.add_parser(
        "force-groups", help="Manage faction preset groups."
    )
    group_actions = force_groups.add_subparsers(dest="action", required=True)
    for action in ("list", "add", "remove"):
        group = group_actions.add_parser(action)
        group.add_argument("--work-dir", required=True, type=Path)
        group.add_argument("--side", choices=("blue", "red"), default="blue")
        if action != "list":
            group.add_argument("--invalidate-export", action="store_true")
        if action == "add":
            source = group.add_mutually_exclusive_group(required=True)
            source.add_argument("--name")
            source.add_argument("--file", type=Path)
        if action == "remove":
            group.add_argument("--name", required=True)
    export_save = commands.add_parser(
        "export-save", help="Copy the current campaign save."
    )
    export_save.add_argument("--work-dir", required=True, type=Path)
    export_save.add_argument("--save", required=True, type=Path)
    gui = commands.add_parser(
        "gui", help="Open a copy of the current campaign in Retribution."
    )
    gui.add_argument("--work-dir", required=True, type=Path)
    gui.add_argument(
        "--dcs-install",
        type=Path,
        help="Temporarily enable DCS result export until the GUI closes.",
    )
    doctor = commands.add_parser(
        "doctor", help="Inspect DCS result export and state files."
    )
    doctor.add_argument("--work-dir", type=Path)
    doctor.add_argument("--dcs-install", type=Path)
    doctor.add_argument("--results", type=Path)
    status = commands.add_parser("status", help="Show the current campaign and turn.")
    status.add_argument("--work-dir", required=True, type=Path)
    finance = commands.add_parser(
        "finances", help="Show or adjust the campaign balance."
    )
    finance.add_argument("--work-dir", required=True, type=Path)
    finance.add_argument("--side", choices=("blue", "red"), default="blue")
    finance.add_argument(
        "--cheat-budget",
        type=int,
        choices=MONEY_CHEAT_AMOUNTS,
        help="Adjust the blue budget in millions.",
    )
    finance.add_argument("--invalidate-export", action="store_true")
    stats = commands.add_parser("stats", help="Show the recorded force counts by turn.")
    stats.add_argument("--work-dir", required=True, type=Path)
    messages = commands.add_parser(
        "messages", help="Show the campaign's information panel."
    )
    messages.add_argument("--work-dir", required=True, type=Path)
    messages.add_argument("--limit", type=int)
    notes = commands.add_parser("notes", help="Read or edit campaign kneeboard notes.")
    note_actions = notes.add_subparsers(dest="action", required=True)
    for action in ("show", "set", "clear"):
        note = note_actions.add_parser(action)
        note.add_argument("--work-dir", required=True, type=Path)
        if action != "show":
            note.add_argument("--invalidate-export", action="store_true")
        if action == "set":
            source = note.add_mutually_exclusive_group(required=True)
            source.add_argument("--file", type=Path)
            source.add_argument("--text")
    for name in ("bases", "squadrons", "packages"):
        group = commands.add_parser(name, help=f"Inspect campaign {name}.")
        group_actions = group.add_subparsers(dest="action", required=True)
        listing = group_actions.add_parser("list")
        listing.add_argument("--work-dir", required=True, type=Path)
        sides = ("all", "blue", "red")
        if name == "bases":
            sides += ("neutral",)
        listing.add_argument("--side", choices=sides, default="all")
        if name == "bases":
            for action in ("repair-runway", "cheat-runway", "cheat-capture"):
                base_edit = group_actions.add_parser(action)
                base_edit.add_argument("--work-dir", required=True, type=Path)
                base_edit.add_argument("--base", required=True)
                base_edit.add_argument("--invalidate-export", action="store_true")
        if name == "squadrons":
            for action in ("catalog", "add", "remove", "replace"):
                edit_squadron = group_actions.add_parser(action)
                edit_squadron.add_argument("--work-dir", required=True, type=Path)
                edit_squadron.add_argument(
                    "--side", choices=("blue", "red"), default="blue"
                )
                if action != "catalog":
                    edit_squadron.add_argument(
                        "--invalidate-export", action="store_true"
                    )
                if action == "add":
                    edit_squadron.add_argument("--aircraft", required=True)
                    edit_squadron.add_argument("--base", required=True)
                    edit_squadron.add_argument("--primary-task", required=True)
                    edit_squadron.add_argument(
                        "--size", type=int, default=DEFAULT_SQUADRON_SIZE
                    )
                    edit_squadron.add_argument("--preset")
                if action in ("remove", "replace"):
                    edit_squadron.add_argument("--squadron", required=True)
                if action == "replace":
                    edit_squadron.add_argument("--preset", required=True)
            for action in ("show", "configure", "liveries"):
                squadron = group_actions.add_parser(action)
                squadron.add_argument("--work-dir", required=True, type=Path)
                squadron.add_argument("--squadron", required=True)
                squadron.add_argument("--side", choices=("blue", "red"), default="blue")
                if action == "liveries":
                    squadron.add_argument("--dcs-install", type=Path)
                    squadron.add_argument("--dcs-saved-games", type=Path)
                if action == "configure":
                    squadron.add_argument("--name")
                    squadron.add_argument("--nickname")
                    squadron.add_argument(
                        "--clear-nickname",
                        dest="nickname",
                        action="store_const",
                        const="",
                    )
                    squadron.add_argument("--max-size", type=int)
                    squadron.add_argument("--primary-task")
                    squadron.add_argument("--auto-tasks", nargs="*")
                    livery = squadron.add_mutually_exclusive_group()
                    livery.add_argument("--livery")
                    livery.add_argument(
                        "--livery-set", action=argparse.BooleanOptionalAction
                    )
                    squadron.add_argument("--invalidate-export", action="store_true")
            for action in ("relocate", "cancel-relocation"):
                relocation = group_actions.add_parser(action)
                relocation.add_argument("--work-dir", required=True, type=Path)
                relocation.add_argument("--squadron", required=True)
                relocation.add_argument(
                    "--side", choices=("blue", "red"), default="blue"
                )
                relocation.add_argument("--invalidate-export", action="store_true")
                if action == "relocate":
                    relocation.add_argument("--destination", required=True)
                    relocation.add_argument("--instant", action="store_true")
            roster = group_actions.add_parser("pilots")
            roster.add_argument("--work-dir", required=True, type=Path)
            roster.add_argument("--squadron", required=True)
            roster.add_argument("--side", choices=("blue", "red"), default="blue")
            pilot_update = group_actions.add_parser("pilot-update")
            pilot_update.add_argument("--work-dir", required=True, type=Path)
            pilot_update.add_argument("--squadron", required=True)
            pilot_update.add_argument("--side", choices=("blue", "red"), default="blue")
            pilot_update.add_argument("--pilot", type=int, required=True)
            pilot_update.add_argument("--name")
            pilot_update.add_argument("--role", choices=("ai", "player"))
            pilot_update.add_argument("--status", choices=("active", "leave"))
            pilot_update.add_argument("--invalidate-export", action="store_true")
        if name == "packages":
            automatic = group_actions.add_parser("auto-create")
            automatic.add_argument("--work-dir", required=True, type=Path)
            automatic.add_argument("--side", choices=("blue", "red"), default="blue")
            automatic.add_argument("--target", required=True)
            automatic.add_argument("--file", required=True, type=Path)
            automatic.add_argument("--name")
            automatic.add_argument("--invalidate-export", action="store_true")
            for action in ("create", "update", "cancel", "clone"):
                package = group_actions.add_parser(action)
                package.add_argument("--work-dir", required=True, type=Path)
                package.add_argument("--invalidate-export", action="store_true")
                if action == "create":
                    package.add_argument("--target", required=True)
                else:
                    package.add_argument("--index", required=True, type=int)
                if action in ("create", "update"):
                    package.add_argument("--name")
                    timing = package.add_mutually_exclusive_group()
                    timing.add_argument("--tot", type=datetime.fromisoformat)
                    timing.add_argument("--asap", action="store_true")
    air_wing = commands.add_parser("air-wing", help="Exchange air-wing presets.")
    air_wing_actions = air_wing.add_subparsers(dest="action", required=True)
    for action in ("export-preset", "import-preset"):
        preset = air_wing_actions.add_parser(action)
        preset.add_argument("--work-dir", required=True, type=Path)
        preset.add_argument("--file", required=True, type=Path)
        preset.add_argument("--side", choices=("blue", "red"), required=True)
        if action == "import-preset":
            preset.add_argument("--invalidate-export", action="store_true")
    flights = commands.add_parser("flights", help="Inspect and edit blue flights.")
    flight_actions = flights.add_subparsers(dest="action", required=True)
    show_flight = flight_actions.add_parser("show")
    show_flight.add_argument("--work-dir", required=True, type=Path)
    show_flight.add_argument("--flight", required=True)
    squadron_options = flight_actions.add_parser("squadron-options")
    squadron_options.add_argument("--work-dir", required=True, type=Path)
    squadron_options.add_argument("--flight", required=True)
    for action in ("add", "update", "remove", "clone", "reassign"):
        flight = flight_actions.add_parser(action)
        flight.add_argument("--work-dir", required=True, type=Path)
        flight.add_argument("--invalidate-export", action="store_true")
        if action == "add":
            flight.add_argument("--package", required=True, type=int)
            flight.add_argument("--squadron", required=True)
            flight.add_argument("--task", required=True)
            flight.add_argument("--divert")
            flight.add_argument("--name")
        else:
            flight.add_argument("--flight", required=True)
        if action == "reassign":
            flight.add_argument("--squadron", required=True)
        if action == "update":
            flight.add_argument("--name")
            divert = flight.add_mutually_exclusive_group()
            divert.add_argument("--divert")
            divert.add_argument("--clear-divert", action="store_true")
            flight.add_argument("--tot-offset-seconds", type=int)
        if action in ("add", "update"):
            flight.add_argument("--count", type=int, required=action == "add")
            flight.add_argument("--player-slots", type=int)
            flight.add_argument(
                "--start-type", choices=[item.value for item in StartType]
            )
    assignment = flight_actions.add_parser("assign-pilot")
    assignment.add_argument("--work-dir", required=True, type=Path)
    assignment.add_argument("--flight", required=True)
    assignment.add_argument("--slot", required=True, type=int)
    selection = assignment.add_mutually_exclusive_group(required=True)
    selection.add_argument("--pilot", type=int)
    selection.add_argument("--unassign", action="store_true")
    assignment.add_argument("--invalidate-export", action="store_true")
    waypoints = commands.add_parser(
        "waypoints", help="Inspect and edit blue flight routes."
    )
    waypoint_actions = waypoints.add_subparsers(dest="action", required=True)
    waypoint_presets = waypoint_actions.add_parser("presets")
    waypoint_presets.add_argument("--work-dir", required=True, type=Path)
    for action in (
        "list",
        "move",
        "rename",
        "altitude",
        "insert-nav",
        "delete",
        "append-rtb",
        "append-preset",
        "replan",
    ):
        waypoint = waypoint_actions.add_parser(action)
        waypoint.add_argument("--work-dir", required=True, type=Path)
        waypoint.add_argument("--flight", required=True)
        if action != "list":
            waypoint.add_argument("--invalidate-export", action="store_true")
        if action in ("move", "rename", "altitude", "insert-nav", "delete"):
            waypoint.add_argument("--index", type=int, required=action != "altitude")
        if action == "move":
            waypoint.add_argument("--x", type=float, required=True)
            waypoint.add_argument("--y", type=float, required=True)
        if action == "rename":
            waypoint.add_argument("--name", required=True)
        if action == "altitude":
            waypoint.add_argument("--feet", type=int, required=True)
        if action == "delete":
            waypoint.add_argument("--custom", action="store_true")
        if action == "append-preset":
            waypoint.add_argument("--preset", required=True)
            waypoint.add_argument("--include-location", action="store_true")
        if action == "replan":
            waypoint.add_argument("--task", required=True)
    comms = commands.add_parser(
        "comms", help="Inspect and edit mission radio assignments."
    )
    comms_actions = comms.add_subparsers(dest="action", required=True)
    for action in ("show", "set"):
        assignment = comms_actions.add_parser(action)
        assignment.add_argument("--work-dir", required=True, type=Path)
        target = assignment.add_mutually_exclusive_group(required=True)
        target.add_argument("--flight")
        target.add_argument("--package", type=int)
        target.add_argument("--base")
        if action == "set":
            assignment.add_argument("--frequency")
            assignment.add_argument("--modulation", choices=("AM", "FM"))
            assignment.add_argument("--callsign")
            assignment.add_argument("--callsign-number", type=int)
            assignment.add_argument("--tacan")
            assignment.add_argument("--tacan-name")
            assignment.add_argument("--link4")
            assignment.add_argument("--icls")
            assignment.add_argument("--icls-name")
            assignment.add_argument("--invalidate-export", action="store_true")
    payload = commands.add_parser(
        "payload", help="Inspect and edit DCS aircraft payloads."
    )
    payload_actions = payload.add_subparsers(dest="action", required=True)
    for action in ("show", "options", "set", "liveries"):
        aircraft = payload_actions.add_parser(action)
        aircraft.add_argument("--work-dir", required=True, type=Path)
        aircraft.add_argument("--flight", required=True)
        if action == "liveries":
            aircraft.add_argument("--dcs-install", type=Path)
            aircraft.add_argument("--dcs-saved-games", type=Path)
        if action == "set":
            aircraft.add_argument("--slot", type=int)
            aircraft.add_argument("--preset")
            aircraft.add_argument("--pylons-file", type=Path)
            aircraft.add_argument("--fuel-kg", type=int)
            aircraft.add_argument("--livery")
            aircraft.add_argument("--livery-set", action=argparse.BooleanOptionalAction)
            aircraft.add_argument(
                "--same-loadout", action=argparse.BooleanOptionalAction
            )
            aircraft.add_argument(
                "--same-livery", action=argparse.BooleanOptionalAction
            )
            aircraft.add_argument("--invalidate-export", action="store_true")
    for action in ("properties", "pylon-settings"):
        options = payload_actions.add_parser(action)
        options.add_argument("--work-dir", required=True, type=Path)
        options.add_argument("--flight", required=True)
        options.add_argument("--slot", type=int, default=1)
        options.add_argument("--invalidate-export", action="store_true")
        if action == "pylon-settings":
            options.add_argument("--pylon", required=True, type=int)
            source = options.add_mutually_exclusive_group()
            source.add_argument("--file", type=Path)
            source.add_argument("--reset", action="store_true")
        else:
            options.add_argument("--file", type=Path)
    settings = commands.add_parser(
        "settings", help="Inspect or edit campaign settings."
    )
    actions = settings.add_subparsers(dest="action", required=True)
    show = actions.add_parser("show")
    show.add_argument("--work-dir", required=True, type=Path)
    settings_apply = actions.add_parser(
        "apply", help="Apply settings from a JSON file."
    )
    settings_apply.add_argument("--work-dir", required=True, type=Path)
    settings_apply.add_argument("--file", required=True, type=Path)
    settings_apply.add_argument("--invalidate-export", action="store_true")
    for action in ("export-preset", "import-preset"):
        preset = actions.add_parser(action)
        preset.add_argument("--work-dir", required=True, type=Path)
        preset.add_argument("--file", required=True, type=Path)
        if action == "import-preset":
            preset.add_argument("--invalidate-export", action="store_true")
    procurement = commands.add_parser("procure", help="Manage blue coalition orders.")
    procurement_actions = procurement.add_subparsers(dest="action", required=True)
    procure_list = procurement_actions.add_parser("list")
    procure_list.add_argument("--work-dir", required=True, type=Path)
    procure_list.add_argument("--base", required=True)
    for action in ("buy", "sell"):
        transaction = procurement_actions.add_parser(action)
        transaction.add_argument("--work-dir", required=True, type=Path)
        target = transaction.add_mutually_exclusive_group(required=True)
        target.add_argument("--base")
        target.add_argument("--squadron")
        transaction.add_argument("--unit")
        transaction.add_argument("--count", required=True, type=int)
        transaction.add_argument("--invalidate-export", action="store_true")
    transfer = commands.add_parser(
        "transfers", help="Manage blue ground unit transfers."
    )
    transfer_actions = transfer.add_subparsers(dest="action", required=True)
    transfer_actions.add_parser("list").add_argument(
        "--work-dir", required=True, type=Path
    )
    create = transfer_actions.add_parser("create")
    create.add_argument("--work-dir", required=True, type=Path)
    create.add_argument("--origin", required=True)
    create.add_argument("--destination", required=True)
    create.add_argument("--units-file", required=True, type=Path)
    create.add_argument("--airlift", action="store_true")
    create.add_argument("--invalidate-export", action="store_true")
    cancel = transfer_actions.add_parser("cancel")
    cancel.add_argument("--work-dir", required=True, type=Path)
    cancel.add_argument("--index", required=True, type=int)
    cancel.add_argument("--invalidate-export", action="store_true")
    plan = commands.add_parser(
        "plan", help="Check and reschedule the blue tasking order."
    )
    plan_actions = plan.add_subparsers(dest="action", required=True)
    validate = plan_actions.add_parser("validate")
    validate.add_argument("--work-dir", required=True, type=Path)
    target_catalog = plan_actions.add_parser("targets")
    target_catalog.add_argument("--work-dir", required=True, type=Path)
    target_catalog.add_argument("--side", choices=("blue", "red"), default="blue")
    reschedule = plan_actions.add_parser("reschedule")
    reschedule.add_argument("--work-dir", required=True, type=Path)
    reschedule.add_argument("--invalidate-export", action="store_true")
    frontlines = commands.add_parser("frontlines", help="Manage campaign front lines.")
    frontline_actions = frontlines.add_subparsers(dest="action", required=True)
    frontline_actions.add_parser("list").add_argument(
        "--work-dir", required=True, type=Path
    )
    for action in ("set-stance", "cheat-move"):
        front_line_edit = frontline_actions.add_parser(action)
        front_line_edit.add_argument("--work-dir", required=True, type=Path)
        front_line_edit.add_argument("--base", required=True)
        front_line_edit.add_argument("--opponent", required=True)
        front_line_edit.add_argument("--invalidate-export", action="store_true")
        if action == "set-stance":
            front_line_edit.add_argument(
                "--stance",
                choices=[stance.name for stance in CombatStance],
                required=True,
            )
        else:
            front_line_edit.add_argument(
                "--direction", choices=("advance", "retreat"), required=True
            )
    map_parser = commands.add_parser(
        "map", help="Inspect the campaign map and plan destinations."
    )
    map_actions = map_parser.add_subparsers(dest="action", required=True)
    show_map = map_actions.add_parser("show")
    show_map.add_argument("--work-dir", required=True, type=Path)
    show_map.add_argument("--simulation", action="store_true")
    for action in ("in-range", "move", "cancel-travel"):
        destination = map_actions.add_parser(action)
        destination.add_argument("--work-dir", required=True, type=Path)
        target = destination.add_mutually_exclusive_group(required=True)
        target.add_argument("--base")
        target.add_argument("--object")
        if action != "cancel-travel":
            destination.add_argument("--x", type=float)
            destination.add_argument("--y", type=float)
            destination.add_argument("--lat", type=float)
            destination.add_argument("--lng", type=float)
        if action != "in-range":
            destination.add_argument("--invalidate-export", action="store_true")
    ground_objects = commands.add_parser(
        "ground-objects", help="Inspect and edit theater ground objects."
    )
    ground_actions = ground_objects.add_subparsers(dest="action", required=True)
    for action in (
        "show",
        "configure",
        "repair",
        "disband",
        "options",
        "quote",
        "replace",
    ):
        ground = ground_actions.add_parser(action)
        ground.add_argument("--work-dir", required=True, type=Path)
        ground.add_argument("--object", required=True)
        if action in ("configure", "repair", "disband", "replace"):
            ground.add_argument("--invalidate-export", action="store_true")
        if action == "repair":
            ground.add_argument("--unit", type=int, required=True)
        if action in ("quote", "replace"):
            ground.add_argument("--group", required=True)
            ground.add_argument("--layout", required=True)
            ground.add_argument("--selection", type=Path)
        if action == "configure":
            ground.add_argument("--side", choices=("blue", "red"), default="blue")
            heading = ground.add_mutually_exclusive_group()
            heading.add_argument("--heading", type=int)
            heading.add_argument("--face-conflict", action="store_true")
            ground.add_argument("--hidden", action=argparse.BooleanOptionalAction)
    return parser.parse_args()


def catalog() -> dict[str, object]:
    campaigns = []
    with TemporaryDirectory(prefix="retribution-catalog-") as directory:
        persistency.setup(directory, prefer_liberation_payloads=False, port=16880)
        for path in sorted(Campaign.iter_campaign_defs()):
            try:
                campaign = Campaign.from_file(path)
                if not (path.parent / campaign.data["miz"]).is_file():
                    raise ValueError("Campaign mission template is missing")
            except (
                KeyError,
                OSError,
                RuntimeError,
                TypeError,
                ValueError,
                YAMLError,
            ) as error:
                logging.warning("Skipping %s: %s", path, error)
                continue
            campaigns.append(
                {
                    "name": campaign.name,
                    "path": path.as_posix(),
                    "theater": campaign.data["theater"],
                    "compatible": campaign.is_compatible,
                    "recommended_blue": campaign.recommended_player_faction,
                    "recommended_red": campaign.recommended_enemy_faction,
                    "recommended_date": (
                        campaign.recommended_start_date.isoformat()
                        if campaign.recommended_start_date is not None
                        else None
                    ),
                }
            )
        factions = sorted(FACTIONS)
    return {"campaigns": campaigns, "factions": factions}


def faction_preset(args: argparse.Namespace) -> dict[str, object]:
    with TemporaryDirectory(prefix="retribution-faction-") as directory:
        persistency.setup(directory, prefer_liberation_payloads=False, port=16880)
        layouts = (
            LayoutLoader.read_directory(args.layouts_dir) if args.layouts_dir else {}
        )
        groups = [ForceGroup.load_file(file, layouts) for file in args.force_group]
        faction = resolve_faction(args.name, args.from_file, groups)
        if args.action == "show":
            return {"faction": faction.to_dict()}
        if args.overrides:
            faction = edit_faction(faction, args.overrides)
        file = args.file.resolve()
        file.write_text(
            json.dumps(faction.to_dict(), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        return {"name": faction.name, "file": str(file)}


def adjust_blue_budget(game: Game, amount: int) -> dict:
    game.adjust_budget(amount, Player.BLUE)
    return headless_queries.finances(game, Player.BLUE)


def add_blue_player_flights(game: Game, remaining: int) -> list[Package]:
    packages = []
    for squadron in game.blue.air_wing.iter_squadrons():
        base = squadron.location
        if (
            not squadron.aircraft.flyable
            or isinstance(base, OffMapSpawn)
            or not base.runway_is_operational()
            or not base.can_operate(squadron.aircraft)
        ):
            continue

        parking = max(0, base.unclaimed_parking(ParkingType().from_squadron(squadron)))
        count = min(
            remaining,
            squadron.number_of_available_pilots,
            squadron.untasked_aircraft + parking,
        )
        if not count:
            continue

        # Turn zero skips regular mission planning and can start with an empty inventory.
        aircraft_needed = max(0, count - squadron.untasked_aircraft)
        squadron.initial_aircraft += aircraft_needed
        squadron.owned_aircraft += aircraft_needed
        squadron.untasked_aircraft += aircraft_needed

        start_type = (
            base.required_aircraft_start_type or game.settings.default_start_type_client
        )
        for offset in range(0, count, squadron.aircraft.max_group_size):
            package = Package(base, game.db.flights)
            flight = Flight(
                package,
                squadron,
                min(count - offset, squadron.aircraft.max_group_size),
                FlightType.FERRY,
                start_type,
                divert=None,
            )
            flight.set_custom_waypoints([WaypointBuilder(flight).land(flight.arrival)])
            package.add_flight(flight)
            game.blue.ato.add_package(package)
            packages.append(package)
        remaining -= count
        if not remaining:
            break
    return packages


def assign_blue_player_slots(game: Game, minimum: int) -> None:
    if not minimum:
        return

    members = [
        member
        for package in game.blue.ato.packages
        for flight in package.flights
        if flight.unit_type.flyable and flight.departure.runway_is_operational()
        for member in flight.iter_members()
        if member.pilot is not None
    ]
    packages = []
    if minimum > len(members):
        packages = add_blue_player_flights(game, minimum - len(members))
    members.extend(
        member
        for package in packages
        for flight in package.flights
        for member in flight.iter_members()
    )
    if minimum > len(members):
        raise ValueError(
            f"Requested {minimum} blue player slots, but only {len(members)} are available."
        )

    existing = sum(member.is_player for member in members)
    ai_piloted_members = [member for member in members if not member.is_player]
    for member in ai_piloted_members[: max(0, minimum - existing)]:
        assert member.pilot is not None
        member.pilot.player = True
        apply_default_player_laser_code(member, game.settings, game.laser_code_registry)
    for package in packages:
        package.set_tot_asap(game.conditions.start_time)


def generate(args: argparse.Namespace) -> dict[str, object]:
    if args.blue_player_slots < 0:
        raise ValueError("--blue-player-slots must be a non-negative integer.")
    start = perf_counter()
    work_dir = args.work_dir.resolve()
    work_dir.mkdir(parents=True, exist_ok=True)
    if any(work_dir.iterdir()):
        raise ValueError(f"Work directory must be empty: {work_dir}")

    output_dir = work_dir / "output"
    with TemporaryDirectory(prefix=".generate-", dir=work_dir) as directory:
        staging_dir = Path(directory)
        prepare_profile(staging_dir / "profile")
        campaign = Campaign.from_file(args.campaign)
        layouts = (
            LayoutLoader.read_directory(args.layouts_dir) if args.layouts_dir else {}
        )
        blue = resolve_faction(
            args.blue or campaign.recommended_player_faction,
            args.blue_faction_file,
            [ForceGroup.load_file(file, layouts) for file in args.blue_force_group],
        )
        red = resolve_faction(
            args.red or campaign.recommended_enemy_faction,
            args.red_faction_file,
            [ForceGroup.load_file(file, layouts) for file in args.red_force_group],
        )
        start_date = args.date or campaign.recommended_start_date or date.today()
        config = (
            json.loads(args.config.read_text(encoding="utf-8-sig"))
            if args.config
            else {}
        )
        settings, options = campaign_options(campaign, config, args.settings_preset)
        game = create_campaign_game(
            campaign,
            blue,
            red,
            settings,
            datetime.combine(start_date, time.min),
            blue_air_wing=args.blue_air_wing,
            red_air_wing=args.red_air_wing,
            custom_ground_layouts=layouts,
            **options,
        )
        assign_blue_player_slots(game, args.blue_player_slots)

        artifacts = staging_dir / "output"
        artifacts.mkdir()
        save_path = output_dir / "campaign.retribution"
        write_save(game, artifacts / save_path.name)
        write_export(
            game, artifacts, "first-turn.miz", minimum_slots=args.blue_player_slots
        )
        artifacts.rename(output_dir)

    mission = read_export(output_dir)
    warnings = []
    if not mission["blue_client_slots"]:
        warnings.append("The first mission has no blue player client slots.")
    if not campaign.is_compatible:
        warnings.append(
            "The campaign format version differs from this build's supported versions."
        )
    return {
        "campaign": campaign.name,
        "blue": blue.name,
        "red": red.name,
        "date": start_date.isoformat(),
        "save": str(save_path),
        **mission,
        "warnings": warnings,
        "elapsed_seconds": round(perf_counter() - start, 3),
    }


def edit_mission_plan(game: Game, args: argparse.Namespace) -> dict:
    if args.command == "packages":
        if args.action == "create":
            return headless_flights.create_package(
                game, args.target, args.name, args.tot
            )
        if args.action == "cancel":
            return headless_flights.cancel_package(game, args.index)
        if args.action == "clone":
            return headless_flights.clone_package(game, args.index)
        return headless_flights.configure_package(
            game,
            headless_flights.blue_package(game, args.index),
            args.name,
            args.tot,
            args.asap,
        )
    if args.action == "remove":
        return headless_flights.remove_flight(game, args.flight)
    if args.action == "clone":
        return headless_flights.clone_flight(game, args.flight)
    if args.action == "reassign":
        return headless_flights.change_squadron(game, args.flight, args.squadron)
    if args.action == "assign-pilot":
        return headless_flights.assign_pilot(game, args.flight, args.slot, args.pilot)
    if args.action == "update":
        return headless_flights.update_flight(
            game,
            args.flight,
            args.count,
            args.player_slots,
            args.start_type,
            name=args.name,
            divert=args.divert,
            clear_divert=args.clear_divert,
            tot_offset_seconds=args.tot_offset_seconds,
        )
    return headless_flights.add_flight(
        game,
        args.package,
        args.squadron,
        args.task,
        args.count,
        args.player_slots,
        args.start_type,
        args.divert,
        args.name,
    )


def doctor(args: argparse.Namespace) -> dict:
    if not (args.work_dir or args.dcs_install or args.results):
        raise ValueError("Provide --work-dir, --dcs-install, or --results to inspect.")
    report: dict = {}
    expected_mission = None
    if args.work_dir is not None:
        with HeadlessCampaign(args.work_dir).inspect() as (game, _, export):
            expected_mission = export["mission_id"] if export is not None else None
            report.update(turn=game.turn, expected_mission_id=expected_mission)
    if args.dcs_install is not None:
        report["dcs"] = headless_diagnostics.inspect_scripting(args.dcs_install)
    if args.results is not None:
        report["results"] = headless_diagnostics.inspect_results(
            args.results, expected_mission
        )
    return report


def air_wing_preset(campaign: HeadlessCampaign, args: argparse.Namespace) -> dict:
    side = Player[args.side.upper()]
    path = args.file.resolve()
    result = {"preset": str(path), "side": args.side}
    if args.action == "export-preset":
        with campaign.inspect() as (game, _save, _export):
            coalition = game.coalition_for(side)
            write_air_wing_preset(path, coalition)
            return {**result, "turn": game.turn, "squadrons": coalition.air_wing.size}

    def replace(game: Game) -> dict:
        coalition = game.coalition_for(side)
        import_air_wing_preset(path, coalition)
        return {**result, "squadrons": coalition.air_wing.size}

    return campaign.edit(replace, invalidate_export=args.invalidate_export)


def edit_squadron_formation(game: Game, args: argparse.Namespace) -> dict:
    coalition = game.coalition_for(Player[args.side.upper()])
    if args.action == "add":
        return headless_airwing.add_squadron(
            coalition,
            args.aircraft,
            args.base,
            headless_flights.flight_task(args.primary_task),
            args.size,
            args.preset,
        )
    if args.action == "replace":
        return headless_airwing.replace_squadron(coalition, args.squadron, args.preset)
    return headless_airwing.remove_squadron(coalition, args.squadron)


def campaign_notes(campaign: HeadlessCampaign, args: argparse.Namespace) -> dict:
    if args.action == "show":
        with campaign.inspect() as (game, _save, _export):
            return {"turn": game.turn, "notes": game.notes}

    text = ""
    if args.action == "set":
        text = args.file.read_text(encoding="utf-8-sig") if args.file else args.text

    def update(game: Game) -> dict:
        game.notes = text
        return {"notes": game.notes}

    return campaign.edit(update, invalidate_export=args.invalidate_export)


def campaign_simulation(campaign: HeadlessCampaign, args: argparse.Namespace) -> dict:
    if args.action == "status":
        return campaign.simulation_status()
    if args.action == "cancel-flight":
        return campaign.update_simulation(
            lambda sim: cancel_simulated_flight(sim, args.flight),
            invalidate_export=args.invalidate_export,
        )
    if args.action == "cancel-package":
        return campaign.update_simulation(
            lambda sim: cancel_simulated_package(
                sim, Player[args.side.upper()], args.index
            ),
            invalidate_export=args.invalidate_export,
        )
    if args.action != "step":
        return campaign.update_simulation(
            reset=args.action == "reset", invalidate_export=args.invalidate_export
        )
    if args.seconds <= 0:
        raise ValueError("Simulation steps require a positive number of seconds.")

    def step(simulation: MissionSimulation) -> dict:
        advance_simulation(
            simulation, args.seconds, force_continue=args.continue_past_stop
        )
        return {}

    return campaign.update_simulation(step, invalidate_export=args.invalidate_export)


def main() -> int:
    args = parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")
    try:
        with redirect_stdout(sys.stderr):
            load_mods()
            if args.command == "catalog":
                result = catalog()
            elif args.command == "factions" and args.action in ("show", "export"):
                result = faction_preset(args)
            elif args.command == "generate":
                result = generate(args)
            elif args.command == "import-save":
                result = HeadlessCampaign.import_save(args.work_dir, args.save)
            elif args.command == "doctor":
                result = doctor(args)
            else:
                campaign = HeadlessCampaign(args.work_dir)
                if args.command == "export-save":
                    result = campaign.export_save(args.save)
                elif args.command == "gui":
                    result = headless_gui.launch_gui(campaign, args.dcs_install)
                elif args.command == "import-gui-save":
                    result = campaign.import_gui_save(
                        args.save, invalidate_export=args.invalidate_export
                    )
                elif args.command == "air-wing":
                    result = air_wing_preset(campaign, args)
                elif args.command == "factions" and args.action == "campaign-edit":
                    result = campaign.edit(
                        lambda game: edit_campaign_faction(
                            game,
                            Player[args.side.upper()],
                            args.doctrine,
                            args.jtac,
                            args.add_equipment,
                        ),
                        invalidate_export=args.invalidate_export,
                    )
                elif args.command == "layouts" and args.action == "import":
                    result = campaign.edit(
                        lambda game: headless_layouts.import_layouts(
                            game, args.directory
                        ),
                        invalidate_export=args.invalidate_export,
                    )
                elif args.command == "force-groups" and args.action != "list":
                    result = campaign.edit(
                        lambda game: headless_forcegroups.edit_force_groups(
                            game,
                            Player[args.side.upper()],
                            args.action,
                            args.name,
                            getattr(args, "file", None),
                        ),
                        invalidate_export=args.invalidate_export,
                    )
                elif args.command == "notes":
                    result = campaign_notes(campaign, args)
                elif args.command == "finances" and args.cheat_budget is not None:
                    if args.side != "blue":
                        raise ValueError("The budget cheat applies to the blue side.")
                    result = campaign.edit(
                        lambda game: adjust_blue_budget(game, args.cheat_budget),
                        invalidate_export=args.invalidate_export,
                    )
                elif args.command == "simulation":
                    result = campaign_simulation(campaign, args)
                elif args.command == "export-mission":
                    result = campaign.export_mission(
                        simulate_seconds=args.simulate_seconds,
                        invalidate_export=args.invalidate_export,
                    )
                elif args.command == "export-pretense":
                    result = campaign.export_pretense()
                elif args.command == "apply-results":
                    result = campaign.apply_results(
                        args.results, force_end=args.force_end
                    )
                elif args.command == "preview-results":
                    result = campaign.preview_results(args.results)
                elif args.command == "skip-turn":
                    result = campaign.skip_turn(
                        invalidate_export=args.invalidate_export,
                        expect_turn=args.expect_turn,
                    )
                elif args.command == "settings" and args.action == "import-preset":
                    result = campaign.edit(
                        lambda game: import_settings_preset(game, args.file),
                        invalidate_export=args.invalidate_export,
                    )
                elif args.command == "settings" and args.action == "apply":
                    values = json.loads(args.file.read_text(encoding="utf-8-sig"))
                    result = campaign.edit(
                        lambda game: apply_settings(game, values),
                        invalidate_export=args.invalidate_export,
                    )
                elif args.command == "procure" and args.action != "list":
                    result = campaign.edit(
                        lambda game: headless_management.procure(
                            game,
                            args.action,
                            args.count,
                            args.base,
                            args.unit,
                            args.squadron,
                        ),
                        invalidate_export=args.invalidate_export,
                    )
                elif args.command == "transfers" and args.action == "create":
                    quantities = json.loads(
                        args.units_file.read_text(encoding="utf-8-sig")
                    )
                    result = campaign.edit(
                        lambda game: headless_management.create_transfer(
                            game,
                            args.origin,
                            args.destination,
                            quantities,
                            airlift=args.airlift,
                        ),
                        invalidate_export=args.invalidate_export,
                    )
                elif args.command == "transfers" and args.action == "cancel":
                    result = campaign.edit(
                        lambda game: headless_management.cancel_transfer(
                            game, args.index
                        ),
                        invalidate_export=args.invalidate_export,
                    )
                elif args.command == "bases" and args.action == "repair-runway":
                    result = campaign.edit(
                        lambda game: headless_management.repair_runway(game, args.base),
                        invalidate_export=args.invalidate_export,
                    )
                elif args.command == "bases" and args.action in (
                    "cheat-runway",
                    "cheat-capture",
                ):
                    result = campaign.edit(
                        lambda game: headless_management.edit_base_cheat(
                            game, args.base, args.action
                        ),
                        invalidate_export=args.invalidate_export,
                    )
                elif args.command == "squadrons" and args.action in (
                    "add",
                    "replace",
                    "remove",
                ):
                    result = campaign.edit(
                        lambda game: edit_squadron_formation(game, args),
                        invalidate_export=args.invalidate_export,
                    )
                elif args.command == "squadrons" and args.action == "configure":
                    result = campaign.edit(
                        lambda game: headless_management.configure_squadron(
                            game,
                            args.squadron,
                            name=args.name,
                            nickname=args.nickname,
                            max_size=args.max_size,
                            primary_task=args.primary_task,
                            auto_tasks=args.auto_tasks,
                            livery=args.livery,
                            use_livery_set=args.livery_set,
                            side=Player[args.side.upper()],
                        ),
                        invalidate_export=args.invalidate_export,
                    )
                elif args.command == "squadrons" and args.action == "pilot-update":
                    if not any((args.name, args.role, args.status)):
                        raise ValueError("Provide --name, --role, or --status.")
                    result = campaign.edit(
                        lambda game: headless_management.update_pilot(
                            game,
                            args.squadron,
                            args.pilot,
                            args.name,
                            args.role == "player" if args.role else None,
                            args.status == "leave" if args.status else None,
                            side=Player[args.side.upper()],
                        ),
                        invalidate_export=args.invalidate_export,
                    )
                elif args.command == "squadrons" and args.action in (
                    "relocate",
                    "cancel-relocation",
                ):
                    destination = (
                        args.destination if args.action == "relocate" else None
                    )
                    result = campaign.edit(
                        lambda game: headless_management.relocate_squadron(
                            game,
                            args.squadron,
                            destination,
                            instant=args.action == "relocate" and args.instant,
                            side=Player[args.side.upper()],
                        ),
                        invalidate_export=args.invalidate_export,
                    )
                elif args.command == "plan" and args.action == "reschedule":
                    result = campaign.edit(
                        headless_management.reschedule_plan,
                        invalidate_export=args.invalidate_export,
                    )
                elif args.command == "frontlines" and args.action == "set-stance":
                    result = campaign.edit(
                        lambda game: headless_management.set_front_line_stance(
                            game, args.base, args.opponent, CombatStance[args.stance]
                        ),
                        invalidate_export=args.invalidate_export,
                    )
                elif args.command == "frontlines" and args.action == "cheat-move":
                    result = campaign.edit(
                        lambda game: headless_management.move_front_line(
                            game, args.base, args.opponent, args.direction == "advance"
                        ),
                        invalidate_export=args.invalidate_export,
                    )
                elif args.command == "map" and args.action in ("move", "cancel-travel"):
                    result = campaign.edit(
                        lambda game: headless_map.edit_destination(game, args),
                        invalidate_export=args.invalidate_export,
                    )
                elif args.command == "ground-objects" and args.action == "replace":
                    result = campaign.edit(
                        lambda game: headless_groundpurchase.ground_purchase(
                            game, args
                        ),
                        invalidate_export=args.invalidate_export,
                    )
                elif args.command == "ground-objects" and args.action not in (
                    "show",
                    "quote",
                    "options",
                ):
                    result = campaign.edit(
                        lambda game: headless_groundobjects.edit_ground_object(
                            game, args
                        ),
                        invalidate_export=args.invalidate_export,
                    )
                elif args.command == "packages" and args.action == "auto-create":
                    flights = json.loads(args.file.read_text(encoding="utf-8-sig"))
                    result = campaign.edit(
                        lambda game: headless_flights.auto_create_package(
                            game,
                            Player[args.side.upper()],
                            args.target,
                            args.name,
                            flights,
                        ),
                        invalidate_export=args.invalidate_export,
                    )
                elif args.command in ("packages", "flights") and args.action not in (
                    "list",
                    "show",
                    "squadron-options",
                ):
                    result = campaign.edit(
                        lambda game: edit_mission_plan(game, args),
                        invalidate_export=args.invalidate_export,
                    )
                elif args.command == "waypoints" and args.action not in (
                    "list",
                    "presets",
                ):
                    result = campaign.edit(
                        lambda game: headless_waypoints.edit_waypoints(game, args),
                        invalidate_export=args.invalidate_export,
                    )
                elif args.command == "comms" and args.action == "set":
                    result = campaign.edit(
                        lambda game: headless_comms.set_comms(game, args),
                        invalidate_export=args.invalidate_export,
                    )
                elif args.command == "payload" and args.action == "set":
                    result = campaign.edit(
                        lambda game: headless_payload.set_payload(game, args),
                        invalidate_export=args.invalidate_export,
                    )
                elif (
                    args.command == "payload"
                    and args.action in ("properties", "pylon-settings")
                    and (args.file is not None or getattr(args, "reset", False))
                ):
                    result = campaign.edit(
                        lambda game: headless_aircraft_options.aircraft_options(
                            game, args
                        ),
                        invalidate_export=args.invalidate_export,
                    )
                else:
                    with campaign.inspect() as (game, save, export):
                        queries = {
                            "bases": headless_queries.bases,
                            "squadrons": headless_queries.squadrons,
                            "packages": headless_queries.packages,
                        }
                        if args.command == "status":
                            result = headless_queries.status(game, save, export)
                        elif args.command == "finances":
                            result = headless_queries.finances(
                                game, Player[args.side.upper()]
                            )
                        elif args.command == "layouts":
                            result = headless_layouts.list_layouts(game)
                        elif args.command == "factions":
                            side = Player[args.side.upper()]
                            if args.action == "campaign-equipment":
                                result = campaign_equipment_options(
                                    game, side, args.category
                                )
                            else:
                                result = show_campaign_faction(game, side)
                        elif args.command == "force-groups":
                            result = headless_forcegroups.list_force_groups(
                                game, Player[args.side.upper()]
                            )
                        elif args.command == "stats":
                            result = headless_queries.stats(game)
                        elif args.command == "messages":
                            result = headless_queries.messages(game, args.limit)
                        elif (
                            args.command == "settings"
                            and args.action == "export-preset"
                        ):
                            write_preset(args.file, game.settings)
                            result = {
                                "preset": str(args.file.resolve()),
                                "turn": game.turn,
                            }
                        elif args.command == "settings":
                            result = {
                                "turn": game.turn,
                                "settings": headless_queries.settings(game),
                            }
                        elif args.command == "procure":
                            result = headless_management.procurement_catalog(
                                game, args.base
                            )
                        elif args.command == "squadrons" and args.action == "catalog":
                            result = headless_airwing.squadron_catalog(
                                game.coalition_for(Player[args.side.upper()])
                            )
                        elif args.command == "squadrons" and args.action == "show":
                            result = headless_management.describe_squadron(
                                headless_management.squadron_for(
                                    game.coalition_for(Player[args.side.upper()]),
                                    args.squadron,
                                )
                            )
                        elif args.command == "squadrons" and args.action == "pilots":
                            result = headless_management.squadron_roster(
                                game, args.squadron, side=Player[args.side.upper()]
                            )
                        elif args.command == "squadrons" and args.action == "liveries":
                            squadron = headless_management.squadron_for(
                                game.coalition_for(Player[args.side.upper()]),
                                args.squadron,
                            )
                            result = headless_liveries.squadron_livery_options(
                                squadron, args.dcs_install, args.dcs_saved_games
                            )
                        elif args.command == "transfers":
                            result = {
                                "turn": game.turn,
                                "transfers": headless_management.transfers(game),
                            }
                        elif args.command == "plan":
                            if args.action == "targets":
                                result = headless_flights.target_catalog(
                                    game, Player[args.side.upper()]
                                )
                            else:
                                result = headless_queries.validate_plan(game)
                        elif args.command == "flights":
                            if args.action == "squadron-options":
                                result = headless_flights.squadron_options(
                                    game, args.flight
                                )
                            else:
                                flight = headless_flights.blue_flight(game, args.flight)
                                result = headless_flights.flight_details(game, flight)
                        elif args.command == "frontlines":
                            result = headless_management.front_lines(game)
                        elif args.command == "ground-objects":
                            if args.action in ("quote", "options"):
                                result = headless_groundpurchase.ground_purchase(
                                    game, args
                                )
                            else:
                                target = headless_groundobjects.ground_object(
                                    game, args.object
                                )
                                result = headless_groundobjects.describe_ground_object(
                                    game, target
                                )
                        elif args.command == "map":
                            if args.action == "show":
                                result = (
                                    headless_map.simulation_map_snapshot(save.parent)
                                    if args.simulation
                                    else headless_map.map_snapshot(game)
                                )
                            else:
                                result = headless_map.destination_range(game, args)
                        elif args.command == "waypoints":
                            if args.action == "presets":
                                result = headless_waypoints.preset_catalog(game)
                            else:
                                result = headless_waypoints.waypoint_list(
                                    headless_flights.blue_flight(game, args.flight)
                                )
                        elif args.command == "comms":
                            result = headless_comms.comms_info(
                                headless_comms.comms_target(game, args)
                            )
                        elif args.command == "payload":
                            if args.action in ("properties", "pylon-settings"):
                                result = headless_aircraft_options.aircraft_options(
                                    game, args
                                )
                            else:
                                flight = headless_flights.blue_flight(game, args.flight)
                                if args.action == "options":
                                    result = headless_payload.payload_catalog(
                                        game, flight
                                    )
                                elif args.action == "liveries":
                                    result = headless_liveries.flight_livery_options(
                                        flight, args.dcs_install, args.dcs_saved_games
                                    )
                                else:
                                    result = headless_payload.loadout_info(flight)
                        else:
                            result = {
                                "turn": game.turn,
                                args.command: queries[args.command](game, args.side),
                            }
    except Timeout:
        logging.error("Another command is already updating this campaign workspace.")
        return 1
    except (OSError, RuntimeError, ValueError, YAMLError) as error:
        logging.error("%s", error)
        return 1
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
