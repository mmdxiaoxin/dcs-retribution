import shutil
from pathlib import Path

import pytest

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
