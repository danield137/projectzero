from __future__ import annotations

from tigen.ecs.core import ECS
from zero.simulation.components import (
    EntitiesConfigComponent,
    StatsComponent,
    SummarizedStatsComponent,
    WeatherConditionsComponent,
)
from zero.simulation.entities import EntitiesFactory, EntityTypes
from zero.simulation.systems.stats import StatsSystem
from zero.simulation.systems.weather import WeatherSystem


def test_weather_changes_within_configured_ranges(ecs: ECS) -> None:
    """Test that weather changes over time and stays within the configured ranges."""
    # Arrange
    ws = WeatherSystem()
    ws.init_system(ecs)
    weather_id = ecs.create_entity(*EntitiesFactory.create_weather())
    config = ecs.get_singleton_component(EntitiesConfigComponent)
    ranges = config[EntityTypes.WEATHER][WeatherConditionsComponent]

    # Act - only some updates bring new weather, so run enough of them to see it change
    history: list[WeatherConditionsComponent] = []
    for i in range(100):
        ws.update(i)
        history.append(ecs.get_typed_component(weather_id, WeatherConditionsComponent))

    # Assert
    assert any(weather != history[0] for weather in history), "Weather should change over time"
    for weather in history:
        for name, limits in ranges.items():
            value = getattr(weather, name)
            assert limits["min"] <= value <= limits["max"], f"{name}={value} is outside {dict(limits)}"


def test_weather_counts_on_every_tick(ecs: ECS) -> None:
    """Test that the statistics also include the ticks on which the weather stays the same."""
    # Arrange
    ws = WeatherSystem()
    ws.init_system(ecs)
    weather_id = ecs.create_entity(*EntitiesFactory.create_weather())

    # Act
    sunny_ticks = 0
    precipitation = 0.0
    for i in range(100):
        ws.update(i)
        weather = ecs.get_typed_component(weather_id, WeatherConditionsComponent)
        sunny_ticks += weather.sunlight > 0
        precipitation += weather.precipitation

    # Assert
    stats = ecs.get_singleton_component(StatsComponent)
    assert stats.sunny == sunny_ticks
    assert stats.precipitation == precipitation


def test_log_shows_the_share_of_sunny_ticks(ecs: ECS) -> None:
    """Test that the share of sunny ticks is right, also when fewer ticks than usual were counted."""
    # Arrange
    system = StatsSystem()
    system.init_system(ecs)
    stats = SummarizedStatsComponent()
    stats.sunny = [1, 1, 0, 1]
    stats.precipitation = [0.0, 0.0, 80.0, 0.0]

    # Act
    line = system.to_string(stats)

    # Assert
    assert "Ws=0.75 " in line
