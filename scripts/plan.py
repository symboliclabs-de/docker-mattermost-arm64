#!/usr/bin/env python3
"""Decide which Mattermost versions to build and how to tag them.

Selects the newest patch of every maintained release line at or above
MIN_VERSION and tags it X.Y.Z, X.Y and, where it is the newest release,
X and latest. Writes a GitHub Actions matrix to $GITHUB_OUTPUT.
"""

from __future__ import annotations

import argparse
import functools
import json
import os
import re
import subprocess
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

STABLE_TAG = re.compile(r"^v(\d+)\.(\d+)\.(\d+)$")
VERSION = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")

Version = tuple[int, int, int]


def to_version(match: re.Match[str]) -> Version:
    major, minor, patch = (int(part) for part in match.groups())
    return (major, minor, patch)


def parse_version(text: str) -> Version:
    match = VERSION.match(text.strip())
    if not match:
        raise ValueError(f"not a version: {text!r}")
    return to_version(match)


def fmt(version: Version) -> str:
    return ".".join(str(part) for part in version)


def fetch_releases(repo: str, token: str | None, max_pages: int = 5) -> list[dict]:
    releases: list[dict] = []
    for page in range(1, max_pages + 1):
        url = f"https://api.github.com/repos/{repo}/releases?per_page=100&page={page}"
        request = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json"})
        if token:
            request.add_header("Authorization", f"Bearer {token}")
        with urllib.request.urlopen(request, timeout=30) as response:
            batch = json.load(response)
        releases.extend(batch)
        if len(batch) < 100:
            break
    return releases


def stable_versions(releases: list[dict]) -> dict[Version, datetime | None]:
    versions: dict[Version, datetime | None] = {}
    for release in releases:
        if release.get("draft") or release.get("prerelease"):
            continue
        match = STABLE_TAG.match(release.get("tag_name", ""))
        if match:
            published = release.get("published_at")
            when = datetime.fromisoformat(published.replace("Z", "+00:00")) if published else None
            versions[to_version(match)] = when
    return versions


def tags_for(version: Version, known: list[Version]) -> list[str]:
    known = sorted(set(known) | {version})
    major, minor, _ = version
    tags = [fmt(version)]
    if version == max(v for v in known if v[:2] == (major, minor)):
        tags.append(f"{major}.{minor}")
    if version == max(v for v in known if v[0] == major):
        tags.append(str(major))
    if version == known[-1]:
        tags.append("latest")
    return tags


def select(
    published: dict[Version, datetime | None],
    min_version: Version,
    active_days: int,
    now: datetime,
) -> list[Version]:
    """Newest patch of every line >= min_version with a release in the last `active_days`."""
    newest_per_line: dict[tuple[int, int], Version] = {}
    for version in published:
        if version >= min_version:
            line = version[:2]
            newest_per_line[line] = max(version, newest_per_line.get(line, version))
    cutoff = now - timedelta(days=active_days)
    newest_overall = max(published)
    selected = []
    for version in sorted(newest_per_line.values()):
        when = published[version]
        stale = active_days > 0 and when is not None and when < cutoff
        if stale and version != newest_overall:
            print(f"skip   {fmt(version)} (line {version[0]}.{version[1]} has had no release for {active_days}+ days)")
            continue
        selected.append(version)
    return selected


def image_exists(image: str, tag: str) -> bool:
    result = subprocess.run(
        ["docker", "manifest", "inspect", f"{image}:{tag}"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    return result.returncode == 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--image", required=True, help="image name without tag, e.g. ghcr.io/owner/repo")
    parser.add_argument("--mode", choices=["missing", "force"], default="missing")
    parser.add_argument("--version", default="", help="build only this version, e.g. 12.1.0")
    parser.add_argument("--latest-only", action="store_true", help="only consider the newest release overall")
    parser.add_argument("--min-version-file", default="MIN_VERSION")
    parser.add_argument(
        "--active-days",
        type=int,
        default=60,
        help="skip lines without a release in this many days (0 = never skip)",
    )
    parser.add_argument("--now", help="current time as ISO date (testing)")
    parser.add_argument("--upstream", default="mattermost/mattermost")
    parser.add_argument("--releases-json", help="read releases from a file instead of the GitHub API (testing)")
    parser.add_argument("--existing", help="comma-separated tags assumed to exist (testing, skips the registry)")
    args = parser.parse_args()

    if args.releases_json:
        releases = json.loads(Path(args.releases_json).read_text())
    else:
        releases = fetch_releases(args.upstream, os.environ.get("GITHUB_TOKEN"))
    published = stable_versions(releases)
    known = sorted(published)
    if not known:
        print("error: no stable upstream releases found", file=sys.stderr)
        return 1
    now = datetime.fromisoformat(args.now).replace(tzinfo=timezone.utc) if args.now else datetime.now(timezone.utc)

    if args.version.strip():
        candidates = [parse_version(args.version)]
        mode = "force"
    elif args.latest_only:
        candidates = [known[-1]]
        mode = args.mode
    else:
        min_version = parse_version(Path(args.min_version_file).read_text())
        candidates = select(published, min_version, args.active_days, now)
        mode = args.mode

    if args.existing is not None:
        existing = {tag.strip() for tag in args.existing.split(",") if tag.strip()}
        exists = existing.__contains__
    else:
        exists = functools.partial(image_exists, args.image)

    include = []
    for version in candidates:
        tag = fmt(version)
        if mode == "missing" and exists(tag):
            print(f"skip   {tag} (already published)")
            continue
        tags = tags_for(version, known)
        print(f"build  {tag} -> {', '.join(tags)}")
        include.append(
            {
                "version": tag,
                "tags": ",".join(f"{args.image}:{t}" for t in tags),
            }
        )

    matrix = json.dumps({"include": include})
    output = os.environ.get("GITHUB_OUTPUT")
    if output:
        with open(output, "a", encoding="utf-8") as handle:
            handle.write(f"matrix={matrix}\n")
            handle.write(f"count={len(include)}\n")
    else:
        print(matrix)
    return 0


if __name__ == "__main__":
    sys.exit(main())
