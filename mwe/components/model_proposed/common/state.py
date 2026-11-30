from __future__ import annotations

import dataclasses
import functools
import types
import typing
from collections.abc import Callable, Collection, Mapping, Sequence
from typing import Any, dataclass_transform

import gt4py.next as gtx
import icon4py.model.common.utils as common_utils

from model_proposed.common import field, quantity


@dataclass_transform(frozen_default=True, kw_only_default=True, eq_default=False)
class State:
    """
    A frozen, keyword-only dataclass of typed leaves.

    `Field` leaves are read back from the annotations; plain leaves (floats, ints,
    datetimes) are ordinary fields and are not listed. A leaf annotated `Field[Q] | None`
    is optional: `allocate` may leave it None; `fields()` skips it.
    """

    def __init_subclass__(cls) -> None:
        super().__init_subclass__()
        dataclasses.dataclass(frozen=True, eq=False, kw_only=True)(cls)


class Empty(State):
    pass


def fields(
    state: State,
    kind: type[quantity.Quantity] = quantity.Quantity,
    exclude: type[quantity.Quantity] | None = None,
) -> dict[str, field.Field[Any]]:
    """
    The present leaves of a state whose quantity is a `kind` and not an `exclude`, by name, in
    declaration order.
    """
    return {
        name: field_
        for name, quantity_, _ in _declarations(type(state))  # type: ignore[arg-type]  # type objects are hashable, but typeshed's cache wrapper cannot say so
        if issubclass(quantity_, kind)
        and not (exclude is not None and issubclass(quantity_, exclude))
        and (field_ := getattr(state, name)) is not None
    }


def allocate[S: State](
    cls: type[S],
    sizes: Mapping[gtx.Dimension, int],
    *,
    fill: Callable[[str, tuple[gtx.Dimension, ...]], Any] | None = None,
    only: Collection[str] | None = None,
    **plain: Any,
) -> S:
    """
    A state with a zero field per declaration.

    `fill(name, dims)` gives the value of a leaf instead of zeros. `only` names the optional
    leaves to allocate; the other optional leaves are None. Without it every leaf is allocated.
    A `Pair` of fields gets one field per member. The plain leaves are given by keyword.
    """

    def leaf(name: str, quantity_: type[quantity.Quantity]) -> field.Field[Any]:
        field_ = field.zeros(quantity_, sizes)
        if fill is not None:
            field_.ndarray[...] = fill(name, quantity_.dims)  # type: ignore[index]  # NDArrayObject declares no __setitem__
        return field_

    values: dict[str, Any] = {}
    for name, quantity_, optional in _declarations(cls):  # type: ignore[arg-type]  # type objects are hashable, but typeshed's cache wrapper cannot say so
        if optional and only is not None and name not in only:
            values[name] = None
            continue
        values[name] = leaf(name, quantity_)
    for name, pair, quantity_ in _pairs(cls):  # type: ignore[arg-type]  # type objects are hashable, but typeshed's cache wrapper cannot say so
        values[name] = pair(leaf(name, quantity_), leaf(name, quantity_))
    return cls(**values, **plain)


def copy[S1: State, S2: State](src: S1, dst: S2, kind: type[quantity.Quantity] = quantity.Quantity) -> S2:
    """
    The present leaves of `src` whose quantity is a `kind` written into `dst`, in place.

    The present `kind` leaves of the two states must match exactly, in both directions.
    """
    src_fields, dst_fields = fields(src, kind), fields(dst, kind)
    missing = sorted(src_fields.keys() - dst_fields.keys())
    unexpected = sorted(dst_fields.keys() - src_fields.keys())
    if missing or unexpected:
        raise ValueError(
            "The states' present leaves must match on both sides; "
            f"missing in the destination: {missing}; unexpected in it: {unexpected}."
        )
    for name, field_ in src_fields.items():
        dst_fields[name].ndarray[...] = field_.ndarray  # type: ignore[index]  # NDArrayObject declares no __setitem__
    return dst


def leaf_quantities(cls: type[State]) -> dict[str, type[quantity.Quantity]]:
    """The quantity of each `Field` leaf of a `State` class, by name, in declaration order."""
    return {name: quantity_ for name, quantity_, _ in _declarations(cls)}  # type: ignore[arg-type]  # type objects are hashable, but typeshed's cache wrapper cannot say so


@functools.cache
def _declarations(cls: type[State]) -> Sequence[tuple[str, type[quantity.Quantity], bool]]:
    """
    The `(name, quantity, optional)` triples of a `State` class's `Field` leaves, in
    declaration order. Cached because `typing.get_type_hints` evaluates the annotations.
    """
    hints = typing.get_type_hints(cls)
    return tuple(
        declaration
        for field_ in dataclasses.fields(cls)  # type: ignore[arg-type]
        if (declaration := _declaration(field_.name, hints[field_.name])) is not None
    )


def _declaration(name: str, hint: Any) -> tuple[str, type[quantity.Quantity], bool] | None:
    if typing.get_origin(hint) in (types.UnionType, typing.Union):
        others = [arg for arg in typing.get_args(hint) if arg is not type(None)]
        if len(others) == 1:
            hint, optional = others[0], True
        else:
            optional = False
    else:
        optional = False
    if typing.get_origin(hint) is not field.Field:
        return None
    (quantity_,) = typing.get_args(hint)
    return (name, quantity_, optional)


@functools.cache
def _pairs(
    cls: type[State],
) -> Sequence[tuple[str, type[common_utils.Pair[Any]], type[quantity.Quantity]]]:
    """The `(name, pair type, quantity)` triples of a `State` class's `Pair[Field[Q]]` leaves."""
    hints = typing.get_type_hints(cls)
    pairs = []
    for field_ in dataclasses.fields(cls):  # type: ignore[arg-type]
        pair = typing.get_origin(hints[field_.name])
        if isinstance(pair, type) and issubclass(pair, common_utils.Pair):
            (member,) = typing.get_args(hints[field_.name])
            (quantity_,) = typing.get_args(member)
            pairs.append((field_.name, pair, quantity_))
    return tuple(pairs)


class MissingInput(KeyError):
    pass


class AmbiguousSource(ValueError):
    pass


def collect[S: State](cls: type[S], *states: State, **plain: Any) -> S:
    """
    A `cls` whose `Field` leaves are picked from `states` by quantity, never computed.

    A leaf given by keyword wins over the pool; the plain leaves are given by keyword. A None
    leaf of a state is not a source. A quantity with two different buffers in the pool is
    `AmbiguousSource` when a leaf asks for it (the same buffer twice is fine). A required
    leaf without a source is `MissingInput`; an optional one is None.
    """
    pool: dict[type[quantity.Quantity], list[field.Field[Any]]] = {}
    for some_state in states:
        for field_ in fields(some_state).values():
            buffers = pool.setdefault(field_.quantity, [])
            if all(field_.ndarray is not other.ndarray for other in buffers):
                buffers.append(field_)
    values: dict[str, Any] = dict(plain)
    for name, quantity_, optional in _declarations(cls):  # type: ignore[arg-type]  # type objects are hashable, but typeshed's cache wrapper cannot say so
        if name in plain:
            continue
        match pool.get(quantity_, []):
            case [field_]:
                values[name] = field_
            case []:
                if not optional:
                    raise MissingInput(f"{cls.__qualname__}.{name}: no source of {quantity_.__name__}.")
                values[name] = None
            case _:
                raise AmbiguousSource(
                    f"{cls.__qualname__}.{name}: more than one buffer of {quantity_.__name__} in the pool."
                )
    return cls(**values)
