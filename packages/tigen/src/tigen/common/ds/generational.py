from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from enum import Enum
from typing import (
    Generic,
    Protocol,
    TypeVar,
    cast,
)

# --- Generic type declarations ---
T = TypeVar("T")
K = TypeVar("K")
V = TypeVar("V")

# A handle is one number: the index in the lowest 28 bits, and the generation above them.
# 28 bits allow for 268 million slots, and keep most handles below 2**30, where Python calculates faster.
Handle = int
INDEX_BITS = 28
INDEX_MASK = (1 << INDEX_BITS) - 1


class IsolationLevel(Enum):
    """
    Enum controlling iteration mode.
    NONE:       Live iteration (all modifications are visible).
    ALLOW_DELETIONS: Fixed-range iteration—new insertions are ignored, deletions show as gaps.
    FULL:       "Immutable" iteration: snapshot range is locked; new insertions are ignored;
                    deletions in indices beyond the current iterator position are deferred.
    """

    NONE = 1
    ALLOW_DELETIONS = 2
    FULL = 3


@dataclass(slots=True)
class _ImmutableIterationContext(Generic[T]):
    """
    Per-iterator context for FULL mode. Records:
      - snapshot_length: the container length at iterator creation.
      - current_position: updated during iteration (the last index yielded).
      - deferred: a dict mapping slot indices (within the snapshot) to the handle and
                  the value that were present at the time of deletion.
    """

    snapshot_length: int
    current_position: int = 0
    deferred: dict[int, tuple[Handle, T]] = field(default_factory=dict[int, tuple[Handle, T]])


class Container(Protocol):
    def free_slots(self) -> int: ...

    def capacity(self) -> int: ...

    def used_slots(self) -> int:
        return self.capacity() - self.free_slots()


