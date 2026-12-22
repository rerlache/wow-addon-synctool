"""GitHub release selection and integrity-checked downloads."""

import base64
import hashlib
import json
import os
import re
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, urlopen

import requests

from .api.http import system_trust_session

REPOSITORY = "rerlache/wow-addon-synctool"
API = f"https://api.github.com/repos/{REPOSITORY}/releases"
TAG = re.compile(
    r"v(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
    r"(?:-(alpha|beta|rc)\.(0|[1-9]\d*))?"
)
DOWNLOAD_HOSTS = {"github.com", "objects.githubusercontent.com", "release-assets.githubusercontent.com"}
MAX_EXECUTABLE = 200 * 1024 * 1024
MAX_CHECKSUMS = 1024 * 1024
MAX_RELEASES = 16 * 1024 * 1024


class UpdateError(ValueError):
    pass


def version_key(version: str) -> tuple[int, int, int, int, int]:
    match = TAG.fullmatch(version if version.startswith("v") else "v" + version)
    if not match:
        raise UpdateError(f"Invalid version: {version}")
    major, minor, patch = (int(value) for value in match.group(1, 2, 3))
    stage = {None: 3, "alpha": 0, "beta": 1, "rc": 2}[match.group(4)]
    return major, minor, patch, stage, int(match.group(5) or 0)


@dataclass(frozen=True)
class Asset:
    name: str
    url: str
    size: int


@dataclass(frozen=True)
class Release:
    tag: str
    notes: str
    prerelease: bool
    executable: Asset
    checksums: Asset | None


def _asset(release: dict, tag: str, name: str, limit: int) -> Asset:
    assets = release.get("assets")
    if not isinstance(assets, list):
        raise UpdateError("Release asset list is invalid")
    found = [item for item in assets if isinstance(item, dict) and item.get("name") == name]
    if len(found) != 1:
        raise UpdateError(f"Release must contain exactly one {name}")
    item = found[0]
    size = item.get("size")
    url = item.get("browser_download_url")
    expected = f"https://github.com/{REPOSITORY}/releases/download/{tag}/{name}"
    if not isinstance(size, int) or isinstance(size, bool) or not 0 < size <= limit or url != expected:
        raise UpdateError(f"Invalid release asset: {name}")
    return Asset(name, url, size)


def select_release(releases: list, installed: str, beta_access: bool) -> Release | None:
    installed_key = version_key(installed)
    candidates = []
    for item in releases:
        if not isinstance(item, dict) or item.get("draft") is not False:
            continue
        tag = item.get("tag_name")
        if not isinstance(tag, str) or not TAG.fullmatch(tag):
            continue
        prerelease = "-" in tag
        if item.get("prerelease") is not prerelease:
            raise UpdateError(f"Release channel does not match tag {tag}")
        if prerelease and not beta_access:
            continue
        key = version_key(tag)
        if key > installed_key:
            candidates.append((key, item))
    if not candidates:
        return None
    _, release = max(candidates, key=lambda pair: pair[0])
    tag = release["tag_name"]
    notes = release.get("body")
    if notes is not None and not isinstance(notes, str):
        raise UpdateError("Invalid release notes")
    assets = release.get("assets")
    if not isinstance(assets, list):
        raise UpdateError("Release asset list is invalid")
    has_checksums = any(isinstance(asset, dict) and asset.get("name") == "SHA256SUMS.txt" for asset in assets)
    return Release(
        tag,
        notes or "",
        "-" in tag,
        _asset(release, tag, "RHWoWSync.exe", MAX_EXECUTABLE),
        _asset(release, tag, "SHA256SUMS.txt", MAX_CHECKSUMS) if has_checksums else None,
    )


