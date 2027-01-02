import pytest
from tigen.ai.memory import ImperfectMemory, Memory, MemoryData, MemoryFact, MemQuery, PerfectMemory


class PlaceFact(MemoryFact):
    """A type of fact of its own, to search for."""


@pytest.fixture(params=[PerfectMemory, ImperfectMemory])
def memory(request: pytest.FixtureRequest) -> Memory:
    """Every kind of memory, one after the other."""
    return request.param()


def test_memory_fact_creation():
    """Test creating and accessing memory facts."""
    # Arrange & Act
    fact = MemoryFact(uid="food1", tag="food", t0=10, value={"id": "food1", "location": (5, 10), "owned": True})

    # Assert
    assert fact.uid == "food1"
    assert fact.tag == "food"
    assert fact.t0 == 10
    assert fact.value["id"] == "food1"
    assert fact.value["location"] == (5, 10)
    assert fact.value["owned"] is True


def test_memory_data_storage():
    """Test storing and retrieving facts in memory data."""
    # Arrange
    memory = MemoryData()
    fact1 = MemoryFact(uid="food1", tag="food", t0=10, value={"type": "apple"})
    fact2 = MemoryFact(uid="animal1", tag="animal", t0=15, value={"type": "dog"})

    # Act
    memory.ltm["food1"] = fact1
    memory.ltm["animal1"] = fact2
    memory.stm.append(fact1)
    memory.stm.append(fact2)

    # Assert
    assert len(memory.ltm) == 2
    assert len(memory.stm) == 2
    assert memory.ltm["food1"].value["type"] == "apple"
    assert memory.ltm["animal1"].value["type"] == "dog"
    assert memory.stm[0].uid == "food1"
    assert memory.stm[1].uid == "animal1"


def test_perfect_memory_remember():
    """Test adding facts to perfect memory."""
    # Arrange
    memory = PerfectMemory()
    memory_data = MemoryData()
    fact = MemoryFact(uid="location1", tag="location", t0=5, value={"x": 10, "y": 20})

    # Act
    memory.remember(memory_data, fact)

    # Assert
    assert "location1" in memory_data.ltm
    assert memory_data.ltm["location1"].value["x"] == 10
    assert memory_data.ltm["location1"].value["y"] == 20


def test_perfect_memory_get_facts():
    """Test retrieving facts from perfect memory."""
    # Arrange
    memory = PerfectMemory()
    memory_data = MemoryData()

    fact1 = MemoryFact(uid="food1", tag="food", t0=10, value={"type": "apple"})
    fact2 = MemoryFact(uid="food2", tag="food", t0=15, value={"type": "banana"})
    fact3 = MemoryFact(uid="animal1", tag="animal", t0=20, value={"type": "dog"})

    memory.remember(memory_data, fact1)
    memory.remember(memory_data, fact2)
    memory.remember(memory_data, fact3)

    # Act
    food_facts = memory.recall(memory_data, MemQuery.tag_eq("food"), 1)
    animal_facts = memory.recall(memory_data, MemQuery.tag_eq("animal"), 1)
    all_facts = list(memory_data.all())

    # Assert
    assert len(food_facts) == 2
    assert len(animal_facts) == 1
    assert len(all_facts) == 3

    food_types = [fact.value["type"] for fact in food_facts]
    assert "apple" in food_types
    assert "banana" in food_types

    assert animal_facts[0].value["type"] == "dog"


def test_perfect_memory_forget_fact():
    """Test that perfect memory never forgets facts."""
    # Arrange
    memory = PerfectMemory()
    memory_data = MemoryData()
    fact = MemoryFact(uid="test1", tag="test", t0=5, value={"data": "important"})
    memory.remember(memory_data, fact)

    # Act
    # PerfectMemory should not forget anything, but if it were to try:
    memory.forget(memory_data, "test1")

    # Assert
    assert "test1" not in memory_data.ltm  # Fact should be forgotten
    assert len(list(memory_data.all())) == 0  # No facts should remain in STM or LTM


def test_perfect_memory_recalls_the_oldest_facts_first():
    """Test that recall returns the first k facts that match."""
    # Arrange
    memory = PerfectMemory()
    memory_data = MemoryData()
    for uid, tag in [("a", "food"), ("b", "home"), ("c", "food"), ("d", "food")]:
        memory.remember(memory_data, MemoryFact(uid, tag, 0, None))

    # Act
    facts = memory.recall(memory_data, MemQuery(where=lambda f: f.tag == "food", k=2), 1)

    # Assert
    assert [fact.uid for fact in facts] == ["a", "c"]


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        pytest.param(MemQuery(uid="b"), {"b"}, id="id"),
        pytest.param(MemQuery(uid="unknown"), set(), id="unknown id"),
        pytest.param(MemQuery(fact_type=PlaceFact), {"c", "d"}, id="type"),
        pytest.param(MemQuery(fact_type=PlaceFact, where=lambda f: f.tag == "home"), {"c"}, id="type and condition"),
        pytest.param(MemQuery(uid="a", fact_type=PlaceFact), set(), id="id of another type"),
        pytest.param(MemQuery(uid="a", where=lambda f: f.tag == "home"), set(), id="id with another tag"),
        pytest.param(MemQuery(), {"a", "b", "c", "d"}, id="everything"),
    ],
)
def test_recall_only_returns_what_the_query_asks_for(memory: Memory, query: MemQuery, expected: set[str]):
    """Test that a fact has to match the id, the type and the condition of a query."""
    # Arrange
    memory_data = MemoryData()
    memory.remember(memory_data, MemoryFact("a", "food", 0, None))
    memory.remember(memory_data, MemoryFact("b", "home", 0, None))
    memory.remember(memory_data, PlaceFact("c", "home", 0, None))
    memory.remember(memory_data, PlaceFact("d", "lake", 0, None))

    # Act
    facts = memory.recall(memory_data, query, 1)

    # Assert
    assert {fact.uid for fact in facts} == expected


@pytest.mark.parametrize(
    "query",
    [pytest.param(MemQuery(uid="a"), id="id"), pytest.param(MemQuery(where=lambda f: f.uid == "a"), id="condition")],
)
def test_recall_returns_a_fact_once_in_its_newest_version(memory: Memory, query: MemQuery):
    """Test that a fact that was remembered several times is only recalled once."""
    # Arrange
    memory_data = MemoryData()
    memory.remember(memory_data, MemoryFact("a", "food", 0, "old"))
    memory.tick(memory_data, 1.0, ImperfectMemory.STM_SPAN_TICKS)  # moves it to the long-term memory
    memory.remember(memory_data, MemoryFact("a", "food", 301, "newer"))
    memory.remember(memory_data, MemoryFact("a", "food", 302, "newest"))

    # Act
    facts = memory.recall(memory_data, query, 303)

    # Assert
    assert [fact.value for fact in facts] == ["newest"]
