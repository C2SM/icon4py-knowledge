from __future__ import annotations

import dataclasses
import functools
import types
import typing
from collections.abc import Callable, Collection, Mapping, Sequence
from typing import Any, dataclass_transform

import gt4py.next as gtx
import icon4py.model.common.utils as common_utils

from model_proposed.common import field, place, quantity



@dataclasses.dataclass(frozen=True)
class Source:
    """Where a leaf comes from when the composer does not supply it: a recipe."""

    recipe: type[Any]


def derived_by(recipe: type[Any]) -> Source:
    """
    `Annotated` metadata for an `Input` leaf the composer derives with `recipe` unless supplied:
    `te: Annotated[qty.Temperature.CellK, state.derived_by(recipes.TemperatureFromThetaExner)]`.
    """
    return Source(recipe)


# one `Field` leaf of a `State` class: name, quantity, place, precision, whether it is optional,
# and its source when it is derived
type Declaration = tuple[
    str, type[quantity.Quantity], type[place.Place], type[field.Precision], bool, Source | None
]


class InvalidDims(TypeError):
    pass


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
        try:
            _declarations(cls)  # type: ignore[arg-type]  # an undeclared place is refused where the class is defined
        except NameError:
            pass  # a forward reference: checked at first use


class Empty(State):
    pass


