# DCS Retribution headless generation

Run the commands from the repository root with the project's Python 3.11 environment and dependencies from `requirements.txt`. The CLI uses the pydcs revision pinned there. It runs without starting Qt, a web server, or DCS. It uses bundled payloads and livery names from campaign data, factions, and aircraft definitions.

List the bundled campaigns and factions before choosing a campaign from a user request:

```powershell
python -m game.cli catalog
```

Use the `path` from `campaigns`, prefer entries marked `compatible`, and use exact names from `factions` for overrides. To generate a campaign and its first mission in one command:

```powershell
python -m game.cli generate --campaign resources/campaigns/WRL_Kutaisi2Vaziani.yaml --blue-player-slots 1 --work-dir build/headless-demo-001
```

Pass `--blue`, `--red`, or `--date YYYY-MM-DD` to override the campaign's recommendations. With no recommended date the CLI uses today's date. Give each run a new or empty work directory. The CLI publishes both `output/campaign.retribution` and `output/first-turn.miz` after generation succeeds.

Use `factions show --name "FACTION NAME"` to see a bundled faction's editable fields and exact unit variant IDs. Use `factions export --name "FACTION NAME" --file my-faction.json` and edit the file, or pass `--overrides changes.json` to replace selected top-level fields when exporting. For example, `{"name":"My faction","doctrine":"coldwar","awacs":[]}` renames the preset, sets its doctrine, and clears its AWACS list. Use `--from-file FILE` in place of `--name` to inspect or export an existing preset. Use `generate --blue-faction-file FILE` or `--red-faction-file FILE` to load a custom preset, including JSON from the new-campaign wizard's **Save as new faction** action. Keep faction presets outside the new campaign work directory.

Use `factions campaign-show --work-dir DIR --side blue|red` to read the faction in a workspace and list doctrine names. Use `factions campaign-edit --work-dir DIR --side blue --doctrine coldwar --jtac` to change doctrine and enable JTAC. Use `--no-jtac` to disable it. Doctrine applies to future planning and mission generation. The mission generator uses the blue faction's JTAC setting. Pass `--invalidate-export` to edit an exported turn, then run `export-mission` again.

Use `factions campaign-equipment --work-dir DIR --side blue|red --category CATEGORY` to see the equipment the GUI offers for that faction. Pass an exact `variant_id` to `factions campaign-edit --work-dir DIR --side blue --add-equipment CATEGORY VARIANT`. Repeat `--add-equipment` for multiple additions. Use `aircraft`, `awacs`, `tankers`, `frontline_units`, `artillery_units`, `logistics_units`, `infantry_units`, `air_defense_units`, `missiles` or `naval_units` as the category. This updates the equipment available for procurement, ground-object replacements and squadron setup. Use the corresponding commands to acquire or deploy it.

Use `generate --config FILE.json` to supply optional `settings`, `generator`, and `mods` sections before the first turn is initialized. The generator accepts `start_time`, `player_budget`, `enemy_budget`, `inverted`, `advanced_iads`, `squadrons_start_full`, `no_carrier`, `no_lha`, `no_player_navy`, and `no_enemy_navy`. Set mod switches by their `ModSettings` field names. Put supported Lua plugin settings in the `plugins` object inside `settings`.

Use `generate --settings-preset FILE.zip` to supply GUI settings defaults. Campaign defaults and then explicit `--config` settings take precedence. For an existing workspace, use `settings export-preset --work-dir DIR --file FILE.zip` or `settings import-preset --work-dir DIR --file FILE.zip` to exchange presets with the GUI.

Use `generate --layouts-dir DIR` to include custom ground-object layout templates in a new campaign. Use `layouts import --work-dir WORKSPACE --directory DIR` to replace the current campaign's custom layout set, or pass `--reset` in place of `--directory` to clear it. The directory uses the GUI format of YAML mappings and their DCS `.miz` templates. A mapping can reference a mission file relative to the YAML or the layout directory. Use `layouts list --work-dir WORKSPACE` to see the saved custom layouts and which sides can use them. A custom layout with a bundled layout's name takes precedence in that campaign. The campaign saves the parsed templates for subsequent turns and for GUI handoff. Importing templates into an existing turn updates replacement options for future purchases. Pass `--invalidate-export` if the current turn already has an export.