def fetch_releases(session: requests.Session | None = None) -> list:
    if session is None:
        releases = []
        for page in range(1, 21):
            url = f"{API}?per_page=100&page={page}"
            request = Request(
                url,
                headers={"Accept": "application/vnd.github+json", "User-Agent": "RHWoWSync-Updater"},
            )
            try:
                with urlopen(request, timeout=20) as response:
                    if response.status in (403, 429):
                        raise UpdateError("GitHub rate limit or access restriction; try again later")
                    data = response.read(MAX_RELEASES + 1)
                    if len(data) > MAX_RELEASES:
                        raise UpdateError("GitHub releases response exceeds the size limit")
                    batch = json.loads(data)
            except HTTPError as error:
                if error.code in (403, 429):
                    raise UpdateError("GitHub rate limit or access restriction; try again later") from error
                raise UpdateError(f"GitHub update check failed (HTTP {error.code})") from error
            except (URLError, TimeoutError, ValueError) as error:
                reason = getattr(error, "reason", error)
                raise UpdateError(f"GitHub update check failed (TLS/network: {reason})") from error
            if not isinstance(batch, list):
                raise UpdateError("Invalid GitHub releases response")
            releases.extend(batch)
            if len(batch) < 100:
                return releases
        raise UpdateError("GitHub release list exceeds the supported page limit")

    client = session or requests.Session()
    releases = []
    try:
        for page in range(1, 21):
            response = client.get(
                API,
                params={"per_page": 100, "page": page},
                timeout=(5, 20),
                headers={"Accept": "application/vnd.github+json", "User-Agent": "RHWoWSync-Updater"},
                allow_redirects=False,
            )
            if response.status_code in (403, 429):
                raise UpdateError("GitHub rate limit or access restriction; try again later")
            response.raise_for_status()
            batch = response.json()
            if not isinstance(batch, list):
                raise UpdateError("Invalid GitHub releases response")
            releases.extend(batch)
            if len(batch) < 100:
                return releases
    except (requests.RequestException, ValueError) as error:
        if isinstance(error, UpdateError):
            raise
        raise UpdateError("GitHub update check failed") from error
    raise UpdateError("GitHub release list exceeds the supported page limit")


def _download(asset: Asset, limit: int, session: requests.Session | None = None) -> bytes:
    if session is None:
        url = asset.url
        try:
            for _ in range(6):
                parts = urlsplit(url)
                if (
                    parts.scheme != "https"
                    or parts.hostname not in DOWNLOAD_HOSTS
                    or parts.username
                    or parts.password
                ):
                    raise UpdateError("Untrusted update download URL")
                request = Request(url, headers={"User-Agent": "RHWoWSync-Updater"})
                try:
                    response = urlopen(request, timeout=60)
                except HTTPError as error:
                    if error.code in (301, 302, 303, 307, 308):
                        location = error.headers.get("Location")
                        if not location:
                            raise UpdateError("Update redirect has no destination")
                        url = urljoin(url, location)
                        continue
                    raise UpdateError(f"Could not download {asset.name} (HTTP {error.code})") from error
                with response:
                    final = urlsplit(response.geturl())
                    if (
                        final.scheme != "https"
                        or final.hostname not in DOWNLOAD_HOSTS
                        or final.username
                        or final.password
                    ):
                        raise UpdateError("Untrusted update redirect destination")
                    chunks = []
                    length = 0
                    while True:
                        chunk = response.read(65536)
                        if not chunk:
                            break
                        length += len(chunk)
                        if length > limit or length > asset.size:
                            raise UpdateError(f"Download exceeds expected size: {asset.name}")
                        chunks.append(chunk)
                    if length != asset.size:
                        raise UpdateError(f"Incomplete download: {asset.name}")
                    return b"".join(chunks)
        except (URLError, TimeoutError) as error:
            reason = getattr(error, "reason", error)
            raise UpdateError(f"Could not download {asset.name} (TLS/network: {reason})") from error
        raise UpdateError("Too many update redirects")

    url = asset.url
    try:
        for _ in range(6):
            parts = urlsplit(url)
            try:
                port = parts.port
            except ValueError as error:
                raise UpdateError("Invalid update download URL") from error
            if (
                parts.scheme != "https"
                or parts.hostname not in DOWNLOAD_HOSTS
                or parts.username
                or parts.password
                or port not in (None, 443)
            ):
                raise UpdateError("Untrusted update download URL")
            response = session.get(url, timeout=(5, 60), stream=True, allow_redirects=False)
            try:
                if response.status_code in (301, 302, 303, 307, 308):
                    location = response.headers.get("Location")
                    if not location:
                        raise UpdateError("Update redirect has no destination")
                    url = urljoin(url, location)
                    continue
                response.raise_for_status()
                chunks = []
                length = 0
                for chunk in response.iter_content(chunk_size=65536):
                    length += len(chunk)
                    if length > limit or length > asset.size:
                        raise UpdateError(f"Download exceeds expected size: {asset.name}")
                    chunks.append(chunk)
                if length != asset.size:
                    raise UpdateError(f"Incomplete download: {asset.name}")
                return b"".join(chunks)
            finally:
                response.close()
    except requests.RequestException as error:
        raise UpdateError(f"Could not download {asset.name}") from error
    raise UpdateError("Too many update redirects")


