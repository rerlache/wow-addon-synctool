"""Validate release versions and prepare version-specific notes."""

import argparse
import re
import runpy
from pathlib import Path

TAG = re.compile(
    r"v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)"
    r"(?:-(alpha|beta|rc)\.(0|[1-9][0-9]*))?"
)
SECTION = re.compile(r"^##[ \t]+(.*?)[ \t]*$", re.MULTILINE)


def prepare_notes(tag: str, app_version: str, changelog: str) -> tuple[bool, str]:
    match = TAG.fullmatch(tag)
    if not match:
        raise ValueError(f"Unsupported release tag: {tag}")
    parts = match.group(1, 2, 3)
    if any(int(part) > 65535 for part in parts):
        raise ValueError("Windows version components must not exceed 65535")
    core_version = ".".join(parts)
    if app_version != core_version:
        raise ValueError(f"Application version {app_version} does not match tag {tag}")

    version = tag[1:]
    sections = list(SECTION.finditer(changelog))
    matching = [
        (index, section)
        for index, section in enumerate(sections)
        if re.fullmatch(rf"\[{re.escape(version)}\](?:[ \t]+.*)?", section.group(1))
    ]
    if len(matching) > 1:
        raise ValueError(f"Duplicate changelog entries for {version}")
    prerelease = match.group(4) is not None
    if not matching:
        if not prerelease:
            raise ValueError(f"Missing changelog entry for {version}")
        return True, f"Pre-release {tag}. No version-specific changelog entry is available.\n"

    index, section = matching[0]
    end = sections[index + 1].start() if index + 1 < len(sections) else len(changelog)
    notes = changelog[section.end():end].strip()
    if not notes or not any(
        line.strip() and not line.lstrip().startswith("#") for line in notes.splitlines()
    ):
        raise ValueError(f"Empty changelog entry for {version}")
    return prerelease, notes + "\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tag", required=True)
    parser.add_argument("--changelog", type=Path, default=Path("CHANGELOG.md"))
    parser.add_argument("--version-file", type=Path, default=Path("src/rh_wow_forever_sync/version.py"))
    parser.add_argument("--notes", type=Path, required=True)
    args = parser.parse_args()
    try:
        app_version = runpy.run_path(str(args.version_file))["__version__"]
        prerelease, notes = prepare_notes(args.tag, app_version, args.changelog.read_text(encoding="utf-8"))
        args.notes.write_text(notes, encoding="utf-8")
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"Release metadata error: {error}\n")
    print(str(prerelease).lower())


if __name__ == "__main__":
    main()
