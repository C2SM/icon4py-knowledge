from __future__ import annotations

import typing
from typing import Any, ClassVar


class Quantity:
    """
    A type-level tag, one subclass per quantity, never instantiated.

    The metadata sits on the class; a keyword not given is inherited from the base (a marker
    base like `Tendency` gives none). The places the quantity lives at, with the precision
    of each, are nested aliases: `type CellK = field.Field[ThetaV, place.CellK, field.WP]`.
    """

    standard_name: ClassVar[str | None] = None
    units: ClassVar[str]
    long_name: ClassVar[str | None] = None

    def __init_subclass__(
        cls, *, standard_name: str | None = None, units: str | None = None, long_name: str | None = None
    ) -> None:
        super().__init_subclass__()
        given = {"standard_name": standard_name, "units": units, "long_name": long_name}
        for name, value in given.items():
            if value is not None:
                setattr(cls, name, value)

    def __new__(cls, *args: Any, **kwargs: Any) -> Any:
        raise TypeError(f"Invalid use: '{cls.__name__}' is a type-level tag, not a value.")

    @classmethod
    def places(cls) -> dict[type[Any], type[Any]]:
        """The places the quantity lives at, with the precision at each, from its aliases."""
        found = {}
        for value in vars(cls).values():
            if isinstance(value, typing.TypeAliasType):
                _, place_, precision = typing.get_args(value.__value__)
                found[place_] = precision
        return found


# NOTE: temporary, replaced in part 07 (tendencies): `TendencyOf[Q]`, derived from its parent
class Tendency(Quantity):
    """Marker base of the tendencies."""
