"""Places on the grid: type-level tags for the gt4py dimensions of a field."""

from __future__ import annotations

from typing import Any, ClassVar

from gt4py import next as gtx
from icon4py.model.common import dimension


class Place:
    """A place on the grid, never instantiated: the gt4py dimensions of a field there."""

    dims: ClassVar[tuple[gtx.Dimension, ...]]

    def __init_subclass__(cls, *, dims: tuple[gtx.Dimension, ...]) -> None:
        super().__init_subclass__()
        cls.dims = dims

    def __new__(cls, *args: Any, **kwargs: Any) -> Any:
        raise TypeError(f"Invalid use: '{cls.__name__}' is a type-level tag, not a value.")


# fmt: off
class Cell(Place, dims=(dimension.CellDim,)): ...
class CellK(Place, dims=(dimension.CellDim, dimension.KDim)): ...
class CellKHalf(Place, dims=(dimension.CellDim, dimension.KHalfDim)): ...
class Edge(Place, dims=(dimension.EdgeDim,)): ...
class EdgeK(Place, dims=(dimension.EdgeDim, dimension.KDim)): ...
class EdgeKHalf(Place, dims=(dimension.EdgeDim, dimension.KHalfDim)): ...
# fmt: on
