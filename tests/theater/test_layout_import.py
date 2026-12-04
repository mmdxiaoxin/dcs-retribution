import shutil
from pathlib import Path

import pytest

from game.armedforces.forcegroup import ForceGroup
from game.layout import LayoutLoader


def test_layout_directory_resolves_nested_mapping_against_root(tmp_path):
    sample = Path("resources/layouts/anti_air")
    mapping_dir = tmp_path / "mappings"
    mapping_dir.mkdir()
    mapping = mapping_dir / "custom.yml"
    mapping.write_text(
        (sample / "AAA_Site.yaml").read_text(encoding="utf-8")
        + "\nlayout_file: custom.miz\n",
        encoding="utf-8",
    )
    mission = tmp_path / "custom.miz"
    shutil.copyfile(sample / "AAA_Site.miz", mission)

    layouts = LayoutLoader.read_directory(tmp_path)

    assert list(layouts) == ["AAA Site"]
    assert all(group.layout_units for group in layouts["AAA Site"].all_unit_groups)
    mission.unlink()
    with pytest.raises(ValueError, match="Layout mission file not found"):
        LayoutLoader.read_directory(tmp_path)


def test_force_group_prefers_campaign_layout(tmp_path):
    sample = Path("resources/layouts/anti_air")
    shutil.copyfile(sample / "AAA_Site.yaml", tmp_path / "AAA_Site.yaml")
    shutil.copyfile(sample / "AAA_Site.miz", tmp_path / "AAA_Site.miz")
    layouts = LayoutLoader.read_directory(tmp_path)
    definition = tmp_path / "group.yaml"
    definition.write_text(
        "name: Test battery\ntasks: [AAA]\n"
        "units: [M163 Vulcan Air Defense System]\nlayouts: [AAA Site]\n",
        encoding="utf-8",
    )
    group = ForceGroup.load_file(definition, layouts)
    assert group.layouts[0] is layouts["AAA Site"]

    definition.write_text(
        definition.read_text(encoding="utf-8").replace(
            "units: [", "units: [Unrecognized unit, "
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="Unknown unit 'Unrecognized unit'"):
        ForceGroup.load_file(definition, layouts)