Use `force-groups list --work-dir DIR --side blue|red` to see a faction's preset groups and bundled options. Use `force-groups add --work-dir DIR --side blue --file GROUP.yaml` to assign a custom preset in the same format as `resources/groups/`. Use `--name NAME` in place of `--file` to assign a bundled preset. Use `force-groups remove --work-dir DIR --side blue --name NAME` to remove an assignment. An imported preset with an existing name replaces that assignment. A group can reference a layout already imported into the workspace, including layouts marked non-generic. Use `--blue-force-group GROUP.yaml` or `--red-force-group GROUP.yaml` on `generate` to assign groups before the first mission is planned. These flags can be repeated. Pass `--invalidate-export` when editing an exported turn. The campaign save carries both group assignments and their layouts. A faction preset JSON stores group names. When inspecting or exporting that preset in the CLI, pass `--force-group GROUP.yaml` for its custom groups and `--layouts-dir DIR` for any custom layouts they use.

Use `air-wing export-preset --work-dir DIR --side blue|red --file FILE.yaml` to save a coalition's squadron composition in the GUI format. Pass `--blue-air-wing FILE.yaml` and/or `--red-air-wing FILE.yaml` to `generate` to replace the initial composition before the first turn is planned. Use `air-wing import-preset` with the same workspace, side and file arguments to replace a side's composition in an existing campaign. A campaign past turn zero requires its `enable_air_wing_adjustments` setting. These presets store squadron composition and task assignments. Store operational inventory, rosters, and transfers in the campaign save.

Use `--blue-player-slots COUNT` to require at least that many blue player seats. The CLI fills seats in existing flyable flights first. If more seats are needed, it creates local flights at operational blue bases and adds the aircraft needed to fill them. Requests beyond the available capacity fail before publishing the files. The default of zero requires no player seats.

The CLI writes one JSON object to stdout on success and diagnostics to stderr. Check the exit code first. For `generate`, report the paths in `save` and `mission` and surface `warnings`, including when `blue_client_slots` is zero. A mission can be exported with zero player seats. The save captures the initialized campaign before the mission simulation starts.

## Inspecting the current turn

Use `finances --work-dir DIR --side blue|red` for the current balance and the income contributed by bases and buildings. Use `stats --work-dir DIR` for the aircraft and vehicle counts recorded for the GUI charts. Use `messages --work-dir DIR` to inspect the latest campaign information entries first, with optional `--limit N`.
Use `finances --work-dir DIR --cheat-budget 100` or `--cheat-budget -25` for the same blue budget adjustments as the GUI's Money Cheat buttons. Pass `--invalidate-export` if a mission has already been exported for the current draft.

Use `notes show --work-dir DIR` to read the campaign's pilot kneeboard notes. Use `notes set --work-dir DIR --file NOTES.txt` with a UTF-8 text file, or `--text TEXT`. Use `notes clear --work-dir DIR` to remove them. Export again to include the updated notes in player kneeboards.

```powershell
python -m game.cli status --work-dir build/headless-demo-001
python -m game.cli bases list --side blue --work-dir build/headless-demo-001
python -m game.cli squadrons list --side blue --work-dir build/headless-demo-001
python -m game.cli packages list --side blue --work-dir build/headless-demo-001
python -m game.cli settings show --work-dir build/headless-demo-001
```

Use the base, squadron, and flight IDs from the JSON when referring to those objects. Package indexes refer to the listed coalition's current order. The queries load the current campaign save and leave its contents intact.

Use `map show --work-dir DIR` for the same map data the GUI reads. For a movable blue base or map object, use `map in-range` or `map move` with `--base ID` or `--object ID` and either `--lat LAT --lng LNG` from the map or `--x X --y Y` in DCS map coordinates. `map cancel-travel` clears the queued destination for the same ID. Moves enforce the same ownership, movement range, and land constraints as the GUI.

Use `map show --simulation --work-dir DIR` to read the paused simulation's clock, aircraft positions, flight plans, and active combat map overlays.