def fields(
    state: State,
    kind: type[quantity.Quantity] = quantity.Quantity,
    exclude: type[quantity.Quantity] | None = None,
) -> dict[str, field.Field[Any, Any, Any]]:
    """
    The present leaves of a state whose quantity is a `kind` and not an `exclude`, by name, in
    declaration order.
    """
    return {
        name: field_
        for name, quantity_, *_ in _declarations(type(state))  # type: ignore[arg-type]  # type objects are hashable, but typeshed's cache wrapper cannot say so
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

    def leaf(
        name: str, quantity_: type[quantity.Quantity], place_: type[place.Place], precision: type[field.Precision]
    ) -> field.Field[Any, Any, Any]:
        field_ = field.zeros(quantity_, place_, precision, sizes)
        if fill is not None:
            field_.ndarray[...] = fill(name, place_.dims)  # type: ignore[index]  # NDArrayObject declares no __setitem__
        return field_

    values: dict[str, Any] = {}
    for name, quantity_, place_, precision, optional, _ in _declarations(cls):  # type: ignore[arg-type]  # type objects are hashable, but typeshed's cache wrapper cannot say so
        if optional and only is not None and name not in only:
            values[name] = None
            continue
        values[name] = leaf(name, quantity_, place_, precision)
    for name, pair, (quantity_, place_, precision) in _pairs(cls):  # type: ignore[arg-type]  # type objects are hashable, but typeshed's cache wrapper cannot say so
        values[name] = pair(leaf(name, quantity_, place_, precision), leaf(name, quantity_, place_, precision))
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
    return {name: quantity_ for name, quantity_, *_ in _declarations(cls)}  # type: ignore[arg-type]  # type objects are hashable, but typeshed's cache wrapper cannot say so


@functools.cache
def _declarations(cls: type[State]) -> Sequence[Declaration]:
    """
    The `Field` leaves of a `State` class, in declaration order. Cached because
    `typing.get_type_hints` evaluates the annotations.
    """
    hints = typing.get_type_hints(cls, include_extras=True)
    return tuple(
        declaration
        for field_ in dataclasses.fields(cls)  # type: ignore[arg-type]
        if (declaration := _declaration(cls, field_.name, hints[field_.name])) is not None
    )


def _resolve(hint: Any) -> Any:
    """The `Field[Q, D, P]` behind a place alias (`qty.ThetaV.CellK`), or `hint` itself."""
    return hint.__value__ if isinstance(hint, typing.TypeAliasType) else hint


def _tags(
    cls: type[State], name: str, hint: Any
) -> tuple[type[quantity.Quantity], type[place.Place], type[field.Precision]] | None:
    hint = _resolve(hint)
    if typing.get_origin(hint) is not field.Field:
        return None
    quantity_, place_, precision = typing.get_args(hint)
    if quantity_.places().get(place_) is not precision:
        raise InvalidDims(
            f"{cls.__qualname__}.{name}: {quantity_.__name__} does not live at "
            f"{place_.__name__} in {precision.__name__}."
        )
    return quantity_, place_, precision


def _declaration(cls: type[State], name: str, hint: Any) -> Declaration | None:
    source = None
    if typing.get_origin(hint) is typing.Annotated:
        hint, *extras = typing.get_args(hint)
        source = next((extra for extra in extras if isinstance(extra, Source)), None)
    optional = False
    if typing.get_origin(hint) in (types.UnionType, typing.Union):
        others = [arg for arg in typing.get_args(hint) if arg is not type(None)]
        if len(others) == 1:
            hint, optional = others[0], True
    if (tags := _tags(cls, name, hint)) is None:
        return None
    return (name, *tags, optional, source)


@functools.cache
def _pairs(
    cls: type[State],
) -> Sequence[
    tuple[str, type[common_utils.Pair[Any]], tuple[type[quantity.Quantity], type[place.Place], type[field.Precision]]]
]:
    """The `Pair[Field[Q, D, P]]` leaves of a `State` class, with the member's tags."""
    hints = typing.get_type_hints(cls)
    pairs = []
    for field_ in dataclasses.fields(cls):  # type: ignore[arg-type]
        pair = typing.get_origin(hints[field_.name])
        if isinstance(pair, type) and issubclass(pair, common_utils.Pair):
            (member,) = typing.get_args(hints[field_.name])
            tags = _tags(cls, field_.name, member)
            assert tags is not None
            pairs.append((field_.name, pair, tags))
    return tuple(pairs)

def sources(cls: type[State]) -> dict[str, tuple[type[quantity.Quantity], type[place.Place], Source]]:
    """The derived leaves of a `State` class: name -> (quantity, place, source)."""
    return {
        name: (quantity_, place_, source)
        for name, quantity_, place_, _, _, source in _declarations(cls)  # type: ignore[arg-type]  # type objects are hashable, but typeshed's cache wrapper cannot say so
        if source is not None
    }


def keys(cls: type[State]) -> set[tuple[type[quantity.Quantity], type[place.Place]]]:
    """The (quantity, place) of each `Field` leaf of a `State` class."""
    return {(quantity_, place_) for _, quantity_, place_, *_ in _declarations(cls)}  # type: ignore[arg-type]  # type objects are hashable, but typeshed's cache wrapper cannot say so


def label(quantity_: type[quantity.Quantity], place_: type[place.Place]) -> str:
    """The quantity's name, with the place where it lives at more than one (`ThetaV@CellK`)."""
    return quantity_.__name__ if len(quantity_.places()) == 1 else f"{quantity_.__name__}@{place_.__name__}"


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
    pool: dict[tuple[type[quantity.Quantity], tuple[gtx.Dimension, ...]], list[field.Field[Any, Any, Any]]] = {}
    for some_state in states:
        for field_ in fields(some_state).values():
            buffers = pool.setdefault((field_.quantity, tuple(field_.domain.dims)), [])
            if all(field_.ndarray is not other.ndarray for other in buffers):
                buffers.append(field_)
    values: dict[str, Any] = dict(plain)
    for name, quantity_, place_, _, optional, _ in _declarations(cls):  # type: ignore[arg-type]  # type objects are hashable, but typeshed's cache wrapper cannot say so
        if name in plain:
            continue
        match pool.get((quantity_, place_.dims), []):
            case [field_]:
                values[name] = field_
            case []:
                if not optional:
                    raise MissingInput(f"{cls.__qualname__}.{name}: no source of {label(quantity_, place_)}.")
                values[name] = None
            case _:
                raise AmbiguousSource(
                    f"{cls.__qualname__}.{name}: more than one buffer of {label(quantity_, place_)} in the pool."
                )
    return cls(**values)

