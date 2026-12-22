import subprocess
import sys
from pathlib import Path

import pytest

from scripts.release_metadata import prepare_notes

CHANGELOG = """# Changelog

## [Unreleased]
Unreleased changes

## [1.2.3] - 2026-12-22
### Fixed
- Stable fix

## [1.2.3-rc.1] - 2026-12-21
- Release candidate

## Notes
Not release notes
"""


@pytest.mark.parametrize("tag", ["v1.2.3", "v1.2.3-alpha.0", "v1.2.3-beta.2", "v1.2.3-rc.1"])
def test_supported_tags(tag):
    prerelease, notes = prepare_notes(tag, tag[1:], CHANGELOG)
    assert prerelease == ("-" in tag)
    assert "Unreleased changes" not in notes
    assert "Not release notes" not in notes


@pytest.mark.parametrize(
    "tag",
    ["1.2.3", "v01.2.3", "v1.2.3-rc", "v1.2.3-rc.01", "v1.2.3-preview.1", "v1.2.3+build", "v65536.2.3"],
)
def test_invalid_tags_are_rejected(tag):
    with pytest.raises(ValueError):
        prepare_notes(tag, "1.2.3", CHANGELOG)


def test_pre_release_without_entry_does_not_use_unreleased():
    prerelease, notes = prepare_notes("v1.2.3-beta.1", "1.2.3-beta.1", CHANGELOG)
    assert prerelease
    assert "No version-specific changelog entry" in notes
    assert "Unreleased changes" not in notes


@pytest.mark.parametrize(
    "app_version,changelog",
    [
        ("1.2.4", CHANGELOG),
        ("1.2.3", "## [Unreleased]\nNew stuff"),
        ("1.2.3", "## [1.2.3]\n### Fixed\n## Notes\nOther"),
        ("1.2.3", "## [1.2.3]\nFirst\n## [1.2.3]\nSecond"),
    ],
)
def test_bad_version_or_changelog_is_rejected(app_version, changelog):
    with pytest.raises(ValueError):
        prepare_notes("v1.2.3", app_version, changelog)


def test_notes_stop_at_next_level_two_heading():
    assert prepare_notes("v1.2.3-rc.1", "1.2.3-rc.1", CHANGELOG)[1] == "- Release candidate\n"


def test_pre_release_requires_full_version_match():
    with pytest.raises(ValueError, match="does not match tag"):
        prepare_notes("v1.2.3-rc.1", "1.2.3", CHANGELOG)


@pytest.mark.parametrize(("tag", "exit_code"), [("v1.2.3", 0), ("v1.2.4", 1)])
def test_command_writes_notes_only_for_valid_metadata(tmp_path, tag, exit_code):
    changelog = tmp_path / "CHANGELOG.md"
    version = tmp_path / "version.py"
    notes = tmp_path / "notes.md"
    changelog.write_text(CHANGELOG, encoding="utf-8")
    version.write_text('__version__ = "1.2.3"\n', encoding="utf-8")
    result = subprocess.run(
        [
            sys.executable,
            str(Path(__file__).resolve().parents[1] / "scripts" / "release_metadata.py"),
            "--tag",
            tag,
            "--changelog",
            str(changelog),
            "--version-file",
            str(version),
            "--notes",
            str(notes),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == exit_code
    if exit_code == 0:
        assert result.stdout.strip() == "false"
        assert notes.read_text(encoding="utf-8") == "### Fixed\n- Stable fix\n"
    else:
        assert "does not match tag" in result.stderr
        assert not notes.exists()
