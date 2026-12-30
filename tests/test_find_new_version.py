from __future__ import annotations

from datetime import UTC, datetime, timedelta
from io import BytesIO

import pytest

from scripts import find_new_version

MERGED_AT = datetime(2026, 12, 30, 12, tzinfo=UTC)
MONTHS_AGO = MERGED_AT - timedelta(days=100)
A_MINUTE_LATER = MERGED_AT + timedelta(minutes=1)


@pytest.mark.parametrize(
    ("before", "after", "on_pypi", "expected"),
    [
        pytest.param("0.5.5", "0.6.0", {}, "0.6.0", id="new version"),
        pytest.param("0.5.5", "0.6.0rc1", {}, "0.6.0rc1", id="new pre-release"),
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


@pytest.mark.parametrize("version", ["v0.6.0", "0.6", "0.5.05", "0.6.0-rc1"])
def test_other_spellings_of_a_version_are_refused(monkeypatch, version):
    monkeypatch.setattr(find_new_version, "version_at", {"before": "0.5.5", "HEAD": version}.__getitem__)
    monkeypatch.setattr(find_new_version, "pypi_upload_times", dict)

    with pytest.raises(ValueError, match="like 0.6.0"):
        find_new_version.find_new_version("before", MERGED_AT)


def test_an_empty_answer_from_pypi_is_an_error(monkeypatch):
    monkeypatch.setattr(find_new_version, "urlopen", lambda *_, **__: BytesIO(b'{"files": []}'))

    with pytest.raises(ValueError, match="no tigen files"):
        find_new_version.pypi_upload_times()