Use `ground-objects show --work-dir DIR --object ID` for unit IDs, condition, and repair cost. Use `ground-objects configure` with `--heading DEGREES` or `--face-conflict` and optionally `--hidden` or `--no-hidden` for MFD visibility. Use `ground-objects repair --unit UNIT_ID` to repair a damaged blue unit, or `ground-objects disband` to sell a purchasable group. These commands take the same workspace and object ID as `show`.

Use `ground-objects options --work-dir DIR --object ID` to find replacement groups and layouts. Use `ground-objects quote` with `--group NAME --layout NAME` to check slot choices and the net price. Add `--selection FILE.json` to override the defaults, for example `[{"slot":1,"count":2}]`. Rows can also name a `unit` from the quote. A count of zero disables an optional slot. Use `ground-objects replace` with the same arguments to buy the quoted layout.

Use `import-save --work-dir DIR --save FILE` to start an empty workspace from an existing local `.retribution` or `.liberation` save. Import only saves you trust. Use `export-save --work-dir DIR --save FILE.retribution` to write a copy of the current turn to a new file. Use `export-mission` after import to create a matching mission ID and snapshot for that turn.

Use `python -m game.cli gui --work-dir DIR` to open a copy of the current draft in Retribution. The command requires the desktop dependencies and the built map at `client/build/index.html`. It reports the GUI copy in `save` and its startup log in `log`. Close any existing Retribution window before starting a new session. To enable the GUI's temporary Lua replacement, exit DCS, add `--dcs-install DCS_PATH`, then start DCS after the GUI opens. Close the GUI normally to restore the backed-up script.

To edit a CLI campaign in the GUI, use `gui` or open a copy from `export-save`. Save your edits without advancing the turn. Then run:

```powershell
python -m game.cli import-gui-save --work-dir DIR --save EDITED.retribution --invalidate-export
python -m game.cli export-mission --work-dir DIR
```

The import takes the same campaign and turn and uses the GUI save as a new draft. Return the GUI copy before making other changes in the CLI. The workspace keeps its turn history and mission files. Once imported, results from the retired export cannot settle the turn. Use the new mission and its results to continue.

Use `settings apply --work-dir DIR --file changes.json` to edit campaign options. For example, `{"automate_front_line_reinforcements": true, "default_start_type_client": "Warm"}` uses a GUI option key and a start-type choice. Edits create a new draft within the current turn. Once a mission has been exported, pass `--invalidate-export` to retire its mission ID and start a new draft, then run `export-mission` again. Retired exports and their snapshots stay on disk.

Use `procure list --work-dir DIR --base BASE_ID` to get the available blue orders, prices and quantities. Use `procure buy` or `procure sell` with `--work-dir DIR --count N`, plus `--base BASE_ID --unit UNIT` for ground units or `--squadron SQUADRON_ID` for aircraft. Ground sales cancel pending orders, matching the GUI. Use `--invalidate-export` when making changes to a turn that already has an exported mission.

Use `transfers create --work-dir DIR --origin BASE_ID --destination BASE_ID --units-file units.json` to move ground units. The file maps unit IDs from `procure list` to positive quantities. Add `--airlift` to request air transport. Use `transfers list --work-dir DIR` to see pending transfers and `transfers cancel --work-dir DIR --index N` to cancel the listed order. Refresh the list before using an index after any edit.

Use `squadrons relocate --work-dir DIR --squadron SQUADRON_ID --destination BASE_ID` to plan a relocation or `squadrons cancel-relocation --work-dir DIR --squadron SQUADRON_ID` to cancel it. Pass `--side red` for a red squadron and choose a destination owned by its side.
Enable `enable_transfer_cheat` with `settings apply` and pass `squadrons relocate --instant` with the same arguments to make the move immediately. This updates affected flight plans and preserves custom waypoints, including retargeting their landing point.

Use `bases list --side blue --work-dir DIR` to inspect runway status and remaining repair turns. Use `bases repair-runway --work-dir DIR --base BASE_ID` to order a repair for a damaged blue runway.

Use `frontlines list --work-dir DIR` to inspect the stances of blue bases toward connected red bases. Use `frontlines set-stance --work-dir DIR --base BASE_ID --opponent OPPONENT_ID --stance STANCE` to change a stance using the IDs and names returned by the list.

