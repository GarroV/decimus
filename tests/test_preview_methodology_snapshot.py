"""A release snapshot must carry criteria and every present optional methodology file."""

import pytest
from conftest import TEST_DATA

from src.domain.config import DATA_FILES, REQUIRED_DATA_FILES
from tools.preview_methodology_snapshot import snapshot


def test_preview_snapshot_is_complete_and_does_not_copy_unrelated_files(tmp_path):
    target = tmp_path / "current"
    hashes = snapshot(TEST_DATA, target)
    assert set(REQUIRED_DATA_FILES) <= hashes.keys()
    assert set(hashes) == {name for name in DATA_FILES if (TEST_DATA / name).is_file()}
    for name in hashes:
        assert (target / name).read_bytes() == (TEST_DATA / name).read_bytes()
    assert (target / "criteria.md").is_file()


def test_missing_criteria_refuses_publication(tmp_path):
    source = tmp_path / "incomplete"
    source.mkdir()
    for name in REQUIRED_DATA_FILES:
        if name != "criteria.md":
            (source / name).write_bytes((TEST_DATA / name).read_bytes())
    target = tmp_path / "current"
    with pytest.raises(ValueError, match=r"criteria\.md"):
        snapshot(source, target)
    assert not target.exists()
