from collections.abc import Callable
from dataclasses import dataclass, field
from typing import List

import numpy as np
import pytest

from tigen.common.logging import Verbosity
from tigen.ecs.component import ClassComponent, Component, IntComponent
from tigen.ecs.core import ECS


class NameComponent(Component):
    def __init__(self, value: str):
        self.value = value


class PositionComponent(Component):
    def __init__(self, x: float, y: float):
        self.x = x
        self.y = y


class HealthComponent(IntComponent):
    pass


@dataclass
class NamedHealthComponent(IntComponent):
    name: str = ""


@dataclass(slots=True)
class SlottedHealthComponent(IntComponent): ...


class ScoreComponent(Component):
    __slots__ = ("value",)

    def __init__(self, value: int):
        self.value = value


class HighScoreComponent(ScoreComponent):
    pass


class RouteComponent(Component):
    __slots__ = ("goal",)  # only set once the goal is known


class BehaviorComponent(Component):
    def __init__(self, action: Callable[[], None]):
        self.action = action


@dataclass(slots=True)
class SpeedComponent(ClassComponent):
    xy: np.ndarray


@dataclass
class TargetComponent(ClassComponent):
    entity: int
    distance: float = field(init=False)


# Python keeps the value of each of these in a different way
VALUE_COMPONENTS = [
    NameComponent,  # in __dict__
    HealthComponent,  # in a slot of the base class
    NamedHealthComponent,  # in a slot of the base class, next to a field in __dict__
    SlottedHealthComponent,  # in a slot of the base class, without a __dict__
    ScoreComponent,  # in a slot that isn't a dataclass field
    HighScoreComponent,  # in a slot of the base class that isn't a dataclass field
]


def test_create_entity_and_get_typed_component():
    # Arrange
    ecs = ECS()
    entity_type = "TestEntity"
    name_component = NameComponent("TestName")
    components: List[Component] = [name_component]

    # Act
    entity_id = ecs.create_entity(entity_type, components)
    retrieved_component = ecs.get_typed_component(entity_id, NameComponent)

    # Assert
    assert ecs.entity_exists(entity_id), "Entity should exist after creation."
    assert retrieved_component.value == "TestName", "Component value should match the expected value."


def test_remove_entity():
    # Arrange
    ecs = ECS()
    entity_type = "TestEntity"
    entity_id = ecs.create_entity(entity_type)

    # Act
    ecs.remove_entity(entity_id)

    # Assert
    assert not ecs.entity_exists(entity_id), "Entity should not exist after removal."


def test_update_component():
    # Arrange
    ecs = ECS()
    entity_id = ecs.create_entity("TestEntity", [NameComponent("Initial")])

    # Act
    name_comp = ecs.get_typed_component(entity_id, NameComponent)
    name_comp.value = "Updated"
    ecs.update_typed_component(entity_id, name_comp)

    # Assert
    retrieved = ecs.get_typed_component(entity_id, NameComponent)
    assert retrieved.value == "Updated", "Component should be updated with new value"


@pytest.mark.parametrize("component", VALUE_COMPONENTS)
def test_update_with_a_new_value_is_stored(component: Callable[[int], Component]):
    # Arrange
    ecs = ECS()
    entity_id = ecs.create_entity("TestEntity", [component(10)])

    # Act
    ecs.update_typed_component(entity_id, component(3))

    # Assert
    assert ecs.get_typed_component(entity_id, component).value == 3


@pytest.mark.parametrize("component", VALUE_COMPONENTS)
def test_update_that_changes_nothing_is_skipped(component: Callable[[int], Component]):
    # Arrange
    ecs = ECS()
    first = component(10)
    entity_id = ecs.create_entity("TestEntity", [first])

    # Act
    ecs.update_typed_component(entity_id, component(10))

    # Assert
    assert ecs.get_typed_component(entity_id, component) is first


