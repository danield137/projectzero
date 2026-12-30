from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tomllib
from datetime import UTC, datetime
from urllib.request import Request, urlopen

# To PyPI, v0.6.0 and 0.6 are the same version as 0.6.0. With only one spelling allowed, comparing the text is enough.
NUMBER = "(0|[1-9][0-9]*)"
VERSION = rf"{NUMBER}\.{NUMBER}\.{NUMBER}((a|b|rc){NUMBER})?"


def version_at(commit: str) -> str:
    command = ["git", "show", f"{commit}:packages/tigen/pyproject.toml"]
    pyproject = subprocess.run(command, stdout=subprocess.PIPE, text=True, check=True).stdout
    return tomllib.loads(pyproject)["project"]["version"]


def pypi_upload_times() -> dict[str, datetime]:
    """When each tigen file on PyPI was uploaded. Raises if PyPI can't tell."""
    request = Request("https://pypi.org/simple/tigen/", headers={"Accept": "application/vnd.pypi.simple.v1+json"})
    with urlopen(request, timeout=30) as response:
        files = json.load(response)["files"]
    if not files:
        raise ValueError("PyPI lists no tigen files at all, so its answer can't be right")
    return {file["filename"]: datetime.fromisoformat(file["upload-time"]) for file in files}


def find_new_version(before: str, merged_at: datetime) -> str | None:
    """The version that a merge brought to main, or None if main or PyPI already had it.

    Only uploads from before the merge count, so a re-run still finds the version after its own upload.
    """
    version = version_at("HEAD")
    if version == version_at(before):
        print(f"Nothing to release: main already had tigen {version}", file=sys.stderr)
        return None
    if not re.fullmatch(VERSION, version):
        raise ValueError(f"Write the version like 0.6.0 or 0.6.0rc1, not {version}")
    prefixes = (f"tigen-{version}-", f"tigen-{version}.tar.gz")
    if any(name.startswith(prefixes) and uploaded < merged_at for name, uploaded in pypi_upload_times().items()):
        print(f"Nothing to release: PyPI already had tigen {version}", file=sys.stderr)
        return None
    print(f"tigen {version} is new", file=sys.stderr)
    return version


def main() -> None:
    parser = argparse.ArgumentParser(description="Print the tigen version that a merge brought to main, if it is new")
    parser.add_argument("before", help="the commit that main was at before the merge")
    parser.add_argument("merged_at", type=int, help="the time of the merge, in seconds since 1970")
    args = parser.parse_args()

    version = find_new_version(args.before, datetime.fromtimestamp(args.merged_at, UTC))
    if version:
        print(f"version={version}")


if __name__ == "__main__":
    main()
