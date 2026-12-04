from datetime import datetime
from pathlib import Path

from dcs.liveries.liverycache import LiveryCache
from dcs.payloads import PayloadDirectories

from game import Game
from game.factions import FACTIONS
from game.settings import Settings
from game.theater.start_generator import GameGenerator, GeneratorSettings, ModSettings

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
    blue: str,
    red: str,
    settings: Settings,
    start_date: datetime,
    *,
    player_budget: int = DEFAULT_BUDGET,
    enemy_budget: int = DEFAULT_BUDGET,
    inverted: bool = False,
    advanced_iads: bool = False,
    squadrons_start_full: bool = False,
) -> Game:
    blue_faction = FACTIONS[blue]
    red_faction = FACTIONS[red]
    theater = campaign.load_theater(advanced_iads)
    generator = GameGenerator(
        blue_faction,
        red_faction,
        theater,
        campaign.load_air_wing_config(theater),
        settings,
        GeneratorSettings(
            start_date=start_date,
            start_time=campaign.recommended_start_time,
            player_budget=player_budget,
            enemy_budget=enemy_budget,
            inverted=inverted,
            advanced_iads=theater.iads_network.advanced_iads,
            no_carrier=False,
            no_lha=False,
            no_player_navy=False,
            no_enemy_navy=False,
            tgo_config=campaign.load_ground_forces_config(),
            carrier_config=campaign.load_carrier_config(),
            squadrons_start_full=squadrons_start_full,
        ),
        ModSettings(),
        campaign_name=campaign.name,
    )
    game = generator.generate()
    game.begin_turn_0(squadrons_start_full=squadrons_start_full)
    return game