def download_update(release: Release, directory: Path, session: requests.Session | None = None) -> Path:
    if release.checksums is None:
        raise UpdateError(f"Cannot download {release.tag}: SHA256SUMS.txt is missing; use the GitHub release page")
    client = session if session is not None else system_trust_session()
    try:
        return _download_verified_update(release, directory, client)
    finally:
        if session is None:
            client.close()


def _download_verified_update(release: Release, directory: Path, client: requests.Session) -> Path:
    if release.checksums is None:
        raise UpdateError("Cannot download an update without SHA256SUMS.txt")
    checksum_data = _download(release.checksums, MAX_CHECKSUMS, client)
    try:
        lines = checksum_data.decode("ascii").splitlines()
    except UnicodeError as error:
        raise UpdateError("Invalid checksum file encoding") from error
    matches = [
        match.group(1).lower()
        for line in lines
        if (match := re.fullmatch(r"([0-9a-fA-F]{64}) [ *]RHWoWSync\.exe", line))
    ]
    if len(matches) != 1:
        raise UpdateError("Checksum file must contain one RHWoWSync.exe entry")
    data = _download(release.executable, MAX_EXECUTABLE, client)
    if hashlib.sha256(data).hexdigest() != matches[0]:
        raise UpdateError("Downloaded executable checksum mismatch")
    directory.mkdir(parents=True, exist_ok=True)
    path = None
    try:
        with tempfile.NamedTemporaryFile(
            prefix="RHWoWSync-update-", suffix=".exe", dir=directory, delete=False
        ) as file:
            path = Path(file.name)
            file.write(data)
    except OSError:
        if path is not None:
            path.unlink(missing_ok=True)
        raise
    return path


def verify_executable(path: Path) -> None:
    environment = os.environ.copy()
    environment["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    try:
        result = subprocess.run(
            [str(path), "--check"],
            cwd=str(path.parent),
            capture_output=True,
            text=True,
            errors="replace",
            timeout=90,
            env=environment,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise UpdateError(f"Could not check the downloaded executable: {error}") from error
    if result.returncode:
        detail = (result.stderr or result.stdout).strip()
        raise UpdateError(f"Downloaded executable failed its runtime check: {detail or result.returncode}")


def start_install_helper(executable: Path, staged: Path) -> None:
    if os.name != "nt":
        raise UpdateError("Installing updates is supported only on Windows")
    script = Path(__file__).with_name("apply_update.ps1").read_text(encoding="utf-8")
    environment = os.environ.copy()
    environment.update(
        RH_UPDATE_PID=str(os.getpid()),
        RH_UPDATE_EXECUTABLE=str(executable),
        RH_UPDATE_STAGED=str(staged),
        PYINSTALLER_RESET_ENVIRONMENT="1",
    )
    encoded = base64.b64encode(script.encode("utf-16le")).decode("ascii")
    try:
        subprocess.Popen(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
            env=environment,
            creationflags=subprocess.CREATE_NO_WINDOW,
            close_fds=True,
        )
    except OSError as error:
        raise UpdateError(f"Could not start the update helper: {error}") from error
