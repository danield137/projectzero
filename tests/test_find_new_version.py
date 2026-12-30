from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from scripts import find_new_version

MERGED_AT = datetime(2026, 12, 30, 12, tzinfo=UTC)
MONTHS_AGO = MERGED_AT - timedelta(days=100)
A_MINUTE_LATER = MERGED_AT + timedelta(minutes=1)


@pytest.mark.parametrize(
    ("before", "after", "on_pypi", "expected"),
    [
        pytest.param("0.5.5", "0.6.0", {}, "0.6.0", id="new version"),
        pytest.param("0.6.0", "0.6.0", {}, None, id="merged while 0.6.0 waits for approval"),
        pytest.param("0.6.0", "0.5.5", {}, None, id="back to a version that is on PyPI"),
        pytest.param(
            "0.5.5", "0.6.0", {"tigen-0.6.0-py3-none-any.whl": A_MINUTE_LATER}, "0.6.0", id="re-run after the upload"
        ),
        pytest.param("0.5.0", "0.5.1", {"tigen-0.5.10.tar.gz": MONTHS_AGO}, "0.5.1", id="0.5.10 is not 0.5.1"),
    ],
)
def test_find_new_version(monkeypatch, before, after, on_pypi, expected):
    on_pypi = {"tigen-0.5.5-py3-none-any.whl": MONTHS_AGO, "tigen-0.5.5.tar.gz": MONTHS_AGO, **on_pypi}
    monkeypatch.setattr(find_new_version, "version_at", {"before": before, "HEAD": after}.__getitem__)
    monkeypatch.setattr(find_new_version, "pypi_upload_times", lambda: on_pypi)

    assert find_new_version.find_new_version("before", MERGED_AT) == expected
