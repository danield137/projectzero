from __future__ import annotations

from tigen.ecs.core import ECS
from zero.simulation.components import EntitiesConfigComponent, WeatherConditionsComponent
from zero.simulation.entities import EntitiesFactory, EntityTypes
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