def test_update_with_another_function_is_stored():
    # Arrange
    def run_away() -> None: ...

    def attack() -> None: ...

    ecs = ECS()
    entity_id = ecs.create_entity("TestEntity", [BehaviorComponent(run_away)])

    # Act
    ecs.update_typed_component(entity_id, BehaviorComponent(attack))

    # Assert
    assert ecs.get_typed_component(entity_id, BehaviorComponent).action is attack


def test_update_that_sets_a_slot_to_none_is_stored():
    # Arrange
    ecs = ECS()
    entity_id = ecs.create_entity("TestEntity", [RouteComponent()])
    new = RouteComponent()
    new.goal = None

    # Act
    ecs.update_typed_component(entity_id, new)

    # Assert
    assert ecs.get_typed_component(entity_id, RouteComponent) is new


@pytest.mark.parametrize(
    ("old", "new"),
    [
        pytest.param(SpeedComponent(np.array([1.0, 0.0])), SpeedComponent(np.array([0.0, 2.0])), id="numpy arrays"),
        pytest.param(TargetComponent(5), TargetComponent(5), id="a field that was never set"),
    ],
)
def test_update_is_stored_if_comparing_fails(old: Component, new: Component):
    # Arrange
    ecs = ECS()
    entity_id = ecs.create_entity("TestEntity", [old])

    # Act
    ecs.update_typed_component(entity_id, new)

    # Assert
    assert ecs.get_typed_component(entity_id, type(new)) is new


def test_has_component():
    # Arrange
    ecs = ECS()
    entity_id = ecs.create_entity("TestEntity", [NameComponent("Test")])

    # Act & Assert
    assert ecs.has_typed_component(entity_id, NameComponent), "Entity should have NameComponent"
    assert not ecs.has_typed_component(entity_id, PositionComponent), "Entity should not have PositionComponent"


def test_get_entities_with_component():
    # Arrange
    ecs = ECS()
    entity1 = ecs.create_entity("Type1", [NameComponent("Entity1"), PositionComponent(1.0, 2.0)])
    entity2 = ecs.create_entity("Type1", [NameComponent("Entity2")])
    entity3 = ecs.create_entity("Type2", [PositionComponent(3.0, 4.0)])

    # Act
    entities_with_name = list(ecs.get_entities_with_typed_component(NameComponent))
    entities_with_position = list(ecs.get_entities_with_typed_component(PositionComponent))
    entities_with_position_type1 = list(ecs.get_entities_with_typed_component(PositionComponent, "Type1"))

    # Assert
    assert sorted(entities_with_name) == sorted([entity1, entity2]), "Should return entities with NameComponent"
    assert sorted(entities_with_position) == sorted([entity1, entity3]), "Should return entities with PositionComponent"
    assert entities_with_position_type1 == [entity1], "Should return only Type1 entities with PositionComponent"


def test_loop_does_not_skip_entity_with_replaced_component():
    # Arrange
    ecs = ECS()
    entity_ids = [ecs.create_entity("TestEntity", [PositionComponent(i, 0)]) for i in range(6)]
    ecs.remove_entity(entity_ids[1])  # leaves a free slot at the start

    # Act - replace a component that the loop has yet to reach
    visited: List[int] = []
    for entity_id in ecs.get_entities_with_typed_component(PositionComponent):
        if not visited:
            ecs.update_typed_component(entity_ids[5], PositionComponent(50, 0))
        visited.append(entity_id)

    # Assert
    assert visited == [0, 2, 3, 4, 5], "Every living entity should be visited once"


def test_loop_does_not_repeat_entity_with_replaced_component():
    # Arrange
    ecs = ECS()
    entity_ids = [ecs.create_entity("TestEntity", [PositionComponent(i, 0)]) for i in range(9)]

    # Act - replace a component that the loop has just visited
    visited: List[int] = []
    for entity_id in ecs.get_entities_with_typed_component(PositionComponent):
        visited.append(entity_id)
        if visited == [0, 1]:
            ecs.remove_entity(entity_ids[8])  # leaves a free slot at the end
            ecs.update_typed_component(entity_id, PositionComponent(10, 0))

    # Assert
    assert visited == [0, 1, 2, 3, 4, 5, 6, 7], "Every living entity should be visited once"