The GUI's campaign cheats are also available through the CLI. Enable the corresponding settings with `settings apply` first. With `enable_base_capture_cheat`, use `bases cheat-capture --work-dir DIR --base BASE_ID` to change a base's owner or toggle sinking and resurrecting a fleet. With `enable_runway_state_cheat`, use `bases cheat-runway --work-dir DIR --base BASE_ID` to toggle runway damage or perform an immediate repair. With `enable_frontline_cheats`, use `frontlines cheat-move --work-dir DIR --base BASE_ID --opponent OPPONENT_ID --direction advance` or `retreat` on an active front line. Capture and frontline movement replan the turn. Use `--invalidate-export` for changes to an already exported turn.

Use `squadrons show --work-dir DIR --squadron SQUADRON_ID` to inspect a squadron's settings and supported task names. Use `squadrons configure` with the same workspace and squadron to set `--name`, `--nickname` or `--clear-nickname`, `--max-size`, `--primary-task`, `--auto-tasks`, or `--livery`. Pass `--side red` for red squadrons. Pass `--auto-tasks` without values to disable all automatic assignments. Use `--livery auto` for automatic livery selection, or `--livery-set` to enable the squadron's configured rotation.

Use `squadrons liveries --work-dir DIR --squadron SQUADRON_ID` to see the saved selection, aircraft default, faction overrides and squadron rotation. Supply `--dcs-install DCS_PATH` and/or `--dcs-saved-games PROFILE_PATH` to also list installed livery IDs and display names filtered by the GUI's country rules. The scan reads only the supplied directories without starting DCS. Use an ID from `installed_liveries` with `squadrons configure --livery`.
Use `payload liveries --work-dir DIR --flight FLIGHT_ID` with the same directory flags to see the choices and assignments for an existing blue flight. Use an ID from the results with `payload set --livery`.

Use `squadrons catalog --work-dir DIR --side blue|red` for aircraft IDs, compatible bases, tasks and preset availability. Use `squadrons add --work-dir DIR --aircraft AIRCRAFT_ID --base BASE_ID --primary-task TASK` with optional `--preset NAME` and `--size N`. Use `squadrons replace --work-dir DIR --squadron SQUADRON_ID --preset NAME` to apply a same-aircraft preset while retaining the roster and aircraft. Use `squadrons remove --work-dir DIR --squadron SQUADRON_ID` to retire the aircraft, cancel affected flights and refund undelivered purchases. Use `--side red` for red-side changes or inspection. A campaign past turn zero requires its `enable_air_wing_adjustments` setting for these composition edits.

Use `squadrons pilots --work-dir DIR --squadron SQUADRON_ID` to get pilot roster indexes and availability. Use `squadrons pilot-update` with the same squadron and `--pilot INDEX` to change `--name`, `--role ai|player`, or `--status active|leave`. Pass `--side red` for red rosters. Use `flights assign-pilot --work-dir DIR --flight FLIGHT_ID --slot N --pilot INDEX` to assign a pilot from that flight's squadron. Flight seats are numbered from 1. Use `--unassign` in place of `--pilot` to clear the seat.

Run `plan validate --work-dir DIR` before exporting. Inspect `can_export`, `blue_client_slots`, and `packages_starting_before_mission` in the output. Blue flights missing pilots prevent a new export. Use `plan reschedule --work-dir DIR` to move early blue packages to the earliest feasible time. If a mission has already been exported, the usual `--invalidate-export` option is required for rescheduling.

Use `plan targets --work-dir DIR` to list mission objectives and their supported DCS task names. Use `packages create --work-dir DIR --target TARGET_ID` to create a package, then use `packages update` or `packages cancel` with its current `--index N`. An explicit `--tot` uses an ISO date and time in the same convention as the campaign start time. Omit it at creation to schedule the package as soon as possible.

Use `packages auto-create --work-dir DIR --target TARGET_ID --file FLIGHTS.json` to allocate flights and schedule an automatic package. Provide a JSON array such as `[{"task":"Strike","count":2},{"task":"Escort","count":2}]`. The first row specifies the primary flight. Include an `aircraft` variant ID for a row to require that aircraft, or omit it to let the planner choose. Inspect `automatic_package_tasks` and `automatic_package_support` in `plan targets` and use `--side red` on both commands for red packages.

