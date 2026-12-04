from datetime import datetime, time
from pathlib import Path

from dcs.liveries.liverycache import LiveryCache
from dcs.payloads import PayloadDirectories

from game import Game
from game.factions import FACTIONS, Faction
from game.layout import TgoLayout
from game.settings import Settings
from game.theater.start_generator import GameGenerator, GeneratorSettings, ModSettings

from .airwing_preset import import_air_wing_preset
from .campaign import Campaign, DEFAULT_BUDGET


def inject_custom_payloads(user_path: Path, *, bundled_only: bool = False) -> None:
    payloads = Path(__file__).resolve().parents[2] / "resources/customized_payloads"
    if not payloads.is_dir():
        raise RuntimeError(f"Could not find customized payloads at {payloads}")

    PayloadDirectories.set_fallback(payloads)
    user_payloads = user_path / "MissionEditor" / "UnitPayloads"
    PayloadDirectories.set_preferred(user_payloads)
    if bundled_only:
        # pydcs otherwise probes the DCS and Steam installations even with a
        # preferred directory. Prime its path caches for the isolated CLI process.
        PayloadDirectories._user = user_payloads
        PayloadDirectories._dcs = []
        PayloadDirectories._mod = []
        LiveryCache._cache = {}


def create_campaign_game(
    campaign: Campaign,
    blue: str | Faction,
    red: str | Faction,
    settings: Settings,
    start_date: datetime,
    *,
    player_budget: int = DEFAULT_BUDGET,
    enemy_budget: int = DEFAULT_BUDGET,
    inverted: bool = False,
    advanced_iads: bool = False,
    squadrons_start_full: bool = False,
    start_time: time | None = None,
    no_carrier: bool = False,
    no_lha: bool = False,
    no_player_navy: bool = False,
    no_enemy_navy: bool = False,
    mods: ModSettings | None = None,
    blue_air_wing: Path | None = None,
    red_air_wing: Path | None = None,
    custom_ground_layouts: dict[str, TgoLayout] | None = None,
) -> Game:
    blue_faction = FACTIONS[blue] if isinstance(blue, str) else blue
    red_faction = FACTIONS[red] if isinstance(red, str) else red
    theater = campaign.load_theater(advanced_iads)
    generator = GameGenerator(
        blue_faction,
        red_faction,
        theater,
        campaign.load_air_wing_config(theater),
        settings,
        GeneratorSettings(
            start_date=start_date,
            start_time=start_time if start_time is not None else campaign.recommended_start_time,
            player_budget=player_budget,
            enemy_budget=enemy_budget,
            inverted=inverted,
            advanced_iads=theater.iads_network.advanced_iads,
            no_carrier=no_carrier,
            no_lha=no_lha,
            no_player_navy=no_player_navy,
            no_enemy_navy=no_enemy_navy,
            tgo_config=campaign.load_ground_forces_config(),
            carrier_config=campaign.load_carrier_config(),
            squadrons_start_full=squadrons_start_full,
        ),
        mods if mods is not None else ModSettings(),
        campaign_name=campaign.name,
        custom_ground_layouts=custom_ground_layouts,
    )
    game = generator.generate()
    if blue_air_wing is not None:
        import_air_wing_preset(blue_air_wing, game.blue)
    if red_air_wing is not None:
        import_air_wing_preset(red_air_wing, game.red)
    game.begin_turn_0(squadrons_start_full=squadrons_start_full)
    return game