class GenerationalContainer(Container, Generic[T]):
    __slots__ = ("_items", "_generations", "_free_indices", "_immutable_contexts")
    _items: list[T | None]
    _generations: list[int]
    _free_indices: set[int]
    _immutable_contexts: list[_ImmutableIterationContext[T]]
    """
    A generic container that stores items in a list with per-slot generation counters.
    Insertions reuse free slots (bumping the generation), and deletions mark a slot as None.

    The smart_iter() method returns an iterator that obeys one of the three modes
    as controlled by IsolationLevel.

    For FULL mode, each iterator creates its own _ImmutableIterationContext,
    and the container keeps a list of active contexts. In remove(), if a deletion occurs
    at an index that is greater than the context’s current_position (and within its snapshot),
    then the current (old) value is recorded in that context’s deferred buffer.
    """

    def __init__(self) -> None:
        self._items: list[T | None] = []
        self._generations: list[int] = []
        self._free_indices: set[int] = set()
        self._immutable_contexts: list[_ImmutableIterationContext[T]] = []

    def free_slots(self) -> int:
        return len(self._free_indices)

    def capacity(self) -> int:
        return len(self._items)

    def insert(self, item: T) -> Handle:
        if self._free_indices:
            idx = self._free_indices.pop()
            self._items[idx] = item
            self._generations[idx] += 1  # Invalidate any old handle.
        else:
            idx = len(self._items)
            if idx > INDEX_MASK:
                raise OverflowError(f"No room for more than {idx:,} slots")
            self._items.append(item)
            self._generations.append(0)

        return self._generations[idx] << INDEX_BITS | idx

    def remove(self, handle: Handle) -> None:
        idx, gen = handle & INDEX_MASK, handle >> INDEX_BITS
        if idx >= len(self._items) or self._generations[idx] != gen:
            raise ValueError("Invalid or stale handle")
        if self._items[idx] is None:
            raise ValueError("Item already deleted")
        # For each active immutable context, only record deletion if the slot is within the snapshot
        # and if the deletion index is beyond the current iteration position.
        for ctx in self._immutable_contexts:
            if ctx.current_position < idx < ctx.snapshot_length:
                if self._items[idx] is not None and idx not in ctx.deferred:
                    ctx.deferred[idx] = (handle, cast(T, self._items[idx]))
        self._items[idx] = None
        self._free_indices.add(idx)

    def get(self, handle: Handle) -> T | None:
        idx, gen = handle & INDEX_MASK, handle >> INDEX_BITS
        if idx >= len(self._items) or self._generations[idx] != gen:
            return None
        return self._items[idx]

    def replace(self, handle: Handle, item: T) -> None:
        """Swap the item behind a handle for another one, in the same slot."""
        if self.get(handle) is None:
            raise ValueError("Invalid or stale handle")
        self._items[handle & INDEX_MASK] = item

    def try_insert_at(self, handle: Handle, item: T) -> Handle | None:
        """Insert item under the handle of another container.

        Returns the handle, or None if it is invalid, its slot is occupied, or it was used here before.
        """
        if handle < 0:
            return None
        index, gen = handle & INDEX_MASK, handle >> INDEX_BITS
        if index >= len(self._items):
            old_len = len(self._items)
            extension = index - old_len + 1
            self._items.extend([None] * extension)
            self._generations.extend([-1] * extension)  # no handle of these slots was used yet
            self._free_indices.update(range(old_len, index + 1))
        if self._items[index] is not None or gen <= self._generations[index]:
            return None
        self._items[index] = item
        self._generations[index] = gen
        self._free_indices.discard(index)
        return handle

    def remove_at(self, handle: Handle) -> None:
        """Remove the item of a handle."""
        if self.get_at(handle) is None:
            raise ValueError("Nothing at this handle")
        index = handle & INDEX_MASK
        for ctx in self._immutable_contexts:
            if ctx.current_position < index < ctx.snapshot_length:
                if self._items[index] is not None and index not in ctx.deferred:
                    ctx.deferred[index] = (handle, cast(T, self._items[index]))
        self._items[index] = None
        self._free_indices.add(index)

    def get_at(self, handle: Handle) -> T | None:
        """Get the item of a handle, or None if the handle is stale."""
        index = handle & INDEX_MASK
        # This is the hottest call in the ECS, and catching IndexError is cheaper than checking len() every time.
        try:
            return self._items[index] if self._generations[index] == handle >> INDEX_BITS else None
        except IndexError:
            return None

    def __getitem__(self, handle: Handle) -> T:
        item = self.get_at(handle)
        if item is None:
            raise KeyError(handle)
        return item

    def __contains__(self, handle: object) -> bool:
        if not isinstance(handle, int):
            return False
        return self.get_at(handle) is not None

    def smart_enumerate(
        self,
        allowed_mutation: IsolationLevel = IsolationLevel.NONE,
        skip_empty: bool = True,
    ) -> Iterator[tuple[int, T]]:
        """Like smart_iter but yields (handle, value) pairs."""
        if allowed_mutation == IsolationLevel.NONE:
            for i, item in enumerate(self._items):
                if skip_empty and item is None:
                    continue
                yield (self._generations[i] << INDEX_BITS | i, cast(T, item))
        elif allowed_mutation == IsolationLevel.ALLOW_DELETIONS:
            snapshot_length = len(self._items)
            frozen_free = {i for i, item in enumerate(self._items) if item is None}
            for i in range(snapshot_length):
                if i in frozen_free:
                    continue
                item = self._items[i]
                if skip_empty and item is None:
                    continue
                yield (self._generations[i] << INDEX_BITS | i, cast(T, item))
        elif allowed_mutation == IsolationLevel.FULL:
            snapshot_length = len(self._items)
            local_ctx = _ImmutableIterationContext[T](snapshot_length)
            self._immutable_contexts.append(local_ctx)
            try:
                for i in range(snapshot_length):
                    local_ctx.current_position = i
                    handle, item = self._generations[i] << INDEX_BITS | i, self._items[i]
                    if item is None and i in local_ctx.deferred:
                        handle, item = local_ctx.deferred[i]
                    if skip_empty and item is None:
                        continue
                    yield (handle, cast(T, item))
            finally:
                if local_ctx in self._immutable_contexts:
                    self._immutable_contexts.remove(local_ctx)
        else:
            raise ValueError("Unknown mutation allowance mode")

    def indices(
        self,
        allowed_mutation: IsolationLevel = IsolationLevel.NONE,
        skip_empty: bool = True,
    ) -> Iterator[int]:
        """Yields the handles of occupied slots."""
        for handle, _ in self.smart_enumerate(allowed_mutation, skip_empty):
            yield handle

    def smart_iter(
        self,
        allowed_mutation: IsolationLevel = IsolationLevel.NONE,
        skip_empty: bool = True,
    ) -> Iterator[T | None]:
        if allowed_mutation == IsolationLevel.NONE:
            # Live iteration: yield items from the current list.
            for item in self._items:
                if skip_empty and item is None:
                    continue
                yield item
        elif allowed_mutation == IsolationLevel.ALLOW_DELETIONS:
            # Fixed-range iteration: snapshot the length and free-slot set.
            snapshot_length = len(self._items)
            frozen_free = {i for i, item in enumerate(self._items) if item is None}
            for i in range(snapshot_length):
                if i in frozen_free:
                    continue
                item = self._items[i]
                if skip_empty and item is None:
                    continue
                yield item
        elif allowed_mutation == IsolationLevel.FULL:
            # Create a new immutable iteration context.
            snapshot_length = len(self._items)
            local_ctx = _ImmutableIterationContext[T](snapshot_length)
            self._immutable_contexts.append(local_ctx)
            try:
                for i in range(snapshot_length):
                    local_ctx.current_position = i  # Update current position.
                    # If the live slot is None, try to fetch deferred value.
                    item = self._items[i]
                    if item is None and i in local_ctx.deferred:
                        _, item = local_ctx.deferred[i]
                    if skip_empty and item is None:
                        continue
                    yield item
            finally:
                if local_ctx in self._immutable_contexts:
                    self._immutable_contexts.remove(local_ctx)
        else:
            raise ValueError("Unknown mutation allowance mode")

    def __iter__(self) -> Iterator[T | None]:
        # Default __iter__ uses NONE (live iteration).
        return self.smart_iter(allowed_mutation=IsolationLevel.NONE)

    def __len__(self) -> int:
        # Return the number of used slots.
        return len(self._items) - len(self._free_indices)


