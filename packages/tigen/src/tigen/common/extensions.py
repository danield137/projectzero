from __future__ import annotations

import sys
from functools import cache
from types import MappingProxyType, MemberDescriptorType
from typing import Any

UNSET = object()  # stands for a slot that was never set


def debug_enabled() -> bool:
    try:
        if sys.gettrace() is not None:
            return True
    except AttributeError:
        pass

    try:
        if sys.monitoring.get_tool(sys.monitoring.DEBUGGER_ID) is not None:
            return True
    except AttributeError:
        pass

    return False


@cache
def slots_unknown_to_eq(cls: type) -> tuple[str, ...]:
    """Get the names of the slots that the == of a class never looks at, also the inherited ones."""
    code = getattr(cls.__eq__, "__code__", None)  # == of built-in classes has none
    names_in_eq = code.co_names if code else ()
    return tuple(
        name
        for base in cls.__mro__
        for name, attribute in vars(base).items()
        if isinstance(attribute, MemberDescriptorType) and name not in names_in_eq
    )


def equals(a: Any, b: Any) -> bool:
    """
    Compare any two variables for equality.
    For complex objects (classes, lists, dicts), this will do a deep comparison by default.

    The ECS skips an update if this is True, so when in doubt, it has to be False. For example, two objects of a
    class without its own == always count as different, even if they have the same attributes.
    """
    if a is b:
        return True
    if isinstance(a, (int, str, bool)):
        return a == b
    if isinstance(a, float):
        # almost equal. floats are tricky to compare due to precision issues.
        return isinstance(b, float) and abs(a - b) < 1e-6
    if isinstance(a, list):
        if not isinstance(b, list) or len(a) != len(b):
            return False
        return all(equals(a[i], b[i]) for i in range(len(a)))
    if isinstance(a, set):
        return isinstance(b, set) and a == b
    if isinstance(a, dict):
        if not isinstance(b, dict) or len(a) != len(b):
            return False
        for key in a:
            if key not in b:
                return False
            if not equals(a[key], b[key]):
                return False
        return True
    # For classes, we will compare all attributes
    if hasattr(a, "__dict__") and hasattr(b, "__dict__") and not equals(a.__dict__, b.__dict__):
        return False

    # Objects such as functions don't have their content in __dict__, so == has to agree
    try:
        same = bool(a == b)
    except Exception:
        same = False  # for example, == fails for numpy arrays, and for fields that were never set
    if not same:
        return False

    slots = slots_unknown_to_eq(type(a))
    return not slots or all(equals(getattr(a, name, UNSET), getattr(b, name, UNSET)) for name in slots)


def deep_freeze(obj: Any) -> Any:
    """
    Recursively freeze an object by converting mutable collections into immutable ones.

    - dicts become MappingProxyType (read-only mapping)
    - lists become tuples
    - sets become frozensets
    - tuples are re-created with frozen elements
    - primitives (int, float, str, bool, None) are returned as-is
    - custom objects are converted to their __dict__ representation
    """
    if isinstance(obj, dict):
        # Create a read-only view of the dictionary,
        # recursively freezing each value.
        return MappingProxyType({k: deep_freeze(v) for k, v in obj.items()})
    if isinstance(obj, list):
        # Convert list to a tuple of frozen items.
        return tuple(deep_freeze(item) for item in obj)
    if isinstance(obj, set):
        # Convert set to a frozenset of frozen items.
        return frozenset(deep_freeze(item) for item in obj)
    if isinstance(obj, tuple):
        # Create a new tuple with each element frozen.
        return tuple(deep_freeze(item) for item in obj)
    if isinstance(obj, (int, float, str, bool, type(None))):
        # Primitives are immutable by definition.
        return obj

    # For custom objects, convert to a dictionary representation.
    return deep_freeze(vars(obj))
