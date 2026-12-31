from __future__ import annotations

import pytest
from tigen.tui import TUIDashboard, _DashboardRenderer


class FakeScreen:
    """A small terminal that continues on the next row when a line is too long, like a real one."""

    def __init__(self, rows: int, cols: int) -> None:
        self.cells = [[" "] * cols for _ in range(rows)]
        self.cursor = 0

    def getmaxyx(self) -> tuple[int, int]:
        return len(self.cells), len(self.cells[0])

    def addstr(self, *args: int | str) -> None:
        *position, text, _attr = args
        cols = len(self.cells[0])
        if position:
            row, col = position
            self.cursor = int(row) * cols + int(col)
        for char in str(text):
            self.cells[self.cursor // cols][self.cursor % cols] = char
            self.cursor += 1

    def row(self, index: int) -> str:
        return "".join(self.cells[index]).rstrip()


@pytest.fixture
def renderer(monkeypatch: pytest.MonkeyPatch) -> _DashboardRenderer:
    """A renderer that draws on a fake screen with 10 rows and 40 columns."""
    monkeypatch.setattr("tigen.tui.curses.color_pair", lambda _number: 0)
    renderer = _DashboardRenderer(TUIDashboard(title="Test", panels=[]), target_fps=20)
    renderer.stdscr = FakeScreen(rows=10, cols=40)
    return renderer


@pytest.mark.parametrize(
    ("interval_ms", "expected"),
    [(50.0, "Refresh: 50ms 20.0/20 fps"), (1500.0, "Refresh: 1.5s 0.7/20 fps")],
)
def test_refresh_rate_is_readable(renderer: _DashboardRenderer, interval_ms: float, expected: str) -> None:
    """Test that the colored frame rate covers the plain one exactly."""
    # Arrange
    renderer._refresh_interval_ms = interval_ms

    # Act
    renderer._draw_perf({"wall": 0.001}, start_row=0, col=0, width=40)

    # Assert
    rows = [renderer.stdscr.row(i).strip() for i in range(10)]
    assert expected in rows


def test_header_ends_at_the_right_edge(renderer: _DashboardRenderer) -> None:
    """Test that the line of a header fills its width, without running into the next row."""
    # Act
    renderer._draw_header(row=0, col=10, title="Perf", width=30)

    # Assert
    assert renderer.stdscr.row(0) == " " * 10 + "── Perf " + "─" * 22
    assert renderer.stdscr.row(1) == ""