@dataclass(slots=True, frozen=True)
class Entry(Generic[K, V]):
    key: K
    value: V


class GenerationalDict(Container, Generic[K, V]):
    __slots__ = ("_container", "_key_to_handle")
    _container: GenerationalContainer[Entry[K, V]]
    _key_to_handle: dict[K, Handle]
    """
    A dictionary that uses a GenerationalContainer to store Entry(key, value) objects.
    It maintains a mapping from external keys to handles (for O(1) lookups). The smart_iter()
    method delegates to the container`s smart_iter() to yield (key, value) pairs.
    Default iteration value_over the dict yields keys using NONE mode.
    """

    def __init__(self) -> None:
        self._container: GenerationalContainer[Entry[K, V]] = GenerationalContainer()
        self._key_to_handle: dict[K, Handle] = {}

    def __setitem__(self, key: K, value: V) -> None:
        handle = self._key_to_handle.get(key)
        if handle is None:
            self.add(key, value)
            return
        # The entry has to stay in its slot: a loop could skip one that moves, or visit it twice.
        self._container.replace(handle, Entry(key, value))

    def __getitem__(self, key: K) -> V:
        try:
            entry = self._container.get(self._key_to_handle[key])
            if entry is not None:
                return entry.value
        except KeyError:
            pass  # fall through to slow path
        # slow path keeps old invariants
        raise KeyError(key)

    def add(self, key: K, value: V) -> None:
        entry = Entry(key, value)
        handle = self._container.insert(entry)
        self._key_to_handle[key] = handle

    def delete(self, key: K) -> None:
        handle = self._key_to_handle.pop(key, None)
        if handle is not None:
            self._container.remove(handle)

    def get(self, key: K) -> V | None:
        try:
            return self[key]
        except KeyError:
            return None

    def items(
        self,
        allowed_mutation: IsolationLevel = IsolationLevel.NONE,
        skip_empty: bool = True,
    ) -> Iterator[tuple[K, V]]:
        for entry in self._container.smart_iter(allowed_mutation=allowed_mutation, skip_empty=skip_empty):
            if entry is not None:
                yield (entry.key, entry.value)

    def keys(
        self,
        allowed_mutation: IsolationLevel = IsolationLevel.NONE,
        skip_empty: bool = True,
    ) -> Iterator[K]:
        for entry in self._container.smart_iter(allowed_mutation=allowed_mutation, skip_empty=skip_empty):
            if entry is not None:
                yield entry.key

    def values(
        self,
        allowed_mutation: IsolationLevel = IsolationLevel.NONE,
        skip_empty: bool = True,
    ) -> Iterator[V]:
        for entry in self.items(allowed_mutation=allowed_mutation, skip_empty=skip_empty):
            yield entry[1]

    def __iter__(self) -> Iterator[K]:
        for key, _ in self.items(allowed_mutation=IsolationLevel.NONE, skip_empty=True):
            yield key

    def __len__(self) -> int:
        return len(self._key_to_handle)

    def __contains__(self, key: K) -> bool:
        return key in self._key_to_handle

    def free_slots(self) -> int:
        return self._container.free_slots()

    def capacity(self) -> int:
        return self._container.capacity()


class GenerationalDefaultDict(GenerationalDict[K, V]):
    __slots__ = ("default_factory",)
    """
    A dictionary based on GenerationalDict that supports a default factory.
    When a key is missing, the default_factory is called to provide a default value,
    the value is inserted into the dictionary, and then returned.
    """

    def __init__(self, default_factory: Callable[[], V]) -> None:
        super().__init__()
        self.default_factory = default_factory

    def __getitem__(self, key: K) -> V:
        if key in self._key_to_handle:
            return super().__getitem__(key)

        default_value = self.default_factory()
        self.__setitem__(key, default_value)
        return default_value
