import pytest

# These imports assume that the provided implementation is placed in a module,
# for example in a file named generational.py.
# Adjust the module name below as needed.
from tigen.common.ds import generational
from tigen.common.ds.generational import GenerationalContainer, IsolationLevel


def test_insert_and_get():
    gc = GenerationalContainer[str]()
    handle = gc.insert("foo")
    # Getting the item using its handle should return "foo"
    assert gc.get(handle) == "foo"


def test_remove_and_get():
    gc = GenerationalContainer[str]()
    handle = gc.insert("bar")
    # Remove the item and then check that getting it yields None.
    gc.remove(handle)
    assert gc.get(handle) is None
    # Attempting to remove it again should raise a ValueError.
    with pytest.raises(ValueError):
        gc.remove(handle)


def test_invalid_handle_operations():
    gc = GenerationalContainer[str]()
    # Test get() on an invalid handle; should return None.
    invalid_handle = 999
    assert gc.get(invalid_handle) is None
    # Removing using an invalid handle should raise a ValueError.
    with pytest.raises(ValueError):
        gc.remove(invalid_handle)


def test_try_insert_at_accepts_each_handle_only_once():
    source, gc = GenerationalContainer[str](), GenerationalContainer[str]()
    old = source.insert("A")
    assert gc.try_insert_at(old, "a") == old
    source.remove(old)
    gc.remove(old)
    new = source.insert("B")

    # A used handle would come back to life, and a negative one would reserve millions of slots.
    assert gc.try_insert_at(old, "b") is None
    assert gc.try_insert_at(-1, "b") is None
    assert gc.capacity() == 1

    assert gc.try_insert_at(new, "b") == new
    assert gc.get(old) is None
    assert gc.get(new) == "b"


def test_insert_fails_when_handles_run_out_of_slots(monkeypatch: pytest.MonkeyPatch):
    # Two bits for the index, because the real limit of 268 million slots takes too much memory.
    monkeypatch.setattr(generational, "INDEX_BITS", 2)
    monkeypatch.setattr(generational, "INDEX_MASK", 3)
    gc = GenerationalContainer[str]()
    handles = [gc.insert(x) for x in ["A", "B", "C", "D"]]

    # The next slot would get the same handle as the second item in the first slot.
    with pytest.raises(OverflowError):
        gc.insert("E")
    assert len(gc) == 4

    gc.remove(handles[0])
    assert gc.get(gc.insert("E")) == "E", "A free slot can still be used"


def test_negative_index_is_empty():
    gc = GenerationalContainer[str]()
    gc.insert("A")
    # A negative index should not wrap around to the last item.
    assert gc.get_at(-1) is None
    with pytest.raises(ValueError):
        gc.remove_at(-1)
    assert gc.get_at(0) == "A"


def test_live_iteration_none_mode():
    gc = GenerationalContainer[str]()
    handles = [gc.insert(x) for x in ["A", "B", "C"]]
    # Remove the middle element so that the live list contains a hole.
    gc.remove(handles[1])
    # Live iteration (IsolationLevel.NONE) should visit the current list state.
    # With skip_empty=True (the default), only "A" and "C" will be returned.
    result = list(gc.smart_iter(allowed_mutation=IsolationLevel.NONE))
    assert result == ["A", "C"]


def test_allow_deletions_iteration_mode():
    gc = GenerationalContainer[str]()
    handles = [gc.insert(x) for x in ["A", "B", "C", "D"]]
    # Remove some elements.
    gc.remove(handles[1])  # Remove "B"
    gc.remove(handles[3])  # Remove "D"
    # Fixed-range iteration (ALLOW_DELETIONS) should visit all indices that were valid at start.
    # With skip_empty=True (the default), only "A" and "C" will be returned.
    result = list(gc.smart_iter(allowed_mutation=IsolationLevel.ALLOW_DELETIONS))
    assert result == ["A", "C"], "regular deletion"

    # During iteration, remove an item
    it = gc.smart_iter(allowed_mutation=IsolationLevel.ALLOW_DELETIONS)
    next(it)  # "A"
    gc.remove(handles[2])  # Remove "C"
    try:
        # When deletions are allowed, they are applied on the iterator as is
        assert next(it, None) is None
    except StopIteration:
        ...  # expected, sine it is done


def test_full_isolation_mode():
    gc = GenerationalContainer[str]()
    handles = [gc.insert(x) for x in ["A", "B", "C"]]

    # Get iterator with full isolation
    it = gc.smart_iter(allowed_mutation=IsolationLevel.FULL)

    # Get first item
    assert next(it) == "A"

    # Remove first element
    gc.remove(handles[0])

    # Remove second element
    gc.remove(handles[1])

    # Iterator should still see the original snapshot
    assert next(it) == "B"
    assert next(it) == "C"

    # Iterator should be exhausted
    with pytest.raises(StopIteration):
        next(it)


def test_full_isolation_keeps_handles_of_removed_items():
    gc = GenerationalContainer[str]()
    handles = [gc.insert(x) for x in ["A", "B", "C"]]
    it = gc.smart_enumerate(allowed_mutation=IsolationLevel.FULL)
    assert next(it) == (handles[0], "A")

    # Remove "B", use its slot again, and remove the replacement too.
    gc.remove(handles[1])
    gc.remove(gc.insert("New"))

    assert list(it) == [(handles[1], "B"), (handles[2], "C")]


def test_container_length():
    gc = GenerationalContainer[str]()

    # Empty container
    assert len(gc) == 0

    # Add items
    handles = [gc.insert(x) for x in ["A", "B", "C"]]
    assert len(gc) == 3

    # Remove an item
    gc.remove(handles[1])
    assert len(gc) == 2

    # Add another item
    gc.insert("D")
    assert len(gc) == 3