Add a flight with `flights add --work-dir DIR --package N --squadron SQUADRON_ID --task TASK --count N`. Available options include `--player-slots N`, `--start-type`, `--divert` and `--name`. Use `flights update --work-dir DIR --flight FLIGHT_ID` with one or more of `--count`, `--player-slots`, and `--start-type`, or `flights remove` with the flight ID. Refresh `packages list` when using package indexes after an edit.

Use `flights show --work-dir DIR --flight FLIGHT_ID` to read its current name, divert, and timing. Use `flights update` with `--name NAME`, `--divert BASE_ID` or `--clear-divert`, and `--tot-offset-seconds N` to edit those values. A negative offset schedules the flight ahead of its package TOT. An offset must be within 59 minutes of the package TOT.

Use `packages clone --work-dir DIR --index N` to copy a blue package, or `flights clone --work-dir DIR --flight FLIGHT_ID` to add a copy to the same package. Each copy takes available aircraft and pilots from its squadron and gets its own edited flight plan.

Use `flights squadron-options --work-dir DIR --flight FLIGHT_ID` to find alternate squadrons. Use `flights reassign --work-dir DIR --flight FLIGHT_ID --squadron SQUADRON_ID` to return the original aircraft and pilots and plan the flight from the new squadron's base. The replacement keeps its package, name, timing offset and player slots, with a new flight ID and route.

Use `waypoints list --work-dir DIR --flight FLIGHT_ID` for zero-based waypoint indexes and DCS map coordinates. Use `waypoints move` with `--index N --x X --y Y`, `rename` with `--index N --name NAME`, or `altitude` with `--feet FT` and an optional `--index N`. `insert-nav --index N` inserts after that waypoint, `delete --index N` removes it, and `append-rtb` appends a landing point and converts the route to a custom plan. Pass `--custom` to delete a waypoint when doing so requires a custom plan. Use `--invalidate-export` when editing an already exported turn.

Use `waypoints presets --work-dir DIR` to list the GUI's predefined front-line, unit and airbase waypoints. Use `waypoints append-preset --work-dir DIR --flight FLIGHT_ID --preset ID` to append one. Add `--include-location` to append the other units at the selected ground object.

Use `waypoints replan --work-dir DIR --flight FLIGHT_ID --task TASK` to rebuild a flight's route for a task from `replan_tasks` in `waypoints list`. This replaces manual route edits and refreshes default payloads for the selected task. Custom payloads and assigned pilots are retained.

Use `comms show --work-dir DIR --flight FLIGHT_ID` or `--package INDEX` to inspect the radio ranges and assignments. Use `comms set` with `--frequency "251 MHz"` and optionally `--modulation AM|FM` to set the radio. For a flight, use `--callsign NAME --callsign-number N` or, on a compatible refueling flight, `--tacan 41Y --tacan-name ABC`. Use `auto` as the frequency, callsign, or TACAN value to clear its manual override. Check the returned `warnings` for duplicate assignments or guard frequencies.

Use `comms show/set --work-dir DIR --base BASE_ID` for friendly bases with configurable radios. For naval bases, use `--frequency` for ATC, `--link4 "336 MHz"` for Link 4, `--tacan 41X --tacan-name ABC` for TACAN, and `--icls 17 --icls-name ABC` for ICLS. Use `auto` as a channel or frequency value to restore automatic assignment.

Use `payload show --work-dir DIR --flight FLIGHT_ID` to inspect fuel and each aircraft's preset, stores, and livery. `payload options` lists game presets and compatible store IDs for each pylon. With `payload set`, use `--preset NAME|default|empty`, `--pylons-file FILE.json`, or `--livery NAME|auto` and optionally `--slot N` for one aircraft. The pylon file maps a station number to a listed store ID or `null` to remove the store. `--livery-set` and `--no-livery-set` control use of the squadron set. Specify fuel for the entire flight with `--fuel-kg N`.

