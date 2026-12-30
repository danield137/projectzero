from typing import List

import pytest

from tigen.common.logging import Verbosity
from tigen.ecs.component import Component, IntComponent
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


def test_loop_does_not_visit_entity_created_while_it_runs():
    # Arrange
    ecs = ECS()
    entity_ids = [ecs.create_entity("TestEntity", [PositionComponent(i, 0)]) for i in range(4)]

    # Act - swap an entity that the loop has yet to reach for a new one
    visited: List[int] = []
    new_id = None
    for entity_id in ecs.get_entities_with_typed_component(PositionComponent):
        if not visited:
            ecs.remove_entity(entity_ids[2])
            new_id = ecs.create_entity("TestEntity", [PositionComponent(100, 0)])
        visited.append(entity_id)

    # Assert
    assert visited == [0, 1, 3], "The loop should only visit entities that were there when it started"
    next_loop = list(ecs.get_entities_with_typed_component(PositionComponent))
    assert next_loop == [0, 1, 3, new_id], "The next loop should visit the new entity too"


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