def test_id_of_removed_entity_is_never_used_again():
    # Arrange
    ecs = ECS()
    old_id = ecs.create_entity("Plant", [NameComponent("Old")])

    # Act
    ecs.remove_entity(old_id)
    new_id = ecs.create_entity("Animal", [NameComponent("New")])

    # Assert
    assert new_id != old_id, "A new entity should get a new id"
    assert not ecs.entity_exists(old_id), "The old id should not point to the new entity"
    assert ecs.get_typed_component(old_id, NameComponent) is None, "The old id should have no components"
    with pytest.raises(KeyError):
        ecs.remove_entity(old_id)
    assert ecs.get_typed_component(new_id, NameComponent).value == "New", "The new entity should not be affected"


def test_immutable_flag_only_affects_its_own_entity():
    # Arrange
    ecs, other_world = ECS(), ECS()
    rock_id = ecs.create_entity("Rock", [HealthComponent(1)], mutable=False)
    wolf_id = other_world.create_entity("Wolf", [HealthComponent(5)])

    # Act & Assert
    with pytest.raises(ValueError):
        ecs.update_typed_component(rock_id, HealthComponent(2))
    other_world.update_typed_component(wolf_id, HealthComponent(4))
    ecs.remove_entity(rock_id)
    assert not ecs.immutable_entities, "The flag should go away with its entity"


def test_add_component_after_creation():
    # Arrange
    ecs = ECS()
    entity_id = ecs.create_entity("TestEntity")

    # Act
    ecs.add_typed_component(entity_id, NameComponent("Added"))

    # Assert
    assert ecs.has_typed_component(entity_id, NameComponent), "Entity should have the added component"
    name = ecs.get_typed_component(entity_id, NameComponent)
    assert name.value == "Added", "Component should have the correct value"


def test_create_and_get_singleton():
    # Arrange
    ecs = ECS()

    # Act
    config_id = ecs.create_singleton_entity("Config", [HealthComponent(100)])

    # Assert
    singleton = ecs.get_singleton_component(HealthComponent)
    assert singleton.value == 100, "Should retrieve the singleton component correctly"

    # Should be able to update the singleton
    singleton.value = 200
    ecs.update_typed_singleton_component(singleton)
    updated = ecs.get_singleton_component(HealthComponent)
    assert updated.value == 200, "Should update the singleton component"


def test_recreate_singleton_after_removal():
    # Arrange
    ecs = ECS()
    config_id = ecs.create_singleton_entity("Config", [HealthComponent(100)])

    # Act
    ecs.remove_entity(config_id)
    ecs.create_singleton_entity("Config", [HealthComponent(200)])

    # Assert
    assert ecs.get_singleton_component(HealthComponent).value == 200, "Should retrieve the new singleton"
    with pytest.raises(AssertionError):
        ecs.create_singleton_entity("Config", [HealthComponent(300)])


def test_negative_entity_id_does_not_exist():
    # Arrange
    ecs = ECS()
    entity_id = ecs.create_entity("TestEntity", [NameComponent("Last")])

    # Act & Assert
    assert not ecs.entity_exists(-1), "A negative id should not resolve to the last entity"
    assert ecs.get_typed_component(-1, NameComponent) is None, "A negative id should have no components"
    with pytest.raises(KeyError):
        ecs.remove_entity(-1)
    assert ecs.entity_exists(entity_id), "The last entity should not be removed"


def test_update_component_with_debug_logging(caplog: pytest.LogCaptureFixture):
    # Arrange
    ecs = ECS(verbosity=Verbosity.DEBUG)
    entity_id = ecs.create_entity("TestEntity", [NameComponent("Initial")])

    # Act
    ecs.update_typed_component(entity_id, NameComponent("Updated"), debug=True)

    # Assert
    assert ecs.get_typed_component(entity_id, NameComponent).value == "Updated", "Component should be updated"
    assert "Updating" in caplog.text, "Update should be logged"