With `payload set`, use `--same-loadout` and `--same-livery` to copy the lead aircraft's loadout or livery settings across the flight. Use `--no-same-loadout` and `--no-same-livery` to enable independent edits while retaining current values. The sharing switches can be set on their own. Apply changes to shared equipment flight-wide. Using `--slot N` to edit a loadout or livery on one aircraft switches that setting to independent.

`payload properties` lists a flight seat's aircraft properties. Add `--file FILE.json` to apply a map of property IDs to values, using `null` to clear an override. `payload pylon-settings --pylon N` lists options for the currently selected store on that station. Add `--file FILE.json` to edit settings, or use `--reset` to restore the store defaults. Both commands use `--flight FLIGHT_ID --work-dir DIR` and default to `--slot 1`.

## Settling results and exporting the next turn

Use `export-pretense --work-dir DIR` to generate a standalone Pretense mission from the current campaign revision. Each export keeps its `.miz`, metadata and `UnitMap` together and uses a unique `runtime_save` name for Pretense. Use `apply-results` with the regular turn missions from `generate` or `export-mission`.

Keep using the same `--work-dir`. Run the exported `.miz` in DCS and take the result JSON written when that mission ends. It must contain `mission_ended: true` and the `mission_id` that the CLI embedded in the `.miz`. Use a workspace created with the current `generate` command so the first mission has its matching snapshot and ID.

```powershell
python -m game.cli apply-results --work-dir build/headless-demo-001 --results path/to/state.json
python -m game.cli export-mission --work-dir build/headless-demo-001
```

Report the new `save` and `turn` from `apply-results`, then the `mission`, `mission_id`, and `blue_client_slots` from `export-mission`. The output keeps each mission's `mission.json` and `mission-state.pkl`, which contains the campaign and the exact `UnitMap` for that export. Keep snapshots with their workspace and use only snapshots generated locally by this CLI.

`export-mission` returns the existing export if the current turn already has one. `apply-results` writes the next save and its settlement receipt together under `turns/<turn>/`. A mission ID can be settled once per workspace. An unfinished result or a result for a different mission leaves the current turn in place.

Use `export-mission --work-dir DIR --simulate-seconds N` to run the mission simulation for up to N simulated seconds before writing the `.miz`. It observes the campaign's configured stop condition and combat resolution. Enable fast forward in campaign settings first. The export reports the simulated time and whether it reached the stop condition. Use `--invalidate-export` to create a replacement export with a new mission ID and keep the previous files available for inspection.

Use `simulation start --work-dir DIR` to initialize a paused simulation. Use `simulation step --work-dir DIR --seconds N` to advance it and pause again, and `simulation status --work-dir DIR` to inspect the saved clock and flight states. Use `--continue-past-stop` on a step to continue through a configured stop. `export-mission` uses the current paused state when it exists. Use `simulation reset` to return to the turn's original state. A campaign edit starts a new revision from the turn save. Use `--invalidate-export` when changing or resetting a simulation after exporting it.

Use `simulation cancel-flight --work-dir DIR --flight FLIGHT_ID` or `simulation cancel-package --work-dir DIR --index N --side blue|red` with IDs or indexes from `simulation status`. Aircraft on the ground are released with their pilots. Airborne flights get a return-to-base route from their current position. The response reports the flights affected by each action.

Use `skip-turn --work-dir DIR --expect-turn N` to advance without playing a mission. Supplying the current turn guards against accidentally skipping again on a retry. If the turn has an active export, use `--invalidate-export` to retire its mission ID before skipping.

Use `doctor --work-dir DIR --dcs-install DCS_PATH --results path/to/state.json` to inspect the active mission ID, the DCS script configuration, and the available result. Supply whichever inputs are relevant. The DCS configuration check is read-only and cannot confirm which script a running simulator has loaded. A result marked `ready` belongs to the active export and has `mission_ended: true`.

Use `preview-results --work-dir DIR --results path/to/state.json` to inspect the same blue and red loss counts as the GUI debriefing before committing. `apply-results` includes those counts in the settlement receipt. With explicit authorization to settle an interrupted mission, pass `--force-end`; it still requires the active mission ID and records the forced settlement.
